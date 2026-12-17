# SPDX-License-Identifier: GPL-3.0-or-later
"""Faixa de opções (adaptada do EletricaBIM): abas com grupos de botões. As cores estão em tema.py."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QFrame, QHBoxLayout, QLabel, QMenu, QScrollArea, QStyle, QTabWidget, QToolButton,
                               QVBoxLayout, QWidget)


class _Rolagem(QScrollArea):
    """A roda do mouse rola a faixa de lado."""

    def wheelEvent(self, evento):
        passo = evento.angleDelta().y() or evento.angleDelta().x()
        barra = self.horizontalScrollBar()
        barra.setValue(barra.value() - passo)
        evento.accept()


class Faixa(QTabWidget):
    def __init__(self):
        super().__init__()
        self.setObjectName("faixa")
        self.setDocumentMode(True)
        # a folga embaixo é da barra de rolagem, para ela não cobrir o nome do grupo
        self.setFixedHeight(112 + self.style().pixelMetric(QStyle.PM_ScrollBarExtent))
        self._linhas = {}
        # o que não cabe na largura também fica num menu fixo à direita
        self.botao_mais = QToolButton(self)
        self.botao_mais.setText("Mais ▾")
        self.botao_mais.setToolTip("Comandos desta aba que não couberam na largura")
        self.botao_mais.setPopupMode(QToolButton.InstantPopup)
        menu = QMenu(self.botao_mais)
        menu.aboutToShow.connect(lambda: (menu.clear(), menu.addActions(self.fora_da_vista())))
        self.botao_mais.setMenu(menu)
        self.setCornerWidget(self.botao_mais, Qt.TopRightCorner)
        self.currentChanged.connect(lambda _: self._ajustar_mais())

    def resizeEvent(self, ev):
        super().resizeEvent(ev)
        self._ajustar_mais()

    def showEvent(self, ev):
        super().showEvent(ev)
        self._ajustar_mais()

    def _ajustar_mais(self):
        QTimer.singleShot(0, self, lambda: self.botao_mais.setVisible(bool(self.fora_da_vista())))

    def fora_da_vista(self) -> list:
        """As ações da aba aberta cujo botão não aparece inteiro."""
        pagina = self.currentWidget()
        if pagina is None:
            return []
        largura = pagina.viewport().width()
        deslocado = pagina.horizontalScrollBar().value()
        saida = []
        for b in pagina.widget().findChildren(QToolButton):
            x = b.mapTo(pagina.widget(), b.rect().topLeft()).x() - deslocado
            if b.defaultAction() and (x < -1 or x + b.width() > largura + 1):
                saida.append((x, b.defaultAction()))
        return [a for _, a in sorted(saida, key=lambda par: par[0])]

    def abas(self) -> list:
        return [self.tabText(i) for i in range(self.count())]

    def grupo(self, aba: str, titulo: str, acoes) -> None:
        if aba not in self._linhas:
            pagina = QWidget(objectName="pagina")
            linha = QHBoxLayout(pagina)
            linha.setContentsMargins(6, 2, 6, 2)
            linha.addStretch(1)
            self._linhas[aba] = linha
            rolagem = _Rolagem()                         # sem isto, a faixa impõe a largura de todos os botões
            rolagem.setFrameShape(QFrame.NoFrame)
            rolagem.setWidgetResizable(True)
            rolagem.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            rolagem.setWidget(pagina)
            self.addTab(rolagem, aba)
        caixa = QWidget()
        v = QVBoxLayout(caixa)
        v.setContentsMargins(4, 0, 4, 0)
        v.setSpacing(0)
        botoes = QHBoxLayout()
        botoes.setSpacing(2)
        for a in acoes:
            b = QToolButton()
            b.setDefaultAction(a)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(28, 28))
            linhas = a.iconText().split("\n")
            b.setMinimumWidth(max(58, max(b.fontMetrics().horizontalAdvance(t) for t in linhas) + 16))
            botoes.addWidget(b)
        v.addLayout(botoes)
        rotulo = QLabel(titulo, objectName="grupo")
        rotulo.setAlignment(Qt.AlignCenter)
        v.addWidget(rotulo)
        linha = self._linhas[aba]
        pos = linha.count() - 1
        linha.insertWidget(pos, caixa)
        traco = QFrame(objectName="traco")
        traco.setFrameShape(QFrame.VLine)
        linha.insertWidget(pos + 1, traco)
