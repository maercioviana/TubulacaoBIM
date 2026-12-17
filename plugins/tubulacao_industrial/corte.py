# SPDX-License-Identifier: GPL-3.0-or-later
"""Corte de linhas por posição ao longo do eixo (Python puro, mm): insere vértices nos pontos de corte e SUPRIME os
intervalos marcados; o que sobra vira uma ou mais linhas. Usado pelo editor (tabela) e pela ferramenta visual."""
from __future__ import annotations

import copy

from . import modelo as M
from . import tabelas as T

TOL = 2.0          # mm: pontos de corte a menos disso de um vértice reutilizam o vértice


def acumulado(P):
    """[comprimento desde o início até cada vértice]."""
    c = [0.0]
    for i in range(len(P) - 1):
        c.append(c[-1] + M.vlen(M.sub(tuple(P[i + 1]), tuple(P[i]))))
    return c


def arc_de(P, seg, s):
    return acumulado(P)[seg] + s


def ponto_em(P, arc):
    """(ponto, tangente unitária, trecho, distância no trecho) na posição ``arc`` (mm) ao longo da linha."""
    c = acumulado(P)
    arc = max(0.0, min(c[-1], arc))
    seg = 0
    for i in range(len(P) - 1):
        seg = i
        if arc <= c[i + 1]:
            break
    s = arc - c[seg]
    u = M.unit(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
    return M.add(tuple(P[seg]), M.mul(u, s)), u, seg, s


def _vertice_em(l, arc):
    """Índice do vértice na posição ``arc``; cria (e reposiciona peças/derivações) se não houver."""
    P = l["pontos"]
    c = acumulado(P)
    for k, ck in enumerate(c):
        if abs(ck - arc) < TOL:
            return k
    seg = max(i for i in range(len(P) - 1) if c[i] < arc)
    d = arc - c[seg]
    for lst in (l["itens"], l.get("ramais", [])):
        for x in lst:
            if x["seg"] > seg:
                x["seg"] += 1
            elif x["seg"] == seg and x["pos"] > d:
                x["seg"] = seg + 1
                x["pos"] -= d
    u = M.unit(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
    P.insert(seg + 1, list(M.add(tuple(P[seg]), M.mul(u, d))))
    return seg + 1


def fatia(l, a, b):
    """Pedaço da linha com os vértices a..b (inclusive); peças e derivações dos trechos a..b-1 vão junto."""
    n = copy.deepcopy(l)
    n["pontos"] = [list(p) for p in l["pontos"][a:b + 1]]
    n["itens"] = [dict(x, seg=x["seg"] - a) for x in copy.deepcopy(l["itens"]) if a <= x["seg"] < b]
    n["ramais"] = [dict(x, seg=x["seg"] - a) for x in copy.deepcopy(l.get("ramais", [])) if a <= x["seg"] < b]
    if a > 0:
        n["anexo_M"] = 0.0
    return n


def _mescla(iv):
    iv = sorted((min(a, b), max(a, b)) for a, b in iv if abs(a - b) > TOL)
    out = []
    for a, b in iv:
        if out and a <= out[-1][1] + TOL:
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def cortar_trechos(l, intervalos, ext="LIVRE", usados=None):
    """Suprime os ``intervalos`` [(arc_a, arc_b)] (mm ao longo do eixo) da linha ``l`` (dict, é alterado).

    -> dict(pecas=[linha, ...], itens_perdidos, ramais_perdidos) ou None se não sobra nada.
    ``pecas[0]`` mantém a tag; as demais recebem tags novas (``usados`` = tags já ocupadas; é atualizado)."""
    iv = _mescla(intervalos)
    if not iv:
        return None
    for a, b in iv:
        _vertice_em(l, a)
        _vertice_em(l, b)
    P = l["pontos"]
    c = acumulado(P)
    m = len(P) - 1
    morto = [False] * m
    for a, b in iv:
        ia = min(range(len(c)), key=lambda k: abs(c[k] - a))
        ib = min(range(len(c)), key=lambda k: abs(c[k] - b))
        for k in range(ia, ib):
            morto[k] = True
    if all(morto):
        return None
    perdidos = [x for x in l["itens"] if morto[x["seg"]]]
    rams = [x for x in l.get("ramais", []) if morto[x["seg"]]]
    corridas, i = [], 0
    while i < m:
        if morto[i]:
            i += 1
            continue
        j = i
        while j + 1 < m and not morto[j + 1]:
            j += 1
        corridas.append((i, j + 1))
        i = j + 1
    if not T.ESPECS[l["spec"]]["flange"]:
        ext = "LIVRE"
    usados = usados if usados is not None else set()
    pecas = []
    for idx, (a, b) in enumerate(corridas):
        pc = fatia(l, a, b)
        if a > 0:
            pc["inicio"] = "FLANGE" if ext == "FLANGE" else "LIVRE"
        if b < m:
            pc["fim"] = ext
        if idx > 0:
            t = None
            for suf in ("-B", "-C", "-D", "-E", "-F", "-G", "-H", "-I", "-J", "-K", "-L"):
                if l["tag"] + suf not in usados:
                    t = l["tag"] + suf
                    break
            pc["tag"] = t or "%s-%d" % (l["tag"], idx + 1)
            usados.add(pc["tag"])
        pecas.append(pc)
    return dict(pecas=pecas, itens_perdidos=perdidos, ramais_perdidos=rams)
