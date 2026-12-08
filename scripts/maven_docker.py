"""Compilação e testes de projetos Maven em contêiner Docker, com JaCoCo.

Imagens base oficiais do Maven por versão de JDK (fixadas por tag; os digests
efetivos são gravados em dados/ambiente.json). Um volume Docker compartilhado
guarda o repositório local do Maven (~/.m2), para não baixar tudo a cada build.
"""
import json, re, subprocess, tarfile, io, shutil
from pathlib import Path
import xml.etree.ElementTree as ET

RAIZ = Path(__file__).resolve().parents[1]
IMAGENS = {8: "maven:3.9.11-eclipse-temurin-8", 11: "maven:3.9.11-eclipse-temurin-11",
           17: "maven:3.9.11-eclipse-temurin-17", 21: "maven:3.9.11-eclipse-temurin-21",
           25: "maven:3.9.11-eclipse-temurin-25"}
VOLUME_M2 = "exp-m2-cache"
EXTRA_ARGS = []  # argumentos extras por projeto (definidos pelo chamador)
JACOCO = "org.jacoco:jacoco-maven-plugin:0.8.14"
PULAR = ["-Dcheckstyle.skip", "-Dspotless.check.skip=true", "-Dspotless.apply.skip=true",
         "-Drat.skip", "-Denforcer.skip", "-Dlicense.skip", "-Dmaven.javadoc.skip",
         "-Dgpg.skip", "-Danimal.sniffer.skip", "-Djapicmp.skip", "-Drevapi.skip",
         "-Dpmd.skip", "-Dcpd.skip", "-Dspotbugs.skip", "-Dmaven.source.skip",
         "-Dformatter.skip", "-Dimpsort.skip", "-Dsort.skip", "-Dforbiddenapis.skip",
         "-Djacoco.skip=false", "-Dbuildnumber.skip", "-Dgit-commit-id.skip",
         "-Dmaven.gitcommitid.skip", "-Dbnd.skip", "-Dmodernizer.skip", "-Derrorprone.skip",
         "-Dlombok.delombok.skip", "-Dsurefire.failIfNoSpecifiedTests=false",
         "-DfailIfNoTests=false", "-Dtest.failIfNoSpecifiedTests=false",
         "-DskipTests=false", "-Dmaven.test.skip=false", "-Dskip.tests=false",
         # só recompila módulos com fontes alterados (evita recompilar todo o reator a cada versão)
         "-Dmaven.compiler.useIncrementalCompilation=false"]


def extrair_commit(repo_git: Path, commit: str, destino: Path):
    if destino.exists():
        shutil.rmtree(destino)
    destino.mkdir(parents=True)
    dados = subprocess.run(["git", "-C", str(repo_git), "archive", "--format=tar", commit],
                           capture_output=True, check=True).stdout
    with tarfile.open(fileobj=io.BytesIO(dados)) as t:
        t.extractall(destino, filter="data")


def jdks_a_tentar(dir_proj: Path, modulo: str):
    """Ordem de JDKs para o build: o declarado costuma ser só o alvo de compilação
    (ex.: 8), e plugins atuais exigem JDK mais novo; tenta 21 e 17 primeiro, salvo
    se o projeto declarar versão maior."""
    v = versao_jdk(dir_proj, modulo)
    ordem = [21, 17, 25, 11, 8] if v <= 21 else [x for x in sorted(IMAGENS) if x >= v]
    return [x for x in ordem if x >= min(v, 21) or x >= v] or ordem


def usa_jacoco(dir_proj: Path):
    return any("jacoco-maven-plugin" in p.read_text(encoding="utf-8", errors="replace")
               for p in dir_proj.rglob("pom.xml") if "target" not in p.parts)


def versao_jdk(dir_proj: Path, modulo: str):
    """Maior versão de Java declarada nos pom.xml da raiz e do módulo."""
    vers = []
    for pom in {dir_proj / "pom.xml", dir_proj / modulo / "pom.xml"}:
        if not pom.exists():
            continue
        s = pom.read_text(encoding="utf-8", errors="replace")
        for tag in ("maven.compiler.release", "maven.compiler.source", "maven.compiler.target",
                    "java.version", "jdk.version", "javaVersion", "release", "source",
                    "target", "java.release"):
            for m in re.finditer(rf"<{re.escape(tag)}>\s*(1\.)?(\d+)\s*</{re.escape(tag)}>", s):
                vers.append(int(m.group(2)))
    v = max(vers) if vers else 17
    for cand in sorted(IMAGENS):
        if cand >= v:
            return cand
    return max(IMAGENS)


def modulo_de(arquivo: str):
    return arquivo.split("src/main/java/")[0].rstrip("/")


def rodar_maven(dir_proj: Path, modulo: str, classe_teste: str, jdk: int, timeout=1800,
                log: Path = None, sem_agente=False):
    alvo = ["-pl", modulo, "-am"] if modulo else []
    # se o projeto já configura o JaCoCo, usa o plugin dele (evita dois agentes)
    jac = JACOCO  # coordenadas completas: o prefixo "jacoco" nem sempre resolve
    import uuid
    nome = f"exp-mvn-{uuid.uuid4().hex[:8]}"
    cmd = ["docker", "run", "--rm", "--name", nome, "-v", f"{dir_proj.resolve()}:/w", "-w", "/w",
           "-v", f"{VOLUME_M2}:/root/.m2", "--memory", "3g", IMAGENS[jdk],
           "mvn", "-B", "-e", "-ntp", *alvo, *PULAR, *EXTRA_ARGS,
           f"-Dtest={classe_teste}", *([] if sem_agente else [f"{jac}:prepare-agent"]),
           "test", f"{jac}:report"]
    try:
        r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout,
                           encoding="utf-8", errors="replace")
        saida, rc = r.stdout + r.stderr, r.returncode
    except subprocess.TimeoutExpired as e:
        subprocess.run(["docker", "kill", nome], capture_output=True)  # não deixa contêiner órfão
        saida, rc = ((e.stdout or "") if isinstance(e.stdout, str) else "") + " TIMEOUT", -9
    if log is not None:
        log.parent.mkdir(parents=True, exist_ok=True)
        log.write_text(" ".join(cmd) + "\n\n" + saida, encoding="utf-8")
    return rc, saida


def resumo_testes(saida: str):
    m = re.findall(r"Tests run: (\d+), Failures: (\d+), Errors: (\d+), Skipped: (\d+)\s*$",
                   saida, re.M)
    if not m:
        return None
    run, f, e, s = map(int, m[-1])
    return {"run": run, "failures": f, "errors": e, "skipped": s}


def cobertura_metodo(dir_proj: Path, modulo: str, arquivo: str, classe: str, metodo: str,
                     linha_ini: int, linha_fim: int):
    """Cobertura de instruções do método no jacoco.xml (casando nome e linhas)."""
    xml = dir_proj / modulo / "target" / "site" / "jacoco" / "jacoco.xml"
    if not xml.exists():
        return None
    raiz = ET.parse(xml).getroot()
    pacote = arquivo.split("src/main/java/")[1].rsplit("/", 1)[0]
    nome_arq = arquivo.rsplit("/", 1)[-1]
    melhor = None
    for pk in raiz.iter("package"):
        if pk.get("name") != pacote:
            continue
        for cl in pk.iter("class"):
            if cl.get("sourcefilename") != nome_arq:
                continue
            for me in cl.iter("method"):
                if me.get("name") != metodo or me.get("line") is None:
                    continue
                ln = int(me.get("line"))
                if not (linha_ini <= ln <= linha_fim):
                    continue
                for ct in me.iter("counter"):
                    if ct.get("type") == "INSTRUCTION":
                        cov, mis = int(ct.get("covered")), int(ct.get("missed"))
                        melhor = cov / (cov + mis) if cov + mis else 0.0
    return melhor
