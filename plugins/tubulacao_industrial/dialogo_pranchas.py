# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogo de pranchas: formato, vistas (janelas virtuais) e carimbo editável ou importado (DXF/DWG)."""
from __future__ import annotations

import copy
import json
import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout,
    QLabel, QLineEdit, QListWidget, QListWidgetItem, QMessageBox, QPushButton, QRadioButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import pranchas as PR
from .tabelas import DADOS
from .estilo import ESTILO, banner, calc, ed, legenda

log = logging.getLogger(__name__)
ARQ_MODELO = os.path.join(DADOS, "pranchas_modelo.json")
LARANJA_CELULA = QColor(183, 119, 61, 40)


def _spin(a, b, val, suf="", dec=0, passo=1.0):
    sp = ed(QDoubleSpinBox())
    sp.setRange(a, b)
    sp.setDecimals(dec)
    sp.setSingleStep(passo)
    sp.setSuffix(suf)
    sp.setValue(val)
    return sp


class DialogoPranchas(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Pranchas — formatos, vistas e carimbo")
        self.resize(920, 860)
        self.setStyleSheet(ESTILO)
        self.cfg = self._carregar()
        lay = QVBoxLayout(self)
        lay.addWidget(banner("🖨  PRANCHAS — a folha recebe várias vistas do projeto em JANELAS VIRTUAIS (o contorno "
                             "das janelas não é impresso) e um carimbo editável ou importado de DXF/DWG.", "nova"))
        lay.addWidget(legenda())
        topo = QHBoxLayout()
        topo.addWidget(QLabel("Trabalhar em:"))
        self.c_destino = ed(QComboBox())
        self.c_destino.currentIndexChanged.connect(self._destino_mudou)
        topo.addWidget(self.c_destino, 1)
        lay.addLayout(topo)
        self.abas = QTabWidget()
        lay.addWidget(self.abas, 1)
        self.abas.addTab(self._aba_prancha(), "1 · Prancha")
        self.abas.addTab(self._aba_vistas(), "2 · Vistas")
        self.abas.addTab(self._aba_carimbo(), "3 · Carimbo")
        self.l_msg = QLabel("")
        self.l_msg.setWordWrap(True)
        lay.addWidget(self.l_msg)
        bot = QHBoxLayout()
        self.b_criar = QPushButton("🖨 CRIAR PRANCHA")
        self.b_criar.setProperty("acao", "primaria")
        self.b_criar.clicked.connect(self._criar)
        self.b_carimbo = QPushButton("Aplicar carimbo nesta prancha")
        self.b_carimbo.clicked.connect(self._aplicar_carimbo)
        self.b_reorg = QPushButton("Reorganizar vistas")
        self.b_reorg.setToolTip("Refaz a grade das janelas e a escala, respeitando o carimbo atual")
        self.b_reorg.clicked.connect(self._reorganizar)
        self.b_abrir = QPushButton("Abrir no compositor")
        self.b_abrir.clicked.connect(self._abrir)
        self.b_pdf = QPushButton("Exportar PDF…")
        self.b_pdf.clicked.connect(self._pdf)
        b_fechar = QPushButton("Fechar")
        b_fechar.clicked.connect(self.close)
        for b in (self.b_criar, self.b_carimbo, self.b_reorg, self.b_abrir, self.b_pdf):
            bot.addWidget(b)
        bot.addStretch(1)
        bot.addWidget(b_fechar)
        lay.addLayout(bot)
        self._recarregar_destinos()
        self._aplicar_cfg()

    # ------------------------------------------------------------------ persistência
    def _carregar(self):
        cfg = PR.cfg_padrao()
        try:
            with open(ARQ_MODELO, encoding="utf-8") as f:
                salvo = json.load(f)
            car = salvo.pop("carimbo", {})
            cfg.update({k: v for k, v in salvo.items() if k in cfg})
            cfg["carimbo"].update(car)
        except Exception:
            pass
        return cfg

    def _salvar(self):
        try:
            c = self._ler()
            c.pop("_sessao", None)
            c = copy.deepcopy(c)
            with open(ARQ_MODELO, "w", encoding="utf-8") as f:
                json.dump(c, f, ensure_ascii=False, indent=1)
        except Exception:
            log.exception("pranchas: salvar modelo")

    # ------------------------------------------------------------------ abas
    def _aba_prancha(self):
        w = QWidget()
        f = QFormLayout(w)
        self.e_nome = ed(QLineEdit())
        self.e_nome.setPlaceholderText("Prancha 01 — Planta e isométricos")
        self.e_num = ed(QLineEdit())
        self.c_fmt = ed(QComboBox())
        self.c_fmt.addItems(PR.formatos())
        self.c_fmt.currentTextChanged.connect(self._fmt_mudou)
        self.s_pw = _spin(50, 3000, 500, " mm")
        self.s_ph = _spin(50, 3000, 700, " mm")
        h = QHBoxLayout()
        h.addWidget(self.c_fmt, 1)
        h.addWidget(QLabel("largura"))
        h.addWidget(self.s_pw)
        h.addWidget(QLabel("altura"))
        h.addWidget(self.s_ph)
        self.c_ori = ed(QComboBox())
        self.c_ori.addItems(["Paisagem (deitada)", "Retrato (em pé)"])
        self.s_marg = _spin(0, 50, 10, " mm")
        self.k_borda = ed(QCheckBox("Moldura da folha (linha de margem)"))
        self.c_alvo = ed(QComboBox())
        self.c_alvo.addItem("Tubulações e equipamentos", "tub")
        self.c_alvo.addItem("Todo o desenho", "tudo")
        self.c_alvo.addItem("Somente a seleção atual", "sel")
        self.c_estilo = ed(QComboBox())
        for k in PR.ESTILOS:
            self.c_estilo.addItem(k)
        self.k_tags = ed(QCheckBox("Etiquetar as tags (linhas, equipamentos, válvulas e instrumentos) nas vistas"))
        f.addRow("Nome da prancha", self.e_nome)
        f.addRow("Nº da prancha", self.e_num)
        f.addRow("Formato", h)
        f.addRow("Orientação", self.c_ori)
        f.addRow("Margem", self.s_marg)
        f.addRow("", self.k_borda)
        f.addRow("O que entra nas vistas", self.c_alvo)
        f.addRow("Estilo das vistas", self.c_estilo)
        f.addRow("", self.k_tags)
        nota = QLabel("Formatos: A0–A5, ANSI A–E, ARCH D/E, A0/A1 alongadas e Personalizado (largura × altura). "
                      "O estilo vetorial desenha linhas (use <i>Atualizar</i> no compositor); o sombreado é renderizado.")
        nota.setWordWrap(True)
        f.addRow(nota)
        return w

    def _aba_vistas(self):
        w = QWidget()
        v = QVBoxLayout(w)
        h = QHBoxLayout()
        h.addWidget(QLabel("Modelo de vistas:"))
        self.c_preset = ed(QComboBox())
        self.c_preset.addItem("— escolher —")
        for k in PR.PRESETS_VISTAS:
            self.c_preset.addItem(k)
        self.c_preset.currentIndexChanged.connect(self._preset)
        h.addWidget(self.c_preset, 1)
        v.addLayout(h)
        v.addWidget(QLabel("Marque as vistas que entram na prancha (arraste para mudar a ordem). Cada uma vira uma "
                           "JANELA VIRTUAL com câmera própria:"))
        self.l_vistas = QListWidget()
        self.l_vistas.setDragDropMode(QAbstractItemView.InternalMove)
        for k, (nome, _y, _p) in PR.VISTAS.items():
            it = QListWidgetItem(nome.title().replace("Ne", "NE").replace("Se", "SE").replace("Nw", "NO")
                                 .replace("Sw", "SO"))
            it.setData(Qt.UserRole, k)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked)
            self.l_vistas.addItem(it)
        v.addWidget(self.l_vistas, 1)
        g = QGroupBox("Escala")
        f = QFormLayout(g)
        self.c_escala = ed(QComboBox())
        self.c_escala.addItems(["Automática (a maior que cabe em cada janela)", "Mesma escala em todas as janelas",
                                "Fixa:"])
        self.s_escala = _spin(1, 5000, 100, "", 0, 10)
        self.s_escala.setPrefix("1 : ")
        h2 = QHBoxLayout()
        h2.addWidget(self.c_escala, 1)
        h2.addWidget(self.s_escala)
        f.addRow(h2)
        v.addWidget(g)
        self.k_contorno = ed(QCheckBox("Imprimir o contorno das janelas (por padrão as janelas são virtuais e NÃO aparecem)"))
        self.k_titulos = ed(QCheckBox("Título, número e escala sob cada vista"))
        v.addWidget(self.k_contorno)
        v.addWidget(self.k_titulos)
        return w

    def _aba_carimbo(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.r_nativo = QRadioButton("Carimbo padrão do IngeTrazo (campos editáveis abaixo)")
        self.r_import = QRadioButton("Carimbo importado de arquivo DXF ou DWG (de qualquer formato/tamanho)")
        self.r_nenhum = QRadioButton("Sem carimbo")
        for r in (self.r_nativo, self.r_import, self.r_nenhum):
            r.toggled.connect(self._modo_carimbo)
            v.addWidget(r)
        # campos (servem ao carimbo padrão e aos marcadores {CAMPO} do importado)
        gc = QGroupBox("Campos do carimbo (clique para editar)")
        lc = QVBoxLayout(gc)
        self.t_campos = QTableWidget(0, 2)
        self.t_campos.setHorizontalHeaderLabels(["Campo", "Valor"])
        self.t_campos.horizontalHeader().setStretchLastSection(True)
        self.t_campos.setColumnWidth(0, 230)
        self.t_campos.setMinimumHeight(190)
        lc.addWidget(self.t_campos, 1)
        hb = QHBoxLayout()
        for txt, fn in (("＋ Campo", self._add_campo), ("− Remover", self._del_campo), ("Sugerir do projeto", self._sugerir),
                        ("Restaurar padrão", self._restaurar)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            hb.addWidget(b)
        hb.addStretch(1)
        lc.addLayout(hb)
        nota = QLabel("Valores aceitam {lamina} (nº), {escala}, {fecha} (data), {nombre} (nome da prancha) e "
                      "{hoja}/{total}. No carimbo importado, escreva no CAD marcadores como {PROJETO} ou "
                      "{TÍTULO DO DESENHO}: eles são trocados pelo valor do campo de mesmo nome.")
        nota.setWordWrap(True)
        lc.addWidget(nota)
        v.addWidget(gc, 1)
        self.g_nativo = QGroupBox("Carimbo padrão")
        f = QFormLayout(self.g_nativo)
        self.s_cols = ed(QSpinBox())
        self.s_cols.setRange(1, 4)
        self.s_cw = _spin(60, 600, 180, " mm")
        self.c_design = ed(QComboBox())
        for k, nome in PR.designs():
            self.c_design.addItem(nome, k)
        f.addRow("Colunas de campos", self.s_cols)
        f.addRow("Largura do carimbo", self.s_cw)
        f.addRow("Aparência", self.c_design)
        v.addWidget(self.g_nativo)
        self.g_import = QGroupBox("Carimbo importado (DXF / DWG)")
        fi = QFormLayout(self.g_import)
        hi = QHBoxLayout()
        self.e_arq = ed(QLineEdit())
        b = QPushButton("Procurar…")
        b.clicked.connect(self._procurar)
        hi.addWidget(self.e_arq, 1)
        hi.addWidget(b)
        self.s_iw = _spin(20, 1500, 180, " mm", 1, 5)
        self.k_cor = ed(QCheckBox("Manter as cores do arquivo (padrão: tudo em preto, ideal para impressão)"))
        self.l_info = calc("")
        fi.addRow("Arquivo", hi)
        fi.addRow("Largura na folha", self.s_iw)
        fi.addRow("", self.k_cor)
        fi.addRow("Conteúdo lido", self.l_info)
        v.addWidget(self.g_import)
        return w

    # ------------------------------------------------------------------ estado <-> widgets
    def _aplicar_cfg(self):
        c = self.cfg
        self.e_nome.setText(c.get("nome", ""))
        self.e_num.setText(c.get("numero", ""))
        i = self.c_fmt.findText(c["formato"])
        self.c_fmt.setCurrentIndex(max(0, i))
        self.s_pw.setValue(c["pers_w"])
        self.s_ph.setValue(c["pers_h"])
        self.c_ori.setCurrentIndex(0 if c["paisagem"] else 1)
        self.s_marg.setValue(c["margem"])
        self.k_borda.setChecked(c["moldura_folha"])
        self.c_alvo.setCurrentIndex(max(0, self.c_alvo.findData(c["alvo"])))
        est = [k for k, v in PR.ESTILOS.items() if v == c["estilo"]]
        self.c_estilo.setCurrentText(est[0] if est else "Sombreado (renderizado)")
        self.k_tags.setChecked(bool(c.get("tags", True)))
        for k in range(self.l_vistas.count()):
            it = self.l_vistas.item(k)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in c["vistas"] else Qt.Unchecked)
        self.c_escala.setCurrentIndex(2 if c["escala"] not in ("auto", None, "") else (1 if c["escala_igual"] else 0))
        try:
            self.s_escala.setValue(float(c["escala"]))
        except (TypeError, ValueError):
            pass
        self.k_contorno.setChecked(c["moldura_vistas"])
        self.k_titulos.setChecked(c["titulos"])
        car = c["carimbo"]
        {"nativo": self.r_nativo, "importado": self.r_import, "nenhum": self.r_nenhum}.get(car["modo"], self.r_nativo) \
            .setChecked(True)
        self._preencher_campos(car["campos"])
        self.s_cols.setValue(int(car["colunas"]))
        self.s_cw.setValue(float(car["largura"]))
        self.c_design.setCurrentIndex(max(0, self.c_design.findData(car["desenho"])))
        self.e_arq.setText(car.get("arquivo", ""))
        self.s_iw.setValue(float(car.get("largura_import", 180.0)))
        self.k_cor.setChecked(bool(car.get("colorido")))
        self._modo_carimbo()
        self._fmt_mudou()

    def _ler(self):
        c = copy.deepcopy(self.cfg)
        c["nome"] = self.e_nome.text().strip()
        c["numero"] = self.e_num.text().strip() or "PR-01"
        c["formato"] = self.c_fmt.currentText()
        c["pers_w"], c["pers_h"] = self.s_pw.value(), self.s_ph.value()
        c["paisagem"] = self.c_ori.currentIndex() == 0
        c["margem"] = self.s_marg.value()
        c["moldura_folha"] = self.k_borda.isChecked()
        c["alvo"] = self.c_alvo.currentData()
        c["estilo"] = PR.ESTILOS[self.c_estilo.currentText()]
        c["tags"] = self.k_tags.isChecked()
        c["vistas"] = [self.l_vistas.item(k).data(Qt.UserRole) for k in range(self.l_vistas.count())
                       if self.l_vistas.item(k).checkState() == Qt.Checked]
        modo = self.c_escala.currentIndex()
        c["escala"] = self.s_escala.value() if modo == 2 else "auto"
        c["escala_igual"] = modo == 1
        c["moldura_vistas"] = self.k_contorno.isChecked()
        c["titulos"] = self.k_titulos.isChecked()
        car = c["carimbo"]
        car["modo"] = "nativo" if self.r_nativo.isChecked() else "importado" if self.r_import.isChecked() else "nenhum"
        car["campos"] = self._campos()
        car["colunas"] = self.s_cols.value()
        car["largura"] = self.s_cw.value()
        car["desenho"] = self.c_design.currentData()
        car["arquivo"] = self.e_arq.text().strip()
        car["largura_import"] = self.s_iw.value()
        car["colorido"] = self.k_cor.isChecked()
        c["_sessao"] = self.s
        return c

    # ------------------------------------------------------------------ campos
    def _preencher_campos(self, campos):
        self.t_campos.setRowCount(0)
        for nome, valor in campos:
            self._add_campo(nome=nome, valor=valor)

    def _add_campo(self, *_a, nome="NOVO CAMPO", valor=""):
        r = self.t_campos.rowCount()
        self.t_campos.insertRow(r)
        for k, t in enumerate((nome, valor)):
            it = QTableWidgetItem(t)
            it.setBackground(LARANJA_CELULA)
            self.t_campos.setItem(r, k, it)

    def _del_campo(self):
        r = self.t_campos.currentRow()
        if r >= 0:
            self.t_campos.removeRow(r)

    def _campos(self):
        out = []
        for r in range(self.t_campos.rowCount()):
            a = self.t_campos.item(r, 0)
            b = self.t_campos.item(r, 1)
            if a is not None and a.text().strip():
                out.append([a.text().strip(), b.text() if b is not None else ""])
        return out

    def _restaurar(self):
        self._preencher_campos(PR.CAMPOS_PADRAO)

    def _sugerir(self):
        d = PR.dados_projeto(self.s)
        txt = ", ".join(d["linhas"][:12]) + ("…" if len(d["linhas"]) > 12 else "")
        existentes = {self.t_campos.item(r, 0).text().strip().upper(): r for r in range(self.t_campos.rowCount())
                      if self.t_campos.item(r, 0) is not None}
        for nome, valor in (("LINHAS", txt), ("EQUIPAMENTOS", ", ".join(d["equips"][:12]))):
            if not valor:
                continue
            if nome in existentes:
                self.t_campos.item(existentes[nome], 1).setText(valor)
            else:
                self._add_campo(nome=nome, valor=valor)

    # ------------------------------------------------------------------ reações
    def _fmt_mudou(self, *_a):
        pers = self.c_fmt.currentText() == PR.PERSONALIZADO
        self.s_pw.setEnabled(pers)
        self.s_ph.setEnabled(pers)

    def _preset(self, i):
        if i <= 0:
            return
        chaves = PR.PRESETS_VISTAS[self.c_preset.currentText()]
        for k in range(self.l_vistas.count()):
            it = self.l_vistas.item(k)
            it.setCheckState(Qt.Checked if it.data(Qt.UserRole) in chaves else Qt.Unchecked)

    def _modo_carimbo(self, *_a):
        self.g_nativo.setEnabled(self.r_nativo.isChecked())
        self.g_import.setEnabled(self.r_import.isChecked())
        self.t_campos.setEnabled(not self.r_nenhum.isChecked())

    def _procurar(self):
        arq, _ = QFileDialog.getOpenFileName(self, "Carimbo (DXF ou DWG)", self.e_arq.text() or "",
                                             "Desenhos CAD (*.dxf *.dwg);;Todos (*.*)")
        if not arq:
            return
        self.e_arq.setText(arq)
        try:
            info = PR.info_carimbo(arq)
            self.l_info.setText("%d entidades · %.0f × %.0f mm no arquivo" % (info["n"], info["w"], info["h"]))
            self.s_iw.setValue(max(20.0, min(1500.0, info["w"])))
            self.r_import.setChecked(True)
        except Exception as e:  # noqa: BLE001
            self.l_info.setText("")
            QMessageBox.warning(self, "Carimbo", str(e))

    def _recarregar_destinos(self):
        self.c_destino.blockSignals(True)
        self.c_destino.clear()
        self.c_destino.addItem("➕ Nova prancha", None)
        for k, c in enumerate(self.s.viewport.scene.compositions):
            self.c_destino.addItem("%s  (%s)" % (c.name, c.paper), k)
        self.c_destino.blockSignals(False)
        self._destino_mudou()

    def _comp_destino(self):
        k = self.c_destino.currentData()
        comps = self.s.viewport.scene.compositions
        return comps[k] if k is not None and 0 <= k < len(comps) else None

    def _destino_mudou(self, *_a):
        existe = self._comp_destino() is not None
        self.b_criar.setEnabled(not existe)
        for b in (self.b_carimbo, self.b_reorg, self.b_abrir, self.b_pdf):
            b.setEnabled(existe)
        self.abas.setTabEnabled(0, not existe)
        self.abas.setTabEnabled(1, not existe)
        if existe:
            self.abas.setCurrentIndex(2)

    def _msg(self, txt, erro=False):
        self.l_msg.setStyleSheet("color: %s;" % ("#e05555" if erro else "#4aa86a"))
        self.l_msg.setText(txt)

    # ------------------------------------------------------------------ ações
    def _validar(self, cfg):
        car = cfg["carimbo"]
        if car["modo"] == "importado" and not car["arquivo"]:
            raise RuntimeError("Escolha o arquivo DXF/DWG do carimbo (aba 3).")
        if cfg["alvo"] == "sel" and not self._selecao():
            raise RuntimeError("Nada selecionado no desenho para usar como conteúdo das vistas.")
        if not cfg["vistas"]:
            raise RuntimeError("Marque ao menos uma vista (aba 2).")

    def _selecao(self):
        try:
            return list(self.s.viewport.scene.selection)
        except Exception:
            return []

    def _criar(self):
        try:
            cfg = self._ler()
            self._validar(cfg)
            self._salvar()
            comp, avisos = PR.criar_prancha(self.s.viewport, cfg, self._selecao())
            self._recarregar_destinos()
            self.c_destino.setCurrentIndex(self.c_destino.count() - 1)
            PR.mostrar_no_compositor(self.s.janela, comp)
            self._msg("Prancha “%s” criada (%s, %d vista(s)). %s" % (comp.name, comp.paper, len(comp.frames),
                                                                      " ".join(avisos)))
            self._proximo_numero()
        except Exception as e:  # noqa: BLE001
            log.exception("pranchas: criar")
            self._msg(str(e), True)

    def _proximo_numero(self):
        n = self.e_num.text().strip()
        import re
        m = re.search(r"(\d+)\s*$", n)
        if m:
            novo = n[:m.start()] + str(int(m.group(1)) + 1).zfill(len(m.group(1)))
            self.e_num.setText(novo)

    def _aplicar_carimbo(self):
        comp = self._comp_destino()
        if comp is None:
            return
        try:
            cfg = self._ler()
            self._validar(dict(cfg, vistas=["x"], alvo="tub"))
            self._salvar()
            av = PR.aplicar_carimbo(self.s.viewport, comp, cfg["carimbo"], nome=comp.name, numero=cfg["numero"],
                                    sessao=self.s)
            PR.mostrar_no_compositor(self.s.janela, comp)
            self._msg("Carimbo aplicado em “%s”. %s" % (comp.name, " ".join(av)))
        except Exception as e:  # noqa: BLE001
            log.exception("pranchas: carimbo")
            self._msg(str(e), True)

    def _reorganizar(self):
        comp = self._comp_destino()
        if comp is None:
            return
        try:
            av = PR.reorganizar_vistas(self.s.viewport, comp, sessao=self.s, alvo=self.c_alvo.currentData() or "tub",
                                       selecao=self._selecao())
            PR.mostrar_no_compositor(self.s.janela, comp)
            self._msg("Vistas reorganizadas. %s" % " ".join(av), bool(av))
        except Exception as e:  # noqa: BLE001
            log.exception("pranchas: reorganizar")
            self._msg(str(e), True)

    def _abrir(self):
        comp = self._comp_destino()
        if comp is not None:
            PR.mostrar_no_compositor(self.s.janela, comp)

    def _pdf(self):
        comp = self._comp_destino()
        if comp is None:
            return
        arq, _ = QFileDialog.getSaveFileName(self, "Exportar PDF", "%s.pdf" % comp.name, "PDF (*.pdf)")
        if not arq:
            return
        try:
            cw = PR.mostrar_no_compositor(self.s.janela, comp)
            try:
                cw.refresh_all_frames()
            except Exception:
                pass
            cw.export_pdf(arq)
            self._msg("PDF salvo em %s" % arq)
        except Exception as e:  # noqa: BLE001
            log.exception("pranchas: pdf")
            self._msg(str(e), True)
