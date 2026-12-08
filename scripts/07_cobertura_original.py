"""Etapa 7: cobertura de instruções da implementação original para tarefas em que o JaCoCo não gravou dados
na etapa 5 (projetos que definem o argLine do surefire e descartam o agente).

O agente é injetado por JAVA_TOOL_OPTIONS, que vale para toda JVM do contêiner, inclusive a
JVM bifurcada dos testes; o relatório é limitado ao pacote da classe avaliada.
Uso: python 07_cobertura_original.py T01:execucao T06:execucao T07:execucao2 ...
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


def main():
    tarefas = {t["tarefa"]: t for t in csv.DictReader(open(P / "tarefas.csv", encoding="utf-8-sig"))}
    saida_json = P / "resultados" / "cobertura_extra.json"
    res = json.loads(saida_json.read_text(encoding="utf-8")) if saida_json.exists() else {}
    for arg in sys.argv[1:]:
        tid, trab = arg.split(":")
        t = tarefas[tid]
        dir_proj = RAIZ / "trabalho" / trab / tid / "proj"
        modulo = md.modulo_de(t["arquivo"])
        pacote = t["arquivo"].split("src/main/java/")[1].rsplit("/", 1)[0].replace("/", ".")
        classe_teste = t["arquivo_teste"].rsplit("/", 1)[-1].removesuffix(".java")
        destino = f"/w/{modulo}/target/jacoco-humano.exec" if modulo else "/w/target/jacoco-humano.exec"
        jto = f"-javaagent:{AGENTE}=destfile={destino},append=true,includes={pacote}.*"
        nome = f"exp-cov-{uuid.uuid4().hex[:8]}"
        jdk = JDK.get(t["repo"], 21)
        alvo = ["-pl", modulo, "-am"] if modulo else []
        cmd = ["docker", "run", "--rm", "--name", nome, "-e", f"JAVA_TOOL_OPTIONS={jto}",
               "-v", f"{dir_proj.resolve()}:/w", "-w", "/w", "-v", f"{md.VOLUME_M2}:/root/.m2",
               "--memory", "3g", md.IMAGENS[jdk], "mvn", "-B", "-ntp", *alvo, *md.PULAR,
               *EXTRA.get(t["repo"], []), f"-Dtest={classe_teste}", "test",
               f"{md.JACOCO}:report", f"-Djacoco.dataFile={destino}"]
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                               errors="replace", timeout=2400)
            log = r.stdout + r.stderr
        except subprocess.TimeoutExpired:
            subprocess.run(["docker", "kill", nome], capture_output=True)
            log = "TIMEOUT"
        (RAIZ / "trabalho" / trab / tid / "logs" / "mvn_cobertura_humano.log").write_text(log, encoding="utf-8")
        metodo = re.search(r"(\w+)\s*\(", t["assinatura"]).group(1)
        cov = md.cobertura_metodo(dir_proj, modulo, t["arquivo"], "", metodo,
                                  int(t["linha_ini"]), int(t["linha_fim"]))
        res[tid] = {"cobertura_metodo": cov, "testes": md.resumo_testes(log)}
        print(tid, "cobertura", cov, res[tid]["testes"], flush=True)
        saida_json.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
