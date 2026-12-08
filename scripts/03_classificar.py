"""Etapa 3: classifica a dependência contextual de cada candidato (dependencias.py).

Saída: dados/03_classificados.jsonl, com os dados da etapa 2 (inclusive a complexidade
ciclomática calculada com o Lizard) acrescidos da categoria e das evidências.
A seleção das tarefas é feita na etapa 4 (04_selecionar_tarefas.py) e a verificação de compilação,
testes e cobertura >= 80% na etapa 5 (05_compilar_testar_sonar.py).
"""
import json, subprocess, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
import javaparse as jp
import dependencias as dep

RAIZ = Path(__file__).resolve().parents[1]
ENTRADA = RAIZ / "dados" / "02_candidatos.jsonl"
SAIDA = RAIZ / "dados" / "03_classificados.jsonl"


def show(repo, rev):
    r = subprocess.run(["git", "-C", str(repo), "show", rev], capture_output=True)
    return r.stdout if r.returncode == 0 else None


_cache_tipos = {}


def tipos_projeto(repo, commit):
    k = (str(repo), commit)
    if k not in _cache_tipos:
        out = subprocess.run(["git", "-C", str(repo), "ls-tree", "-r", "--name-only", commit],
                             capture_output=True, text=True).stdout
        _cache_tipos[k] = {p.rsplit("/", 1)[-1][:-5] for p in out.splitlines()
                           if p.endswith(".java") and "src/test/" not in p}
    return _cache_tipos[k]


def main():
    vistos = set()
    n = 0
    with open(SAIDA, "w", encoding="utf-8") as out:
        for linha in ENTRADA.read_text(encoding="utf-8").splitlines():
            c = json.loads(linha)
            k = (c["repo"], c["commit"], c["arquivo"], c["classe"], c["metodo"], tuple(c["params"]))
            if k in vistos:
                continue
            vistos.add(k)
            repo = RAIZ / "repos" / c["repo"].replace("/", "__")
            src = show(repo, f"{c['commit']}:{c['arquivo']}")
            if src is None:
                continue
            arv = jp.parse(src)
            alvo = next((m for m in jp.metodos(src) if m["linha_ini"] == c["linha_ini"]
                         and m["nome"] == c["metodo"]), None)
            if alvo is None:
                continue
            cat, evid = dep.classificar(src, arv, alvo["node"], tipos_projeto(repo, c["commit"]))
            c["categoria"] = cat
            c["evidencias"] = evid
            out.write(json.dumps(c, ensure_ascii=False) + "\n")
            n += 1
    print(f"{n} candidatos classificados em {SAIDA}")


if __name__ == "__main__":
    main()
