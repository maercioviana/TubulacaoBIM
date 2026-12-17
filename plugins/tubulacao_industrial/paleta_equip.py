# SPDX-License-Identifier: GPL-3.0-or-later
"""Paleta de equipamentos: lista 3D + vista giratória + opções; o clique no cartão ativa a ferramenta."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
    QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from . import equip as E
from . import tabelas as T
from .estilo import ESTILO, banner, calc, ed
from .visual import ESTILO_CARTA, Cena, VistaComponente, miniatura

_ICONES = {}


def _cena_de(tipo, p=None):
    eq = E.defaults(tipo)
    if p:
        for k in ("D", "L", "escala", "dn_proc", "dn_aux", "classe"):
            if p.get(k) is not None:
                eq[k] = p[k]
    ml, _b = E.construir_local(eq)
    return Cena(ml)


def icone_equip(tipo, tam=84):
    ch = (tipo, tam)
    if ch not in _ICONES:
        try:
            _ICONES[ch] = QIcon(miniatura(_cena_de(tipo), tam))
        except Exception:
            _ICONES[ch] = QIcon()
    return _ICONES[ch]


def _quebra(nome):
    base_ = nome.split(" (")[0]
    palavras = base_.split(" ")
    if len(palavras) < 2:
        return base_
    meio = len(base_) / 2.0
    melhor, pos = None, 0
    for i, w in enumerate(palavras[:-1]):
        pos += len(w) + (1 if i else 0)
        if melhor is None or abs(pos - meio) < abs(melhor[1] - meio):
            melhor = (i, pos)
    i = melhor[0]
    return " ".join(palavras[:i + 1]) + "\n" + " ".join(palavras[i + 1:])


class PaletaEquip(QDialog):
    def __init__(self, sessao):
        super().__init__(sessao.janela)
        self.s = sessao
        self.setWindowTitle("Inserir equipamento")
        self.setWindowFlag(Qt.Tool, True)
        self.resize(470, 940)
        self.setStyleSheet(ESTILO + ESTILO_CARTA)
        self.cartas = {}
        self.tipo = None
        raiz = QVBoxLayout(self)
        from . import residencial as RES
        if RES.residencial():
            self.setWindowTitle("Inserir louça, metal ou caixa")
            raiz.addWidget(banner("🚽  LOUÇAS, METAIS E CAIXAS — escolha e clique no desenho para posicionar (base no piso; "
                                  "a parede fica atrás).\nOs bocais de PVC recebem a tubulação de água e de esgoto.", "nova"))
        else:
            raiz.addWidget(banner("🏭  INSERIR EQUIPAMENTO — escolha na lista 3D e clique no desenho para posicionar a base.\n"
                                  "Os bocais saem flangeados e a tubulação pode ser ligada a eles.", "nova"))
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        corpo = QWidget()
        v = QVBoxLayout(corpo)
        for grupo in RES.grupos_equip(E.GRUPOS_EQUIP):
            v.addWidget(QLabel("<b>%s</b>" % grupo))
            g = QGridLayout()
            ids = [k for k, c in E.EQUIPAMENTOS.items() if c["grupo"] == grupo]
            for i, tipo in enumerate(ids):
                b = QToolButton()
                b.setCheckable(True)
                b.setAutoExclusive(True)
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIconSize(QSize(84, 84))
                b.setText(_quebra(E.EQUIPAMENTOS[tipo]["nome"]))
                b.setFixedSize(132, 138)
                b.setToolTip(E.EQUIPAMENTOS[tipo]["descricao"])
                b.clicked.connect(lambda _c=False, t=tipo: self.escolher(t))
                g.addWidget(b, i // 3, i % 3)
                self.cartas[tipo] = b
            v.addLayout(g)
        v.addStretch(1)
        sc.setWidget(corpo)
        sc.setMinimumHeight(250)
        raiz.addWidget(sc, 3)

        self.vista = VistaComponente()
        self.vista.setMinimumHeight(210)
        raiz.addWidget(self.vista, 2)
        self.l_info = QLabel("Escolha um equipamento na lista.")
        self.l_info.setWordWrap(True)
        self.l_info.setTextFormat(Qt.RichText)
        raiz.addWidget(self.l_info)

        o = self.s.opts_equip
        box = QGroupBox("Parâmetros (campos caramelo são editáveis)")
        f = QFormLayout(box)
        self.ed_tag = ed(QLineEdit(o.get("tag", "")))
        self.ed_tag.setPlaceholderText("automática (ex.: V-101)")
        self.sp_D = self._spin(100, 60000, 1600, " mm")
        self.sp_L = self._spin(0, 100000, 4000, " mm")
        self.sp_e = self._spin(0.4, 4.0, 1.0, " ×", 2, 0.1)
        self.cb_p = ed(QComboBox())
        self.cb_a = ed(QComboBox())
        for nps in E.NPS_ORDEM:
            r = T.linha("ACO_B3610", nps)
            self.cb_p.addItem('NPS %s"  (DN %d)' % (nps, r["dn"]), nps)
            self.cb_a.addItem('NPS %s"  (DN %d)' % (nps, r["dn"]), nps)
        self.cb_c = ed(QComboBox())
        for cl in T.CLASSES_FLANGE:
            self.cb_c.addItem(cl, cl)
        self.cb_y = ed(QComboBox())
        for txt, val in (("0°", 0), ("90°", 90), ("180°", 180), ("270°", 270)):
            self.cb_y.addItem(txt, val)
        self.sp_z = self._spin(-5000, 50000, 0, " mm")
        f.addRow("Tag:", self.ed_tag)
        f.addRow("Diâmetro (D):", self.sp_D)
        f.addRow("Comprimento / altura (L):", self.sp_L)
        f.addRow("Porte (escala):", self.sp_e)
        f.addRow("DN dos bocais principais:", self.cb_p)
        f.addRow("DN dos bocais secundários:", self.cb_a)
        f.addRow("Classe/PN dos flanges:", self.cb_c)
        f.addRow("Rotação (em torno de Z):", self.cb_y)
        f.addRow("Elevação extra da base:", self.sp_z)
        self._form = f
        from . import residencial as RES
        if RES.residencial():          # louças e caixas: bocais de PVC fixos, sem flange
            for w in (self.cb_p, self.cb_a, self.cb_c, self.sp_D, self.sp_L):
                f.setRowVisible(w, False)
        raiz.addWidget(box)
        for w, sg in ((self.sp_D, self.sp_D.valueChanged), (self.sp_L, self.sp_L.valueChanged),
                      (self.sp_e, self.sp_e.valueChanged), (self.cb_p, self.cb_p.currentIndexChanged),
                      (self.cb_a, self.cb_a.currentIndexChanged), (self.cb_c, self.cb_c.currentIndexChanged),
                      (self.cb_y, self.cb_y.currentIndexChanged), (self.sp_z, self.sp_z.valueChanged)):
            sg.connect(self._mudou)
        self.ed_tag.textEdited.connect(self._mudou)

        h = QHBoxLayout()
        b1 = QPushButton("📋 Lista, bocais e catálogo")
        b1.clicked.connect(self.s.abrir_equipamentos)
        b2 = QPushButton("✎ Editar o selecionado")
        b2.clicked.connect(lambda: self.s.abrir_editor_equip())
        h.addWidget(b1)
        h.addWidget(b2)
        raiz.addLayout(h)
        dica = QLabel("Clique no desenho = posiciona a <b>base</b> do equipamento · <b>R</b> gira 90° (ou digite o "
                      "ângulo) · depois use <b>✎ Traçar</b> começando num bocal para ligar a tubulação (o diâmetro e o "
                      "flange são ajustados).")
        dica.setWordWrap(True)
        dica.setTextFormat(Qt.RichText)
        dica.setProperty("calculado", True)
        raiz.addWidget(dica)
        self._bloq = False
        self._carrega_opts()

    def _spin(self, a, b, val, suf, dec=0, passo=100):
        sp = ed(QDoubleSpinBox())
        sp.setRange(a, b)
        sp.setDecimals(dec)
        sp.setSingleStep(passo)
        sp.setSuffix(suf)
        sp.setValue(val)
        return sp

    # ------------------------------------------------------------ estado
    def _carrega_opts(self):
        o = self.s.opts_equip
        self._bloq = True
        self.ed_tag.setText(o.get("tag", ""))
        self.sp_D.setValue(o.get("D") or 1600)
        self.sp_L.setValue(o.get("L") or 0)
        self.sp_e.setValue(o.get("escala") or 1.0)
        i = self.cb_p.findData(o.get("dn_proc") or "4")
        self.cb_p.setCurrentIndex(max(0, i))
        i = self.cb_a.findData(o.get("dn_aux") or "2")
        self.cb_a.setCurrentIndex(max(0, i))
        self.cb_c.setCurrentIndex(max(0, self.cb_c.findData(o.get("classe") or "ASME 150")))
        self.cb_y.setCurrentIndex(max(0, self.cb_y.findData(int(o.get("yaw") or 0))))
        self.sp_z.setValue(o.get("z_extra") or 0)
        self._bloq = False

    def _mudou(self, *_):
        if self._bloq:
            return
        o = self.s.opts_equip
        o.update(tag=self.ed_tag.text().strip(), D=self.sp_D.value(), L=self.sp_L.value(), escala=self.sp_e.value(),
                 dn_proc=self.cb_p.currentData(), dn_aux=self.cb_a.currentData(), classe=self.cb_c.currentData(),
                 yaw=float(self.cb_y.currentData()), z_extra=self.sp_z.value())
        if self.tipo:
            self._detalhe()

    def escolher(self, tipo):
        cat = E.EQUIPAMENTOS[tipo]
        self.tipo = tipo
        self.cartas[tipo].setChecked(True)
        ed_ = cat["editaveis"]
        d = E.defaults(tipo)
        self._bloq = True
        self.sp_D.setEnabled("D" in ed_)
        self.sp_L.setEnabled("L" in ed_)
        self.sp_e.setEnabled("escala" in ed_)
        from . import residencial as RES
        if RES.residencial():          # louças e caixas: bocais de PVC fixos, sem flange; só o que a peça deixa mudar
            for w, k in ((self.sp_D, "D"), (self.sp_L, "L"), (self.sp_e, "escala")):
                self._form.setRowVisible(w, k in ed_)
            self._form.labelForField(self.sp_D).setText("Largura interna (D):")
            self._form.labelForField(self.sp_L).setText("Profundidade (L):")
        self.sp_D.setValue(d["D"] or 100)
        self.sp_L.setValue(d["L"])
        self.sp_e.setValue(d["escala"])
        self.cb_p.setCurrentIndex(self.cb_p.findData(d["dn_proc"]))
        self.cb_a.setCurrentIndex(self.cb_a.findData(d["dn_aux"]))
        self._bloq = False
        self._mudou()
        self.s.ativar_insercao_equip(tipo)

    def _detalhe(self):
        cat = E.EQUIPAMENTOS[self.tipo]
        try:
            self.vista.definir(_cena_de(self.tipo, self.s.opts_equip))
        except Exception:
            self.vista.definir(None)
        self.l_info.setText(
            "<b>%s</b><br>%s<br>Norma: %s · NR-13: %s<br>Aplicação: %s<br>Bocais: %s" %
            (cat["nome"], cat["descricao"], cat["norma"], cat["nr13"], cat["aplicacao"], cat["bocais"]))

    def refrescar(self):
        for tipo, b in self.cartas.items():
            b.setIcon(icone_equip(tipo))

    def showEvent(self, e):
        super().showEvent(e)
        self.refrescar()
