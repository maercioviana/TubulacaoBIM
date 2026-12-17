# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_adaptar  (a partir da pasta plugins)."""
from . import adaptar as A
from . import juncoes as J
from . import modelo as M
from .teste_rede import L


def limpa(l):
    a = M.analisar(l)
    ruins = [t for t in a["avisos"] if "sobrep" in t or "curta" in t]
    assert not ruins, ruins
    M.construir(l)
    return a


def noz(tag, tipo, nome, pos, d, de):
    return dict(tipo=tipo, tag=tag, bocais=[dict(nome=nome, pos=list(pos), dir=list(d), de=de, classe="ASME 300")])


# linha 4" entre bocal 8" (início) e sucção 3" de bomba (fim): reduções nos dois lados, flanges na classe do bocal
eqs = [noz("TQ", "TANQUE_ATM", "N1", (0, 0, 1000), (1, 0, 0), 219.1), noz("P", "BOMBA_CENT", "N1", (6000, 0, 1000), (-1, 0, 0), 88.9)]
l0 = L("A", [(0, 0, 1000), (6000, 0, 1000)])
l, notas = A.adaptar(l0, eqs)
assert l["dn"] == "4" and l["dn_ini"] == "8" and l["inicio"] == l["fim"] == "FLANGE" and l["flange"] == "ASME 300", l
assert J.dim_ponta(l, "inicio")["od"] > 200 and abs(J.dim_ponta(l, "fim")["od"] - 88.9) < 1, notas
els = limpa(l)["elementos"]
assert sum(e["kind"] == "REDUCER" for e in els) == 2
assert els[0]["kind"] in ("FLANGE", "GASKET") and els[0]["d"]["od"] > 200
assert [r for r in l["itens"] if r.get("auto") == "fim"][0]["giro"] == 0.0            # sucção: face plana em cima
assert not [x for x in J.verificar([(1, l)], [(2, e) for e in eqs]) if "mm x bocal" in x[3] or "sem flange" in x[3]]
# repetir não acumula; afastar do equipamento remove tudo; mudar o DN nominal refaz
l2, _n = A.adaptar(l, eqs)
assert l2["itens"] == l["itens"] and l2["dn_ini"] == "8"
solto, _n = A.adaptar(l, [])
assert not solto["itens"] and "dn_ini" not in solto
l3, _n = A.adaptar(dict(l, dn="6"), eqs)
assert l3["dn"] == "6" and sum(bool(i.get("auto")) for i in l3["itens"]) == 2
limpa(l3)
# salto grande (8" -> 2"): reduções em série
p = A.passos("ACO_B3610", 219.1, 60.3)
assert len(p) >= 2 and p[-1] == "2", p
l, _n = A.adaptar(L("B", [(0, 0, 1000), (8000, 0, 1000)], dn="2"), [eqs[0]])
assert sum(bool(i.get("auto")) for i in l["itens"]) >= 2
assert limpa(l)["elementos"][0]["d"]["od"] > 200
# união com outra linha: só uma das duas ganha a redução
a = L("C", [(0, 0, 0), (4000, 0, 0)])
b = L("D", [(4000, 0, 0), (8000, 0, 0)], dn="2")
b2, _n = A.adaptar(b, (), [a])
a2, _n = A.adaptar(a, (), [b2])
assert sum(bool(i.get("auto")) for i in b2["itens"]) == 1 and not a2["itens"], (a2["itens"], b2["itens"])
assert not [x for x in J.verificar([(1, a2), (2, b2)]) if "diâmetros" in x[3]]
# derivação maior que o tronco recebe redução na saída do tê
tronco = L("T", [(0, 0, 0), (5000, 0, 0)], ramais=[dict(seg=0, pos=2000.0, dn="2", dir=[0, 1, 0], tag="R")], dn="2")
ramo = L("R", [(2000, 0, 0), (2000, 4000, 0)], anexo_M=80.0)
r, _n = A.adaptar(ramo, (), [tronco])
assert r["dn_ini"] == "2" and r["dn"] == "4"
limpa(r)
# trecho curto: avisa em vez de sobrepor
c, notas = A.adaptar(L("E", [(0, 0, 1000), (150, 0, 1000)]), [eqs[0]])
assert not c["itens"] and any("curto" in t for t in notas), notas
# válvula de DN menor dentro da linha: redução antes e depois
v = L("V", [(0, 0, 0), (6000, 0, 0)])
A.com_reducoes(v, dict(tipo="GLOBE", seg=0, pos=3000.0, fim="FL", tag="CV", giro=0.0), "3")
els = limpa(v)["elementos"]
assert [e["kind"] for e in els].count("REDUCER") == 2 and [e for e in els if e["kind"] == "VALVE"][0]["d"]["od"] < 90
assert els[-1]["d"]["od"] > 110
# excêntrica na sucção: o flange fica no bocal, o tubo desce (r1-r2) e o trecho vertical absorve, sem degrau
s = L("X", [(0, 0, 2000), (0, 3000, 2000), (0, 3000, 500), (3000, 3000, 500)], dn="6")
suc = noz("P", "BOMBA_CENT", "N1", (3000, 3000, 500), (-1, 0, 0), 114.3)
s, _n = A.adaptar(s, [suc])
els = limpa(s)["elementos"]
corpo = [e for e in els if e["kind"] not in ("BOLTS", "SUPPORT", "INSTR")]
assert max(M.vlen(M.sub(x["b"], y["a"])) for x, y in zip(corpo, corpo[1:])) < 0.5          # nenhum degrau
r = [e for e in corpo if e["kind"] == "REDUCER"][0]
e_ = (r["d"]["od"] - r["d2"]["od"]) / 2
assert r["exc"] and max(abs(corpo[-1]["b"][k] - (3000, 3000, 500)[k]) for k in range(3)) < 0.5, corpo[-1]["b"]
assert abs(r["a"][2] - (500 - e_)) < 0.5 and abs(corpo[0]["a"][2] - 2000) < 0.5, (r["a"], e_)
assert abs((r["a"][2] + r["d"]["od"] / 2) - (r["b"][2] + r["d2"]["od"] / 2)) < 0.5          # face plana em cima
# trecho único entre dois pontos presos e sem vertical: não há como deslocar -> concêntrica, com aviso
q, _n = A.adaptar(L("Y", [(0, 0, 1000), (6000, 0, 1000)], dn="4"),
                  [noz("T", "TANQUE_ATM", "N1", (0, 0, 1000), (1, 0, 0), 219.1),
                   noz("P", "BOMBA_CENT", "N1", (6000, 0, 1000), (-1, 0, 0), 88.9)])
a_ = M.analisar(q)
assert not any(e["exc"] for e in a_["elementos"] if e["kind"] == "REDUCER") and any("concêntrica" in t for t in a_["avisos"])
print("adaptar OK")
