# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulação hidráulica da rede em REGIME PERMANENTE, líquido incompressível (Python puro).

Nós com carga total H (m); trechos com Darcy-Weisbach + K de acessórios; bombas centrífugas, válvulas (abertura),
retenções, vasos/tanques (carga fixa pelo nível e pressão) e pontas livres (pressão ou fechadas). Solução pelo método
do gradiente (Todini/EPANET). Resultado de ESTUDO: confira com cálculo manual ou software reconhecido.
"""
from __future__ import annotations

import math

from . import engenharia as E
from . import modelo as M
from . import tabelas as T

G = 9.80665
RUG = {"aco": 0.046, "aco_rosca": 0.15, "inox": 0.015, "fofo": 0.26, "fd": 0.1, "cobre": 0.0015, "pvc": 0.0015,
       "cpvc": 0.0015, "pe": 0.007, "ppr": 0.007}
TANQUES = ["VASO_VERT", "VASO_HORIZ", "VASO_ESF", "TANQUE_ATM", "COLUNA", "CALDEIRA"]
K_TROCADOR = 10.0          # shortcut: trocador como K fixo no bocal; usar a perda do fabricante quando houver


def cfg_padrao():
    return dict(rho=998.0, mu=1.0, t=20.0, bombas={}, tanques={}, contornos={}, valvulas={})


def _area(d_mm):
    return math.pi / 4.0 * (d_mm / 1000.0) ** 2


class Rede:
    def __init__(self):
        self.nos = []          # dict(z m, nome, fixo H|None)
        self.trechos = []      # dict(u, v, tipo, ...)
        self.avisos = []       # (nivel, texto)
        self.entradas = dict(bombas={}, tanques={}, contornos={}, valvulas={})
        self.instrumentos = []  # (tag, tipo, índice do trecho, fração, ponto mm)
        self.marcas = []        # (ponto mm, tipo "valvula"|"bomba", tag)

    def no(self, z, nome, fixo=None, **kw):
        self.nos.append(dict(z=z, nome=nome, fixo=fixo, **kw))
        return len(self.nos) - 1

    def trecho(self, u, v, tipo, **kw):
        kw.update(u=u, v=v, tipo=tipo)
        kw.setdefault("fechado", False)
        kw.setdefault("retencao", False)
        self.trechos.append(kw)
        return len(self.trechos) - 1


def montar(linhas, equips, cfg):
    """linhas = [dict], equips = [dict com 'bocais'] -> Rede. ``cfg`` completa o que o usuário informou."""
    R = Rede()
    gama = cfg["rho"] * G
    linhas = [M.preencher(dict(l)) for l in linhas if len(l.get("pontos", [])) >= 2]
    bocais = []                                   # (pos, índice do nó)
    for e in equips:
        tipo, tag = e["tipo"], e.get("tag") or e["tipo"]
        nz = {}
        if tipo in TANQUES:
            alt = float(e.get("altura", 3000.0))
            c = dict(nivel=round(0.7 * alt / 1000.0, 2), bar=0.0)
            c.update(cfg["tanques"].get(tag, {}))
            R.entradas["tanques"][tag] = c
            lamina = e.get("z", 0.0) / 1000.0 + c["nivel"]
        for b in e.get("bocais", []):
            z = b["pos"][2] / 1000.0
            fixo, kw = None, {}
            if tipo in TANQUES:
                # bocal acima do nível descarrega livre contra a pressão do gás: só recebe, não fornece líquido
                fixo = max(lamina, z) + c["bar"] * 1e5 / gama
                kw = dict(tanque=tag, seco=z > lamina)
            nz[b["nome"]] = R.no(z, "%s %s" % (tag, b["nome"]), fixo, **kw)
            bocais.append((tuple(b["pos"]), nz[b["nome"]]))
        if tipo.startswith("BOMBA") and "N1" in nz:
            R.marcas.append((tuple(next(b["pos"] for b in e["bocais"] if b["nome"] == "N1")), "bomba", tag))
        if tipo.startswith("BOMBA") and "N1" in nz and "N2" in nz:
            p = dict(ligada=True, q=50.0, h=30.0)
            p.update(cfg["bombas"].get(tag, {}))
            R.entradas["bombas"][tag] = p
            R.trecho(nz["N1"], nz["N2"], "bomba", tag=tag, qn=p["q"] / 3600.0, hn=p["h"], fechado=not p["ligada"],
                     retencao=True, d=next(b["de"] for b in e["bocais"] if b["nome"] == "N1"))
        elif tipo.startswith("TROC"):
            for a, b in (("N1", "N2"), ("N3", "N4")):
                if a in nz and b in nz:
                    d = next(x["de"] for x in e["bocais"] if x["nome"] == a) * 0.9
                    R.trecho(nz[a], nz[b], "tubo", tag="%s %s-%s" % (tag, a, b), L=0.0, d=d, K=K_TROCADOR, rug=0.046)
        elif tipo not in TANQUES:
            R.avisos.append(("info", "%s: equipamento de gás ou não suportado — não simulado." % tag))
    tags = {l["tag"] for l in linhas}
    tes, filhas = {}, {}
    for l in linhas:
        P = [tuple(p) for p in l["pontos"]]
        acc = [0.0]
        for a, b in zip(P, P[1:]):
            acc.append(acc[-1] + M.vlen(M.sub(b, a)))
        for r in l.get("ramais", []):
            if r["seg"] < len(P) - 1:
                s = acc[r["seg"]] + r["pos"]
                ax = M.unit(M.sub(P[r["seg"] + 1], P[r["seg"]]))
                n = R.no((P[r["seg"]][2] + ax[2] * r["pos"]) / 1000.0, "tê %s" % l["tag"])
                tes[(l["tag"], round(s, 1))] = n
                if r.get("tag") in tags:
                    filhas[r["tag"]] = n
                else:
                    R.avisos.append(("info", "%s: tê sem linha na derivação — considerado fechado." % l["tag"]))
    soltas = []                                    # pontas de linha: (pos, nó)

    def ponta(l, lado, p):
        for pos, n in bocais:
            if M.vlen(M.sub(p, pos)) < 140.0:
                return n
        for pos, n in soltas:
            if M.vlen(M.sub(p, pos)) < 5.0:
                R.nos[n]["fixo"] = None            # duas linhas unidas: não é ponta livre
                R.entradas["contornos"].pop(R.nos[n]["nome"], None)
                return n
        chave = "%s:%s" % (l["tag"], lado)
        c = dict(tipo="fechado" if l.get(lado) == "TAMPAO" else "pressao", bar=0.0)
        c.update(cfg["contornos"].get(chave, {}))
        R.entradas["contornos"][chave] = c
        z = p[2] / 1000.0
        n = R.no(z, chave, z + c["bar"] * 1e5 / gama if c["tipo"] == "pressao" else None)
        soltas.append((p, n))
        return n
    for l in linhas:
        tag = l["tag"]
        P = [tuple(map(float, p)) for p in l["pontos"]]
        acc = [0.0]
        for a, b in zip(P, P[1:]):
            acc.append(acc[-1] + M.vlen(M.sub(b, a)))
        an = M.analisar(l)

        def arco(q):
            _d, i, s = min((M.ponto_seg(q, P[i], P[i + 1])[0], i, M.ponto_seg(q, P[i], P[i + 1])[1])
                           for i in range(len(P) - 1))
            return acc[i] + s

        def ponto(s):
            i = max(k for k in range(len(P) - 1) if acc[k] <= s + 1e-6)
            return M.add(P[i], M.mul(M.unit(M.sub(P[i + 1], P[i])), s - acc[i]))
        cortes = {0.0: filhas[tag] if tag in filhas else ponta(l, "inicio", P[0]), acc[-1]: None}
        cortes[acc[-1]] = ponta(l, "fim", P[-1])
        for (mae, s), n in tes.items():
            if mae == tag:
                cortes[s] = n
        for e in an["elementos"]:                  # cada redução separa dois diâmetros
            if e["kind"] == "REDUCER":
                s = round(arco(e["b"]), 1)
                cortes[s] = R.no(ponto(s)[2] / 1000.0, "redução %s" % tag)
        S = sorted(cortes)
        rug = RUG.get(T.ESPECS[l["spec"]]["familia"], 0.046)
        for s0, s1 in zip(S, S[1:]):
            els = [e for e in an["elementos"] if e["kind"] not in ("BOLTS", "SUPPORT", "INSTR")
                   and s0 - 0.5 <= arco(M.mul(M.add(e["a"], e["b"]), 0.5)) < s1 + 0.5]
            canos = [e for e in els if e["kind"] == "PIPE"]
            dim = (canos[0] if canos else els[0])["d"] if els else M.dim(l)
            K, fechado, retencao = 0.0, False, False
            for e in els:
                k, nps = e["kind"], e["d"].get("nps") or ""
                if k == "ELBOW":
                    ang = e.get("angle", 90)
                    K += E.K_acessorio("ELBOW45", nps) if ang <= 50 else E.K_acessorio("ELBOW90", nps) * ang / 90.0
                elif k == "TEE":
                    K += E.K_acessorio("TEE_RUN", nps) / 2.0
                elif k == "REDUCER":
                    K += E.K_acessorio("REDUCER", nps)
                elif k == "VALVE":
                    sub, vt = e.get("sub"), e.get("tag") or "%s/%s" % (tag, e.get("sub"))
                    ab = float(cfg["valvulas"].get(vt, 100.0))
                    if sub not in ("CHECK", "STRAINER", "EXPJOINT", "FLOWMETER"):
                        R.entradas["valvulas"][vt] = ab
                        R.marcas.append((M.mul(M.add(e["a"], e["b"]), 0.5), "valvula", vt))
                    base = E.K_acessorio(sub, nps) if sub in E.LEQ_D or sub in E.K_DIRETO else 0.5
                    if ab <= 0.0:
                        fechado = True
                    else:                          # shortcut: K ∝ 1/abertura²; usar a curva Kv do fabricante
                        K += base / (ab / 100.0) ** 2
                    retencao = retencao or sub == "CHECK"
                    if retencao and e.get("inv"):
                        R.avisos.append(("aviso", "%s: retenção %s invertida — a simulação usa o sentido da linha." %
                                         (tag, vt)))
            inv = bool(l.get("fluxo_inv"))
            u, v = cortes[s0], cortes[s1]
            pts = [ponto(s0)] + [P[k] for k in range(len(P)) if s0 + 1 < acc[k] < s1 - 1] + [ponto(s1)]
            if inv:
                u, v, pts = v, u, pts[::-1]
            i = R.trecho(u, v, "tubo", tag=tag, L=(s1 - s0) / 1000.0, d=dim["id"], K=K, rug=rug,
                         fechado=fechado, retencao=retencao, p_max=float(l.get("p_bar") or 0.0), pts=pts)
            for it in l["itens"]:
                ins = it.get("ins") if it["tipo"] == "INSTR" else (it["tipo"] if it["tipo"] in T.INSTR_LINHA else None)
                s = acc[it["seg"]] + it["pos"] if it["seg"] < len(P) - 1 else -1.0
                if ins and s0 <= s < s1:
                    f = (s - s0) / (s1 - s0)
                    R.instrumentos.append((it.get("tag") or ins, T.INSTRUMENTOS.get(ins, {}).get("isa", ins), i,
                                           1.0 - f if inv else f, ponto(s)))
    return R


def _perda(t, Q, rho, mu):
    """(perda de carga h = Hu − Hv, dh/dQ) para a vazão Q (m³/s)."""
    if t["tipo"] == "bomba":                       # curva: H = H0 − k·Q², H0 = 1,25·Hn, passa em (Qn, Hn)
        h0 = 1.25 * t["hn"]
        k = (h0 - t["hn"]) / t["qn"] ** 2
        return -h0 + k * Q * abs(Q), max(2.0 * k * abs(Q), 0.1)
    d, A = t["d"] / 1000.0, _area(t["d"])
    q = max(abs(Q), 1e-6)
    f = E.fator_atrito(rho * q / A * d / (mu / 1000.0), t["d"], t["rug"])
    r = (f * t["L"] / d + t["K"]) / (2.0 * G * A * A)
    r = max(r, 1.0)
    return r * Q * abs(Q), max(2.0 * r * q, 1e-2)


def _linear(A, b):
    n = len(b)
    for c in range(n):
        p = max(range(c, n), key=lambda r: abs(A[r][c]))
        A[c], A[p], b[c], b[p] = A[p], A[c], b[p], b[c]
        for r in range(c + 1, n):
            if A[r][c]:
                m = A[r][c] / A[c][c]
                for k in range(c, n):
                    A[r][k] -= m * A[c][k]
                b[r] -= m * b[c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (b[r] - sum(A[r][k] * x[k] for k in range(r + 1, n))) / A[r][r]
    return x


def _gradiente(R, abertos, rho, mu):
    viz = {}
    for i in abertos:
        t = R.trechos[i]
        viz.setdefault(t["u"], []).append(t["v"])
        viz.setdefault(t["v"], []).append(t["u"])
    alc = {k for k, n in enumerate(R.nos) if n["fixo"] is not None}
    fila = list(alc)
    while fila:
        for v in viz.get(fila.pop(), []):
            if v not in alc:
                alc.add(v)
                fila.append(v)
    ativos = [i for i in abertos if R.trechos[i]["u"] in alc]
    inc = [k for k in sorted(alc) if R.nos[k]["fixo"] is None]
    idx = {k: j for j, k in enumerate(inc)}
    H = {k: (R.nos[k]["fixo"] if R.nos[k]["fixo"] is not None else 0.0) for k in alc}
    Q = {i: (R.trechos[i]["qn"] if R.trechos[i]["tipo"] == "bomba" else _area(R.trechos[i]["d"])) for i in ativos}
    for _volta in range(200):
        A = [[0.0] * len(inc) for _ in inc]
        b = [0.0] * len(inc)
        hd = {}
        for i in ativos:
            t = R.trechos[i]
            h, d = hd[i] = _perda(t, Q[i], rho, mu)
            y = Q[i] - h / d                       # Q_novo = y + (Hu − Hv)/d
            for a, o, s in ((t["u"], t["v"], 1.0), (t["v"], t["u"], -1.0)):
                if a in idx:
                    j = idx[a]
                    A[j][j] += 1.0 / d
                    b[j] -= s * y
                    if o in idx:
                        A[j][idx[o]] -= 1.0 / d
                    else:
                        b[j] += H[o] / d
        for k, v in zip(inc, _linear(A, b)):
            H[k] = v
        dif = tot = 0.0
        for i in ativos:
            t = R.trechos[i]
            h, d = hd[i]
            novo = Q[i] - (h - (H[t["u"]] - H[t["v"]])) / d
            dif += abs(novo - Q[i])
            tot += abs(novo)
            Q[i] = novo
        if dif <= 1e-7 * tot + 1e-9:
            return H, Q, True
    return H, Q, False


def saida(R, Q, k):
    """Vazão líquida (m³/s) que sai do nó ``k`` para a rede."""
    return sum(q if R.trechos[i]["u"] == k else -q for i, q in Q.items()
               if k in (R.trechos[i]["u"], R.trechos[i]["v"]))


def resolver(R, cfg):
    """-> dict(H {nó: m}, Q {trecho: m³/s}, trechos [...], bombas [...], instrumentos [...], avisos [...])."""
    rho, mu = cfg["rho"], cfg["mu"]
    gama = rho * G
    if not any(n["fixo"] is not None for n in R.nos):
        raise ValueError("A rede não tem nenhum ponto de pressão conhecida: informe um vaso/tanque ou uma ponta livre.")
    abertos = [i for i, t in enumerate(R.trechos) if not t["fechado"]]
    originais = [n["fixo"] for n in R.nos]
    for _tentativa in range(len(R.trechos) + len(R.nos) + 1):
        H, Q, ok = _gradiente(R, abertos, rho, mu)
        contra = [i for i in Q if R.trechos[i]["retencao"] and Q[i] < -1e-6]
        if contra:
            abertos.remove(min(contra, key=lambda i: Q[i]))
            continue
        secos = [k for k, n in enumerate(R.nos) if n.get("seco") and n["fixo"] is not None and saida(R, Q, k) > 1e-6]
        if not secos:
            break
        R.nos[secos[0]]["fixo"] = None             # puxaria gás: esse bocal fica sem vazão
        if not any(n["fixo"] is not None for n in R.nos):
            H, Q = {}, {}
            break
    for n, f in zip(R.nos, originais):
        n["fixo"] = f
    avisos = list(R.avisos)
    if not ok:
        avisos.append(("erro", "O cálculo não convergiu: os resultados não são confiáveis."))

    def bar(k):
        return (H[k] - R.nos[k]["z"]) * gama / 1e5 if k in H else None
    trechos = []
    for i, t in enumerate(R.trechos):
        q = Q.get(i, 0.0)
        v = q / _area(t["d"]) if t["tipo"] != "bomba" else 0.0
        r = dict(i=i, tag=t["tag"], tipo=t["tipo"], de=R.nos[t["u"]]["nome"], para=R.nos[t["v"]]["nome"],
                 q=q * 3600.0, v=v, perda=(H[t["u"]] - H[t["v"]]) if i in Q else 0.0, p1=bar(t["u"]), p2=bar(t["v"]))
        trechos.append(r)
        if abs(v) > 3.0:
            avisos.append(("aviso", "%s: velocidade %.1f m/s acima de 3 m/s." % (t["tag"], abs(v))))
        for p in (r["p1"], r["p2"]):
            if p is not None and p < -0.9:
                avisos.append(("erro", "%s: pressão de %.2f bar (vácuo): o líquido vaporiza; resultado inválido." %
                               (t["tag"], p)))
                break
        pm = max(x for x in (r["p1"], r["p2"], 0.0) if x is not None)
        if t.get("p_max") and pm > t["p_max"] + 0.01:
            avisos.append(("erro", "%s: %.1f bar acima da pressão de projeto (%.1f bar)." % (t["tag"], pm, t["p_max"])))
    pv = 10 ** (8.07131 - 1730.63 / (233.426 + cfg["t"])) * 0.00133322        # Antoine, água, bar abs
    bombas = []
    for i, t in enumerate(R.trechos):
        if t["tipo"] != "bomba":
            continue
        q = Q.get(i, 0.0)
        ps = bar(t["u"])
        npsh = None
        if ps is not None and not t["fechado"]:
            npsh = (ps + 1.01325 - pv) * 1e5 / gama + (q / _area(t["d"])) ** 2 / (2 * G)
        bombas.append(dict(tag=t["tag"], ligada=not t["fechado"], q=q * 3600.0,
                           h=H[t["v"]] - H[t["u"]] if i in Q else 0.0, psuc=ps, pdesc=bar(t["v"]), npsh=npsh))
        if t["fechado"]:
            continue
        if q * 3600.0 < 0.05 * t["qn"] * 3600.0:
            avisos.append(("erro", "%s: bomba ligada sem vazão (bloqueada ou carga insuficiente)." % t["tag"]))
        elif q > 1.4 * t["qn"]:
            avisos.append(("aviso", "%s: vazão %.0f%% da nominal (fim de curva)." % (t["tag"], q / t["qn"] * 100)))
        if npsh is not None and npsh < 3.0:
            avisos.append(("aviso", "%s: NPSH disponível %.1f m — compare com o requerido (risco de cavitação)." %
                           (t["tag"], npsh)))
    leituras = []
    for tag, isa, i, fr, _pt in R.instrumentos:
        t, r = R.trechos[i], trechos[i]
        if isa.startswith("P") and r["p1"] is not None and r["p2"] is not None:
            leituras.append((tag, "%.2f bar" % (r["p1"] + (r["p2"] - r["p1"]) * fr)))
        elif isa.startswith("F"):
            leituras.append((tag, "%.1f m³/h" % r["q"]))
    return dict(H=H, Q=Q, trechos=trechos, bombas=bombas, instrumentos=leituras, avisos=avisos, convergiu=ok)


def simular(linhas, equips, cfg):
    R = montar(linhas, equips, cfg)
    return R, resolver(R, cfg)
