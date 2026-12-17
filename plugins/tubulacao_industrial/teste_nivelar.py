# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_nivelar  (a partir da pasta plugins)."""
from . import adaptar as A
from . import modelo as M
from . import nivelar as N
from .teste_rede import L


def bomba(tag="P", z=0.0, x=6000.0, nz=500.0):
    return dict(tag=tag, tipo="BOMBA_CENT", z=z, bocais=[dict(nome="N1", pos=[x, 0.0, z + nz], dir=[-1, 0, 0], de=114.3)])


def confere(l, e, dz):
    b = [x for x in e["bocais"]][0]
    alvo = [b["pos"][0], b["pos"][1], b["pos"][2] + dz]
    P = l["pontos"]
    assert max(abs(P[-1][k] - alvo[k]) for k in range(3)) < 0.5, (P[-1], alvo)
    assert abs(P[-2][2] - P[-1][2]) < 0.5, P                                   # chega NIVELADA ao bocal
    a = M.analisar(l)
    assert not [t for t in a["avisos"] if "sobrep" in t], a["avisos"]
    M.construir(l)


# 1) linha mais alta: o equipamento sobe; a linha fica nivelada e sem desvio
l = L("A", [(0, 0, 1400), (6000, 0, 1400)])
mov, ls, notas = N.nivelar([bomba()], [l])
assert abs(mov["P"] - 900) < 0.5 and not ls.get("A", l)["pontos"][2:], (mov, notas)
confere(ls.get("A", l) if ls else dict(l, pontos=[[0, 0, 1400], [6000, 0, 1400]]), bomba(), mov["P"])
# 2) ponta inclinada (linha em 410, bocal em 500): equipamento desce até nivelar quando há altura
mov, ls, _n = N.nivelar([bomba(z=800.0)], [L("A", [(0, 0, 900), (6000, 0, 1300)])])
assert abs(mov["P"] + 400) < 0.5 and ls["A"]["pontos"][-1][2] == 900, (mov, ls)
# 3) linha no chão, bocal a 500: o equipamento não entra no piso -> desvio em Z com curvas de 90°
mov, ls, notas = N.nivelar([bomba()], [L("A", [(0, 0, 100), (6000, 0, 100)])])
assert "P" not in mov and len(ls["A"]["pontos"]) == 4 and any("90°" in t for t in notas), (mov, notas)
confere(ls["A"], bomba(), 0.0)
assert ls["A"]["pontos"][0][2] == 100
# 4) desnível médio -> 45°; desnível minúsculo -> eleva um pouco e usa 45°
mov, ls, notas = N.nivelar([bomba()], [L("A", [(0, 0, 300), (6000, 0, 300)])])
assert any("45°" in t for t in notas), notas
confere(ls["A"], bomba(), mov.get("P", 0.0))
mov, ls, notas = N.nivelar([bomba()], [L("A", [(0, 0, 470), (6000, 0, 470)])])
assert mov["P"] > 0 and any("45°" in t for t in notas), (mov, notas)
confere(ls["A"], bomba(), mov["P"])
# linha 6" em bocal 4" abaixo da cota: o desvio deixa reta suficiente para flange + redução, sem toco de tubo
for h in (100, 120, 300):
    mov, ls, _n = N.nivelar([bomba()], [L("R", [(0, 0, h), (6000, 0, h)], dn="6")])
    e = bomba(z=mov.get("P", 0.0))
    l, notas = A.adaptar(ls["R"], [e])
    assert [i["tipo"] for i in l["itens"]] == ["REDUCER"], (h, notas)
    av = [t for t in M.analisar(l)["avisos"] if "sobrep" in t or "curta" in t]
    assert not av, (h, av)

# 5) ponta INICIAL da linha também é tratada
ini = L("B", [(6000, 0, 100), (0, 0, 100)])
b = dict(bomba(), bocais=[dict(nome="N1", pos=[6000.0, 0.0, 500.0], dir=[-1, 0, 0], de=114.3)])
mov, ls, _n = N.nivelar([b], [ini])
P = ls["B"]["pontos"]
assert P[0] == [6000.0, 0.0, 500.0] and P[1][2] == 500 and P[-1] == [0.0, 0.0, 100.0], P
# 6) duas ligações em cotas diferentes: nivela uma pela altura e a outra com desvio
e = dict(tag="T", tipo="TANQUE_ATM", z=1000.0, bocais=[dict(nome="N1", pos=[0.0, 0, 1500.0], dir=[1, 0, 0], de=219.1),
                                                      dict(nome="N2", pos=[0.0, 3000, 1500.0], dir=[1, 0, 0], de=60.3)])
ls_in = [L("G", [(6000, 0, 1800), (0, 0, 1800)], dn="8"), L("F", [(6000, 3000, 2600), (0, 3000, 2600)], dn="2")]
mov, ls, notas = N.nivelar([e], ls_in)
assert abs(mov["T"] - 300) < 0.5 and len(ls["F"]["pontos"]) == 4 and ls["F"]["pontos"][-1][2] == 1800, (mov, notas)
# 7) repetir não muda nada
mov2, ls2, _n = N.nivelar([dict(e, z=1300.0, bocais=[dict(x, pos=[x["pos"][0], x["pos"][1], 1800.0]) for x in e["bocais"]])],
                         [ls.get("G", ls_in[0]), ls["F"]])
assert not mov2, (mov2, ls2)
# 8) o caso real: bomba abaixo do piso e linha intermediária em cota diferente da linha principal
bi = dict(tag="P", tipo="BOMBA_VERT", z=-18.0, bocais=[dict(nome="N1", pos=[801.0, 7064.0, 782.0], dir=[0, -1, 0], de=114.3)])
def F(tag, pts, **kw):
    l = L(tag, pts)
    l.update(spec="FOFO_8161", dn="DN300", serie="Padrão", **kw)
    return l
s1 = F("S1", [(801, 4515, 710), (801, -3474, 710)])
s2 = F("S2", [(801, 7064, 782), (801, 4515, 782)])
mov, ls, notas = N.nivelar([bi], [s1, s2])
assert "S1" not in ls and mov["P"] > 18 and -18 + mov["P"] >= 0, (mov, notas)
P = ls["S2"]["pontos"]
assert P[0] == [801.0, 7064.0, 782.0 + mov["P"]] and P[-1] == [801.0, 4515.0, 710.0] and len(P) == 4, P
assert abs(P[0][2] - P[1][2]) < 0.5 and abs(P[-1][2] - P[-2][2]) < 0.5, P
l, n2 = A.adaptar(ls["S2"], [dict(bi, bocais=[dict(bi["bocais"][0], pos=P[0])])], [s1])
assert not [t for t in M.analisar(l)["avisos"] if "sobrep" in t or "curta" in t], (n2, M.analisar(l)["avisos"])
# 9) reduções empilhadas são removidas e fica uma só; 170 x 168,3 conta como o mesmo diâmetro
s3 = F("S3", [(5978, 0, 1780), (9153, 0, 1780)])
s3["itens"] = [dict(tipo="REDUCER", seg=0, pos=3089.0, para="DN150", exc=True, giro=180.0, tag="R%d" % k) for k in range(6)]
v = [dict(tipo="VASO_VERT", tag="V", bocais=[dict(nome="N3", pos=[9153.0, 0.0, 1780.0], dir=[-1, 0, 0], de=168.3,
                                                   classe="ASME 150")])]
l, n3 = A.adaptar(s3, v)
assert sum(i["tipo"] == "REDUCER" for i in l["itens"]) == 1, (l["itens"], n3)
assert not [t for t in M.analisar(l)["avisos"] if "sobrep" in t], M.analisar(l)["avisos"]
from . import juncoes as J
ach = [x[3] for x in J.verificar([(1, l)], [(2, v[0])]) if "mm x bocal" in x[3]]
assert not ach, (ach, l["itens"], J.dim_ponta(l, "fim")["od"])
M.construir(l)
# 10) caso AI-001/P-101: sobra 7 mm no piso e há trecho vertical: a TUBULAÇÃO sobe 7 mm; eixos coincidem, sem desvio
p = bomba(z=166.0, nz=410.0)
mov, ls, notas = N.nivelar([p], [L("V", [(0, 0, 1103), (5296, 0, 1103), (5296, 0, 403), (6000, 0, 403)], dn="6")])
assert abs(mov["P"] + 166) < 0.5 and len(ls["V"]["pontos"]) == 4, (mov, notas)
confere(ls["V"], p, mov["P"])
# 11) proximidade: trecho curto -> o equipamento é afastado o necessário e o desvio cabe
xy = {}
mov, ls, notas = N.nivelar([bomba()], [L("C", [(5600, -3000, 100), (5600, 0, 100), (6000, 0, 100)])], planta=xy)
assert xy["P"][0] > 0 and abs(xy["P"][1]) < 0.5, (xy, notas)
confere(ls["C"], bomba(x=6000.0 + xy["P"][0]), 0.0)
# 12) eixo fora em planta: o equipamento vai para o eixo do tubo, sem trecho enviesado
xy = {}
mov, ls, notas = N.nivelar([bomba()], [L("E", [(0, 80, 500), (6000, 80, 500)])], planta=xy)
assert abs(xy["P"][1] - 80) < 0.5 and "E" not in ls, (xy, ls, notas)
print("nivelar OK")
