"""Etapa 8: cobertura de instruções da implementação original medida pela suíte de testes do módulo, como em
Corso et al. (que executaram as suítes de teste do projeto), e não só pela classe de teste
correspondente. Executa todos os testes do pacote-raiz do módulo (sem os testes dos módulos
de que ele depende) e ignora falhas de teste: aqui só interessa a cobertura do método.

Uso: python 08_cobertura_suite.py ROTULO:TAREFA:PASTA_TRAB:CSV:PADRAO ...
  CSV = atual (estudo/tarefas.csv)
"""
import csv, json, re, subprocess, sys, uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import maven_docker as md

RAIZ = Path(__file__).resolve().parents[1]
P = RAIZ / "estudo"
AGENTE = "/root/.m2/repository/org/jacoco/org.jacoco.agent/0.8.14/org.jacoco.agent-0.8.14-runtime.jar"
EXTRA = {"netty/netty": ["-Dmaven.antrun.skip=true"],
         "alibaba/spring-cloud-alibaba": ["-Ddisable.checks=true", "-Dcheckstyle.skip=true"]}
JDK = {"chinabugotech/hutool": 8}
CSV = {"atual": P / "tarefas.csv"}


def main():
    saida_json = P / "resultados" / "cobertura_suite.json"
    res = json.loads(saida_json.read_text(encoding="utf-8")) if saida_json.exists() else {}
    for arg in sys.argv[1:]:
        rotulo, tid, trab, fonte, padrao = arg.split(":")
        t = next(r for r in csv.DictReader(open(CSV[fonte], encoding="utf-8-sig")) if r["tarefa"] == tid)
        dir_proj = RAIZ / "trabalho" / trab / tid / "proj"
        modulo = md.modulo_de(t["arquivo"])
        pacote = t["arquivo"].split("src/main/java/")[1].rsplit("/", 1)[0].replace("/", ".")
        destino = f"/w/{modulo}/target/jacoco-suite.exec" if modulo else "/w/target/jacoco-suite.exec"
        jto = f"-javaagent:{AGENTE}=destfile={destino},append=true,includes={pacote}.*"
        nome = f"exp-cov-{uuid.uuid4().hex[:8]}"
        alvo = ["-pl", modulo, "-am"] if modulo else []
        cmd = ["docker", "run", "--rm", "--name", nome, "-e", f"JAVA_TOOL_OPTIONS={jto}",
               "-v", f"{dir_proj.resolve()}:/w", "-w", "/w", "-v", f"{md.VOLUME_M2}:/root/.m2",
               "--memory", "3g", md.IMAGENS[JDK.get(t["repo"], 21)], "mvn", "-B", "-ntp", *alvo,
               *md.PULAR, *EXTRA.get(t["repo"], []), f"-Dtest={padrao}",
               "-Dmaven.test.failure.ignore=true", "test",
               f"{md.JACOCO}:report", f"-Djacoco.dataFile={destino}"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=2400)
            log = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", nome], capture_output=True)
            log = "TIMEOUT"
        (RAIZ / "trabalho" / trab / tid / "logs").mkdir(parents=True, exist_ok=True)
        (RAIZ / "trabalho" / trab / tid / "logs" / f"mvn_cobertura_suite_{rotulo}.log").write_text(log, encoding="utf-8")
        metodo = re.search(r"(\w+)\s*\(", t["assinatura"]).group(1)
        cov = md.cobertura_metodo(dir_proj, modulo, t["arquivo"], "", metodo,
                                  int(t["linha_ini"]), int(t["linha_fim"]))
        res[rotulo] = {"tarefa": tid, "metodo": t["assinatura"], "repo": t["repo"],
                       "cobertura_suite": cov, "testes": md.resumo_testes(log), "padrao": padrao}
        print(rotulo, "cobertura_suite", cov, res[rotulo]["testes"], flush=True)
        saida_json.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
