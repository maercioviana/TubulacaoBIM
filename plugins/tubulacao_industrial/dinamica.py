# SPDX-License-Identifier: GPL-3.0-or-later
"""Simulação NO TEMPO (quase-estática, Python puro): a cada passo resolve a rede em regime permanente e integra o
nível dos tanques; alarmes de nível, comando liga/desliga de bombas e controle PI de válvulas.
Sem inércia do fluido, golpe de aríete ou temperatura."""
from __future__ import annotations

import copy
import math

from . import rede as R

MAX_PASSOS = 3000


def area_liquida(e):
    """Área (m²) da superfície livre. shortcut: vaso horizontal e esfera usam a área média, não a corda do nível."""
    D = float(e.get("D") or 2000.0) / 1000.0
    if e["tipo"] == "VASO_HORIZ":
        return float(e.get("L") or 4000.0) / 1000.0 * D * math.pi / 4.0
    if e["tipo"] == "VASO_ESF":
        return math.pi * D * D / 6.0
    return math.pi * D * D / 4.0


def altura_util(e):
    return float(e.get("altura") or 3000.0) / 1000.0


def alarmes_padrao(e):
    h = altura_util(e)
    return dict(LL=round(0.1 * h, 2), L=round(0.2 * h, 2), H=round(0.85 * h, 2), HH=round(0.95 * h, 2))


def _faixa(v, a):
    return "LL" if v <= a["LL"] else "L" if v <= a["L"] else "HH" if v >= a["HH"] else "H" if v >= a["H"] else ""


NOMES = {"LL": "nível MUITO BAIXO", "L": "nível baixo", "H": "nível alto", "HH": "nível MUITO ALTO", "": "nível normal"}


def simular_tempo(linhas, equips, cfg, duracao_s, dt_s):
    """cfg: o da simulação permanente, mais ``alarmes`` {tanque: LL,L,H,HH} e ``regras`` [dict]:
      liga_desliga: tanque, alvo (bomba), liga, desliga   (liga < desliga enche; liga > desliga esvazia)
      pi:           tanque, alvo (válvula), sp, kp (%/m), ti (s), sentido (+1 válvula de saída, −1 de entrada)
    -> dict(t, niveis, bombas, valvulas, eventos, estados, avisos)."""
    n = int(duracao_s / dt_s)
    if not 1 <= n <= MAX_PASSOS:
        raise ValueError("Use de 1 a %d passos (duração ÷ passo = %d)." % (MAX_PASSOS, n))
    c = copy.deepcopy(cfg)
    tanques = {(e.get("tag") or e["tipo"]): e for e in equips if e["tipo"] in R.TANQUES}
    if not tanques:
        raise ValueError("A simulação no tempo precisa de pelo menos um tanque ou vaso no desenho.")
    base = R.montar(linhas, equips, c)
    nivel = {t: float(base.entradas["tanques"][t]["nivel"]) for t in tanques}
    for t in tanques:
        c["tanques"][t] = dict(base.entradas["tanques"][t])
    for t, p in base.entradas["bombas"].items():
        c["bombas"][t] = dict(p)
    for t, ab in base.entradas["valvulas"].items():
        c["valvulas"][t] = ab
    alarmes = {t: dict(alarmes_padrao(e), **c.get("alarmes", {}).get(t, {})) for t, e in tanques.items()}
    regras = c.get("regras", [])
    for g in regras:
        alvos = c["bombas"] if g["tipo"] == "liga_desliga" else c["valvulas"]
        if g["tanque"] not in tanques or g["alvo"] not in alvos:
            raise ValueError("Regra com tanque ou alvo que não existe: %s → %s." % (g.get("tanque"), g.get("alvo")))
        if g["tipo"] == "pi":
            g["_u0"], g["_i"] = float(c["valvulas"][g["alvo"]]), 0.0
    T, eventos, estados, avisos = [], [], [], []
    hist_n = {t: [] for t in tanques}
    hist_b = {t: [] for t in c["bombas"]}
    hist_v = {g["alvo"]: [] for g in regras if g["tipo"] == "pi"}
    faixa = {t: "" for t in tanques}
    limite = {t: "" for t in tanques}
    vistos = set()
    for k in range(n + 1):
        agora = k * dt_s
        for t, v in nivel.items():
            c["tanques"][t]["nivel"] = v
            f = _faixa(v, alarmes[t])
            if f != faixa[t]:
                eventos.append((agora, "%s: %s (%.2f m)" % (t, NOMES[f], v)))
                faixa[t] = f
        for g in regras:
            v = nivel[g["tanque"]]
            if g["tipo"] == "liga_desliga":
                enche = g["liga"] < g["desliga"]
                liga = (v <= g["liga"]) if enche else (v >= g["liga"])
                desl = (v >= g["desliga"]) if enche else (v <= g["desliga"])
                atual = c["bombas"][g["alvo"]]["ligada"]
                novo = True if liga else False if desl else atual
                if novo != atual:
                    eventos.append((agora, "%s %s (nível de %s = %.2f m)" % (
                        g["alvo"], "LIGOU" if novo else "DESLIGOU", g["tanque"], v)))
                    c["bombas"][g["alvo"]]["ligada"] = novo
            else:
                erro = (v - g["sp"]) * g["sentido"]
                integral = g["_i"] + erro * dt_s
                u = g["_u0"] + g["kp"] * (erro + (integral / g["ti"] if g["ti"] > 0 else 0.0))
                if 0.0 <= u <= 100.0:                  # anti-windup: não integra saturado
                    g["_i"] = integral
                c["valvulas"][g["alvo"]] = min(100.0, max(0.0, u))
        rede = R.montar(linhas, equips, c)
        try:
            r = R.resolver(rede, c)
        except ValueError as ex:
            raise ValueError("Em t = %.0f s: %s" % (agora, ex))
        for nivel_av, txt in r["avisos"]:
            chave = (nivel_av, txt.split(":")[0], txt.split(":")[-1][:12])
            if nivel_av == "erro" and chave not in vistos:
                vistos.add(chave)
                eventos.append((agora, "ERRO " + txt))
        T.append(agora)
        for t in tanques:
            hist_n[t].append(nivel[t])
        for b in r["bombas"]:
            hist_b[b["tag"]].append(b["q"])
        for tag in hist_v:
            hist_v[tag].append(c["valvulas"][tag])
        estados.append(dict(niveis=dict(nivel), bombas={t: p["ligada"] for t, p in c["bombas"].items()},
                            valvulas=dict(c["valvulas"])))
        if k == n:
            break
        for t, e in tanques.items():                   # integra: o que entra menos o que sai
            q = -sum(R.saida(rede, r["Q"], i) for i, no in enumerate(rede.nos) if no.get("tanque") == t)
            novo = nivel[t] + q * dt_s / area_liquida(e)
            lim = "transbordou" if novo > altura_util(e) else "ficou VAZIO" if novo < 0 else ""
            if lim and lim != limite[t]:
                eventos.append((agora + dt_s, "%s %s" % (t, lim)))
            limite[t] = lim
            nivel[t] = min(altura_util(e), max(0.0, novo))
            if abs(q * dt_s / area_liquida(e)) > 0.1 * altura_util(e) and "passo" not in vistos:
                vistos.add("passo")
                avisos.append("O nível muda mais de 10 %% em um passo: reduza o passo de tempo (agora %.0f s)." % dt_s)
    return dict(t=T, niveis=hist_n, bombas=hist_b, valvulas=hist_v, eventos=eventos, estados=estados, avisos=avisos,
                alarmes=alarmes)


def estado_em(linhas, equips, cfg, estado):
    """(rede, resultado) do instante guardado, para mostrar no 3D."""
    c = copy.deepcopy(cfg)
    base = R.montar(linhas, equips, c)
    for t, v in estado["niveis"].items():
        c["tanques"][t] = dict(base.entradas["tanques"][t], nivel=v)
    for t, on in estado["bombas"].items():
        c["bombas"][t] = dict(base.entradas["bombas"][t], ligada=on)
    c["valvulas"].update(estado["valvulas"])
    return R.simular(linhas, equips, c)
