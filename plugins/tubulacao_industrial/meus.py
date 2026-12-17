# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca do usuário: equipamentos, peças, instrumentos e suportes modelados ou importados.

Cada item é um dict (mm) com malha de triângulos e conexões no referencial próprio:
  equip         origem no centro da base, Z para cima; conexões = bocais
  linha/instr   origem no meio, +X da 1ª para a 2ª conexão (sentido do fluxo)
  tomada        origem na base, +Z afastando-se do tubo
  suporte       origem na face onde o tubo apoia, +Z para cima
O item é registrado nos catálogos do plugin, e uma cópia vai dentro do projeto que o usa. Editar um item grava com
identificador novo: projetos antigos continuam com a cópia que têm. Python puro (sem Qt).
"""
from __future__ import annotations

import gzip
import json
import logging
import math
import os
import re
import shutil
import uuid

from . import equip as E
from . import tabelas as T
from .modelo import add, cross, dot, mul, sub, unit, vlen

log = logging.getLogger("tubulacaobim.biblioteca")

DIR = os.path.join(os.path.dirname(T.DADOS), "biblioteca")
GRUPO = "Minha biblioteca"
TIPOS = {"equip": "Equipamento", "linha": "Peça em linha (válvula, filtro…)", "instr_linha": "Instrumento em linha",
         "tomada": "Instrumento de tomada", "suporte": "Suporte"}
FUNCOES = {"": "Sem função na simulação", "bomba": "Bomba (N1 sucção, N2 descarga)", "tanque": "Tanque ou vaso"}
N_CONEXOES = {"equip": (1, 40), "linha": (2, 2), "instr_linha": (2, 2), "tomada": (1, 1), "suporte": (1, 1)}
MAX_TRI, AVISO_TRI = 200_000, 50_000
CINZA = (0.62, 0.66, 0.72)
_ID = re.compile(r"^[0-9a-f]{10}$")
DEFS: dict = {}                    # chave no catálogo -> item


def novo_id() -> str:
    return uuid.uuid4().hex[:10]


def _num(v) -> float:
    f = float(v)
    if not math.isfinite(f) or abs(f) > 1e7:
        raise ValueError("coordenada fora do intervalo")
    return f


def validar(d: dict) -> dict:
    """Confere um item vindo de disco, de um projeto ou de arquivo baixado. Levanta ValueError."""
    try:
        if not _ID.match(d["id"]) or d["tipo"] not in TIPOS or d.get("funcao", "") not in FUNCOES:
            raise ValueError("identificação inválida")
        if not str(d["nome"]).strip():
            raise ValueError("o item precisa de um nome")
        if not re.match(r"^[A-Z]{1,6}$", d["prefixo"]):
            raise ValueError("o prefixo da tag deve ter de 1 a 6 letras maiúsculas")
        v, f, c = d["malha"]["v"], d["malha"]["f"], d["malha"]["c"]
        if not f or len(f) > MAX_TRI:
            raise ValueError("o modelo precisa ter de 1 a %d triângulos (tem %d)" % (MAX_TRI, len(f)))
        for p in v:
            _num(p[0]), _num(p[1]), _num(p[2])
        if any(not all(0 <= int(i) < len(v) for i in t[:3]) or not 0 <= int(t[3]) < len(c) for t in f):
            raise ValueError("malha inconsistente")
        lo, hi = N_CONEXOES[d["tipo"]]
        con = d["conexoes"]
        if not lo <= len(con) <= hi:
            raise ValueError("%s precisa de %s" % (TIPOS[d["tipo"]].split(" (")[0],
                                                   "%d conexão(ões)" % lo if lo == hi else "ao menos 1 conexão"))
        if len({k["nome"] for k in con}) != len(con):
            raise ValueError("há conexões com o mesmo nome")
        for k in con:
            [_num(x) for x in k["pos"]]
            if vlen([_num(x) for x in k["dir"]]) < 0.5:
                raise ValueError("direção de conexão inválida")
            if k["nps"] not in E.NPS_ORDEM:
                raise ValueError("diâmetro desconhecido: %s" % k["nps"])
        if d["tipo"] in ("linha", "instr_linha") and not _num(d["ftf"]) > 1.0:
            raise ValueError("as duas conexões estão no mesmo ponto")
    except (KeyError, TypeError, IndexError) as e:
        raise ValueError("item de biblioteca incompleto (%s)" % e) from e
    return d


# ------------------------------------------------------------------ geometria
def caixa_de(tris):
    pts = [p for t in tris for p in t[:3]]
    return [min(p[i] for p in pts) for i in range(3)], [max(p[i] for p in pts) for i in range(3)]


def _indexar(tris):
    """[(p0, p1, p2, cor)] -> (vértices soldados, faces [i, j, k, cor], cores)."""
    v, vi, c, ci, f = [], {}, [], {}, []
    for p0, p1, p2, cor in tris:
        ids = []
        for p in (p0, p1, p2):
            k = (round(p[0], 2), round(p[1], 2), round(p[2], 2))
            if k not in vi:
                vi[k] = len(v)
                v.append(list(k))
            ids.append(vi[k])
        if len(set(ids)) < 3:
            continue                                      # triângulo degenerado
        k = tuple(round(float(x), 3) for x in (cor or CINZA)[:3])
        if k not in ci:
            ci[k] = len(c)
            c.append(list(k))
        f.append(ids + [ci[k]])
    return v, f, c


def _normal_tri(p):
    return cross(sub(p[1], p[0]), sub(p[2], p[0]))


def regiao_plana(tris, indice, tol=0.995):
    """Face «clicada»: junta os triângulos vizinhos no mesmo plano. -> (centro, normal unitária, índices)."""
    chave = lambda p: (round(p[0], 1), round(p[1], 1), round(p[2], 1))
    arestas = {}
    for i, t in enumerate(tris):
        ks = [chave(p) for p in t[:3]]
        for a in range(3):
            arestas.setdefault(frozenset((ks[a], ks[(a + 1) % 3])), []).append(i)
    n0 = unit(_normal_tri(tris[indice]))
    vistos, fila = {indice}, [indice]
    while fila:
        ks = [chave(p) for p in tris[fila.pop()][:3]]
        for a in range(3):
            for j in arestas[frozenset((ks[a], ks[(a + 1) % 3]))]:
                n = _normal_tri(tris[j])
                if j not in vistos and vlen(n) > 1e-9 and dot(unit(n), n0) > tol:
                    vistos.add(j)
                    fila.append(j)
    area, soma = 0.0, (0.0, 0.0, 0.0)
    for i in vistos:
        t = tris[i]
        a = vlen(_normal_tri(t)) / 2.0
        area += a
        soma = add(soma, mul(add(add(t[0], t[1]), t[2]), a / 3.0))
    return mul(soma, 1.0 / area), n0, vistos


def montar_item(dados, tris, conexoes):
    """``dados`` (nome, tipo, prefixo…) + triângulos e conexões em coordenadas quaisquer (mm) -> item validado,
    com tudo levado ao referencial próprio do tipo."""
    d = dict(dados)
    tipo = d["tipo"]
    if not tris:
        raise ValueError("o modelo não tem faces")
    con = [dict(c, dir=list(unit(c["dir"]))) for c in conexoes]
    lo, hi = N_CONEXOES[tipo]
    if not lo <= len(con) <= hi:
        raise ValueError("marque %s" % ("%d conexão(ões)" % lo if lo == hi else "ao menos 1 conexão"))
    ex, ey, ez = (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)
    if tipo == "equip":
        mn, mx = caixa_de(tris)
        o = ((mn[0] + mx[0]) / 2.0, (mn[1] + mx[1]) / 2.0, mn[2])
    elif tipo in ("linha", "instr_linha"):
        a, b = tuple(con[0]["pos"]), tuple(con[1]["pos"])
        d["ftf"] = vlen(sub(b, a))
        if d["ftf"] <= 1.0:
            raise ValueError("as duas conexões estão no mesmo ponto")
        ex = unit(sub(b, a))
        if dot(con[0]["dir"], ex) > -0.9 or dot(con[1]["dir"], ex) < 0.9:
            raise ValueError("as duas conexões precisam estar alinhadas, uma de costas para a outra")
        ref = ez if abs(ex[2]) < 0.95 else (1.0, 0.0, 0.0)
        ez = unit(sub(ref, mul(ex, dot(ref, ex))))
        ey = cross(ez, ex)
        o = mul(add(a, b), 0.5)
    else:
        o = tuple(con[0]["pos"])
        ez = mul(con[0]["dir"], -1.0) if tipo == "tomada" else tuple(con[0]["dir"])
        ref = (1.0, 0.0, 0.0) if abs(ez[0]) < 0.95 else (0.0, 1.0, 0.0)
        ex = unit(sub(ref, mul(ez, dot(ref, ez))))
        ey = cross(ez, ex)

    def loc(p):
        q = sub(p, o)
        return (dot(q, ex), dot(q, ey), dot(q, ez))

    locais = [(loc(t[0]), loc(t[1]), loc(t[2]), t[3]) for t in tris]
    v, f, c = _indexar(locais)
    d["malha"] = dict(v=v, f=f, c=c)
    d["conexoes"] = [dict(k, pos=list(loc(k["pos"])), dir=[dot(k["dir"], ex), dot(k["dir"], ey), dot(k["dir"], ez)])
                     for k in con]
    mn, mx = caixa_de(locais)
    d["tam"] = [mx[i] - mn[i] for i in range(3)]
    d.setdefault("id", novo_id())
    return validar(d)


def triangulos(d):
    v, f, c = d["malha"]["v"], d["malha"]["f"], d["malha"]["c"]
    return [(tuple(v[i]), tuple(v[j]), tuple(v[k]), tuple(c[n])) for i, j, k, n in f]


def pintar(m, d, fn):
    """Acrescenta a malha do item à ``Malha`` do plugin; ``fn`` leva do referencial do item ao destino."""
    v = [fn(p) for p in d["malha"]["v"]]
    c = d["malha"]["c"]
    for i, j, k, n in d["malha"]["f"]:
        m.f.append(([v[i], v[j], v[k]], None, tuple(c[n])))
    m.macia = True


def eixos_em(m, d, origem, x, z):
    y = cross(z, x)
    pintar(m, d, lambda p: add(origem, add(add(mul(x, p[0]), mul(y, p[1])), mul(z, p[2]))))


# ------------------------------------------------------------------ registro nos catálogos
def chave(d) -> str:
    if d["tipo"] == "equip":
        return {"bomba": "BOMBA_U_", "tanque": "TANQUE_U_"}.get(d.get("funcao", ""), "EQ_U_") + d["id"]
    return "U_" + d["id"]


def cid(d) -> str:
    """Identificador usado nas paletas e ferramentas de inserção."""
    k = chave(d)
    return {"instr_linha": "INS_", "tomada": "INS_", "suporte": "SUP_"}.get(d["tipo"], "") + k


def _construtor(c):
    d = c.eq.get("modelo") or DEFS[c.eq["tipo"]]
    s = c.s
    pintar(c.m, d, lambda p: (p[0] * s, p[1] * s, p[2] * s))
    for k in d["conexoes"]:
        ov = (c.eq.get("bocais_ov") or {}).get(k["nome"], {})
        r = c._row(k["nps"], k["nome"])
        c.bocais.append(dict(nome=k["nome"], desc=k.get("desc") or k["nome"], pos=mul(k["pos"], s), dir=unit(k["dir"]),
                             nps=r["nps"], dn=r["dn"], de=r["de"], classe=ov.get("classe") or k.get("classe") or c.eq["classe"],
                             row=r["id"], tag=("%s-%s" % (c.eq["tag"], k["nome"])) if c.eq.get("tag") else ""))


def _grupo(lista, item):
    for nome, ids in lista:
        if nome == GRUPO:
            if item not in ids:
                ids.append(item)
            return
    lista.append((GRUPO, [item]))


def registrar(d) -> str:
    """Põe o item nos catálogos (uma vez). Devolve a chave."""
    from . import fluxograma as F
    from . import paleta as P
    from . import rede as R
    from . import visual as V
    validar(d)
    k = chave(d)
    if k in DEFS:
        return k
    DEFS[k] = d
    nome, desc = d["nome"].strip(), (d.get("descricao") or d["nome"]).strip()
    tipo = d["tipo"]
    if tipo == "equip":
        tam = d.get("tam") or [1000.0, 1000.0, 1000.0]
        E.EQUIPAMENTOS[k] = dict(
            nome=nome, pref=d["prefixo"], grupo=GRUPO, descricao=desc, norma=d.get("norma") or "Modelo do usuário",
            nr13="Verificar", aplicacao=desc, editaveis=("escala",), escala=1.0, D=max(tam[0], tam[1]), L=tam[2],
            bocais=" · ".join("%s %s" % (c["nome"], c.get("desc", "")) for c in d["conexoes"]), usuario=d)
        E.DN_PROC_PADRAO[k] = d["conexoes"][0]["nps"]
        E._CONSTRUTORES[k] = _construtor
        E.IFC[k] = {"bomba": "IfcPump", "tanque": "IfcTank"}.get(d.get("funcao"), "IfcBuildingElementProxy")
        if GRUPO not in E.GRUPOS_EQUIP:
            E.GRUPOS_EQUIP.append(GRUPO)
        if d.get("funcao") == "tanque":
            R.TANQUES.append(k)
        F.SIM_EQ[k] = {"bomba": "bomba", "tanque": "tanque"}.get(d.get("funcao"), "vaso_v")
        return k
    comp = cid(d)
    V._DADOS[comp] = (comp, nome, GRUPO, desc)
    V.COMPONENTES.append(V._DADOS[comp])
    T.DESC_USUARIO[k] = desc
    T.MASSA_USUARIO[k] = float(d.get("massa") or 0.0)
    if tipo == "suporte":
        T.SUPORTES[k] = nome
        T.PREFIXO_SUPORTE[k] = d["prefixo"]
        _grupo(P.GRUPOS, comp)
        return k
    if tipo in ("linha", "instr_linha"):
        T.FTF_USUARIO[k] = float(d["ftf"])
        T.VALVULAS[k] = nome
        T.PREFIXO_TAG[k] = d["prefixo"]
        T.COM_SENTIDO = tuple(T.COM_SENTIDO) + (k,)
    if tipo == "linha":
        _grupo(P.GRUPOS, comp)
        return k
    T.INSTRUMENTOS[k] = dict(
        nome=nome, isa=d["prefixo"], grupo=GRUPO, montagem="linha" if tipo == "instr_linha" else "tomada",
        principio="Modelo do usuário", faixa="—", exatidao="—", aplicacao=desc, restricao="—", reto="—",
        norma=d.get("norma") or "—")
    (T.INSTR_LINHA if tipo == "instr_linha" else T.INSTR_TOMADA).append(k)
    _grupo(P.GRUPOS_INSTR, comp)
    return k


def esconder(k: str):
    """Tira o item das paletas sem apagar o registro (o desenho aberto pode usá-lo)."""
    from . import paleta as P
    from . import visual as V
    d = DEFS.get(k)
    if d is None:
        return
    if d["tipo"] == "equip":
        E.EQUIPAMENTOS[k]["grupo"] = ""
        return
    comp = cid(d)
    for lista in (P.GRUPOS, P.GRUPOS_INSTR):
        for _nome, ids in lista:
            if comp in ids:
                ids.remove(comp)
    V.COMPONENTES[:] = [c for c in V.COMPONENTES if c[0] != comp]


# ------------------------------------------------------------------ cópia dentro do projeto
def incorporar(l):
    """Guarda na linha a cópia dos itens do usuário que ela usa (para o projeto abrir sem a biblioteca)."""
    usados = {it.get(c) for it in l.get("itens", []) for c in ("tipo", "ins", "sup")}
    antes = l.get("modelos") or {}
    modelos = {k: antes.get(k) or DEFS[k] for k in usados if k and (k in antes or k in DEFS)}
    if modelos:
        l["modelos"] = modelos
    else:
        l.pop("modelos", None)


def registrar_embutidos(modelos):
    for d in modelos:
        try:
            if isinstance(d, dict) and chave(d) not in DEFS:
                registrar(d)
        except (ValueError, KeyError, TypeError) as e:
            log.error("item de biblioteca dentro do projeto ignorado: %s", e)


# ------------------------------------------------------------------ disco
def gravar(d) -> str:
    validar(d)
    pasta = os.path.join(DIR, d["id"])
    os.makedirs(pasta, exist_ok=True)
    tmp = os.path.join(pasta, "item.json.gz.part")
    with gzip.open(tmp, "wt", encoding="utf-8") as f:
        json.dump(d, f, ensure_ascii=False)
    os.replace(tmp, os.path.join(pasta, "item.json.gz"))
    return pasta


def ler(ident: str) -> dict:
    with gzip.open(os.path.join(DIR, ident, "item.json.gz"), "rt", encoding="utf-8") as f:
        return validar(json.load(f))


def listar():
    """-> (itens legíveis, [(pasta, erro)])."""
    itens, ruins = [], []
    if os.path.isdir(DIR):
        for n in sorted(os.listdir(DIR)):
            if _ID.match(n):
                try:
                    itens.append(ler(n))
                except (OSError, ValueError, EOFError) as e:
                    ruins.append((n, str(e)))
    return sorted(itens, key=lambda d: d["nome"].lower()), ruins


def excluir(ident: str):
    if not _ID.match(ident):
        raise ValueError("identificador inválido")
    shutil.rmtree(os.path.join(DIR, ident))


def carregar_biblioteca():
    itens, ruins = listar()
    for d in itens:
        registrar(d)
    for n, e in ruins:
        log.error("item da biblioteca ilegível (%s): %s", n, e)


def linha_dn(spec: str, nps: str):
    """Linha da tabela do material com o diâmetro mais próximo de ``nps``."""
    alvo = T.linha("ACO_B3610", nps)["de"]
    return min(T.ESPECS[spec]["rows"], key=lambda r: abs(r["de"] - alvo))["id"]
