# SPDX-License-Identifier: GPL-3.0-or-later
"""Núcleo de cálculo e geometria (Python puro, sem Qt).

Uma *linha* é um dict (tudo em mm)::

    dict(tag, servico, spec, serie, dn, flange, inicio, fim, raio, parafusos, oco,
         pontos=[[x,y,z],...], itens=[...], ramais=[...], anexo_M=0.0)

    item   = dict(tipo in GATE/GLOBE/BALL/CHECK/BUTTERFLY/JOINT/REDUCER, seg, pos (mm do
             início do trecho, ao centro), fim 'FL'|'BW', para (id da linha de tabela p/ REDUCER),
             exc (redução excêntrica), tag)
    ramal  = dict(seg, pos, dn (id da derivação), dir [x,y,z], tag)

``analisar`` devolve os elementos (tubos, curvas, tês, flanges, válvulas...);
``construir`` os converte em faces coloridas para o IngeTrazo.
"""
from __future__ import annotations

import math
import re

from . import engenharia as E
from . import residencial as RES
from . import tabelas as T

TOL = 0.5
KINDS_VALV = list(T.VALVULAS)


# ------------------------------------------------------------------ vetores
def sub(a, b): return (a[0] - b[0], a[1] - b[1], a[2] - b[2])
def add(a, b): return (a[0] + b[0], a[1] + b[1], a[2] + b[2])
def mul(a, k): return (a[0] * k, a[1] * k, a[2] * k)
def dot(a, b): return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
def vlen(a): return math.sqrt(dot(a, a))
def cross(a, b): return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def unit(a):
    n = vlen(a)
    return (a[0] / n, a[1] / n, a[2] / n) if n > 1e-9 else (0.0, 0.0, 0.0)


def base(d, ref=None):
    """(u, v) com u×v = d, ambos perpendiculares a d."""
    if ref is None:
        ref = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
    u = unit(sub(ref, mul(d, dot(ref, d))))
    return u, cross(d, u)


def ponto_seg(p, a, b):
    ab = sub(b, a)
    L = vlen(ab)
    if L < 1e-9:
        return vlen(sub(p, a)), 0.0, 0.0
    d = mul(ab, 1.0 / L)
    s = max(0.0, min(L, dot(sub(p, a), d)))
    return vlen(sub(p, add(a, mul(d, s)))), s, L


# ------------------------------------------------------------------ dimensões
def nova_linha(servico="GENERICO", tag="L-001"):
    sv = T.SERVICOS[servico]
    sp = T.ESPECS[sv["spec"]]
    row = sv["dn"] if any(r["id"] == sv["dn"] for r in sp["rows"]) else sp["rows"][0]["id"]
    return dict(tag=tag, servico=servico, spec=sv["spec"], serie=sv["serie"], dn=row,
                flange=sv.get("flange", "ASME 150"), inicio="LIVRE", fim="LIVRE", raio=0.0,
                parafusos=True, oco=True, pontos=[], itens=[], ramais=[], anexo_M=0.0,
                mat_key="", p_bar=10.0, t_c=60.0, corr=1.5, vazao=0.0, rho=998.0, mu=1.0, isol_mm=0.0,
                max_spool=6000.0, gap=2.0, extra_campo=0.0, fluxo_inv=False)


def sentido(l):
    """+1: o fluxo vai do primeiro ao último ponto; -1: a linha foi invertida (a geometria não muda)."""
    return -1.0 if l.get("fluxo_inv") else 1.0


def preencher(l):
    """Completa campos ausentes (documentos antigos / edição manual)."""
    ref = nova_linha(l.get("servico", "GENERICO"), l.get("tag", "L-001"))
    for k, v in ref.items():
        l.setdefault(k, v)
    if l["spec"] not in T.ESPECS:
        l["spec"] = ref["spec"]
    sp = T.ESPECS[l["spec"]]
    if not any(r["id"] == l["dn"] for r in sp["rows"]):
        l["dn"] = sp["rows"][0]["id"]
    return l


def dim(l, row=None):
    spec = l["spec"]
    r = T.linha(spec, row or l["dn"])
    serie = l["serie"]
    if serie not in r["esp"]:
        ok = T.series_da_linha(spec, r["id"])
        serie = T.ESPECS[spec]["serie_pad"] if T.ESPECS[spec]["serie_pad"] in ok else ok[0]
    t = r["esp"][serie]
    return dict(row=r["id"], nps=r["nps"], dn=r["dn"], od=r["de"], wt=t, id=max(r["de"] - 2 * t, 0.1), serie=serie)


RAIO_PADRAO = {"aco": 1.5, "inox": 1.5, "aco_rosca": 1.0, "pvc": 1.0, "cpvc": 1.0, "ppr": 1.0, "cobre": 1.0,
               "fofo": 1.0, "fd": 2.0, "pe": 2.0}


def _fam(l):
    return T.ESPECS[l["spec"]]["familia"]


def _aco(l):
    return _fam(l) in ("aco", "inox")


def mat_eng(l):
    """Chave de engenharia (engenharia.MATERIAIS) da linha, ou None se o material não é aço/inox."""
    fam = _fam(l)
    if fam == "aco":
        k = l.get("mat_key") or "A106-B"
        return k if E.MATERIAIS.get(k, {}).get("fam") == "fer" else "A106-B"
    if fam == "inox":
        k = l.get("mat_key") or "A312-TP304"
        return k if E.MATERIAIS.get(k, {}).get("fam") == "aus" else "A312-TP304"
    return None


def mat_comp(l):
    """Materiais por componente (tubo, conexão, flange, válvula, parafuso, junta) ou None."""
    k = mat_eng(l)
    if not k:
        return None
    mc = dict(E.MAT_COMP[E.MATERIAIS[k]["fam"]])
    mc["tubo"] = E.TUBO_MAT.get(k, mc["tubo"])
    return mc


def raio_curva(l, d):
    m = l.get("raio") or (0.6 if RES.estilo(l) else RAIO_PADRAO.get(_fam(l), 1.0))   # residencial: joelho
    if _aco(l) and d["nps"]:
        if d["nps"] == "1/2":
            b = 38.1
        else:
            b = 1.5 * T.nps_pol(d["nps"]) * 25.4
        return b * m / 1.5
    return m * d["od"]


def tangente(l, d, theta):
    return raio_curva(l, d) * math.tan(theta / 2.0)


def tee_c(l, d):
    if _aco(l) and d["nps"]:
        return T.tee_c(d["nps"], d["dn"])
    return max(30.0, 1.25 * d["od"])


def red_h(l, d1, d2):
    big = d1 if d1["od"] >= d2["od"] else d2
    if _aco(l) and big["nps"]:
        return T.reducer_h(big["nps"], big["dn"])
    return max(50.0, 1.8 * (d1["od"] + d2["od"]) / 2 * 0.6 + abs(d1["od"] - d2["od"]) * 1.5)


def cap_len(l, d):
    if _aco(l) and d["nps"]:
        return T.cap_e(d["nps"], d["dn"])
    return max(20.0, 0.45 * d["od"])


def flangeavel(l):
    return bool(T.ESPECS[l["spec"]]["flange"]) and T.flange_dados(l["flange"], dn=1) is not None


def flange_info(l, d):
    if not flangeavel(l):
        return None
    f = T.flange_dados(l["flange"], nps=d["nps"] or None, dn=d["dn"])
    return f


GASKET = 3.0


# ------------------------------------------------------------------ análise
def _eixos_excentricos(l, P, dirs, reds, dstart, avisos):
    """A redução excêntrica muda o eixo em (r1 - r2). A ponta que a pediu (``auto``: bocal/união) fica no lugar e a
    cota do outro lado se desloca até um trecho paralelo ao desvio absorver, ou até uma ponta livre.
    -> (desvio por vértice, {seg: [(pos, vetor)]}, ids das excêntricas sem solução, desenhadas concêntricas)."""
    n = len(P)
    D = [(0.0, 0.0, 0.0)] * n
    proprios, falhas = {}, set()
    autos = {r.get("auto") for rs in reds for r in rs}
    livre_ini = l.get("inicio") == "LIVRE" and not float(l.get("anexo_M") or 0) and "inicio" not in autos
    livre_fim = l.get("fim") == "LIVRE" and "fim" not in autos
    for k, rs in enumerate(reds):
        cur, vecs = dstart[k], []
        for r in rs:
            d2 = dim(l, r.get("para") or cur["row"])
            if r.get("exc"):
                vecs.append((r, mul(up_vec(dirs[k], r.get("giro", 0.0)), (cur["od"] - d2["od"]) / 2.0)))
            cur = d2
        if not vecs:
            continue
        net = (0.0, 0.0, 0.0)
        for _r, v in vecs:
            net = add(net, v)
        if vlen(net) > 0.1:                 # em par (válvula entre duas reduções) o desvio se anula no próprio trecho
            lados = []
            if not any(r.get("auto") == "fim" for r, _v in vecs):
                lados.append((net, range(k + 1, n), 0, livre_fim))
            if not any(r.get("auto") == "inicio" for r, _v in vecs):
                lados.append((mul(net, -1.0), range(k, -1, -1), -1, livre_ini))
            absorvido = solto = None
            for v, caminho, passo, livre in lados:
                verts = []
                for j in caminho:
                    verts.append(j)
                    viz = j + passo                                     # trecho seguinte no sentido do caminho
                    if 0 <= viz < n - 1 and vlen(cross(dirs[viz], v)) <= 0.01 * vlen(v):
                        absorvido = absorvido or (v, verts)
                        break
                else:
                    if livre:
                        solto = solto or (v, verts)
            escolha = absorvido or solto
            if escolha is None:
                falhas.update(id(r) for r, _v in vecs)
                avisos.append("Trecho %d: redução excêntrica sem trecho que absorva o desnível; desenhada concêntrica."
                              % (k + 1))
                continue
            for j in escolha[1]:
                D[j] = add(D[j], escolha[0])
        proprios[k] = [(r["pos"], v) for r, v in vecs]
    return D, proprios, falhas


class _Ctx:
    def __init__(self):
        self.n = 0
        self.avisos = []


def _el(ctx, l, kind, a, b, d, d2=None, **kw):
    ctx.n += 1
    e = dict(id=ctx.n, kind=kind, a=a, b=b, d=d, d2=d2 or d, linha=l["tag"])
    e.update(kw)
    e["c"] = mul(add(a, b), 0.5)
    e["length"] = vlen(sub(b, a))
    return e


def analisar(l):
    """-> dict(elementos, trechos, avisos, soldas)."""
    preencher(l)
    ctx = _Ctx()
    P = [tuple(float(c) for c in p) for p in l["pontos"]]
    n = len(P)
    if n < 2:
        return dict(elementos=[], trechos=[], avisos=[], soldas=[], linha=l)
    nseg = n - 1
    dirs = [unit(sub(P[i + 1], P[i])) for i in range(nseg)]
    Ls = [vlen(sub(P[i + 1], P[i])) for i in range(nseg)]
    for i, L in enumerate(Ls):
        if L < 1.0:
            ctx.avisos.append("Trecho %d com comprimento nulo." % (i + 1))
    itens = sorted([it for it in l["itens"] if 0 <= it["seg"] < nseg], key=lambda it: (it["seg"], it["pos"]))
    reds = [[it for it in itens if it["seg"] == i and it["tipo"] == "REDUCER"] for i in range(nseg)]
    d0 = dim(l, l.get("dn_ini"))             # diâmetro da ponta inicial (adaptado ao bocal); l["dn"] é o nominal
    cur = d0
    dstart = []
    for i in range(nseg):
        dstart.append(cur)
        for r in reds[i]:
            cur = dim(l, r.get("para") or cur["row"])

    def dim_at(i, s):
        c = dstart[i]
        for r in reds[i]:
            if r["pos"] < s:
                c = dim(l, r.get("para") or c["row"])
        return c

    D, proprios, sem_eixo = _eixos_excentricos(l, P, dirs, reds, dstart, ctx.avisos)

    def pt(i, s):
        p = add(add(P[i], D[i]), mul(dirs[i], s))
        for pos, v in proprios.get(i, ()):
            if pos < s:
                p = add(p, v)
        return p

    for i in range(nseg):                                   # trechos que absorvem o desvio mudam de comprimento
        net = (0.0, 0.0, 0.0)
        for _pos, v in proprios.get(i, ()):
            net = add(net, v)
        Ls[i] += dot(sub(sub(D[i + 1], D[i]), net), dirs[i])
    T_ = [0.0] * n
    theta = [0.0] * n
    for i in range(1, nseg):
        cs = max(-1.0, min(1.0, dot(dirs[i - 1], dirs[i])))
        th = math.acos(cs)
        if th > math.radians(1.0):
            theta[i] = th
            T_[i] = tangente(l, dim_at(i - 1, Ls[i - 1]), th)
    els = []
    sup_els = []
    ins_els = []
    pf = flangeavel(l)
    for i in range(nseg):
        L = Ls[i]
        lo_b = T_[i] if i > 0 else 0.0
        hi_b = L - T_[i + 1] if i < nseg - 1 else L
        ivs = []
        if i == 0:
            if l.get("anexo_M", 0) > 0:
                lo_b = float(l["anexo_M"])
            elif l.get("inicio") == "FLANGE" and pf:
                fi = flange_info(l, d0)
                y = fi["y"]
                g0 = GASKET if l.get("kit_inicio") else 0.0
                grp = [_el(ctx, l, "GASKET", pt(i, 0), pt(i, g0), d0, fl=fi, kit=l["kit_inicio"])] if g0 else []
                ivs.append((0.0, g0 + y, grp + [_el(ctx, l, "FLANGE", pt(i, g0), pt(i, g0 + y), d0, fl=fi, face=0)]))
        if i == nseg - 1:
            de = dim_at(i, L)
            if l.get("fim") == "FLANGE" and pf:
                fi = flange_info(l, de)
                y = fi["y"]
                g1 = GASKET if l.get("kit_fim") else 0.0
                grp = [_el(ctx, l, "GASKET", pt(i, L - g1), pt(i, L), de, fl=fi, kit=l["kit_fim"])] if g1 else []
                ivs.append((L - y - g1, L, [_el(ctx, l, "FLANGE", pt(i, L - y - g1), pt(i, L - g1), de, fl=fi, face=1)] + grp))
            elif l.get("fim") == "TAMPAO":
                e = cap_len(l, de)
                ivs.append((L - e, L, [_el(ctx, l, "CAP", pt(i, L - e), pt(i, L), de)]))
            elif l.get("fim") in T.TERMINAIS:                 # residencial: joelho com bucha, adaptador de caixa…
                e = RES.comprimento_terminal(l["fim"], de["od"])
                ivs.append((L - e, L, [_el(ctx, l, "VALVE", pt(i, L - e), pt(i, L), de, sub=l["fim"], vfim="BW",
                                           tag="", giro=float(l.get("giro_fim", 0.0) or 0.0))]))
        for it in [x for x in itens if x["seg"] == i]:
            s = it["pos"]
            k = it["tipo"]
            ds = dim_at(i, s)
            giro = float(it.get("giro", 0.0) or 0.0)
            inv = bool(it.get("inv"))
            if k == "INSTR":
                w = 380.0 if it.get("ins") == "PDT" else max(120.0, 0.9 * ds["od"])
                ins_els.append(_el(ctx, l, "INSTR", pt(i, s - w / 2), pt(i, s + w / 2), ds, ins=it.get("ins", "PI"),
                                   giro=giro, tag=it.get("tag", "")))
                continue
            if k == "SUPPORT":
                w = max(60.0, 0.9 * ds["od"])
                sub_ = it.get("sup", "SHOE")
                dz = pt(i, s)[2] - (P[i][2] + dirs[i][2] * s)      # tubo deslocado: a base do suporte não sai do lugar
                alt = float(it.get("alt", 300.0)) + (-dz if sub_ in ("HANGER", "CLAMP") else dz)
                sup_els.append(_el(ctx, l, "SUPPORT", pt(i, s - w / 2), pt(i, s + w / 2), ds, sub=sub_,
                                   giro=giro, alt=alt, tag=it.get("tag", "")))
                continue
            if k == "REDUCER":
                d2 = dim(l, it.get("para") or ds["row"])
                h = red_h(l, ds, d2)
                e = _el(ctx, l, "REDUCER", pt(i, s - h / 2), pt(i, s + h / 2), ds, d2, eixo=dirs[i],
                        exc=bool(it.get("exc")) and id(it) not in sem_eixo, giro=giro, tag=it.get("tag", ""))
                e["length"] = h                                    # a/b são os centros das faces (eixos diferentes)
                ivs.append((s - h / 2, s + h / 2, [e]))
            elif k == "JOINT" and not pf:
                ctx.avisos.append("Junta flangeada ignorada: este material não tem flanges.")
                continue
            elif k == "JOINT" or (k in T.VALVULAS and it.get("fim", "FL") == "FL" and pf):
                fi = flange_info(l, ds)
                g = GASKET
                mid = T.valvula_ftf(k, l["flange"], ds["nps"], ds["dn"], ds["od"], True) if k in T.VALVULAS else 0.0
                total = 2 * fi["y"] + 2 * g + mid if mid else 2 * fi["y"] + g
                x = s - total / 2
                grupo = []

                def seg_el(kind, ln, **kw):
                    nonlocal x
                    e = _el(ctx, l, kind, pt(i, x), pt(i, x + ln), ds, **kw)
                    x += ln
                    return e
                grupo.append(seg_el("FLANGE", fi["y"], fl=fi, face=1))
                grupo.append(seg_el("GASKET", g, fl=fi, tag=it.get("tag", "") if k == "JOINT" else ""))
                if mid:
                    grupo.append(seg_el("VALVE", mid, sub=k, vfim="FL", fl=fi, tag=it.get("tag", ""), giro=giro, inv=inv,
                                        fluxo=mul(dirs[i], sentido(l))))
                    grupo.append(seg_el("GASKET", g, fl=fi))
                grupo.append(seg_el("FLANGE", fi["y"], fl=fi, face=0))
                if l.get("parafusos", True):
                    t = fi["t"]
                    f1 = grupo[0]["b"]
                    grupo.append(_el(ctx, l, "BOLTS", add(f1, mul(dirs[i], -t)),
                                     add(f1, mul(dirs[i], g + t)), ds, fl=fi))
                    f2 = grupo[-2]["a"]
                    if mid:
                        grupo.append(_el(ctx, l, "BOLTS", add(f2, mul(dirs[i], -(g + t))),
                                         add(f2, mul(dirs[i], t)), ds, fl=fi))
                ivs.append((s - total / 2, s + total / 2, grupo))
            elif k in T.VALVULAS:
                f = T.valvula_ftf(k, l["flange"], ds["nps"], ds["dn"], ds["od"], False)
                ivs.append((s - f / 2, s + f / 2, [_el(ctx, l, "VALVE", pt(i, s - f / 2), pt(i, s + f / 2), ds,
                                                        sub=k, vfim="BW", tag=it.get("tag", ""), giro=giro, inv=inv,
                                                        fluxo=mul(dirs[i], sentido(l)))]))
        for rm in [r for r in l.get("ramais", []) if r["seg"] == i]:
            s = rm["pos"]
            ds = dim_at(i, s)
            c = tee_c(l, ds)
            db = dim(l, rm.get("dn") or ds["row"])
            dc = unit(tuple(rm["dir"]))
            bp = add(pt(i, s), mul(dc, c))
            e = _el(ctx, l, "TEE", pt(i, s - c), pt(i, s + c), ds, db, branch_pt=bp, centro=pt(i, s),
                    filha=rm.get("tag", ""), M=c, tag=rm.get("tag_te", ""))
            ivs.append((s - c, s + c, [e]))
        ivs.sort(key=lambda v: v[0])
        cursor = lo_b
        for lo, hi, grupo in ivs:
            if lo < cursor - TOL:
                ctx.avisos.append("Trecho %d: componentes se sobrepõem (%.0f mm)." % (i + 1, cursor - lo))
            elif lo - cursor > TOL:
                els.append(_el(ctx, l, "PIPE", pt(i, cursor), pt(i, lo), dim_at(i, cursor)))
            els.extend(grupo)
            cursor = max(cursor, hi)
        if hi_b - cursor > TOL:
            els.append(_el(ctx, l, "PIPE", pt(i, cursor), pt(i, hi_b), dim_at(i, cursor)))
        elif cursor - hi_b > TOL:
            ctx.avisos.append("Trecho %d: curva/ponta sobrepõe componentes (%.0f mm)." % (i + 1, cursor - hi_b))
        if i < nseg - 1 and T_[i + 1] > 0:
            de = dim_at(i, L)
            a = pt(i, L - T_[i + 1])
            b = pt(i + 1, T_[i + 1])
            els.append(_el(ctx, l, "ELBOW", a, b, de, corner=add(P[i + 1], D[i + 1]), theta=theta[i + 1],
                           d0=dirs[i], d1=dirs[i + 1], R=raio_curva(l, de),
                           angle=int(round(math.degrees(theta[i + 1])))))
    els.extend(sup_els)
    els.extend(ins_els)
    _tags_derivadas(l, els)
    soldas = []
    sel = [e for e in els if e["kind"] not in ("BOLTS", "SUPPORT", "INSTR")]
    for k in range(len(sel) - 1):
        a, b = sel[k], sel[k + 1]
        if _solda_fim(a, 1) and _solda_fim(b, 0) and vlen(sub(a["b"], b["a"])) < 2.0:
            soldas.append(a["b"])
    spools, soldas_info, cortes = _spools(l, sel, ctx.avisos)
    for e in els:
        lim = max(50.0, 3.0 * e["d"]["wt"])
        if e["kind"] == "PIPE" and e["length"] < lim:
            ctx.avisos.append("Peça de tubo muito curta (%.0f mm; mínimo %.0f mm) em %s." % (
                e["length"], lim, l["tag"]))
    return dict(elementos=els, trechos=[dict(a=P[i], b=P[i + 1], length=Ls[i]) for i in range(nseg)],
                avisos=ctx.avisos, soldas=soldas, linha=l, spools=spools, soldas_info=soldas_info,
                cortes=cortes, soldas_campo=sum(1 for s in soldas_info if s["tipo"] == "FW"))


def _kg(l, e):
    if e["kind"] != "PIPE":
        return 0.0
    return e["length"] / 1000.0 * T.kg_por_m(l["spec"], e["d"]["row"], e["d"]["serie"])


def _spools(l, sel, avisos):
    """Spools (limite `max_spool`, 0 = linha inteira), soldas oficina SW / campo FW e lista de cortes.

    A divisão ocorre só entre componentes soldados de topo: conjuntos flangeados e tubos não são
    cortados. Corte do tubo = comprimento − abertura de raiz (`gap`) + sobremetal de campo
    (`extra_campo`) em cada extremidade que cai numa solda de campo."""
    if not sel:
        return [], [], []
    junta = [bool(_solda_fim(sel[k], 1) and _solda_fim(sel[k + 1], 0)
                  and vlen(sub(sel[k]["b"], sel[k + 1]["a"])) < 2.0) for k in range(len(sel) - 1)]
    unidades, cur = [], []
    for k, e in enumerate(sel):
        cur.append(e)
        if k == len(sel) - 1 or junta[k]:
            unidades.append(cur)
            cur = []
    limite = float(l.get("max_spool") or 0.0)
    pecas = [dict(id=i, kind="PIPE" if len(u) == 1 and u[0]["kind"] == "PIPE" else "UNIT",
                  length=sum(e["length"] for e in u), peso=sum(_kg(l, e) for e in u))
             for i, u in enumerate(unidades)]
    local = {}
    if limite > 0:
        sps, _, _ = E.dividir_spools(pecas, limite, None, cortar_tubos=False)
        for sp in sps:
            for i in sp["ids"]:
                local[i] = sp["no"]
    tab = {}
    for i, u in enumerate(unidades):
        n = local.get(i, 1)
        t = tab.setdefault(n, dict(no=n, tag="%s-SP%d" % (l["tag"], n), length=0.0, weight=0.0))
        for e in u:
            e["spool"] = n
        t["length"] += sum(e["length"] for e in u)
        t["weight"] += sum(_kg(l, e) for e in u)
        if limite > 0 and len(u) == 1 and u[0]["kind"] == "PIPE" and u[0]["length"] > limite + 1e-6:
            avisos.append("Tubo de %.0f mm excede o spool máximo (%.0f mm): inclua solda de campo ou "
                          "aumente o limite." % (u[0]["length"], limite))
    info, no = [], 0
    for k, jt in enumerate(junta):
        if not jt:
            continue
        no += 1
        a, b = sel[k], sel[k + 1]
        fw = a["spool"] != b["spool"]
        a["fw_b"], b["fw_a"] = fw, fw
        info.append(dict(no=no, pt=a["b"], tipo="FW" if fw else "SW"))
    gap, extra = float(l.get("gap") or 0.0), float(l.get("extra_campo") or 0.0)
    cortes = []
    for e in sel:
        if e["kind"] == "PIPE":
            e["corte"] = e["length"] - gap + extra * (int(bool(e.get("fw_a"))) + int(bool(e.get("fw_b"))))
            cortes.append(dict(peca=e.get("tag") or "", linha=l["tag"], spool=e["spool"],
                               dn=e["d"]["dn"], comp=e["length"], corte=e["corte"]))
    return [tab[k] for k in sorted(tab)], info, cortes


def _solda_fim(e, lado):
    k = e["kind"]
    if k in ("GASKET", "VALVE") and (k == "GASKET" or e.get("vfim") == "FL"):
        return False
    if k == "FLANGE":
        return (e["face"] == 1) == (lado == 0)
    return True


# ------------------------------------------------------------------ lista de materiais
def _desc(l, e):
    nome = RES.descricao(l, e)
    if nome:
        return nome
    sp = T.ESPECS[l["spec"]]
    d = e["d"]
    dn = _dnlabel(l, d)
    sc = d["serie"]
    k = e["kind"]
    pc = l.get("flange", "")
    mc = mat_comp(l)
    mx = (lambda ch: (mc[ch] + " ") if mc else "")
    if k == "PIPE":
        return "TUBO %s %s, %s, e=%.2f mm" % (mc["tubo"] if mc else sp["material"], dn, sc, d["wt"])
    if k == "ELBOW":
        return "CURVA %d° %s%s %s, %s" % (e["angle"], mx("conexao"), dn, sc, sp["ligacao"].split("/")[0].strip())
    if k == "TEE":
        if e["d"]["row"] == e["d2"]["row"]:
            return "TÊ RETO %s%s %s" % (mx("conexao"), dn, sc)
        return "TÊ DE REDUÇÃO %s%s x %s %s" % (mx("conexao"), dn, _dnlabel(l, e["d2"]), sc)
    if k == "REDUCER":
        return "REDUÇÃO %s %s%s x %s %s" % ("EXCÊNTRICA" if e.get("exc") else "CONCÊNTRICA", mx("conexao"), dn,
                                           _dnlabel(l, e["d2"]), sc)
    if k == "CAP":
        return "TAMPÃO %s%s %s" % (mx("conexao"), dn, sc)
    if k == "FLANGE":
        return "FLANGE PESCOÇO %s%s %s, %s" % (mx("flange"), pc, dn, sc)
    if k == "GASKET" and e.get("kit"):
        from . import juncoes as _J
        return "%s, %s %s" % (_J.KITS[e["kit"]], pc, dn)
    if k == "GASKET":
        return "JUNTA %s%s %s (%g mm)" % (mx("junta"), pc, dn, GASKET)
    if k == "VALVE" and e["sub"] in T.FTF_USUARIO:
        kg = T.MASSA_USUARIO.get(e["sub"], 0.0)
        return "%s %s%s%s" % (T.DESC_USUARIO[e["sub"]].upper(), dn, ", FLANGEADO" if e["vfim"] == "FL" else "",
                              (", %g kg" % kg) if kg else "")
    if k == "VALVE":
        return "%s %s%s, EXTREMIDADES %s" % (T.VALVULAS[e["sub"]].upper(), mx("valvula"), dn,
                                           "FLANGEADAS" if e["vfim"] == "FL" else "SIMPLES")
    if k == "INSTR":
        i = T.INSTRUMENTOS.get(e["ins"], {})
        return "INSTRUMENTO %s — %s, tomada em %s%s" % (i.get("isa", ""), i.get("nome", e["ins"]).upper(), dn,
                                                      (" (" + e["tag"] + ")") if e.get("tag") else "")
    if k == "SUPPORT":
        return "SUPORTE %s p/ %s, h=%.0f mm" % (T.SUPORTES.get(e["sub"], e["sub"]).upper(), dn, e["alt"])
    if k == "BOLTS":
        f = e["fl"]
        return "CONJ. PARAFUSOS/PORCAS %s%s %s: %d x %s" % (mx("parafuso"), pc, dn, f["nb"], f["parafuso"])
    return k


def _dnlabel(l, d):
    f = _fam(l)
    if f in ("aco", "inox") and d["nps"]:
        return 'DN %d (%s")' % (d["dn"], d["nps"])
    if abs(d["dn"] - d["od"]) > 0.01:
        return "DN %d (DE %g)" % (d["dn"], d["od"])
    return "DE %g" % d["od"]


def _chave(e):
    k = e["kind"]
    d, d2 = e["d"]["row"], e["d2"]["row"]
    sc = e["d"]["serie"]
    return {"PIPE": (0, d, sc), "FLANGE": (1, d, sc), "ELBOW": (2, d, sc, e.get("angle")),
            "TEE": (3, d, d2, sc), "REDUCER": (4, d, d2, sc, bool(e.get("exc"))), "CAP": (5, d, sc),
            "VALVE": (6, e.get("sub"), d, e.get("vfim")), "GASKET": (7, d, e.get("kit") or ""), "BOLTS": (8, d),
            "SUPPORT": (10, e.get("sub"), d, round(e.get("alt", 0))), "INSTR": (11, e.get("ins"), d)}.get(k, (9, k))


def lista_materiais(analises):
    """analises = [resultado de analisar(...)] -> linhas (dict) + peso total do tubo."""
    grupos, ordem = {}, []
    peso = 0.0
    for a in analises:
        l = a["linha"]
        for e in a["elementos"]:
            ch = (l["spec"], l["flange"], str(mat_eng(l))) + tuple(str(x) for x in _chave(e))
            g = grupos.get(ch)
            if g is None:
                g = grupos[ch] = dict(chave=ch, desc=_desc(l, e), qtd=0.0, kind=e["kind"], linhas=set())
                ordem.append(ch)
            g["linhas"].add(l["tag"])
            g.setdefault("tags", []).append(e.get("tag", ""))
            if e["kind"] == "PIPE":
                g["qtd"] += e["length"] / 1000.0
                peso += e["length"] / 1000.0 * T.kg_por_m(l["spec"], e["d"]["row"], e["d"]["serie"])
            else:
                g["qtd"] += 1
    ordem.sort(key=lambda c: c[3:])
    rows = []
    for no, ch in enumerate(ordem, 1):
        g = grupos[ch]
        pipe = g["kind"] == "PIPE"
        rows.append(dict(item=no, desc=g["desc"], qtd=("%.2f" % g["qtd"]) if pipe else "%d" % g["qtd"],
                         un="m" if pipe else ("cj" if g["kind"] == "BOLTS" else "un"),
                         linhas=", ".join(sorted(g["linhas"])),
                         tags=", ".join(t for t in g.get("tags", []) if t)))
    return rows, peso


# ------------------------------------------------------------------ geometria
class Malha:
    def __init__(self):
        self.macia = False   # malha importada: esconder arestas entre faces quase coplanares
        self.f = []          # (pontos, buracos|None, cor)
        self.suave = set()

    def face(self, pts, cor, buracos=None):
        self.f.append((pts, buracos, cor))
        return len(self.f) - 1


def _anel(c, u, v, r, seg):
    out = []
    for k in range(seg):
        a = 2 * math.pi * k / seg
        ca, sa = math.cos(a) * r, math.sin(a) * r
        out.append((c[0] + u[0] * ca + v[0] * sa, c[1] + u[1] * ca + v[1] * sa, c[2] + u[2] * ca + v[2] * sa))
    return out


def casca(m, centros, us, vs, ros, ris, cor, seg, tampa0=False, tampa1=False, suave_long=False):
    """Superfície tubular por anéis sucessivos (exterior e, se ri>0, interior)."""
    n = len(centros)
    prev = None
    ext = [_anel(centros[k], us[k], vs[k], ros[k], seg) if ros[k] > 1e-6 else None for k in range(n)]
    ints = [(_anel(centros[k], us[k], vs[k], ris[k], seg) if ris[k] > 1e-6 else None) for k in range(n)]
    for k in range(n - 1):
        A, B = ext[k], ext[k + 1]
        ini = len(m.f)
        if A is not None and B is not None:
            for i in range(seg):
                j = (i + 1) % seg
                m.face([A[i], A[j], B[j], B[i]], cor)
            for i in range(seg):
                m.suave.add((ini + i, ini + (i + 1) % seg))
            if suave_long and prev is not None:
                for i in range(seg):
                    m.suave.add((prev + i, ini + i))
            prev = ini
        elif A is not None:               # polo no fim: leque
            polo = centros[k + 1]
            ini = len(m.f)
            for i in range(seg):
                j = (i + 1) % seg
                m.face([A[i], A[j], polo], cor)
            if suave_long or True:
                for i in range(seg):
                    m.suave.add((ini + i, ini + (i + 1) % seg))
                if prev is not None and suave_long:
                    for i in range(seg):
                        m.suave.add((prev + i, ini + i))
        IA, IB = ints[k], ints[k + 1]
        if IA is not None and IB is not None:
            ini = len(m.f)
            for i in range(seg):
                j = (i + 1) % seg
                m.face([IA[j], IA[i], IB[i], IB[j]], cor)
            for i in range(seg):
                m.suave.add((ini + i, ini + (i + 1) % seg))
    if tampa0 and ext[0] is not None:
        m.face(list(reversed(ext[0])), cor, [ints[0]] if ints[0] is not None else None)
    if tampa1 and ext[-1] is not None:
        m.face(list(ext[-1]), cor, [list(reversed(ints[-1]))] if ints[-1] is not None else None)


def tubo(m, p0, p1, ro, ri, cor, seg, tampa0=False, tampa1=False, ref=None):
    d = unit(sub(p1, p0))
    if vlen(d) < 0.5:
        return
    u, v = base(d, ref)
    casca(m, [p0, p1], [u, u], [v, v], [ro, ro], [ri, ri], cor, seg, tampa0, tampa1)


def _seg_para(od):
    return 16 if od < 45 else (24 if od < 400 else 32)


def _escurece(c, k=0.85):
    return (c[0] * k, c[1] * k, c[2] * k)


def _perp_cima(d):
    up = (0.0, 0.0, 1.0) if abs(d[2]) < 0.9 else (1.0, 0.0, 0.0)
    return unit(sub(up, mul(d, dot(up, d))))


def _construir_elemento(m, l, e, cor, e0, e1):
    k = e["kind"]
    d = e["d"]
    ro = d["od"] / 2.0
    ri = (d["id"] / 2.0) if l.get("oco", True) else 0.0
    seg = _seg_para(d["od"])
    a, b = e["a"], e["b"]
    ax = unit(sub(b, a))
    if k == "PIPE":
        tubo(m, a, b, ro, ri, cor, seg, e0, e1)
    elif k == "ELBOW":
        th, R, d0, d1 = e["theta"], e["R"], e["d0"], e["d1"]
        mm = unit(sub(d1, mul(d0, dot(d1, d0))))
        O = add(a, mul(mm, R))
        N = max(4, int(math.ceil(th / (math.pi / 12))))
        cs, us, vs = [], [], []
        for q in range(N + 1):
            ph = th * q / N
            r = add(mul(mm, -math.cos(ph)), mul(d0, math.sin(ph)))
            t = add(mul(mm, math.sin(ph)), mul(d0, math.cos(ph)))
            cs.append(add(O, mul(r, R)))
            us.append(r)
            vs.append(cross(t, r))
        rr = ro + RES.parede(d["od"]) if RES.estilo(l) else ro          # conexão residencial: corpo sobre o tubo
        casca(m, cs, us, vs, [rr] * (N + 1), [ri] * (N + 1), _escurece(cor), seg)
        if RES.estilo(l):
            RES.bolsas(m, l, e, _escurece(cor))
    elif k == "TEE":
        res = bool(RES.estilo(l))
        tubo(m, a, b, ro + (RES.parede(d["od"]) if res else 0.0), ri, _escurece(cor), seg)
        d2 = e["d2"]
        ro2 = d2["od"] / 2.0 + (RES.parede(d2["od"]) if res else 0.0)
        ri2 = (d2["id"] / 2.0) if l.get("oco", True) else 0.0
        tubo(m, e["centro"], e["branch_pt"], ro2, ri2, _escurece(cor), _seg_para(d2["od"]))
        if res:
            RES.bolsas(m, l, e, _escurece(cor))
    elif k == "REDUCER":
        d2 = e["d2"]
        r1, r2 = ro, d2["od"] / 2.0
        i1, i2 = max(r1 - d["wt"], 0) if ri else 0.0, max(r2 - d2["wt"], 0) if ri else 0.0
        u, v = base(e.get("eixo") or ax)                       # faces perpendiculares ao tubo, mesmo se excêntrica
        casca(m, [a, b], [u, u], [v, v], [r1, r2], [i1, i2], _escurece(cor, 0.9), seg)
    elif k == "CAP":
        u, v = base(ax)
        E = e["length"]
        N = 5
        cs, ros = [], []
        for q in range(N + 1):
            be = (math.pi / 2) * q / N
            cs.append(add(a, mul(ax, E * math.sin(be))))
            ros.append(ro * math.cos(be) if q < N else 0.0)
        casca(m, cs, [u] * (N + 1), [v] * (N + 1), ros, [0.0] * (N + 1), _escurece(cor, 0.9), seg, tampa0=True)
    elif k == "FLANGE":
        fi = e["fl"]
        t = fi["t"]
        face = e["face"]
        bore = d["id"] / 2.0
        if face == 1:    # face em b; disco junto a b
            d_a, d_b = add(b, mul(ax, -t)), b
            hub_a, hub_b = a, d_a
        else:
            d_a, d_b = a, add(a, mul(ax, t))
            hub_a, hub_b = d_b, b
        tubo(m, d_a, d_b, fi["od"] / 2.0, bore, T.COR_FLANGE, 24 if fi["od"] < 400 else 32, True, True)
        # pescoço cônico (do disco para o tubo)
        u, v = base(ax)
        rh = ro * 1.35
        if face == 1:
            casca(m, [hub_a, hub_b], [u, u], [v, v], [ro, rh], [bore, bore], T.COR_FLANGE, seg)
        else:
            casca(m, [hub_a, hub_b], [u, u], [v, v], [rh, ro], [bore, bore], T.COR_FLANGE, seg)
    elif k == "GASKET":
        fi = e["fl"]
        rj = ro + 0.45 * (fi["bc"] / 2.0 - ro)
        if e.get("kit"):                      # kit de transição: anel laranja saliente, visível no modelo
            rj = fi["od"] / 2.0 * 1.04
        tubo(m, a, b, rj, d["id"] / 2.0, (0.96, 0.55, 0.08) if e.get("kit") else T.COR_JUNTA, 24, True, True)
    elif k == "BOLTS":
        fi = e["fl"]
        nb, bd, rc = fi["nb"], fi["bd"], fi["bc"] / 2.0
        u, v = base(ax)
        for q in range(nb):
            an = 2 * math.pi * q / nb
            off = add(mul(u, math.cos(an) * rc), mul(v, math.sin(an) * rc))
            pa, pb = add(a, off), add(b, off)
            tubo(m, pa, pb, bd / 2.0, 0.0, T.COR_PARAFUSO, 6, True, True)
            for pp, sg in ((pa, 1), (pb, -1)):
                tubo(m, pp, add(pp, mul(ax, sg * bd * 0.8)), bd * 0.9, 0.0, T.COR_PARAFUSO, 6, True, True)
    elif k == "VALVE":
        _valvula(m, l, e, ax, ro, seg)
    elif k == "SUPPORT":
        _suporte(m, l, e, ax, ro)
    elif k == "INSTR":
        _instrumento(m, l, e, ax, ro)


def up_vec(ax, giro=0.0):
    """Direção 'para cima' do atuador/volante, perpendicular ao eixo do tubo e girada ``giro`` graus
    em torno dele (0 = para cima, +Z; em tubo vertical, 0 = +X)."""
    b = _perp_cima(ax)
    a = math.radians(giro or 0.0)
    if abs(a) < 1e-9:
        return b
    c = cross(ax, b)
    return add(mul(b, math.cos(a)), mul(c, math.sin(a)))


def caixa(m, c, e1, e2, e3, h1, h2, h3, cor):
    """Paralelepípedo de centro c, eixos (e1,e2,e3 destrógiros) e meias-medidas h."""
    eixos = [(e1, h1), (e2, h2), (e3, h3)]
    for a in range(3):
        n, ha = eixos[a]
        (u, hu), (v, hv) = eixos[(a + 1) % 3], eixos[(a + 2) % 3]
        for sg in (1, -1):
            ctr = add(c, mul(n, sg * ha))
            q = [(-1, -1), (1, -1), (1, 1), (-1, 1)]
            pts = [add(ctr, add(mul(u, x * hu), mul(v, y * hv))) for x, y in q]
            m.face(pts if sg > 0 else list(reversed(pts)), cor)


def _seta(m, p, direcao, ref_up, r, comp):
    """Cone de sentido de fluxo apoiado em p, apontando para ``direcao``."""
    u, v = base(direcao, ref_up)
    ponta = add(p, mul(direcao, comp))
    casca(m, [p, ponta], [u, u], [v, v], [r, 0.0], [0.0, 0.0], T.COR_SETA, 12, tampa0=True)


def _volante(m, topo, up, ax, raio, cor=None):
    hv = max(raio, 40.0)
    tubo(m, topo, add(topo, mul(up, hv * 0.9)), max(hv * 0.06, 4.0), 0.0, T.COR_PARAFUSO, 8, False, True)
    tp = add(topo, mul(up, hv * 0.9))
    tubo(m, tp, add(tp, mul(up, max(hv * 0.08, 5.0))), hv, 0.0, cor or T.COR_VOLANTE, 24, True, True, ref=ax)


def _alavanca(m, topo, ax, up, rb, cor=None):
    side = cross(ax, up)
    tubo(m, sub(topo, mul(side, rb * 0.2)), add(topo, mul(side, rb * 1.6)), rb * 0.12, 0.0, cor or T.COR_VOLANTE, 8,
         True, True)


def _valvula(m, l, e, ax, ro, seg):
    a, b, tipo, d = e["a"], e["b"], e["sub"], e["d"]
    c = e["c"]
    fi = e.get("fl")
    if RES.desenhar(m, l, e, ax, ro):                      # peças e terminais da linha residencial
        return
    cor = T.COR_VALVULA
    giro = float(e.get("giro", 0.0) or 0.0)
    if tipo == "STRAINER":
        giro += 180.0                      # a cesta do filtro Y fica para baixo por padrão
    up = up_vec(ax, giro)
    fluxo = e.get("fluxo") or ax
    if e.get("inv"):
        fluxo = mul(fluxo, -1.0)
    if tipo in T.FTF_USUARIO:
        from . import meus
        meus.eixos_em(m, (l.get("modelos") or {}).get(tipo) or meus.DEFS[tipo], c, fluxo, up)
        return
    if fi:
        t = fi["t"] * 0.9
        rf = fi["od"] / 2.0
        tubo(m, a, add(a, mul(ax, t)), rf, 0.0, T.COR_FLANGE, 24, True, True)
        tubo(m, sub(b, mul(ax, t)), b, rf, 0.0, T.COR_FLANGE, 24, True, True)
        pa, pb = add(a, mul(ax, t)), sub(b, mul(ax, t))
        rb = max(ro * 1.2, rf * 0.55)
    else:
        pa, pb = a, b
        rb = ro * 1.25
    if tipo == "BUTTERFLY":
        rb = max(ro * 1.15, rb)
    if tipo in ("GLOBE", "BALL", "STRAINER"):
        rb *= 1.12
    alt = max(rb * 1.8, 80.0)
    if tipo in T.INSTR_LINHA:
        _instr_linha(m, e, tipo, ax, up, c, pa, pb, rb, ro)
        if tipo in T.COM_SENTIDO:
            lateral = cross(ax, up)
            _seta(m, add(c, add(mul(lateral, rb * 1.1), mul(fluxo, -rb * 0.45))), fluxo, up, rb * 0.22, rb * 0.9)
        return
    if tipo == "EXPJOINT":                  # fole: anéis alternados
        n = 9
        cs, rs = [], []
        for q in range(n + 1):
            cs.append(add(pa, mul(sub(pb, pa), q / n)))
            rs.append(ro * (1.55 if q % 2 else 1.18) if 0 < q < n else ro * 1.18)
        u0, v0 = base(ax)
        casca(m, cs, [u0] * (n + 1), [v0] * (n + 1), rs, [0.0] * (n + 1), (0.72, 0.74, 0.78), 24, True, True)
        return
    tubo(m, pa, pb, rb, 0.0, cor, _seg_para(rb * 2), True, True)
    if tipo in ("GATE", "GLOBE"):
        rbon = rb * 0.55
        tubo(m, c, add(c, mul(up, alt)), rbon, 0.0, _escurece(cor, 1.15), 16, False, True)
        _volante(m, add(c, mul(up, alt)), up, ax, rb * 0.9)
    elif tipo == "BALL":
        tubo(m, c, add(c, mul(up, rb * 1.1)), rb * 0.25, 0.0, T.COR_PARAFUSO, 12, False, True)
        _alavanca(m, add(c, mul(up, rb * 1.1)), ax, up, rb)
    elif tipo == "CHECK":
        tubo(m, c, add(c, mul(up, rb * 1.0)), rb * 0.6, 0.0, _escurece(cor, 1.15), 20, False, True)
    elif tipo == "BUTTERFLY":
        tubo(m, c, add(c, mul(up, rb * 1.3)), rb * 0.18, 0.0, T.COR_PARAFUSO, 12, False, True)
        _alavanca(m, add(c, mul(up, rb * 1.3)), ax, up, rb)
    elif tipo == "STRAINER":
        dirc = unit(add(mul(fluxo, 0.55), mul(up, 0.83)))    # cesta a ~45°, a jusante
        pf_ = add(c, mul(dirc, rb * 2.3))
        tubo(m, c, pf_, rb * 0.62, 0.0, _escurece(cor, 1.1), 20, False, True)
        tubo(m, pf_, add(pf_, mul(dirc, 18.0)), rb * 0.72, 0.0, T.COR_FLANGE, 20, True, True)
    elif tipo == "FLOWMETER":
        tubo(m, c, add(c, mul(up, rb * 1.0)), rb * 0.3, 0.0, T.COR_PARAFUSO, 12, False, True)
        topo = add(c, mul(up, rb * 1.0))
        tubo(m, topo, add(topo, mul(up, rb * 0.9)), rb * 0.55, 0.0, (0.1, 0.3, 0.6), 20, True, True)
    if tipo in T.COM_SENTIDO:               # seta amarela do sentido do fluxo, sobre o corpo
        lateral = cross(ax, up)
        p0 = add(c, add(mul(lateral, rb * 1.0), mul(fluxo, -rb * 0.45)))
        _seta(m, p0, fluxo, up, rb * 0.22, rb * 0.9)


# ------------------------------------------------------------------ instrumentos (geometria)
def _cabeca(m, up, base_pt, r_neck, h_neck, r_head, h_head, cor=None):
    """Pescoço + caixa/cabeçote cilíndrico de instrumento, para cima a partir de base_pt."""
    cor = cor or T.COR_INSTR
    tubo(m, base_pt, add(base_pt, mul(up, h_neck)), r_neck, 0.0, T.COR_INSTR2, 12, False, True)
    tp = add(base_pt, mul(up, h_neck))
    tubo(m, tp, add(tp, mul(up, h_head)), r_head, 0.0, cor, 20, True, True)
    return add(tp, mul(up, h_head))


def _instr_linha(m, e, tipo, ax, up, c, pa, pb, rb, ro):
    """Instrumentos em linha (cortam o tubo): corpo + cabeçote conforme o princípio de medição."""
    L = vlen(sub(pb, pa))
    lat = cross(ax, up)
    azul, cinza = T.COR_INSTR, T.COR_INSTR2
    seg = _seg_para(rb * 2)
    u0, v0 = base(ax)
    if tipo == "MAG":
        tubo(m, pa, pb, rb, 0.0, cinza, seg, True, True)
        tubo(m, add(pa, mul(ax, L * 0.25)), add(pa, mul(ax, L * 0.75)), rb * 1.28, 0.0, azul, seg, True, True)
        _cabeca(m, up, add(c, mul(up, rb * 1.28)), rb * 0.32, rb * 0.5, rb * 0.55, rb * 0.9)
    elif tipo == "CORIOLIS":
        tubo(m, pa, pb, rb * 0.9, 0.0, cinza, seg, True, True)
        caixa(m, sub(c, mul(up, rb * 1.3)), ax, up, lat, L * 0.42, rb * 1.3, rb * 0.9, cinza)
        _cabeca(m, up, add(c, mul(up, rb * 0.9)), rb * 0.35, rb * 0.6, rb * 0.6, rb * 0.9)
    elif tipo == "TURBINE":
        tubo(m, pa, pb, rb * 1.12, 0.0, cinza, seg, True, True)
        _cabeca(m, up, add(c, mul(up, rb * 1.12)), rb * 0.22, rb * 0.5, rb * 0.32, rb * 0.5)
    elif tipo == "VORTEX":
        tubo(m, pa, pb, rb, 0.0, cinza, seg, True, True)
        _cabeca(m, up, add(c, mul(up, rb)), rb * 0.3, rb * 1.0, rb * 0.55, rb * 0.8)
    elif tipo == "VENTURI":
        perfil = [(0.0, 1.12), (0.15, 1.12), (0.36, 0.66), (0.52, 0.62), (0.64, 0.7), (0.9, 1.05), (1.0, 1.12)]
        cs = [add(pa, mul(sub(pb, pa), f)) for f, _r in perfil]
        casca(m, cs, [u0] * len(cs), [v0] * len(cs), [ro * r for _f, r in perfil], [0.0] * len(cs), (0.72, 0.52, 0.26),
              seg, True, True)
        for f in (0.08, 0.52):
            p = add(pa, mul(sub(pb, pa), f))
            tubo(m, p, add(p, mul(up, ro * 1.6)), 12.0, 0.0, cinza, 10, False, True)
    elif tipo == "ORIFICE":
        tubo(m, pa, pb, rb * 1.15, 0.0, cinza, seg, True, True)
        topo_manif = add(c, mul(up, rb * 2.4))
        caixa(m, topo_manif, ax, up, lat, 48, 22, 28, cinza)
        for sg in (-1, 1):
            base_t = add(add(c, mul(ax, sg * 60.0)), mul(up, rb * 1.15))
            alto_t = add(base_t, mul(up, rb * 0.5))
            tubo(m, base_t, alto_t, 8.0, 0.0, cinza, 8, False, True)
            tubo(m, alto_t, add(add(topo_manif, mul(ax, sg * 34.0)), mul(up, -22.0)), 5.0, 0.0, cinza, 8, True, True)
        _cabeca(m, up, add(topo_manif, mul(up, 22.0)), 24.0, 30.0, 44.0, 85.0)
    elif tipo == "ROTAMETER":
        f = 0.17
        pa2, pb2 = add(pa, mul(sub(pb, pa), f)), add(pa, mul(sub(pb, pa), 1.0 - f))
        tubo(m, pa, pa2, rb * 1.15, 0.0, cinza, seg, True, True)
        tubo(m, pb2, pb, rb * 1.15, 0.0, cinza, seg, True, True)
        tubo(m, pa2, pb2, rb * 0.95, 0.0, T.COR_VIDRO, seg, True, True)
        fl = add(pa, mul(sub(pb, pa), 0.42))
        tubo(m, fl, add(fl, mul(ax, 22.0)), rb * 0.32, 0.0, T.COR_VOLANTE, 12, True, True)
        caixa(m, add(c, mul(lat, rb * 1.3)), ax, up, lat, L * 0.3, 3, rb * 0.5, (0.96, 0.96, 0.96))
    elif tipo == "SIGHT":
        tubo(m, pa, pb, rb * 1.1, 0.0, cinza, seg, True, True)
        fr = [0.2, 0.32, 0.68, 0.8]
        cs = [add(pa, mul(sub(pb, pa), f)) for f in fr]
        casca(m, cs, [u0] * 4, [v0] * 4, [rb * 1.1, rb * 1.6, rb * 1.6, rb * 1.1], [0.0] * 4, azul, seg, True, True)
        tubo(m, add(c, mul(up, rb * 1.58)), add(c, mul(up, rb * 1.58 + 10.0)), rb * 0.75, 0.0, T.COR_VIDRO, 20, True, True)


def _instrumento(m, l, e, ax, ro):
    """Instrumentos de tomada (não cortam o tubo): boss/niple + válvula de bloqueio + corpo."""
    c = e["c"]
    ins = e["ins"]
    up = up_vec(ax, e.get("giro", 0.0))
    lat = cross(ax, up)
    azul, cinza = T.COR_INSTR, T.COR_INSTR2
    if ins.startswith("U_"):
        from . import meus
        meus.eixos_em(m, (l.get("modelos") or {}).get(ins) or meus.DEFS[ins], add(c, mul(up, ro)), ax, up)
        return

    def boss(h, r=15.0, pos=None):
        p0 = add(pos if pos is not None else c, mul(up, ro * 0.85))
        topo = add(p0, mul(up, (ro - ro * 0.85) + h))
        tubo(m, p0, topo, r, 0.0, cinza, 12, False, True)
        return topo

    def disco(centro, r, esp, cor_aro=cinza):
        tubo(m, sub(centro, mul(lat, esp / 2.0)), add(centro, mul(lat, esp / 2.0)), r, 0.0, cor_aro, 24, True, True)
        tubo(m, add(centro, mul(lat, esp / 2.0)), add(centro, mul(lat, esp / 2.0 + 4.0)), r * 0.92, 0.0,
             (0.97, 0.97, 0.97), 24, True, True)
        # ponteiro
        caixa(m, add(add(centro, mul(lat, esp / 2.0 + 5.0)), mul(up, r * 0.3)), ax, up, lat, 2.5, r * 0.4, 1.0,
              T.COR_VOLANTE)

    if ins == "PI":
        top = boss(55)
        tubo(m, top, add(top, mul(up, 45.0)), 17.0, 0.0, T.COR_VALVULA, 12, True, True)
        tubo(m, sub(add(top, mul(up, 28.0)), mul(lat, 30.0)), add(add(top, mul(up, 28.0)), mul(lat, 30.0)), 4.0, 0.0,
             T.COR_VOLANTE, 8, True, True)
        t2 = add(top, mul(up, 45.0))
        tubo(m, t2, add(t2, mul(up, 80.0)), 9.0, 0.0, cinza, 10, False, True)
        disco(add(t2, mul(up, 80.0 + 56.0)), 56.0, 40.0)
    elif ins == "PT":
        top = boss(50)
        caixa(m, add(top, mul(up, 22.0)), ax, up, lat, 22, 22, 22, cinza)
        base_t = add(top, mul(up, 44.0))
        tubo(m, base_t, add(base_t, mul(up, 110.0)), 38.0, 0.0, azul, 20, True, True)
        tp = add(base_t, mul(up, 110.0))
        tubo(m, tp, add(tp, mul(up, 60.0)), 44.0, 0.0, cinza, 20, True, True)
        tubo(m, add(tp, mul(up, 30.0)), add(add(tp, mul(up, 30.0)), mul(lat, 62.0)), 10.0, 0.0, T.COR_PARAFUSO, 8, True,
             True)
    elif ins == "PDT":
        topos = []
        for sg in (-1, 1):
            topos.append(boss(70, 13.0, add(c, mul(ax, sg * 140.0))))
        mc = add(c, mul(up, ro * 0.85 + 70.0 + 30.0))
        caixa(m, mc, ax, up, lat, 190, 30, 36, cinza)
        for k in (-100.0, 0.0, 100.0):
            p = add(add(mc, mul(ax, k)), mul(up, 30.0))
            tubo(m, p, add(p, mul(up, 28.0)), 7.0, 0.0, T.COR_VOLANTE, 8, False, True)
        base_t = add(mc, mul(up, 30.0))
        tubo(m, base_t, add(base_t, mul(up, 100.0)), 60.0, 0.0, azul, 22, True, True)
        tp = add(base_t, mul(up, 100.0))
        tubo(m, tp, add(tp, mul(up, 55.0)), 52.0, 0.0, cinza, 22, True, True)
    elif ins == "PSH":
        top = boss(50)
        tubo(m, top, add(top, mul(up, 40.0)), 16.0, 0.0, T.COR_VALVULA, 12, True, True)
        caixa(m, add(top, mul(up, 40.0 + 55.0)), ax, up, lat, 40, 55, 45, (0.92, 0.76, 0.12))
        p = add(top, mul(up, 40.0 + 60.0))
        tubo(m, add(p, mul(lat, 45.0)), add(p, mul(lat, 85.0)), 9.0, 0.0, T.COR_PARAFUSO, 8, True, True)
    elif ins == "TI":
        top = boss(45, 17.0)
        tubo(m, top, add(top, mul(up, 140.0)), 12.0, 0.0, cinza, 12, False, True)
        disco(add(top, mul(up, 140.0 + 50.0)), 50.0, 36.0)
    elif ins == "TT":
        top = boss(45, 17.0)
        t2 = add(top, mul(up, 70.0))
        tubo(m, top, t2, 14.0, 0.0, cinza, 12, False, True)
        tubo(m, t2, add(t2, mul(up, 85.0)), 40.0, 0.0, azul, 20, True, True)
        t3 = add(t2, mul(up, 85.0))
        tubo(m, t3, add(t3, mul(up, 22.0)), 42.0, 0.0, cinza, 20, True, True)
        tubo(m, add(t2, mul(up, 40.0)), add(add(t2, mul(up, 40.0)), mul(lat, 70.0)), 8.0, 0.0, T.COR_PARAFUSO, 8, True,
             True)
    elif ins == "AT":
        top = boss(60, 26.0)
        tubo(m, top, add(top, mul(up, 230.0)), 24.0, 0.0, (0.15, 0.55, 0.35), 16, False, True)
        t2 = add(top, mul(up, 230.0))
        tubo(m, t2, add(t2, mul(up, 105.0)), 46.0, 0.0, (0.10, 0.40, 0.26), 20, True, True)
        tubo(m, add(t2, mul(up, 55.0)), add(add(t2, mul(up, 55.0)), mul(lat, 75.0)), 9.0, 0.0, T.COR_PARAFUSO, 8, True,
             True)


def _suporte(m, l, e, ax, ro):
    c, d = e["c"], e["d"]
    sub_ = e["sub"]
    up = up_vec(ax, e.get("giro", 0.0))
    alt = max(float(e.get("alt", 300.0)), 40.0)
    w = e["length"]
    cor = T.COR_ANCORA if sub_ == "ANCHOR" else T.COR_SUPORTE
    lat = cross(ax, up)
    # (ax, lat, up): ax × lat = -up?  usa base destrógira (ax, up, lat)
    e1, e2, e3 = ax, up, cross(ax, up)
    if sub_.startswith("U_"):
        from . import meus
        meus.eixos_em(m, (l.get("modelos") or {}).get(sub_) or meus.DEFS[sub_], sub(c, mul(up, ro)), ax, up)
        return

    def anel(comp):
        tubo(m, sub(c, mul(ax, comp / 2)), add(c, mul(ax, comp / 2)), ro * 1.14, ro * 1.0, cor,
             24 if ro < 150 else 32, True, True)

    if sub_ in ("SHOE", "GUIDE"):
        # sapata sob o tubo, perna vertical até a base
        base_c = sub(c, mul(up, ro + 6))
        caixa(m, base_c, e1, e2, e3, w / 2, 6, ro * 0.55, cor)
        fim = sub(c, mul(up, ro + 12 + alt))
        caixa(m, add(fim, mul(up, alt / 2)), e1, e2, e3, 25, alt / 2, 25, cor)
        caixa(m, sub(fim, mul(up, 0)), e1, e2, e3, max(110, ro * 1.1), 6, max(110, ro * 1.1), cor)
        if sub_ == "GUIDE":
            for sg in (-1, 1):
                p = add(sub(c, mul(up, ro * 0.35)), mul(e3, sg * (ro * 0.55 + 12)))
                caixa(m, p, e1, e2, e3, w / 2, ro * 0.5, 6, cor)
    elif sub_ == "ANCHOR":
        anel(max(w, 70))
        fim = sub(c, mul(up, ro + 12 + alt))
        caixa(m, add(fim, mul(up, alt / 2)), e1, e2, e3, 30, alt / 2, 30, cor)
        caixa(m, fim, e1, e2, e3, max(130, ro * 1.2), 8, max(130, ro * 1.2), cor)
    elif sub_ == "HANGER":
        anel(40.0)
        topo = add(c, mul(up, ro * 1.14))
        tubo(m, topo, add(topo, mul(up, alt)), 8.0, 0.0, T.COR_PARAFUSO, 8, False, True)
        caixa(m, add(topo, mul(up, alt + 5)), e1, e2, e3, 70, 5, 70, cor)
    else:                                       # CLAMP
        anel(50.0)
        braco = ro * 1.14
        p = add(c, mul(up, braco))
        caixa(m, add(p, mul(up, alt / 2)), e1, e2, e3, 25, alt / 2, 25, cor)
        caixa(m, add(p, mul(up, alt + 5)), e1, e2, e3, 60, 5, 90, cor)


def construir(l, analise=None):
    """-> Malha (pontos em mm) com faces coloridas."""
    a = analise or analisar(l)
    cor = tuple(T.SERVICOS.get(l.get("servico"), T.SERVICOS["GENERICO"])["cor"])
    m = Malha()
    els = a["elementos"]
    corpo = [e for e in els if e["kind"] not in ("BOLTS", "SUPPORT", "INSTR")]
    pos = {id(e): k for k, e in enumerate(corpo)}
    for e in els:
        e0 = e1 = False
        if e["kind"] == "PIPE":
            idx = pos[id(e)]
            e0 = idx == 0 and not l.get("anexo_M", 0) and l.get("inicio") == "LIVRE"
            e1 = idx == len(corpo) - 1 and l.get("fim") == "LIVRE"
            if l.get("anexo_M", 0) and idx == 0:
                e0 = True
        _construir_elemento(m, l, e, cor, e0, e1)
    return m


def construir_elementos(l, elementos):
    """Malha só dos elementos dados (para a pré-visualização da inserção)."""
    cor = tuple(T.SERVICOS.get(l.get("servico"), T.SERVICOS["GENERICO"])["cor"])
    m = Malha()
    for e in elementos:
        _construir_elemento(m, l, e, cor, False, False)
    return m


def inicio_fim(l):
    p = l["pontos"]
    return (tuple(p[0]), tuple(p[-1])) if len(p) >= 2 else (None, None)


def achar_ramal(linhas, ponto, tol_extra=25.0):
    """Procura em ``linhas`` (lista de dict) o trecho mais próximo de ``ponto`` (mm) para
    um ramal. -> (linha, seg, pos, ponto_no_eixo) ou None."""
    melhor = None
    for l in linhas:
        P = l.get("pontos", [])
        if len(P) < 2:
            continue
        od = dim(preencher(l))["od"]
        for i in range(len(P) - 1):
            dist, s, L = ponto_seg(ponto, tuple(P[i]), tuple(P[i + 1]))
            if dist <= od / 2.0 + tol_extra and 20.0 < s < L - 20.0:
                if melhor is None or dist < melhor[0]:
                    d = unit(sub(tuple(P[i + 1]), tuple(P[i])))
                    melhor = (dist, l, i, s, add(tuple(P[i]), mul(d, s)))
    return melhor[1:] if melhor else None


# ------------------------------------------------------------------ inserção de peças
def outra_linha(l, delta):
    """id da linha de tabela ``delta`` passos acima/abaixo na ordenação por diâmetro."""
    ordem = sorted(T.ESPECS[l["spec"]]["rows"], key=lambda r: r["de"])
    ids = [r["id"] for r in ordem]
    if l["dn"] not in ids:
        return l["dn"]
    return ids[max(0, min(len(ids) - 1, ids.index(l["dn"]) + delta))]


def comprimento_item(l, d, it):
    """Comprimento que a peça ocupa ao longo do tubo (mm), contando flanges/juntas."""
    k = it.get("tipo")
    if k == "REDUCER":
        return red_h(l, d, dim(l, it.get("para") or d["row"]))
    if k in ("SUPPORT", "INSTR"):
        return 0.0
    pf = flangeavel(l) and it.get("fim", "FL") == "FL"
    if k == "JOINT":
        return 2 * flange_info(l, d)["y"] + GASKET if flangeavel(l) else 0.0
    if k in T.VALVULAS:
        ftf = T.valvula_ftf(k, l["flange"], d["nps"], d["dn"], d["od"], pf)
        return ftf + (2 * flange_info(l, d)["y"] + 2 * GASKET if pf else 0.0)
    return 0.0


def limites_trecho(l, seg):
    """Intervalo útil (lo, hi) em mm ao longo do trecho ``seg`` (descontadas as curvas das pontas)."""
    P = [tuple(p) for p in l["pontos"]]
    d = dim(l)
    n = len(P)
    L = vlen(sub(P[seg + 1], P[seg]))
    lo, hi = 0.0, L
    if seg > 0:
        cs = max(-1.0, min(1.0, dot(unit(sub(P[seg], P[seg - 1])), unit(sub(P[seg + 1], P[seg])))))
        th = math.acos(cs)
        if th > math.radians(1.0):
            lo = tangente(l, d, th)
    if seg < n - 2:
        cs = max(-1.0, min(1.0, dot(unit(sub(P[seg + 1], P[seg])), unit(sub(P[seg + 2], P[seg + 1])))))
        th = math.acos(cs)
        if th > math.radians(1.0):
            hi = L - tangente(l, d, th)
    if seg == 0 and l.get("anexo_M", 0) > 0:
        lo = max(lo, float(l["anexo_M"]))
    return lo, hi


def _fim_usuario(k, material_flangeado):
    """O item do usuário define se leva contraflanges; não depende da escolha da paleta."""
    from . import meus
    return "FL" if material_flangeado and meus.DEFS[k].get("flangeada") else "BW"


def item_para(cid, l, seg, pos, o=None):
    """Item (dict) para o componente ``cid`` da biblioteca, ou None se for um tê (que é ramal)."""
    o = o or {}
    giro = float(o.get("giro", 0.0))
    pf = T.ESPECS[l["spec"]]["flange"]
    if cid.startswith("INS_"):
        ins = cid[4:]
        if ins in T.INSTR_LINHA:
            fim = o.get("fim") or ("FL" if pf else "BW")
            if ins in T.FTF_USUARIO:
                fim = _fim_usuario(ins, pf)
            return dict(tipo=ins, seg=seg, pos=pos, fim=fim, tag=o.get("tag", ""), giro=giro, inv=bool(o.get("inv")))
        return dict(tipo="INSTR", ins=ins, seg=seg, pos=pos, giro=giro, tag=o.get("tag", ""))
    if cid in ("REDCONC", "REDEXC"):
        return dict(tipo="REDUCER", seg=seg, pos=pos, para=o.get("para") or outra_linha(l, -1), exc=(cid == "REDEXC"),
                    giro=giro, tag=o.get("tag", ""))
    if cid == "JOINT":
        return dict(tipo="JOINT", seg=seg, pos=pos, fim="FL")
    if cid in T.VALVULAS:
        fim = o.get("fim") or ("FL" if pf else "BW")
        if cid in T.FTF_USUARIO:
            fim = _fim_usuario(cid, pf)
        return dict(tipo=cid, seg=seg, pos=pos, fim=fim, tag=o.get("tag", ""), giro=giro, inv=bool(o.get("inv")))
    if cid.startswith("SUP_"):
        return dict(tipo="SUPPORT", seg=seg, pos=pos, sup=cid[4:], giro=giro, alt=float(o.get("alt", 300.0)),
                    tag=o.get("tag", ""), alvo=o.get("alvo", ""))
    return None


# ------------------------------------------------------------------ suportes e verificações
def vao_maximo(l, d):
    """Vão máximo entre suportes (mm) — valores de REFERÊNCIA (tipo MSS SP-69, água)."""
    fam = _fam(l)
    if fam in ("aco", "inox", "aco_rosca", "fofo", "fd"):
        tab = [(1, 2100), (1.5, 2700), (2, 3000), (2.5, 3400), (3, 3700), (4, 4300), (5, 4900), (6, 5200),
               (8, 5800), (10, 6100), (12, 6700), (1e9, 7000)]
        if fam in ("aco", "inox") and d["nps"]:
            pol = T.nps_pol(d["nps"])
        else:
            pol = max(0.5, (d["dn"] if d["dn"] else d["od"]) / 25.4)
        for lim, v in tab:
            if pol <= lim + 1e-9:
                return float(v)
    if fam == "cobre":
        return 1200.0 + (d["od"] - 15.0) * 25.0
    if fam in ("pe", "ppr", "cpvc"):
        return 0.8 * (450.0 + 19.0 * d["od"])
    return 450.0 + 19.0 * d["od"]            # PVC (NBR 5626 aproximada)


def sup_padrao(ax):
    return "CLAMP" if abs(ax[2]) > 0.9 else "SHOE"


def auto_suportes(l, substituir=True, alvo_fn=None):
    """Recria os itens SUPPORT espaçados pelo vão máximo em cada trecho (mantém os demais itens)."""
    d = dim(preencher(l))
    vao = vao_maximo(l, d)
    P = [tuple(p) for p in l["pontos"]]
    novos = []
    outros = [it for it in l["itens"] if it["tipo"] != "SUPPORT"] if substituir else list(l["itens"])
    for i in range(len(P) - 1):
        a, b = P[i], P[i + 1]
        L = vlen(sub(b, a))
        ax = unit(sub(b, a))
        lo, hi = limites_trecho(l, i)
        util = hi - lo
        if util < 100:
            continue
        n = max(1, int(math.ceil(util / vao)))
        ocup = []
        for it in outros:
            if it["seg"] == i:
                comp = comprimento_item(l, d, it)
                ocup.append((it["pos"] - comp / 2 - 40.0, it["pos"] + comp / 2 + 40.0))
        for q in range(n):
            s = lo + util * (q + 0.5) / n
            for o0, o1 in ocup:
                if o0 <= s <= o1:
                    s = o1 + 60.0 if (o1 + 60.0) < hi else o0 - 60.0
            s = max(lo + 30.0, min(hi - 30.0, s))
            zc = (a[2] + (b[2] - a[2]) * (s / L)) if L else a[2]
            tipo = sup_padrao(ax)
            if tipo == "SHOE":
                alt = max(100.0, min(3000.0, zc - d["od"] / 2 - 12.0)) if zc > d["od"] else 150.0
            else:
                alt = 150.0
            giro, alvo = 0.0, ""
            if alvo_fn is not None:                      # fixação na construção mais próxima (piso, laje, parede…)
                pt_ = add(a, mul(ax, s))
                r = alvo_fn(pt_, tipo, ax, d["od"] / 2.0)
                if r:
                    alt, giro, alvo = r["alt"], r["giro"], r["alvo"]
            novos.append(dict(tipo="SUPPORT", seg=i, pos=s, sup=tipo, giro=giro, alt=alt, tag="", alvo=alvo))
    l["itens"] = outros + novos
    return len(novos), vao


def _dist_seg_seg(p1, q1, p2, q2):
    """Distância mínima entre dois segmentos 3D."""
    u, v, w = sub(q1, p1), sub(q2, p2), sub(p1, p2)
    a, b, c, dd, e = dot(u, u), dot(u, v), dot(v, v), dot(u, w), dot(v, w)
    D = a * c - b * b
    sD = tD = D
    if D < 1e-9:
        sN, sD, tN, tD = 0.0, 1.0, e, c
    else:
        sN, tN = b * e - c * dd, a * e - b * dd
        if sN < 0:
            sN, tN, tD = 0.0, e, c
        elif sN > sD:
            sN, tN, tD = sD, e + b, c
    if tN < 0:
        tN = 0.0
        if -dd < 0:
            sN, sD = 0.0, 1.0
        elif -dd > a:
            sN, sD = sD, sD
        else:
            sN, sD = -dd, a
    elif tN > tD:
        tN = tD
        if (-dd + b) < 0:
            sN, sD = 0.0, 1.0
        elif (-dd + b) > a:
            sN, sD = sD, sD
        else:
            sN, sD = (-dd + b), a
    sc = 0.0 if abs(sN) < 1e-12 else sN / sD
    tc = 0.0 if abs(tN) < 1e-12 else tN / tD
    return vlen(add(w, sub(mul(u, sc), mul(v, tc))))


def _ramal_de(Pf, Pp, tol=60.0):
    """True se o início de Pf está junto ao eixo de Pp (ramal; a saída do tê fica a ~1 tê do eixo)."""
    p0 = Pf[0]
    for i in range(len(Pp) - 1):
        d, _, _L = ponto_seg(p0, Pp[i], Pp[i + 1])
        if d < tol:
            return True
    return False


def verificar(pares):
    """pares = [(chave, linha)] -> lista de (nivel, tag, chave, texto); nivel 'erro' | 'aviso' | 'info'."""
    out = []
    for ch, l in pares:
        preencher(l)
        tag = l["tag"]
        P = [tuple(p) for p in l["pontos"]]
        if len(P) < 2:
            out.append(("erro", tag, ch, "Linha com menos de 2 pontos."))
            continue
        an = analisar(l)
        for a in an["avisos"]:
            out.append(("aviso", tag, ch, a))
        from . import calc_eng as _CE          # engenharia (B31.3, classe, hidráulica, flexibilidade)
        out.extend(_CE.verificar_eng(l, an, ch))
        d = dim(l)
        vao = vao_maximo(l, d)
        sup = {}
        for it in l["itens"]:
            if it["tipo"] == "SUPPORT":
                sup.setdefault(it["seg"], []).append(it["pos"])
        for i in range(len(P) - 1):
            lo, hi = limites_trecho(l, i)
            pts = sorted([lo] + sup.get(i, []) + [hi])
            gaps = [(pts[k + 1] - pts[k]) for k in range(len(pts) - 1)]
            if gaps and max(gaps) > vao * 1.001 and (hi - lo) > vao:
                out.append(("aviso", tag, ch, "Trecho %d: vão de %.2f m sem suporte (máx. de referência %.2f m)."
                            % (i + 1, max(gaps) / 1000.0, vao / 1000.0)))
        for it in l["itens"]:
            k = it["tipo"]
            g = ((it.get("giro", 0.0) or 0.0) % 360.0)
            s0 = it["seg"]
            if s0 >= len(P) - 1:
                out.append(("erro", tag, ch, "Item em trecho inexistente."))
                continue
            ax = unit(sub(P[s0 + 1], P[s0]))
            vertical = abs(ax[2]) > 0.9
            if it["pos"] < 0 or it["pos"] > vlen(sub(P[s0 + 1], P[s0])):
                out.append(("erro", tag, ch, "%s fora do trecho %d." % (T.VALVULAS.get(k, k), s0 + 1)))
            if k == "GATE" and not vertical and 135 <= g <= 225:
                out.append(("aviso", tag, ch, "Válvula gaveta com volante para BAIXO (acumula sedimentos/gaxeta)."))
            if k == "CHECK" and vertical and ((ax[2] * sentido(l) < 0) != bool(it.get("inv"))):
                out.append(("aviso", tag, ch, "Retenção em fluxo vertical descendente: não fecha por gravidade."))
            if k == "CHECK" and not vertical and 135 <= g <= 225:
                out.append(("aviso", tag, ch, "Retenção de portinhola com tampa para baixo: confira o fabricante."))
            if k == "STRAINER" and not vertical and 60 < g < 300:
                out.append(("aviso", tag, ch, "Filtro Y com cesta para o lado/cima: acúmulo de sujeira."))
        if l.get("fim") == "LIVRE":
            out.append(("info", tag, ch, "Ponta final aberta (sem flange/tampão)."))
    out.extend(verificar_instrumentos(pares))
    out.extend(verificar_tags(pares))
    for i in range(len(pares)):
        for j in range(i + 1, len(pares)):
            (c1, l1), (c2, l2) = pares[i], pares[j]
            P1 = [tuple(p) for p in l1["pontos"]]
            P2 = [tuple(p) for p in l2["pontos"]]
            if len(P1) < 2 or len(P2) < 2:
                continue
            r1 = dim(preencher(l1))["od"] / 2
            r2 = dim(preencher(l2))["od"] / 2
            t1 = max(60.0, 1.3 * tee_c(l1, dim(l1)))
            t2 = max(60.0, 1.3 * tee_c(l2, dim(l2)))
            if _ramal_de(P1, P2, t2) or _ramal_de(P2, P1, t1):
                continue
            ruim = None
            for a in range(len(P1) - 1):
                for b in range(len(P2) - 1):
                    dist = _dist_seg_seg(P1[a], P1[a + 1], P2[b], P2[b + 1])
                    if dist < (r1 + r2) * 0.98 and (ruim is None or dist < ruim):
                        ruim = dist
            if ruim is not None:
                out.append(("erro", l1["tag"], c1, "Interferência com %s (distância %.0f mm < %.0f mm)." %
                            (l2["tag"], ruim, r1 + r2)))
    return out


def _desc_dn(l, d):
    return _dnlabel(l, d)


def instrumentos_do_desenho(pares):
    """Índice de instrumentos: lista de dict (tag, isa, nome, grupo, montagem, linha, dn, seg, pos, chave)."""
    out = []
    for ch, l in pares:
        preencher(l)
        d = dim(l)
        for it in l["itens"]:
            k = it["tipo"]
            ins = it.get("ins") if k == "INSTR" else (k if k in T.INSTR_LINHA else None)
            if not ins or ins not in T.INSTRUMENTOS:
                continue
            i = T.INSTRUMENTOS[ins]
            out.append(dict(chave=ch, tag=it.get("tag") or "", isa=i["isa"], ins=ins, nome=i["nome"], grupo=i["grupo"],
                            montagem="Em linha" if i["montagem"] == "linha" else "Tomada", linha=l["tag"],
                            dn=_dnlabel(l, d), seg=it["seg"] + 1, pos=it["pos"]))
    return out


def verificar_instrumentos(pares):
    """Trechos retos recomendados e orientação dos instrumentos. -> [(nivel, tag, chave, texto)]"""
    out = []
    for ch, l in pares:
        preencher(l)
        P = [tuple(p) for p in l["pontos"]]
        if len(P) < 2:
            continue
        d = dim(l)
        for it in l["itens"]:
            k = it["tipo"]
            if k not in T.INSTR_LINHA or it["seg"] >= len(P) - 1:
                continue
            seg = it["seg"]
            ax = unit(sub(P[seg + 1], P[seg]))
            nome = T.INSTRUMENTOS[k]["nome"]
            Lc = comprimento_item(l, d, it)
            lo, hi = limites_trecho(l, seg)
            a0, b0 = it["pos"] - Lc / 2, it["pos"] + Lc / 2
            lim_up = lo if lo > 0 else None
            lim_dn = hi if hi < vlen(sub(P[seg + 1], P[seg])) - 1e-6 else None
            outros = [(o["pos"], comprimento_item(l, d, o)) for o in l["itens"]
                      if o is not it and o["seg"] == seg and o["tipo"] not in ("SUPPORT", "INSTR")]
            outros += [(r["pos"], 2 * tee_c(l, d)) for r in l.get("ramais", []) if r["seg"] == seg]
            for pos, Lo in outros:
                if pos < it["pos"]:
                    lim_up = max(lim_up if lim_up is not None else -1e18, pos + Lo / 2)
                else:
                    lim_dn = min(lim_dn if lim_dn is not None else 1e18, pos - Lo / 2)
            req = T.RETOS.get(k)
            if req:
                antes = None if lim_up is None else a0 - lim_up        # folgas na ordem dos pontos
                depois = None if lim_dn is None else lim_dn - b0
                if l.get("fluxo_inv"):
                    antes, depois = depois, antes
                for folga, minimo, lado in ((antes, req[0], "montante"), (depois, req[1], "jusante")):
                    if folga is not None and folga < minimo * d["od"] - 1.0:
                        out.append(("aviso", l["tag"], ch, "%s %s: trecho reto a %s de %.1f D (mín. recomendado %d D)."
                                    % (nome, it.get("tag", ""), lado, max(0.0, folga) / d["od"], minimo)))
            if k == "ROTAMETER":
                vert = abs(ax[2]) > 0.9
                if not vert:
                    out.append(("aviso", l["tag"], ch, "Rotâmetro fora da vertical: deve ser instalado na vertical."))
                elif (ax[2] * sentido(l) < 0) != bool(it.get("inv")):
                    out.append(("aviso", l["tag"], ch, "Rotâmetro com fluxo descendente: o fluxo deve ser ascendente."))
    return out


# ------------------------------------------------------------------ TAGS
def _tags_derivadas(l, els):
    """Dá tag a todo componente automático: <tag da linha>-<prefixo><sequência> (ex.: INC-001-CV01)."""
    cont = {}
    for e in els:
        if (e.get("tag") or "").strip():
            continue
        p = T.PREFIXO_DERIVADO.get(e["kind"], "XX")
        cont[p] = cont.get(p, 0) + 1
        e["tag"] = "%s-%s%02d" % (l["tag"], p, cont[p])
        e["tag_auto"] = True


def prefixo_item(it):
    """Prefixo de tag de um item inserido (HV, NRV, RD, AP, FT, PT…)."""
    k = it.get("tipo")
    if k == "SUPPORT":
        return T.PREFIXO_SUPORTE.get(it.get("sup", "SHOE"), "PS")
    if k == "INSTR":
        return T.INSTRUMENTOS.get(it.get("ins"), {}).get("isa", "XX").split("/")[-1]
    if k in T.INSTR_LINHA:
        return T.INSTRUMENTOS[k]["isa"].split("/")[-1]
    return T.PREFIXO_TAG.get(k, "PC")


def proxima_tag(prefixo, usados, inicio=1):
    pat = re.compile("^" + re.escape(prefixo) + r"-(\d+)$")
    mx = 0
    for t in usados:
        m = pat.match(t)
        if m:
            mx = max(mx, int(m.group(1)))
    return "%s-%03d" % (prefixo, max(mx + 1, inicio))


def garantir_tags(l, usados):
    """Preenche tags faltantes ou repetidas dos itens e tês da linha ``l``.
    ``usados`` = tags dos OUTROS objetos do projeto; é atualizado com as desta linha. -> nº de tags criadas."""
    n = 0
    vistos = set()
    for it in l.get("itens", []):
        t = (it.get("tag") or "").strip()
        if not t or t in usados or t in vistos:
            t = proxima_tag(prefixo_item(it), usados | vistos)
            it["tag"] = t
            n += 1
        vistos.add(t)
    for r in l.get("ramais", []):
        t = (r.get("tag_te") or "").strip()
        if not t or t in usados or t in vistos:
            t = proxima_tag("TE", usados | vistos)
            r["tag_te"] = t
            n += 1
        vistos.add(t)
    usados.update(vistos)
    return n


def tags_da_linha(l):
    """Registro completo de tags da linha: lista de (categoria, tag, descrição, posição_mm|None, automática)."""
    out = [("Linha", l["tag"], "%s · %s" % (T.SERVICOS.get(l["servico"], {}).get("nome", ""), _dnlabel(l, dim(l))),
            None, False)]
    if len(l["pontos"]) < 2:
        return out
    an = analisar(l)
    for e in an["elementos"]:
        cat = T.NOME_DERIVADO.get(e["kind"], e["kind"])
        if e["kind"] in ("VALVE",):
            cat = T.VALVULAS.get(e.get("sub"), "Válvula")
        if e["kind"] == "INSTR":
            cat = T.INSTRUMENTOS.get(e.get("ins"), {}).get("nome", "Instrumento")
        if e["kind"] == "SUPPORT":
            cat = "Suporte — " + T.SUPORTES.get(e.get("sub"), "")
        out.append((cat, e.get("tag", ""), _desc(l, e), tuple(e["c"]), bool(e.get("tag_auto"))))
    return out


def verificar_tags(pares):
    """Tags faltantes ou repetidas (linhas, itens, tês). -> [(nivel, tag, chave, texto)]"""
    out = []
    donos = {}
    for ch, l in pares:
        preencher(l)
        if not (l.get("tag") or "").strip():
            out.append(("erro", "(sem tag)", ch, "Linha sem tag. Use “Completar tags”."))
        else:
            donos.setdefault(l["tag"], []).append((l["tag"], ch, "linha"))
        for it in l["itens"]:
            t = (it.get("tag") or "").strip()
            if not t:
                out.append(("aviso", l["tag"], ch, "%s sem tag. Use “Completar tags”." %
                            (T.VALVULAS.get(it["tipo"]) or T.INSTRUMENTOS.get(it.get("ins"), {}).get("nome") or
                             T.SUPORTES.get(it.get("sup")) or it["tipo"])))
            else:
                donos.setdefault(t, []).append((l["tag"], ch, "item"))
        for r in l.get("ramais", []):
            t = (r.get("tag_te") or "").strip()
            if not t:
                out.append(("aviso", l["tag"], ch, "Tê sem tag. Use “Completar tags”."))
            else:
                donos.setdefault(t, []).append((l["tag"], ch, "tê"))
    for t, lst in donos.items():
        if len(lst) > 1:
            out.append(("erro", lst[0][0], lst[0][1], "Tag duplicada “%s” (em %s). Use “Completar tags”." %
                        (t, ", ".join(sorted({x[0] for x in lst})))))
    return out
