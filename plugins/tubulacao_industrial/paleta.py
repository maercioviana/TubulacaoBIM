# SPDX-License-Identifier: GPL-3.0-or-later
"""Paleta de peças: escolha a peça e clique sobre a tubulação (a ferramenta alinha ao eixo)."""
from __future__ import annotations

import copy

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel,
    QLineEdit, QPushButton, QScrollArea, QToolButton, QVBoxLayout, QWidget,
)

from . import host
from . import modelo as M
from . import tabelas as T
from .estilo import ESTILO, banner, calc, ed
from .visual import ESTILO_CARTA, FIXAR_ITENS, _DADOS, icone_para

GRUPOS = [
    ("Válvulas", ["GATE", "GLOBE", "BALL", "CHECK", "BUTTERFLY"]),
    ("Acessórios em linha", ["STRAINER", "EXPJOINT", "FLOWMETER"]),
    ("Reduções e derivações", ["REDCONC", "REDEXC", "TEE", "TEEREDUCAO"]),
    ("Flanges, juntas e pontas", ["JOINT", "FLANGE", "CAP"]),
    ("Suportes", ["SUP_SHOE", "SUP_GUIDE", "SUP_ANCHOR", "SUP_HANGER", "SUP_CLAMP"]),
]

GRUPOS_INSTR = [
    ("Vazão (em linha — cortam o tubo)", ["INS_MAG", "INS_CORIOLIS", "INS_TURBINE", "INS_VORTEX", "INS_VENTURI",
                                           "INS_ORIFICE", "INS_ROTAMETER", "INS_SIGHT"]),
    ("Pressão (tomada — sobre o tubo)", ["INS_PI", "INS_PT", "INS_PDT", "INS_PSH"]),
    ("Temperatura (tomada)", ["INS_TI", "INS_TT"]),
    ("Análise (tomada)", ["INS_AT"]),
]

REGRAS_INSTR = ("<b>Como o instrumento é montado</b><br>"
                "• <b>Em linha</b> (medidores de vazão, visor): corta o tubo e leva flanges, juntas e parafusos "
                "(em material sem flange, fica simples). Avisos de <b>trecho reto</b> (ex.: vortex 20 D a montante).<br>"
                "• <b>Tomada</b> (manômetro, transmissores, pressostato, termômetro, analisador): niple/boss sobre o tubo, "
                "com válvula de bloqueio; <b>não corta</b> o tubo. <b>R</b> gira a posição em volta do tubo "
                "(0° = no topo).<br>"
                "• Tag automática no padrão ISA 5.1 (ex.: FT-001, PT-002) — ou digite a sua. Aparece um balão ISA no desenho.<br>"
                "• Setas amarelas = sentido do fluxo (<b>F</b> inverte). Rotâmetro: na <b>vertical</b>, fluxo ascendente.<br>"
                "• Digite uma distância (m) a partir do nó mais próximo · <b>Esc</b> sai.")

REGRAS = ("<b>Como a peça é orientada</b><br>"
          "• Segue o <b>eixo do tubo</b> sob o mouse (horizontal, vertical ou inclinado) e corta o tubo sozinha.<br>"
          "• Válvulas e conexões (tê, redução excêntrica): <b>ângulo de rotação livre</b> em torno do tubo "
          "(campo acima; <b>[</b> e <b>]</b> giram 15°, <b>R</b> 90°). 0° = volante para cima.<br>"
          "• Retenção, globo, filtro Y e medidor: seta amarela = sentido do fluxo; <b>F</b> inverte a peça. Para a linha toda: painel Linha > <b>Inverter o fluxo</b>.<br>"
          "• Filtro Y: cesta para baixo. Redução excêntrica: lado reto para cima (R gira).<br>"
          "• Tê: a derivação sai para o lado em que o mouse estiver.<br>"
          "• Apoio, guia e ancoragem descem ao <b>piso</b> (ou ao nível 0) mais próximo abaixo; pendural e "
          "abraçadeira vão à <b>laje, viga, pilar ou parede</b> mais próxima. Você escolhe em "
          "“Fixação dos suportes” — ou use <b>S</b> (troca o modo) e <b>N</b> (próximo candidato).<br>"
          "• <b>T</b> alterna flangeada/solda · digite a distância (m) a partir do nó mais próximo · "
          "<b>Esc</b> sai.")


class PaletaPecas(QDialog):
    def __init__(self, sessao, modo="pecas"):
        super().__init__(sessao.janela)
        self.s = sessao
        self.modo = modo
        self.setWindowTitle("Inserir peça" if modo == "pecas" else "Inserir instrumento")
        self.setWindowFlag(Qt.Tool, True)
        self.resize(420, 780)
        self.setStyleSheet(ESTILO + ESTILO_CARTA)
        self.cartas = {}
        raiz = QVBoxLayout(self)
        from . import residencial as RES_
        if modo == "pecas" and RES_.residencial():
            texto = ("➕  INSERIR PEÇA — conexões, registros e terminais: clique sobre a tubulação (ou na ponta, para "
                     "joelho azul, adaptador de caixa d'água e terminal de ventilação).\nLouças e caixas, no fim da "
                     "lista: clique no desenho para posicionar.")
        elif modo == "pecas":
            texto = ("➕  INSERIR PEÇA — escolha uma peça abaixo e clique sobre a tubulação no desenho.\n"
                     "A peça fica alinhada ao eixo do tubo e a pré-visualização mostra onde ela cairá.")
        else:
            texto = ("📡  INSERIR INSTRUMENTO — escolha o instrumento e clique sobre a tubulação no desenho.\n"
                     "Em linha ou em tomada, sempre alinhado ao eixo do tubo, com tag ISA automática.")
        self.banner = banner(texto, "nova")
        raiz.addWidget(self.banner)
        self.l_ctx = calc("")
        self.l_ctx.setWordWrap(True)
        raiz.addWidget(self.l_ctx)

        sc = QScrollArea()
        sc.setWidgetResizable(True)
        corpo = QWidget()
        v = QVBoxLayout(corpo)
        from . import equip as E
        from . import residencial as RES
        grupos = [(n, list(ids)) for n, ids in (RES.grupos_pecas(GRUPOS) if modo == "pecas" else GRUPOS_INSTR)]
        if modo == "pecas" and RES.residencial():          # terminais e caixas: equipamentos com bocais de PVC
            grupos += [(g, ["EQ:" + k for k, c in E.EQUIPAMENTOS.items() if c["grupo"] == g])
                       for g in RES.GRUPOS_EQUIP_RES]
        for nome, ids in grupos:
            v.addWidget(QLabel("<b>%s</b>" % nome))
            g = QGridLayout()
            for k, cid in enumerate(ids):
                b = QToolButton()
                b.setCheckable(True)
                b.setAutoExclusive(True)
                b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
                b.setIconSize(QSize(72, 72))
                if cid.startswith("EQ:"):
                    from .paleta_equip import _quebra, icone_equip
                    cat = E.EQUIPAMENTOS[cid[3:]]
                    b.setText(_quebra(cat["nome"]))
                    b.setIcon(icone_equip(cid[3:], 72))
                    b.setToolTip(cat["descricao"] + "\nClique e posicione no desenho; trace a tubulação a partir dos bocais.")
                else:
                    b.setText(_DADOS[cid][1])
                    b.setToolTip(_DADOS[cid][3])
                b.setFixedSize(116, 128)
                b.clicked.connect(lambda _c=False, c=cid: self.escolher(c))
                g.addWidget(b, k // 3, k % 3)
                self.cartas[cid] = b
            v.addLayout(g)
        v.addStretch(1)
        sc.setWidget(corpo)
        raiz.addWidget(sc, 1)

        # opções (caramelo = editável)
        o = self.s.opts_peca
        box = QGroupBox("Opções da inserção")
        f = QFormLayout(box)
        self.sp_giro = ed(QDoubleSpinBox())
        self.sp_giro.setRange(0, 359)
        self.sp_giro.setDecimals(0)
        self.sp_giro.setSingleStep(15)
        self.sp_giro.setSuffix(" °")
        self.sp_giro.setWrapping(True)
        self.sp_giro.setValue(o.get("giro", 0.0))
        self.sp_giro.setToolTip("Ângulo de rotação em torno do eixo do tubo (0° = para cima). Na ferramenta: R gira 90°, "
                                "[ e ] giram 15°.")
        self.w_giro = QWidget()
        hg = QHBoxLayout(self.w_giro)
        hg.setContentsMargins(0, 0, 0, 0)
        hg.addWidget(self.sp_giro, 1)
        for ang in (0, 90, 180, 270):
            bb = QPushButton("%d°" % ang)
            bb.setFixedWidth(44)
            bb.clicked.connect(lambda _c=False, a=ang: self.sp_giro.setValue(a))
            hg.addWidget(bb)
        self.cb_fix = ed(QComboBox())
        for txt, val in FIXAR_ITENS:
            self.cb_fix.addItem(txt, val)
        self.cb_fix.setCurrentIndex(max(0, self.cb_fix.findData(o.get("fixar", "auto"))))
        self.cb_fix.setToolTip("Onde os suportes se fixam: apoio, guia e ancoragem descem até o piso (ou o nível 0); "
                               "pendural e abraçadeira vão à laje, viga, pilar ou parede mais próxima. Na ferramenta: "
                               "S troca a fixação e N escolhe o próximo candidato.")
        self.cb_fim = ed(QComboBox())
        self.cb_fim.addItem("Automática (flangeada se o material permitir)", None)
        self.cb_fim.addItem("Flangeada", "FL")
        self.cb_fim.addItem("Solda / simples", "BW")
        self.ed_tag = ed(QLineEdit(o.get("tag", "")))
        self.ed_tag.setPlaceholderText("automática (ex.: HV-001)" if modo == "pecas" else "automática (ex.: FT-001)")
        self.sp_alt = ed(QDoubleSpinBox())
        self.sp_alt.setRange(40, 1e5)
        self.sp_alt.setDecimals(0)
        self.sp_alt.setSuffix(" mm")
        self.sp_alt.setValue(o.get("alt", 300.0))
        self.sp_alt.setToolTip("Altura do suporte (do tubo até o piso/teto)")
        self.chk_inv = ed(QCheckBox("Inverter o sentido do fluxo"))
        self.chk_meio = ed(QCheckBox("Ímã no meio do trecho"))
        self.chk_meio.setChecked(o.get("meio", True))
        f.addRow("Ângulo de rotação (válvulas e conexões):", self.w_giro)
        self.cb_dn = ed(QComboBox())
        self.cb_dn.setToolTip("Diâmetro da válvula ou instrumento em linha. Diferente do tubo: o programa coloca a "
                              "redução antes e depois.")
        f.addRow("Diâmetro da peça:", self.cb_dn)
        f.addRow("Extremidades:", self.cb_fim)
        f.addRow("Tag da peça:", self.ed_tag)
        f.addRow("Fixação dos suportes:", self.cb_fix)
        f.addRow("Altura manual do suporte:", self.sp_alt)
        f.addRow(self.chk_inv)
        f.addRow(self.chk_meio)
        raiz.addWidget(box)
        for w, sig in ((self.sp_giro, self.sp_giro.valueChanged), (self.cb_fix, self.cb_fix.currentIndexChanged),
                       (self.cb_fim, self.cb_fim.currentIndexChanged),
                       (self.sp_alt, self.sp_alt.valueChanged), (self.chk_inv, self.chk_inv.toggled),
                       (self.chk_meio, self.chk_meio.toggled)):
            sig.connect(self._opcoes)
        self.ed_tag.textEdited.connect(self._opcoes)
        self.cb_dn.currentIndexChanged.connect(self._opcoes)

        h = QHBoxLayout()
        if modo == "pecas":
            b1 = QPushButton("⛯ Auto-suportes na linha selecionada")
            b1.clicked.connect(lambda: self.s.auto_suportes())
        else:
            b1 = QPushButton("📋 Lista e catálogo de instrumentos")
            b1.clicked.connect(self.s.abrir_instrumentos)
        b2 = QPushButton("✔ Verificar")
        b2.clicked.connect(self.s.abrir_verificacao)
        h.addWidget(b1)
        h.addWidget(b2)
        raiz.addLayout(h)
        regras = QLabel(REGRAS if modo == "pecas" else REGRAS_INSTR)
        regras.setWordWrap(True)
        regras.setTextFormat(Qt.RichText)
        regras.setProperty("calculado", True)
        raiz.addWidget(regras)
        self._opcoes()

    def _opcoes(self, *_):
        o = self.s.opts_peca
        if o.get("fixar") != self.cb_fix.currentData():
            o["alvo_idx"] = 0
        o.update(giro=float(self.sp_giro.value()), fixar=self.cb_fix.currentData(), fim=self.cb_fim.currentData(),
                 tag=self.ed_tag.text().strip(),
                 alt=self.sp_alt.value(), inv=self.chk_inv.isChecked(), meio=self.chk_meio.isChecked(),
                 dn_item=self.cb_dn.currentData())

    # ------------------------------------------------------------ contexto
    def _linha_ctx(self):
        g = self.s.selecionada()
        if g is not None:
            return host.dados(g)
        pares = self.s.linhas_cache()
        if pares:
            return copy.deepcopy(pares[0][1])
        return copy.deepcopy(self.s.tpl)

    def carregar_opts(self):
        """Reflete no painel as opções alteradas por teclas na ferramenta (R, [ ], S, N)."""
        o = self.s.opts_peca
        for w in (self.sp_giro, self.cb_fix):
            w.blockSignals(True)
        self.sp_giro.setValue(float(o.get("giro", 0.0)) % 360)
        self.cb_fix.setCurrentIndex(max(0, self.cb_fix.findData(o.get("fixar", "auto"))))
        for w in (self.sp_giro, self.cb_fix):
            w.blockSignals(False)

    def refrescar(self):
        l = self._linha_ctx()
        sp = T.ESPECS[l["spec"]]
        d = M.dim(l)
        self.l_ctx.setText("Peças no tamanho da linha %s:  %s  ·  %s  ·  %s" % (
            l["tag"], sp["nome"], T.rotulo_dn(l["spec"], T.linha(l["spec"], l["dn"])), d["serie"]))
        atual = self.s.opts_peca.get("dn_item")
        self.cb_dn.blockSignals(True)
        self.cb_dn.clear()
        self.cb_dn.addItem("Igual ao tubo", None)
        for r in sp["rows"]:
            self.cb_dn.addItem(T.rotulo_dn(l["spec"], r), r["id"])
        self.cb_dn.setCurrentIndex(max(0, self.cb_dn.findData(atual)))
        self.cb_dn.blockSignals(False)
        self.s.opts_peca["dn_item"] = self.cb_dn.currentData()
        for cid, b in self.cartas.items():
            if cid.startswith("EQ:"):
                continue
            ic = icone_para(l, cid)
            b.setEnabled(ic is not None)
            if ic is not None:
                b.setIcon(ic)
            b.setToolTip(_DADOS[cid][3] + ("" if ic is not None else "\n(não se aplica a este material/diâmetro)"))

    def escolher(self, cid):
        self._opcoes()
        self.cartas[cid].setChecked(True)
        if cid.startswith("EQ:"):
            self.s.ativar_insercao_equip(cid[3:])
            return
        self.s.ativar_insercao(cid)

    def showEvent(self, e):
        super().showEvent(e)
        self.refrescar()
