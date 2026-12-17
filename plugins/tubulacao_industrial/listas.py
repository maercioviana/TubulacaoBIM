# SPDX-License-Identifier: GPL-3.0-or-later
"""Listas de projeto (linhas, válvulas, soldas, suportes, bocais, spools) com peso e centro de gravidade
(Python puro). Massa: tubo, curvas, tês e reduções pela massa por metro do tubo; flanges, válvulas,
parafusos, instrumentos, isolamento e equipamentos NÃO entram."""
from __future__ import annotations

import csv
import math
import os

from . import isometrico as ISO
from . import modelo as M
from . import tabelas as T


def massas(l, a):
    """(kg vazio, kg cheio de água, CG do conjunto cheio em mm | None) de tubos e conexões soldadas."""
    mv = mc = 0.0
    s = [0.0, 0.0, 0.0]
    for e in a["elementos"]:
        k = e["kind"]
        extra = T.MASSA_USUARIO.get(e.get("sub"), 0.0) if k == "VALVE" else 0.0
        if extra:                                  # peça da biblioteca com massa informada
            meio = M.mul(M.add(e["a"], e["b"]), 0.5)
            mv, mc = mv + extra, mc + extra
            s = [s[j] + meio[j] * extra for j in range(3)]
        if k not in ("PIPE", "ELBOW", "TEE", "REDUCER"):
            continue
        comp = e["R"] * e["theta"] if k == "ELBOW" else e["length"]
        vazio = comp / 1000.0 * T.kg_por_m(l["spec"], e["d"]["row"], e["d"]["serie"])
        cheio = vazio + comp / 1000.0 * math.pi / 4.0 * (e["d"]["id"] / 1000.0) ** 2 * 998.0
        meio = M.mul(M.add(e["a"], e["b"]), 0.5)
        mv += vazio
        mc += cheio
        s = [s[j] + meio[j] * cheio for j in range(3)]
    return mv, mc, tuple(c / mc for c in s) if mc else None


def _xyz(p):
    return [int(round(c)) for c in p]


def gerar(linhas, equips):
    """{nome da lista: (cabeçalho, linhas)} a partir de [linha] e [equipamento]."""
    linhas = [M.preencher(dict(l)) for l in linhas if len(l.get("pontos", [])) >= 2]
    L, V, S, P, SP = [], [], [], [], []
    total = [0.0, 0.0, 0.0, 0.0, 0.0]              # vazio, cheio, momentos x y z
    for l in linhas:
        a = M.analisar(l)
        d = M.dim(l)
        dn = M._dnlabel(l, d)
        pts = [tuple(p) for p in l["pontos"]]
        acc = [0.0]
        for p, q in zip(pts, pts[1:]):
            acc.append(acc[-1] + M.vlen(M.sub(q, p)))
        mv, mc, cg = massas(l, a)
        if cg:
            total = [total[0] + mv, total[1] + mc] + [total[2 + j] + cg[j] * mc for j in range(3)]
        lig = ISO.ligacoes(l, linhas, equips)
        L.append([l["tag"], T.SERVICOS.get(l["servico"], {}).get("nome", ""), T.ESPECS[l["spec"]]["nome"], dn,
                  d["serie"], l["flange"] if M.flangeavel(l) else "—", l.get("p_bar", 0), l.get("t_c", 0),
                  round(acc[-1] / 1000.0, 2), round(mv, 1), round(mc, 1)] + (_xyz(cg) if cg else ["", "", ""]) +
                 ([lig["fim"], lig["inicio"]] if l.get("fluxo_inv") else [lig["inicio"], lig["fim"]]))
        for e in a["elementos"]:
            if e["kind"] == "VALVE":
                V.append([e.get("tag", ""), T.VALVULAS.get(e["sub"], e["sub"]), l["tag"], dn,
                          "Flangeada" if e.get("vfim") == "FL" else "Solda/simples",
                          l["flange"] if M.flangeavel(l) else "—"] + _xyz(M.mul(M.add(e["a"], e["b"]), 0.5)))
        for w in a.get("soldas_info", []):
            S.append([l["tag"], w["no"], "Campo" if w["tipo"] == "FW" else "Oficina", dn, d["serie"]] + _xyz(w["pt"]))
        kgm = mc / (acc[-1] / 1000.0) if acc[-1] else 0.0
        sups = sorted((acc[it["seg"]] + it["pos"], it) for it in l["itens"]
                      if it["tipo"] == "SUPPORT" and it["seg"] < len(pts) - 1)
        for k, (s, it) in enumerate(sups):
            de = 0.0 if k == 0 else (sups[k - 1][0] + s) / 2.0
            ate = acc[-1] if k == len(sups) - 1 else (sups[k + 1][0] + s) / 2.0
            ax = M.unit(M.sub(pts[it["seg"] + 1], pts[it["seg"]]))
            P.append([it.get("tag", ""), T.SUPORTES.get(it.get("sup"), it.get("sup", "")), l["tag"], dn,
                      int(round(it.get("alt", 0))), it.get("alvo", ""), round(kgm * (ate - de) / 1000.0, 1)] +
                     _xyz(M.add(pts[it["seg"]], M.mul(ax, it["pos"]))))
        for sp in a.get("spools", []):
            SP.append([sp["tag"], l["tag"], dn, int(round(sp["length"])), round(sp["weight"], 1)])
    B = []
    for e in equips:
        for b in e.get("bocais", []):
            ligada = [l["tag"] for l in linhas for p in (l["pontos"][0], l["pontos"][-1])
                      if M.vlen(M.sub(tuple(p), tuple(b["pos"]))) < 140.0]
            B.append([e.get("tag") or e["tipo"], b["nome"], b.get("desc", ""), b.get("nps", ""), b.get("classe", ""),
                      ", ".join(ligada) or "— sem tubulação"] + _xyz(b["pos"]))
    xyz = ["X mm", "Y mm", "Z mm"]
    if total[1]:
        L.append(["TOTAL", "", "", "", "", "", "", "", "", round(total[0], 1), round(total[1], 1)] +
                 _xyz([total[2 + j] / total[1] for j in range(3)]) + ["", ""])
    return {
        "Linhas": (["Linha", "Serviço", "Material", "DN", "Série", "Flange", "P bar", "T °C", "Comp. m", "Peso vazio kg",
                    "Peso cheio kg", "CG X mm", "CG Y mm", "CG Z mm", "Início", "Fim"], L),
        "Válvulas": (["Tag", "Tipo", "Linha", "DN", "Extremidade", "Classe"] + xyz, V),
        "Soldas": (["Linha", "Nº", "Tipo", "DN", "Série"] + xyz, S),
        "Suportes": (["Tag", "Tipo", "Linha", "DN", "Altura mm", "Fixação", "Carga estimada kg"] + xyz, P),
        "Bocais": (["Equipamento", "Bocal", "Serviço", "DN", "Classe", "Linha ligada"] + xyz, B),
        "Spools": (["Spool", "Linha", "DN", "Comprimento mm", "Peso tubo kg"], SP),
    }


def exportar_csv(listas, pasta):
    """Um CSV por lista, no formato do Excel em português (; e vírgula decimal). -> caminhos."""
    out = []
    for nome, (cab, linhas) in listas.items():
        caminho = os.path.join(pasta, "Lista_%s.csv" % nome.replace("á", "a"))
        with open(caminho, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(cab)
            for r in linhas:
                w.writerow([_celula(v) for v in r])
        out.append(caminho)
    return out


def _celula(v):
    if isinstance(v, float):
        return str(v).replace(".", ",")
    v = str(v)
    return "'" + v if v[:1] in ("=", "+", "@") else v          # não deixar texto virar fórmula na planilha
