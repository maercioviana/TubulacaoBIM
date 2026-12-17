# SPDX-License-Identifier: GPL-3.0-or-later
"""Isométrico automático de uma linha (estilo Isogen, sem escala): eixo em projeção isométrica, cotas centro a centro,
coordenadas das pontas, ligações, válvulas/flanges/reduções/tês/suportes/instrumentos, soldas numeradas, norte,
lista de materiais, lista de cortes e carimbo. Saída: folha A3 do compositor ou DXF (reaproveita ``fluxograma``)."""
from __future__ import annotations

import math

from . import fluxograma as FX
from . import modelo as M

C30, S30 = math.cos(math.radians(30)), 0.5
PRETO, CINZA, AZUL = FX.PRETO, FX.CINZA, "#1f5f99"


def proj(q):
    """Isométrica com +X (leste) descendo à direita, +Y (norte) subindo à direita e +Z para cima (y do papel p/ baixo)."""
    return ((q[0] + q[1]) * C30, -((q[1] - q[0]) * S30 + q[2]))


def _mapa(l):
    """Comprimentos comprimidos por trecho (o isométrico não tem escala) -> função ponto real (mm) → desenho."""
    P = [tuple(map(float, p)) for p in l["pontos"]]
    L = [M.vlen(M.sub(P[i + 1], P[i])) for i in range(len(P) - 1)]
    maior = max(L) or 1.0
    Q, D = [(0.0, 0.0, 0.0)], []
    for i in range(len(L)):
        n = sum(1 for it in l["itens"] + l.get("ramais", []) if it["seg"] == i)
        D.append(24.0 + 50.0 * math.sqrt(L[i] / maior) + 15.0 * n)
        Q.append(M.add(Q[i], M.mul(M.unit(M.sub(P[i + 1], P[i])), D[i])))

    def mapa(q):
        _d, i, s = min((M.ponto_seg(q, P[i], P[i + 1])[0], i, M.ponto_seg(q, P[i], P[i + 1])[1]) for i in range(len(L)))
        d = D[i] * s / L[i] if L[i] else 0.0
        if 1.0 < s < L[i] - 1.0:                    # peças junto às curvas continuam separadas do vértice
            d = min(max(d, 7.0), D[i] - 7.0)
        return proj(M.add(Q[i], M.mul(M.unit(M.sub(Q[i + 1], Q[i])), d)))
    return P, L, [proj(q) for q in Q], mapa


def ligacoes(l, linhas, equips):
    """Texto do que há em cada ponta: {'inicio': ..., 'fim': ...}."""
    out = {}
    for lado, p in (("inicio", l["pontos"][0]), ("fim", l["pontos"][-1])):
        txt = {"FLANGE": "FLANGE", "TAMPAO": "TAMPÃO"}.get(l.get(lado), "PONTA LIVRE")
        for o in linhas:
            if o["tag"] != l["tag"] and any(M.vlen(M.sub(tuple(p), tuple(q))) < 5.0
                                            for q in (o["pontos"][0], o["pontos"][-1])):
                txt = "CONTINUA EM " + o["tag"]
            if lado == "inicio" and any(r.get("tag") == l["tag"] for r in o.get("ramais", [])):
                txt = ("ENTRA EM " if l.get("fluxo_inv") else "DERIVA DE ") + o["tag"]
        for e in equips:
            for b in e.get("bocais", []):
                if M.vlen(M.sub(tuple(p), tuple(b["pos"]))) < 140.0:
                    txt = "BOCAL %s · %s" % (b["nome"], e["tag"])
        out[lado] = txt
    return out


def desenho(l, lig):
    """(primitivas em mm de desenho, (x0, y0, x1, y1), análise)."""
    a = M.analisar(l)
    P, L, V, mapa = _mapa(a["linha"])
    out = []
    xs, ys = [p[0] for p in V], [p[1] for p in V]

    def linha(p, q, cor=PRETO, w=0.35):
        out.append(FX._L(p[0], p[1], q[0], q[1], cor, w))

    def texto(p, txt, pt=5.0, neg=False, cor=PRETO):
        w = FX._larg_txt(txt, pt)
        out.append(FX._T(p[0], p[1] - pt * 0.25, w, txt, pt, neg, "center", cor))
        xs.extend((p[0] - w / 2, p[0] + w / 2))
        ys.extend((p[1] - 3, p[1] + 3))

    def eixos(i):
        dx, dy = V[i + 1][0] - V[i][0], V[i + 1][1] - V[i][1]
        k = math.hypot(dx, dy) or 1.0
        u = (dx / k, dy / k)
        n = (-u[1], u[0])
        if n[1] < 0 or (abs(n[1]) < 1e-6 and n[0] < 0):
            n = (-n[0], -n[1])                       # n aponta para baixo no papel (lado das cotas)
        return u, n

    def mv(p, u, a_, n=(0, 0), b=0.0):
        return (p[0] + u[0] * a_ + n[0] * b, p[1] + u[1] * a_ + n[1] * b)

    def trecho_de(q):
        return min(range(len(L)), key=lambda i: M.ponto_seg(q, P[i], P[i + 1])[0])

    for i in range(len(L)):
        linha(V[i], V[i + 1], PRETO, 0.8)
        u, n = eixos(i)
        for p in (V[i], V[i + 1]):
            linha(mv(p, u, 0, n, 2), mv(p, u, 0, n, 12), CINZA, 0.13)
        d0, d1 = mv(V[i], u, 0, n, 11), mv(V[i + 1], u, 0, n, 11)
        linha(d0, d1, CINZA, 0.18)
        for p in (d0, d1):
            linha((p[0] - 1.2, p[1] + 1.2), (p[0] + 1.2, p[1] - 1.2), CINZA, 0.35)
        texto(mv(((d0[0] + d1[0]) / 2, (d0[1] + d1[1]) / 2), u, 0, n, 3.2), "%d" % round(L[i]), 5.5, True, AZUL)

    for e in a["elementos"]:
        k = e["kind"]
        if k in ("PIPE", "ELBOW", "BOLTS"):
            continue
        meio = M.mul(M.add(e["a"], e["b"]), 0.5)
        i = trecho_de(meio)
        u, n = eixos(i)
        c = mapa(meio)
        if k == "VALVE":
            for s in (-1, 1):
                linha(mv(c, u, 4 * s, n, -2.6), mv(c, u, 4 * s, n, 2.6), PRETO, 0.5)
            linha(mv(c, u, -4, n, -2.6), mv(c, u, 4, n, 2.6), PRETO, 0.5)
            linha(mv(c, u, -4, n, 2.6), mv(c, u, 4, n, -2.6), PRETO, 0.5)
            if e["sub"] in ("GLOBE", "BALL"):
                out.append(FX._O(c[0], c[1], 2.8, PRETO, 0.35, PRETO if e["sub"] == "BALL" else "#ffffff", 16))
            texto(mv(c, u, 0, n, -7), e.get("tag") or e["sub"], 5.0, True)
        elif k == "FLANGE":
            linha(mv(c, u, 0, n, -3), mv(c, u, 0, n, 3), PRETO, 0.6)
        elif k == "GASKET":
            if e.get("kit"):
                texto(mv(c, u, 0, n, -7), "KIT %s" % e["kit"].upper(), 4.6, True, "#c06000")
        elif k == "REDUCER":
            p = [mv(c, u, -4, n, -3), mv(c, u, 4, n, -1.4), mv(c, u, 4, n, 1.4), mv(c, u, -4, n, 3)]
            for q, r in zip(p, p[1:] + p[:1]):
                linha(q, r, PRETO, 0.5)
            texto(mv(c, u, 0, n, -7), "%s %s" % (e.get("tag") or "RED", "EXC." if e.get("exc") else "CONC."), 4.6)
        elif k == "CAP":
            linha(mv(c, u, 0, n, -3), mv(c, u, 0, n, 3), PRETO, 1.2)
        elif k == "TEE":
            c = mapa(e["centro"])
            d = proj(M.unit(M.sub(e["branch_pt"], e["centro"])))
            ponta = (c[0] + d[0] * 16, c[1] + d[1] * 16)
            linha(c, ponta, PRETO, 0.8)
            out.append(FX._O(c[0], c[1], 2.0, PRETO, 0.3, PRETO, 12))
            texto((ponta[0] + d[0] * 5, ponta[1] + d[1] * 5), "→ %s" % (e.get("filha") or "DERIVAÇÃO"), 5.0, True)
        elif k == "SUPPORT":
            p = [c, mv(c, (1, 0), -2.2, (0, 1), 4), mv(c, (1, 0), 2.2, (0, 1), 4)]
            for q, r in zip(p, p[1:] + p[:1]):
                linha(q, r, AZUL, 0.35)
            texto((c[0], c[1] + 7), e.get("tag") or "SUP", 4.4, False, AZUL)
        elif k == "INSTR":
            b = mv(c, u, 0, n, -13)
            linha(c, b, PRETO, 0.25)
            out.extend(FX.bolha_isa(e.get("tag") or e.get("ins", "I"), b[0], b[1] - 4.0, 8.0))
            ys.append(b[1] - 10)

    bolhas = []
    for s in a.get("soldas_info", []):
        u, n = eixos(trecho_de(s["pt"]))
        c = mapa(s["pt"])
        b = mv(c, u, 0, n, 5.5)                     # números do lado das cotas; tags ficam do outro
        for afasta in (-5.5, -11.0, 11.0):          # canto interno de curva: os dois números colidiriam
            if all(math.dist(b, q) >= 5.0 for q in bolhas):
                break
            b = mv(c, u, 0, n, afasta)
        bolhas.append(b)
        if s["tipo"] == "FW":                       # solda de campo: X e número em caixa
            linha((c[0] - 1.4, c[1] - 1.4), (c[0] + 1.4, c[1] + 1.4), "#c00000", 0.5)
            linha((c[0] - 1.4, c[1] + 1.4), (c[0] + 1.4, c[1] - 1.4), "#c00000", 0.5)
            out.append(("R", b[0] - 2.3, b[1] - 2.3, 4.6, 4.6, 0.0, "#c00000", 0.25, None))
        else:
            out.append(FX._O(c[0], c[1], 1.4, PRETO, 0.2, PRETO, 10))
            out.append(FX._O(b[0], b[1], 4.6, CINZA, 0.2, None, 24))
        k = 2.3 / (math.dist(c, b) or 1.0)
        linha(c, (b[0] + (c[0] - b[0]) * k, b[1] + (c[1] - b[1]) * k), CINZA, 0.13)
        texto(b, str(s["no"]), 4.2)

    for lado, i, sinal in (("inicio", 0, -1), ("fim", len(L), 1)):
        u, _n = eixos(0 if i == 0 else len(L) - 1)
        p = P[i]
        q = mv(V[i], u, 14 * sinal)
        texto((q[0], q[1] - 3), lig.get(lado, ""), 5.2, True)
        texto((q[0], q[1] + 1), "E %d  N %d  EL %+.3f" % (round(p[0]), round(p[1]), p[2] / 1000.0), 4.6, False, CINZA)
    return out, (min(xs) - 6, min(ys) - 14, max(xs) + 6, max(ys) + 16), a


def _tabela(x, y, titulo, cabec, larguras, linhas, y_max, avisos):
    """Tabela em primitivas; devolve (primitivas, y final). O que não couber é contado, não escondido."""
    h, w = 4.0, sum(larguras)
    out = [("T", x, y, w, titulo, 7.0, True, "left", PRETO)]
    y += 5.0
    cabem = max(0, int((y_max - y) / h) - 1)
    if len(linhas) > cabem:
        sobra = len(linhas) - max(cabem - 1, 0)
        linhas = linhas[:max(cabem - 1, 0)] + [["", "… mais %d linha(s): veja a Lista de materiais" % sobra]]
        avisos.append("%s: %d linha(s) não couberam na folha." % (titulo, sobra))
    for k, r in enumerate([cabec] + linhas):
        yy = y + k * h
        out.append(FX._L(x, yy, x + w, yy, CINZA, 0.18))
        cx = x
        for j, val in enumerate(r):
            lw = larguras[j]
            txt = str(val)
            max_c = int(lw / 1.0)
            out.append(("T", cx + 0.8, yy + 0.7, lw - 1.0, txt if len(txt) <= max_c else txt[:max_c - 1] + "…", 5.4,
                        k == 0, "left", PRETO))
            cx += lw
    yf = y + (len(linhas) + 1) * h
    out.append(FX._L(x, yf, x + w, yf, CINZA, 0.18))
    return out, yf


def _papel(p, s, ox, oy):
    """Como ``FX._escala``, mas o texto não encolhe junto com o desenho (legibilidade na impressão)."""
    q = FX._escala(p, s, ox, oy)
    if q[0] != "T":
        return q
    pt = max(q[5], p[5] * 1.2)
    w = q[3] * pt / (p[5] * s)
    x = q[1] - (w - q[3]) / 2.0 if q[7] == "center" else q[1]
    return ("T", x, q[2], w, q[4], pt) + q[6:]


def gerar(sessao, grupo_linha):
    """Folha A3 do isométrico de ``grupo_linha`` (dict da linha), sem tocar no documento."""
    from core import composition as C
    from . import pranchas as PR
    PR.registrar_formatos()
    l = M.preencher(dict(grupo_linha))
    linhas = [d for _g, d in sessao.linhas_cache()]
    equips = [e for _g, e in sessao.equips_cache()]
    prims, (x0, y0, x1, y1), a = desenho(l, ligacoes(l, linhas, equips))
    car = FX._modelo_carimbo() or dict(modo="nativo", campos=PR.CAMPOS_PADRAO, colunas=2, largura=180.0,
                                       desenho="classic")
    car = dict(car, campos=[[c, v or ("Isométrico " + l["tag"] if str(c).startswith("TÍTULO") else v)]
                            for c, v in car.get("campos", PR.CAMPOS_PADRAO)])
    pw, ph = FX._paper_dims("A3")
    comp = C.Composicion(name="ISO " + l["tag"], paper="A3", landscape=True, margin_mm=10.0)
    comp.border, comp.border_mm = True, 0.6
    hc = FX._altura_carimbo(car, C.Composicion(name="t", paper="A3", landscape=True, margin_mm=10.0))
    col = 180.0
    ax0, ay0, aw, ah = 14.0, 30.0, pw - col - 32.0, ph - 44.0
    s = min(1.8, aw / (x1 - x0), ah / (y1 - y0))
    ox = ax0 + (aw - (x1 - x0) * s) / 2 - x0 * s
    oy = ay0 + (ah - (y1 - y0) * s) / 2 - y0 * s
    saida = [_papel(p, s, ox, oy) for p in prims]
    avisos = list(a["avisos"])
    if s < 0.55:
        avisos.append("Isométrico muito reduzido: divida a linha (Editor do projeto ▸ Seccionar).")
    d = M.dim(l)
    saida.append(("T", 14.0, 13.0, aw - 30, "ISOMÉTRICO — " + l["tag"], 15.0, True, "left", PRETO))
    saida.append(("T", 14.0, 20.5, aw - 30, "%s · %s · série %s%s · %g bar / %g °C · cotas em mm, centro a centro · sem "
                  "escala" % (FX.T.ESPECS[l["spec"]]["nome"], M._dnlabel(l, d), d["serie"],
                              " · " + l["flange"] if M.flangeavel(l) else "", l.get("p_bar", 0), l.get("t_c", 0)),
                  6.0, False, "left", CINZA))
    nx, ny = 14.0 + aw - 14.0, 38.0                  # norte (+Y)
    u = proj((0, 1, 0))
    tip = (nx + u[0] * 14, ny + u[1] * 14)
    saida += [FX._L(nx, ny, tip[0], tip[1], PRETO, 0.8), FX._L(tip[0], tip[1], tip[0] - 5, tip[1] + 0.3, PRETO, 0.8),
              FX._L(tip[0], tip[1], tip[0] - 2.8, tip[1] + 4.2, PRETO, 0.8), FX._T(tip[0] + 3, tip[1] - 5, 6, "N", 9, True)]
    rows, peso = M.lista_materiais([a])
    tx, fundo = pw - 14.0 - col + 4.0, ph - 10.0 - hc - 3.0
    cortes = [[c.get("peca", ""), "spool %s" % c.get("spool", 1), "%d" % round(c["corte"])] for c in a.get("cortes", [])]
    reserva = min(len(cortes) + 3, 14) * 4.0 if cortes else 0.0
    t1, y = _tabela(tx, 14.0, "MATERIAIS (tubo: %.0f kg)" % peso, ["Item", "Descrição", "Qtd", "Un"], [8, 134, 20, 10],
                    [[r["item"], r["desc"], r["qtd"], r["un"]] for r in rows], fundo - reserva, avisos)
    saida += t1
    if cortes:
        saida += _tabela(tx, y + 3.0, "LISTA DE CORTES (mm)", ["Peça", "Spool", "Corte"], [86, 46, 40], cortes, fundo,
                         avisos)[0]
    saida.append(("T", 14.0, ph - 16.0, aw, "● solda de oficina (nº) · ✕ solda de campo (nº) · ▲ suporte", 5.5, False,
                  "left", CINZA))
    return dict(prims=saida, comp=comp, pw=pw, ph=ph, car=car, avisos=avisos, escala=s)
