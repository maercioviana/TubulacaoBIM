# SPDX-License-Identifier: GPL-3.0-or-later
"""Equipamentos da linha residencial: louças e metais nos terminais (bacia com válvula de descarga, pia com torneira,
válvula e sifão, lavatório) e caixas de esgoto (gordura, inspeção/passagem, sifonada), com bocais de PVC (bolsa).

Mesmo contrato de ``equip.py``: referencial local com origem no piso, +Y saindo da parede (a parede fica em y = 0).
Os bocais levam ``spec``/``row``/``servico``: a linha traçada a partir deles já nasce no material e diâmetro certos.
Dimensões TÍPICAS de catálogo e da NBR 8160 (caixas): confira com o fabricante e o projeto.
"""
from __future__ import annotations

from . import equip as E
from . import residencial as R
from . import tabelas as T
from .modelo import add, base, casca, mul, tubo, unit

COR_LOUCA = (0.96, 0.96, 0.95)
COR_BANCADA = (0.32, 0.33, 0.35)
COR_INOX = (0.78, 0.80, 0.83)
COR_CONCRETO = (0.66, 0.66, 0.63)
COR_TAMPA = (0.50, 0.50, 0.48)
COR_PVC_ESG = (0.93, 0.93, 0.91)


def _bocal(c, nome, desc, pos, direcao, servico, row, proj=50.0):
    """Bocal de PVC: bolsa saindo do equipamento; a face (onde a linha começa) fica em pos + direção × proj."""
    sv = T.SERVICOS[servico]
    r = T.linha(sv["spec"], row)
    d = unit(direcao)
    de = r["de"]
    face = add(pos, mul(d, proj))
    tubo(c.m, pos, face, de / 2.0 + R.parede(de), de / 2.0, sv["cor"], E._seg(de / 2.0), True, True)
    c.bocais.append(dict(nome=nome, desc=desc, pos=face, dir=d, nps="", dn=r["dn"], de=de, classe="", row=r["id"],
                         spec=sv["spec"], servico=servico,
                         tag=("%s-%s" % (c.eq["tag"], nome)) if c.eq.get("tag") else ""))


def _bacia(c):
    """Bacia sanitária convencional com válvula de descarga na parede; saída de esgoto DN 100 no piso a 300 mm."""
    m, s = c.m, c.s
    eixo = 300.0 * s                                         # eixo da saída até a parede (padrão de 30 cm)
    u, v = base((0.0, 0.0, 1.0))
    zs = [0.0, 120.0, 260.0, 340.0, 390.0]
    rs = [115.0, 125.0, 150.0, 185.0, 195.0]
    casca(m, [(0.0, eixo + 60.0 * s, z * s) for z in zs], [u] * 5, [v] * 5, [r * s for r in rs], [0.0, 0.0, 0.0, 150 * s,
                                                                                                    160 * s],
          COR_LOUCA, 32, tampa0=True, suave_long=True)
    tubo(m, (0.0, eixo + 60.0 * s, 390.0 * s), (0.0, eixo + 60.0 * s, 410.0 * s), 200 * s, 150 * s, (0.98, 0.98, 0.97),
         32, True, True)                                      # assento
    E._box(m, (0.0, 120.0 * s, 330.0 * s), 150 * s, 80 * s, 60 * s, COR_LOUCA)           # corpo traseiro
    # válvula de descarga embutida (acabamento cromado) e tubo de descarga DE 38 até a bacia
    zv = 1100.0
    E._cil(m, (0.0, 0.0, zv), (0.0, 25.0, zv), 70.0, COR_INOX)
    E._cil(m, (0.0, 25.0, zv), (0.0, 40.0, zv), 22.0, (0.85, 0.15, 0.10))
    tubo(m, (0.0, 30.0, zv - 60.0), (0.0, 30.0, 420.0 * s), 19.0, 16.0, COR_INOX, 16, True, True)
    tubo(m, (0.0, 30.0, 420.0 * s), (0.0, 120.0 * s, 380.0 * s), 19.0, 16.0, COR_INOX, 16, True, True)
    _bocal(c, "A1", "Água fria (válvula de descarga)", (0.0, 0.0, zv + 80.0), (0.0, 0.0, 1.0), "AF_PVC", "DE50", 40.0)
    _bocal(c, "E1", "Esgoto (saída da bacia)", (0.0, eixo, 0.0), (0.0, 0.0, -1.0), "ESG_PVC", "DN100", 60.0)


def _pia(c, lavatorio=False):
    """Pia de cozinha (bancada com cuba inox) ou lavatório de louça, com torneira, válvula e sifão de copo."""
    m, s = c.m, c.s
    h = (800.0 if lavatorio else 900.0)
    larg, prof = ((500.0, 420.0) if lavatorio else (1200.0, 600.0))
    larg, prof = larg * s, prof * s
    yc = prof / 2.0
    if lavatorio:
        E._box(m, (0.0, yc, h - 90.0), larg / 2, prof / 2, 90.0, COR_LOUCA)
        tubo(m, (0.0, yc + 20.0, h - 160.0), (0.0, yc + 20.0, h - 140.0), 60.0, 0.0, COR_LOUCA, 24, True, True)
        cuba_fundo = h - 160.0
    else:
        E._box(m, (0.0, yc, h - 15.0), larg / 2, prof / 2, 15.0, COR_BANCADA)            # bancada
        E._box(m, (0.0, yc + 20.0, h - 125.0), 250.0 * s, 200.0 * s, 95.0, COR_INOX)     # cuba
        cuba_fundo = h - 220.0
    # válvula (ralo) e sifão de copo até a parede
    E._cil(m, (0.0, yc + 20.0, cuba_fundo - 25.0), (0.0, yc + 20.0, cuba_fundo), 45.0, COR_INOX)
    zc = cuba_fundo - 230.0
    tubo(m, (0.0, yc + 20.0, cuba_fundo - 25.0), (0.0, yc + 20.0, zc + 120.0), 16.0, 13.0, COR_INOX, 16, True, True)
    E._cil(m, (0.0, yc + 20.0, zc), (0.0, yc + 20.0, zc + 130.0), 42.0, COR_PVC_ESG)        # copo
    zs = zc + 95.0
    tubo(m, (0.0, yc + 20.0, zs), (0.0, 40.0, zs), 20.0, 17.0, COR_PVC_ESG, 16, True, True)
    # torneira
    if lavatorio:
        E._cil(m, (0.0, 60.0, h), (0.0, 60.0, h + 120.0), 18.0, COR_INOX)
        tubo(m, (0.0, 60.0, h + 110.0), (0.0, 150.0, h + 110.0), 10.0, 0.0, COR_INOX, 12, True, True)
        za = h - 250.0
    else:
        E._cil(m, (0.0, 70.0 * s, h), (0.0, 70.0 * s, h + 300.0), 16.0, COR_INOX)
        tubo(m, (0.0, 70.0 * s, h + 300.0), (0.0, yc + 20.0, h + 300.0), 12.0, 0.0, COR_INOX, 12, True, True)
        tubo(m, (0.0, yc + 20.0, h + 300.0), (0.0, yc + 20.0, h + 200.0), 12.0, 0.0, COR_INOX, 12, True, True)
        za = h - 300.0
    # flexível da torneira até o ponto de água na parede
    tubo(m, (0.0, 70.0 * s, h), (0.0, 70.0 * s, za), 6.0, 0.0, COR_INOX, 8, True, True)
    tubo(m, (0.0, 70.0 * s, za), (0.0, 40.0, za), 6.0, 0.0, COR_INOX, 8, True, True)
    E._cil(m, (0.0, 20.0, za), (0.0, 40.0, za), 22.0, R.COR_AZUL)                              # joelho azul no ponto
    _bocal(c, "A1", "Água fria (torneira)", (0.0, 20.0, za), (0.0, -1.0, 0.0), "AF_PVC", "DE25", 20.0)
    _bocal(c, "E1", "Esgoto (saída do sifão)", (0.0, 40.0, zs), (0.0, -1.0, 0.0), "ESG_PVC",
           "DN40" if lavatorio else "DN50", 40.0)


def _caixa(c, tipo):
    """Caixa de esgoto enterrada: topo no piso (z = 0), corpo para baixo. D = lado interno, L = profundidade."""
    m = c.m
    if tipo == "SIFONADA":
        lado, prof, e = 150.0, 185.0, 3.0
        cor = COR_PVC_ESG
    else:
        lado, prof, e = float(c.eq["D"]), float(c.eq["L"]), 80.0
        cor = COR_CONCRETO
    a = lado / 2.0 + e
    E._box(m, (0.0, 0.0, -prof - e / 2.0), a, a, e / 2.0, cor)                                # fundo
    for sx, sy, hx, hy in ((1, 0, e / 2, a), (-1, 0, e / 2, a), (0, 1, a, e / 2), (0, -1, a, e / 2)):
        E._box(m, (sx * (lado / 2 + e / 2), sy * (lado / 2 + e / 2), -prof / 2.0), hx, hy, prof / 2.0, cor)
    tampa = (0.75, 0.75, 0.74) if tipo == "SIFONADA" else COR_TAMPA
    E._box(m, (0.0, 0.0, -10.0), a, a, 10.0, tampa)                                            # tampa / grelha
    if tipo == "SIFONADA":
        for k in range(-3, 4):
            E._box(m, (k * 18.0, 0.0, 1.0), 4.0, lado / 2 - 10, 1.0, (0.55, 0.55, 0.55))
        for nome, d in (("E1", (-1, 0)), ("E2", (0, -1)), ("E3", (0, 1))):
            _bocal(c, nome, "Entrada (ramal de descarga)", (d[0] * a, d[1] * a, -prof + 90.0), (d[0], d[1], 0.0),
                   "ESG_PVC", "DN40", 30.0)
        _bocal(c, "S1", "Saída (ramal de esgoto)", (a, 0.0, -prof + 50.0), (1.0, 0.0, 0.0), "ESG_PVC", "DN50", 30.0)
        return
    if tipo == "GORDURA":                                    # septo: a saída sai por baixo da lâmina de gordura
        E._box(m, (lado / 4.0, 0.0, -prof * 0.45), 15.0, lado / 2.0, prof * 0.35, cor)
        E._cil(m, (0.0, 0.0, 0.0), (0.0, 0.0, 30.0), 120.0, COR_TAMPA)                         # tampa de inspeção
    z_ent, z_sai = -prof + 0.70 * prof, -prof + 0.60 * prof
    if tipo == "INSPECAO":
        z_ent, z_sai = -prof + 160.0, -prof + 110.0
        _bocal(c, "E2", "Entrada lateral", (0.0, -a, z_ent), (0.0, -1.0, 0.0), "ESG_PVC", "DN100", 40.0)
    _bocal(c, "E1", "Entrada", (-a, 0.0, z_ent), (-1.0, 0.0, 0.0), "ESG_PVC", c.eq.get("dn_res_e") or "DN100", 40.0)
    _bocal(c, "S1", "Saída", (a, 0.0, z_sai), (1.0, 0.0, 0.0), "ESG_PVC", "DN100", 40.0)


_G1, _G2 = R.GRUPOS_EQUIP_RES
NOVOS = {
    "BACIA": (dict(nome="Bacia sanitária com válvula de descarga", pref="BS", grupo=_G1,
                   descricao="Bacia convencional com válvula de descarga na parede e saída de esgoto DN 100 no piso.",
                   norma="ABNT NBR 15097 · NBR 15491 (válvula) · NBR 8160", nr13="Não",
                   aplicacao="Banheiros e lavabos", editaveis=("escala",), escala=1.0,
                   bocais="A1 água fria DE 50 (válvula) · E1 esgoto DN 100 (piso, eixo a 30 cm da parede)"),
              _bacia, "IfcSanitaryTerminal"),
    "PIA": (dict(nome="Pia de cozinha com torneira, válvula e sifão", pref="PIA", grupo=_G1,
                 descricao="Bancada 1,20 m com cuba inox, torneira de mesa, válvula, sifão de copo e ponto de água.",
                 norma="ABNT NBR 13713 (torneira) · NBR 8160 (DN 50)", nr13="Não", aplicacao="Cozinhas",
                 editaveis=("escala",), escala=1.0, bocais="A1 água fria DE 25 (parede) · E1 esgoto DN 50 (parede)"),
            lambda c: _pia(c, False), "IfcSanitaryTerminal"),
    "LAVATORIO": (dict(nome="Lavatório com torneira, válvula e sifão", pref="LV", grupo=_G1,
                       descricao="Lavatório de louça com torneira de mesa, válvula, sifão de copo e ponto de água.",
                       norma="ABNT NBR 15097 · NBR 8160 (DN 40)", nr13="Não", aplicacao="Banheiros e lavabos",
                       editaveis=("escala",), escala=1.0, bocais="A1 água fria DE 25 · E1 esgoto DN 40"),
                  lambda c: _pia(c, True), "IfcSanitaryTerminal"),
    "CX_GORDURA": (dict(nome="Caixa de gordura", pref="CG", grupo=_G2,
                        descricao="Caixa de gordura com septo (NBR 8160): retém a gordura da pia antes do coletor.",
                        norma="ABNT NBR 8160 (CG simples Ø 0,40 m; dupla Ø 0,60 m)", nr13="Não",
                        aplicacao="Esgoto de cozinha", editaveis=("D", "L"), D=600.0, L=600.0,
                        bocais="E1 entrada DN 100 · S1 saída DN 100 (abaixo da entrada)"),
                   lambda c: _caixa(c, "GORDURA"), "IfcDistributionChamberElement"),
    "CX_INSPECAO": (dict(nome="Caixa de inspeção / passagem", pref="CI", grupo=_G2,
                         descricao="Caixa de alvenaria/concreto com tampa (mín. 0,60 × 0,60 m pela NBR 8160).",
                         norma="ABNT NBR 8160", nr13="Não", aplicacao="Mudança de direção e junção do esgoto enterrado",
                         editaveis=("D", "L"), D=600.0, L=600.0,
                         bocais="E1 entrada · E2 entrada lateral · S1 saída (DN 100)"),
                    lambda c: _caixa(c, "INSPECAO"), "IfcDistributionChamberElement"),
    "CX_SIFONADA": (dict(nome="Caixa sifonada com grelha", pref="CS", grupo=_G2,
                         descricao="Caixa sifonada 150 × 150 mm com grelha: recebe lavatório, chuveiro e ralo.",
                         norma="ABNT NBR 8160", nr13="Não", aplicacao="Banheiros e áreas de serviço",
                         editaveis=(), bocais="E1, E2, E3 entradas DN 40 · S1 saída DN 50"),
                    lambda c: _caixa(c, "SIFONADA"), "IfcDistributionChamberElement"),
}
for _k, (_cat, _fn, _ifc) in NOVOS.items():
    _cat["residencial"] = True
    E.EQUIPAMENTOS[_k] = _cat
    E._CONSTRUTORES[_k] = _fn
    E.IFC[_k] = _ifc
    E.DN_PROC_PADRAO[_k] = "4"
for _g in R.GRUPOS_EQUIP_RES:
    if _g not in E.GRUPOS_EQUIP:
        E.GRUPOS_EQUIP.append(_g)


def residencial(tipo):
    return bool(E.EQUIPAMENTOS.get(tipo, {}).get("residencial"))
