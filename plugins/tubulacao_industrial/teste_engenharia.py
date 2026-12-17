# SPDX-License-Identifier: GPL-3.0-or-later
"""Teste sem Qt: python -m tubulacao_industrial.teste_engenharia  (executar a partir da pasta plugins)."""
from . import calc_eng as CE
from . import modelo as M
from . import pcf


def linha():
    l = M.nova_linha("AGUA_INDUSTRIAL" if "AGUA_INDUSTRIAL" in M.T.SERVICOS else "GENERICO", "INC-001")
    l["pontos"] = [[0, 0, 1000], [6000, 0, 1000], [6000, 4000, 1000], [6000, 4000, 3000]]
    l["inicio"], l["fim"] = "FLANGE", "FLANGE"
    l.update(p_bar=10.0, t_c=80.0, corr=1.5, vazao=60.0, isol_mm=30.0, max_spool=5000.0, extra_campo=50.0)
    l["itens"] = [dict(tipo="GATE", seg=0, pos=2000.0, fim="FL", tag="XV-1"),
                  dict(tipo="SUPPORT", seg=0, pos=800.0, sup="GUIDE", alt=300.0, tag="GD-1")]
    return M.preencher(l)


if __name__ == "__main__":
    l = linha()
    a = M.analisar(l)
    assert a["spools"] and len(a["spools"]) >= 2, a["spools"]
    assert any(s["tipo"] == "FW" for s in a["soldas_info"]), a["soldas_info"]
    assert a["cortes"] and any(abs(c["corte"] - c["comp"]) > 0.01 for c in a["cortes"])
    rows, peso = M.lista_materiais([a])
    assert any("A106" in r["desc"] or "A312" in r["desc"] or "A234" in r["desc"] for r in rows), rows[:3]
    r = CE.calcular(l, a)
    assert r and "Espessura" in r["txt"], r
    print(r["txt"])
    print("spools:", [(s["tag"], round(s["length"])) for s in a["spools"]],
          "campo:", a["soldas_campo"], "avisos:", a["avisos"])
    txt = pcf.pcf_text([(l, a)])
    assert "PIPELINE-REFERENCE INC-001" in txt and txt.count("END-POINT") > 10
    print("PCF ok:", txt.count("\n"), "linhas")
    for nivel, tag, ch, t in CE.verificar_eng(l, a) or []:
        print(nivel, tag, t)
    print("OK")
