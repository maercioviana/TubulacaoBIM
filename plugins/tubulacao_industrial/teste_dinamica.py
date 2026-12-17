# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_dinamica  (a partir da pasta plugins)."""
import math

from . import dinamica as D
from . import rede as R
from .teste_rede import L


def tanque(tag, x, bocais):
    return dict(tipo="TANQUE_ATM", tag=tag, z=0.0, D=3000.0, altura=6000.0,
                bocais=[dict(nome=n, pos=[x, 0, z], dir=[1, 0, 0], de=114.3) for n, z in bocais])


# 1) esvaziamento por um tubo: o volume que saiu é a integral da vazão e o nível só desce
cfg = R.cfg_padrao()
cfg["tanques"] = {"A": dict(nivel=5.0, bar=0.0)}
lin = L("S", [(0, 0, 500), (30000, 0, 500)])
eq = [tanque("A", 0, [("N1", 500)])]
r = D.simular_tempo([lin], eq, cfg, 600, 5)
n = r["niveis"]["A"]
assert all(b <= a + 1e-9 for a, b in zip(n, n[1:])) and n[-1] < 3.5, n[-1]
q0 = R.simular([lin], eq, cfg)[1]["trechos"][0]["q"]
assert abs((n[0] - n[1]) * D.area_liquida(eq[0]) - q0 / 3600 * 5) < 1e-6, (n[:2], q0)
assert any("nível baixo" in t or "MUITO BAIXO" in t for _s, t in D.simular_tempo([lin], eq, cfg, 1800, 5)["eventos"])
# 2) bocal de topo enche o tanque (descarga livre) e nunca puxa gás
cfg = R.cfg_padrao()
cfg["tanques"] = {"B": dict(nivel=1.0, bar=0.0)}
cfg["contornos"] = {"E:inicio": dict(tipo="pressao", bar=1.5)}
ent = L("E", [(0, 0, 500), (10000, 0, 500), (10000, 0, 5500), (20000, 0, 5500)])
eqb = [tanque("B", 20000, [("N2", 5500)])]
q = R.simular([ent], eqb, cfg)[1]["trechos"][0]["q"]
assert q > 5, q
r = D.simular_tempo([ent], eqb, cfg, 300, 5)
assert r["niveis"]["B"][-1] > 1.3
cfg["contornos"] = {"E:inicio": dict(tipo="pressao", bar=0.0)}      # sem pressão não sobe nem puxa do bocal seco
assert abs(R.simular([ent], eqb, cfg)[1]["trechos"][0]["q"]) < 1e-3
# 3) bomba liga/desliga enchendo o tanque alto entre 2 e 3 m, com consumo por baixo
bomba = dict(tipo="BOMBA_CENT", tag="P", bocais=[dict(nome="N1", pos=[10000, 0, 500], dir=[-1, 0, 0], de=114.3),
                                                dict(nome="N2", pos=[11000, 0, 500], dir=[1, 0, 0], de=114.3)])
ls = [L("SU", [(0, 0, 500), (10000, 0, 500)]), L("RE", [(11000, 0, 500), (40000, 0, 500)]),
      L("CO", [(40000, 0, 500), (50000, 0, 500)], dn="2", ) ]
ls[1]["pontos"][-1] = [40000.0, 500.0, 500.0]
ls[2]["pontos"] = [[40000.0, -500.0, 500.0], [70000.0, -500.0, 500.0]]
tb = tanque("T", 40000, [])
tb["bocais"] = [dict(nome="N1", pos=[40000, 500, 500], dir=[-1, 0, 0], de=114.3),
                dict(nome="N2", pos=[40000, -500, 500], dir=[1, 0, 0], de=60.3)]
cfg = R.cfg_padrao()
cfg["tanques"] = {"A": dict(nivel=5.5, bar=0.0), "T": dict(nivel=2.5, bar=0.0)}
cfg["bombas"] = {"P": dict(ligada=False, q=60.0, h=15.0)}
cfg["regras"] = [dict(tipo="liga_desliga", tanque="T", alvo="P", liga=2.0, desliga=3.0)]
grande = tanque("A", 0, [("N1", 500)])
grande["D"] = 30000.0
r = D.simular_tempo(ls, [grande, bomba, tb], cfg, 3600, 5)
liga = [t for _s, t in r["eventos"] if "LIGOU" in t and "DESLIGOU" not in t]
desl = [t for _s, t in r["eventos"] if "DESLIGOU" in t]
assert liga and desl and 1.8 < min(r["niveis"]["T"]) and max(r["niveis"]["T"]) < 3.25, (r["eventos"], r["niveis"]["T"][-1])
rede, res = D.estado_em(ls, [grande, bomba, tb], cfg, r["estados"][-1])
assert res["convergiu"]
# 4) controle PI na válvula de saída leva o nível ao valor desejado, com entrada constante
cfg = R.cfg_padrao()
cfg["tanques"] = {"B": dict(nivel=4.0, bar=0.0)}
cfg["contornos"] = {"E:inicio": dict(tipo="pressao", bar=0.585)}          # entrada que a válvula consegue escoar
sai = L("V", [(20000, 0, 500), (50000, 0, 500)], [dict(tipo="GLOBE", seg=0, pos=15000.0, fim="FL", tag="LV", giro=0.0)])
tq = tanque("B", 20000, [("N2", 5500)])
tq["D"] = 2000.0
tq["bocais"].append(dict(nome="N1", pos=[20000, 0, 500], dir=[1, 0, 0], de=114.3))
cfg["valvulas"] = {"LV": 50.0}
cfg["regras"] = [dict(tipo="pi", tanque="B", alvo="LV", sp=3.0, kp=40.0, ti=300.0, sentido=1)]
r = D.simular_tempo([ent, sai], [tq], cfg, 7200, 5)
assert abs(r["niveis"]["B"][-1] - 3.0) < 0.15, (r["niveis"]["B"][-1], r["valvulas"]["LV"][-1])
for ruim in (dict(duracao_s=1e9, dt_s=1), dict(duracao_s=1, dt_s=10)):
    try:
        D.simular_tempo([lin], eq, R.cfg_padrao(), **ruim)
        raise AssertionError(ruim)
    except ValueError:
        pass
print("dinamica OK")
