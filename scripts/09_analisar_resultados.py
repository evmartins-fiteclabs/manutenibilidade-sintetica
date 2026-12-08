"""Etapa 9: consolida os resultados da etapa 5 e do SonarQube e calcula as métricas e
as estatísticas apresentadas no artigo.

- code smells = issues de MAINTAINABILITY (perfil Sonar way comprehensive) com linha
  dentro do método-alvo ou dos métodos auxiliares gerados (intervalo substituído);
  também informa quantos desses seriam contados nos perfis core e extended;
- diff na classe: issues de manutenibilidade da classe inteira que aparecem na versão
  gerada e não na humana (casadas por regra+mensagem), para captar problemas
  registrados fora das linhas modificadas;
- CC do método (Lizard): soma do método-alvo e dos auxiliares gerados (medida principal);
  CC da classe (SonarQube): verificação cruzada;
- conjuntos: compila (as três versões compilam) e plausível (as três passam nos testes).
"""
import csv, json, re, sys
from collections import Counter
from pathlib import Path
import lizard, requests
from scipy import stats

RAIZ = Path(__file__).resolve().parents[1]
P = RAIZ / "estudo"
OUT = P / "resultados"
CRED = json.loads((RAIZ / ".sonar_local.json").read_text())
URL, AUTH = "http://localhost:9000", (CRED["usuario"], CRED["senha"])
CATEGORIA = {"T01": "autocontido", "T02": "autocontido", "T03": "dependente_de_classe",
             "T04": "dependente_externo", "T05": "dependente_de_classe", "T06": "dependente_de_classe",
             "T07": "dependente_externo", "T08": "dependente_externo", "T09": "dependente_externo"}
PERFIS = json.loads(Path(sys.argv[1]).read_text()) if len(sys.argv) > 1 else None


def get(path, **p):
    return requests.get(URL + path, auth=AUTH, params=p).json()


def issues(chave):
    out, pg = [], 1
    while True:
        r = get("/api/issues/search", components=chave, ps=500, p=pg,
                issueStatuses="OPEN,CONFIRMED")
        out += r["issues"]
        if pg * 500 >= r["paging"]["total"]:
            return out
        pg += 1


def manut(i):
    return any(x["softwareQuality"] == "MAINTAINABILITY" for x in i.get("impacts", []))


def medida(chave, m):
    r = get("/api/measures/component", component=chave, metricKeys=m)
    v = r.get("component", {}).get("measures", [])
    return float(v[0]["value"]) if v else None


def trecho(tid, versao, li, lf):
    orig = next((P / "humano").glob(f"{tid}_*.java")).read_text(encoding="utf-8").split("\n")
    if versao == "humano":
        return "\n".join(orig[li - 1:lf])
    if versao == "canario":
        return None
    r = (P / "respostas" / f"{tid}_{versao}.txt").read_text(encoding="utf-8")
    return re.search(r"```[^\n]*\n(.*?)```", r, re.S).group(1).rstrip("\n")


def cc_lizard(txt):
    fs = lizard.analyze_file.analyze_source_code("M.java", "class M {\n" + txt + "\n}").function_list
    return sum(f.cyclomatic_complexity for f in fs), len(fs)


def rank_biserial(x):
    x = [v for v in x if v != 0]
    if not x:
        return 0.0
    rk = stats.rankdata([abs(v) for v in x])
    rp = sum(r for r, v in zip(rk, x) if v > 0); rn = sum(r for r, v in zip(rk, x) if v < 0)
    return (rp - rn) / (rp + rn)


def holm(ps):
    o = sorted(range(len(ps)), key=lambda i: ps[i]); aj, a = [None] * len(ps), 0
    for k, i in enumerate(o):
        a = max(a, min(1, (len(ps) - k) * ps[i])); aj[i] = a
    return aj


def main():
    # consolida as execuções: T01, T02, T03 e T07 foram executadas em arquivos próprios
    SUBST = {"T01", "T02", "T03", "T07"}
    princ = json.loads((OUT / "build_sonar.json").read_text(encoding="utf-8"))
    subst = json.loads((OUT / "build_sonar_subst.json").read_text(encoding="utf-8"))
    subst2 = (json.loads((OUT / "build_sonar_subst2.json").read_text(encoding="utf-8"))
              if (OUT / "build_sonar_subst2.json").exists() else [])
    builds = ([b for b in princ if b["tarefa"] not in SUBST]
              + [b for b in subst if b["tarefa"] in SUBST - {"T03"}]
              + [b for b in subst2 if b["tarefa"] == "T03"])
    cob = (json.loads((OUT / "cobertura_extra.json").read_text(encoding="utf-8"))
           if (OUT / "cobertura_extra.json").exists() else {})
    # cobertura pela suíte do módulo (critério de Corso), só para os métodos da amostra final
    suite = (json.loads((OUT / "cobertura_suite.json").read_text(encoding="utf-8"))
             if (OUT / "cobertura_suite.json").exists() else {})
    suite_final = {"T07": suite.get("T07n", {}).get("cobertura_suite"),
                   "T01": suite.get("T01n", {}).get("cobertura_suite")}
    for b in builds:
        if b["versao"] == "humano" and b.get("cobertura_metodo") is None and cob.get(b["tarefa"]):
            b["cobertura_metodo"] = cob[b["tarefa"]]["cobertura_metodo"]
        if b["versao"] == "humano" and suite_final.get(b["tarefa"]) is not None:
            b["cobertura_metodo"] = max(b.get("cobertura_metodo") or 0, suite_final[b["tarefa"]])
        # categoria pela definição de Corso, após conferência manual (seção 3.2)
        b["categoria"] = CATEGORIA.get(b["tarefa"], b.get("categoria"))
    json.dump(builds, open(OUT / "build_final.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    core =set(PERFIS["Sonar way core"]) if PERFIS else set()
    ext = set(PERFIS["Sonar way extended"]) if PERFIS else set()
    linhas = []
    cache_iss = {}
    for b in builds:
        if b["versao"] == "*":
            continue
        chave = f"p2_{b['tarefa']}_{b['versao']}"
        reg = {k: b.get(k) for k in ("tarefa", "versao", "categoria", "status", "jdk",
                                     "cobertura_metodo")}
        reg["testes"] = json.dumps(b.get("testes")) if b.get("testes") else ""
        reg["erros_compilacao"] = " | ".join(b.get("erros") or [])
        txt = trecho(b["tarefa"], b["versao"], b.get("linha_ini"), b.get("linha_fim")) \
            if b.get("linha_ini") else None
        if txt:
            reg["cc_metodo_lizard"], reg["n_metodos_trecho"] = cc_lizard(txt)
            reg["loc_trecho"] = len([l for l in txt.split("\n") if l.strip()])
        if b.get("sonar_ok"):
            iss = [i for i in issues(chave) if manut(i)]
            cache_iss[(b["tarefa"], b["versao"])] = iss
            dentro = [i for i in iss if b["linha_ini"] <= i.get("line", -1) <= b["linha_fim"]]
            reg.update(
                cc_classe_sonar=medida(chave, "complexity"),
                smells_classe=len(iss),
                smells_trecho=len(dentro),
                smells_trecho_core=sum(i["rule"] in core for i in dentro),
                smells_trecho_extended=sum(i["rule"] in ext for i in dentro),
                regras_trecho="; ".join(sorted(i["rule"] for i in dentro)),
                msgs_trecho=" | ".join(f"{i['rule']}@{i.get('line')}: {i['message']}" for i in dentro),
            )
        linhas.append(reg)
    # diff de issues na classe em relação ao humano (regra+mensagem, multiconjunto)
    for r in linhas:
        h = cache_iss.get((r["tarefa"], "humano")); v = cache_iss.get((r["tarefa"], r["versao"]))
        if h is not None and v is not None and r["versao"] != "humano":
            ch = Counter((i["rule"], i["message"]) for i in h)
            cv = Counter((i["rule"], i["message"]) for i in v)
            novos = cv - ch
            r["smells_classe_novos"] = sum(novos.values())
            r["smells_classe_removidos"] = sum((ch - cv).values())
            r["regras_classe_novas"] = "; ".join(sorted(k[0] for k in novos.elements()))
    campos = sorted({k for r in linhas for k in r}, key=lambda k: list(linhas[0]).index(k)
                    if k in linhas[0] else 99)
    with open(OUT / "resultados_por_versao.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=campos); w.writeheader(); w.writerows(linhas)
    json.dump(linhas, open(OUT / "resultados_por_versao.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)

    # estatísticas nos conjuntos pareados
    por = {(r["tarefa"], r["versao"]): r for r in linhas}
    tarefas = sorted({r["tarefa"] for r in linhas})
    rel = []
    for nome, ok in (("compila", {"plausivel", "incorreta", "sem_testes"}), ("plausivel", {"plausivel"})):
        conj = [t for t in tarefas if all(por.get((t, g), {}).get("status") in ok
                                           for g in ("humano", "claude", "gemini"))]
        rel.append(f"\n## Conjunto {nome}: {len(conj)} tarefas {conj}")
        for met in ("cc_metodo_lizard", "cc_classe_sonar", "smells_trecho", "loc_trecho"):
            vals = {g: [por[(t, g)].get(met) for t in conj] for g in ("humano", "claude", "gemini")}
            if not conj or any(v is None for vs in vals.values() for v in vs):
                rel.append(f"- {met}: sem dados completos"); continue
            med = {g: sorted(v)[len(v) // 2] if len(v) % 2 else sum(sorted(v)[len(v)//2-1:len(v)//2+1]) / 2
                   for g, v in vals.items()}
            linha = f"- {met}: mediana H/C/G = {med['humano']}/{med['claude']}/{med['gemini']}"
            if len(conj) >= 3:
                try:
                    fr = stats.friedmanchisquare(*vals.values())
                    linha += f"; Friedman chi2={fr.statistic:.2f} p={fr.pvalue:.3f}"
                except Exception as e:
                    linha += f"; Friedman n/a ({e.__class__.__name__})"
                comps, ps, rs = [("claude", "humano"), ("gemini", "humano"), ("gemini", "claude")], [], []
                for a, bb in comps:
                    d = [x - y for x, y in zip(vals[a], vals[bb])]
                    try:
                        ps.append(stats.wilcoxon(d, zero_method="wilcox").pvalue)
                    except ValueError:
                        ps.append(1.0)
                    rs.append(rank_biserial(d))
                    cnt = (sum(x > 0 for x in d), sum(x == 0 for x in d), sum(x < 0 for x in d))
                    linha += f"\n    {a}x{bb}: maior/igual/menor={cnt} r={rs[-1]:+.2f}"
                linha += f"\n    p Holm = {[round(p, 3) for p in holm(ps)]}"
            rel.append(linha)
    rel.append("\n## QP3: diferença de CC do método (modelo - humano) por categoria")
    for nome, ok in (("compila", {"plausivel", "incorreta", "sem_testes"}), ("plausivel", {"plausivel"})):
        rel.append(f"\n### conjunto {nome}")
        for cat in ("autocontido", "dependente_de_classe", "dependente_externo"):
            for g in ("claude", "gemini"):
                ds = sorted(por[(t, g)]["cc_metodo_lizard"] - por[(t, "humano")]["cc_metodo_lizard"]
                            for t in tarefas if por.get((t, "humano"), {}).get("categoria") == cat
                            and por.get((t, g), {}).get("status") in ok
                            and por.get((t, "humano"), {}).get("status") in ok)
                if ds:
                    n = len(ds)
                    m = ds[n // 2] if n % 2 else (ds[n // 2 - 1] + ds[n // 2]) / 2
                    rel.append(f"- {cat} {g}: n={n} mediana={m} maior/igual/menor="
                               f"{(sum(d > 0 for d in ds), sum(d == 0 for d in ds), sum(d < 0 for d in ds))}")
                else:
                    rel.append(f"- {cat} {g}: n=0")
    (OUT / "estatisticas.md").write_text("\n".join(rel), encoding="utf-8")
    print("\n".join(rel))


if __name__ == "__main__":
    main()
