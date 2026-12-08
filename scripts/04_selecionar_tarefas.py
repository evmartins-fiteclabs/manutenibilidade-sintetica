"""Etapa 4: seleção das tarefas e geração dos prompts.

Seleciona N métodos da etapa 3 na proporção 25/30/45 por categoria, excluindo
possíveis assinaturas alteradas, priorizando estrelas, projetos distintos e
variedade de complexidade, e preferindo classes de até MAX_LINHAS linhas (para caber
na janela das interfaces de chat). Gera, para cada tarefa, o prompt: a classe com o
corpo do método removido, seguida da instrução definida em config.json.
"""
import csv, json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import javaparse as jp

RAIZ = Path(__file__).resolve().parents[1]
CFG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
QUOTA = {"autocontido": 2, "dependente_de_classe": 3, "dependente_externo": 4}
MAX_LINHAS = 400
# coleções de padrões/exemplos, descartadas como em Corso et al.
EXCLUIR = {"iluwatar/java-design-patterns", "TheAlgorithms/Java"}


def show(repo, rev):
    return subprocess.run(["git", "-C", str(repo), "show", rev], capture_output=True).stdout


def faixa_cc(cc):
    return 0 if cc <= 2 else 1 if cc <= 4 else 2 if cc <= 9 else 3


def main():
    cands = [json.loads(l) for l in
             (RAIZ / "dados" / "03_classificados.jsonl").read_text(encoding="utf-8").splitlines()]
    cands = [c for c in cands if not c["sobrecarga_alterada"] and c["cc_lizard"]
             and c["repo"] not in EXCLUIR]
    for c in cands:
        repo = RAIZ / "repos" / c["repo"].replace("/", "__")
        c["_src"] = show(repo, f"{c['commit']}:{c['arquivo']}")
        c["_linhas"] = c["_src"].count(b"\n") + 1
        m = next((m for m in jp.metodos(c["_src"]) if m["linha_ini"] == c["linha_ini"]
                  and m["nome"] == c["metodo"]), None)
        # corpo com >= 4 linhas (evita getters triviais que só chegam a 5 linhas
        # contando anotações)
        c["_corpo"] = (m["corpo"].end_point[0] - m["corpo"].start_point[0] + 1) if m else 0
    cands = [c for c in cands if c["_linhas"] <= MAX_LINHAS and c["_corpo"] >= 4]
    escolhidos, repos_usados = [], set()
    for cat, q in QUOTA.items():
        pool = sorted([c for c in cands if c["categoria"] == cat], key=lambda c: -c["stars"])
        faixas_usadas = []
        while len([e for e in escolhidos if e["categoria"] == cat]) < q and pool:
            # prefere projeto ainda não usado e faixa de complexidade ainda não coberta
            pool.sort(key=lambda c: (c["repo"] in repos_usados,
                                     faixas_usadas.count(faixa_cc(c["cc_lizard"])), -c["stars"]))
            c = pool.pop(0)
            escolhidos.append(c)
            repos_usados.add(c["repo"])
            faixas_usadas.append(faixa_cc(c["cc_lizard"]))
    pasta = RAIZ / "estudo"
    (pasta / "prompts").mkdir(parents=True, exist_ok=True)
    (pasta / "respostas").mkdir(exist_ok=True)
    (pasta / "humano").mkdir(exist_ok=True)
    linhas_csv = []
    for i, c in enumerate(escolhidos, 1):
        tid = f"T{i:02d}"
        src = c["_src"]
        m = next(m for m in jp.metodos(src) if m["linha_ini"] == c["linha_ini"]
                 and m["nome"] == c["metodo"])
        corpo = m["corpo"]
        entrada = src[:corpo.start_byte] + b"{\n    }" + src[corpo.end_byte:]
        nome_cls = c["arquivo"].rsplit("/", 1)[-1]
        assin = c["assinatura"]
        prompt = CFG["prompt"].format(signature=assin)
        texto = entrada.decode("utf-8", "replace").rstrip() + "\n\n" + prompt + "\n"
        (pasta / "prompts" / f"{tid}.txt").write_text(texto, encoding="utf-8")
        (pasta / "humano" / f"{tid}_{nome_cls}").write_bytes(src)
        for mod in ("claude", "gemini"):
            arq = pasta / "respostas" / f"{tid}_{mod}.txt"
            if not arq.exists():
                arq.write_text("", encoding="utf-8")
        linhas_csv.append({
            "tarefa": tid, "categoria": c["categoria"], "repo": c["repo"], "estrelas": c["stars"],
            "commit": c["commit"], "data_commit": c["data"], "arquivo": c["arquivo"],
            "linha_ini": c["linha_ini"], "linha_fim": c["linha_fim"], "assinatura": assin,
            "loc_humano": c["loc"], "cc_lizard_humano": c["cc_lizard"],
            "linhas_classe": c["_linhas"], "arquivo_teste": c["arquivo_teste"],
            "evidencias_dependencia": "; ".join(c["evidencias"]["externo"][:4]
                                                or c["evidencias"]["classe"][:4]),
        })
    with open(pasta / "tarefas.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas_csv[0]))
        w.writeheader(); w.writerows(linhas_csv)
    with open(pasta / "registro_geracoes.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow(["tarefa", "modelo_chat", "modelo_exibido_na_interface", "data_hora",
                    "conversa_nova(s/n)", "observacoes"])
        for l in linhas_csv:
            for mod in ("claude", "gemini"):
                w.writerow([l["tarefa"], mod, "", "", "", ""])
    for l in linhas_csv:
        print(l["tarefa"], l["categoria"].ljust(22), l["repo"].ljust(32), l["assinatura"][:70],
              "CC", l["cc_lizard_humano"], "linhas", l["linhas_classe"])


if __name__ == "__main__":
    main()
