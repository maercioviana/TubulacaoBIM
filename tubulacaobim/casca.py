# SPDX-License-Identifier: GPL-3.0-or-later
"""Monta a tela do TubulacaoBIM sobre a janela principal: faixa, painéis e linha de comando."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QEvent, QObject, QSettings, QSize, QStringListModel, Qt, QTimer, QUrl
from PySide6.QtGui import QAction, QDesktopServices, QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (QApplication, QCompleter, QDialog, QDockWidget, QHBoxLayout, QLabel, QLineEdit, QMessageBox,
                               QPushButton, QScrollArea, QTableWidget,
                               QTableWidgetItem, QToolBar, QVBoxLayout)

from core.paths import app_root

from . import __version__
from . import comandos as C
from .faixa import Faixa
from .icones import icone, imagem_programa
from .paineis import Navegador, PaletaLateral

_PLUGIN = "ingetrazo_plugin_tubulacao_industrial"
_FORA = ("Procurar atualizações…", "Novidades", "Documentação", "Obter mais modelos e texturas…",
         "Desenvolver uma extensão…", "Mostrar barra de tubulação", "Idioma",
         "Assistente de IA", "Assistente de IA…",
         "SKP (.skp)…")


def _plugin():
    m = lambda nome: importlib.import_module(f"{_PLUGIN}.{nome}")
    ui = m("ui")
    return SimpleNamespace(ui=ui, host=m("host"), T=m("tabelas"), E=m("equip"), V=m("visual"), P=m("paleta"),
                           meus=m("meus"), R=m("residencial"))


def _menus(window) -> dict:
    """{«Menu/Submenu/Ação»: QAction} de toda a barra de menus."""
    achados = {}

    def descer(menu, prefixo):
        for a in menu.actions():
            nome = prefixo + a.text().replace("&", "")
            achados.setdefault(nome, a)
            if a.menu():
                descer(a.menu(), nome + "/")

    for a in window.menuBar().actions():
        if a.menu():
            descer(a.menu(), a.text().replace("&", "") + "/")
    return achados


def manual_pdf() -> Path:
    base = Path(sys.executable).parent if getattr(sys, "frozen", False) else app_root()
    return base / "manual" / "Manual_TubulacaoBIM.pdf"


class _CabeNaTela(QObject):
    """Janelas do plugin mais altas que o monitor são reduzidas ao abrir."""

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QDialog):
            tela = obj.screen().availableGeometry()
            if obj.height() > tela.height() - 40 or obj.width() > tela.width():
                obj.resize(min(obj.width(), tela.width()), tela.height() - 40)
                obj.move(max(tela.left(), obj.x()), tela.top())
        return False


_MODOS = (("residencial", "Residencial", "loucas",
           "Água fria (PVC marrom e roscável branco), água quente (CPVC, PP-R, cobre), esgoto e ventilação "
           "(NBR 5626 e NBR 8160), louças, metais e caixas."),
          ("industrial", "Industrial", "tb_tracar",
           "Aço, flanges, válvulas, equipamentos, instrumentos, simulação hidráulica e isométricos."))
_SERV = {"tracar_af": "AF_PVC", "tracar_afr": "AF_ROSCA", "tracar_aq": "AQ_CPVC", "tracar_ppr": "AGUA_QUENTE",
         "tracar_cobre": "AQ_COBRE", "tracar_esg": "ESG_PVC", "tracar_vent": "VENTILACAO", "tracar_pluv": "PLUVIAL"}
_CAIXA = {"caixa_gordura": "CX_GORDURA", "caixa_inspecao": "CX_INSPECAO", "caixa_sifonada": "CX_SIFONADA"}


def escolher_modalidade(pai, atual: str) -> str | None:
    """Janela de abertura: residencial ou industrial. None = fechou sem escolher."""
    escolha = []
    janela_modalidade(pai, atual, escolha).exec()
    return escolha[0] if escolha else None


def janela_modalidade(pai, atual: str, escolha: list) -> QDialog:
    d = QDialog(pai)
    d.setWindowTitle("TubulacaoBIM — modalidade do projeto")
    v = QVBoxLayout(d)
    v.addWidget(QLabel("<h3>Que tipo de projeto você vai fazer?</h3>Dá para trocar depois em Início → Modalidade."))
    h = QHBoxLayout()
    for chave, nome, ic, texto in _MODOS:
        b = QPushButton(icone(ic), "  " + nome)
        b.setIconSize(QSize(48, 48))
        b.setMinimumSize(260, 90)
        b.setToolTip(texto)
        b.setStyleSheet("font-size: 16px; font-weight: bold;")
        b.clicked.connect(lambda _=False, c=chave: (escolha.append(c), d.accept()))
        col = QVBoxLayout()
        col.addWidget(b)
        dica = QLabel(texto)
        dica.setWordWrap(True)
        dica.setMaximumWidth(260)
        col.addWidget(dica)
        col.addStretch(1)
        h.addLayout(col)
        if chave == atual:
            b.setDefault(True)
            b.setFocus()
    v.addLayout(h)
    return d


def _perguntar_ao_abrir() -> bool:
    # o autoteste e os testes sem tela não podem parar numa janela
    return "--autoteste" not in sys.argv and QApplication.platformName() not in ("offscreen", "minimal")


class Casca:
    def __init__(self, window):
        self.window = window
        self.plug = _plugin()
        self.s = next(iter(self.plug.ui._SESSOES.values()))
        self.menus = _menus(window)
        self.faltando = []
        self.acoes = {}                       # apelido -> QAction da faixa
        self.plug.meus.carregar_biblioteca()  # antes das paletas
        self._tirados = []                    # (ação do menu, tecla) cujo atalho a faixa residencial ocupa
        self._na_janela = []
        cfg = QSettings()
        self.modo = os.environ.get("TBIM_MODALIDADE") or cfg.value("modalidade", "industrial")
        if _perguntar_ao_abrir() and not os.environ.get("TBIM_MODALIDADE"):
            self.modo = escolher_modalidade(window, self.modo) or self.modo
            cfg.setValue("modalidade", self.modo)
        self.s.aplicar_modo(self.modo)
        self._faixa()
        self._paineis()
        self._linha_de_comando()
        self._limpar_menus()
        from . import assistente as A
        from . import integracao as I
        self.dock_assistente = A.montar(self)
        self._marcar_assistente()
        if _perguntar_ao_abrir():
            if A.ligado() and self.modo == "residencial":
                QTimer.singleShot(600, lambda: A.alternar(self, True))
            if str(cfg.value(I.CHAVE_PONTE, "0")) == "1":
                QTimer.singleShot(900, lambda: I.ligar_ponte(window, True))
        window.setWindowIcon(QIcon(imagem_programa(256)))
        self._filtro = _CabeNaTela(window)
        QApplication.instance().installEventFilter(self._filtro)

    # ------------------------------------------------------------ comandos
    def _acao(self, rotulo, origem, apelido, nome_icone, atalho, descricao):
        original = None
        if origem.startswith("vista:"):
            executar = lambda n=origem[6:]: self.s.vista(n)
        elif origem.startswith("programa:"):
            executar = getattr(self, origem[9:])
        else:
            original = self.menus.get(origem)
            if original is None:
                self.faltando.append(origem)
                return None
            executar = original.trigger
        a = QAction(rotulo.replace("\n", " "), self.window)
        a.setIconText(rotulo)
        a.setIcon(icone(nome_icone) if nome_icone else original.icon())
        tecla = atalho or (original.shortcut().toString() if original else "")
        a.setToolTip("<b>%s</b>%s<br>%s<br><i>comando: %s</i>" % (
            a.text(), f"  ({tecla})" if tecla else "", descricao, apelido))
        a.setStatusTip(descricao)
        # adiado: vários comandos do plugin abrem janelas modais
        a.triggered.connect(lambda _=False: QTimer.singleShot(0, executar))
        if atalho:
            # no próprio menu quando há ação de origem, para o atalho aparecer lá
            if original is not None:
                original.setShortcut(QKeySequence(atalho))
                original.setShortcutContext(Qt.WindowShortcut)
            else:
                tecla = QKeySequence(atalho)
                for outra in self.menus.values():         # a tecla é desta faixa: o menu cede enquanto ela vale
                    if outra.shortcut() == tecla:
                        self._tirados.append((outra, tecla))
                        outra.setShortcut(QKeySequence())
                a.setShortcut(tecla)
                self.window.addAction(a)
                self._na_janela.append(a)
        self.acoes[apelido] = a
        return a

    def _faixa(self):
        refazer = hasattr(self, "barra_faixa")
        if not refazer:
            for barra in self.window.findChildren(QToolBar):
                barra.hide()
        for a in self._na_janela:
            self.window.removeAction(a)
        for a, tecla in self._tirados:
            a.setShortcut(tecla)
        self._na_janela, self._tirados, self.acoes, self.faltando = [], [], {}, []
        self.faixa = Faixa()
        for aba, grupos in C.faixa(self.modo):
            for grupo, itens in grupos:
                acoes = [a for a in (self._acao(*c) for c in itens) if a is not None]
                if acoes:
                    self.faixa.grupo(aba, grupo, acoes)
        if refazer:
            self._marcar_assistente()
            self.barra_faixa.clear()
            self.barra_faixa.addWidget(self.faixa)
            self.modelo_comandos.setStringList(self._nomes())
            self.linha.setPlaceholderText(self._dica_comando())
            return
        self.barra_faixa = QToolBar("Faixa de comandos", self.window)
        self.barra_faixa.setObjectName("tb_faixa")
        self.barra_faixa.setMovable(False)
        self.barra_faixa.toggleViewAction().setEnabled(False)
        self.barra_faixa.addWidget(self.faixa)
        self.window.addToolBar(Qt.TopToolBarArea, self.barra_faixa)
        self.barra_faixa.show()      # já: o programa-base reempacota as barras e guarda quem está oculta
        self.window.viewport.setMinimumSize(320, 260)      # o original (640×480) não cabe em 768 px

    # ------------------------------------------------------------ painéis
    def _dock(self, titulo, nome, widget, area):
        d = QDockWidget(titulo, self.window)
        d.setObjectName(nome)
        d.setWidget(widget)
        self.window.addDockWidget(area, d)
        return d

    def _paineis(self):
        w = self.window
        d = {x.objectName(): x for x in w.findChildren(QDockWidget)}
        for nome in ("extension_ai", "extension_render_blender", "extension_solid_inspector", "tray_bim",
                     "tray_georef"):
            if nome in d:
                d[nome].hide()
        compositor = self.menus["Arquivo/Compositor de folhas…"].trigger
        self.navegador = Navegador(self.s, self.plug, compositor)
        nav = self._dock("Navegador do projeto", "tb_navegador", self.navegador, Qt.LeftDockWidgetArea)
        if "tray_project_browser" in d:
            d["tray_project_browser"].hide()
        props = d.get("tray_properties")
        if props is not None:
            w.addDockWidget(Qt.LeftDockWidgetArea, props)
            w.splitDockWidget(nav, props, Qt.Vertical)
            props.show()
        for nome in ("tray_layers", "tray_scenes"):
            if nome in d:
                w.addDockWidget(Qt.LeftDockWidgetArea, d[nome])
                w.tabifyDockWidget(nav, d[nome])
        self.paleta = PaletaLateral(self.s, self.plug)
        pal = self._dock("Paletas de peças", "tb_paletas", self.paleta, Qt.RightDockWidgetArea)
        linha = d.get("extension_tubulacao_industrial")
        if linha is not None:
            linha.setWindowTitle("Linha de tubulação")
            rolagem = QScrollArea()          # o painel pede 768 px de altura; com rolagem cabe em qualquer tela
            rolagem.setWidgetResizable(True)
            rolagem.setWidget(linha.widget())
            linha.setWidget(rolagem)
            w.addDockWidget(Qt.RightDockWidgetArea, linha)
            w.tabifyDockWidget(pal, linha)
        self.docks = {"nav": nav, "props": props, "pal": pal, "linha": linha}
        for x, n in ((nav, "lista"), (pal, "catalogo"), (linha, "linha")):
            if x is not None:
                w.set_dock_icon(x, icone(n))

        def arrumar():
            pal.show()
            pal.raise_()
            nav.show()
            nav.raise_()
            tela = w.screen().availableGeometry()
            if not (w.isMaximized() or w.isFullScreen()) and (w.height() > tela.height() - 40 or w.width() > tela.width()):
                w.resize(min(w.width(), tela.width()), tela.height() - 40)
            esq = [x for x in (nav, props) if x is not None]
            w.resizeDocks(esq + [pal], [260] * len(esq) + [400], Qt.Horizontal)
            if props is not None:
                w.resizeDocks([nav, props], [260, 340], Qt.Vertical)

        arrumar()
        QTimer.singleShot(300, arrumar)      # o programa-base reajusta as bandejas depois de abrir
        self.arrumar = arrumar

    # ------------------------------------------------------------ linha de comando
    def _linha_de_comando(self):
        self.linha = QLineEdit()
        self.linha.setPlaceholderText(self._dica_comando())
        self.modelo_comandos = QStringListModel(self._nomes(), self.linha)
        comp = QCompleter(self.modelo_comandos, self.linha)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.linha.setCompleter(comp)
        # adiado: o completador ainda escreve no campo depois do Enter
        self.linha.returnPressed.connect(lambda: QTimer.singleShot(0, self._enter))
        barra = QToolBar("Linha de comando", self.window)
        barra.setObjectName("tb_comando")
        barra.setMovable(False)
        barra.addWidget(QLabel("Comando:"))
        barra.addWidget(self.linha)
        self.window.addToolBar(Qt.BottomToolBarArea, barra)
        barra.show()
        self.barra_comando = barra
        atalho = QShortcut(QKeySequence("Ctrl+K"), self.window)
        atalho.activated.connect(lambda: (self.linha.setFocus(), self.linha.selectAll()))

    def _dica_comando(self):
        ex = "AF, ESG, PECA, EQUIP, LM" if self.modo == "residencial" else "TUBO, PECA, LM, VERIFICAR"
        return "digite um comando (ex.: %s) e Enter — Ctrl+K" % ex

    def _nomes(self):
        return ["%s  —  %s" % (k, a.text()) for k, a in self.acoes.items()]

    # ------------------------------------------------------------ modalidade
    def trocar_modalidade(self, modo: str | None = None):
        modo = modo or escolher_modalidade(self.window, self.modo)
        if not modo or modo == self.modo:
            return
        self.modo = modo
        QSettings().setValue("modalidade", modo)
        self.s.aplicar_modo(modo)
        self._faixa()
        self.paleta.recarregar()
        self.navegador.atualizar()
        self.s.flash("Modalidade %s: comandos, materiais e biblioteca trocados." % modo, 5000)

    # ------------------------------------------------------------ assistente e suíte
    def _marcar_assistente(self):
        a = self.acoes.get("ASSISTENTE")
        d = getattr(self, "dock_assistente", None)
        if a is not None:
            a.setCheckable(True)
            a.setChecked(d is not None and d.isVisible())

    def assistente(self):
        from . import assistente as A
        A.alternar(self)

    def suite(self, aba: str = ""):
        from . import integracao as I
        d = I.CentralSuite(self, aba)
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.show()
        return d

    def suite_archbim(self):
        return self.suite("ArchBIM")

    def suite_eletrica(self):
        return self.suite("EletricaBIM")

    def suite_estrut(self):
        return self.suite("EstrutCALC")

    def suite_clash(self):
        return self.suite("ClashBIM")

    def pasta_troca(self):
        from . import suite as S
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(S.pasta_de_troca())))

    def __getattr__(self, nome):
        # programa:tracar_* e programa:caixa_* da faixa residencial
        if nome in _SERV:
            return lambda: (self.s.usar_servico(_SERV[nome]), self.s.ativar_tracado())
        if nome in _CAIXA:
            return lambda: self.s.ativar_insercao_equip(_CAIXA[nome])
        raise AttributeError(nome)

    def resolver(self, texto: str):
        """A ação para o texto digitado: apelido exato, ou o único nome que o contém."""
        t = texto.split("  —  ")[0].strip()
        if not t:
            return None
        if t.upper() in self.acoes:
            return self.acoes[t.upper()]
        achados = [a for a in self.acoes.values() if t.lower() in a.text().lower()]
        return achados[0] if len(achados) == 1 else None

    def _enter(self):
        texto = self.linha.text()
        if not texto.strip():
            return
        a = self.resolver(texto)
        self.linha.clear()
        if a is None:
            self.s.flash("Comando não reconhecido: %s" % texto, 5000)
            return
        self.window.viewport.setFocus()
        a.trigger()

    # ------------------------------------------------------------ biblioteca do usuário
    def guardar_na_biblioteca(self):
        from . import cadastro
        return cadastro.guardar_selecao(self)

    def importar_modelo(self):
        from . import cadastro
        return cadastro.importar_arquivo(self)

    def minha_biblioteca(self):
        from . import cadastro
        return cadastro.mostrar(self, cadastro.MinhaBiblioteca(self))

    def baixar_modelos(self):
        from . import baixar, cadastro
        return cadastro.mostrar(self, baixar.BaixarModelos(self))

    # ------------------------------------------------------------ menus e ajuda
    def _limpar_menus(self):
        for caminho, a in self.menus.items():
            if caminho.split("/")[-1] in _FORA:
                a.setVisible(False)
                a.setShortcut(QKeySequence())
        sobre = self.menus.get("Ajuda/Sobre o TubulacaoBIM")
        if sobre is not None:
            sobre.triggered.disconnect()
            sobre.triggered.connect(lambda _=False: self.sobre())
        ajuda = next(a.menu() for a in self.window.menuBar().actions() if a.text().replace("&", "") == "Ajuda")
        primeiro = ajuda.actions()[0]
        ajuda.insertActions(primeiro, [self.acoes["MANUAL"], self.acoes["ATALHOS"]])

    def manual(self):
        p = manual_pdf()
        if not p.is_file() or not QDesktopServices.openUrl(QUrl.fromLocalFile(str(p))):
            QMessageBox.warning(self.window, "Manual", "Não foi possível abrir o manual em:\n%s" % p)

    def lista_de_atalhos(self) -> list:
        """[(tecla, comando)] lidos das ações vivas, sem lista escrita à mão."""
        vistos = {}
        for caminho, a in self.menus.items():
            if a.isVisible() and not a.shortcut().isEmpty() and not a.menu():
                vistos.setdefault(a.shortcut().toString(), a.text().replace("&", ""))
        for a in self.acoes.values():
            if not a.shortcut().isEmpty():
                vistos.setdefault(a.shortcut().toString(), a.text())
        vistos["Ctrl+K"] = "Ir para a linha de comando"
        return sorted(vistos.items(), key=lambda p: p[1].lower())

    def atalhos(self):
        d = QDialog(self.window)
        d.setWindowTitle("Atalhos do teclado")
        d.resize(520, 640)
        dados = self.lista_de_atalhos()
        t = QTableWidget(len(dados), 2)
        t.setHorizontalHeaderLabels(["Tecla", "Comando"])
        t.setEditTriggers(QTableWidget.NoEditTriggers)
        for i, (tecla, nome) in enumerate(dados):
            t.setItem(i, 0, QTableWidgetItem(tecla))
            t.setItem(i, 1, QTableWidgetItem(nome))
        t.horizontalHeader().setStretchLastSection(True)
        v = QVBoxLayout(d)
        v.addWidget(t)
        d.setAttribute(Qt.WA_DeleteOnClose)
        d.show()
        return d

    def sobre(self):
        caixa = QMessageBox(self.window)
        caixa.setWindowTitle("Sobre o TubulacaoBIM")
        caixa.setIconPixmap(imagem_programa(96))
        from core.version import __version__ as base
        caixa.setText(
            f"<h3>TubulacaoBIM {__version__}</h3>Projeto de tubulação industrial e de instalações hidrossanitárias "
            "residenciais (água fria, água quente e esgoto).<br><br>"
            f"Baseado no <b>IngeTrazo {base}</b>, © 2026 Marco Sumari Tellez e colaboradores "
            "(github.com/tuxiasumari/ingetrazo).<br>Software livre, GPL-3.0-or-later, sem qualquer garantia. "
            "O código-fonte acompanha a instalação.<br><br><b>Valores de tabelas e cálculos são de referência:</b> "
            "confira com a norma e o fabricante antes de fabricar.")
        caixa.setAttribute(Qt.WA_DeleteOnClose)
        caixa.show()
        return caixa


def montar(window) -> Casca:
    if getattr(window, "_casca", None) is not None:
        return window._casca
    casca = Casca(window)
    window._casca = casca
    if casca.faltando:
        import logging
        logging.getLogger("tubulacaobim").error("comandos sem ação de origem: %s", casca.faltando)
    return casca
