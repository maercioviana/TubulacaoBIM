# SPDX-License-Identifier: GPL-3.0-or-later
"""Janela da simulação no tempo: alarmes de nível, comandos automáticos, gráfico, eventos e linha do tempo no 3D."""
from __future__ import annotations

import json
import logging

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QPushButton, QSlider, QTabWidget, QVBoxLayout, QWidget,
)

from . import dinamica as D
from . import rede as R
from .dialogo_sim import ARQ, _linhas, _spin, _tabela
from .estilo import ESTILO, banner, ed

log = logging.getLogger(__name__)
CORES = ("#3d8bff", "#28be5a", "#c98a4b", "#e03232", "#a45ee5", "#17b5b5")


def _hms(s):
    return "%d:%02d:%02d" % (s // 3600, s % 3600 // 60, s % 60)


class Grafico(QWidget):
    """Dois quadros: nível dos tanques (% da altura) e vazão das bombas (m³/h), com cursor de tempo."""

    def __init__(self):
        super().__init__()
        self.t, self.quadros, self.cursor = [], [], 0
        self.setMinimumHeight(300)

    def definir(self, t, quadros):
        self.t, self.quadros, self.cursor = t, quadros, 0
        self.update()

    def paintEvent(self, _e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.fillRect(self.rect(), QColor(24, 26, 32))
        n = len(self.quadros)
        for k, (titulo, series, maximo) in enumerate(self.quadros):
            r = QRectF(46, 8 + k * self.height() / n + 14, self.width() - 58, self.height() / n - 38)
            p.setPen(QColor(220, 220, 225))
            p.drawText(QPointF(8, r.top() - 6), titulo)
            p.setPen(QPen(QColor(90, 94, 105), 1))
            p.drawRect(r)
            for f in (0.0, 0.5, 1.0):
                p.drawText(QPointF(6, r.bottom() - f * r.height() + 4), "%.0f" % (f * maximo))
            if len(self.t) < 2:
                continue
            x = lambda s: r.left() + r.width() * s / self.t[-1]
            for j, (nome, dados) in enumerate(series):
                cor = QColor(CORES[j % len(CORES)])
                p.setPen(QPen(cor, 2))
                p.drawPolyline(QPolygonF([QPointF(x(s), r.bottom() - r.height() * max(0.0, min(v / maximo, 1.0)))
                                          for s, v in zip(self.t, dados)]))
                p.drawText(QPointF(r.left() + 8 + 130 * j, r.top() + 14), "— " + nome)
            p.setPen(QPen(QColor(255, 255, 255, 170), 1, Qt.DashLine))
            cx = x(self.t[min(self.cursor, len(self.t) - 1)])
            p.drawLine(QPointF(cx, r.top()), QPointF(cx, r.bottom()))
            p.setPen(QColor(150, 150, 160))
            p.drawText(QPointF(r.right() - 52, r.bottom() + 13), _hms(int(self.t[-1])))
        p.end()


class DialogoDinamica(QDialog):
    def __init__(self, sessao, cfg, parent=None):
        super().__init__(parent)
        self.s, self.cfg, self.res = sessao, cfg, None
        self.setWindowTitle("Simulação no tempo — níveis, alarmes e controle")
        self.resize(980, 780)
        self.setStyleSheet(ESTILO)
        rede = R.montar(*self._modelo(), cfg)
        self.tanques = {(e.get("tag") or e["tipo"]): e for e in self._modelo()[1] if e["tipo"] in R.TANQUES}
        self.bombas, self.valvulas = sorted(rede.entradas["bombas"]), sorted(rede.entradas["valvulas"])
        v = QVBoxLayout(self)
        v.addWidget(banner("⏱  SIMULAÇÃO NO TEMPO — usa a operação definida na janela de simulação. Estudo e treino "
                           "simples: sem golpe de aríete nem inércia do fluido.", "nova"))
        h = QHBoxLayout()
        self.dur = _spin(cfg.get("duracao_min", 60.0), 0.1, 10000, " min", 1)
        self.dt = _spin(cfg.get("passo_s", 10.0), 0.5, 3600, " s", 1)
        for rot, w in (("Duração", self.dur), ("Passo", self.dt)):
            h.addWidget(QLabel(rot))
            h.addWidget(w)
        h.addStretch(1)
        v.addLayout(h)
        self.abas = QTabWidget()
        v.addWidget(self.abas, 1)
        # alarmes
        self.t_al = _tabela(["Tanque", "Muito baixo", "Baixo", "Alto", "Muito alto"])
        self.al = {}
        self.t_al.setRowCount(len(self.tanques))
        for i, (tag, e) in enumerate(sorted(self.tanques.items())):
            val = dict(D.alarmes_padrao(e), **cfg.get("alarmes", {}).get(tag, {}))
            _item = QLabel("  " + tag)
            self.t_al.setCellWidget(i, 0, _item)
            self.al[tag] = [_spin(val[k], 0, 200, " m") for k in ("LL", "L", "H", "HH")]
            for j, w in enumerate(self.al[tag], 1):
                self.t_al.setCellWidget(i, j, w)
        self.t_al.resizeRowsToContents()
        self.abas.addTab(self.t_al, "Alarmes de nível")
        # comandos automáticos
        w = QWidget()
        c = QVBoxLayout(w)
        self.t_rg = _tabela(["Comando", "Tanque medido", "Atua em", "Liga em / Desejado", "Desliga em / Ganho %/m",
                             "Tempo integral", "Válvula está na"])
        c.addWidget(self.t_rg)
        c.addWidget(QLabel("Liga/desliga: «liga em» menor que «desliga em» ENCHE o tanque; maior, ESVAZIA. "
                           "PI: mantém o nível desejado abrindo/fechando a válvula."))
        h = QHBoxLayout()
        for txt, fn in (("＋ Bomba liga/desliga", lambda: self._regra(dict(tipo="liga_desliga"))),
                        ("＋ Controle PI de válvula", lambda: self._regra(dict(tipo="pi"))),
                        ("− Remover selecionado", self._remover)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _c=False, f=fn: f())
            h.addWidget(b)
        h.addStretch(1)
        c.addLayout(h)
        self.regras = []
        self.abas.addTab(w, "Comandos automáticos")
        # resultados
        w = QWidget()
        c = QVBoxLayout(w)
        self.graf = Grafico()
        c.addWidget(self.graf, 3)
        h = QHBoxLayout()
        h.addWidget(QLabel("Linha do tempo (mostra o instante no 3D)"))
        self.sl = QSlider(Qt.Horizontal)
        self.sl.setEnabled(False)
        self.sl.valueChanged.connect(self._instante)
        h.addWidget(self.sl, 1)
        self.l_t = QLabel("0:00:00")
        h.addWidget(self.l_t)
        c.addLayout(h)
        self.t_ev = _tabela(["Tempo", "Evento"])
        c.addWidget(self.t_ev, 2)
        self.w_res = w
        self.abas.addTab(w, "▶ Gráfico e eventos")
        self.msg = QLabel("" if self.tanques else "Não há tanque ou vaso no desenho: insira um para simular no tempo.")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        b = QPushButton("▶ SIMULAR NO TEMPO")
        b.setProperty("acao", "primaria")
        b.setEnabled(bool(self.tanques))
        b.clicked.connect(lambda _c=False: self.simular())
        v.addWidget(b)
        for g in cfg.get("regras", []):
            alvos = self.bombas if g["tipo"] == "liga_desliga" else self.valvulas
            if g.get("tanque") in self.tanques and g.get("alvo") in alvos:
                self._regra(g)

    def _modelo(self):
        return [l for _g, l in self.s.linhas_cache()], [e for _g, e in self.s.equips_cache()]

    def _regra(self, g):
        pi = g["tipo"] == "pi"
        alvos = self.valvulas if pi else self.bombas
        if not self.tanques or not alvos:
            self.msg.setText("Falta tanque ou %s no desenho." % ("válvula" if pi else "bomba"))
            return
        tq, al, sentido = ed(QComboBox()), ed(QComboBox()), ed(QComboBox())
        tq.addItems(sorted(self.tanques))
        al.addItems(alvos)
        sentido.addItem("saída do tanque", 1)
        sentido.addItem("entrada do tanque", -1)
        if g.get("tanque"):
            tq.setCurrentText(g["tanque"])
            al.setCurrentText(g["alvo"])
        sentido.setCurrentIndex(0 if g.get("sentido", 1) > 0 else 1)
        a = _spin(g.get("sp" if pi else "liga", 2.0), 0, 200, " m")
        b = _spin(g.get("kp" if pi else "desliga", 40.0 if pi else 3.0), 0, 10000, " %/m" if pi else " m")
        ti = _spin(g.get("ti", 300.0), 0, 100000, " s", 0)
        i = self.t_rg.rowCount()
        self.t_rg.insertRow(i)
        ws = [QLabel("  Controle PI" if pi else "  Liga/desliga"), tq, al, a, b, ti if pi else QLabel("  —"),
              sentido if pi else QLabel("  —")]
        for j, w in enumerate(ws):
            self.t_rg.setCellWidget(i, j, w)
        self.t_rg.resizeRowsToContents()
        self.regras.append((g["tipo"], tq, al, a, b, ti, sentido))

    def _remover(self):
        i = self.t_rg.currentRow()
        if i < 0 and self.regras:
            i = len(self.regras) - 1
        if i >= 0:
            self.t_rg.removeRow(i)
            del self.regras[i]

    def _ler(self):
        self.cfg["duracao_min"], self.cfg["passo_s"] = self.dur.value(), self.dt.value()
        self.cfg["alarmes"] = {t: dict(zip(("LL", "L", "H", "HH"), (w.value() for w in ws))) for t, ws in self.al.items()}
        out = []
        for tipo, tq, al, a, b, ti, sentido in self.regras:
            g = dict(tipo=tipo, tanque=tq.currentText(), alvo=al.currentText())
            if tipo == "pi":
                g.update(sp=a.value(), kp=b.value(), ti=ti.value(), sentido=sentido.currentData())
            else:
                g.update(liga=a.value(), desliga=b.value())
            out.append(g)
        self.cfg["regras"] = out

    def simular(self):
        self._ler()
        try:
            with open(ARQ, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=1)
        except OSError:
            log.exception("simulação no tempo: salvar")
        try:
            r = D.simular_tempo(*self._modelo(), self.cfg, self.dur.value() * 60.0, self.dt.value())
        except Exception as e:  # noqa: BLE001
            log.exception("simulação no tempo")
            self.msg.setText(str(e))
            return
        self.res = r
        niveis = [(t, [100.0 * v / D.altura_util(self.tanques[t]) for v in d]) for t, d in r["niveis"].items()]
        quadros = [("Nível dos tanques (% da altura)", niveis, 100.0)]
        if r["bombas"]:
            teto = max([max(d, default=0.0) for d in r["bombas"].values()] + [10.0])
            quadros.append(("Vazão das bombas (m³/h)", list(r["bombas"].items()), teto * 1.15))
        if r["valvulas"]:
            quadros.append(("Abertura das válvulas controladas (%)", list(r["valvulas"].items()), 100.0))
        self.graf.definir(r["t"], quadros)
        _linhas(self.t_ev, [(_hms(int(s)), txt) for s, txt in r["eventos"]])
        self.sl.setEnabled(True)
        self.sl.setRange(0, len(r["t"]) - 1)
        self.sl.setValue(0)
        self._instante(0)
        self.msg.setText("✔ %d passos, %d evento(s). %s" % (len(r["t"]) - 1, len(r["eventos"]), " ".join(r["avisos"])))
        self.abas.setCurrentWidget(self.w_res)

    def _instante(self, k):
        if not self.res:
            return
        self.graf.cursor = k
        self.graf.update()
        e = self.res["estados"][k]
        self.l_t.setText("%s   %s" % (_hms(int(self.res["t"][k])),
                                      "  ".join("%s %.2f m" % kv for kv in e["niveis"].items())))
        try:
            self.s.sim = D.estado_em(*self._modelo(), self.cfg, e)
        except Exception:  # noqa: BLE001
            log.exception("simulação no tempo: instante")
            self.s.sim = None
        self.s.viewport.update()

    def closeEvent(self, ev):
        self.s.sim = None
        self.s.viewport.update()
        super().closeEvent(ev)
