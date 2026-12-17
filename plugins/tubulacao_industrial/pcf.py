# SPDX-License-Identifier: GPL-3.0-or-later
"""Exportação PCF (Piping Component File) do resultado de ``modelo.analisar`` (Isogen / Smart Isometrics)."""
from __future__ import annotations

from . import engenharia as E
from . import modelo as M

SKEY_VALV = {("GATE", "FL"): "VVFL", ("GATE", "BW"): "VVBW", ("GLOBE", "FL"): "VGFL", ("GLOBE", "BW"): "VGBW",
             ("BALL", "FL"): "VBFL", ("BALL", "BW"): "VBBW", ("CHECK", "FL"): "VCFL", ("CHECK", "BW"): "VCBW",
             ("BUTTERFLY", "FL"): "VAFL", ("BUTTERFLY", "BW"): "VABW", ("STRAINER", "FL"): "FLFL",
             ("STRAINER", "BW"): "FLBW"}
SKEY_SUP = {"SHOE": "SU01", "GUIDE": "SG01", "ANCHOR": "SA01", "HANGER": "SH01", "CLAMP": "SC01"}


def _itens(l, a):
    out = []
    for e in a["elementos"]:
        k = e["kind"]
        b1, b2 = e["d"]["dn"], e["d2"]["dn"]
        it = dict(p1=e["a"], p2=e["b"], bore1=b1, bore2=b2, tag=e.get("tag", ""))
        try:
            it["desc"] = M._desc(l, e)
        except Exception:
            it["desc"] = ""
        if k in ("PIPE", "FLANGE", "GASKET"):
            it["tipo"] = k
        elif k == "ELBOW":
            it.update(tipo="ELBOW", centro=e["corner"], angulo=e["angle"] * 100)
        elif k == "TEE":
            it.update(tipo="TEE", centro=e["centro"], ramal=e["branch_pt"], bore_ramal=b2)
        elif k == "REDUCER":
            it.update(tipo="REDUCER", ecc=bool(e.get("exc")))
        elif k == "CAP":
            it.update(tipo="CAP", p2=None)
        elif k == "VALVE":
            if (M.dot(M.sub(e["b"], e["a"]), e["fluxo"]) < 0) != bool(e.get("inv")):     # pontas na ordem do fluxo
                it.update(p1=e["b"], p2=e["a"], bore1=b2, bore2=b1)
            it.update(tipo="VALVE", skey=SKEY_VALV.get((e.get("sub"), e.get("vfim", "FL")), "VVFL"))
        elif k == "SUPPORT":
            it = dict(tipo="SUPPORT", p1=e["c"], skey=SKEY_SUP.get(e.get("sub"), "SU01"), tag=e.get("tag", ""),
                      bore1=b1)
        else:
            continue
        out.append(it)
    return out


def pcf_text(pares):
    """pares = [(linha, analise)] -> texto PCF (uma seção PIPELINE-REFERENCE por linha)."""
    partes = []
    for k, (l, a) in enumerate(pares):
        spec = "%s-%s" % (str(l.get("flange", "")).replace(" ", ""), M.mat_eng(l) or T_nome(l))
        partes.append(E.escrever_pcf(_itens(l, a), ref=l["tag"], spec=spec, cabecalho=(k == 0),
                                     extra={"FLUID": T_servico(l), "DESIGN-PRESSURE": "%g bar" % l.get("p_bar", 0),
                                            "DESIGN-TEMPERATURE": "%g C" % l.get("t_c", 0)}))
    return "".join(partes)


def T_nome(l):
    from . import tabelas as T
    return T.ESPECS[l["spec"]]["id"]


def T_servico(l):
    from . import tabelas as T
    return T.SERVICOS.get(l.get("servico"), {}).get("nome", "-")


def escrever(pares, caminho):
    with open(caminho, "w", encoding="utf-8", newline="\n") as f:
        f.write(pcf_text(pares))
    return caminho
