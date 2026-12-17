# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_rede  (a partir da pasta plugins)."""
from . import engenharia as E
from . import modelo as M
from . import rede as R


def L(tag, pts, itens=(), ramais=(), dn="4", **kw):
    l = M.nova_linha("GENERICO", tag)
    l.update(spec="ACO_B3610", dn=dn, serie="STD", pontos=[list(map(float, p)) for p in pts], itens=list(itens),
             ramais=list(ramais), p_bar=0.0, **kw)
    return M.preencher(l)


def tanque(tag, x, nivel_z=0.0):
    return dict(tipo="TANQUE_ATM", tag=tag, z=nivel_z, altura=12000.0,
                bocais=[dict(nome="N1", pos=[x, 0, 500], dir=[1, 0, 0], de=114.3)])


cfg = R.cfg_padrao()
# 1) dois tanques, 100 m de tubo: a perda calculada à mão tem de igualar o desnível de 10 m
cfg["tanques"] = {"A": dict(nivel=12.0, bar=0.0), "B": dict(nivel=2.0, bar=0.0)}
rede, r = R.simular([L("T1", [(0, 0, 500), (100000, 0, 500)])], [tanque("A", 0), tanque("B", 100000)], cfg)
t = r["trechos"][0]
d = rede.trechos[0]
h = E.hidraulica(t["q"], d["d"], d["L"], rug_mm=d["rug"], K_total=d["K"])
assert r["convergiu"] and t["q"] > 10 and abs(h["carga_m"] - 10.0) < 0.02, (t, h["carga_m"])
q_livre = t["q"]
# 2) válvula meio fechada reduz a vazão; fechada zera
v = [dict(tipo="GATE", seg=0, pos=50000.0, fim="FL", tag="HV-1", giro=0.0)]
lin = L("T1", [(0, 0, 500), (100000, 0, 500)], v)
eqs = [tanque("A", 0), tanque("B", 100000)]
cfg["valvulas"] = {"HV-1": 10.0}
q10 = R.simular([lin], eqs, cfg)[1]["trechos"][0]["q"]
cfg["valvulas"] = {"HV-1": 0.0}
assert 0 < q10 < 0.9 * q_livre and abs(R.simular([lin], eqs, cfg)[1]["trechos"][0]["q"]) < 1e-6, (q10, q_livre)
cfg["valvulas"] = {}
# 3) retenção impede o refluxo
cfg["tanques"] = {"A": dict(nivel=2.0, bar=0.0), "B": dict(nivel=12.0, bar=0.0)}
ck = [dict(tipo="CHECK", seg=0, pos=50000.0, fim="FL", tag="NRV", giro=0.0)]
assert abs(R.simular([L("T1", [(0, 0, 500), (100000, 0, 500)], ck)], eqs, cfg)[1]["trechos"][0]["q"]) < 1e-6
# 4) bomba elevando de um tanque a outro: H da bomba = desnível + perdas
cfg["tanques"] = {"A": dict(nivel=3.0, bar=0.0), "B": dict(nivel=18.0, bar=0.0)}
cfg["bombas"] = {"P": dict(ligada=True, q=60.0, h=30.0)}
bomba = dict(tipo="BOMBA_CENT", tag="P", bocais=[dict(nome="N1", pos=[10000, 0, 500], dir=[-1, 0, 0], de=114.3),
                                                dict(nome="N2", pos=[11000, 0, 500], dir=[1, 0, 0], de=114.3)])
ls = [L("S", [(0, 0, 500), (10000, 0, 500)]), L("D", [(11000, 0, 500), (60000, 0, 500)])]
rede, r = R.simular(ls, [tanque("A", 0), bomba, tanque("B", 60000)], cfg)
b = r["bombas"][0]
perdas = sum(x["perda"] for x in r["trechos"] if x["tipo"] == "tubo")
assert b["q"] > 10 and abs(b["h"] - (15.0 + perdas)) < 0.01 and b["npsh"] > 3, (b, perdas)
h0 = 37.5
assert abs(b["h"] - (h0 - (h0 - 30.0) * (b["q"] / 60.0) ** 2)) < 0.01
cfg["bombas"]["P"]["ligada"] = False
assert abs(R.simular(ls, [tanque("A", 0), bomba, tanque("B", 60000)], cfg)[1]["bombas"][0]["q"]) < 1e-6
# 5) tê com dois ramais iguais para a atmosfera: dividem a vazão e a massa se conserva
cfg = R.cfg_padrao()
cfg["tanques"] = {"A": dict(nivel=10.0, bar=0.0)}
tronco = L("M", [(0, 0, 500), (10000, 0, 500), (20000, 0, 500)], ramais=[dict(seg=0, pos=9999.0, dn="4", dir=[0, 1, 0],
                                                                         tag="R")])
ramo = L("R", [(9999, 105, 500), (9999, 10100, 500)], anexo_M=105.0)
rede, r = R.simular([tronco, ramo], [tanque("A", 0)], cfg)
q = {(x["tag"], x["de"]): x["q"] for x in r["trechos"]}
entra = q[("M", "A N1")]
assert abs(entra - q[("M", "tê M")] - q[("R", "tê M")]) < 1e-3 and q[("R", "tê M")] > 0.3 * entra, q
try:
    R.simular([L("X", [(0, 0, 0), (1000, 0, 0)], inicio="TAMPAO", fim="TAMPAO")], [], R.cfg_padrao())
    raise AssertionError("sem contorno")
except ValueError:
    pass
# geometria para o desenho no 3D: o trecho segue os vértices da linha; válvula e instrumento têm posição
lin = L("G", [(0, 0, 500), (5000, 0, 500), (5000, 5000, 500)],
        [dict(tipo="GATE", seg=0, pos=2000.0, fim="FL", tag="V", giro=0.0),
         dict(tipo="INSTR", ins="PI", seg=1, pos=1000.0, tag="PI-9", giro=0.0)])
rede = R.montar([lin], [], R.cfg_padrao())
assert [list(p) for p in rede.trechos[0]["pts"]] == [[0, 0, 500], [5000, 0, 500], [5000, 5000, 500]], rede.trechos[0]["pts"]
assert rede.marcas[0][1:] == ("valvula", "V") and list(rede.instrumentos[0][4]) == [5000, 1000, 500]
print("rede OK")
