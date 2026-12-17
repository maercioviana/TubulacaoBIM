# SPDX-License-Identifier: GPL-3.0-or-later
"""Linha residencial: modalidade do programa, peças (luvas, uniões, registros, terminais) e o que cada modo mostra.

Água fria e quente seguem a NBR 5626 (PVC soldável marrom NBR 5648, conexões azuis com bucha de latão, PVC roscável
branco, CPVC NBR 15884, PP-R NBR 15813, cobre NBR 13206); esgoto e ventilação seguem a NBR 8160 (PVC NBR 5688, DN 40 a
200). Medidas de conexões são de REFERÊNCIA (catálogos de fabricantes): confira antes de comprar.

As peças em linha entram em ``tabelas.VALVULAS`` e passam pelo mesmo caminho das válvulas (inserir peça, editor, lista
de materiais, tags). Os terminais de ponta (joelho com bucha, adaptador de caixa d'água, terminal de ventilação) entram
em ``tabelas.TERMINAIS`` e vão no campo ``fim`` da linha, como o tampão. Python puro, sem Qt.
"""
from __future__ import annotations

from . import tabelas as T

# ------------------------------------------------------------------ modalidade
ATUAL = "industrial"
NOMES = {"industrial": "Industrial", "residencial": "Residencial"}

SERV_RES = ["AF_PVC", "AF_ROSCA", "AQ_CPVC", "AGUA_QUENTE", "AQ_COBRE", "ESG_PVC", "VENTILACAO", "PLUVIAL", "GAS_GLP"]
SPEC_RES = ["PVC_5648", "PVC_ROSCA", "CPVC_15884", "PPR_15813", "COBRE_13206", "PVC_5688"]
_SO_RES_SERV = {"AF_PVC", "AF_ROSCA", "AQ_CPVC", "AQ_COBRE", "ESG_PVC", "VENTILACAO"}
_SO_RES_SPEC = {"PVC_ROSCA"}
PADRAO = {"industrial": "INCENDIO", "residencial": "AF_PVC"}


def residencial():
    return ATUAL == "residencial"


def definir(modo):
    global ATUAL
    ATUAL = "residencial" if modo == "residencial" else "industrial"


def servicos():
    """Chaves de serviço oferecidas na modalidade atual (ordem de exibição)."""
    if residencial():
        return [k for k in SERV_RES if k in T.SERVICOS]
    return [k for k in T.SERVICOS if k not in _SO_RES_SERV]


def especs():
    if residencial():
        return [k for k in SPEC_RES if k in T.ESPECS]
    return [k for k in T.ESPECS if k not in _SO_RES_SPEC]


# ------------------------------------------------------------------ medidas de referência
COR_AZUL = (0.16, 0.36, 0.80)
COR_LATAO = (0.82, 0.64, 0.26)
COR_CROMO = (0.80, 0.82, 0.86)
COR_BORRACHA = (0.10, 0.10, 0.10)
COR_VIDRO = (0.72, 0.86, 0.93)


def estilo(l):
    """sold / rosca / termo / esg, ou '' se a especificação da linha não é residencial."""
    return T.ESPECS.get(l.get("spec"), {}).get("res", "")


def bolsa(de):
    """Profundidade da bolsa (mm): ~16 mm em DE 20, ~31 em DE 50, ~61 em DE 110 (PVC soldável)."""
    return 0.5 * de + 6.0


def parede(de):
    """Espessura da parede da conexão sobre o tubo (mm)."""
    return 0.08 * de + 1.6


# (nome, comprimento ao longo do tubo em função do DE, linhas em que aparece: agua / esgoto / ambas)
PECAS = {
    "R_LUVA": ("Luva soldável / simples", lambda de: 2 * bolsa(de) + 3.0, "ambas"),
    "R_UNIAO": ("União soldável", lambda de: 2 * bolsa(de) + 0.6 * de + 10.0, "agua"),
    "R_LUVA_LR": ("Luva soldável e com rosca (azul, bucha de latão)", lambda de: 2 * bolsa(de) + 5.0, "agua"),
    "R_ADAPT": ("Adaptador solda-rosca (curto, bolsa e rosca)", lambda de: 2 * bolsa(de), "agua"),
    "R_REG_GAVETA": ("Registro de gaveta (com 2 adaptadores)", lambda de: 2.2 * de + 2 * bolsa(de) + 30.0, "agua"),
    "R_REG_PRESSAO": ("Registro de pressão (com 2 adaptadores)", lambda de: 2.2 * de + 2 * bolsa(de) + 30.0, "agua"),
    "R_REG_ESFERA": ("Registro de esfera soldável (PVC)", lambda de: 2.0 * de + 2 * bolsa(de) + 10.0, "agua"),
    "R_RETENCAO": ("Válvula de retenção (portinhola)", lambda de: 3.0 * de + 2 * bolsa(de) + 20.0, "agua"),
    "R_HIDROMETRO": ("Hidrômetro (com tubetes)", lambda de: max(165.0, 4.0 * de) + 2 * bolsa(de), "agua"),
    "R_LUVA_CORRER": ("Luva de correr (esgoto)", lambda de: 2.6 * bolsa(de) + 10.0, "esgoto"),
}
# terminais: vão na ponta final da linha (campo «fim»), como o tampão
TERMINAIS = {
    "R_JOELHO_LR": ("Joelho 90° solda-rosca (azul / transição) — ponto de consumo", lambda de: bolsa(de) + 0.7 * de + 4.0,
                    "agua"),
    "R_ADAPT_CAIXA": ("Adaptador com flange para caixa d'água", lambda de: bolsa(de) + 0.5 * de + 8.0, "agua"),
    "R_TERM_VENT": ("Terminal de ventilação (chapéu)", lambda de: 1.2 * de + 20.0, "esgoto"),
}
COM_SENTIDO = ("R_RETENCAO", "R_HIDROMETRO")
PREFIXOS = {"R_REG_GAVETA": "RG", "R_REG_PRESSAO": "RP", "R_REG_ESFERA": "RE", "R_RETENCAO": "VR",
            "R_HIDROMETRO": "HD", "R_UNIAO": "UN"}


def _registrar():
    for k, (nome, f, _u) in PECAS.items():
        T.VALVULAS[k] = nome
        T.FTF_RES[k] = f
    for k, (nome, f, _u) in TERMINAIS.items():
        T.TERMINAIS[k] = nome
        T.FTF_RES[k] = f
    T.COM_SENTIDO = tuple(dict.fromkeys(tuple(T.COM_SENTIDO) + COM_SENTIDO))
    T.PREFIXO_TAG.update(PREFIXOS)


_registrar()


def comprimento_terminal(k, de):
    return float(TERMINAIS[k][1](de))


# ------------------------------------------------------------------ nomes comerciais (lista de materiais)
def _rotulo(l, d):
    st = estilo(l)
    if st == "rosca" and d.get("nps"):
        return '%s"' % d["nps"].replace("-", " ")
    if st == "esg":
        return "DN %d" % d["dn"]
    return "DE %g" % d["od"]


def _ligacao(l):
    return {"sold": "SOLDÁVEL", "rosca": "ROSCÁVEL", "termo": "TERMOFUSÃO", "esg": "ESGOTO"}.get(estilo(l), "")


def descricao(l, e):
    """Nome comercial do componente na linha residencial, ou None (usa o nome industrial)."""
    st = estilo(l)
    if not st:
        return None
    k, d = e["kind"], e["d"]
    lig, dn = _ligacao(l), _rotulo(l, d)
    mat = T.ESPECS[l["spec"]]["material"]
    if k == "PIPE":
        return "TUBO %s %s %s, e=%.2f mm" % (mat, lig, dn, d["wt"])
    if k == "ELBOW":
        joelho = not l.get("raio")
        nome = "JOELHO" if joelho else ("CURVA LONGA" if float(l.get("raio") or 0) >= 1.5 else "CURVA CURTA")
        if T.ESPECS[l["spec"]]["familia"] == "cobre":
            nome = "COTOVELO" if joelho else "CURVA"
        return "%s %d° %s %s" % (nome, e["angle"], lig, dn)
    if k == "TEE":
        from . import modelo as M
        ang = M.math.degrees(M.math.acos(max(-1.0, min(1.0, abs(M.dot(M.unit(M.sub(e["branch_pt"], e["centro"])),
                                                                     M.unit(M.sub(e["b"], e["a"]))))))))
        red = e["d"]["row"] != e["d2"]["row"]
        if st == "esg" and ang < 60:
            nome = "JUNÇÃO SIMPLES %d°" % round(90 - ang if ang > 45 else 45)
        else:
            nome = "TÊ %s" % ("DE REDUÇÃO" if red else "")
        return "%s %s %s%s" % (nome.strip(), lig, dn, (" x " + _rotulo(l, e["d2"])) if red else "")
    if k == "REDUCER":
        if st == "esg":
            return "REDUÇÃO EXCÊNTRICA ESGOTO %s x %s" % (dn, _rotulo(l, e["d2"]))
        return "BUCHA DE REDUÇÃO %s %s x %s" % (lig, dn, _rotulo(l, e["d2"]))
    if k == "CAP":
        return "%s %s %s" % ("PLUGUE" if st == "rosca" else "CAP", lig, dn)
    if k == "VALVE" and (e["sub"] in PECAS or e["sub"] in TERMINAIS):
        nome = (PECAS.get(e["sub"]) or TERMINAIS[e["sub"]])[0]
        if e["sub"] == "R_JOELHO_LR" and l.get("spec") in ("CPVC_15884", "PPR_15813", "COBRE_13206"):
            nome = "Joelho 90° de transição com rosca metálica — ponto de consumo"
        elif e["sub"] == "R_JOELHO_LR":
            nome = "Joelho 90° soldável com bucha de latão (azul) — ponto de consumo"
        elif e["sub"] == "R_LUVA" and st == "esg":
            nome = "Luva simples (esgoto)"
        return "%s %s" % (nome.upper(), dn)
    return None


# ------------------------------------------------------------------ geometria das peças e terminais
def _anel(m, p0, p1, ro, ri, cor, seg):
    from . import modelo as M
    M.tubo(m, p0, p1, ro, ri, cor, seg, True, True)


def desenhar(m, l, e, ax, ro):
    """Corpo da peça residencial ``e`` (elemento VALVE com sub R_…). -> True se desenhou."""
    from . import modelo as M
    k = e["sub"]
    if k not in PECAS and k not in TERMINAIS:
        return False
    a, b, c = e["a"], e["b"], e["c"]
    de = e["d"]["od"]
    seg = M._seg_para(de)
    cor = M._escurece(tuple(T.SERVICOS.get(l.get("servico"), T.SERVICOS["GENERICO"])["cor"]), 0.9)
    rf, B = ro + parede(de), bolsa(de)
    up = M.up_vec(ax, float(e.get("giro", 0.0) or 0.0))
    fluxo = e.get("fluxo") or ax
    if e.get("inv"):
        fluxo = M.mul(fluxo, -1.0)
    pa, pb = M.add(a, M.mul(ax, B)), M.sub(b, M.mul(ax, B))       # fim das bolsas
    if k == "R_LUVA":
        _anel(m, a, b, rf, ro, cor, seg)
    elif k == "R_LUVA_CORRER":
        _anel(m, a, b, rf, ro, cor, seg)
        for p in (a, b):
            q = M.add(p, M.mul(ax, 4.0 if p is a else -4.0))
            _anel(m, p, q, rf * 1.05, ro, COR_BORRACHA, seg)
    elif k == "R_UNIAO":
        _anel(m, a, b, rf, ro, cor, seg)
        h = 0.18 * de + 4.0
        _anel(m, M.sub(c, M.mul(ax, h)), M.add(c, M.mul(ax, h)), rf * 1.35, ro, M._escurece(cor, 0.85), 6)
    elif k == "R_LUVA_LR":
        _anel(m, a, b, rf, ro, COR_AZUL, seg)
        _anel(m, c, M.sub(b, M.mul(ax, 2.0)), rf * 0.97, ro * 0.98, COR_LATAO, seg)
    elif k == "R_ADAPT":
        _anel(m, a, c, rf, ro, cor, seg)
        n, passo = 5, M.vlen(M.sub(b, c)) / 5
        for i in range(n):                                  # filetes da rosca
            p0 = M.add(c, M.mul(ax, i * passo))
            p1 = M.add(p0, M.mul(ax, passo * 0.6))
            _anel(m, p0, p1, ro + parede(de) * 0.55, ro * 0.85, cor, seg)
    elif k in ("R_REG_GAVETA", "R_REG_PRESSAO", "R_REG_ESFERA", "R_RETENCAO"):
        metal = k != "R_REG_ESFERA"
        corpo = COR_LATAO if metal else cor
        _anel(m, a, pa, rf, ro, cor, seg)                    # adaptadores soldáveis
        _anel(m, pb, b, rf, ro, cor, seg)
        rb = rf * (1.45 if k == "R_REG_ESFERA" else 1.3)
        M.tubo(m, pa, pb, rb, 0.0, corpo, 6 if metal else seg, True, True)
        if k == "R_REG_GAVETA":
            topo = M.add(c, M.mul(up, rb + 1.1 * de))
            M.tubo(m, c, topo, 0.38 * rb, 0.0, corpo, 12, False, True)
            M._volante(m, topo, up, ax, max(0.9 * de, 28.0), COR_CROMO)
        elif k == "R_REG_PRESSAO":
            topo = M.add(c, M.mul(up, rb + 0.8 * de))
            M.tubo(m, c, topo, 0.45 * rb, 0.0, corpo, 12, False, True)
            lado = M.cross(ax, up)
            braco = max(0.9 * de, 30.0)
            for v in (ax, lado):                              # cruzeta
                M.tubo(m, M.sub(topo, M.mul(v, braco)), M.add(topo, M.mul(v, braco)), max(0.08 * de, 3.0), 0.0,
                       COR_CROMO, 8, True, True)
        elif k == "R_REG_ESFERA":
            topo = M.add(c, M.mul(up, rb * 1.15))
            M.tubo(m, c, topo, rb * 0.25, 0.0, cor, 10, False, True)
            M._alavanca(m, topo, ax, up, rb, (0.85, 0.15, 0.10))
        else:
            M.tubo(m, c, M.add(c, M.mul(up, rb * 1.1)), rb * 0.6, 0.0, corpo, 6, False, True)
    elif k == "R_HIDROMETRO":
        _anel(m, a, pa, rf, ro, COR_LATAO, seg)
        _anel(m, pb, b, rf, ro, COR_LATAO, seg)
        lado = M.cross(ax, up)
        L = M.vlen(M.sub(pb, pa))
        M.caixa(m, c, ax, lado, up, L / 2.0, max(rf * 1.6, 38.0), max(rf * 1.4, 34.0), COR_AZUL)
        mostr = M.add(c, M.mul(up, max(rf * 1.4, 34.0)))
        M.tubo(m, mostr, M.add(mostr, M.mul(up, 12.0)), max(rf * 1.4, 34.0), 0.0, COR_VIDRO, 24, True, True)
    elif k == "R_JOELHO_LR":                                  # ponta: bolsa sobre o tubo, saída para «up» com bucha
        _anel(m, a, M.add(a, M.mul(ax, B)), rf, ro, COR_AZUL, seg)
        M.tubo(m, M.add(a, M.mul(ax, B)), b, rf, 0.0, COR_AZUL, seg, False, True)
        centro = M.sub(b, M.mul(ax, rf))
        saida = M.add(centro, M.mul(up, B + rf))
        _anel(m, centro, saida, rf, ro * 0.8, COR_AZUL, seg)
        _anel(m, M.sub(saida, M.mul(up, 0.6 * B)), saida, rf * 0.9, ro * 0.75, COR_LATAO, seg)
    elif k == "R_ADAPT_CAIXA":
        t = 0.25 * de + 4.0
        _anel(m, a, M.sub(b, M.mul(ax, 2 * t)), rf, ro, cor, seg)
        _anel(m, M.sub(b, M.mul(ax, 2 * t)), M.sub(b, M.mul(ax, t)), rf * 2.1, ro, cor, 24)   # flange (parede da caixa)
        _anel(m, M.sub(b, M.mul(ax, t)), b, rf * 1.7, ro, M._escurece(cor, 0.8), 6)           # porca
    elif k == "R_TERM_VENT":
        p = M.add(a, M.mul(ax, 0.55 * M.vlen(M.sub(b, a))))
        _anel(m, a, p, rf, ro, cor, seg)
        u, v = M.base(ax)
        M.casca(m, [p, b], [u, u], [v, v], [rf * 1.8, 0.0], [0.0, 0.0], cor, seg, tampa0=True)
    if k in COM_SENTIDO:
        lado = M.cross(ax, up)
        r = max(rf * 1.5, 30.0)
        M._seta(m, M.add(c, M.add(M.mul(lado, r * 1.1), M.mul(fluxo, -r * 0.45))), fluxo, up, r * 0.22, r * 0.9)
    return True


def bolsas(m, l, e, cor):
    """Bolsas (pontas da conexão sobre o tubo) de joelhos e tês da linha residencial."""
    from . import modelo as M
    d = e["d"]
    ro = d["od"] / 2.0
    rf, B = ro + parede(d["od"]), bolsa(d["od"]) * (0.7 if estilo(l) == "rosca" else 1.0)
    seg = M._seg_para(d["od"])
    k = e["kind"]
    if k == "ELBOW":
        pontas = [(e["a"], M.mul(e["d0"], -1.0), d), (e["b"], e["d1"], d)]
    elif k == "TEE":
        ax = M.unit(M.sub(e["b"], e["a"]))
        pontas = [(e["a"], M.mul(ax, -1.0), d), (e["b"], ax, d),
                  (e["branch_pt"], M.unit(M.sub(e["branch_pt"], e["centro"])), e["d2"])]
    else:
        return
    for p, dirr, dd in pontas:
        r0 = dd["od"] / 2.0
        r1 = r0 + parede(dd["od"])
        b_ = bolsa(dd["od"]) * (0.7 if estilo(l) == "rosca" else 1.0) if dd is not d else B
        _anel(m, p, M.add(p, M.mul(dirr, b_)), r1 if dd is not d else rf, r0, cor, seg)


# ------------------------------------------------------------------ o que cada modo mostra
COMPONENTES = [
    ("JOELHO90", "Joelho 90°", "Tubos e conexões", "Sai sozinho em cada canto de 90° do traçado (raio «padrão»)."),
    ("JOELHO45", "Joelho 45°", "Tubos e conexões", "Sai sozinho em cada canto de 45° do traçado (raio «padrão»)."),
    ("R_LUVA", "Luva", "Conexões em linha", "Une dois tubos de mesmo diâmetro (soldável; no esgoto, luva simples)."),
    ("R_UNIAO", "União", "Conexões em linha", "Permite desmontar o trecho sem cortar o tubo."),
    ("R_LUVA_LR", "Luva azul\nc/ bucha", "Conexões azuis e solda-rosca", "Luva soldável e com rosca, bucha de latão."),
    ("R_ADAPT", "Adaptador\nsolda-rosca", "Conexões azuis e solda-rosca",
     "Adaptador curto com bolsa e rosca: liga o tubo soldável a registros e peças roscáveis."),
    ("R_JOELHO_LR", "Joelho azul\nponto consumo", "Conexões azuis e solda-rosca",
     "Joelho 90° soldável com bucha de latão (água fria) ou de transição (água quente) na PONTA da linha."),
    ("R_ADAPT_CAIXA", "Adaptador\ncaixa d'água", "Conexões azuis e solda-rosca",
     "Adaptador soldável com flange livre para caixa d'água, na PONTA da linha."),
    ("R_REG_GAVETA", "Registro\nde gaveta", "Registros e válvulas", "Bloqueio do ramal (NBR 5626); com adaptadores."),
    ("R_REG_PRESSAO", "Registro\nde pressão", "Registros e válvulas", "Regula a vazão do chuveiro/ducha."),
    ("R_REG_ESFERA", "Registro\nde esfera", "Registros e válvulas", "Esfera soldável em PVC, ¼ de volta."),
    ("R_RETENCAO", "Válvula de\nretenção", "Registros e válvulas", "Impede o retorno; seta = sentido do fluxo."),
    ("R_HIDROMETRO", "Hidrômetro", "Registros e válvulas", "Medidor da concessionária com tubetes; seta de fluxo."),
    ("R_LUVA_CORRER", "Luva de\ncorrer", "Esgoto", "Luva de correr do esgoto (reparo e dilatação)."),
    ("R_TERM_VENT", "Terminal de\nventilação", "Esgoto", "Chapéu na PONTA da coluna de ventilação (NBR 8160)."),
]

# Inserir peça (residencial): conexões especiais e, por último, os terminais e caixas (equipamentos com bocais)
GRUPOS = [
    ("Conexões em linha", ["R_LUVA", "R_UNIAO", "REDCONC", "TEE", "TEEREDUCAO", "CAP"]),
    ("Conexões azuis e solda-rosca", ["R_LUVA_LR", "R_ADAPT", "R_JOELHO_LR", "R_ADAPT_CAIXA"]),
    ("Registros e válvulas", ["R_REG_GAVETA", "R_REG_PRESSAO", "R_REG_ESFERA", "R_RETENCAO", "R_HIDROMETRO"]),
    ("Esgoto", ["R_LUVA_CORRER", "R_TERM_VENT", "REDEXC"]),
    ("Suportes", ["SUP_CLAMP", "SUP_HANGER"]),
]
# grupos de equipamentos que aparecem em cada modo
GRUPOS_EQUIP_RES = ["Louças e metais (terminais)", "Caixas de esgoto"]

# aba Visual / biblioteca (residencial): tubos e conexões do traçado + as peças acima
VISUAL = ["PIPE", "JOELHO90", "JOELHO45", "CURVA90SR", "CURVA90LR", "CURVA45", "TEE", "TEEREDUCAO", "REDCONC", "REDEXC", "CAP"] + \
    [c[0] for c in COMPONENTES if c[0] not in ("JOELHO90", "JOELHO45")] + ["SUP_CLAMP", "SUP_HANGER"]


MEUS = "Minha biblioteca"            # = meus.GRUPO: os itens do usuário aparecem nas duas modalidades


def grupos_pecas(industriais):
    """Grupos do «Inserir peça» da modalidade atual (``industriais`` = paleta.GRUPOS, com a biblioteca do usuário)."""
    if not residencial():
        return industriais
    return GRUPOS + [g for g in industriais if g[0] == MEUS]


def grupos_equip(todos):
    """Grupos de equipamentos da modalidade atual, na ordem de ``todos`` (equip.GRUPOS_EQUIP)."""
    return [g for g in todos if g == MEUS or (g in GRUPOS_EQUIP_RES) == residencial()]


def componentes_visuais(componentes):
    """ids da aba Visual na modalidade atual (``componentes`` = visual.COMPONENTES, com os do usuário)."""
    if not residencial():
        return [c[0] for c in componentes]
    return VISUAL + [c[0] for c in componentes if c[2] == MEUS]
