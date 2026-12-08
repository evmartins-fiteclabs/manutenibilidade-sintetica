"""Classificação de dependência contextual do método (categorias de Corso et al.):
  - autocontido: usa apenas parâmetros, variáveis locais e a biblioteca padrão (JDK);
  - dependente_de_classe: usa campos ou métodos da própria classe;
  - dependente_externo: usa tipos, métodos ou campos de outras classes do projeto,
    de superclasses ou de bibliotecas de terceiros.
Prevalece a categoria mais dependente encontrada. É uma heurística estática
(tree-sitter, sem resolução completa de tipos); a amostra final é revisada à mão.
"""
import re
import javaparse as jp

JAVA_LANG = set("""Object String StringBuilder StringBuffer Math StrictMath System Integer Long
Short Byte Double Float Boolean Character Number Void Class ClassLoader Thread Runnable
Iterable Comparable CharSequence Enum Record Exception RuntimeException Error Throwable
IllegalArgumentException IllegalStateException NullPointerException
UnsupportedOperationException IndexOutOfBoundsException ArrayIndexOutOfBoundsException
StringIndexOutOfBoundsException ClassCastException ArithmeticException
NumberFormatException CloneNotSupportedException InterruptedException
ReflectiveOperationException ClassNotFoundException NoSuchMethodException
NoSuchFieldException IllegalAccessException InstantiationException SecurityException
AssertionError OutOfMemoryError StackOverflowError Override Deprecated
SuppressWarnings FunctionalInterface SafeVarargs AutoCloseable Cloneable Process
ProcessBuilder Runtime ThreadLocal InheritableThreadLocal StackTraceElement Package
Module ModuleLayer ScopedValue StackWalker""".split())

PRIMITIVOS = {"int", "long", "short", "byte", "double", "float", "boolean", "char", "void",
              "var"}
RE_JDK = re.compile(r"^(java|javax|jdk|sun|com\.sun|org\.w3c|org\.xml)\.")


class Contexto:
    def __init__(self, src, arvore_raiz, tipos_projeto, metodo_node):
        self.src = src
        self.tipos_projeto = tipos_projeto
        self.imports = {}           # Nome simples -> nome qualificado
        self.imports_estaticos = {}  # membro -> pacote
        self.wild = []
        for n in arvore_raiz.children:
            if n.type == "import_declaration":
                t = jp.txt(n, src)
                estatico = " static " in t
                nome = t.replace("import", "").replace("static", "").replace(";", "").strip()
                if nome.endswith(".*"):
                    self.wild.append(nome[:-2])
                elif estatico:
                    self.imports_estaticos[nome.rsplit(".", 1)[1]] = nome.rsplit(".", 1)[0]
                else:
                    self.imports[nome.rsplit(".", 1)[1]] = nome
        # classes envolventes: campos, métodos, tipos aninhados e parâmetros de tipo
        self.campos, self.metodos_classe, self.tipos_locais = {}, set(), set()
        self.params_tipo = set()
        p = metodo_node.parent
        while p is not None:
            if p.type in jp.TIPOS_CLASSE:
                nm = p.child_by_field_name("name")
                self.tipos_locais.add(jp.txt(nm, src))
                tp = p.child_by_field_name("type_parameters")
                if tp is not None:
                    for c in tp.named_children:
                        self.params_tipo.add(jp.txt(c.named_children[0], src))
                corpo = p.child_by_field_name("body")
                for c in (corpo.named_children if corpo is not None else []):
                    if c.type in ("field_declaration", "constant_declaration"):
                        t = jp.txt(c.child_by_field_name("type"), src)
                        for d in c.named_children:
                            if d.type == "variable_declarator":
                                self.campos[jp.txt(d.child_by_field_name("name"), src)] = t
                    elif c.type == "method_declaration":
                        self.metodos_classe.add(jp.txt(c.child_by_field_name("name"), src))
                    elif c.type in jp.TIPOS_CLASSE:
                        self.tipos_locais.add(jp.txt(c.child_by_field_name("name"), src))
                    elif c.type == "enum_body_declarations":
                        pass
                if p.type == "record_declaration":
                    ps = p.child_by_field_name("parameters")
                    for c in (ps.named_children if ps is not None else []):
                        nm2 = c.child_by_field_name("name")
                        if nm2 is not None:
                            self.campos[jp.txt(nm2, src)] = jp.txt(c.child_by_field_name("type"), src)
                            self.metodos_classe.add(jp.txt(nm2, src))
                if p.type == "enum_declaration":
                    corpo = p.child_by_field_name("body")
                    for c in (corpo.named_children if corpo is not None else []):
                        if c.type == "enum_constant":
                            self.campos[jp.txt(c.child_by_field_name("name"), src)] = jp.txt(nm, src)
            p = p.parent
        tp = metodo_node.child_by_field_name("type_parameters")
        if tp is not None:
            for c in tp.named_children:
                self.params_tipo.add(jp.txt(c.named_children[0], src))

    def origem_tipo(self, nome):
        """'jdk', 'classe' (a própria/aninhada), 'externo' ou None (primitivo/genérico)."""
        nome = re.sub(r"<.*", "", nome).replace("[]", "").replace("...", "").strip()
        base = nome.split(".")[0]
        if not base or base in PRIMITIVOS or base in self.params_tipo:
            return None
        if base in self.tipos_locais:
            return "classe"
        if base in self.imports:
            return "jdk" if RE_JDK.match(self.imports[base]) else "externo"
        if base in JAVA_LANG:
            return "jdk"
        if base in self.tipos_projeto:
            return "externo"
        if base[:1].isupper():
            # importado por curinga ou do mesmo pacote
            if self.wild and all(RE_JDK.match(w) for w in self.wild):
                return "jdk"
            return "externo"
        return None  # nome qualificado em minúsculas etc.: tratado abaixo


def classificar(src, arvore, metodo_node, tipos_projeto):
    ctx = Contexto(src, arvore.root_node, tipos_projeto, metodo_node)
    evid = {"classe": set(), "externo": set()}
    locais = {}  # nome -> tipo (parâmetros e variáveis locais)
    ps = metodo_node.child_by_field_name("parameters")
    for p in (ps.named_children if ps is not None else []):
        nm = p.child_by_field_name("name")
        t = p.child_by_field_name("type")
        if nm is None:  # spread_parameter
            decl = next((c for c in p.named_children if c.type == "variable_declarator"), None)
            nm = decl.child_by_field_name("name") if decl is not None else None
            t = next((c for c in p.named_children if c.type.endswith("type")
                      or c.type == "type_identifier"), None)
        if nm is not None:
            locais[jp.txt(nm, src)] = jp.txt(t, src) if t is not None else ""
    corpo = metodo_node.child_by_field_name("body")

    pilha = [corpo]
    while pilha:
        n = pilha.pop()
        tp = n.type
        if tp in ("local_variable_declaration",):
            t = jp.txt(n.child_by_field_name("type"), src)
            for d in n.named_children:
                if d.type == "variable_declarator":
                    locais[jp.txt(d.child_by_field_name("name"), src)] = t
        elif tp in ("catch_formal_parameter", "enhanced_for_statement", "lambda_expression",
                    "resource", "instanceof_expression", "type_pattern", "record_pattern"):
            for c in n.named_children:
                if c.type == "identifier" and tp != "lambda_expression":
                    locais.setdefault(jp.txt(c, src), "")
            if tp == "lambda_expression":
                prm = n.child_by_field_name("parameters")
                if prm is not None:
                    for c in ([prm] if prm.type == "identifier" else prm.named_children):
                        nmn = c if c.type == "identifier" else c.child_by_field_name("name")
                        if nmn is not None:
                            locais.setdefault(jp.txt(nmn, src), "")
            nm = n.child_by_field_name("name")
            if nm is not None:
                locais.setdefault(jp.txt(nm, src), "")
        if tp in ("type_identifier", "scoped_type_identifier"):
            o = ctx.origem_tipo(jp.txt(n, src))
            if o == "externo":
                evid["externo"].add("tipo " + jp.txt(n, src))
            if tp == "scoped_type_identifier":
                continue
        elif tp == "method_invocation":
            nome = jp.txt(n.child_by_field_name("name"), src)
            obj = n.child_by_field_name("object")
            if obj is None:
                if nome in ctx.metodos_classe:
                    evid["classe"].add("método " + nome)
                elif nome in ctx.imports_estaticos:
                    if not RE_JDK.match(ctx.imports_estaticos[nome]):
                        evid["externo"].add("import estático " + nome)
                else:
                    evid["externo"].add("método herdado " + nome)
            else:
                ot = jp.txt(obj, src)
                if obj.type == "this":
                    evid["classe"].add("método " + nome)
                elif obj.type == "super":
                    evid["externo"].add("super." + nome)
                elif obj.type == "identifier":
                    if ot in locais:
                        if ctx.origem_tipo(locais[ot]) == "externo":
                            evid["externo"].add(f"{ot}.{nome}")
                    elif ot in ctx.campos:
                        evid["classe"].add("campo " + ot)
                        if ctx.origem_tipo(ctx.campos[ot]) == "externo":
                            evid["externo"].add(f"{ot}.{nome}")
                    else:
                        o = ctx.origem_tipo(ot)
                        if o == "externo":
                            evid["externo"].add(f"{ot}.{nome}")
                        elif o == "classe":
                            evid["classe"].add(f"{ot}.{nome}")
                elif obj.type == "field_access" and jp.txt(obj, src).startswith("this."):
                    campo = jp.txt(obj, src)[5:].split(".")[0]
                    evid["classe"].add("campo " + campo)
                    if ctx.origem_tipo(ctx.campos.get(campo, "")) == "externo":
                        evid["externo"].add(f"{campo}.{nome}")
        elif tp == "field_access":
            t = jp.txt(n, src)
            if t.startswith("this."):
                evid["classe"].add("campo " + t[5:].split(".")[0])
            elif t.startswith("super."):
                evid["externo"].add(t)
        elif tp == "identifier":
            nm = jp.txt(n, src)
            pai = n.parent
            eh_nome_metodo = pai is not None and pai.type == "method_invocation" and \
                pai.child_by_field_name("name") == n
            eh_campo_acessado = pai is not None and pai.type == "field_access" and \
                pai.child_by_field_name("field") == n
            if not eh_nome_metodo and not eh_campo_acessado and nm not in locais:
                if nm in ctx.campos:
                    evid["classe"].add("campo " + nm)
                elif nm in ctx.imports_estaticos and not RE_JDK.match(ctx.imports_estaticos[nm]):
                    evid["externo"].add("import estático " + nm)
        pilha.extend(reversed(n.children))

    if evid["externo"]:
        cat = "dependente_externo"
    elif evid["classe"]:
        cat = "dependente_de_classe"
    else:
        cat = "autocontido"
    return cat, {k: sorted(v) for k, v in evid.items()}
