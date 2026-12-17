# SPDX-License-Identifier: GPL-3.0-or-later
"""Encaixe de equipamentos nas pontas de linha: entrada/saída alinhadas com a tubulação.

Ao posicionar um equipamento perto da ponta livre de uma linha, o programa escolhe o bocal adequado, gira o
equipamento (yaw) para que o eixo do bocal fique alinhado com o último trecho da linha e o desloca para que o
flange do bocal encoste na ponta. Se o alinhamento exato for impossível (linha vertical x bocal lateral, ou o
inverso) o terminal da linha é modificado: acrescenta-se uma perna reta de ajuste (com curva) até o bocal. Se o
diâmetro do bocal difere do da linha, o diâmetro do bocal do equipamento é ajustado ao da linha.
Tudo em mm.
"""
from __future__ import annotations

import copy
import math

from . import equip as E
from . import modelo as M
from . import tabelas as T

RAIO_BUSCA = 3000.0           # distância máxima (mm) entre o mouse e a ponta da linha
_memo: dict = {}


def pontas_livres(linhas, equips):
    """[(grupo, linha, lado, ponto, u)] — pontas de linha sem equipamento ligado. ``u`` aponta para fora da linha."""
    noz = [tuple(b["pos"]) for _g, e in equips for b in e.get("bocais", [])]
    out = []
    for g, l in linhas:
        P = l["pontos"]
        if len(P) < 2:
            continue
        for lado, i, j in (("fim", -1, -2), ("inicio", 0, 1)):
            if lado == "inicio" and float(l.get("anexo_M", 0) or 0) > 0:
                continue                                   # início preso a um tê
            pe, pv = tuple(P[i]), tuple(P[j])
            if any(M.vlen(M.sub(pe, n)) < 40.0 for n in noz):
                continue
            out.append((g, l, lado, pe, M.unit(M.sub(pe, pv))))
    return out


def _rot(p, yaw):
    ca, sa = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca, p[2])


def _colocar(eq, bocais, i, ponta, hover):
    """Pose (x, y, z, yaw) do equipamento para o bocal ``i`` ligar na ponta. None se for impossível."""
    _g, l, _lado, pe, u = ponta
    b = bocais[i]
    pn, dn = b["pos"], b["dir"]
    yaw0 = float(eq.get("yaw", 0.0) or 0.0)
    horiz_n, horiz_u = abs(dn[2]) < 0.5, abs(u[2]) < 0.5
    alinhado = True
    if horiz_n and horiz_u:
        yaw = (math.degrees(math.atan2(-u[1], -u[0]) - math.atan2(dn[1], dn[0]))) % 360.0
    elif not horiz_n and not horiz_u:
        if dn[2] * u[2] >= 0:
            return None                                   # bocal olhando para o mesmo lado em que a linha segue
        yaw = yaw0
    else:
        alinhado = False
        yaw = yaw0
        if horiz_n and hover is not None:                 # linha vertical: corpo do equipamento do lado do mouse
            hx, hy = pe[0] - hover[0], pe[1] - hover[1]
            if math.hypot(hx, hy) > 200.0:
                yaw = (math.degrees(math.atan2(hy, hx) - math.atan2(dn[1], dn[0]))) % 360.0
    pr, dr = _rot(pn, yaw), _rot(dn, yaw)
    perna = None
    if alinhado:
        N = pe
    else:
        leg = max(2.5 * b["de"], 450.0)
        N = M.sub(pe, M.mul(dr, leg))
        perna = N
    org = M.sub(N, pr)
    custo = 0.0 if alinhado else 1000.0
    if org[2] < -1.0:
        custo += 300.0                                       # base abaixo do nível 0
    if hover is not None:
        custo += 0.1 * math.hypot(org[0] - hover[0], org[1] - hover[1])
    d = M.dim(l)
    desvio = abs(b["de"] - d["od"])
    if desvio > 1.5:
        custo += 50.0 if _param_dn(eq, b, d) else 500.0
    return dict(x=org[0], y=org[1], z=org[2], yaw=yaw, alinhado=alinhado, perna=perna, N=N, custo=custo, i=i,
                dr=dr, desvio=desvio)


def _param_dn(eq, b, d):
    for par in ("dn_proc", "dn_aux"):
        if str(b.get("nps")) == str(eq.get(par)) and d.get("nps"):
            return par
    return None


def _chave_eq(eq):
    return (eq["tipo"], eq.get("D"), eq.get("L"), eq.get("escala"), eq.get("dn_proc"), eq.get("dn_aux"), eq.get("classe"))


def bocais_locais(eq):
    return _local(eq)[1]


def caixa_local(eq):
    """Caixa envolvente (x0, x1, y0, y1, z0, z1) do corpo do equipamento no referencial local."""
    return _local(eq)[0]


def _local(eq):
    k = _chave_eq(eq)
    r = _memo.get(k)
    if r is None:
        if len(_memo) > 60:
            _memo.clear()
        malha, bocais = E.construir_local(copy.deepcopy(eq))
        pts = [p for f in malha.f for p in f[0]]
        if pts:
            caixa = (min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts), max(p[1] for p in pts),
                     max(0.0, min(p[2] for p in pts)), max(p[2] for p in pts))
        else:
            caixa = (0.0, 0.0, 0.0, 0.0, 0.0, 0.0)
        r = (caixa, bocais)
        _memo[k] = r
    return r


def candidatos(eq, hover, pontas):
    """Opções de encaixe ordenadas (melhor primeiro): [dict(ponta, i, pose…)]."""
    if hover is None:
        return []
    bocais = bocais_locais(eq)
    out = []
    pr = [p for p in pontas if M.vlen(M.sub(p[3], hover)) <= RAIO_BUSCA]
    if not pr:
        return []
    pr.sort(key=lambda p: M.vlen(M.sub(p[3], hover)))
    ponta = pr[0]                                          # só a ponta mais próxima do mouse
    for i in range(len(bocais)):
        c = _colocar(eq, bocais, i, ponta, hover)
        if c is not None:
            c["ponta"] = ponta
            out.append(c)
    out.sort(key=lambda c: c["custo"])
    return out


def resolver(eq, c, hover):
    """Aplica o candidato ao equipamento (ajusta o diâmetro do bocal se preciso). -> dict(eq, c, aviso, g, l, lado)."""
    ponta = c["ponta"]
    _g, l, lado, _pe, _u = ponta
    d = M.dim(l)
    eq2 = copy.deepcopy(eq)
    aviso = []
    bocais = bocais_locais(eq2)
    b = bocais[c["i"]]
    if abs(b["de"] - d["od"]) > 1.5:
        aviso.append("bocal %s (%.0f mm) x linha %.0f mm: redução inserida automaticamente" % (b["nome"], b["de"],
                                                                                              d["od"]))
    eq2.update(x=c["x"], y=c["y"], z=c["z"], yaw=c["yaw"])
    nz = bocais_locais(eq2)[c["i"]]
    if c["z"] < -5.0:
        aviso.append("linha baixa para este equipamento: será criado um desvio em Z automaticamente")
    if c["perna"] is not None:
        aviso.append("terminal da linha alterado: perna de ajuste de %.0f mm até o bocal %s" % (
            M.vlen(M.sub(c["perna"], ponta[3])), nz["nome"]))
    return dict(eq=eq2, c=c, aviso=aviso, g=ponta[0], l=ponta[1], lado=ponta[2], noz=nz["nome"])


def linha_ajustada(enc):
    """Cópia da linha com o terminal ligado ao bocal (flange, classe e perna de ajuste, se houver)."""
    l = copy.deepcopy(enc["l"])
    lado, c = enc["lado"], enc["c"]
    eq = enc["eq"]
    if eq.get("classe") in T.CLASSES_FLANGE:
        l["flange"] = eq["classe"]
    if M.flangeavel(l):
        l[lado] = "FLANGE"
    if c["perna"] is not None:
        pt = [float(x) for x in c["perna"]]
        if lado == "fim":
            l["pontos"].append(pt)
        else:
            l["pontos"].insert(0, pt)
            for it in l.get("itens", []):
                it["seg"] += 1
            for r in l.get("ramais", []):
                r["seg"] += 1
    return l


# ====================================================================== equipamento EM SÉRIE num trecho reto
def _perp_e_proj(A, ax, p):
    t = M.dot(M.sub(p, A), ax)
    return t, M.vlen(M.sub(p, M.add(A, M.mul(ax, t))))


def _rota_saida(pj, dj, de, P, k, ax, cantos=None):
    """Caminho da linha que sai do bocal de saída até voltar ao eixo original. -> (pre, s_start) ou None.

    Bocal de saída voltado para CIMA (bomba horizontal, p.ex.) e linha horizontal em X ou Y: a tubulação sobe até acima do
    corpo (``cantos`` = cantos da caixa do equipamento no mundo), passa POR CIMA dele paralela ao eixo da linha, passa do
    fim do equipamento e desce de volta ao eixo, religando-se ao restante da linha."""
    A = tuple(P[k])
    t, off = _perp_e_proj(A, ax, pj)
    if cantos and dj[2] > 0.9 and abs(ax[2]) < 0.05:
        folga = max(2.5 * de, 400.0)
        topo = max(c[2] for c in cantos)
        h = max(folga, topo + folga - pj[2])
        C1 = M.add(pj, M.mul(dj, h))
        t1 = M.dot(M.sub(C1, A), ax)
        fim = max(M.dot(M.sub(c, A), ax) for c in cantos) + folga
        s2 = max(fim, t1 + folga)
        C1b = M.add(C1, M.mul(ax, s2 - t1))
        C3 = M.add(A, M.mul(ax, s2))
        return [pj, C1, C1b, C3], s2
    if off < 5.0 and M.dot(dj, ax) > 0.98:
        pre = [pj]
    else:
        leg = max(2.5 * de, 450.0)
        C1 = M.add(pj, M.mul(dj, leg))
        t1, _o = _perp_e_proj(A, ax, C1)
        C2 = M.add(A, M.mul(ax, t1))
        v = M.sub(C2, C1)
        if M.vlen(v) > 5.0 and M.dot(M.unit(v), dj) < -0.5:       # voltaria pelo mesmo caminho: degrau em U
            C1b = M.add(C1, M.mul(ax, leg))
            C2 = M.add(A, M.mul(ax, _perp_e_proj(A, ax, C1b)[0]))
            pre = [pj, C1, C1b, C2]
        else:
            pre = [pj, C1] + ([C2] if M.vlen(v) > 5.0 else [])
    return pre, M.dot(M.sub(pre[-1], A), ax)


def _montar_serie(eq, bocais, i, j, ponta, hover, P, k, s, L, fixos):
    g, l, _lado, p, ax = ponta
    c = _colocar(eq, bocais, i, ponta, hover)
    if c is None:
        return None
    pose = (c["x"], c["y"], c["z"])
    pj = M.add(_rot(bocais[j]["pos"], c["yaw"]), pose)
    dj = _rot(bocais[j]["dir"], c["yaw"])
    if M.dot(dj, ax) < -0.5:
        return None
    x0, x1, y0, y1, z0, z1 = caixa_local(eq)
    cantos = [tuple(M.add(_rot((x, y, z), c["yaw"]), pose)) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    r = _rota_saida(pj, dj, bocais[j]["de"], P, k, ax, cantos)
    s_start = r[1]
    if s_start < s + 40.0:
        return None
    falta = max(0.0, s_start + 200.0 - L)
    if falta > 0 and any(M.vlen(M.sub(tuple(P[-1]), f)) < 40.0 for f in fixos):
        return None
    d = M.dim(l)
    custo = c["custo"] + (0.0 if len(r[0]) == 1 else 150.0 + 50.0 * (len(r[0]) - 1)) + 0.02 * _perp_e_proj(
        tuple(P[k]), ax, pj)[1]
    if abs(bocais[j]["de"] - d["od"]) > 1.5:
        custo += 50.0 if _param_dn(eq, bocais[j], d) else 500.0
    c = dict(c, kind="trecho", j=j, pre=r[0], s_start=s_start, falta=falta, custo=custo, k=k, s=s, L=L, ax=ax,
             ponta=ponta, pj=pj)
    return c


def candidatos_trecho(eq, hover, linhas, equips):
    """Opções para cortar um trecho reto (qualquer eixo) e ligar entrada e saída do equipamento."""
    if hover is None:
        return []
    fixos = [tuple(b["pos"]) for _g, e in equips for b in e.get("bocais", [])]
    melhor = None
    for g, l in linhas:
        P = l["pontos"]
        od = M.dim(l)["od"]
        for k in range(len(P) - 1):
            dist, s, L = M.ponto_seg(hover, tuple(P[k]), tuple(P[k + 1]))
            if dist <= od + 450.0 and (melhor is None or dist < melhor[0]):
                melhor = (dist, g, l, k, s, L)
    if melhor is None:
        return []
    _d, g, l, k, s, L = melhor
    if l.get("fluxo_inv") and not l.get("anexo_M") and not any(it["tipo"] == "REDUCER" for it in l["itens"]):
        from .nivelar import _inverter                   # escreve a linha no sentido do fluxo antes de cortar
        l = _inverter(l)
        k, s = len(l["pontos"]) - 2 - k, L - s
    P = l["pontos"]
    lo, hi = M.limites_trecho(l, k)
    if hi - lo < 400.0:
        return []
    s = max(lo + 200.0, min(hi - 200.0, s))
    ax = M.unit(M.sub(tuple(P[k + 1]), tuple(P[k])))
    p = M.add(tuple(P[k]), M.mul(ax, s))
    ponta = (g, l, "meio", p, ax)
    bocais = bocais_locais(eq)
    out = []
    for i in range(len(bocais)):
        for j in range(len(bocais)):
            if i != j:
                c = _montar_serie(eq, bocais, i, j, ponta, hover, P, k, s, L, fixos)
                if c is not None:
                    out.append(c)
    out.sort(key=lambda c: c["custo"])
    return out


def resolver_trecho(eq, c, hover, equips):
    ponta = c["ponta"]
    g, l, _lado, p, ax = ponta
    d = M.dim(l)
    eq2 = copy.deepcopy(eq)
    aviso = []
    if l.get("fluxo_inv"):                               # ramal ou linha com redução: não dá para reescrever
        aviso.append("linha com fluxo invertido: confira a entrada e a saída do equipamento")
    fixos = [tuple(b["pos"]) for _g, e in equips for b in e.get("bocais", [])]
    for idx in (c["i"], c["j"]):
        b = bocais_locais(eq2)[idx]
        if abs(b["de"] - d["od"]) > 1.5:
            aviso.append("bocal %s (%.0f mm): redução inserida automaticamente" % (b["nome"], b["de"]))
    bocais = bocais_locais(eq2)
    c2 = _montar_serie(eq2, bocais, c["i"], c["j"], ponta, hover, l["pontos"], c["k"], c["s"], c["L"], fixos)
    if c2 is not None:
        c = c2
    eq2.update(x=c["x"], y=c["y"], z=c["z"], yaw=c["yaw"])
    if c["perna"] is not None:
        aviso.append("entrada com perna de ajuste de %.0f mm" % M.vlen(M.sub(c["perna"], p)))
    if len(c["pre"]) > 1:
        aviso.append("saída religada ao eixo com %d trecho(s) de ajuste" % (len(c["pre"]) - 1))
    if c["falta"] > 0:
        aviso.append("linha a jusante deslocada %.0f mm" % c["falta"])
    if c["z"] < -5.0:
        aviso.append("base a z = %.2f m (abaixo do nível 0: suba a linha)" % (c["z"] / 1000.0))
    ni, nj = bocais[c["i"]]["nome"], bocais[c["j"]]["nome"]
    return dict(eq=eq2, c=c, aviso=aviso, g=g, l=l, lado="meio", noz="%s → %s" % (ni, nj), tipo="trecho")


def dividir(enc):
    """-> (linha a montante, linha a jusante) com o equipamento no meio, bocais ligados por flange."""
    l, c, eq = enc["l"], enc["c"], enc["eq"]
    P = [list(map(float, q)) for q in l["pontos"]]
    k, s, ax = c["k"], c["s"], c["ax"]
    p = M.add(tuple(P[k]), M.mul(ax, s))
    up, dn = copy.deepcopy(l), copy.deepcopy(l)
    cls = eq.get("classe")
    for x in (up, dn):
        if cls in T.CLASSES_FLANGE:
            x["flange"] = cls
    Ni = c["N"]
    up["pontos"] = P[:k + 1] + ([list(p)] if c["perna"] is not None else []) + [list(Ni)]
    up["itens"] = [it for it in l.get("itens", []) if it["seg"] < k or (it["seg"] == k and it["pos"] < s - 40.0)]
    up["ramais"] = [r for r in l.get("ramais", []) if r["seg"] < k or (r["seg"] == k and r["pos"] < s - 40.0)]
    if M.flangeavel(up):
        up["fim"] = "FLANGE"
    pre = [list(q) for q in c["pre"]]
    rest = [list(M.add(tuple(q), M.mul(ax, c["falta"]))) for q in P[k + 1:]]
    dn["pontos"] = pre + rest
    k0 = len(pre)
    dn["anexo_M"] = 0.0
    novos, novos_r = [], []
    for it in l.get("itens", []):
        if it["seg"] > k:
            it = dict(it, seg=it["seg"] - (k + 1) + k0)
            novos.append(it)
        elif it["seg"] == k and it["pos"] > c["s_start"] + 40.0:
            novos.append(dict(it, seg=k0 - 1, pos=it["pos"] - c["s_start"]))
    for r in l.get("ramais", []):
        if r["seg"] > k:
            novos_r.append(dict(r, seg=r["seg"] - (k + 1) + k0))
        elif r["seg"] == k and r["pos"] > c["s_start"] + 40.0:
            novos_r.append(dict(r, seg=k0 - 1, pos=r["pos"] - c["s_start"]))
    dn["itens"], dn["ramais"] = novos, novos_r
    if M.flangeavel(dn):
        dn["inicio"] = "FLANGE"
    perdidos = len(l.get("itens", [])) - len(up["itens"]) - len(novos)
    return up, dn, perdidos
