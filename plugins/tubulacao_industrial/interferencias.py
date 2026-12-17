# SPDX-License-Identifier: GPL-3.0-or-later
"""Interferências da tubulação contra equipamentos e construção (Python puro, mm). O tubo é um cilindro em volta do
eixo (diâmetro externo + isolamento); o obstáculo são suas faces. Aberturas (furos) em faces não são consideradas."""
from __future__ import annotations

from . import modelo as M

FOLGA = 25.0


def _newell(p):
    n = [0.0, 0.0, 0.0]
    for i, a in enumerate(p):
        b = p[(i + 1) % len(p)]
        n[0] += (a[1] - b[1]) * (a[2] + b[2])
        n[1] += (a[2] - b[2]) * (a[0] + b[0])
        n[2] += (a[0] - b[0]) * (a[1] + b[1])
    return M.unit(tuple(n))


def _dentro(q, p, n):
    """O ponto ``q`` (no plano da face) está dentro do polígono ``p``?"""
    k = max(range(3), key=lambda i: abs(n[i]))
    u, v = [i for i in range(3) if i != k]
    dentro = False
    for i, a in enumerate(p):
        b = p[(i + 1) % len(p)]
        if (a[v] > q[v]) != (b[v] > q[v]) and q[u] < (b[u] - a[u]) * (q[v] - a[v]) / (b[v] - a[v]) + a[u]:
            dentro = not dentro
    return dentro


def distancia(a, b, face):
    """Menor distância entre o segmento ab e a face (polígono plano)."""
    n = _newell(face)
    if M.vlen(n) < 0.5:
        return float("inf")
    da, db = M.dot(M.sub(a, face[0]), n), M.dot(M.sub(b, face[0]), n)
    if da * db < 0 and _dentro(M.add(a, M.mul(M.sub(b, a), da / (da - db))), face, n):
        return 0.0
    melhor = float("inf")
    for p, d in ((a, da), (b, db)):
        if _dentro(M.sub(p, M.mul(n, d)), face, n):
            melhor = min(melhor, abs(d))
    for i, q in enumerate(face):
        melhor = min(melhor, M._dist_seg_seg(a, b, q, face[(i + 1) % len(face)]))
    return melhor


def _caixa(pts):
    return [(min(p[i] for p in pts), max(p[i] for p in pts)) for i in range(3)]


def _longe(c1, c2, m):
    return any(c1[i][0] - m > c2[i][1] or c2[i][0] - m > c1[i][1] for i in range(3))


def verificar(pares, obstaculos, folga=FOLGA):
    """pares = [(chave, linha)]; obstaculos = [(nome, [bocais mm], [faces mm])] -> [(nivel, tag, chave, texto)]."""
    obs = []
    for nome, bocais, faces in obstaculos:
        faces = [([tuple(p) for p in f], _caixa(f)) for f in faces if len(f) >= 3]
        if faces:
            obs.append((nome, [tuple(b) for b in bocais], faces, _caixa([p for f, _c in faces for p in f])))
    out = []
    for ch, l in pares:
        l = M.preencher(dict(l))
        P = [tuple(map(float, p)) for p in l["pontos"]]
        if len(P) < 2:
            continue
        r = M.dim(l)["od"] / 2.0 + float(l.get("isol_mm") or 0.0)
        for nome, bocais, faces, caixa in obs:
            pior = None
            for i in range(len(P) - 1):
                a, b = P[i], P[i + 1]
                L = M.vlen(M.sub(b, a))
                if L < 1.0 or _longe(_caixa([a, b]), caixa, r + folga):
                    continue
                u = M.unit(M.sub(b, a))
                corte = 2 * r + folga + 150.0           # a ponta ligada ao bocal do próprio equipamento não conta
                if i == 0 and any(M.vlen(M.sub(a, q)) < 140.0 for q in bocais):
                    a, L = M.add(a, M.mul(u, corte)), L - corte
                if i == len(P) - 2 and any(M.vlen(M.sub(P[-1], q)) < 140.0 for q in bocais):
                    b, L = M.sub(b, M.mul(u, corte)), L - corte
                if L <= 0:
                    continue
                cs = _caixa([a, b])
                for f, cf in faces:
                    if not _longe(cs, cf, r + folga):
                        d = distancia(a, b, f)
                        if d < r + folga and (pior is None or d < pior[0]):
                            pior = (d, i)
            if pior:
                d, i = pior
                if d < r - 0.5:
                    out.append(("erro", l["tag"], ch, "Interferência: trecho %d invade %s em %.0f mm." % (
                        i + 1, nome, r - d)))
                else:
                    out.append(("aviso", l["tag"], ch, "Folga insuficiente: trecho %d a %.0f mm de %s (mínimo %.0f mm)." %
                                (i + 1, d - r, nome, folga)))
    return out
