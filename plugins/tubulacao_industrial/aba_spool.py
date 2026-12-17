# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba «Spools» do painel: dimensões dos spools da linha selecionada e comandos para ajustá-las."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDoubleSpinBox, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QPushButton,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import host
from . import modelo as M
from . import spool as S
from .estilo import ed


class AbaSpools(QWidget):
    def __init__(self, painel):
        super().__init__()
        self.p = painel
        self.dados = []
        v = QVBoxLayout(self)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Spool", "Comprimento (mm)", "Peso tubo (kg)", "Tubos retos"])
        self.t.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.t.setSelectionMode(QAbstractItemView.SingleSelection)
        self.t.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.setMinimumHeight(160)
        self.t.itemSelectionChanged.connect(self._escolheu)
        v.addWidget(self.t)
        f = QFormLayout()
        self.sp = ed(QDoubleSpinBox())
        self.sp.setRange(1.0, 200000.0)
        self.sp.setDecimals(0)
        self.sp.setSuffix(" mm")
        self.c_tubo = ed(QComboBox())
        self.c_lado = ed(QComboBox())
        self.c_lado.addItem("o lado do FIM da linha", "fim")
        self.c_lado.addItem("o lado do INÍCIO da linha", "inicio")
        f.addRow("Novo comprimento do spool", self.sp)
        h = QHBoxLayout()
        for d in (-100, -10, -1, 1, 10, 100):
            b = QPushButton("%+d" % d)
            b.clicked.connect(lambda _c=False, d=d: self.sp.setValue(self.sp.value() + d))
            h.addWidget(b)
        f.addRow("", h)
        f.addRow("Tubo que absorve a diferença", self.c_tubo)
        f.addRow("Deslocar", self.c_lado)
        v.addLayout(f)
        self.b = QPushButton("📏 APLICAR DIMENSÃO DO SPOOL")
        self.b.setProperty("acao", "primaria")
        self.b.clicked.connect(self._aplicar)
        v.addWidget(self.b)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        v.addStretch(1)
        self.carregar(None)

    def carregar(self, l):
        atual = self._no()
        self.dados = S.spools(M.analisar(l)) if l is not None and len(l.get("pontos", [])) >= 2 else []
        self.t.setRowCount(len(self.dados))
        for i, (_no, tag, comp, peso, tubos) in enumerate(self.dados):
            for j, txt in enumerate((tag, "%.0f" % comp, "%.1f" % peso, " + ".join("%.0f" % e["length"] for e in tubos))):
                self.t.setItem(i, j, QTableWidgetItem(txt))
        if self.dados:
            self.t.selectRow(next((i for i, d in enumerate(self.dados) if d[0] == atual), 0))
        self._escolheu()

    def _no(self):
        r = self.t.currentRow()
        return self.dados[r][0] if 0 <= r < len(self.dados) else None

    def _escolheu(self):
        r = self.t.currentRow()
        self.c_tubo.clear()
        tubos = self.dados[r][4] if 0 <= r < len(self.dados) else []
        for e in tubos:
            self.c_tubo.addItem("%s — %.0f mm" % (e.get("tag") or "tubo", e["length"]))
        if tubos:
            self.c_tubo.setCurrentIndex(max(range(len(tubos)), key=lambda k: tubos[k]["length"]))
            self.sp.setValue(self.dados[r][2])
        self.b.setEnabled(bool(tubos))

    def _aplicar(self):
        s, g, no = self.p.s, self.p.grupo, self._no()
        if g is None or no is None:
            return
        fixos = [tuple(b["pos"]) for _g, e in s.equips_cache() for b in e.get("bocais", [])]
        try:
            l, filhas = S.ajustar(host.dados(g), no, self.sp.value(), self.c_tubo.currentIndex(),
                                  self.c_lado.currentData(), fixos)
        except ValueError as e:
            self.msg.setText(str(e))
            return
        outras = {d["tag"]: (grp, d) for grp, d in host.linhas_da_cena(s.scene) if grp is not g}
        cmds = [host.cmd_rebuild(g, s.partes_linha(l, g))]
        movidas = []
        while filhas:                               # derivações (e as derivações delas) acompanham o tê
            tag, vet = filhas.pop()
            if tag not in outras:
                continue
            grp, d = outras.pop(tag)
            d["pontos"] = [list(M.add(tuple(q), vet)) for q in d["pontos"]]
            filhas += [(r["tag"], vet) for r in d.get("ramais", []) if r.get("tag")]
            cmds.append(host.cmd_rebuild(grp, s.partes_linha(d, grp), selecionar=False))
            movidas.append(tag)
        erro = host.executar(s.viewport, host.cmd_varios(cmds))
        if erro:
            s.erro(erro)
            return
        s.atualizar()
        self.p.atualizar(forcar=True)
        self.msg.setText("✔ Spool ajustado (Ctrl+Z desfaz).%s Confira as ligações na ponta deslocada." % (
            " Derivações movidas junto: %s." % ", ".join(movidas) if movidas else ""))
