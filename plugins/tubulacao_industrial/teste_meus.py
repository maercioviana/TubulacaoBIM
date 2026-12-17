"""Biblioteca do usuário: itens montados, gravados, usados em linha e equipamento, e projeto sem a biblioteca."""
import copy
import os
import sys
import tempfile

os.environ["APPDATA"] = tempfile.mkdtemp()
sys.path.append(os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))))   # core/ do programa

from tubulacao_industrial import equip as E, listas as LS, meus, modelo as M, tabelas as T  # noqa: E402


def caixa(x0, y0, z0, x1, y1, z1):
    p = [(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    quads = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    return [t for a, b, c, d in quads for t in ((p[a], p[b], p[c], None), (p[a], p[c], p[d], None))]


# face clicada: centro e normal
tris = caixa(100, -50, -50, 400, 50, 50)
c0, n0, ids = meus.regiao_plana(tris, 0)
assert len(ids) == 2 and abs(c0[0] - 100) < 1e-6 and abs(c0[1]) < 1e-6 and n0[0] < -0.99, (c0, n0)
c1, n1, _ = meus.regiao_plana(tris, 2)
assert abs(c1[0] - 400) < 1e-6 and n1[0] > 0.99

con = [dict(nome="N1", pos=c0, dir=n0, nps="4"), dict(nome="N2", pos=c1, dir=n1, nps="4")]
base = dict(nome="Válvula especial", descricao="Válvula agulha do usuário", prefixo="XV", massa=12.5, flangeada=True)
v = meus.montar_item(dict(base, tipo="linha"), tris, con)
assert abs(v["ftf"] - 300) < 1e-6 and abs(v["conexoes"][0]["pos"][0] + 150) < 1e-6
for ruim in ([con[0]], [con[0], dict(con[1], dir=(0, 0, 1))], [con[0], dict(con[1], pos=con[0]["pos"])]):
    try:
        meus.montar_item(dict(base, tipo="linha"), tris, ruim)
        raise SystemExit("devia recusar")
    except ValueError:
        pass
try:
    meus.validar(dict(v, id="../x"))
    raise SystemExit("id inseguro aceito")
except ValueError:
    pass

meus.gravar(v)
assert meus.listar()[0][0]["nome"] == "Válvula especial"
k = meus.registrar(v)
assert k in T.VALVULAS and T.valvula_ftf(k, "ASME 150", "4", 100, 114.3, True) == v["ftf"]

l = M.nova_linha("INCENDIO", "L-1")
l["pontos"] = [[0, 0, 0], [4000, 0, 0]]
l["itens"] = [M.item_para(k, l, 0, 2000.0, {"tag": "XV-001"})]
assert l["itens"][0]["fim"] == "FL"
meus.incorporar(l)
assert list(l["modelos"]) == [k]
a = M.analisar(l)
assert not a["avisos"], a["avisos"]
valv = [e for e in a["elementos"] if e["kind"] == "VALVE"]
assert len(valv) == 1 and abs(valv[0]["length"] - 300) < 0.5
tubo = sum(e["length"] for e in a["elementos"] if e["kind"] == "PIPE")
assert 3300 < tubo < 3700, tubo
malha = M.construir(l, a)
assert malha.macia
desc = [r["desc"] for r in M.lista_materiais([a])[0]]
assert any("VÁLVULA AGULHA DO USUÁRIO" in d and "12.5 kg" in d for d in desc), desc
assert LS.massas(l, a)[0] > 12.5
LS.gerar([l], [])

# instrumento de tomada e suporte
face = meus.regiao_plana(caixa(-30, -30, 0, 30, 30, 200), 8)
tom = meus.montar_item(dict(base, tipo="tomada", prefixo="XT"), caixa(-30, -30, 0, 30, 30, 200),
                       [dict(nome="N1", pos=(0, 0, 0), dir=(0, 0, -1), nps="4")])
sup = meus.montar_item(dict(base, tipo="suporte", prefixo="XS"), caixa(-30, -30, -400, 30, 30, 0),
                       [dict(nome="N1", pos=(0, 0, 0), dir=(0, 0, 1), nps="4")])
kt, ks = meus.registrar(tom), meus.registrar(sup)
l["itens"] += [M.item_para(meus.cid(tom), l, 0, 800.0, {}), M.item_para(meus.cid(sup), l, 0, 3200.0, {})]
meus.incorporar(l)
a = M.analisar(l)
pts = [p for f in M.construir(l, a).f for p in f[0]]
assert max(p[2] for p in pts) > 200 and min(p[2] for p in pts) < -400, "tomada acima e suporte abaixo do tubo"
LS.gerar([l], [])
assert M.prefixo_item(l["itens"][1]) == "XT" and M.prefixo_item(l["itens"][2]) == "XS"

# equipamento: bomba do usuário com dois bocais
corpo = caixa(-500, -300, 0, 500, 300, 600)
b = meus.montar_item(dict(base, tipo="equip", funcao="bomba", prefixo="PX", nome="Bomba do usuário"), corpo,
                     [dict(nome="N1", pos=(-500, 0, 300), dir=(-1, 0, 0), nps="6"),
                      dict(nome="N2", pos=(0, 0, 600), dir=(0, 0, 1), nps="4")])
kb = meus.registrar(b)
assert kb.startswith("BOMBA_U_") and kb in E.EQUIPAMENTOS
eq = E.defaults(kb, "PX-101")
eq.update(x=1000.0, yaw=90.0, escala=2.0)
r = E.construir(eq)
n1 = r["bocais"][0]
assert n1["nps"] == "6" and abs(n1["pos"][0] - 1000) < 1e-3 and abs(n1["pos"][1] + 1000) < 1e-3, n1["pos"]

# documentos e verificação com itens do usuário na linha e o equipamento
from tubulacao_industrial import fluxograma as F, isometrico as I, juncoes as J, pcf as PCF  # noqa: E402

eqb = dict(eq, bocais=r["bocais"])
J.verificar([(1, l)], [(2, eqb)])
texto = PCF.pcf_text([(l, a)])
assert "VALVE" in texto
prims = I.desenho(l, I.ligacoes(l, [l], []))[0]
assert any("XV-001" in str(p[4]) for p in prims if p[0] == "T")
opts = {}
G = F.construir_grafo([(1, l)], [(2, eqb)], opts)
F.layout(G)
F.desenhar(G, opts)

# simulação: a bomba e o tanque do usuário entram na rede como os do programa
from tubulacao_industrial import rede as R  # noqa: E402

tq = meus.montar_item(dict(base, tipo="equip", funcao="tanque", prefixo="TQ", nome="Tanque do usuário"), corpo,
                      [dict(nome="N1", pos=(500, 0, 300), dir=(1, 0, 0), nps="4")])
eq_tq = E.defaults(meus.registrar(tq), "TQ-9")
rtq = E.construir(eq_tq)
cfg = R.cfg_padrao()
res = R.simular([], [dict(eq, bocais=r["bocais"]), dict(eq_tq, bocais=rtq["bocais"], altura=rtq["altura"])], cfg)[1]
assert [b["tag"] for b in res["bombas"]] == ["PX-101"], res["bombas"]
assert not [x for x in R.simular([], [dict(eq_tq, bocais=rtq["bocais"])], cfg)[1]["avisos"] if "não suportado" in str(x)]

# projeto aberto em computador sem a biblioteca: tudo volta da cópia embutida
embutidos = [copy.deepcopy(d) for d in l["modelos"].values()] + [eq["modelo"]]
for chave_ in (k, kt, ks, kb):
    meus.DEFS.pop(chave_)
    T.FTF_USUARIO.pop(chave_, None)
meus.registrar_embutidos(embutidos + [{"id": "lixo"}])
assert {k, kt, ks, kb} <= set(meus.DEFS)
meus.excluir(v["id"])
assert not meus.listar()[0]
print("teste_meus OK")
