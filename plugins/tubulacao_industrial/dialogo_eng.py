# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogo «Engenharia da linha»: dados de projeto, memória de cálculo (B31.3, classe, hidráulica,
flexibilidade), spools, soldas de campo e oficina, lista de cortes e exportações (TXT e PCF)."""
from __future__ import annotations

import logging

from PySide6.QtGui import QFont
from PySide6.QtWidgets import (
    QAbstractItemView, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
    QLabel, QPlainTextEdit, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import calc_eng as CE
from . import engenharia as E
from . import host
from . import modelo as M
from . import pcf as PCF
from . import tabelas as T
from .estilo import ESTILO, banner, calc, ed, legenda

log = logging.getLogger(__name__)


def _spin(lo, hi, val, suf, dec=2, passo=1.0):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(passo)
    s.setSuffix(suf)
    s.setValue(val)
    return ed(s)


def _tabela(cols):
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
    t.verticalHeader().setVisible(False)
    return t


def _cel(t, i, j, txt):
    t.setItem(i, j, QTableWidgetItem(str(txt)))


class DialogoEngenharia(QDialog):
    def __init__(self, sessao, grupo, parent=None):
        super().__init__(parent)
        self.s, self.grupo = sessao, grupo
        l = host.dados(grupo)
        self.l0 = l
        self.setWindowTitle("Engenharia da linha %s" % l["tag"])
        self.resize(780, 760)
        self.setStyleSheet(ESTILO)
        self._c = None
        lay = QVBoxLayout(self)
        lay.addWidget(banner("⚙  ENGENHARIA DA LINHA %s — espessura ASME B31.3, classe de flange, hidráulica, pesos, "
                             "flexibilidade, spools e soldas de campo. Valores de REFERÊNCIA para pré-projeto." % l["tag"],
                             "edicao"))
        lay.addWidget(legenda())
        abas = QTabWidget()
        lay.addWidget(abas, 1)

        # ---------------------------------------------------------- aba cálculo
        w1 = QWidget()
        v1 = QVBoxLayout(w1)
        f = QFormLayout()
        self.c_mat = ed(QComboBox())
        fam = M._fam(l)
        alvo = {"aco": "fer", "inox": "aus"}.get(fam)
        for k, m in E.MATERIAIS.items():
            if alvo and m["fam"] == alvo:
                self.c_mat.addItem(m["nome"], k)
        mk = M.mat_eng(l)
        if mk:
            i = self.c_mat.findData(mk)
            self.c_mat.setCurrentIndex(max(i, 0))
        else:
            self.c_mat.addItem("Material sem cálculo B31.3 (somente hidráulica e pesos)", None)
            self.c_mat.setEnabled(False)
        self.k_p = _spin(0.0, 500.0, l["p_bar"], " bar(g)", 2, 1.0)
        self.k_t = _spin(-200.0, 600.0, l["t_c"], " °C", 0, 10.0)
        self.k_c = _spin(0.0, 20.0, l["corr"], " mm", 2, 0.25)
        self.c_fl = ed(QComboBox())
        self.c_fl.addItem("Personalizado", None)
        for k in E.FLUIDOS:
            self.c_fl.addItem(k.replace("_", " "), k)
        self.c_fl.currentIndexChanged.connect(self._ao_fluido)
        self.k_q = _spin(0.0, 1e6, l["vazao"], " m³/h", 2, 5.0)
        self.k_rho = _spin(1.0, 3000.0, l["rho"], " kg/m³", 1, 10.0)
        self.k_mu = _spin(0.001, 1e5, l["mu"], " cP", 3, 0.5)
        self.k_is = _spin(0.0, 400.0, l["isol_mm"], " mm", 0, 10.0)
        f.addRow("Material (norma)", self.c_mat)
        f.addRow("Pressão de projeto", self.k_p)
        f.addRow("Temperatura de projeto", self.k_t)
        f.addRow("Sobreespessura (corrosão + erosão + rosca)", self.k_c)
        f.addRow("Fluido (preenche ρ e μ)", self.c_fl)
        f.addRow("Vazão", self.k_q)
        f.addRow("Massa específica", self.k_rho)
        f.addRow("Viscosidade dinâmica", self.k_mu)
        f.addRow("Isolamento térmico", self.k_is)
        v1.addLayout(f)
        self.txt = QPlainTextEdit()
        self.txt.setReadOnly(True)
        fn = QFont("Consolas")
        fn.setStyleHint(QFont.Monospace)
        self.txt.setFont(fn)
        v1.addWidget(self.txt, 1)
        abas.addTab(w1, "Projeto e cálculo")

        # ---------------------------------------------------------- aba spools
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        f2 = QFormLayout()
        self.k_sp = _spin(0.0, 50000.0, l["max_spool"], " mm", 0, 500.0)
        self.k_gap = _spin(0.0, 10.0, l["gap"], " mm", 1, 0.5)
        self.k_ex = _spin(0.0, 500.0, l["extra_campo"], " mm", 0, 10.0)
        f2.addRow("Comprimento máximo do spool (0 = linha inteira)", self.k_sp)
        f2.addRow("Abertura de raiz (descontada em cada solda)", self.k_gap)
        f2.addRow("Sobremetal de campo (por extremidade de solda de campo)", self.k_ex)
        v2.addLayout(f2)
        self.l_res = calc("")
        v2.addWidget(self.l_res)
        self.t_sp = _tabela(["Spool", "Comprimento (m)", "Peso do tubo (kg)"])
        self.t_cut = _tabela(["Peça", "Spool", "DN", "Teórico (mm)", "Corte (mm)"])
        v2.addWidget(QLabel("Spools"))
        v2.addWidget(self.t_sp, 1)
        v2.addWidget(QLabel("Lista de cortes (tubos)"))
        v2.addWidget(self.t_cut, 2)
        abas.addTab(w2, "Spools, soldas e cortes")

        self.l_msg = QLabel("")
        self.l_msg.setWordWrap(True)
        lay.addWidget(self.l_msg)
        bot = QHBoxLayout()
        b = QPushButton("⚙ CALCULAR")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self._calcular)
        ba = QPushButton("Aplicar série calculada")
        ba.setToolTip("Troca a série/schedule da linha pela menor que atende à pressão, temperatura e corrosão")
        ba.clicked.connect(self._aplicar_serie)
        bs = QPushButton("Salvar dados na linha")
        bs.clicked.connect(self._salvar)
        bt = QPushButton("Memória (TXT)…")
        bt.clicked.connect(self._txt)
        bp = QPushButton("Exportar PCF…")
        bp.setToolTip("Piping Component File para o Isogen / Smart Isometrics")
        bp.clicked.connect(self._pcf)
        bf = QPushButton("Fechar")
        bf.clicked.connect(self.close)
        for x in (b, ba, bs, bt, bp):
            bot.addWidget(x)
        bot.addStretch(1)
        bot.addWidget(bf)
        lay.addLayout(bot)
        self._calcular()

    # ------------------------------------------------------------------ lógica
    def _ao_fluido(self):
        k = self.c_fl.currentData()
        if k:
            self.k_rho.setValue(E.FLUIDOS[k][0])
            self.k_mu.setValue(E.FLUIDOS[k][1])

    def _ler(self):
        l = host.dados(self.grupo)
        k = self.c_mat.currentData()
        if k:
            l["mat_key"] = k
        l.update(p_bar=self.k_p.value(), t_c=self.k_t.value(), corr=self.k_c.value(), vazao=self.k_q.value(),
                 rho=self.k_rho.value(), mu=self.k_mu.value(), isol_mm=self.k_is.value(),
                 max_spool=self.k_sp.value(), gap=self.k_gap.value(), extra_campo=self.k_ex.value())
        return l

    def _msg(self, txt, erro=False):
        self.l_msg.setStyleSheet("color: %s;" % ("#e05555" if erro else "#4aa86a"))
        self.l_msg.setText(txt)

    def _calcular(self):
        try:
            l = self._ler()
            a = M.analisar(l)
            c = CE.calcular(l, a)
            if c is None:
                self.txt.setPlainText("A linha precisa de pelo menos 2 pontos.")
                return
            self._c, self._a, self._l = c, a, l
            self.txt.setPlainText(c["txt"])
            self._preenche_spools(a)
            av = c["r"].get("avisos", [])
            self._msg("; ".join(av) if av else "Sem avisos.", bool(av))
        except Exception as e:  # noqa: BLE001
            log.exception("engenharia")
            self._msg(str(e), True)

    def _preenche_spools(self, a):
        sp = a.get("spools", [])
        self.t_sp.setRowCount(len(sp))
        for i, s in enumerate(sp):
            _cel(self.t_sp, i, 0, s["tag"])
            _cel(self.t_sp, i, 1, "%.2f" % (s["length"] / 1000.0))
            _cel(self.t_sp, i, 2, "%.1f" % s["weight"])
        ct = a.get("cortes", [])
        self.t_cut.setRowCount(len(ct))
        for i, c in enumerate(ct):
            _cel(self.t_cut, i, 0, c["peca"] or "TB%02d" % (i + 1))
            _cel(self.t_cut, i, 1, "SP%d" % c["spool"])
            _cel(self.t_cut, i, 2, c["dn"])
            _cel(self.t_cut, i, 3, "%.0f" % c["comp"])
            _cel(self.t_cut, i, 4, "%.0f" % c["corte"])
        fw = a.get("soldas_campo", 0)
        tot = len(a.get("soldas_info", []))
        self.l_res.setText("Soldas: %d de oficina · %d de campo · %d spool(s)" % (tot - fw, fw, len(sp)))

    def _aplicar_serie(self):
        if not self._c or not self._c.get("escolhida"):
            self._msg("Nenhuma série disponível atende aos dados de projeto.", True)
            return
        l = self._ler()
        l["serie"] = self._c["escolhida"][0]
        if self.s.aplicar(self.grupo, l):
            self._msg("Série da linha alterada para %s." % l["serie"])
            self._calcular()

    def _salvar(self):
        if self.s.aplicar(self.grupo, self._ler()):
            self._msg("Dados de engenharia gravados na linha.")

    def _txt(self):
        if not self._c:
            return
        nome, _ = QFileDialog.getSaveFileName(self, "Memória de cálculo", "memoria_%s.txt" % self._l["tag"],
                                              "Texto (*.txt)")
        if nome:
            with open(nome, "w", encoding="utf-8") as f:
                f.write(self._c["txt"])
            self._msg("Memória gravada em %s" % nome)

    def _pcf(self):
        if not self._c:
            return
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar PCF", "%s.pcf" % self._l["tag"], "PCF (*.pcf)")
        if nome:
            PCF.escrever([(self._l, self._a)], nome)
            self._msg("PCF gravado em %s" % nome)
