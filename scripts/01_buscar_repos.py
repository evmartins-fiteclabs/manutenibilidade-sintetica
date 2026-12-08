"""Etapa 1: repositórios candidatos (critérios de Corso et al., 2024).

Busca no GitHub repositórios com linguagem principal Java, >= 500 estrelas e
push dentro da janela; depois mantém só os que têm pom.xml na raiz (Maven).
O critério de >= 80% de Java é aplicado depois, localmente, sobre o clone.

Sem token, a busca do GitHub aceita 10 requisições/min e devolve no máximo
1000 resultados por consulta; por isso a consulta é fatiada por faixa de estrelas.
Se GITHUB_TOKEN estiver definido, é usado (limites maiores).
"""
import json, os, sys, time
from pathlib import Path
import requests

RAIZ = Path(__file__).resolve().parents[1]
CFG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
SAIDA = RAIZ / "dados" / "01_repos.json"

S = requests.Session()
S.headers["Accept"] = "application/vnd.github+json"
S.headers["User-Agent"] = "replication-study-script"
if os.environ.get("GITHUB_TOKEN"):
    S.headers["Authorization"] = f"Bearer {os.environ['GITHUB_TOKEN']}"


def get(url, **params):
    while True:
        r = S.get(url, params=params, timeout=60)
        if r.status_code in (403, 429):
            reset = int(r.headers.get("X-RateLimit-Reset", time.time() + 60))
            espera = max(5, reset - int(time.time()) + 2)
            print(f"  limite de taxa, aguardando {espera}s", flush=True)
            time.sleep(espera)
            continue
        r.raise_for_status()
        return r


def buscar(faixa):
    ini, fim = CFG["janela_commits"]["inicio"], CFG["janela_commits"]["fim"]
    q = f"language:Java stars:{faixa} pushed:>={ini} fork:false archived:false"
    itens, pagina = [], 1
    while True:
        r = get("https://api.github.com/search/repositories", q=q, per_page=100,
                page=pagina, sort="stars", order="desc").json()
        itens += r["items"]
        total = r["total_count"]
        if len(r["items"]) < 100 or len(itens) >= min(total, 1000):
            break
        pagina += 1
        time.sleep(7)
    if total > 1000:
        print(f"  AVISO: faixa {faixa} tem {total} > 1000 resultados; refine a faixa")
    print(f"faixa {faixa}: {len(itens)} de {total}", flush=True)
    return itens


def tem_pom(full_name, branch):
    url = f"https://raw.githubusercontent.com/{full_name}/{branch}/pom.xml"
    try:
        return S.head(url, timeout=30, allow_redirects=True).status_code == 200
    except requests.RequestException:
        return False


def main():
    faixas = ["500..700", "701..1000", "1001..1500", "1501..2500", "2501..5000",
              "5001..10000", ">10000"]
    vistos = {}
    for f in faixas:
        for it in buscar(f):
            vistos[it["full_name"]] = {
                "full_name": it["full_name"], "stars": it["stargazers_count"],
                "default_branch": it["default_branch"], "pushed_at": it["pushed_at"],
                "description": it.get("description") or "", "topics": it.get("topics", []),
            }
        time.sleep(7)
    print(f"{len(vistos)} repositórios Java; verificando pom.xml na raiz...", flush=True)
    maven = []
    for i, r in enumerate(sorted(vistos.values(), key=lambda x: -x["stars"])):
        if tem_pom(r["full_name"], r["default_branch"]):
            maven.append(r)
        if i % 100 == 0:
            print(f"  {i}/{len(vistos)} verificados, {len(maven)} Maven", flush=True)
    SAIDA.parent.mkdir(exist_ok=True)
    SAIDA.write_text(json.dumps(maven, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(maven)} repositórios Maven gravados em {SAIDA}")


if __name__ == "__main__":
    sys.exit(main())
