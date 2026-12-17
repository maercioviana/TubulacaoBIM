# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogos de equipamentos: lista no desenho, bocais, catálogo e editor."""
from __future__ import annotations

import copy
import csv

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton,
    QTabWidget, QVBoxLayout, QWidget,
)

from . import equip as E
from . import host
from . import modelo as M
from . import tabelas as T
from .dialogos import _item, _tabela
from .estilo import ESTILO, banner, calc, ed, legenda


def _spin(a, b, val, suf, dec=0, passo=100):
    sp = ed(QDoubleSpinBox())
    sp.setRange(a, b)
    sp.setDecimals(dec)
    sp.setSingleStep(passo)
    sp.setSuffix(suf)
    sp.setValue(val)
    return sp


def _ligado(b, linhas):
    for l in linhas:
        P = l.get("pontos") or []
        for p in (P[0], P[-1]) if len(P) >= 2 else ():
            if M.vlen(M.sub(tuple(p), tuple(b["pos"]))) < 130.0:
                return l["tag"]
    return ""


# =================================================================== lista / bocais / catálogo
class DialogoEquipamentos(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Equipamentos de processo")
        self.resize(1100, 620)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        bn = banner("🏭  EQUIPAMENTOS — índice do desenho, bocais e catálogo de referência (dimensões típicas; o "
                    "equipamento real vem da folha de dados do fabricante).")
        bn.setProperty("modo", "leitura")
        lay.addWidget(bn)
        self.abas = QTabWidget()
        lay.addWidget(self.abas, 1)
        # índice
        w = QWidget()
        v = QVBoxLayout(w)
        self.t_idx = _tabela(["Tag", "Equipamento", "Grupo", "Dimensões", "Base (x; y; z) m", "Rotação", "Bocais", "NR-13"])
        self.t_idx.itemDoubleClicked.connect(self._ir)
        v.addWidget(self.t_idx, 1)
        self.l_res = QLabel()
        v.addWidget(self.l_res)
        h = QHBoxLayout()
        h.addStretch(1)
        for txt, fn in (("✎ Editar selecionado…", self._editar), ("Atualizar", self.atualizar),
                        ("Exportar CSV…", self._csv_idx)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            h.addWidget(b)
        v.addLayout(h)
        self.abas.addTab(w, "No desenho (índice)")
        # bocais
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        self.t_boc = _tabela(["Equipamento", "Tag do bocal", "Função", "Diâmetro", "Classe/PN", "Face do flange (x; y; z) m",
                              "Saída", "Tubulação ligada"])
        v2.addWidget(self.t_boc, 1)
        h2 = QHBoxLayout()
        h2.addStretch(1)
        b2 = QPushButton("Exportar CSV…")
        b2.clicked.connect(self._csv_boc)
        h2.addWidget(b2)
        v2.addLayout(h2)
        self.abas.addTab(w2, "Bocais (conexões)")
        # catálogo
        w3 = QWidget()
        v3 = QVBoxLayout(w3)
        t = _tabela(["Equipamento", "Grupo", "Tag", "Descrição", "Norma", "NR-13", "Aplicação", "Bocais"])
        catalogo = [(k, c) for k, c in E.EQUIPAMENTOS.items() if c["grupo"]]
        t.setRowCount(len(catalogo))
        for i, (k, c) in enumerate(catalogo):
            for j, x in enumerate([c["nome"], c["grupo"], c["pref"], c["descricao"], c["norma"], c["nr13"], c["aplicacao"],
                                   c["bocais"]]):
                t.setItem(i, j, _item(x, False, Qt.AlignLeft | Qt.AlignVCenter))
        t.resizeColumnsToContents()
        v3.addWidget(t, 1)
        self.abas.addTab(w3, "Catálogo de referência")
        self.chaves = {}
        self.rows_idx, self.rows_boc = [], []
        self.atualizar()

    def atualizar(self):
        pares = self.s.equips_cache()
        linhas = [l for _g, l in self.s.linhas_cache()]
        self.chaves = {id(g): g for g, _ in pares}
        self.t_idx.setRowCount(len(pares))
        self.rows_idx = []
        for i, (g, eq) in enumerate(sorted(pares, key=lambda p: p[1]["tag"])):
            cat = E.EQUIPAMENTOS[eq["tipo"]]
            vals = [eq["tag"], cat["nome"], cat["grupo"], E.dimensoes_txt(eq),
                    "%.2f; %.2f; %.2f" % (eq["x"] / 1000, eq["y"] / 1000, eq["z"] / 1000), "%.0f°" % eq["yaw"],
                    len(eq.get("bocais", [])), cat["nr13"]]
            self.rows_idx.append(vals)
            for j, x in enumerate(vals):
                it = _item(x, False, Qt.AlignLeft | Qt.AlignVCenter if j in (1, 2, 7) else Qt.AlignCenter)
                it.setData(Qt.UserRole, id(g))
                self.t_idx.setItem(i, j, it)
        self.t_idx.resizeColumnsToContents()
        self.l_res.setText("%d equipamento(s). Clique duas vezes para selecionar no desenho." % len(pares))
        # bocais
        self.rows_boc = []
        for g, eq in sorted(pares, key=lambda p: p[1]["tag"]):
            for b in eq.get("bocais", []):
                self.rows_boc.append([eq["tag"], b.get("tag") or b["nome"], b["desc"], "%s (DN %d)" % (E.rotulo_bocal(b), b["dn"]),
                                      b["classe"], "%.2f; %.2f; %.2f" % tuple(c / 1000 for c in b["pos"]),
                                      "(%.0f; %.0f; %.0f)" % tuple(b["dir"]), _ligado(b, linhas) or "— livre —"])
        self.t_boc.setRowCount(len(self.rows_boc))
        for i, r in enumerate(self.rows_boc):
            for j, x in enumerate(r):
                self.t_boc.setItem(i, j, _item(x, False, Qt.AlignLeft | Qt.AlignVCenter if j == 2 else Qt.AlignCenter))
        self.t_boc.resizeColumnsToContents()

    def _grupo_sel(self):
        r = self.t_idx.currentRow()
        if r < 0:
            return None
        return self.chaves.get(self.t_idx.item(r, 0).data(Qt.UserRole))

    def _ir(self, item):
        g = self.chaves.get(self.t_idx.item(item.row(), 0).data(Qt.UserRole))
        if g is not None:
            self.s.selecionar(g)

    def _editar(self):
        g = self._grupo_sel()
        if g is not None:
            self.s.abrir_editor_equip(g)

    def _csv(self, nome_padrao, cab, linhas):
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar", nome_padrao, "CSV (*.csv)")
        if not nome:
            return
        with open(nome, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(cab)
            for r in linhas:
                w.writerow(r)

    def _csv_idx(self):
        self._csv("lista_equipamentos.csv", ["Tag", "Equipamento", "Grupo", "Dimensões", "Base (m)", "Rotação", "Bocais",
                                             "NR-13"], self.rows_idx)

    def _csv_boc(self):
        self._csv("bocais_equipamentos.csv", ["Equipamento", "Bocal", "Função", "Diâmetro", "Classe/PN", "Face (m)",
                                              "Saída", "Tubulação ligada"], self.rows_boc)


# =================================================================== editor
class DialogoEditarEquip(QDialog):
    def __init__(self, sessao, grupo, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.g = grupo
        eq = host.dados_eq(grupo)
        self.eq = eq
        cat = E.EQUIPAMENTOS[eq["tipo"]]
        self.setWindowTitle("Editar equipamento %s" % eq["tag"])
        self.resize(560, 760)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        self.banner = banner("✎  EDITANDO o equipamento  %s  —  %s.\nAltere os campos caramelo e clique no botão caramelo para "
                             "aplicar." % (eq["tag"], cat["nome"]), "edicao")
        lay.addWidget(self.banner)
        lay.addWidget(legenda())
        box = QGroupBox("① Identificação e dimensões")
        f = QFormLayout(box)
        self.ed_tag = ed(QLineEdit(eq["tag"]))
        self.l_tipo = calc(cat["nome"])
        self.sp_D = _spin(100, 60000, eq["D"] or 100, " mm")
        self.sp_L = _spin(0, 100000, eq["L"], " mm")
        self.sp_e = _spin(0.4, 4.0, eq["escala"], " ×", 2, 0.1)
        self.sp_D.setEnabled("D" in cat["editaveis"])
        self.sp_L.setEnabled("L" in cat["editaveis"])
        self.sp_e.setEnabled("escala" in cat["editaveis"])
        f.addRow("Tag:", self.ed_tag)
        f.addRow("Tipo:", self.l_tipo)
        f.addRow("Diâmetro (D):", self.sp_D)
        f.addRow("Comprimento / altura (L):", self.sp_L)
        f.addRow("Porte (escala):", self.sp_e)
        lay.addWidget(box)
        box2 = QGroupBox("② Bocais (flanges)")
        f2 = QFormLayout(box2)
        self.cb_p, self.cb_a, self.cb_c = ed(QComboBox()), ed(QComboBox()), ed(QComboBox())
        for nps in E.NPS_ORDEM:
            r = T.linha("ACO_B3610", nps)
            for cb in (self.cb_p, self.cb_a):
                cb.addItem('NPS %s"  (DN %d)' % (nps, r["dn"]), nps)
        for cl in T.CLASSES_FLANGE:
            self.cb_c.addItem(cl, cl)
        self.cb_p.setCurrentIndex(self.cb_p.findData(eq["dn_proc"]))
        self.cb_a.setCurrentIndex(self.cb_a.findData(eq["dn_aux"]))
        self.cb_c.setCurrentIndex(max(0, self.cb_c.findData(eq["classe"])))
        f2.addRow("DN principais:", self.cb_p)
        f2.addRow("DN secundários:", self.cb_a)
        f2.addRow("Classe/PN:", self.cb_c)
        lay.addWidget(box2)
        box3 = QGroupBox("③ Posição (base do equipamento)")
        f3 = QFormLayout(box3)
        self.sp_x = _spin(-1e7, 1e7, eq["x"], " mm", 1, 100)
        self.sp_y = _spin(-1e7, 1e7, eq["y"], " mm", 1, 100)
        self.sp_z = _spin(-1e5, 1e6, eq["z"], " mm", 1, 100)
        self.sp_yaw = _spin(-360, 360, eq["yaw"], " °", 1, 15)
        f3.addRow("X:", self.sp_x)
        f3.addRow("Y:", self.sp_y)
        f3.addRow("Z (elevação):", self.sp_z)
        f3.addRow("Rotação em Z:", self.sp_yaw)
        lay.addWidget(box3)
        box4 = QGroupBox("④ Bocais calculados (somente leitura)")
        v4 = QVBoxLayout(box4)
        self.t = _tabela(["Bocal", "Função", "Diâmetro", "Face (x; y; z) m", "Ligado a"])
        self.t.setStyleSheet("QTableWidget { border: 1px dashed #8a8f99; }")
        v4.addWidget(self.t)
        lay.addWidget(box4, 1)
        self._tabela_bocais(eq.get("bocais", []))
        b = QPushButton("APLICAR ALTERAÇÕES AO EQUIPAMENTO %s" % eq["tag"])
        b.setProperty("acao", "primaria")
        b.clicked.connect(self._aplicar)
        lay.addWidget(b)
        self.l_msg = QLabel("")
        lay.addWidget(self.l_msg)

    def _tabela_bocais(self, bocais):
        linhas = [l for _g, l in self.s.linhas_cache()]
        self.t.setRowCount(len(bocais))
        for i, bc in enumerate(bocais):
            vals = [bc["nome"], bc["desc"], E.rotulo_bocal(bc), "%.2f; %.2f; %.2f" % tuple(c / 1000 for c in bc["pos"]),
                    _ligado(bc, linhas) or "—"]
            for j, x in enumerate(vals):
                self.t.setItem(i, j, _item(x, False, Qt.AlignLeft | Qt.AlignVCenter if j == 1 else Qt.AlignCenter))
        self.t.resizeColumnsToContents()

    def _aplicar(self):
        eq = copy.deepcopy(self.eq)
        eq.update(tag=self.ed_tag.text().strip() or eq["tag"], D=self.sp_D.value(), L=self.sp_L.value(),
                  escala=self.sp_e.value(), dn_proc=self.cb_p.currentData(), dn_aux=self.cb_a.currentData(),
                  classe=self.cb_c.currentData(), x=self.sp_x.value(), y=self.sp_y.value(), z=self.sp_z.value(),
                  yaw=self.sp_yaw.value() % 360.0)
        if self.s.aplicar_equip(self.g, eq):
            self.eq = host.dados_eq(self.g)
            self._tabela_bocais(self.eq.get("bocais", []))
            self.l_msg.setText("✔ Aplicado. (Ctrl+Z desfaz.)")
