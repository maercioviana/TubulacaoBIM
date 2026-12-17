# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -X utf8 -m tubulacao_industrial.teste_spool  (a partir da pasta plugins)."""
from . import modelo as M
from . import spool as S
from .teste_engenharia import linha

l = linha()
l["ramais"] = [dict(seg=2, pos=1000.0, dn=l["dn"], dir=[1, 0, 0], tag="R-1")]
antes = M.analisar(l)
for no, tag, comp, _p, tubos in S.spools(antes):
    if not tubos:
        continue
    for lado in ("fim", "inicio"):
        for delta in (-40.0, 25.0):
            if comp + delta > l["max_spool"]:
                continue
            n, filhas = S.ajustar(l, no, comp + delta, 0, lado)
            d = M.analisar(n)
            novo = {x[0]: x[2] for x in S.spools(d)}
            assert abs(novo[no] - comp - delta) < 0.5, (tag, lado, delta, comp, novo)
            assert all(abs(novo[x[0]] - x[2]) < 0.5 for x in S.spools(antes) if x[0] != no), (tag, lado, novo)
            fixo = 0 if lado == "inicio" else -1
            assert n["pontos"][-1 if fixo == 0 else 0] == [float(c) for c in l["pontos"][-1 if fixo == 0 else 0]]
            assert not [t for t in d["avisos"] if "sobrep" in t], d["avisos"]
primeiro = S.spools(antes)[0][2]
for kw in (dict(novo=10.0), dict(novo=99999.0), dict(novo=primeiro, fixos=[l["pontos"][-1]])):
    try:
        S.ajustar(l, 1, **kw)
        raise AssertionError(kw)
    except ValueError:
        pass
print("spool OK")
