# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_juncoes  (a partir da pasta plugins)."""
from . import juncoes as J
from . import modelo as M


def L(tag, servico, spec, dn, pts, **kw):
    l = M.nova_linha(servico, tag)
    l.update(spec=spec, dn=dn, pontos=[list(map(float, p)) for p in pts], itens=[], ramais=[], **kw)
    return M.preencher(l)


def achar(res, trecho):
    r = [x for x in res if trecho in x[3]]
    assert r, (trecho, [x[3] for x in res])
    return r[0]


a = L("A", "GENERICO", "ACO_B3610", "4", [(0, 0, 1000), (4000, 0, 1000)], flange="ASME 150", serie="STD")
b = L("B", "GENERICO", "INOX_B3619", "2", [(4000, 0, 1000), (8000, 0, 1000)], flange="ASME 300", serie="10S")
res = J.verificar([(1, a), (2, b)])
for chave, trecho in ((1, "transição de material"), (1, "diâmetros diferentes"), (1, "quebra de especificação")):
    achado = achar(res, trecho)
    assert achado[2] == chave and achado[4], achado
    a2 = J.aplicar(a, achado[4])
    assert not M.analisar(a2)["elementos"] == [], trecho
# todas as soluções juntas resolvem os três problemas
for x in res:
    if x[4] and x[2] == 1:
        a = J.aplicar(a, x[4])
rest = [x[3] for x in J.verificar([(1, a), (2, b)])]
assert not [t for t in rest if "diâmetros" in t or "quebra" in t], rest
els = M.analisar(a)["elementos"]
assert any(e["kind"] == "REDUCER" and e["exc"] for e in els) and any(e.get("kit") == "isolante" for e in els)
assert any("ISOLANTE" in r["desc"] for r in M.lista_materiais([M.analisar(a)])[0])
M.construir(a)

# redução + kit + classe em qualquer ordem: sem toco de tubo nem sobreposição
import itertools
base = L("F", "GENERICO", "ACO_B3610", "4", [(0, 0, 1000), (4000, 0, 1000)], flange="ASME 150", serie="STD", fim="FLANGE")
acoes = [x[4] for x in J.verificar([(1, base), (2, b)]) if x[4] and x[2] == 1]
for ordem in itertools.permutations(acoes):
    f = base
    for ac in ordem:
        f = J.aplicar(f, ac)
    av = [t for t in M.analisar(f)["avisos"] if "curta" in t or "sobrep" in t]
    assert not av, ([x[0] for x in ordem], av)

# redução primeiro e flange depois (ponta inicial, bocal de bomba): sem sobreposição
h = L("H", "GENERICO", "ACO_B3610", "4", [(0, 0, 800), (0, 0, 5000), (8000, 0, 5000)], flange="ASME 150", serie="STD")
boc = dict(tipo="BOMBA_CENT", tag="P", bocais=[dict(nome="N2", pos=[0, 0, 800], dir=[0, 0, 1], de=88.9, classe="ASME 150")])
h = J.aplicar(h, achar(J.verificar([(1, h)], [(2, boc)]), "bocal 88.9")[4])
h = J.aplicar(h, achar(J.verificar([(1, h)], [(2, boc)]), "ponta sem flange")[4])
assert not [t for t in M.analisar(h)["avisos"] if "sobrep" in t], M.analisar(h)["avisos"]

# esgoto: declividade e 90° horizontal
e = L("E", "ESGOTO", "PVC_5688", "DN100", [(0, 0, 500), (3000, 0, 500), (3000, 3000, 500)])
res = J.verificar([(3, e)])
e = J.aplicar(e, achar(res, "NBR 8160 admite")[4])
e = J.aplicar(e, achar(J.verificar([(3, e)]), "Declividade")[4])
assert len(e["pontos"]) == 4 and not J.verificar([(3, e)]), J.verificar([(3, e)])

# nível zero: no piso avisa, apoiado acima não, enterrada só informa
n = L("N", "GENERICO", "ACO_B3610", "4", [(0, 0, 0), (1000, 0, 0), (1000, 0, 900)])
x = achar(J.verificar([(8, n)]), "abaixo do nível 0")
assert x[0] == "aviso" and "57 mm" in x[3] and "1, 2" in x[3], x
n["pontos"] = [[0, 0, 58], [1000, 0, 58]]
assert not [t for t in J.verificar([(8, n)]) if "nível 0" in t[3]]
n.update(servico="ADUTORA", pontos=[[0, 0, -800], [1000, 0, -800]])
assert achar(J.verificar([(8, n)]), "abaixo do nível 0")[0] == "info"

# pontas desalinhadas
c = L("C", "GENERICO", "ACO_B3610", "2", [(0, 0, 0), (1000, 0, 0)])
d = L("D", "GENERICO", "ACO_B3610", "2", [(1020, 0, 0), (3000, 0, 0)])
d = J.aplicar(d, achar(J.verificar([(4, c), (5, d)]), "desalinhadas")[4])
assert d["pontos"][0] == [1000.0, 0.0, 0.0]

# bocal de sucção de bomba: excêntrica com face plana em cima
s = L("S", "GENERICO", "ACO_B3610", "4", [(0, 0, 600), (3000, 0, 600)], flange="ASME 150")
bomba = dict(tipo="BOMBA_CENT", tag="P-1", bocais=[dict(nome="N1", pos=[3000, 0, 600], dir=[-1, 0, 0], de=73.0,
                                                        classe="ASME 150")])
ac = achar(J.verificar([(6, s)], [(7, bomba)]), "bocal 73.0")[4]
assert ac[1]["exc"] and ac[1]["giro"] == 0.0
M.construir(J.aplicar(s, ac))
print("juncoes OK")
