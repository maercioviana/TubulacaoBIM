# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_isometrico  (a partir da pasta plugins)."""
from . import isometrico as I
from .teste_engenharia import linha

l = linha()
lig = I.ligacoes(l, [l], [dict(tag="P-1", bocais=[dict(nome="N1", pos=[0, 0, 1000])])])
assert lig["inicio"] == "BOCAL N1 · P-1" and lig["fim"] == "FLANGE", lig
prims, (x0, y0, x1, y1), a = I.desenho(l, lig)
textos = [p[4] for p in prims if p[0] == "T"]
assert all(c in textos for c in ("6000", "4000", "2000", "XV-1")), textos         # cotas e válvula
assert all(str(s["no"]) in textos for s in a["soldas_info"]) and a["soldas_info"]  # soldas numeradas
assert x1 > x0 and y1 > y0
nums = [(p[1] + p[3] / 2, p[2]) for p in prims if p[0] == "T" and p[5] == 4.2]
assert len(nums) == len(a["soldas_info"])
assert all(abs(q[0] - r[0]) + abs(q[1] - r[1]) >= 4.9 for i, q in enumerate(nums) for r in nums[i + 1:]), nums
# eixos: +X desce à direita, +Y sobe à direita, +Z sobe
assert I.proj((1, 0, 0))[0] > 0 < I.proj((1, 0, 0))[1] and I.proj((0, 1, 0))[1] < 0 and I.proj((0, 0, 1))[1] < 0
tab, _y = I._tabela(0, 0, "T", ["a", "b"], [10, 20], [["1", "x"]] * 50, 60, avisos := [])
assert avisos and any("mais" in p[4] for p in tab if p[0] == "T")
print("isometrico OK")
