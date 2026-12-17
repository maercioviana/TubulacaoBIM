# SPDX-License-Identifier: GPL-3.0-or-later
"""Cálculos de engenharia da linha (cola entre ``modelo`` e ``engenharia``; sem Qt)."""
from __future__ import annotations

from . import engenharia as E
from . import modelo as M
from . import tabelas as T


def classe_flange(l):
    """'ASME 300' -> '300'; PN ou sem flange -> None."""
    f = str(l.get("flange", ""))
    if f.upper().startswith("ASME"):
        n = f.split()[-1]
        return n if n in E.PT_RATING else None
    return None


def K_total(a):
    """Soma de K (Crane) dos acessórios da linha, para a perda de carga."""
    K = 0.0
    for e in a["elementos"]:
        k, nps = e["kind"], (e["d"].get("nps") or "")
        if k == "ELBOW":
            ang = e.get("angle", 90)
            base = "ELBOW45" if ang <= 50 else "ELBOW90"
            K += E.K_acessorio(base, nps) * (1.0 if ang <= 50 else ang / 90.0)
        elif k == "TEE":
            K += E.K_acessorio("TEE_RUN", nps)
        elif k == "REDUCER":
            K += E.K_acessorio("REDUCER", nps)
        elif k == "VALVE" and e.get("sub") in E.LEQ_D:
            K += E.K_acessorio(e["sub"], nps)
    return K


def parametros(l, a):
    k = M.mat_eng(l)
    d = M.dim(l)
    P = [tuple(float(c) for c in p) for p in l["pontos"]]
    L = sum(M.vlen(M.sub(P[i + 1], P[i])) for i in range(len(P) - 1)) / 1000.0
    par = dict(P=l["p_bar"], T=l["t_c"], D=d["od"], mat=k, c=l["corr"], t_nom=d["wt"],
               opcoes_esp=dict(T.linha(l["spec"], d["row"])["esp"]), classe=classe_flange(l),
               pontos=P, L=L, dz=(P[-1][2] - P[0][2]) * M.sentido(l) / 1000.0, K=K_total(a), rho=l["rho"], mu=l["mu"],
               isol=l["isol_mm"] or None)
    if l.get("vazao"):
        par["Q"] = l["vazao"]
    return par, d


def calcular(l, a=None):
    """Memória de cálculo da linha. -> dict(r, txt, escolhida) ou None se não houver pontos."""
    M.preencher(l)
    if len(l["pontos"]) < 2:
        return None
    a = a or M.analisar(l)
    par, d = parametros(l, a)
    titulo = "Memória de cálculo — linha %s" % l["tag"]
    if par["mat"] is None:      # PVC, PEAD, cobre...: só hidráulica e pesos
        L = [titulo, "=" * len(titulo),
             "Material não metálico/rosqueado (%s): sem cálculo B31.3 nem classe de flange." % T.ESPECS[l["spec"]]["nome"],
             "Use a pressão nominal (PN/SDR) da tabela do material."]
        r = dict(entrada=par, avisos=[], escolhida=None)
        if par.get("Q"):
            h = E.hidraulica(par["Q"], d["id"], par["L"], par["rho"], par["mu"], 0.0015, par["K"], par["dz"])
            r["hidraulica"] = h
            L += ["", "Hidráulica: v = %.2f m/s, Re = %.0f (%s), ΔP total = %.3f bar" % (
                h["v"], h["Re"], h["regime"], h["dp_total"])]
            if h["v"] > 3.0:
                r["avisos"].append("Velocidade alta para tubo plástico (%.1f m/s)." % h["v"])
        return dict(r=r, txt="\n".join(L), escolhida=None)
    r = E.calcular_linha(par)
    return dict(r=r, txt=E.formatar_relatorio(r, titulo), escolhida=r.get("escolhida"))


def verificar_eng(l, a, ch=None):
    """Itens para M.verificar: [(nivel, tag, chave, texto)]."""
    out = []
    tag = l["tag"]
    if len(l["pontos"]) < 2 or not (l.get("p_bar") or 0) > 0:
        return out
    try:
        c = calcular(l, a)
    except Exception as ex:     # cálculo nunca derruba a verificação
        return [("info", tag, ch, "Cálculo de engenharia não executado: %s" % ex)]
    if not c:
        return out
    r = c["r"]
    for av in r.get("avisos", []):
        grave = ("NÃO atende" in av) or ("Nenhum schedule" in av)
        out.append(("erro" if grave and "Flexibilidade" not in av else "aviso", tag, ch, av))
    if r.get("velocidade") and "dentro" not in r["velocidade"]:
        out.append(("aviso", tag, ch, "Velocidade %s" % r["velocidade"]))
    n = a.get("soldas_campo", 0)
    if n:
        out.append(("info", tag, ch, "%d solda(s) de campo em %d spool(s)." % (n, len(a.get("spools", [])))))
    return out
