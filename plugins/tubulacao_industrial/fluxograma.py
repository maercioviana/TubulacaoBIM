# SPDX-License-Identifier: GPL-3.0-or-later
"""Fluxograma esquemático do projeto (estilo PFD/P&ID simplificado), gerado do desenho 3D.

Grafo: equipamentos (com os bocais), pontas livres de linha (origem/destino), tês (junções), linhas (arestas, no
sentido do fluxo = do início para o fim) e, sobre cada linha, válvulas, reduções e instrumentos na ordem em que
aparecem. Layout em camadas da esquerda para a direita, ligações ortogonais, símbolos simples, cores por serviço
(NBR 6493), legenda e carimbo. A saída é uma folha do compositor (formas e textos nativos) e, opcionalmente, um DXF.
Tudo em mm sobre o papel (origem no canto superior esquerdo, y para baixo).
"""
from __future__ import annotations

import copy
import json
import math
import os

from . import equip as E
from . import modelo as M
from . import tabelas as T

GRUPO_FLUXO = "ptc_fluxo"
PRETO = "#1e242c"
CINZA = "#6b7380"
PAPEIS = ["A4", "A3", "A2", "A1", "A0"]
ARQ_MODELO = os.path.join(T.DADOS, "pranchas_modelo.json")

# ------------------------------------------------------------------------------------------------ símbolos
# primitivas: ("L", x1, y1, x2, y2, cor, peso) · ("R", x, y, w, h, raio, cor, peso, fill|None)
#             ("O", cx, cy, w, h, lados, cor, peso, fill|None) · ("T", x, y, w, texto, pt, negrito, alinh, cor)
SIM_EQ = {"VASO_VERT": "vaso_v", "COLUNA": "coluna", "VASO_HORIZ": "vaso_h", "VASO_ESF": "esfera",
          "TANQUE_ATM": "tanque", "BOMBA_CENT": "bomba", "BOMBA_VERT": "bomba", "COMP_PARAF": "comp",
          "COMP_ALT": "comp", "SOPRADOR": "comp", "TROC_CT": "troc", "TROC_PLACAS": "placas", "CALDEIRA": "caldeira"}
TAM_EQ = {"vaso_v": (16, 32), "coluna": (16, 42), "vaso_h": (36, 16), "esfera": (26, 26), "tanque": (32, 24),
          "bomba": (22, 22), "comp": (22, 22), "troc": (26, 20), "placas": (26, 20), "caldeira": (30, 24)}


def _L(x1, y1, x2, y2, cor=PRETO, w=0.35):
    return ("L", x1, y1, x2, y2, cor, w)


def _O(cx, cy, d, cor=PRETO, w=0.35, fill=None, lados=36):
    return ("O", cx, cy, d, d, lados, cor, w, fill)


def _T(cx, y, w, txt, pt=6.0, neg=False, alinh="center", cor=PRETO):
    x = cx - w / 2.0 if alinh == "center" else cx
    return ("T", x, y, w, txt, pt, neg, alinh, cor)


def simbolo_equip(kind, cx, cy, cor=PRETO):
    w, h = TAM_EQ[kind]
    out = []
    if kind in ("vaso_v", "vaso_h", "coluna"):
        out.append(("R", cx - w / 2, cy - h / 2, w, h, min(w, h) / 2 if kind != "coluna" else 5.0, cor, 0.5, "#f4f6f8"))
        if kind == "coluna":
            for k in range(1, 5):
                y = cy - h / 2 + k * h / 5
                out.append(_L(cx - w / 2 + 1, y, cx + w / 2 - 1, y, cor, 0.25))
    elif kind == "esfera":
        out.append(_O(cx, cy, w, cor, 0.5, "#f4f6f8"))
    elif kind == "tanque":
        out.append(("R", cx - w / 2, cy - h / 2, w, h, 1.0, cor, 0.5, "#f4f6f8"))
        out.append(_L(cx - w / 2, cy - h / 2 + 4, cx + w / 2, cy - h / 2 + 4, cor, 0.25))
    elif kind == "bomba":
        out.append(_O(cx, cy, 18, cor, 0.5, "#f4f6f8"))
        out.append(_L(cx - 5, cy - 6, cx + 6, cy, cor, 0.4))
        out.append(_L(cx - 5, cy + 6, cx + 6, cy, cor, 0.4))
        out.append(_L(cx + 3, cy - 9, cx + 3, cy - 12, cor, 0.5))
        out.append(_L(cx + 3, cy - 12, cx + 11, cy - 12, cor, 0.5))
    elif kind == "comp":
        out.append(_O(cx, cy, 18, cor, 0.5, "#f4f6f8"))
        out.append(_L(cx - 6, cy - 7, cx + 7, cy - 3, cor, 0.4))
        out.append(_L(cx - 6, cy + 7, cx + 7, cy + 3, cor, 0.4))
    elif kind == "troc":
        out.append(_O(cx, cy, 18, cor, 0.5, "#f4f6f8"))
        zs = [(cx - 9, cy), (cx - 5, cy), (cx - 3, cy - 5), (cx + 1, cy + 5), (cx + 3, cy), (cx + 9, cy)]
        for a, b in zip(zs[:-1], zs[1:]):
            out.append(_L(a[0], a[1], b[0], b[1], cor, 0.4))
    elif kind == "placas":
        out.append(("R", cx - w / 2, cy - h / 2, w, h, 0.5, cor, 0.5, "#f4f6f8"))
        for k in range(1, 6):
            x = cx - w / 2 + k * w / 6
            out.append(_L(x, cy - h / 2 + 1.5, x, cy + h / 2 - 1.5, cor, 0.25))
    elif kind == "caldeira":
        out.append(("R", cx - w / 2, cy - h / 2, w, h, 2.0, cor, 0.5, "#f4f6f8"))
        out.append(_O(cx, cy + 3, 9, cor, 0.4, "#f2b36b"))
    return out


def simbolo_valvula(tipo, x, y, cor=PRETO):
    out = []
    a, b = 5.0, 3.6
    if tipo in ("GATE", "GLOBE", "BALL", "STRAINER", "EXPJOINT") or tipo not in ("CHECK", "BUTTERFLY"):
        if tipo == "EXPJOINT":
            for dx in (-3, 0, 3):
                out.append(_L(x + dx, y - b, x + dx, y + b, cor, 0.5))
            return out
        out += [_L(x - a, y - b, x - a, y + b, cor, 0.5), _L(x + a, y - b, x + a, y + b, cor, 0.5),
                _L(x - a, y - b, x + a, y + b, cor, 0.5), _L(x - a, y + b, x + a, y - b, cor, 0.5)]
        if tipo == "GLOBE":
            out.append(_O(x, y, 3.2, cor, 0.4, "#ffffff", 16))
        elif tipo == "BALL":
            out.append(_O(x, y, 3.6, cor, 0.4, cor, 16))
        elif tipo == "STRAINER":
            out.append(_L(x, y, x + 4, y + 7, cor, 0.5))
            out.append(_L(x + 2.5, y + 7.5, x + 5.5, y + 5.5, cor, 0.5))
    elif tipo == "CHECK":
        out += [_L(x - 4, y - b, x - 4, y + b, cor, 0.5), _L(x - 4, y - b, x + 4, y, cor, 0.5),
                _L(x - 4, y + b, x + 4, y, cor, 0.5), _L(x + 4, y - b, x + 4, y + b, cor, 0.5)]
    elif tipo == "BUTTERFLY":
        out += [_L(x, y - 4.5, x, y + 4.5, cor, 0.6), _L(x - 2, y - 4.5, x + 2, y - 4.5, cor, 0.5),
                _L(x - 2, y + 4.5, x + 2, y + 4.5, cor, 0.5)]
    return out


def simbolo_reducao(x, y, cor=PRETO):
    p = [(x - 4, y - 3), (x + 4, y - 1.5), (x + 4, y + 1.5), (x - 4, y + 3), (x - 4, y - 3)]
    return [_L(a[0], a[1], b[0], b[1], cor, 0.5) for a, b in zip(p[:-1], p[1:])]


def bolha_isa(tag, x, y, d=9.0, cor=PRETO, em_linha=False):
    """Balão ISA 5.1: círculo com as letras em cima e o número embaixo; haste até a linha (y_linha - y)."""
    out = [_O(x, y, d, cor, 0.35, None, 32), _L(x - d / 2, y, x + d / 2, y, cor, 0.2)]
    if "-" in tag:
        letras, num = tag.split("-", 1)
    else:
        letras, num = tag, ""
    out.append(_T(x, y - d / 2 + 0.5, d, letras, 4.6, True, "center", cor))
    if num:
        out.append(_T(x, y + 0.2, d, num, 3.8, False, "center", cor))
    return out


# ------------------------------------------------------------------------------------------------ grafo
def _cor_servico(serv):
    c = T.SERVICOS.get(serv, T.SERVICOS.get("GENERICO", {"cor": (0.3, 0.3, 0.3)}))["cor"]
    r, g, b = [int(max(0.0, min(1.0, v)) * 255 * 0.85) for v in c]          # um pouco mais escuro: imprime melhor
    return "#%02x%02x%02x" % (r, g, b)


def _comprimentos(P):
    acc = [0.0]
    for a, b in zip(P[:-1], P[1:]):
        acc.append(acc[-1] + M.vlen(M.sub(tuple(b), tuple(a))))
    return acc


class Grafo:
    def __init__(self):
        self.nos = []          # dict(id, kind: eq|term|junc, ...)
        self.arestas = []      # dict(u, v, linha, itens, primeira, ...)
        self.avisos = []

    def novo(self, **kw):
        n = dict(id=len(self.nos), **kw)
        self.nos.append(n)
        return n


def construir_grafo(linhas, equips, opts):
    """linhas = [(g, l)], equips = [(g, eq)] → Grafo."""
    G = Grafo()
    usados = set()
    L = []
    for _g, l in linhas:
        l = copy.deepcopy(l)
        if len(l.get("pontos", [])) < 2:
            continue
        M.preencher(l)
        try:
            usados |= {l["tag"]}
            M.garantir_tags(l, usados)                       # tag provisória para o que ainda não tem
        except Exception:
            pass
        L.append(l)
    # equipamentos
    eq_nos = []
    for _g, e in equips:
        k = SIM_EQ.get(e["tipo"], "vaso_v")
        n = G.novo(kind="eq", tag=e.get("tag") or e["tipo"], nome=E.EQUIPAMENTOS[e["tipo"]]["nome"], sim=k,
                   w=TAM_EQ[k][0], h=TAM_EQ[k][1], noz=[(tuple(b["pos"]), b["nome"]) for b in e.get("bocais", [])])
        eq_nos.append(n)

    def achar_eq(p):
        melhor = None
        for n in eq_nos:
            for pos, nome in n["noz"]:
                d = M.vlen(M.sub(tuple(p), pos))
                if d < 140.0 and (melhor is None or d < melhor[0]):
                    melhor = (d, n, nome)
        return melhor
    pontos = []            # nós de ponto (terminais/junções) com posição

    def no_ponto(p, papel, tag):
        for n in pontos:
            if M.vlen(M.sub(tuple(p), n["pos"])) < 70.0:
                n["liga"] += 1
                n["linhas"].append((tag, papel))
                return n
        n = G.novo(kind="term", pos=tuple(p), w=22, h=9, linhas=[(tag, papel)], liga=1)
        pontos.append(n)
        return n
    por_tag = {l["tag"]: l for l in L}
    juncoes = {}           # (tag da linha-mãe, idx do ramal) -> nó
    filhas = {}            # tag da linha-filha -> nó de junção
    for l in L:
        P = [tuple(p) for p in l["pontos"]]
        acc = _comprimentos(P)
        for i, r in enumerate(l.get("ramais", [])):
            tg = (r.get("tag") or "").strip()
            if tg and tg in por_tag and r["seg"] < len(P) - 1:
                s = acc[r["seg"]] + r["pos"]
                j = G.novo(kind="junc", w=3, h=3, s=s, mae=l["tag"], liga=3)
                juncoes[(l["tag"], i)] = j
                filhas[tg] = j
    for l in L:
        P = [tuple(p) for p in l["pontos"]]
        acc = _comprimentos(P)
        tag = l["tag"]
        if tag in filhas:
            ini = filhas[tag]
        else:
            a = achar_eq(P[0])
            ini = a[1] if a else no_ponto(P[0], "fim" if l.get("fluxo_inv") else "ini", tag)
        a = achar_eq(P[-1])
        fim = a[1] if a else no_ponto(P[-1], "ini" if l.get("fluxo_inv") else "fim", tag)
        estacoes = [(-1.0, ini)] + sorted(((j["s"], j) for (mt, _i), j in juncoes.items() if mt == tag),
                                          key=lambda t: t[0]) + [(acc[-1] + 1.0, fim)]
        itens = []
        d = M.dim(l)
        for it in l.get("itens", []):
            if it["tipo"] in ("SUPPORT", "JOINT") or it["seg"] >= len(P) - 1:
                continue
            s = acc[it["seg"]] + it["pos"]
            k = it["tipo"]
            if k == "INSTR" or k in T.INSTR_LINHA:
                if not opts.get("instrumentos", True):
                    continue
                cat = "instr"
            elif k == "REDUCER":
                if not opts.get("reducoes", True):
                    continue
                cat = "red"
            elif k in T.VALVULAS:
                if k == "FLOWMETER":
                    if not opts.get("instrumentos", True):
                        continue
                    cat = "instr"
                else:
                    if not opts.get("valvulas", True):
                        continue
                    cat = "valv"
            else:
                continue
            itens.append(dict(s=s, cat=cat, tipo=k, tag=(it.get("tag") or ""), linha=(k in T.INSTR_LINHA or k == "FLOWMETER")))
        itens.sort(key=lambda t: t["s"])
        for i in range(len(estacoes) - 1):
            s0, u = estacoes[i]
            s1, v = estacoes[i + 1]
            seg_itens = [it for it in itens if s0 < it["s"] <= s1]
            primeira = i == 0
            if l.get("fluxo_inv"):
                u, v, seg_itens, primeira = v, u, seg_itens[::-1], i == len(estacoes) - 2
            G.arestas.append(dict(u=u["id"], v=v["id"], linha=l, itens=seg_itens, primeira=primeira, dn=M._dnlabel(l, d)))
    for n in pontos:
        if n["liga"] >= 2:
            n["kind"] = "junc"
            n["w"], n["h"] = 3, 3
    return G


# ------------------------------------------------------------------------------------------------ layout
def _camadas(G):
    n = len(G.nos)
    sai = {i: [] for i in range(n)}
    for e in G.arestas:
        if e["u"] != e["v"]:
            sai[e["u"]].append(e["v"])
    estado, back = {}, set()
    pilha = []
    for raiz in range(n):
        if raiz in estado:
            continue
        pilha.append((raiz, iter(sai[raiz])))
        estado[raiz] = 1
        while pilha:
            u, it = pilha[-1]
            for v in it:
                if estado.get(v) == 1:
                    back.add((u, v))
                elif v not in estado:
                    estado[v] = 1
                    pilha.append((v, iter(sai[v])))
                    break
            else:
                estado[u] = 2
                pilha.pop()
    ent = {i: [] for i in range(n)}
    for e in G.arestas:
        if e["u"] != e["v"] and (e["u"], e["v"]) not in back:
            ent[e["v"]].append(e["u"])
    cam = {}

    def calc(i):
        if i in cam:
            return cam[i]
        cam[i] = 0
        cam[i] = max([calc(u) + 1 for u in ent[i]] or [0])
        return cam[i]
    for i in range(n):
        calc(i)
    # fontes só-terminais: aproxima do primeiro destino
    suc = {i: [] for i in range(n)}
    for e in G.arestas:
        if (e["u"], e["v"]) not in back and e["u"] != e["v"]:
            suc[e["u"]].append(e["v"])
    for i in range(n):
        if G.nos[i]["kind"] == "term" and not ent[i] and suc[i]:
            cam[i] = min(cam[v] for v in suc[i]) - 1
    mn = min(cam.values()) if cam else 0
    return {i: c - mn for i, c in cam.items()}, back


def layout(G):
    cam, back = _camadas(G)
    nc = (max(cam.values()) + 1) if cam else 1
    camadas = [[] for _ in range(nc)]
    for i in range(len(G.nos)):
        camadas[cam[i]].append(i)
    vizinhos = {i: [] for i in range(len(G.nos))}
    for e in G.arestas:
        vizinhos[e["u"]].append(e["v"])
        vizinhos[e["v"]].append(e["u"])
    ordem = {i: k for c in camadas for k, i in enumerate(c)}
    for _ in range(6):
        for c in list(camadas) + list(reversed(camadas)):
            bar = {}
            for i in c:
                viz = [ordem[v] for v in vizinhos[i] if cam[v] != cam[i]]
                bar[i] = (sum(viz) / len(viz)) if viz else ordem[i]
            c.sort(key=lambda i: bar[i])
            for k, i in enumerate(c):
                ordem[i] = k
    # espaçamento horizontal pelas arestas
    gap = [64.0] * max(nc - 1, 1)
    for e in G.arestas:
        a, b = cam[e["u"]], cam[e["v"]]
        if b > a:
            need = 40.0 + 17.0 * len(e["itens"])
            for k in range(a, b):
                gap[k] = max(gap[k], need / (b - a))
    larg = [max(G.nos[i]["w"] for i in c) if c else 10 for c in camadas]
    xc = [0.0]
    for k in range(nc - 1):
        xc.append(xc[-1] + larg[k] / 2 + gap[k] + larg[k + 1] / 2)
    # vertical
    alt = []
    for c in camadas:
        hs = [G.nos[i]["h"] + (16 if G.nos[i]["kind"] in ("eq", "term") else 8) for i in c]
        alt.append(sum(hs) + 14.0 * max(len(c) - 1, 0))
    total = max(alt) if alt else 10
    for k, c in enumerate(camadas):
        y = (total - alt[k]) / 2.0
        for i in c:
            n = G.nos[i]
            ext = n["h"] + (16 if n["kind"] in ("eq", "term") else 8)
            n["x"], n["y"] = xc[k], y + ext / 2.0 - (4 if n["kind"] in ("eq", "term") else 0)
            n["camada"] = k
            y += ext + 14.0
    return cam, back, total


# ------------------------------------------------------------------------------------------------ desenho
def _larg_txt(txt, pt):
    return max(4.0, len(txt) * pt * 0.3528 * 0.62 + 1.5)


def desenhar(G, opts):
    """Primitivas em coordenadas de projeto (mm)."""
    cam, back, total = layout(G)
    P = []
    cores = bool(opts.get("cores", True))
    # portas: distribui as ligações nos lados dos nós
    sai, ent = {}, {}
    for k, e in enumerate(G.arestas):
        sai.setdefault(e["u"], []).append(k)
        ent.setdefault(e["v"], []).append(k)
    ymax = max([n["y"] + n["h"] / 2 + 20 for n in G.nos] or [20.0])

    def porta(n, k, lista, mapa):
        ks = sorted(lista, key=lambda q: G.nos[G.arestas[q]["v" if mapa == "s" else "u"]]["y"])
        i = ks.index(k)
        passo = min(5.0, max(n["h"] - 4, 4.0) / max(len(ks), 1))
        return n["y"] + (i - (len(ks) - 1) / 2.0) * passo
    for k, e in enumerate(G.arestas):
        u, v = G.nos[e["u"]], G.nos[e["v"]]
        cor = _cor_servico(e["linha"]["servico"]) if cores else PRETO
        yu = porta(u, k, sai[e["u"]], "s") if u["kind"] != "junc" else u["y"]
        yv = porta(v, k, ent[e["v"]], "e") if v["kind"] != "junc" else v["y"]
        xs = u["x"] + u["w"] / 2.0
        xe = v["x"] - v["w"] / 2.0
        reversa = (e["u"], e["v"]) in back or xe - xs < 10.0
        idx = sai[e["u"]].index(k)
        if reversa:
            yb = ymax + 6.0 + 7.0 * idx
            pts = [(xs, yu), (xs + 8, yu), (xs + 8, yb), (xe - 8, yb), (xe - 8, yv), (xe, yv)]
        elif abs(yu - yv) < 0.5:
            pts = [(xs, yu), (xe, yv)]
        else:
            xm = xs + 12.0 + 4.0 * idx
            xm = min(xm, xe - 18.0)
            pts = [(xs, yu), (xm, yu), (xm, yv), (xe, yv)]
        for a, b in zip(pts[:-1], pts[1:]):
            P.append(_L(a[0], a[1], b[0], b[1], cor, 0.6))
        # seta de fluxo (última perna)
        a, b = pts[-2], pts[-1]
        dx = 1.0 if b[0] >= a[0] else -1.0
        if abs(b[0] - a[0]) < 0.1:
            dx = 0.0
        if dx:
            P.append(_L(b[0], b[1], b[0] - 3.2 * dx, b[1] - 1.5, cor, 0.6))
            P.append(_L(b[0], b[1], b[0] - 3.2 * dx, b[1] + 1.5, cor, 0.6))
        # trecho horizontal mais longo para os itens e o rótulo
        pernas = [(abs(b[0] - a[0]), a, b) for a, b in zip(pts[:-1], pts[1:]) if abs(b[1] - a[1]) < 0.1]
        if not pernas:
            continue
        comp, a, b = max(pernas, key=lambda t: t[0])
        x0, x1 = min(a[0], b[0]), max(a[0], b[0])
        yl = a[1]
        sentido = 1 if b[0] >= a[0] else -1
        n = len(e["itens"])
        for q, it in enumerate(e["itens"]):
            fr = (q + 1.0) / (n + 1.0)
            xi = (x0 + (x1 - x0) * fr) if sentido > 0 else (x1 - (x1 - x0) * fr)
            if it["cat"] == "valv":
                P.append(("R", xi - 5.5, yl - 2.0, 11.0, 4.0, 0.0, "#ffffff", 0.0, "#ffffff"))
                P += simbolo_valvula(it["tipo"], xi, yl, PRETO)
                if it["tag"]:
                    P.append(_T(xi, yl + 4.2, _larg_txt(it["tag"], 4.6), it["tag"], 4.6, False, "center", PRETO))
            elif it["cat"] == "red":
                P.append(("R", xi - 4.5, yl - 2.0, 9.0, 4.0, 0.0, "#ffffff", 0.0, "#ffffff"))
                P += simbolo_reducao(xi, yl, PRETO)
            else:
                if it["linha"]:
                    P.append(_O(xi, yl, 2.6, PRETO, 0.35, PRETO, 16))
                P.append(_L(xi, yl, xi, yl + 8.0, PRETO, 0.3))
                P += bolha_isa(it["tag"] or "XX-000", xi, yl + 12.5, 9.0)
        # rótulo da linha (acima do trecho)
        l = e["linha"]
        tag = l["tag"]
        if e["primeira"] or True:
            info = "%s  ·  %s" % (e["dn"], T.SERVICOS.get(l["servico"], {}).get("nome", ""))
            wl = max(_larg_txt(tag, 6.5), _larg_txt(info, 5.0))
            xc = (x0 + x1) / 2.0
            P.append(_T(xc, yl - 11.0, wl, tag, 6.5, True, "center", cor if cores else PRETO))
            if opts.get("detalhe", True):
                P.append(_T(xc, yl - 6.0, wl, info, 5.0, False, "center", CINZA))
    # nós
    for n in G.nos:
        if n["kind"] == "eq":
            P += simbolo_equip(n["sim"], n["x"], n["y"])
            ytxt = n["y"] + n["h"] / 2.0 + 1.5
            P.append(_T(n["x"], ytxt, max(_larg_txt(n["tag"], 7.5), 18.0), n["tag"], 7.5, True))
            P.append(_T(n["x"], ytxt + 3.6, max(_larg_txt(n["nome"], 5.0), 22.0), n["nome"], 5.0, False, "center", CINZA))
        elif n["kind"] == "term":
            P.append(("R", n["x"] - n["w"] / 2, n["y"] - n["h"] / 2, n["w"], n["h"], 2.0, CINZA, 0.4, None))
            papel = n["linhas"][0][1]
            P.append(_T(n["x"], n["y"] - 2.2, n["w"], "ORIGEM" if papel == "ini" else "DESTINO", 4.8, True, "center", CINZA))
        else:
            P.append(_O(n["x"], n["y"], 3.0, PRETO, 0.3, PRETO, 12))
    xs = [n["x"] - n["w"] / 2 for n in G.nos] + [n["x"] + n["w"] / 2 for n in G.nos]
    ys = [n["y"] - n["h"] / 2 - 4 for n in G.nos] + [n["y"] + n["h"] / 2 + 12 for n in G.nos]
    if any((e["u"], e["v"]) in back or G.nos[e["v"]]["x"] - G.nos[e["u"]]["x"] < 10 for e in G.arestas):
        ys.append(ymax + 6.0 + 7.0 * (len(G.arestas)))
    return P, (min(xs) - 14, min(ys) - 18, max(xs) + 14, max(ys) + 6)


def legenda(G, opts):
    """Primitivas da legenda em coordenadas locais (origem no canto superior esquerdo) e seu tamanho (w, h)."""
    servs = []
    tipos = []
    for e in G.arestas:
        s = e["linha"]["servico"]
        if s not in servs:
            servs.append(s)
        for it in e["itens"]:
            if it["cat"] == "valv" and it["tipo"] not in tipos:
                tipos.append(it["tipo"])
    P = [("T", 2.0, 1.0, 40.0, "LEGENDA", 7.0, True, "left", PRETO)]
    y, col = 8.0, 0
    linhas_col = 5
    cores = bool(opts.get("cores", True))
    total_h = 8.0
    for k, s in enumerate(servs):
        col, r = divmod(k, linhas_col)
        x = 2.0 + col * 62.0
        yy = 8.0 + r * 5.5
        P.append(_L(x, yy + 2.5, x + 9, yy + 2.5, _cor_servico(s) if cores else PRETO, 1.0))
        P.append(("T", x + 11, yy, 48.0, T.SERVICOS.get(s, {}).get("nome", s), 5.5, False, "left", PRETO))
        total_h = max(total_h, 8.0 + (r + 1) * 5.5)
    col0 = (len(servs) - 1) // linhas_col + 1 if servs else 0
    for k, t in enumerate(tipos):
        col, r = divmod(k, linhas_col)
        x = 2.0 + (col0 + col) * 62.0
        yy = 8.0 + r * 9.0
        P += [_translada(p, x + 6, yy + 4.5) for p in simbolo_valvula(t, 0, 0)]
        P.append(("T", x + 15, yy + 2.0, 46.0, T.VALVULAS.get(t, t), 5.5, False, "left", PRETO))
        total_h = max(total_h, 8.0 + (r + 1) * 9.0)
    ncol = col0 + ((len(tipos) - 1) // linhas_col + 1 if tipos else 0)
    return P, (max(ncol, 1) * 62.0 + 4.0, total_h + 2.0)


def _translada(p, dx, dy):
    k = p[0]
    if k == "L":
        return ("L", p[1] + dx, p[2] + dy, p[3] + dx, p[4] + dy) + p[5:]
    if k in ("R", "O", "T"):
        return (k, p[1] + dx, p[2] + dy) + p[3:]
    return p


def _escala(p, s, ox, oy):
    """Projeto → papel: x' = ox + x·s (peso das linhas e tamanho do texto acompanham, com mínimos legíveis)."""
    k = p[0]
    if k == "L":
        return ("L", ox + p[1] * s, oy + p[2] * s, ox + p[3] * s, oy + p[4] * s, p[5], max(0.13, p[6] * max(s, 0.6)))
    if k == "R":
        return ("R", ox + p[1] * s, oy + p[2] * s, p[3] * s, p[4] * s, p[5] * s, p[6], max(0.13, p[7] * max(s, 0.6)), p[8])
    if k == "O":
        return ("O", ox + p[1] * s, oy + p[2] * s, p[3] * s, p[4] * s, p[5], p[6], max(0.13, p[7] * max(s, 0.6)), p[8])
    return ("T", ox + p[1] * s, oy + p[2] * s, p[3] * s, p[4], max(3.5, p[5] * s), p[6], p[7], p[8])


# ------------------------------------------------------------------------------------------------ folha
def _modelo_carimbo():
    try:
        with open(ARQ_MODELO, encoding="utf-8") as f:
            return json.load(f).get("carimbo")
    except Exception:
        return None


def _paper_dims(nome):
    from core import composition as C
    a, b = C.PAPER_SIZES_MM[nome]
    return max(a, b), min(a, b)


def _altura_carimbo(car, comp_tmp):
    from . import pranchas as PR
    if not car or car.get("modo") == "nenhum":
        return 0.0
    if car["modo"] == "nativo":
        return PR.montar_cajetin(comp_tmp, dict(car, numero="FL-01")).h_mm
    if car["modo"] == "importado" and car.get("arquivo"):
        return PR.carimbo_importado(car["arquivo"], {}, float(car.get("largura_import") or 0.0) or None, comp_tmp,
                                    bool(car.get("colorido")))[3]
    return 0.0


def gerar(sessao, opts):
    """Calcula tudo sem tocar no documento. -> dict(prims, comp, avisos)."""
    from core import composition as C
    from . import pranchas as PR
    PR.registrar_formatos()
    linhas = sessao.linhas_cache()
    equips = sessao.equips_cache()
    if not linhas and not equips:
        raise RuntimeError("Não há tubulações nem equipamentos no desenho para gerar o fluxograma.")
    G = construir_grafo(linhas, equips, opts)
    if not G.arestas and not any(n["kind"] == "eq" for n in G.nos):
        raise RuntimeError("Nenhuma linha utilizável no desenho.")
    prims, (x0, y0, x1, y1) = desenhar(G, opts)
    W, H = x1 - x0, y1 - y0
    leg, (lw, lh) = legenda(G, opts) if opts.get("legenda", True) else ([], (0.0, 0.0))
    car = _modelo_carimbo() if opts.get("carimbo", True) else None
    if car is None:
        car = dict(modo="nativo", campos=PR.CAMPOS_PADRAO, colunas=2, largura=180.0, desenho="classic") \
            if opts.get("carimbo", True) else dict(modo="nenhum")
    avisos = list(G.avisos)
    papel_fixo = opts.get("formato") not in (None, "", "Automático")
    candidatos = [opts["formato"]] if papel_fixo else PAPEIS
    escolha = None
    margem, gap = 10.0, 4.0
    for nome in candidatos:
        pw, ph = _paper_dims(nome)
        tmp = C.Composicion(name="t", paper=nome, landscape=True, margin_mm=margem)
        hc = _altura_carimbo(car, tmp)
        faixa = max(hc, lh) + gap if (hc or lh) else 0.0
        topo = 16.0
        dispW = pw - 2 * (margem + gap)
        dispH = ph - 2 * (margem + gap) - faixa - topo
        s = min(2.2, dispW / W, dispH / H) if dispW > 0 and dispH > 0 else 0.01
        if escolha is None or s > escolha[0] + 1e-6:
            escolha = (s, nome, pw, ph, faixa, topo, hc)
        if s >= 0.85:
            escolha = (s, nome, pw, ph, faixa, topo, hc)
            break
    s, nome, pw, ph, faixa, topo, hc = escolha
    if s < 0.45:
        avisos.append("O fluxograma ficou pequeno (%.0f%%) neste formato: use um formato maior ou desligue detalhes." %
                      (s * 100))
    comp = C.Composicion(name=opts.get("nome") or "Fluxograma", paper=nome, landscape=True, margin_mm=margem)
    comp.border = True
    comp.border_mm = 0.6
    ox = margem + gap + (pw - 2 * (margem + gap) - W * s) / 2.0 - x0 * s
    oy = margem + gap + topo + (ph - 2 * (margem + gap) - faixa - topo - H * s) / 2.0 - y0 * s
    saida = [_escala(p, s, ox, oy) for p in prims]
    # título
    proj = ""
    if car.get("campos"):
        for c, v in car["campos"]:
            if str(c).upper().startswith("PROJETO") and str(v).strip():
                proj = str(v).strip()
    saida.append(("T", margem + gap, margem + gap, pw - 2 * (margem + gap) - 80.0, "FLUXOGRAMA ESQUEMÁTICO", 15.0, True,
                  "left", PRETO))
    saida.append(("T", margem + gap, margem + gap + 7.0, pw - 2 * (margem + gap) - 80.0,
                  (proj + " — " if proj else "") + "Sem escala · as setas indicam o sentido do fluxo", 7.0,
                  False, "left", CINZA))
    if leg:
        saida += [_translada(p, margem + gap, ph - margem - gap - faixa + 2) for p in leg]
    return dict(prims=saida, comp=comp, pw=pw, ph=ph, car=car, avisos=avisos, escala=s, grafo=G)


def _para_itens(prims):
    from core.composition import FormaItem, PT_TO_MM, TextoItem
    shapes, textos = [], []
    for p in prims:
        k = p[0]
        if k == "L":
            dx, dy = p[3] - p[1], p[4] - p[2]
            shapes.append(FormaItem(kind="linea", x_mm=min(p[1], p[3]), y_mm=min(p[2], p[4]), w_mm=max(abs(dx), 0.001),
                                    h_mm=max(abs(dy), 0.001), invert=dx * dy < 0.0, stroke_mm=p[6], color=p[5],
                                    group_id=GRUPO_FLUXO, list_name="Fluxograma · linha"))
        elif k == "R":
            raio = min(p[5], min(p[3], p[4]) / 2.0)
            shapes.append(FormaItem(kind="rect", x_mm=p[1], y_mm=p[2], w_mm=max(p[3], 0.01),
                                    h_mm=max(p[4], 0.01), radius_mm=raio, stroke_mm=p[7], color=p[6],
                                    fill=p[8] is not None, fill_color=p[8] or "#ffffff", group_id=GRUPO_FLUXO,
                                    list_name="Fluxograma · caixa"))
        elif k == "O":
            shapes.append(FormaItem(kind="elipse", x_mm=p[1] - p[3] / 2, y_mm=p[2] - p[4] / 2,
                                    w_mm=max(p[3], 0.01), h_mm=max(p[4], 0.01), stroke_mm=p[7], color=p[6],
                                    fill=p[8] is not None, fill_color=p[8] or "#ffffff", group_id=GRUPO_FLUXO,
                                    list_name="Fluxograma · círculo"))
        elif k == "T":
            textos.append(TextoItem(x_mm=p[1], y_mm=p[2], w_mm=max(p[3], 2.0), text=p[4], size_pt=p[5], bold=bool(p[6]),
                                    align=p[7], color=p[8], follow=False, group_id=GRUPO_FLUXO,
                                    list_name="Fluxograma · texto"))
    return shapes, textos


def criar_folha(viewport, sessao, opts, r=None):
    """Cria a prancha do fluxograma (um passo de desfazer). -> (comp, avisos)."""
    from . import pranchas as PR
    from core.composition import TextoItem
    r = r or gerar(sessao, opts)
    comp, car = r["comp"], r["car"]
    shapes, textos = _para_itens(r["prims"])
    comp.shapes.extend(shapes)
    comp.texts.extend(textos)
    avisos = list(r["avisos"])
    if car.get("modo") == "nativo":
        comp.cajetin = PR.montar_cajetin(comp, dict(car, numero=opts.get("numero") or "FL-01"))
    elif car.get("modo") == "importado" and car.get("arquivo"):
        valores = PR.valores_campos(car, comp.name, opts.get("numero") or "FL-01", "")
        sh, tx, _w, _h, girados = PR.carimbo_importado(car["arquivo"], valores,
                                                       float(car.get("largura_import") or 0.0) or None, comp,
                                                       bool(car.get("colorido")))
        PR._resolver_tokens(tx, "S/ ESCALA", 1, 1)
        comp.shapes.extend(sh)
        comp.texts.extend(tx)
        if girados:
            avisos.append("%d texto(s) girado(s) do carimbo ignorados." % girados)
    comp.texts.append(TextoItem(x_mm=0.0, y_mm=0.0, w_mm=10.0, text=json.dumps({"fluxograma": 1}), size_pt=1.0,
                                hidden=True, list_name=PR.MARCA))
    PR.executar(viewport, PR._comando_adicionar(comp))
    return comp, avisos


def exportar_dxf(sessao, opts, caminho, r=None):
    """Grava o fluxograma em DXF (mm, y para cima), com layers por tipo."""
    import ezdxf
    from ezdxf import colors as ec
    from ezdxf.enums import TextEntityAlignment
    r = r or gerar(sessao, opts)
    ph = r["ph"]
    doc = ezdxf.new("R2010")
    doc.header["$INSUNITS"] = 4
    msp = doc.modelspace()
    for nome, cor in (("FLUXO_LINHAS", 7), ("FLUXO_SIMBOLOS", 7), ("FLUXO_TEXTO", 7)):
        doc.layers.new(nome, dxfattribs={"color": cor})

    def attr(layer, cor, peso=0.25):
        d = {"layer": layer, "lineweight": int(max(13, min(211, peso * 100)))}
        try:
            rgb = tuple(int(cor[i:i + 2], 16) for i in (1, 3, 5))
            d["true_color"] = ec.rgb2int(rgb)
        except Exception:
            pass
        return d
    for p in r["prims"]:
        k = p[0]
        if k == "L":
            msp.add_line((p[1], ph - p[2]), (p[3], ph - p[4]), dxfattribs=attr("FLUXO_LINHAS", p[5], p[6]))
        elif k == "R":
            x, y, w, h = p[1], ph - p[2], p[3], p[4]
            msp.add_lwpolyline([(x, y), (x + w, y), (x + w, y - h), (x, y - h)], close=True,
                               dxfattribs=attr("FLUXO_SIMBOLOS", p[6], p[7]))
        elif k == "O":
            if p[5] >= 12:
                msp.add_ellipse((p[1], ph - p[2]), major_axis=(p[3] / 2, 0), ratio=max(p[4] / max(p[3], 1e-6), 0.01)) \
                    .dxf.update(attr("FLUXO_SIMBOLOS", p[6], p[7]))
            else:
                pts = [(p[1] + p[3] / 2 * math.cos(2 * math.pi * i / p[5]), ph - p[2] + p[4] / 2 * math.sin(2 * math.pi * i / p[5]))
                       for i in range(int(p[5]))]
                msp.add_lwpolyline(pts, close=True, dxfattribs=attr("FLUXO_SIMBOLOS", p[6], p[7]))
        elif k == "T":
            alt = max(1.0, p[5] * 0.3528 * 0.75)
            t = msp.add_text(p[4], height=alt, dxfattribs=attr("FLUXO_TEXTO", p[8]))
            if p[7] == "center":
                t.set_placement((p[1] + p[3] / 2, ph - p[2] - alt * 0.9), align=TextEntityAlignment.MIDDLE_CENTER)
            else:
                t.set_placement((p[1], ph - p[2] - alt * 1.2), align=TextEntityAlignment.LEFT)
    doc.saveas(caminho)
    return len([p for p in r["prims"]])
