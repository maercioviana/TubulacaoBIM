# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_listas  (a partir da pasta plugins)."""
import csv
import tempfile

from . import interferencias as I
from . import listas as LS
from . import modelo as M
from .teste_rede import L

# tubo reto de 6 m: massa = kg/m x 6 e CG no meio; suporte único leva todo o peso
l = L("A", [(0, 0, 1000), (6000, 0, 1000)], [dict(tipo="SUPPORT", seg=0, pos=2000.0, sup="SHOE", alt=800.0, tag="S1")])
a = M.analisar(l)
mv, mc, cg = LS.massas(l, a)
assert abs(mv - 6 * LS.T.kg_por_m(l["spec"], l["dn"], l["serie"])) < 0.01 and mc > mv and abs(cg[0] - 3000) < 1, (mv, cg)
bomba = dict(tipo="BOMBA_CENT", tag="P", bocais=[dict(nome="N1", pos=[6000, 0, 1000], desc="sucção", nps="4",
                                                     classe="ASME 150")])
r = LS.gerar([l], [bomba])
assert r["Linhas"][1][0][0] == "A" and r["Linhas"][1][-1][0] == "TOTAL" and r["Linhas"][1][0][-1] == "BOCAL N1 · P"
assert abs(r["Suportes"][1][0][6] - mc) < 0.2 and r["Bocais"][1][0][5] == "A"
with tempfile.TemporaryDirectory() as d:
    arqs = LS.exportar_csv(r, d)
    linhas = list(csv.reader(open(arqs[0], encoding="utf-8-sig"), delimiter=";"))
    assert len(arqs) == 6 and linhas[1][8] == "6,0", linhas[1]
assert LS._celula("=1+1").startswith("'")

# interferências: parede atravessada, parede com folga curta, parede afastada e o bocal do próprio equipamento
parede = lambda x: [[(x, -500, 0), (x, 500, 0), (x, 500, 2000), (x, -500, 2000)]]
res = I.verificar([(1, l)], [("parede", [], parede(3000))])
assert res and res[0][0] == "erro", res
chao = [[(-100, -500, 920), (7000, -500, 920), (7000, 500, 920), (-100, 500, 920)]]          # 80 mm sob o eixo
res = I.verificar([(1, l)], [("laje", [], chao)])
assert res and res[0][0] == "aviso" and "23 mm" in res[0][3], res
assert not I.verificar([(1, l)], [("parede", [], parede(7000))])
assert not I.verificar([(1, l)], [("P", [(6000, 0, 1000)], parede(5990))])
assert I.verificar([(1, l)], [("Q", [], parede(5990))])
print("listas OK")
