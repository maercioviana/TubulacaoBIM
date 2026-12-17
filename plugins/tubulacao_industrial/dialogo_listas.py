# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela das listas de projeto (linhas, válvulas, soldas, suportes, bocais, spools) com exportação CSV."""
from __future__ import annotations

import logging

from PySide6.QtWidgets import QDialog, QFileDialog, QHBoxLayout, QLabel, QPushButton, QTabWidget, QVBoxLayout

from . import listas as LS
from .dialogo_sim import _linhas, _tabela
from .estilo import ESTILO, banner

log = logging.getLogger(__name__)


class DialogoListas(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Listas de projeto, pesos e centro de gravidade")
        self.resize(1180, 640)
        self.setStyleSheet(ESTILO)
        v = QVBoxLayout(self)
        v.addWidget(banner("📋  LISTAS DE PROJETO — pesos e centro de gravidade consideram TUBO e CONEXÕES soldadas "
                           "(sem flanges, válvulas, isolamento e equipamentos)."))
        self.listas = LS.gerar([l for _g, l in sessao.linhas_cache()], [e for _g, e in sessao.equips_cache()])
        abas = QTabWidget()
        for nome, (cab, linhas) in self.listas.items():
            t = _tabela(cab)
            _linhas(t, linhas)
            abas.addTab(t, "%s (%d)" % (nome, len(linhas) - (1 if linhas and linhas[-1][0] == "TOTAL" else 0)))
        v.addWidget(abas, 1)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        h = QHBoxLayout()
        b = QPushButton("⤓ EXPORTAR TODAS (CSV para Excel)…")
        b.setProperty("acao", "primaria")
        b.clicked.connect(lambda _c=False: self._exportar())
        h.addWidget(b)
        h.addStretch(1)
        f = QPushButton("Fechar")
        f.clicked.connect(self.close)
        h.addWidget(f)
        v.addLayout(h)

    def _exportar(self):
        pasta = QFileDialog.getExistingDirectory(self, "Pasta para as listas")
        if not pasta:
            return
        try:
            arqs = LS.exportar_csv(self.listas, pasta)
        except OSError as e:
            log.exception("listas: exportar")
            self.msg.setText("Não foi possível gravar (arquivo aberto no Excel?): %s" % e)
            return
        self.msg.setText("✔ %d arquivos gravados em %s" % (len(arqs), pasta))
