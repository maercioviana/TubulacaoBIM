# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogo do fluxograma esquemático."""
from __future__ import annotations

import logging

from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QFileDialog, QFormLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QVBoxLayout,
)

from . import fluxograma as FX
from . import pranchas as PR
from .estilo import ESTILO, banner, ed, legenda

log = logging.getLogger(__name__)


class DialogoFluxograma(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Fluxograma esquemático")
        self.resize(640, 520)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        lay.addWidget(banner("🗺  FLUXOGRAMA ESQUEMÁTICO — gerado do desenho: equipamentos, linhas (no sentido do fluxo), "
                             "tês, válvulas, reduções e instrumentos, em uma prancha do compositor.", "nova"))
        lay.addWidget(legenda())
        f = QFormLayout()
        self.e_nome = ed(QLineEdit())
        self.e_nome.setPlaceholderText("Fluxograma")
        self.e_num = ed(QLineEdit("FL-01"))
        self.c_fmt = ed(QComboBox())
        self.c_fmt.addItem("Automático")
        self.c_fmt.addItems([x for x in PR.formatos() if x != PR.PERSONALIZADO])
        f.addRow("Nome da prancha", self.e_nome)
        f.addRow("Nº do desenho", self.e_num)
        f.addRow("Formato (paisagem)", self.c_fmt)
        lay.addLayout(f)
        self.k_v = ed(QCheckBox("Válvulas"))
        self.k_i = ed(QCheckBox("Instrumentos (balões ISA 5.1)"))
        self.k_r = ed(QCheckBox("Reduções"))
        self.k_c = ed(QCheckBox("Linhas coloridas pelo serviço (NBR 6493)"))
        self.k_d = ed(QCheckBox("Diâmetro e serviço sob a tag de cada linha"))
        self.k_l = ed(QCheckBox("Legenda (serviços e símbolos usados)"))
        self.k_t = ed(QCheckBox("Carimbo (o mesmo modelo salvo em Pranchas)"))
        for k in (self.k_v, self.k_i, self.k_r, self.k_c, self.k_d, self.k_l, self.k_t):
            k.setChecked(True)
            lay.addWidget(k)
        nota = QLabel("O fluxograma é esquemático (sem escala). Tags que ainda não existem recebem uma tag provisória "
                      "na folha; use <i>Completar tags</i> no painel para gravá-las no desenho. O formato Automático "
                      "escolhe o menor papel em que tudo fica legível.")
        nota.setWordWrap(True)
        lay.addWidget(nota)
        lay.addStretch(1)
        self.l_msg = QLabel("")
        self.l_msg.setWordWrap(True)
        lay.addWidget(self.l_msg)
        bot = QHBoxLayout()
        b = QPushButton("🗺 GERAR FLUXOGRAMA")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self._gerar)
        bd = QPushButton("Exportar DXF…")
        bd.clicked.connect(self._dxf)
        bf = QPushButton("Fechar")
        bf.clicked.connect(self.close)
        bot.addWidget(b)
        bot.addWidget(bd)
        bot.addStretch(1)
        bot.addWidget(bf)
        lay.addLayout(bot)

    def _opts(self):
        return dict(nome=self.e_nome.text().strip() or "Fluxograma", numero=self.e_num.text().strip() or "FL-01",
                    formato=self.c_fmt.currentText(), valvulas=self.k_v.isChecked(), instrumentos=self.k_i.isChecked(),
                    reducoes=self.k_r.isChecked(), cores=self.k_c.isChecked(), detalhe=self.k_d.isChecked(),
                    legenda=self.k_l.isChecked(), carimbo=self.k_t.isChecked())

    def _msg(self, txt, erro=False):
        self.l_msg.setStyleSheet("color: %s;" % ("#e05555" if erro else "#4aa86a"))
        self.l_msg.setText(txt)

    def _gerar(self):
        try:
            comp, av = FX.criar_folha(self.s.viewport, self.s, self._opts())
            PR.mostrar_no_compositor(self.s.janela, comp)
            self._msg("Fluxograma criado em “%s” (%s). %s" % (comp.name, comp.paper, " ".join(av)))
        except Exception as e:  # noqa: BLE001
            log.exception("fluxograma")
            self._msg(str(e), True)

    def _dxf(self):
        arq, _ = QFileDialog.getSaveFileName(self, "Exportar DXF", "fluxograma.dxf", "DXF (*.dxf)")
        if not arq:
            return
        try:
            n = FX.exportar_dxf(self.s, self._opts(), arq)
            self._msg("DXF gravado em %s (%d elementos)." % (arq, n))
        except Exception as e:  # noqa: BLE001
            log.exception("fluxograma dxf")
            self._msg(str(e), True)
