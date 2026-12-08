"""Etapa 2: métodos elegíveis (critérios de Corso et al., 2024).

Para cada repositório Maven da etapa 1:
  - clona só o histórico desde o início da janela (sem working tree);
  - exige >= 80% de Java entre os arquivos de código do HEAD;
  - percorre commits sem merge da janela com >= 5 linhas adicionadas;
  - em cada .java de src/main alterado, encontra métodos novos (assinatura que não
    existia antes no arquivo e não foi removida de outro arquivo no mesmo commit,
    para descartar movimentações), com JavaDoc, corpo e >= 5 linhas;
  - exige classe de teste correspondente em src/test no commit;
  - calcula a complexidade ciclomática do método com o Lizard.
Repositórios sem candidatos são apagados para economizar disco.
Saída: dados/02_candidatos.jsonl (um método por linha).
"""
import json, os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, timedelta
from pathlib import Path

import lizard
sys.path.insert(0, str(Path(__file__).parent))
import javaparse as jp

RAIZ = Path(__file__).resolve().parents[1]
CFG = json.loads((RAIZ / "config.json").read_text(encoding="utf-8"))
CRIT = CFG["criterios_corso"]
REPOS_DIR = RAIZ / "repos"
SAIDA = RAIZ / "dados" / "02_candidatos.jsonl"
FEITOS = RAIZ / "dados" / "02_processados.jsonl"

EXT_CODIGO = {".java": "java", ".kt": "o", ".scala": "o", ".groovy": "o", ".js": "o",
              ".ts": "o", ".tsx": "o", ".jsx": "o", ".py": "o", ".c": "o", ".cc": "o",
              ".cpp": "o", ".h": "o", ".hpp": "o", ".go": "o", ".rb": "o", ".rs": "o",
              ".cs": "o", ".php": "o", ".swift": "o", ".m": "o", ".clj": "o"}
RE_MAIN = re.compile(r"(^|/)src/main/java/.+\.java$")


def git(repo, *args, check=True):
    r = subprocess.run(["git", "-C", str(repo), *args], capture_output=True,
                       text=False, check=False)
    if check and r.returncode != 0:
        raise RuntimeError(r.stderr.decode("utf-8", "replace")[:500])
    return r.stdout


def clonar(full_name):
    destino = REPOS_DIR / full_name.replace("/", "__")
    if destino.exists():
        return destino
    desde = (date.fromisoformat(CFG["janela_commits"]["inicio"]) - timedelta(days=30))
    r = subprocess.run(["git", "clone", "--quiet", "--bare", "--single-branch",
                        f"--shallow-since={desde.isoformat()}",
                        f"https://github.com/{full_name}.git", str(destino)],
                       capture_output=True, text=True)
    if r.returncode != 0:
        shutil.rmtree(destino, ignore_errors=True)
        raise RuntimeError("clone falhou: " + r.stderr[:300])
    return destino


def fracao_java(repo):
    tot = java = 0
    for linha in git(repo, "ls-tree", "-r", "-l", "HEAD").decode("utf-8", "replace").splitlines():
        meta, caminho = linha.split("\t", 1)
        partes = meta.split()
        if partes[1] != "blob" or partes[3] == "-":
            continue
        ext = os.path.splitext(caminho)[1].lower()
        if ext in EXT_CODIGO:
            tam = int(partes[3])
            tot += tam
            if EXT_CODIGO[ext] == "java":
                java += tam
    return java / tot if tot else 0.0


def arquivos_teste(repo, commit):
    saida = git(repo, "ls-tree", "-r", "--name-only", commit).decode("utf-8", "replace")
    return [p for p in saida.splitlines() if "/src/test/" in "/" + p and p.endswith(".java")]


def teste_da_classe(testes, caminho_main, classe_topo):
    pacote_dir = caminho_main.split("src/main/java/", 1)[1].rsplit("/", 1)[0] \
        if "/" in caminho_main.split("src/main/java/", 1)[1] else ""
    nomes = {f"{classe_topo}Test.java", f"{classe_topo}Tests.java",
             f"Test{classe_topo}.java", f"{classe_topo}IT.java"}
    mesmos = [t for t in testes if t.rsplit("/", 1)[-1] in nomes]
    # prefere o do mesmo pacote
    mesmo_pacote = [t for t in mesmos if t.endswith(f"{pacote_dir}/{t.rsplit('/', 1)[-1]}")]
    return (mesmo_pacote or mesmos or [None])[0]


def show(repo, rev_path):
    r = subprocess.run(["git", "-C", str(repo), "show", rev_path], capture_output=True)
    return r.stdout if r.returncode == 0 else None


def processar(repo_info):
    nome = repo_info["full_name"]
    repo = clonar(nome)
    fj = fracao_java(repo)
    res = {"full_name": nome, "fracao_java": round(fj, 3), "candidatos": 0}
    if fj < CRIT["fracao_java_min"]:
        shutil.rmtree(repo, ignore_errors=True)
        res["motivo"] = "fracao_java"
        return res, []
    ini, fim = CFG["janela_commits"]["inicio"], CFG["janela_commits"]["fim"]
    log = git(repo, "log", "--no-merges", f"--since={ini}T00:00:00Z",
              f"--until={fim}T23:59:59Z", "--format=@@%H %P %cI", "--numstat",
              "HEAD").decode("utf-8", "replace")
    commits = []
    for bloco in log.split("@@")[1:]:
        linhas = bloco.strip().splitlines()
        cab = linhas[0].split()
        h, pais, data = cab[0], cab[1:-1], cab[-1]
        add, arqs = 0, []
        for l in linhas[1:]:
            p = l.split("\t")
            if len(p) == 3 and p[0].isdigit():
                add += int(p[0])
                arqs.append(p[2])
        if len(pais) == 1 and add >= CRIT["linhas_adicionadas_commit_min"]:
            commits.append((h, pais[0], data, arqs))
    cands = []
    for h, pai, data, arqs in commits:
        java_main = [a for a in arqs if RE_MAIN.search(a) and "=>" not in a]
        if not java_main:
            continue
        removidos, novos = set(), []
        for a in [x for x in arqs if x.endswith(".java") and "=>" not in x]:
            antes = show(repo, f"{pai}:{a}") or b""
            depois = show(repo, f"{h}:{a}")
            ka = {jp.chave(m)[1:] for m in jp.metodos(antes)} if antes else set()
            if depois is None:
                removidos |= ka
                continue
            md = jp.metodos(depois)
            kd = {jp.chave(m)[1:] for m in md}
            removidos |= (ka - kd)
            if a not in java_main:
                continue
            ma = jp.metodos(antes) if antes else []
            chaves_antes = {jp.chave(m) for m in ma}
            nomes_antes = {(m["classe"], m["nome"]) for m in ma}
            for m in md:
                if jp.chave(m) in chaves_antes or not m["tem_corpo"] or m["javadoc"] is None:
                    continue
                if m["linha_fim"] - m["linha_ini"] + 1 < CRIT["linhas_metodo_min"]:
                    continue
                m["sobrecarga_alterada"] = (m["classe"], m["nome"]) in nomes_antes
                novos.append((a, depois, m))
        if not novos:
            continue
        testes = None
        for a, src, m in novos:
            if jp.chave(m)[1:] in removidos:
                continue  # método movido de outro arquivo, não é novo
            if testes is None:
                testes = arquivos_teste(repo, h)
            topo = m["classe"].split(".")[0]
            teste = teste_da_classe(testes, a, topo)
            if teste is None:
                continue
            codigo = jp.txt(m["node"], src)
            fn = lizard.analyze_file.analyze_source_code("M.java", "class M {\n" + codigo + "\n}")
            cc = max((f.cyclomatic_complexity for f in fn.function_list), default=None)
            cands.append({
                "repo": nome, "stars": repo_info["stars"], "commit": h, "data": data,
                "arquivo": a, "classe": m["classe"], "metodo": m["nome"],
                "params": m["params"], "assinatura": jp.assinatura(m, src),
                "linha_ini": m["linha_ini"], "linha_fim": m["linha_fim"],
                "javadoc_ini": m["javadoc"].start_point[0] + 1,
                "loc": m["linha_fim"] - m["linha_ini"] + 1,
                "cc_lizard": cc, "arquivo_teste": teste,
                # nome já existia na classe com outros parâmetros: pode ser assinatura
                # alterada, e não método novo; revisar manualmente se amostrado
                "sobrecarga_alterada": m["sobrecarga_alterada"],
            })
    res["candidatos"] = len(cands)
    if not cands:
        shutil.rmtree(repo, ignore_errors=True)
        res["motivo"] = "sem_candidatos"
    return res, cands


def main():
    repos = json.loads((RAIZ / "dados" / "01_repos.json").read_text(encoding="utf-8"))
    REPOS_DIR.mkdir(exist_ok=True)
    feitos = set()
    if FEITOS.exists():
        feitos = {json.loads(l)["full_name"] for l in FEITOS.read_text(encoding="utf-8").splitlines()}
    # ATE=N limita aos N primeiros em ordem de estrelas (funil contíguo e reproduzível)
    pend = [r for r in repos[:int(os.environ.get("ATE", len(repos)))] if r["full_name"] not in feitos]
    print(f"{len(pend)} repositórios a processar ({len(feitos)} já feitos)", flush=True)
    with ThreadPoolExecutor(max_workers=int(os.environ.get("TRABALHADORES", "6"))) as ex, \
            open(SAIDA, "a", encoding="utf-8") as fc, open(FEITOS, "a", encoding="utf-8") as ff:
        futs = {ex.submit(processar, r): r for r in pend}
        for i, f in enumerate(as_completed(futs), 1):
            r = futs[f]
            try:
                res, cands = f.result()
            except Exception as e:  # registra e segue
                res, cands = {"full_name": r["full_name"], "erro": str(e)[:300]}, []
            for c in cands:
                fc.write(json.dumps(c, ensure_ascii=False) + "\n")
            ff.write(json.dumps(res, ensure_ascii=False) + "\n")
            fc.flush(); ff.flush()
            print(f"[{i}/{len(pend)}] {r['full_name']}: {res.get('candidatos', 0)} "
                  f"{res.get('motivo', res.get('erro', ''))}", flush=True)


if __name__ == "__main__":
    main()
