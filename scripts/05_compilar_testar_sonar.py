"""Etapa 5: compila e testa as três versões de cada tarefa e as analisa no SonarQube
com bytecode e bibliotecas, uma análise por versão.

Para cada tarefa:
  1. extrai o projeto no commit de referência (git archive);
  2. para cada versão (humano, claude, gemini e, em tarefas de controle, uma versão
     de controle com code smells conhecidos):
       - grava a classe da versão no projeto;
       - compila o módulo (-pl modulo -am) e roda a classe de teste correspondente,
         com JaCoCo, em contêiner Maven;
       - classifica: invalida (não compila) / incorreta (falha em teste) /
         plausivel (passa nos testes), como em Corso et al.;
       - se compilou, roda o scanner do SonarQube só sobre o arquivo da classe, com
         sonar.java.binaries = classes do módulo e sonar.java.libraries = classpath
         do módulo (mesmo volume ~/.m2 montado no scanner).
Os projetos SonarQube (p2_<tarefa>_<versao>) usam o perfil indicado em PERFIL.

Uso: python 05_compilar_testar_sonar.py [T01 T02 ...]
"""
import csv, json, os, re, shutil, subprocess, sys, time
from pathlib import Path
import requests

sys.path.insert(0, str(Path(__file__).parent))
import maven_docker as md

RAIZ = Path(__file__).resolve().parents[1]
P = RAIZ / "estudo"
TRAB = RAIZ / "trabalho" / os.environ.get("TRAB_DIR", "execucao")
OUT = P / "resultados"
CRED = json.loads((RAIZ / ".sonar_local.json").read_text())
URL = "http://localhost:9000"
AUTH = (CRED["usuario"], CRED["senha"])
SCANNER = "sonarsource/sonar-scanner-cli@sha256:6e6eca4d552695a98fb7dab84f0c1bd0885ebbfe272654d1552e24bd7f452d51"
PERFIL = "Sonar way comprehensive"
GRUPOS = ["humano", "claude", "gemini"]

# Versão de controle: método-alvo humano + um método auxiliar com smells conhecidos.
# Cada linha marcada com a regra que DEVE ser acusada.
CANARIO = '''
    // canario: metodo auxiliar com code smells conhecidos (validacao da ferramenta)
    private static int canarySmells(int a, int b, int c, int d, int e, int f, int g, int h) { // java:S107
        int naoUsada = 42; // java:S1481
        int x = a; // java:S1854 (dead store)
        x = b;
        // int y = c + d; // java:S125 (codigo comentado)
        boolean flag = c > d;
        if (flag == true) { // java:S1125
        }
        if (a > 0) { // java:S1066 (ifs aninhados colapsaveis)
            if (b > 0) {
                x = x + 1;
            }
        }
        String s1 = "literal-duplicado"; // java:S1192
        String s2 = "literal-duplicado";
        String s3 = "literal-duplicado";
        if (a > b) { if (b > c) { if (c > d) { if (d > e) { if (e > f) { if (f > g) { // java:S3776
            for (int i = 0; i < h; i++) { if (i % 2 == 0 && i % 3 == 0 || i % 5 == 0) { x++; } else if (i > 7) { x--; } }
        } } } } } }
        return x + s1.length() + s2.length() + s3.length();
    }
'''
REGRAS_CANARIO = ["java:S107", "java:S1481", "java:S1854", "java:S125", "java:S1125",
                  "java:S108", "java:S1066", "java:S1192", "java:S3776", "java:S1144"]


def extrair_bloco(resposta: str):
    m = re.search(r"```[^\n]*\n(.*?)```", resposta, re.S)
    return m.group(1).rstrip("\n") if m else None


def versoes_da_tarefa(t):
    """Devolve {versao: (texto_classe, linha_ini, linha_fim)} das versões a testar."""
    orig = next((P / "humano").glob(f"{t['tarefa']}_*.java")).read_text(encoding="utf-8")
    linhas = orig.split("\n")
    ini, fim = int(t["linha_ini"]), int(t["linha_fim"])
    out = {"humano": (orig, ini, fim)}
    for g in ("claude", "gemini"):
        bloco = extrair_bloco((P / "respostas" / f"{t['tarefa']}_{g}.txt").read_text(encoding="utf-8"))
        if bloco is None:
            out[g] = None
            continue
        b = bloco.split("\n")
        out[g] = ("\n".join(linhas[:ini - 1] + b + linhas[fim:]), ini, ini + len(b) - 1)
    if t["tarefa"] in CANARIOS:
        c = CANARIO.strip("\n").split("\n")
        out["canario"] = ("\n".join(linhas[:fim] + c + linhas[fim:]), ini, fim + len(c))
    return out


CANARIOS = {"T02", "T08"}
EXTRA = {"netty/netty": ["-Dmaven.antrun.skip=true"],
         # Spring Cloud Build liga o checkstyle por esta propriedade (falha por indentação, não por código)
         "alibaba/spring-cloud-alibaba": ["-Ddisable.checks=true", "-Dcheckstyle.skip=true"]}
# hutool 5.x usa javax.xml.bind (removido do JDK 11+): compila só com JDK 8
JDK_FORCADO = {"chinabugotech/hutool": [8]}


def sonar(metodo, caminho, **params):
    r = getattr(requests, metodo)(URL + caminho, auth=AUTH, **params)
    if r.status_code >= 400 and "already exists" not in r.text:
        raise RuntimeError(f"{caminho}: {r.status_code} {r.text[:300]}")
    return r


def preparar_projeto(chave):
    sonar("post", "/api/projects/create", data={"project": chave, "name": chave})
    sonar("post", "/api/qualityprofiles/add_project",
          data={"language": "java", "qualityProfile": PERFIL, "project": chave})


def classpath(dir_proj, modulo, jdk):
    cmd = ["docker", "run", "--rm", "-v", f"{dir_proj.resolve()}:/w", "-w", "/w",
           "-v", f"{md.VOLUME_M2}:/root/.m2", "--memory", "3g", md.IMAGENS[jdk],
           "mvn", "-B", "-q", "-ntp", "-o", *(["-pl", modulo, "-am"] if modulo else []),
           *md.PULAR, *md.EXTRA_ARGS, "-DskipTests", "compile", "dependency:build-classpath",
           "-Dmdep.outputFile=cp.txt"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    f = dir_proj / modulo / "cp.txt"
    return f.read_text().strip() if f.exists() else ""


def escanear(dir_proj, modulo, arquivo, chave, cp, log):
    preparar_projeto(chave)
    nome = arquivo.rsplit("/", 1)[-1]
    src_mod = f"{modulo}/src/main/java" if modulo else "src/main/java"
    bins = f"{modulo}/target/classes" if modulo else "target/classes"
    cmd = ["docker", "run", "--rm", "-v", f"{dir_proj.resolve()}:/w",
           "-v", f"{md.VOLUME_M2}:/root/.m2", "-w", "/w", SCANNER,
           "-Dsonar.host.url=http://host.docker.internal:9000", f"-Dsonar.token={CRED['token']}",
           f"-Dsonar.projectKey={chave}", "-Dsonar.projectBaseDir=/w",
           f"-Dsonar.sources={src_mod}", f"-Dsonar.inclusions=**/{nome}",
           f"-Dsonar.java.binaries={bins}", f"-Dsonar.java.libraries={cp.replace(':', ',')}",
           "-Dsonar.scm.disabled=true", "-Dsonar.sourceEncoding=UTF-8"]
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    log.write_text(" ".join(c if "token" not in c else "-Dsonar.token=***" for c in cmd)
                   + "\n\n" + r.stdout + r.stderr, encoding="utf-8")
    return r.returncode == 0


def classificar(rc, saida):
    if "COMPILATION ERROR" in saida or re.search(r"\[ERROR\].*\.java:\[\d+,\d+\]", saida):
        return "invalida"
    t = md.resumo_testes(saida)
    if t is None:
        return "sem_testes" if rc == 0 else "erro_build"
    if t["run"] == 0:
        return "sem_testes"
    return "plausivel" if (t["failures"] + t["errors"] == 0 and rc == 0) else "incorreta"


def erros_compilacao(saida):
    return sorted(set(re.findall(r"\[ERROR\] (/w/\S+\.java:\[\d+,\d+\] .+)", saida)))[:10]


def processar(t, jdk_cache):
    tid = t["tarefa"]
    repo_git = RAIZ / "repos" / t["repo"].replace("/", "__")
    dir_proj = TRAB / tid / "proj"
    logs = TRAB / tid / "logs"
    logs.mkdir(parents=True, exist_ok=True)
    if not (dir_proj / "pom.xml").exists():
        md.extrair_commit(repo_git, t["commit"], dir_proj)
    modulo = md.modulo_de(t["arquivo"])
    classe_teste = t["arquivo_teste"].rsplit("/", 1)[-1].removesuffix(".java")
    alvo = dir_proj / t["arquivo"]
    res = []
    # netty: o módulo unix-common compila biblioteca nativa (make/gcc); o método é Java puro
    md.EXTRA_ARGS = EXTRA.get(t["repo"], [])
    jdks = ([jdk_cache[tid]] if tid in jdk_cache else
            JDK_FORCADO.get(t["repo"]) or md.jdks_a_tentar(dir_proj, modulo)[:2])
    cp = None
    filtro = dict(x.split("=") for x in os.environ.get("SO_VERSOES", "").split(";") if "=" in x)
    for versao, dados in versoes_da_tarefa(t).items():
        if tid in filtro and versao not in filtro[tid].split(","):
            continue
        reg = {"tarefa": tid, "versao": versao, "categoria": t["categoria"]}
        if dados is None:
            reg.update(status="invalida", motivo="sem bloco de codigo")
            res.append(reg); continue
        texto, li, lf = dados
        reg.update(linha_ini=li, linha_fim=lf)
        alvo.write_text(texto, encoding="utf-8")
        t0 = time.time()
        for jdk in jdks:
            rc, saida = md.rodar_maven(dir_proj, modulo, classe_teste, jdk,
                                       log=logs / f"mvn_{versao}_jdk{jdk}.log")
            if "without properly saying goodbye" in saida:
                # o projeto já ativa o próprio JaCoCo: dois agentes derrubam a JVM de testes
                rc, saida = md.rodar_maven(dir_proj, modulo, classe_teste, jdk, sem_agente=True,
                                           log=logs / f"mvn_{versao}_jdk{jdk}_semagente.log")
            status = classificar(rc, saida)
            # se falhou por outro motivo que não o código da versão, tenta outro JDK
            # na versão humana, "invalida" também indica problema de ambiente (JDK)
            if versao == "humano" and status in ("erro_build", "invalida") and rc != -9:
                continue
            jdk_cache[tid] = jdk
            break
        reg.update(jdk=jdk, status=status, segundos=round(time.time() - t0),
                   testes=md.resumo_testes(saida), erros=erros_compilacao(saida))
        if versao == "humano":
            reg["cobertura_metodo"] = md.cobertura_metodo(
                dir_proj, modulo, t["arquivo"], t["arquivo"].rsplit("/", 1)[-1][:-5],
                re.search(r"(\w+)\s*\(", t["assinatura"]).group(1), li, lf)
        compilou = status in ("plausivel", "incorreta", "sem_testes")
        if compilou:
            if cp is None:
                cp = classpath(dir_proj, modulo, jdk)
            reg["sonar_ok"] = escanear(dir_proj, modulo, t["arquivo"], f"p2_{tid}_{versao}",
                                       cp, logs / f"scanner_{versao}.log")
        print(tid, versao, status, reg.get("testes"), reg.get("cobertura_metodo"),
              reg.get("sonar_ok"), f"{reg['segundos']}s", flush=True)
        res.append(reg)
    # restaura a versão humana no disco
    alvo.write_text(versoes_da_tarefa(t)["humano"][0], encoding="utf-8")
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    tarefas = list(csv.DictReader(open(P / "tarefas.csv", encoding="utf-8-sig")))
    if len(sys.argv) > 1:
        ordem = {x: i for i, x in enumerate(sys.argv[1:])}
        tarefas = sorted([t for t in tarefas if t["tarefa"] in ordem], key=lambda t: ordem[t["tarefa"]])
    arq = OUT / os.environ.get("BUILD_JSON", "build_sonar.json")
    todos = json.loads(arq.read_text(encoding="utf-8")) if arq.exists() else []
    jdk_cache = {}
    for t in tarefas:
        try:
            r = processar(t, jdk_cache)
        except Exception as e:  # registra e segue para a próxima tarefa
            r = [{"tarefa": t["tarefa"], "versao": "*", "status": "erro_script", "motivo": repr(e)}]
            print(t["tarefa"], "ERRO", repr(e), flush=True)
        novas = {(x["tarefa"], x["versao"]) for x in r}
        todos = [x for x in todos if (x["tarefa"], x["versao"]) not in novas
                 and not (x["tarefa"] == t["tarefa"] and x["versao"] == "*")] + r
        arq.write_text(json.dumps(todos, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
