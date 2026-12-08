"""Etapa 6: descarta tarefas cuja implementação original não atende aos critérios de execução
(compilação, testes e cobertura de instruções >= 80%) e seleciona o próximo candidato
do mesmo estrato de dependência, pela regra de 04_selecionar_tarefas.py: prefere projeto ainda não
usado, depois faixa de complexidade ainda não coberta no estrato, depois mais estrelas.
Os arquivos da tarefa descartada são arquivados em estudo/descartadas/.
"""
import csv, json, shutil, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import javaparse as jp

RAIZ = Path(__file__).resolve().parents[1]
P = RAIZ / "estudo"
CFG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
SUBST = {
    "T02": ("chinabugotech/hutool", "isHexNumber", "cobertura do método original abaixo de 80%"),
    "T07": ("netty/netty", "setTcpMessageLength", "testes do método não executáveis no ambiente de contêiner"),
    "T01": ("netty/netty", "numFds", "cobertura do método original abaixo de 80% (o teste não chama o método)"),
    "T03": ("YunaiV/ruoyi-vue-pro", "removeChannel", "cobertura abaixo de 80% em dois candidatos (os testes não chamam o método)"),
}


def main():
    cands = [json.loads(l) for l in (RAIZ / "dados" / "03_classificados.jsonl").read_text(encoding="utf-8").splitlines()]
    linhas = list(csv.DictReader(open(P / "tarefas.csv", encoding="utf-8-sig")))
    arq_dir = P / "descartadas"
    arq_dir.mkdir(exist_ok=True)
    registro = []
    for tid, (repo, metodo, motivo) in SUBST.items():
        antiga = next(l for l in linhas if l["tarefa"] == tid)
        if antiga["repo"] == repo and f" {metodo}(" in antiga["assinatura"]:  # já substituída
            continue
        # arquiva artefatos antigos
        destino = arq_dir / f"{tid}_{antiga['repo'].replace('/', '__')}"
        destino.mkdir(exist_ok=True)
        for f in [*(P / "humano").glob(f"{tid}_*.java"), P / "prompts" / f"{tid}.txt",
                  *(P / "respostas").glob(f"{tid}_*.txt")]:
            shutil.move(str(f), str(destino / f.name))
        c = next(c for c in cands if c["repo"] == repo and c["metodo"] == metodo)
        src = subprocess.run(["git", "-C", str(RAIZ / "repos" / repo.replace("/", "__")), "show",
                              f"{c['commit']}:{c['arquivo']}"], capture_output=True, check=True).stdout
        m = next(m for m in jp.metodos(src) if m["linha_ini"] == c["linha_ini"] and m["nome"] == metodo)
        entrada = src[:m["corpo"].start_byte] + b"{\n    }" + src[m["corpo"].end_byte:]
        prompt = CFG["prompt"].format(signature=c["assinatura"])
        (P / "prompts" / f"{tid}.txt").write_text(entrada.decode("utf-8", "replace").rstrip() + "\n\n" + prompt + "\n", encoding="utf-8")
        nome_cls = c["arquivo"].rsplit("/", 1)[-1]
        (P / "humano" / f"{tid}_{nome_cls}").write_bytes(src)
        for mod in ("claude", "gemini"):
            (P / "respostas" / f"{tid}_{mod}.txt").write_text("", encoding="utf-8")
        nova = {
            "tarefa": tid, "categoria": antiga["categoria"], "repo": c["repo"], "estrelas": c["stars"],
            "commit": c["commit"], "data_commit": c["data"], "arquivo": c["arquivo"],
            "linha_ini": c["linha_ini"], "linha_fim": c["linha_fim"], "assinatura": c["assinatura"],
            "loc_humano": c["loc"], "cc_lizard_humano": c["cc_lizard"],
            "linhas_classe": src.count(b"\n") + 1, "arquivo_teste": c["arquivo_teste"],
            "evidencias_dependencia": "; ".join(c["evidencias"]["externo"][:4] or c["evidencias"]["classe"][:4]),
        }
        linhas = [nova if l["tarefa"] == tid else l for l in linhas]
        registro.append({"tarefa": tid, "antiga": f"{antiga['repo']} {antiga['assinatura']}",
                         "nova": f"{c['repo']} {c['assinatura']}", "motivo": motivo})
        print(tid, "->", c["repo"], c["assinatura"])
    with open(P / "tarefas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0])); w.writeheader(); w.writerows(linhas)
    reg = arq_dir / "registro_substituicoes.json"
    ant = json.loads(reg.read_text(encoding="utf-8")) if reg.exists() else []
    reg.write_text(json.dumps(ant + registro, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
