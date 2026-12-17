# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela da simulação hidráulica em regime permanente: dados de operação (caramelo) e resultados."""
from __future__ import annotations

import json
import logging
import os

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout,
)

from . import rede as R
from .tabelas import DADOS
from .estilo import ESTILO, banner, ed

log = logging.getLogger(__name__)
ARQ = os.path.join(DADOS, "simulacao.json")


def _spin(v, lo, hi, suf, dec=2):
    s = ed(QDoubleSpinBox())
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSuffix(suf)
    s.setValue(v)
    return s


def _tabela(cols):
    t = QTableWidget(0, len(cols))
    t.setHorizontalHeaderLabels(cols)
    t.setEditTriggers(QTableWidget.NoEditTriggers)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.horizontalHeader().setStretchLastSection(True)
    t.verticalHeader().setVisible(False)
    return t


def _linhas(t, dados):
    t.setRowCount(len(dados))
    for i, r in enumerate(dados):
        for j, v in enumerate(r):
            t.setItem(i, j, QTableWidgetItem(str(v)))


def _n(v, fmt="%.2f"):
    return "—" if v is None else fmt % v


class DialogoSimulacao(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Simulação hidráulica — regime permanente")
        self.resize(1040, 760)
        self.setStyleSheet(ESTILO)
        self.cfg = R.cfg_padrao()
        try:
            with open(ARQ, encoding="utf-8") as f:
                self.cfg.update(json.load(f))
        except (OSError, ValueError):
            pass
        v = QVBoxLayout(self)
        v.addWidget(banner("💧  SIMULAÇÃO HIDRÁULICA (líquido, regime permanente). Informe a operação em caramelo e "
                           "clique SIMULAR. Resultado de estudo: confira antes de decidir.", "nova"))
        h = QHBoxLayout()
        self.rho = _spin(self.cfg["rho"], 1, 20000, " kg/m³", 0)
        self.mu = _spin(self.cfg["mu"], 0.01, 100000, " cP")
        self.temp = _spin(self.cfg["t"], 0, 150, " °C", 0)
        for rot, w in (("Densidade", self.rho), ("Viscosidade", self.mu), ("Temperatura (água, p/ NPSH)", self.temp)):
            h.addWidget(QLabel(rot))
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
        self.abas = QTabWidget()
        v.addWidget(self.abas, 1)
        self.te = {}
        for k, nome, cols in (("bombas", "Bombas", ["Bomba", "Ligada", "Vazão nominal", "Altura nominal"]),
                              ("tanques", "Vasos e tanques", ["Equipamento", "Nível acima da base", "Pressão do gás"]),
                              ("contornos", "Pontas livres", ["Linha : ponta", "Condição", "Pressão"]),
                              ("valvulas", "Válvulas", ["Válvula", "Abertura"])):
            self.te[k] = _tabela(cols)
            self.abas.addTab(self.te[k], nome)
        self.t_tr = _tabela(["Linha / trecho", "De", "Para", "Vazão m³/h", "Veloc. m/s", "Perda m", "P início bar",
                             "P fim bar"])
        self.t_bo = _tabela(["Bomba", "Estado", "Vazão m³/h", "Altura m", "P sucção bar", "P descarga bar", "NPSH disp. m"])
        self.t_in = _tabela(["Instrumento", "Leitura simulada"])
        self.t_av = _tabela(["Nível", "Mensagem"])
        for w, nome in ((self.t_tr, "▶ Trechos"), (self.t_bo, "▶ Bombas"), (self.t_in, "▶ Instrumentos"),
                        (self.t_av, "▶ Avisos")):
            self.abas.addTab(w, nome)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        self.k_3d = ed(QCheckBox("Mostrar no modelo 3D (vazões, velocidades, pressões, válvulas e bombas)"))
        self.k_3d.setChecked(True)
        self.k_3d.toggled.connect(lambda _v: self.simular(False))
        self.k_vivo = ed(QCheckBox("Operação ao vivo: recalcular a cada mudança"))
        self.k_vivo.setChecked(True)
        self.atraso = QTimer(self)                    # junta várias mudanças em um cálculo só
        self.atraso.setSingleShot(True)
        self.atraso.setInterval(350)
        self.atraso.timeout.connect(lambda: self.simular(False))
        v.addWidget(self.k_3d)
        v.addWidget(self.k_vivo)
        for w in (self.rho, self.mu, self.temp):
            w.valueChanged.connect(self._mudou)
        v.addWidget(self.msg)
        h = QHBoxLayout()
        b = QPushButton("▶ SIMULAR")
        b.setProperty("acao", "primaria")
        b.clicked.connect(lambda _c=False: self.simular())
        h.addWidget(b)
        bt = QPushButton("⏱ SIMULAÇÃO NO TEMPO (NÍVEIS, ALARMES, CONTROLE)…")
        bt.clicked.connect(lambda _c=False: self._no_tempo())
        h.addWidget(bt)
        h.addStretch(1)
        f = QPushButton("Fechar")
        f.clicked.connect(self.close)
        h.addWidget(f)
        v.addLayout(h)
        self.w = {}
        try:
            self._entradas(R.montar(*self._modelo(), self.cfg))
            self.msg.setText("Confira os dados de operação nas quatro primeiras abas.")
        except Exception as e:  # noqa: BLE001
            log.exception("simulação: montar")
            self.msg.setText(str(e))

    def _modelo(self):
        return [l for _g, l in self.s.linhas_cache()], [e for _g, e in self.s.equips_cache()]

    def _entradas(self, rede):
        e = rede.entradas
        self.w = {k: {} for k in e}
        for k, t in self.te.items():
            t.setRowCount(len(e[k]))
            for i, (tag, val) in enumerate(sorted(e[k].items())):
                t.setItem(i, 0, QTableWidgetItem(tag))
                if k == "bombas":
                    c = QCheckBox("ligada")
                    c.setChecked(val["ligada"])
                    ws = [c, _spin(val["q"], 0.1, 100000, " m³/h", 1), _spin(val["h"], 0.1, 3000, " mca", 1)]
                elif k == "tanques":
                    ws = [_spin(val["nivel"], 0, 200, " m"), _spin(val["bar"], -1, 400, " bar")]
                elif k == "contornos":
                    c = ed(QComboBox())
                    c.addItem("Pressão conhecida (0 = atmosfera)", "pressao")
                    c.addItem("Fechada", "fechado")
                    c.setCurrentIndex(c.findData(val["tipo"]))
                    ws = [c, _spin(val["bar"], -1, 400, " bar")]
                else:
                    ws = [_spin(val, 0, 100, " %", 0)]
                for j, w in enumerate(ws, 1):
                    t.setCellWidget(i, j, w)
                    sinal = w.toggled if isinstance(w, QCheckBox) else (
                        w.currentIndexChanged if isinstance(w, QComboBox) else w.valueChanged)
                    sinal.connect(self._mudou)
                self.w[k][tag] = ws
            t.resizeRowsToContents()

    def _ler(self):
        self.cfg.update(rho=self.rho.value(), mu=self.mu.value(), t=self.temp.value())
        for tag, w in self.w.get("bombas", {}).items():
            self.cfg["bombas"][tag] = dict(ligada=w[0].isChecked(), q=w[1].value(), h=w[2].value())
        for tag, w in self.w.get("tanques", {}).items():
            self.cfg["tanques"][tag] = dict(nivel=w[0].value(), bar=w[1].value())
        for tag, w in self.w.get("contornos", {}).items():
            self.cfg["contornos"][tag] = dict(tipo=w[0].currentData(), bar=w[1].value())
        for tag, w in self.w.get("valvulas", {}).items():
            self.cfg["valvulas"][tag] = w[0].value()

    def _no_tempo(self):
        from .dialogo_din import DialogoDinamica
        self._ler()
        try:
            d = DialogoDinamica(self.s, self.cfg, self)       # o mesmo cfg: operação definida aqui
        except Exception as e:  # noqa: BLE001
            log.exception("simulação no tempo: abrir")
            self.msg.setText(str(e))
            return
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.k_vivo.setChecked(False)
        d.show()

    def _mudou(self, *_a):
        if self.k_vivo.isChecked():
            self.atraso.start()

    def _no_modelo(self, dados):
        self.s.sim = dados
        self.s.viewport.update()

    def closeEvent(self, ev):
        self.atraso.stop()
        self._no_modelo(None)
        super().closeEvent(ev)

    def simular(self, trocar_aba=True):
        self._ler()
        try:
            with open(ARQ, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
        except OSError:
            log.exception("simulação: salvar")
        try:
            rede, r = R.simular(*self._modelo(), self.cfg)
        except Exception as e:  # noqa: BLE001
            log.exception("simulação")
            self.msg.setText(str(e))
            self._no_modelo(None)
            for t in (self.t_tr, self.t_bo, self.t_in, self.t_av):
                t.setRowCount(0)
            return
        _linhas(self.t_tr, [(x["tag"], x["de"], x["para"], _n(x["q"], "%.1f"), _n(x["v"]), _n(x["perda"]), _n(x["p1"]),
                             _n(x["p2"])) for x in r["trechos"] if x["tipo"] != "bomba"])
        _linhas(self.t_bo, [(b["tag"], "ligada" if b["ligada"] else "desligada", _n(b["q"], "%.1f"), _n(b["h"], "%.1f"),
                             _n(b["psuc"]), _n(b["pdesc"]), _n(b["npsh"], "%.1f")) for b in r["bombas"]])
        _linhas(self.t_in, r["instrumentos"])
        ordem = {"erro": 0, "aviso": 1, "info": 2}
        av = sorted(r["avisos"], key=lambda a: ordem[a[0]])
        _linhas(self.t_av, av)
        n = sum(1 for a in av if a[0] == "erro")
        self.msg.setText("%s %d trecho(s), %d bomba(s). %d erro(s) e %d outro(s) aviso(s)." % (
            "✔ Calculado:" if r["convergiu"] else "✖ NÃO convergiu:", len(r["trechos"]), len(r["bombas"]), n, len(av) - n))
        self._no_modelo((rede, r) if self.k_3d.isChecked() else None)
        if trocar_aba is not False:
            self.abas.setCurrentWidget(self.t_av if n else self.t_tr)
