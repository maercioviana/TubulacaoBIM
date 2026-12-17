# SPDX-License-Identifier: GPL-3.0-or-later
"""Prova de ponta a ponta com a janela real. Uso: python tests_tubulacaobim/fluxo.py <pasta para capturas e saídas>

Roda à parte do pytest: a janela com OpenGL não se destrói com segurança dentro de um mesmo processo de testes.
"""
import json
import os
import sys
import tempfile
import time
import traceback
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))
SAIDA = Path(sys.argv[1]).resolve()
SAIDA.mkdir(parents=True, exist_ok=True)
_perfil = tempfile.mkdtemp(prefix="tbim-teste-")
os.environ.update(APPDATA=_perfil, LOCALAPPDATA=_perfil, USERPROFILE=_perfil, INGETRAZO_RUST="0",
                  TBIM_MODALIDADE="industrial")

import main as M  # noqa: E402
from PySide6.QtCore import QRect, QSettings, Qt  # noqa: E402
from PySide6.QtGui import QAction  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox, QToolButton  # noqa: E402

app = M._App([""])
app.setApplicationName("TubulacaoBIM-teste")
app.setOrganizationName("TubulacaoBIM-teste")
QSettings().clear()
from views.theme import apply_theme  # noqa: E402

apply_theme(app)
M._init_language()

recados = []
for _n in ("warning", "information", "critical"):
    setattr(QMessageBox, _n, staticmethod(lambda *a, **k: (recados.append(str(a[2])), QMessageBox.Ok)[1]))
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.Yes)


def espera(n=10):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.03)


def foto(widget, nome):
    espera(6)
    assert widget.grab().save(str(SAIDA / f"{nome}.png")), nome


def confere(cond, texto):
    assert cond, texto
    print("ok -", texto, flush=True)


def regioes(w, c):
    """Retângulos (em %) das áreas da tela, para os números do manual."""
    from PySide6.QtCore import QPoint
    saida = {}
    for nome, x in (("menu", w.menuBar()), ("faixa", c.barra_faixa), ("navegador", c.docks["nav"]),
                    ("propriedades", c.docks["props"]), ("desenho", w.viewport), ("paletas", c.docks["pal"]),
                    ("comando", c.barra_comando), ("status", w.statusBar())):
        o = x.mapTo(w, QPoint(0, 0))
        saida[nome] = [100 * o.x() / w.width(), 100 * o.y() / w.height(), 100 * x.width() / w.width(),
                       100 * x.height() / w.height()]
    (SAIDA / "regioes.json").write_text(json.dumps(saida), encoding="utf-8")


def caixa_no_desenho(s, mn, mx):
    """Um grupo em forma de caixa (m), como o usuário faria na aba Modelar 3D."""
    from PySide6.QtGui import QVector3D
    from core.group import Group
    from core.mesh import Mesh
    m = Mesh()
    p = [QVector3D(x, y, z) for x in (mn[0], mx[0]) for y in (mn[1], mx[1]) for z in (mn[2], mx[2])]
    for q in ((0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)):
        m.add_face([p[i] for i in q])
    g = Group(m, name="peça modelada")
    s.scene.groups.append(g)
    s.scene.selection.clear()
    s.scene.selection.add(g)
    return g


def clicar_face(d, eixo, sinal):
    """Gira a prévia até a face com normal ±eixo ficar de frente e clica no meio dela, com o mouse."""
    import math
    from PySide6.QtCore import QPoint
    from PySide6.QtTest import QTest
    pv = d.previa
    pv.az, pv.el = {(0, -1): (math.radians(75), 0.2), (0, 1): (math.radians(-75), 0.2), (2, -1): (0.3, -1.3),
                    (2, 1): (0.3, 1.3)}[(eixo, sinal)]
    pv.update()
    espera(4)
    mn, mx = d.g.meus.caixa_de(d.tris)
    centro = [(mn[k] + mx[k]) / 2 for k in range(3)]
    centro[eixo] = mx[eixo] if sinal > 0 else mn[eixo]
    x, y, _ = pv._projetor()(centro)
    n = len(d.conexoes)
    QTest.mouseClick(pv, Qt.LeftButton, Qt.NoModifier, QPoint(round(x + 3), round(y + 2)))
    espera(3)
    assert len(d.conexoes) == n + 1, "clique na face não criou conexão"
    c = d.conexoes[-1]
    assert c["dir"][eixo] * sinal > 0.99 and math.dist(c["pos"], centro) < 1.0, (c, centro)


def biblioteca(w, c, s, host, linha):
    from tubulacaobim import baixar as BX, cadastro as CD, modelos3d as M3
    meus = c.plug.meus
    c.faixa.setCurrentIndex(3)
    antes_recados = len(recados)

    def guardar(d, nome, tipo, prefixo, funcao=""):
        d.ed_nome.setText(nome)
        d.cb_tipo.setCurrentIndex(d.cb_tipo.findData(tipo))
        d.cb_fun.setCurrentIndex(d.cb_fun.findData(funcao))
        d.ed_pref.setText(prefixo)

    def concluir(d, foto_nome=None):
        espera(6)
        if foto_nome:
            foto(d, foto_nome)
        d.guardar()
        assert d.salvo, recados[antes_recados:]
        espera(8)
        return d.salvo

    # válvula modelada no desenho
    g = caixa_no_desenho(s, (10.0, 10.0, 0.0), (10.3, 10.2, 0.2))
    d = c.guardar_na_biblioteca()
    confere(d is not None, "cadastro abre a partir da seleção")
    espera(8)
    guardar(d, "Válvula especial", "linha", "XV")
    d.sp_massa.setValue(18.5)
    clicar_face(d, 0, -1)
    clicar_face(d, 0, 1)
    valvula = concluir(d, "50-cadastro")
    s.scene.groups.remove(g)
    s.scene.selection.clear()
    confere(abs(valvula["ftf"] - 300) < 1, "peça em linha guardada, face a face 300 mm")
    # instrumento de tomada e suporte
    for nome, tipo, pref, mn, mx, sinal in (
            ("Sensor do usuário", "tomada", "XT", (12.0, 10.0, 0.0), (12.08, 10.08, 0.25), -1),
            ("Berço do usuário", "suporte", "XS", (14.0, 10.0, 0.0), (14.3, 10.2, 0.35), 1)):
        g = caixa_no_desenho(s, mn, mx)
        d = c.guardar_na_biblioteca()
        espera(8)
        guardar(d, nome, tipo, pref)
        clicar_face(d, 2, sinal)
        item = concluir(d)
        s.scene.groups.remove(g)
        s.scene.selection.clear()
        if tipo == "tomada":
            sensor = item
        else:
            berco = item
    nomes_paleta = [c.paleta.arvore.topLevelItem(i).text(0) for i in range(c.paleta.arvore.topLevelItemCount())]
    confere(any("Minha biblioteca" in n for n in nomes_paleta), "paleta lateral mostra «Minha biblioteca»")

    g3 = s.criar_linha([(0, -5000, 1000), (6000, -5000, 1000)])
    tag3 = host.dados(g3)["tag"]

    def l3():
        return next(gr for gr, l in host.linhas_da_cena(s.scene) if l["tag"] == tag3)

    for item, pos in ((valvula, 2000.0), (sensor, 3500.0), (berco, 5000.0)):
        cid = meus.cid(item)
        s.ativar_insercao(cid)
        espera(3)
        confere(s.inserir_peca(l3(), cid, 0, pos, dict(s.opts_peca)), "inserido na linha: " + item["nome"])
        confere(c.plug.V.icone_para(s.tpl, cid) is not None, "miniatura: " + item["nome"])
    ld = host.dados(l3())
    confere(len(ld["modelos"]) == 3, "projeto leva a cópia dos itens usados")

    # equipamento: de um STEP (se houver modelo de teste) ou modelado
    step = RAIZ.parent / "_obra" / "modelos-teste" / "tanque500.step"
    if step.is_file():
        d = CD.importar_arquivo(c, str(step), dict(licenca="CC-BY 3.0", autor="FreeCAD-library", origem="teste"))
        confere(d is not None, "STEP importado (%s)" % recados[antes_recados:])
    else:
        g = caixa_no_desenho(s, (16.0, 10.0, 0.0), (17.0, 11.0, 0.8))
        d = c.guardar_na_biblioteca()
    espera(8)
    guardar(d, "Reservatório 500 L", "equip", "TQ", "tanque")
    i = max(range(len(d.tris)), key=lambda i: sum(p[2] for p in d.tris[i][:3]))
    d.marcar_face(i)
    d.conexoes[0]["dir"] = [0.0, 0.0, 1.0]
    d.preencher_tabela()
    tanque = concluir(d, "51-cadastro-equipamento")
    k = meus.chave(tanque)
    eq = c.plug.E.defaults(k)
    eq.update(x=3000.0, y=-9000.0, z=0.0)
    ge = s.inserir_equip(eq)
    confere(ge is not None, "equipamento próprio inserido")
    from PySide6.QtWidgets import QPushButton
    s.abrir_editor_equip(ge)
    espera(10)
    ed_eq = s.dialogos[-1]
    ed_eq.sp_x.setValue(3500.0)
    ed_eq.sp_e.setValue(1.5)
    ed_eq._aplicar()
    espera(5)
    novo_eq = next(host.dados_eq(gr) for gr, d_ in host.equips_da_cena(s.scene) if d_["tipo"] == k)
    confere(novo_eq["x"] == 3500.0 and novo_eq["escala"] == 1.5 and "modelo" in novo_eq,
            "editar o equipamento próprio (posição e escala)")
    ed_eq.close()
    s.ativar_insercao_equip(k)
    espera(3)

    # janelas que passam pelos itens próprios
    for nome, abrir in (("52-minha-biblioteca", c.minha_biblioteca), ("53-baixar", c.baixar_modelos),
                        ("54-equipamentos-proprios", s.abrir_paleta_equip), ("55-pecas-proprias", s.abrir_paleta),
                        ("_catalogo", s.abrir_catalogo), ("_lm", s.abrir_lm), ("_verificar", s.abrir_verificacao),
                        ("_listas", s.abrir_listas), ("_equipamentos", s.abrir_equipamentos),
                        ("_instrumentos", s.abrir_instrumentos), ("_simulacao", s.abrir_simulacao),
                        ("_editor", lambda: s.abrir_editor(l3())), ("_projeto", lambda: s.abrir_editor_projeto(l3())),
                        ("_fluxo", s.abrir_fluxograma), ("_tags", s.abrir_tags)):
        antes = set(app.topLevelWidgets())
        s.selecionar(l3())
        abrir()
        espera(15)
        novas_j = [x for x in app.topLevelWidgets() if x not in antes and x.isVisible() and isinstance(x, QDialog)]
        confere(novas_j, "com itens próprios abre " + nome)
        if nome == "54-equipamentos-proprios":
            novas_j[-1].escolher(k)
            from PySide6.QtWidgets import QScrollArea
            sc = novas_j[-1].findChild(QScrollArea)
            sc.verticalScrollBar().setValue(sc.verticalScrollBar().maximum())
        if nome == "55-pecas-proprias":
            from PySide6.QtWidgets import QScrollArea
            sc = novas_j[-1].findChild(QScrollArea)
            sc.verticalScrollBar().setValue(sc.verticalScrollBar().maximum())
        if not nome.startswith("_"):
            foto(novas_j[-1], nome)
        for x in novas_j:
            x.close()
        espera(5)
    s.selecionar(l3())
    antes = len(s.scene.compositions)
    s.isometricos()
    espera(15)
    confere(len(s.scene.compositions) == antes + 1, "isométrico com itens próprios")
    c.docks["pal"].raise_()
    c.paleta.busca.setText("usu")
    foto(c.docks["pal"], "56-paleta-biblioteca")
    c.paleta.busca.clear()
    s.scene.selection.clear()
    s.vista("iso")
    c.faixa.setCurrentIndex(3)
    s.viewport.zoom_extents() if hasattr(s.viewport, "zoom_extents") else None
    foto(w, "57-projeto-com-itens")

    # editar grava com identificador novo; duplicar e excluir
    mb = c.minha_biblioteca()
    n0 = len(meus.listar()[0])
    d = CD.CadastroItem(c, item=meus.ler(valvula["id"]))
    d.ed_desc.setText("Válvula especial revisada")
    d.guardar()
    confere(d.salvo and d.salvo["id"] != valvula["id"] and len(meus.listar()[0]) == n0, "editar troca o identificador")
    novo = d.salvo
    d = CD.CadastroItem(c, item=meus.ler(novo["id"]), duplicar=True)
    d.guardar()
    confere(len(meus.listar()[0]) == n0 + 1, "duplicar")
    mb.atualizar()
    alvo = next(mb.lista.topLevelItem(i) for i in range(mb.lista.topLevelItemCount())
                if mb.lista.topLevelItem(i).data(0, Qt.UserRole) == d.salvo["id"])
    mb.lista.setCurrentItem(alvo)
    mb.excluir()
    confere(len(meus.listar()[0]) == n0, "excluir")
    mb.close()
    confere(len(host.dados(l3())["modelos"]) == 3, "a linha antiga continua com o item que usava")

    # STL pede a unidade
    stl = SAIDA / "cubo.stl"
    p = [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)]
    stl.write_text("solid t\n" + "".join(
        "facet normal 0 0 0\nouter loop\n" + "".join("vertex %d %d %d\n" % p[i] for i in f) + "endloop\nendfacet\n"
        for f in ((0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3))) + "endsolid t\n", encoding="ascii")
    d = CD.importar_arquivo(c, str(stl))
    d.cb_un.setCurrentIndex(d.cb_un.findData("m"))
    confere("10000 × 10000 × 10000" in d.l_tam.text(), "unidade do STL: " + d.l_tam.text())
    d.reject()
    c.faixa.setCurrentIndex(0)
    return l3()


def suite_e_assistente(w, c, s, host):
    """Troca com a suíte pela pasta (sem os outros programas instalados) e o assistente do projeto residencial."""
    import zipfile
    from tubulacaobim import assistente as A
    from tubulacaobim import integracao as I
    from tubulacaobim import suite as S
    pasta = S.pasta_de_troca()
    confere(str(pasta).startswith(_perfil), "pasta de troca do teste fica no perfil temporário")
    envios = {p: S.gravar_envio(s.scene, p, "casa teste", pasta) for p in S.PROGRAMAS}
    confere(all(f.is_file() and f.stat().st_size > 1000 for f in envios.values()), "grava a tubulação para os 4 programas")
    confere(envios["ClashBIM"].read_text(encoding="utf-8", errors="ignore").count("IFCBUILDINGELEMENTPROXY(")
            >= len(host.linhas_da_cena(s.scene)), "IFC com um elemento por linha")
    confere(not S.recebidos(pasta), "o que este programa grava não volta como recebido")
    # o EletricaBIM grava «<projeto>-eletrica-<para>.igz»: aqui, um modelo qualquer com esse nome
    eletrica = pasta / "casa-eletrica-TubulacaoBIM.igz"
    eletrica.write_bytes(envios["ArchBIM"].read_bytes())
    ecalc = pasta / "casa.ecalc"
    ecalc.write_text(json.dumps({"versao": 1, "modelo": {"pavimentos": [{
        "nome": "Térreo", "pe_direito": 3.0,
        "pilares": [{"nome": "P1", "x": 0.0, "y": 0.0, "bx": 0.2, "by": 0.4}, {"nome": "P2", "x": 5.0, "y": 0.0, "bx": 0.2, "by": 0.4}],
        "vigas": [{"nome": "V1", "p1": "P1", "p2": "P2", "b": 0.15, "h": 0.5}],
        "lajes": [{"nome": "L1", "x0": 0.0, "y0": 0.0, "x1": 5.0, "y1": 4.0, "h": 0.12}]}]}}), encoding="utf-8")
    g_linha, l_linha = next((g, l) for g, l in host.linhas_da_cena(s.scene) if l["servico"] == "ESG_PVC")
    guid = next(k for k, (g, _t) in S.guids_da_tubulacao(s.scene, host).items() if g is g_linha)
    with zipfile.ZipFile(pasta / "casa.clashbim", "w") as z:
        z.writestr("project.json", json.dumps({"results": {"Hidráulica × Estrutura": [
            {"a_id": guid, "b_id": "0abcdefghijklmnopqrstu", "point": [1, 2, 0], "depth": 0.03, "status": "Novo"}]}}))
    nomes = [f.name for f in S.recebidos(pasta)]
    confere(sorted(nomes) == ["casa-eletrica-TubulacaoBIM.igz", "casa.clashbim", "casa.ecalc"], "recebidos: %s" % nomes)
    antes = len(s.scene.groups)
    for f in (eletrica, ecalc):
        I.trazer(c, f)
        I.trazer(c, f)                               # de novo: troca, não duplica
    confere(len(s.scene.groups) == antes + 2, "elétrica e estrutura entram como um grupo cada")
    for _ in range(2):                               # a segunda vinda da estrutura e a primeira
        s.viewport.history.undo()
    confere(len(s.scene.groups) == antes + 1, "Desfazer tira o recebido")
    for _ in range(2):
        s.viewport.history.redo()
    confere(len(s.scene.groups) == antes + 2, "Refazer devolve")
    envio2 = S.gravar_envio(s.scene, "ArchBIM", "casa teste", pasta)
    from core.scene import Scene
    from formats import igz
    volta = Scene()
    igz.load_into(volta, envio2)
    confere(not any(S._veio_de_fora(g) for g in volta.groups), "o recebido não vai junto no envio")
    choques = S.ler_choques(s.scene, host, pasta / "casa.clashbim")
    confere(len(choques) == 1 and choques[0].tag == l_linha["tag"], "choque do ClashBIM achado na linha %s" % l_linha["tag"])
    antes_j = set(app.topLevelWidgets())
    c.suite_clash()
    espera(15)
    cs = next(x for x in app.topLevelWidgets() if x not in antes_j and isinstance(x, I.CentralSuite))
    confere(cs.lista.count() == 3 and cs.clashes.count() == 1, "central da suíte lista os recebidos")
    cs._tentar(cs._ler_choques)
    cs._ir_ao_choque(0, 0)
    espera(5)
    confere(cs.tab_choques.rowCount() == 1, "central mostra o choque")
    s.vista("iso")
    foto(cs, "66-central-suite")
    cs.close()

    confere(A.ordem_valida(), "assistente: todo antecessor vem antes")
    confere(not c.acoes["ASSISTENTE"].isChecked(), "assistente desligado nos testes")
    c.acoes["ASSISTENTE"].trigger()
    espera(15)
    d = c.dock_assistente
    confere(d.isVisible() and d.isFloating() and c.acoes["ASSISTENTE"].isChecked(), "assistente liga em janela flutuante")
    pa = d.widget()
    pa.atualizar()
    for k in ("loucas", "caixas", "af", "registros", "esgoto", "base"):
        confere(k in pa.feitos, "assistente reconhece o passo feito: " + k)
    confere("verificar" not in pa.feitos and pa.proximo_a_fazer() in ("arquivo", "estrutura", "entrada", "aq"),
            "assistente aponta o próximo (%s)" % pa.proximo_a_fazer())
    pa.ir_para("ventilacao")
    confere("esgoto" in pa.antes.text() and "Verificar" not in pa.antes.text(), "mostra os antecessores")
    pa.ir_para("esgoto")
    confere("ventila" in pa.depois.text().lower(), "mostra os sucessores")
    antes_j = set(app.topLevelWidgets())
    pa.fazer_passo("verificar")
    espera(20)
    for x in [x for x in app.topLevelWidgets() if x not in antes_j and x.isVisible() and isinstance(x, QDialog)]:
        x.close()
    pa.atualizar()
    confere("verificar" in pa.feitos, "passo feito pelo assistente fica marcado")
    d.resize(380, 680)
    foto(d, "67-assistente")
    c.acoes["ASSISTENTE"].trigger()
    espera(10)
    confere(not d.isVisible() and not c.acoes["ASSISTENTE"].isChecked(), "assistente desliga")


def residencial(w, c, s, host):
    """Modalidade residencial: faixa própria, água fria, esgoto, louças e caixas; e a volta ao industrial."""
    from PySide6.QtWidgets import QPushButton
    from tubulacaobim import casca as K
    escolha = []
    jm = K.janela_modalidade(w, "industrial", escolha)
    jm.show()
    espera(10)
    foto(jm, "59-escolha-modalidade")
    next(b for b in jm.findChildren(QPushButton) if "Residencial" in b.text()).click()
    confere(escolha == ["residencial"] and not jm.isVisible(), "janela de abertura escolhe a modalidade")
    c.trocar_modalidade("residencial")
    espera(20)
    confere(c.modo == "residencial" and c.plug.R.residencial(), "troca para residencial")
    confere(not c.faltando, "comandos da faixa residencial existem (%s)" % c.faltando)
    confere(c.faixa.abas() == ["Início", "Água", "Esgoto", "Peças e louças", "Biblioteca", "Calcular", "Documentos",
                               "Integração", "Modelar 3D", "Vista", "Ajuda"], "abas da faixa residencial (%s)" % c.faixa.abas())
    teclas = {}
    for a in w.findChildren(QAction):
        if a.isVisible() and not a.shortcut().isEmpty():
            teclas.setdefault(a.shortcut().toString(), set()).add(a.text().replace("&", ""))
    repetidas = {k: v for k, v in teclas.items() if len(v) > 1}
    novas = {a.shortcut().toString() for a in c.acoes.values() if not a.shortcut().isEmpty()} | {"Ctrl+K"}
    confere(not (set(repetidas) & novas), "atalhos residenciais sem conflito (%s)" % repetidas)
    confere(c.resolver("AF") is c.acoes["AF"] and c.resolver("ESG") is c.acoes["ESG"], "linha de comando residencial")
    s.scene.selection.clear()
    E = c.plug.E
    pecas = []
    for tipo, x, y in (("BACIA", 0.0, 9000.0), ("PIA", 2500.0, 9000.0), ("LAVATORIO", -1500.0, 9000.0),
                       ("CX_GORDURA", 2500.0, 12000.0), ("CX_INSPECAO", 0.0, 12000.0), ("CX_SIFONADA", -1500.0, 10000.0)):
        eq = E.defaults(tipo)
        eq.update(x=x, y=y, z=0.0)
        pecas.append(s.inserir_equip(eq))
    confere(all(g is not None for g in pecas), "louças e caixas inseridas")
    s.usar_servico("AF_PVC")
    af = s.criar_linha([(-2000, 8800, 2000), (3000, 8800, 2000), (3000, 8800, 600)])
    confere(af is not None and host.dados(af)["spec"] == "PVC_5648", "linha de água fria em PVC soldável")
    confere(s.inserir_peca(af, "R_REG_GAVETA", 0, 800.0, dict(s.opts_peca)), "registro de gaveta na água fria")
    s.usar_servico("ESG_PVC")
    es = s.criar_linha([(0, 9300, -300), (0, 12000, -400), (2500, 12000, -450)])
    confere(es is not None and host.dados(es)["spec"] == "PVC_5688", "linha de esgoto em PVC")
    s.vista("iso")
    c.arrumar()
    espera(20)
    foto(w, "60-residencial")
    for i, aba in enumerate(c.faixa.abas()[:6]):
        c.faixa.setCurrentIndex(i)
        espera(4)
        assert c.faixa.grab().save(str(SAIDA / ("faixa-res-%d.png" % i)))
    c.faixa.setCurrentIndex(0)
    for apelido, a in c.acoes.items():
        assert a.icon().pixmap(56, 56).save(str(SAIDA / "ico" / (apelido + ".png"))), apelido
    foto(c.docks["pal"], "61-paletas-residencial")
    for nome, abrir in (("62-inserir-peca-residencial", s.abrir_paleta), ("63-loucas-e-caixas", s.abrir_paleta_equip),
                        ("64-lista-materiais-residencial", s.abrir_lm), ("65-catalogo-residencial", s.abrir_catalogo)):
        antes = set(app.topLevelWidgets())
        abrir()
        espera(15)
        novas_j = [x for x in app.topLevelWidgets() if x not in antes and x.isVisible() and isinstance(x, QDialog)]
        confere(novas_j, "abre a janela " + nome)
        foto(novas_j[-1], nome)
        for x in novas_j:
            x.close()
        espera(5)
    suite_e_assistente(w, c, s, host)
    c.trocar_modalidade("industrial")
    espera(10)
    confere(c.faixa.abas()[1] == "Tubulação" and not c.faltando and c.resolver("tubo") is c.acoes["TUBO"],
            "volta ao industrial")


def main():
    w = M.MainWindow(defer_extensions=True)
    w.resize(1500, 900)
    w.show()
    espera()
    w.load_extensions()
    from tubulacaobim import casca as K
    c = K.montar(w)
    confere(K.montar(w) is c, "montar duas vezes não duplica a tela")
    espera(20)
    s, host = c.s, c.plug.host
    confere(c.barra_faixa.isVisible() and c.barra_comando.isVisible(), "faixa e linha de comando visíveis")

    confere(not c.faltando, "todos os comandos da faixa existem (%s)" % c.faltando)
    confere(c.faixa.abas() == ["Início", "Tubulação", "Equipamentos", "Biblioteca", "Calcular", "Documentos",
                               "Integração", "Modelar 3D", "Vista", "Ajuda"], "abas da faixa")
    teclas = {}
    for a in w.findChildren(QAction):
        if a.isVisible() and not a.shortcut().isEmpty():
            teclas.setdefault(a.shortcut().toString(), set()).add(a.text().replace("&", ""))
    repetidas = {k: v for k, v in teclas.items() if len(v) > 1}
    novas = {a.shortcut().toString() for a in c.acoes.values() if not a.shortcut().isEmpty()} | {"Ctrl+K"}
    confere(not (set(repetidas) & novas), "atalhos sem conflito (%s)" % repetidas)
    confere(w.minimumSizeHint().height() <= 690, "cabe em tela de 768 px (mínimo %d)" % w.minimumSizeHint().height())
    confere(c.resolver("tubo") is c.acoes["TUBO"] and c.resolver("LM") is c.acoes["LM"], "linha de comando: apelido")
    confere(c.resolver("xyzzy") is None, "linha de comando: desconhecido")
    foto(w, "01-tela-inicial")

    from core.paths import user_log_dir
    confere("TubulacaoBIM" in str(user_log_dir()), "pasta de registros própria")
    confere("IngeTrazo" not in c.plug.T.ARQ_USUARIO and "TubulacaoBIM" in c.plug.T.ARQ_USUARIO,
            "tabelas do usuário fora da pasta do programa")

    # ---- projeto de exemplo
    E = c.plug.E
    bomba = E.defaults("BOMBA_CENT" if "BOMBA_CENT" in E.EQUIPAMENTOS else next(k for k in E.EQUIPAMENTOS if "BOMBA" in k))
    bomba.update(x=-2500.0, y=0.0, z=0.0)
    tanque = E.defaults("TANQUE_ATM" if "TANQUE_ATM" in E.EQUIPAMENTOS else next(k for k in E.EQUIPAMENTOS if "TANQUE" in k))
    tanque.update(x=8600.0, y=3000.0, z=0.0, D=2400.0, L=4200.0)
    confere(s.inserir_equip(bomba) is not None and s.inserir_equip(tanque) is not None, "equipamentos inseridos")
    g = s.criar_linha([(0, 0, 1500), (4000, 0, 1500), (4000, 3000, 1500), (4000, 3000, 3500), (7000, 3000, 3500)])
    confere(g is not None, "linha traçada em X, Y e Z")
    tag = host.dados(g)["tag"]

    def linha():
        return next(gr for gr, l in host.linhas_da_cena(s.scene) if l["tag"] == tag)

    for cid, seg, pos in (("GATE", 0, 1200.0), ("CHECK", 0, 2600.0), ("INS_PI", 1, 1500.0), ("SUP_SHOE", 1, 2300.0),
                          ("FLOWMETER", 3, 1500.0)):
        confere(s.inserir_peca(linha(), cid, seg, pos, dict(s.opts_peca)), "peça inserida: " + cid)
    g2 = s.criar_linha([(0, -2500, 800), (3000, -2500, 800), (3000, -2500, 2200)])
    confere(g2 is not None, "segunda linha")
    s.scene.selection.clear()
    s.vista("iso")
    s.viewport.camera.distance *= 1.15
    c.arrumar()
    espera(20)
    foto(w, "02-projeto-iso")
    regioes(w, c)
    for nome in ("planta", "frente"):
        s.vista(nome)
        foto(w, "03-vista-" + nome)
    s.vista("iso")
    for i, aba in enumerate(c.faixa.abas()):
        c.faixa.setCurrentIndex(i)
        espera(4)
        pag = c.faixa.currentWidget().widget()
        direita = max(b.mapTo(c.faixa, b.rect().topRight()).x() for b in pag.findChildren(QToolButton))
        assert c.faixa.grab(QRect(0, 0, min(c.faixa.width(), max(direita + 24, 640)), c.faixa.height())).save(
            str(SAIDA / ("faixa-%d.png" % i)))
    (SAIDA / "ico").mkdir(exist_ok=True)
    for apelido, a in c.acoes.items():
        assert a.icon().pixmap(56, 56).save(str(SAIDA / "ico" / (apelido + ".png"))), apelido
    for comp in c.plug.V.COMPONENTES:
        ic = c.plug.V.icone_para(s.tpl, comp[0])
        if ic is not None:
            ic.pixmap(96, 96).save(str(SAIDA / "ico" / (comp[0] + ".png")))
    c.faixa.setCurrentIndex(0)
    foto(c.docks["pal"], "10-paletas")
    foto(c.docks["nav"], "11-navegador")
    c.docks["linha"].raise_()
    foto(c.docks["linha"], "12-painel-linha")
    c.docks["pal"].raise_()
    confere(c.navegador.arvore.topLevelItem(0).childCount() == 2, "navegador lista as linhas")
    c.paleta.busca.setText("borboleta")
    visiveis = [i for i in range(c.paleta.arvore.topLevelItemCount()) if not c.paleta.arvore.topLevelItem(i).isHidden()]
    confere(len(visiveis) == 1, "busca da paleta")
    c.paleta.busca.clear()

    # ---- janelas do programa
    janelas = [("20-editor-linha", lambda: s.abrir_editor(linha())),
               ("21-editor-projeto", lambda: s.abrir_editor_projeto(linha())),
               ("22-inserir-peca", s.abrir_paleta), ("23-inserir-instrumento", s.abrir_paleta_instr),
               ("24-inserir-equipamento", s.abrir_paleta_equip), ("25-catalogo", s.abrir_catalogo),
               ("26-lista-materiais", s.abrir_lm), ("27-tabelas", s.abrir_tabelas), ("28-tags", s.abrir_tags),
               ("29-listas-pesos", s.abrir_listas), ("30-verificar", s.abrir_verificacao),
               ("31-engenharia", lambda: s.abrir_engenharia(linha())), ("32-simulacao", s.abrir_simulacao),
               ("33-pranchas", s.abrir_pranchas), ("34-fluxograma", s.abrir_fluxograma),
               ("35-equipamentos", s.abrir_equipamentos), ("36-instrumentos", s.abrir_instrumentos),
               ("37-atalhos", c.atalhos), ("38-sobre", c.sobre)]
    for nome, abrir in janelas:
        antes = set(app.topLevelWidgets())
        s.selecionar(linha())
        abrir()
        espera(15)
        novas_j = [x for x in app.topLevelWidgets() if x not in antes and x.isVisible() and isinstance(x, QDialog)]
        confere(novas_j, "abre a janela " + nome)
        foto(novas_j[-1], nome)
        for x in novas_j:
            x.close()
        espera(5)

    # ---- pranchas, isométrico e PDF
    from importlib import import_module
    PR = import_module(c.plug.ui.__package__ + ".pranchas")
    cfg = PR.cfg_padrao()
    comp, avisos = PR.criar_prancha(s.viewport, cfg)
    confere(comp in s.scene.compositions, "prancha criada")
    antes = len(s.scene.compositions)
    s.selecionar(linha())
    s.isometricos()
    espera(20)
    confere(len(s.scene.compositions) == antes + 1, "isométrico criado (%s)" % recados[-1:])
    for folha, nome in ((comp, "40-prancha"), (s.scene.compositions[-1], "41-isometrico")):
        cw = PR.mostrar_no_compositor(w, folha)
        cw.resize(1400, 900)
        espera(40)
        foto(cw.window(), nome)
        pdf = SAIDA / f"{nome}.pdf"
        cw.export_pdf(str(pdf))
        confere(pdf.is_file() and pdf.stat().st_size > 5000, "PDF " + nome)
    cw.window().hide()
    w.show()
    espera(10)

    biblioteca(w, c, s, host, linha)
    w.show()
    espera(10)

    # ---- inverter o fluxo da linha (painel e editor do projeto)
    ui_ = import_module(c.plug.ui.__package__ + ".ui")
    gl = linha()
    pontos = host.dados(gl)["pontos"]
    painel = ui_.Painel(s, grupo_fixo=gl)
    painel.resize(460, 720)
    painel.show()
    painel.atualizar(True)
    painel.b_inverter.click()
    espera(15)
    l1 = host.dados(gl)
    confere(l1["fluxo_inv"] is True and l1["pontos"] == pontos, "painel inverte o fluxo sem mexer no desenho")
    painel.atualizar(True)
    confere("do fim para o P1" in painel.b_inverter.text(), "painel mostra o sentido atual")
    foto(painel, "42-inverter-fluxo")
    painel.close()
    ed = import_module(c.plug.ui.__package__ + ".dialogo_editor")
    antes_j = set(app.topLevelWidgets())
    s.abrir_editor_projeto(gl)
    espera(15)
    pag = next(p for x in app.topLevelWidgets() if x not in antes_j for p in x.findChildren(ed.PaginaLinha))
    pag._inverter_fluxo()
    espera(15)
    confere(host.dados(gl)["fluxo_inv"] is False, "editor do projeto devolve o sentido")
    pag._inverter_fluxo()
    espera(15)
    pag.window().close()
    w.show()
    s.vista("iso")
    foto(w, "43-fluxo-invertido")

    # ---- salvar e reabrir
    from core.scene import Scene
    from formats import igz
    arq = SAIDA / "projeto de exemplo ç.igz"
    igz.save_scene(s.scene, arq)
    outra = Scene()
    igz.load_into(outra, arq)
    confere(sorted(l["tag"] for _, l in host.linhas_da_cena(outra)) ==
            sorted(l["tag"] for _, l in host.linhas_da_cena(s.scene)), "salva e reabre as linhas (caminho com acento)")
    confere(any(l.get("fluxo_inv") for _, l in host.linhas_da_cena(outra)), "salva e reabre o fluxo invertido")
    confere(len(host.equips_da_cena(outra)) == 3 and len(outra.compositions) == len(s.scene.compositions),
            "salva e reabre equipamentos e pranchas")

    residencial(w, c, s, host)

    (SAIDA / "atalhos.txt").write_text("\n".join("%s\t%s" % p for p in c.lista_de_atalhos()), encoding="utf-8")
    print("recados:", recados[:5])
    print("FLUXO OK", flush=True)


try:
    main()
    codigo = 0
except Exception:
    traceback.print_exc()
    codigo = 1
sys.stdout.flush()
sys.stderr.flush()
from tubulacaobim.autoteste import sair  # noqa: E402

sair(codigo)
