"""Utilidades de análise de Java com tree-sitter (suporta sintaxe moderna)."""
import re
import tree_sitter_java as tsj
from tree_sitter import Language, Parser

JAVA = Language(tsj.language())
PARSER = Parser(JAVA)

TIPOS_CLASSE = {"class_declaration", "enum_declaration", "record_declaration",
                "interface_declaration"}


def parse(src: bytes):
    return PARSER.parse(src)


def txt(n, src):
    return src[n.start_byte:n.end_byte].decode("utf-8", "replace")


def caminho_classe(n, src):
    nomes = []
    p = n.parent
    while p is not None:
        if p.type in TIPOS_CLASSE:
            nm = p.child_by_field_name("name")
            if nm is not None:
                nomes.append(txt(nm, src))
        p = p.parent
    return ".".join(reversed(nomes))


def tipos_parametros(m, src):
    ps = m.child_by_field_name("parameters")
    tipos = []
    if ps is None:
        return tipos
    for p in ps.named_children:
        if p.type in ("formal_parameter", "spread_parameter"):
            t = p.child_by_field_name("type")
            if t is None:  # spread_parameter
                t = next((c for c in p.named_children if c.type.endswith("type")
                          or c.type == "type_identifier"), None)
            s = re.sub(r"\s+", "", txt(t, src)) if t is not None else "?"
            s = re.sub(r"<.*>", "", s)  # apaga genéricos para casar assinaturas
            if p.type == "spread_parameter":
                s += "..."
            tipos.append(s)
    return tipos


def javadoc_de(m, src):
    """Comentário /** ... */ imediatamente antes do método (ignorando anotações,
    que em tree-sitter ficam dentro dos modificadores)."""
    prev = m.prev_named_sibling
    if prev is not None and prev.type == "block_comment":
        t = txt(prev, src)
        if t.startswith("/**"):
            # só aceita se não houver código entre o comentário e o método
            entre = src[prev.end_byte:m.start_byte].decode("utf-8", "replace")
            if entre.strip() == "":
                return prev
    return None


def metodos(src: bytes):
    """Lista de dicionários, um por method_declaration com corpo."""
    arv = parse(src)
    out = []
    pilha = [arv.root_node]
    while pilha:
        n = pilha.pop()
        if n.type == "method_declaration":
            corpo = n.child_by_field_name("body")
            nome = txt(n.child_by_field_name("name"), src)
            cls = caminho_classe(n, src)
            jd = javadoc_de(n, src)
            out.append({
                "node": n, "nome": nome, "classe": cls,
                "params": tipos_parametros(n, src),
                "tem_corpo": corpo is not None,
                "javadoc": jd,
                "linha_ini": n.start_point[0] + 1, "linha_fim": n.end_point[0] + 1,
                "corpo": corpo,
            })
        pilha.extend(n.children)
    return out


def chave(m):
    return (m["classe"], m["nome"], tuple(m["params"]))


def assinatura(m, src):
    """Texto da declaração até antes do corpo, sem anotações, em uma linha."""
    n = m["node"]
    corpo = m["corpo"]
    ini = n.start_byte
    mods = next((c for c in n.children if c.type == "modifiers"), None)
    partes = []
    if mods is not None:
        for c in mods.children:
            if c.type not in ("marker_annotation", "annotation", "line_comment",
                              "block_comment"):
                partes.append(txt(c, src))
        ini = mods.end_byte
    resto = src[ini:corpo.start_byte].decode("utf-8", "replace")
    s = " ".join(partes + [resto.strip()])
    return re.sub(r"\s+", " ", s).strip()
