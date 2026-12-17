# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt do sentido do fluxo: python -X utf8 -m tubulacao_industrial.teste_sentido  (a partir de plugins)."""
from . import calc_eng as CE
from . import encaixe as EN
from . import equip as EQ
from . import fluxograma as FX
from . import juncoes as J
from . import listas as LS
from . import modelo as M
from . import nivelar as N
from . import pcf as PCF
from . import rede as R
from .teste_rede import L, tanque

RETO = [(0, 0, 500), (20000, 0, 500)]


def valv(tipo, pos, tag, **kw):
    return dict(dict(tipo=tipo, seg=0, pos=float(pos), fim="FL", tag=tag, giro=0.0), **kw)


def el(l, tag):
    return next(e for e in M.analisar(l)["elementos"] if e["kind"] == "VALVE" and e.get("tag") == tag)


def textos(l, trecho):
    return [x[3] for x in M.verificar([(1, l)]) if trecho in x[3]]


# 1) padrão e setas: a peça acompanha a linha; o ``inv`` da peça continua relativo
assert M.nova_linha()["fluxo_inv"] is False
a = L("A", RETO, [valv("CHECK", 10000, "NRV")])
b = L("A", RETO, [valv("CHECK", 10000, "NRV")], fluxo_inv=True)
assert el(a, "NRV")["fluxo"] == (1.0, 0.0, 0.0) and el(b, "NRV")["fluxo"] == (-1.0, 0.0, 0.0)
assert el(L("A", RETO, [valv("CHECK", 10000, "NRV", inv=True)], fluxo_inv=True), "NRV")["inv"] is True
antigo = {k: v for k, v in a.items() if k != "fluxo_inv"}
assert M.preencher(antigo)["fluxo_inv"] is False

# 2) retenção em vertical: avisa só quando o fluxo desce
sobe = [(0, 0, 500), (0, 0, 8000)]
assert not textos(L("V", sobe, [valv("CHECK", 3000, "NRV")]), "descendente")
assert textos(L("V", sobe, [valv("CHECK", 3000, "NRV")], fluxo_inv=True), "descendente")
assert not textos(L("V", sobe, [valv("CHECK", 3000, "NRV", inv=True)], fluxo_inv=True), "descendente")

# 3) trecho reto: 20 D a montante / 5 D a jusante do vortex, com uma válvula 8 D antes no desenho
its = [valv("GATE", 5000, "HV"), valv("VORTEX", 6300, "FT")]
assert textos(L("R", RETO, its), "a montante")
assert not textos(L("R", RETO, its, fluxo_inv=True), "a montante")
assert not textos(L("R", RETO, its, fluxo_inv=True), "a jusante")

# 4) declividade segue o fluxo; a correção mantém o ponto final do desenho do lado certo
g = M.nova_linha("ESGOTO", "ES-1")
g["pontos"] = [[0.0, 0.0, 1000.0], [10000.0, 0.0, 700.0]]
assert not textos(g, "Declividade")
g["fluxo_inv"] = True
achado = [x for x in J.verificar([(1, g)]) if "Declividade" in x[3]]
assert achado and "CONTRA" in achado[0][3], achado
h = J.aplicar(g, achado[0][4])
assert h["pontos"][0] == [0.0, 0.0, 1000.0] and h["pontos"][1][2] > 1000.0, h["pontos"]
assert not [x for x in J.verificar([(1, h)]) if "Declividade" in x[3]]

# 5) simulação: a retenção passa o fluxo no sentido novo
cfg = R.cfg_padrao()
eqs = [tanque("A", 0), tanque("B", 20000)]
cfg["tanques"] = {"A": dict(nivel=2.0, bar=0.0), "B": dict(nivel=12.0, bar=0.0)}
ck = [valv("CHECK", 10000, "NRV")]
assert abs(R.simular([L("T1", RETO, ck)], eqs, cfg)[1]["trechos"][0]["q"]) < 1e-6
rede, r = R.simular([L("T1", RETO, ck, fluxo_inv=True)], eqs, cfg)
assert r["trechos"][0]["q"] > 10, r["trechos"][0]
assert rede.trechos[0]["pts"][0][0] > rede.trechos[0]["pts"][-1][0]
fi = [valv("VORTEX", 5000, "FT")]
inst = R.montar([L("T1", RETO, fi, fluxo_inv=True)], eqs, cfg).instrumentos[0]
assert abs(inst[3] - 0.75) < 1e-6 and abs(inst[4][0] - 5000) < 1.0, inst

# 6) fluxograma: origem, destino e ordem das peças
eqs2 = [dict(tanque("A", 0), x=0, y=0), dict(tanque("B", 20000), x=20000, y=0)]
its = [valv("GATE", 4000, "HV-1"), valv("GATE", 12000, "HV-2")]
for inv, de, ordem in ((False, "A", ["HV-1", "HV-2"]), (True, "B", ["HV-2", "HV-1"])):
    G = FX.construir_grafo([(1, L("T1", RETO, its, fluxo_inv=inv))], [(i, e) for i, e in enumerate(eqs2)], {})
    ar = G.arestas[0]
    assert G.nos[ar["u"]]["tag"] == de and [i["tag"] for i in ar["itens"]] == ordem and ar["primeira"], (inv, ar)

# 7) cálculo (desnível), listas (Início/Fim) e PCF (pontas da válvula)
rampa = [(0, 0, 500), (0, 0, 8000)]
for inv, dz in ((False, 7.5), (True, -7.5)):
    l = L("C", rampa, [valv("CHECK", 3000, "NRV")], fluxo_inv=inv)
    assert abs(CE.parametros(l, M.analisar(l))[0]["dz"] - dz) < 1e-6
    v = next(i for i in PCF._itens(l, M.analisar(l)) if i["tipo"] == "VALVE")
    assert (v["p2"][2] > v["p1"][2]) is (not inv)
    linha = LS.gerar([l], [dict(tanque("A", 0), tag="A")])["Linhas"][1][0]
    assert ("BOCAL" in linha[-1]) is inv and ("BOCAL" in linha[-2]) is (not inv), linha

# 8) escrever a linha ao contrário não muda o fluxo físico; origem do fluxograma
o = L("I", RETO, [valv("CHECK", 3000, "NRV", giro=30.0)])
i = N._inverter(o)
assert i["fluxo_inv"] is True and el(i, "NRV")["fluxo"] == el(o, "NRV")["fluxo"] and i["itens"][0]["giro"] == 330.0
v2 = N._inverter(i)
assert v2["pontos"] == o["pontos"] and v2["fluxo_inv"] is False and v2["itens"][0]["giro"] == 30.0
G = FX.construir_grafo([(1, L("T1", RETO, fluxo_inv=True))], [], {})
assert {G.nos[G.arestas[0][k]]["linhas"][0][1] for k in "u"} == {"ini"}
assert G.nos[G.arestas[0]["u"]]["pos"][0] == 20000

# 9) equipamento em série numa linha invertida: igual à mesma linha desenhada no sentido do fluxo
bomba = EQ.defaults("BOMBA_CENT", "P-1")
ida = L("S", [(20000, 0, 800), (0, 0, 800)])
volta = L("S", [(0, 0, 800), (20000, 0, 800)], fluxo_inv=True)
mouse = (10000.0, 0.0, 800.0)
c1 = EN.candidatos_trecho(bomba, mouse, [(1, ida)], [])
c2 = EN.candidatos_trecho(bomba, mouse, [(1, volta)], [])
assert c1 and [(c["i"], c["j"], round(c["x"]), round(c["yaw"])) for c in c1] == \
    [(c["i"], c["j"], round(c["x"]), round(c["yaw"])) for c in c2]
g2, c = 1, c2[0]
enc = EN.resolver_trecho(bomba, c, mouse, [])
up, dn, _perdidos = EN.dividir(enc)
assert not up["fluxo_inv"] and not dn["fluxo_inv"] and up["pontos"][0][0] == 20000 and dn["pontos"][-1][0] <= 0.0
print("sentido OK")
