# SPDX-License-Identifier: GPL-3.0-or-later
"""Ajuste da dimensão de um spool (Python puro, mm): um tubo reto do spool é alongado ou encurtado e um dos lados
da linha se desloca junto; peças e derivações mantêm a posição relativa."""
from __future__ import annotations

import copy

from . import modelo as M

TOL = 1.0


def spools(a):
    """[(nº, tag, comprimento, peso, [tubos retos])] da análise de uma linha."""
    return [(s["no"], s["tag"], s["length"], s["weight"],
             [e for e in a["elementos"] if e["kind"] == "PIPE" and e.get("spool") == s["no"]]) for s in a.get("spools", [])]


def ajustar(linha, no, novo, tubo=0, mover="fim", fixos=()):
    """Spool ``no`` passa a medir ``novo`` mm mudando o tubo ``tubo`` dele. ``mover``: lado que se desloca.
    ``fixos``: pontos presos (bocais). -> (linha nova, [(tag da derivação, vetor)]). ValueError se não der."""
    l = M.preencher(copy.deepcopy(linha))
    a = M.analisar(l)
    s = {x[0]: x for x in spools(a)}.get(no)
    if s is None:
        raise ValueError("Spool %s não existe nesta linha." % no)
    _no, tag, comp, _peso, tubos = s
    if not tubos:
        raise ValueError("%s não tem tubo reto: só conexões, que têm medida de norma." % tag)
    e = tubos[tubo]
    delta = novo - comp
    minimo = max(50.0, 3.0 * e["d"]["wt"])
    if e["length"] + delta < minimo - 0.01:
        raise ValueError("Com este tubo o %s não pode medir menos que %.0f mm (tubo mínimo de %.0f mm)." % (
            tag, comp - e["length"] + minimo, minimo))
    limite = float(l.get("max_spool") or 0.0)
    if limite and novo > limite + 0.5:
        raise ValueError("%.0f mm passa do spool máximo da linha (%.0f mm): o spool seria redividido. Aumente o "
                         "limite em Engenharia da linha." % (novo, limite))
    P = [list(map(float, p)) for p in l["pontos"]]
    meio = M.mul(M.add(e["a"], e["b"]), 0.5)
    seg = min(range(len(P) - 1), key=lambda i: M.ponto_seg(meio, tuple(P[i]), tuple(P[i + 1]))[0])
    ax = M.unit(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
    sa = M.dot(M.sub(e["a"], tuple(P[seg])), ax)
    sb = sa + e["length"]
    if mover == "inicio" and float(l.get("anexo_M") or 0) > 0:
        raise ValueError("O início desta linha está preso a um tê: desloque o lado do fim.")
    presa = [any(M.vlen(M.sub(tuple(q), tuple(f))) < 40.0 for f in fixos) for q in (P[0], P[-1])]
    if all(presa):
        raise ValueError("As duas pontas da linha estão presas a bocais: mova o equipamento (Editor do projeto) ou "
                         "seccione a linha antes de ajustar o spool.")
    if presa[1 if mover == "fim" else 0]:
        raise ValueError("A ponta do %s está presa a um bocal: desloque o outro lado." % (
            "fim" if mover == "fim" else "início"))
    vetor = M.mul(ax, delta if mover == "fim" else -delta)
    filhas = []
    for r in l.get("ramais", []):
        if mover == "fim":
            vai = r["seg"] > seg or (r["seg"] == seg and r["pos"] >= sb - TOL)
        else:
            vai = r["seg"] < seg or (r["seg"] == seg and r["pos"] <= sa + TOL)
        if vai and r.get("tag"):
            filhas.append((r["tag"], vetor))
    for it in l["itens"] + l.get("ramais", []):
        if it["seg"] != seg:
            continue
        if it["pos"] >= sb - TOL:
            it["pos"] += delta
        elif it["pos"] > sa and it["pos"] > sb + delta - 30.0:       # apoiado no tubo que encurtou
            it["pos"] = max(sa, sb + delta - 30.0)
    for k in (range(seg + 1, len(P)) if mover == "fim" else range(seg + 1)):
        P[k] = list(M.add(tuple(P[k]), vetor))
    l["pontos"] = P
    return l, filhas
