# SPDX-License-Identifier: GPL-3.0-or-later
"""Editor do projeto: árvore com TODAS as linhas, peças/instrumentos/suportes e equipamentos do desenho, com todos os
parâmetros editáveis a qualquer momento (depois do lançamento). Cada «Aplicar» é um passo de desfazer (Ctrl+Z)."""
from __future__ import annotations

import copy
import logging
import math

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
    QPlainTextEdit, QPushButton, QScrollArea, QSpinBox, QSplitter, QStackedWidget, QTableWidget, QTableWidgetItem,
    QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget,
)

from . import corte as C
from . import equip as E
from . import host
from . import modelo as M
from . import tabelas as T
from .estilo import ESTILO, banner, calc, ed, legenda

log = logging.getLogger("ingetrazo.plugins.tubulacao_industrial")


# ------------------------------------------------------------------ utilidades
def _spin(lo, hi, val, suf=" mm", dec=1, passo=100.0):
    s = QDoubleSpinBox()
    s.setRange(lo, hi)
    s.setDecimals(dec)
    s.setSingleStep(passo)
    s.setSuffix(suf)
    s.setValue(val)
    s.setGroupSeparatorShown(False)
    return ed(s)


def _combo(itens):
    c = QComboBox()
    for txt, dado in itens:
        c.addItem(txt, dado)
    return ed(c)


def _set(c, dado):
    i = c.findData(dado)
    if i >= 0:
        c.setCurrentIndex(i)


def _scroll(w):
    sc = QScrollArea()
    sc.setWidgetResizable(True)
    sc.setWidget(w)
    return sc


def nome_item(it):
    """Nome legível de um item da linha (válvula, instrumento, suporte…)."""
    k = it.get("tipo")
    if k == "SUPPORT":
        return "Suporte — " + T.SUPORTES.get(it.get("sup"), "?")
    if k == "INSTR":
        return T.INSTRUMENTOS.get(it.get("ins"), {}).get("nome", "Instrumento")
    if k == "REDUCER":
        return "Redução excêntrica" if it.get("exc") else "Redução concêntrica"
    if k == "JOINT":
        return "Junta flangeada"
    if k in T.INSTRUMENTOS:
        return T.INSTRUMENTOS[k]["nome"]
    return T.VALVULAS.get(k, str(k))


def eh_instrumento(it):
    return it.get("tipo") == "INSTR" or it.get("tipo") in T.INSTR_LINHA


def cid_de_item(it):
    k = it.get("tipo")
    if k == "SUPPORT":
        return "SUP_" + it.get("sup", "SHOE")
    if k == "INSTR":
        return "INS_" + it.get("ins", "")
    if k in T.INSTR_LINHA:
        return "INS_" + k
    if k == "REDUCER":
        return "REDEXC" if it.get("exc") else "REDCONC"
    return k


def lista_tipos():
    """[(rótulo, cid)] de tudo o que pode ser um item da linha."""
    out = []
    for k, n in T.VALVULAS.items():
        if k not in T.INSTR_LINHA:
            out.append(("Válvula/peça · " + n, k))
    out += [("Redução concêntrica", "REDCONC"), ("Redução excêntrica", "REDEXC"), ("Junta flangeada", "JOINT")]
    for k in T.INSTR_LINHA:
        out.append(("Instrumento em linha · " + T.INSTRUMENTOS[k]["nome"], "INS_" + k))
    for k in T.INSTR_TOMADA:
        out.append(("Instrumento de tomada · " + T.INSTRUMENTOS[k]["nome"], "INS_" + k))
    for k, n in T.SUPORTES.items():
        out.append(("Suporte · " + n, "SUP_" + k))
    return out


# =================================================================== diálogo: cortar um trecho em partes
class DialogoCortes(QDialog):
    """Divide UM trecho em vários por pontos de corte (distâncias) e deixa marcar quais partes suprimir."""

    def __init__(self, tag, seg, L, parent=None):
        super().__init__(parent)
        self.L = L
        self.setWindowTitle("Cortar o trecho %d da linha %s em partes" % (seg + 1, tag))
        self.setStyleSheet(ESTILO)
        self.resize(560, 460)
        v = QVBoxLayout(self)
        v.addWidget(banner("✂  O trecho tem %.0f mm. Informe os PONTOS DE CORTE (mm desde o início do trecho, separados por ';') e "
                           "marque as partes que devem ser SUPRIMIDAS." % L, "edicao"))
        f = QFormLayout()
        self.e = ed(QLineEdit())
        self.e.setPlaceholderText("ex.: 1000; 2500; 4000")
        self.e.textChanged.connect(self._partes)
        f.addRow("Pontos de corte (mm):", self.e)
        v.addLayout(f)
        h = QHBoxLayout()
        for txt, n in (("Dividir em 2 iguais", 2), ("em 3", 3), ("em 4", 4)):
            b = QPushButton(txt)
            b.clicked.connect(lambda _c=False, k=n: self.e.setText("; ".join("%.0f" % (L * i / k) for i in range(1, k))))
            h.addWidget(b)
        v.addLayout(h)
        self.t = QTableWidget(0, 4)
        self.t.setHorizontalHeaderLabels(["Parte", "De (mm)", "Até (mm)", "Suprimir"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.verticalHeader().setVisible(False)
        v.addWidget(self.t, 1)
        self.l_msg = QLabel("")
        self.l_msg.setWordWrap(True)
        v.addWidget(self.l_msg)
        h2 = QHBoxLayout()
        ok = QPushButton("CORTAR E SUPRIMIR AS MARCADAS")
        ok.setProperty("acao", "primaria")
        ok.clicked.connect(self._ok)
        ca = QPushButton("Cancelar")
        ca.clicked.connect(self.reject)
        h2.addWidget(ok)
        h2.addWidget(ca)
        v.addLayout(h2)
        self.cortes = []
        self.suprimir = []
        self._partes()

    def _ler(self):
        txt = self.e.text().replace(",", ".").replace(" ", "")
        out = [float(x) for x in txt.split(";") if x]
        for a, b in zip(out, out[1:]):
            if b <= a + 1.0:
                raise ValueError("os pontos devem estar em ordem crescente")
        if out and (out[0] <= 1.0 or out[-1] >= self.L - 1.0):
            raise ValueError("os pontos devem ficar entre 0 e %.0f mm" % self.L)
        return out

    def _partes(self):
        marcados = [self.t.cellWidget(i, 3).isChecked() for i in range(self.t.rowCount())] if self.t.rowCount() else []
        try:
            cs = self._ler()
            self.l_msg.setText("")
        except ValueError as ex:
            self.l_msg.setText("⚠ %s" % ex)
            return
        lim = [0.0] + cs + [self.L]
        self.t.setRowCount(len(lim) - 1)
        for i in range(len(lim) - 1):
            for j, txt in enumerate(("Parte %d" % (i + 1), "%.0f" % lim[i], "%.0f  (%.0f mm)" % (lim[i + 1], lim[i + 1] - lim[i]))):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.t.setItem(i, j, it)
            k = QCheckBox()
            k.setChecked(marcados[i] if i < len(marcados) else False)
            self.t.setCellWidget(i, 3, k)

    def _ok(self):
        try:
            self.cortes = self._ler()
        except ValueError as ex:
            self.l_msg.setText("⚠ %s" % ex)
            return
        if not self.cortes:
            self.l_msg.setText("⚠ Informe ao menos um ponto de corte.")
            return
        self.suprimir = [self.t.cellWidget(i, 3).isChecked() for i in range(self.t.rowCount())]
        self.accept()


# =================================================================== página: linha
class PaginaLinha(QWidget):
    def __init__(self, ed_):
        super().__init__()
        self.ed = ed_
        self.s = ed_.s
        self.g = None
        self.l = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.banner = banner("", "edicao")
        v.addWidget(self.banner)
        from .ui import EditorLinha
        self.dados = EditorLinha()
        self.abas = QTabWidget()
        v.addWidget(self.abas, 1)
        self.abas.addTab(_scroll(self.dados), "Dados, material e projeto")
        # pontos
        w = QWidget()
        pv = QVBoxLayout(w)
        pv.addWidget(QLabel("Coordenadas absolutas dos vértices (mm). Células caramelo = editáveis. Inserir divide o trecho "
                            "no meio; remover junta os trechos vizinhos (peças e derivações são reposicionadas)."))
        self.t = QTableWidget(0, 5)
        self.t.setHorizontalHeaderLabels(["Ponto", "X (mm)", "Y (mm)", "Z (mm)", "Trecho (mm)"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t.verticalHeader().setVisible(False)
        pv.addWidget(self.t, 1)
        h = QHBoxLayout()
        for txt, fn in (("＋ Inserir ponto depois do selecionado", self._inserir), ("− Remover ponto selecionado", self._remover),
                        ("＋ Acrescentar no fim", self._acrescentar)):
            b = QPushButton(txt)
            b.clicked.connect(fn)
            h.addWidget(b)
        pv.addLayout(h)
        gs = QGroupBox("Seccionar e remover trechos")
        fs = QFormLayout(gs)
        self.s_dist = _spin(0.0, 1e7, 0.0, " mm", 1, 100.0)
        self.s_dist.setToolTip("0 = exatamente no ponto selecionado; >0 = a essa distância depois dele, sobre o trecho seguinte")
        self.c_ext = _combo([("Livre (sem conexão)", "LIVRE"), ("Flange", "FLANGE"), ("Tampão (cap)", "TAMPAO")])
        self.e_novo = ed(QLineEdit())
        self.e_novo.setPlaceholderText("tag da nova linha (vazio = automática)")
        fs.addRow("Seccionar a (depois do ponto selecionado):", self.s_dist)
        fs.addRow("Extremidades criadas nos cortes:", self.c_ext)
        fs.addRow("Tag da linha que nasce do corte:", self.e_novo)
        hb = QHBoxLayout()
        b1 = QPushButton("✂ Seccionar a linha")
        b1.setToolTip("Corta a linha no ponto escolhido: o 1º pedaço mantém a tag e o 2º vira uma nova linha")
        b1.clicked.connect(self._seccionar)
        b2 = QPushButton("🗑 Remover trecho(s) selecionado(s)")
        b2.setToolTip("Uma linha da tabela = o trecho que sai dela; várias linhas = todos os trechos entre a primeira e a "
                      "última. O que sobra vira uma ou duas linhas.")
        b2.clicked.connect(self._remover_trechos)
        b3 = QPushButton("✂ Cortar o trecho em partes e suprimir…")
        b3.setToolTip("Divide o trecho do ponto selecionado em várias partes (por distâncias) e remove as que você marcar")
        b3.clicked.connect(self._cortar_partes)
        hb.addWidget(b1)
        hb.addWidget(b2)
        fs.addRow(hb)
        fs.addRow(b3)
        b4 = QPushButton("✂ Marcar o trecho a suprimir no desenho (clicando 2 pontos)")
        b4.setToolTip("Ativa a ferramenta visual: clique o 1º ponto e o 2º na tubulação; o trecho entre eles é suprimido")
        b4.clicked.connect(lambda: self.s.ativar_corte(self.g))
        fs.addRow(b4)
        pv.addWidget(gs)
        self.abas.addTab(w, "Pontos")
        # ações
        h2 = QHBoxLayout()
        b = QPushButton("APLICAR À LINHA")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self.aplicar)
        be = QPushButton("⚙ Engenharia / cálculo…")
        be.clicked.connect(lambda: self.s.abrir_engenharia(self.g))
        bs = QPushButton("⛯ Auto-suportes")
        bs.clicked.connect(lambda: self.s.auto_suportes(self.g))
        bd = QPushButton("⎘ Reler do desenho")
        bd.clicked.connect(lambda: self.carregar(self.g))
        bi = QPushButton("⇄ Inverter fluxo")
        bi.setToolTip("Troca o sentido do fluxo desta linha; o desenho e as conexões não mudam")
        bi.clicked.connect(self._inverter_fluxo)
        for x in (b, bi, be, bs, bd):
            h2.addWidget(x)
        v.addLayout(h2)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)

    def carregar(self, g):
        self.g = g
        self.l = host.dados(g)
        self.dados.carregar(self.l)
        self.banner.setText("✎  EDITANDO a linha  %s  —  altere qualquer campo e clique em APLICAR À LINHA.   Fluxo: %s." % (
            self.l["tag"], "do último ponto para o P1 (invertido)" if self.l.get("fluxo_inv") else "do P1 para o último ponto"))
        self._tabela()
        self.msg.setText("")

    def _inverter_fluxo(self):
        try:
            l = self._atual()                            # leva junto o que está na tela e ainda não foi aplicado
        except ValueError:
            self.msg.setText("Coordenada inválida na tabela de pontos.")
            return
        if self.s.inverter_fluxo(self.g, l):
            self.ed.depois_de_aplicar(("L", id(self.g)))

    # ---- pontos
    def _tabela(self, sel=None):
        P = self.l["pontos"]
        self.t.blockSignals(True)
        self.t.setRowCount(len(P))
        for i, p in enumerate(P):
            it = QTableWidgetItem("P%d" % (i + 1))
            it.setFlags(it.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(i, 0, it)
            for k in range(3):
                c = QTableWidgetItem("%.1f" % p[k])
                c.setBackground(self.ed.cor_edit)
                self.t.setItem(i, 1 + k, c)
            c = QTableWidgetItem("—" if i == 0 else "%.1f" % M.vlen(M.sub(tuple(p), tuple(P[i - 1]))))
            c.setFlags(c.flags() & ~Qt.ItemIsEditable)
            self.t.setItem(i, 4, c)
        self.t.blockSignals(False)
        if sel is not None and 0 <= sel < len(P):
            self.t.selectRow(sel)

    def _ler_pontos(self):
        P = []
        for i in range(self.t.rowCount()):
            P.append([float(self.t.item(i, 1 + k).text().replace(",", ".")) for k in range(3)])
        return P

    def _sel(self):
        r = self.t.currentRow()
        return r if r >= 0 else self.t.rowCount() - 1

    def _inserir(self):
        try:
            self.l["pontos"] = self._ler_pontos()
        except ValueError:
            self.msg.setText("Coordenada inválida.")
            return
        P = self.l["pontos"]
        i = min(self._sel(), len(P) - 2)
        if i < 0:
            return
        L = M.vlen(M.sub(tuple(P[i + 1]), tuple(P[i])))
        half = L / 2.0
        for lst in (self.l["itens"], self.l.get("ramais", [])):
            for x in lst:
                if x["seg"] > i:
                    x["seg"] += 1
                elif x["seg"] == i and x["pos"] > half:
                    x["seg"] = i + 1
                    x["pos"] -= half
        P.insert(i + 1, [(P[i][k] + P[i + 1][k]) / 2.0 for k in range(3)])
        self._tabela(i + 1)

    def _acrescentar(self):
        try:
            self.l["pontos"] = self._ler_pontos()
        except ValueError:
            self.msg.setText("Coordenada inválida.")
            return
        P = self.l["pontos"]
        if len(P) >= 2:
            d = M.unit(M.sub(tuple(P[-1]), tuple(P[-2])))
        else:
            d = (1.0, 0.0, 0.0)
        P.append([P[-1][k] + d[k] * 1000.0 for k in range(3)])
        self._tabela(len(P) - 1)

    def _remover(self):
        try:
            self.l["pontos"] = self._ler_pontos()
        except ValueError:
            self.msg.setText("Coordenada inválida.")
            return
        P = self.l["pontos"]
        if len(P) <= 2:
            self.msg.setText("A linha precisa de ao menos 2 pontos.")
            return
        k = self._sel()
        n = len(P)
        listas = (self.l["itens"], self.l.get("ramais", []))
        if k == 0:
            for lst in listas:
                lst[:] = [x for x in lst if x["seg"] != 0]
                for x in lst:
                    x["seg"] -= 1
        elif k == n - 1:
            for lst in listas:
                lst[:] = [x for x in lst if x["seg"] != n - 2]
        else:
            len0 = M.vlen(M.sub(tuple(P[k]), tuple(P[k - 1])))
            for lst in listas:
                for x in lst:
                    if x["seg"] == k:
                        x["seg"] = k - 1
                        x["pos"] += len0
                    elif x["seg"] > k:
                        x["seg"] -= 1
        P.pop(k)
        self._tabela(min(k, len(P) - 1))

    # ---- seccionar / remover trechos
    def _atual(self):
        """Linha com o que está na tela (dados + pontos), sem aplicar."""
        pts = self._ler_pontos()
        base = host.dados(self.g)
        base.update(pontos=pts, itens=copy.deepcopy(self.l["itens"]), ramais=copy.deepcopy(self.l.get("ramais", [])))
        return self.dados.ler(base)

    @staticmethod
    def _fatia(l, a, b):
        """Pedaço da linha com os pontos a..b (inclusive); peças e derivações dos trechos a..b-1 vão junto."""
        n = copy.deepcopy(l)
        n["pontos"] = [list(p) for p in l["pontos"][a:b + 1]]
        n["itens"] = [dict(x, seg=x["seg"] - a) for x in copy.deepcopy(l["itens"]) if a <= x["seg"] < b]
        n["ramais"] = [dict(x, seg=x["seg"] - a) for x in copy.deepcopy(l.get("ramais", [])) if a <= x["seg"] < b]
        if a > 0:
            n["anexo_M"] = 0.0
        return n

    def _ext(self, l):
        v = self.c_ext.currentData()
        if v != "LIVRE" and not T.ESPECS[l["spec"]]["flange"]:
            return "LIVRE"
        return v

    def _tag_novo(self, l):
        usados = self.s.usados(None)
        t = self.e_novo.text().strip()
        if t:
            return t if t not in usados else None
        for suf in ("-B", "-C", "-D", "-E", "-F", "-G", "-H"):
            c = l["tag"] + suf
            if c not in usados:
                return c
        return host.tag_livre(self.s.scene, T.sigla(l.get("servico")) + "-")

    def _gravar_pedacos(self, a, b, msg):
        """a = linha que continua no grupo atual (ou None); b = linha nova em grupo próprio (ou None)."""
        from core.history import InsertGroupCommand
        s = self.s
        cmds = []
        g = self.g
        if a is None and b is not None:
            a, b = b, None
        cmds.append(host.cmd_rebuild(g, s.partes_linha(a, g), selecionar=False))
        if b is not None:
            gb = host.make_group(s.partes_linha(b, g), layer=getattr(g, "layer", None))
            cmds.append(InsertGroupCommand(gb))
        err = host.executar(s.viewport, host.cmd_varios(cmds))
        if err:
            s.erro(err)
            return False
        s.flash(msg, 5000)
        s.atualizar()
        self.ed.depois_de_aplicar(("L", id(g)))
        return True

    def _gravar_lista(self, pecas, msg):
        """pecas[0] fica no grupo atual; as demais viram grupos novos."""
        from core.history import InsertGroupCommand
        s = self.s
        g = self.g
        cmds = [host.cmd_rebuild(g, s.partes_linha(pecas[0], g), selecionar=False)]
        for l2 in pecas[1:]:
            cmds.append(InsertGroupCommand(host.make_group(s.partes_linha(l2, g), layer=getattr(g, "layer", None))))
        err = host.executar(s.viewport, host.cmd_varios(cmds))
        if err:
            s.erro(err)
            return False
        s.flash(msg, 6000)
        s.atualizar()
        self.ed.depois_de_aplicar(("L", id(g)))
        return True

    def _cortar_partes(self):
        try:
            l = self._atual()
        except ValueError:
            self.msg.setText("Coordenada inválida na tabela de pontos.")
            return
        P = l["pontos"]
        n = len(P)
        k = self._sel()
        if k >= n - 1:
            k = n - 2
        L = M.vlen(M.sub(tuple(P[k + 1]), tuple(P[k])))
        dlg = DialogoCortes(l["tag"], k, L, self)
        if dlg.exec() != QDialog.Accepted:
            return
        cortes, sup = dlg.cortes, dlg.suprimir
        arc0 = C.acumulado(P)[k]
        lim = [0.0] + list(cortes) + [L]
        ivs = [(arc0 + lim[i], arc0 + lim[i + 1]) for i, flag in enumerate(sup) if flag]
        if not ivs:
            self.msg.setText("Nenhuma parte foi marcada para suprimir.")
            return
        r = C.cortar_trechos(l, ivs, self._ext(l), set(self.s.usados(None)))
        if r is None:
            self.msg.setText("Isso suprimiria a linha inteira. Para apagá-la, exclua o grupo no desenho.")
            return
        if r["itens_perdidos"] or r["ramais_perdidos"]:
            from PySide6.QtWidgets import QMessageBox
            q = QMessageBox.question(self, "Suprimir partes", "Serão removidas também %d peça(s)/instrumento(s)/suporte(s) e "
                                     "%d derivação(ões) sobre as partes suprimidas. Continuar?" %
                                     (len(r["itens_perdidos"]), len(r["ramais_perdidos"])))
            if q != QMessageBox.Yes:
                return
        pecas = r["pecas"]
        resto = " + ".join("%s (%d trecho(s))" % (x["tag"], len(x["pontos"]) - 1) for x in pecas)
        if self.s.gravar_cortes([(self.g, pecas)], "Trecho cortado em %d parte(s), %d suprimida(s). Restam: %s." % (
                len(sup), len(ivs), resto)):
            self.ed.depois_de_aplicar(("L", id(self.g)))

    def _seccionar(self):
        try:
            l = self._atual()
        except ValueError:
            self.msg.setText("Coordenada inválida na tabela de pontos.")
            return
        P = l["pontos"]
        n = len(P)
        k = self._sel()
        d = self.s_dist.value()
        if d > 0:                                    # cria o vértice sobre o trecho seguinte
            if k >= n - 1:
                self.msg.setText("Não há trecho depois do último ponto.")
                return
            L = M.vlen(M.sub(tuple(P[k + 1]), tuple(P[k])))
            if d >= L - 1.0:
                self.msg.setText("A distância (%.0f mm) é maior que o trecho (%.0f mm)." % (d, L))
                return
            u = M.unit(M.sub(tuple(P[k + 1]), tuple(P[k])))
            for lst in (l["itens"], l.get("ramais", [])):
                for x in lst:
                    if x["seg"] > k:
                        x["seg"] += 1
                    elif x["seg"] == k and x["pos"] > d:
                        x["seg"] = k + 1
                        x["pos"] -= d
            P.insert(k + 1, list(M.add(tuple(P[k]), M.mul(u, d))))
            k += 1
            n += 1
        if k <= 0 or k >= n - 1:
            self.msg.setText("Escolha um ponto intermediário (ou informe uma distância) para seccionar.")
            return
        tag2 = self._tag_novo(l)
        if tag2 is None:
            self.msg.setText("A tag %s já existe." % self.e_novo.text().strip())
            return
        ext = self._ext(l)
        A = self._fatia(l, 0, k)
        B = self._fatia(l, k, n - 1)
        A["fim"] = ext
        B["inicio"] = "FLANGE" if ext == "FLANGE" else "LIVRE"
        B["tag"] = tag2
        self._gravar_pedacos(A, B, "Linha %s seccionada: %s e %s." % (l["tag"], A["tag"], tag2))

    def _remover_trechos(self):
        try:
            l = self._atual()
        except ValueError:
            self.msg.setText("Coordenada inválida na tabela de pontos.")
            return
        P = l["pontos"]
        n = len(P)
        rows = sorted({ix.row() for ix in self.t.selectedIndexes()}) or [self._sel()]
        i, j = rows[0], rows[-1]
        if i == j:                                   # uma linha: o trecho que sai dela (ou, no último ponto, o que chega)
            if i >= n - 1:
                i = n - 2
            j = i + 1
        A = self._fatia(l, 0, i) if i >= 1 else None
        B = self._fatia(l, j, n - 1) if n - 1 - j >= 1 else None
        if A is None and B is None:
            self.msg.setText("Isso removeria a linha inteira. Para apagá-la, exclua o grupo no desenho.")
            return
        perdidos = [x for x in l["itens"] if i <= x["seg"] < j]
        rams = [x for x in l.get("ramais", []) if i <= x["seg"] < j]
        if perdidos or rams:
            from PySide6.QtWidgets import QMessageBox
            r = QMessageBox.question(self, "Remover trecho(s)", "Serão removidas também %d peça(s)/instrumento(s)/suporte(s) e "
                                     "%d derivação(ões) sobre esse trecho. Continuar?" % (len(perdidos), len(rams)))
            if r != QMessageBox.Yes:
                return
        ext = self._ext(l)
        if A is not None:
            A["fim"] = ext
        if B is not None:
            B["inicio"] = "FLANGE" if ext == "FLANGE" else "LIVRE"
            if A is not None:
                tag2 = self._tag_novo(l)
                if tag2 is None:
                    self.msg.setText("A tag %s já existe." % self.e_novo.text().strip())
                    return
                B["tag"] = tag2
        resto = " e ".join(x["tag"] for x in (A, B) if x is not None)
        self._gravar_pedacos(A, B, "Trecho(s) removido(s) de %s; restam: %s." % (l["tag"], resto))

    def aplicar(self):
        try:
            pts = self._ler_pontos()
        except ValueError:
            self.msg.setText("Coordenada inválida na tabela de pontos.")
            return
        base = host.dados(self.g)
        self.l["pontos"] = pts
        base.update(pontos=pts, itens=self.l["itens"], ramais=self.l.get("ramais", []))
        l = self.dados.ler(base)
        if self.s.aplicar(self.g, l):
            self.ed.depois_de_aplicar(("L", id(self.g)))


# =================================================================== página: item (peça / instrumento / suporte)
CAMPOS_META = ("faixa_min", "faixa_max", "unid", "ponto_aj", "fluido_i", "obs")


class PaginaItem(QWidget):
    def __init__(self, ed_):
        super().__init__()
        self.ed = ed_
        self.s = ed_.s
        self.g = None
        self.idx = 0
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.banner = banner("", "edicao")
        v.addWidget(self.banner)
        corpo = QWidget()
        cv = QVBoxLayout(corpo)

        g1 = QGroupBox("① Identificação")
        f1 = QFormLayout(g1)
        self.c_tipo = _combo(lista_tipos())
        self.e_tag = ed(QLineEdit())
        self.l_linha = calc("")
        f1.addRow("Tipo (pode ser trocado):", self.c_tipo)
        f1.addRow("Tag:", self.e_tag)
        f1.addRow("Linha:", self.l_linha)
        cv.addWidget(g1)

        g2 = QGroupBox("② Posição na linha")
        f2 = QFormLayout(g2)
        self.s_seg = ed(QSpinBox())
        self.s_seg.setMinimum(1)
        self.s_pos = _spin(0.0, 1e7, 0.0, " mm", 1, 50.0)
        self.l_lim = calc("")
        self.b_pos = QPushButton("📍 Escolher no desenho")
        self.b_pos.clicked.connect(self._escolher)
        f2.addRow("Trecho nº:", self.s_seg)
        f2.addRow("Distância do início do trecho (ao centro):", self.s_pos)
        f2.addRow("Intervalo livre:", self.l_lim)
        f2.addRow(self.b_pos)
        cv.addWidget(g2)

        self.g3 = QGroupBox("③ Montagem e orientação")
        f3 = QFormLayout(self.g3)
        self.c_fim = _combo([("Flangeada (FL)", "FL"), ("Solda de topo (BW)", "BW")])
        self.s_giro = _spin(-360.0, 360.0, 0.0, " °", 1, 15.0)
        self.k_inv = ed(QCheckBox("Inverter o sentido (contra o fluxo)"))
        self.c_para = _combo([])
        self.s_alt = _spin(0.0, 1e6, 300.0, " mm", 0, 50.0)
        self.e_alvo = ed(QLineEdit())
        self.l_fim, self.l_para, self.l_alt, self.l_alvo = (QLabel("Extremidades:"), QLabel("Reduz para:"),
                                                            QLabel("Altura / comprimento do suporte:"), QLabel("Fixado em:"))
        f3.addRow(self.l_fim, self.c_fim)
        f3.addRow("Giro em torno do eixo do tubo:", self.s_giro)
        f3.addRow(self.k_inv)
        f3.addRow(self.l_para, self.c_para)
        f3.addRow(self.l_alt, self.s_alt)
        f3.addRow(self.l_alvo, self.e_alvo)
        cv.addWidget(self.g3)

        self.g4 = QGroupBox("④ Dados do instrumento / peça (folha de dados)")
        f4 = QFormLayout(self.g4)
        self.e_fluido = ed(QLineEdit())
        self.s_fmin = _spin(-1e9, 1e9, 0.0, "", 3, 1.0)
        self.s_fmax = _spin(-1e9, 1e9, 0.0, "", 3, 1.0)
        self.e_unid = ed(QLineEdit())
        self.s_aj = _spin(-1e9, 1e9, 0.0, "", 3, 1.0)
        self.o_obs = ed(QPlainTextEdit())
        self.o_obs.setFixedHeight(70)
        f4.addRow("Fluido / serviço:", self.e_fluido)
        f4.addRow("Faixa mínima:", self.s_fmin)
        f4.addRow("Faixa máxima:", self.s_fmax)
        f4.addRow("Unidade:", self.e_unid)
        f4.addRow("Ponto de ajuste / alarme:", self.s_aj)
        f4.addRow("Observações:", self.o_obs)
        cv.addWidget(self.g4)
        cv.addStretch(1)
        v.addWidget(_scroll(corpo), 1)

        h = QHBoxLayout()
        b = QPushButton("APLICAR ALTERAÇÕES")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self.aplicar)
        bd = QPushButton("⎘ Reler do desenho")
        bd.clicked.connect(lambda: self.carregar(self.g, self.idx))
        br = QPushButton("🗑 Remover este item")
        br.clicked.connect(self.remover)
        for x in (b, bd, br):
            h.addWidget(x)
        v.addLayout(h)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        self.c_tipo.currentIndexChanged.connect(self._visibilidade)
        self.s_seg.valueChanged.connect(self._limites)
        self.s_pos.valueChanged.connect(self._limites)

    # ---- carregar
    def carregar(self, g, idx):
        self.g, self.idx = g, idx
        self.l = host.dados(g)
        it = self.l["itens"][idx]
        self.it = it
        n = len(self.l["pontos"]) - 1
        self.s_seg.setMaximum(max(1, n))
        _set(self.c_tipo, cid_de_item(it))
        self.e_tag.setText(it.get("tag", ""))
        self.l_linha.setText("%s · %s" % (self.l["tag"], M._dnlabel(self.l, M.dim(self.l))))
        self.s_seg.setValue(it["seg"] + 1)
        self.s_pos.setValue(it["pos"])
        _set(self.c_fim, it.get("fim", "FL"))
        self.s_giro.setValue(float(it.get("giro", 0.0)))
        self.k_inv.setChecked(bool(it.get("inv")))
        self.c_para.clear()
        for r in sorted(T.ESPECS[self.l["spec"]]["rows"], key=lambda r: r["de"]):
            self.c_para.addItem(T.rotulo_dn(self.l["spec"], r), r["id"])
        _set(self.c_para, it.get("para") or M.outra_linha(self.l, -1))
        self.s_alt.setValue(float(it.get("alt", 300.0)))
        self.e_alvo.setText(str(it.get("alvo", "") or ""))
        self.e_fluido.setText(it.get("fluido_i", ""))
        self.s_fmin.setValue(float(it.get("faixa_min", 0.0) or 0.0))
        self.s_fmax.setValue(float(it.get("faixa_max", 0.0) or 0.0))
        self.e_unid.setText(it.get("unid", ""))
        self.s_aj.setValue(float(it.get("ponto_aj", 0.0) or 0.0))
        self.o_obs.setPlainText(it.get("obs", ""))
        self.banner.setText("✎  EDITANDO  %s  %s  (linha %s)" % (nome_item(it), it.get("tag", ""), self.l["tag"]))
        self.msg.setText("")
        self._visibilidade()
        self._limites()

    def _tipo_atual(self):
        return self.c_tipo.currentData()

    def _visibilidade(self):
        cid = self._tipo_atual() or ""
        sup = cid.startswith("SUP_")
        red = cid in ("REDCONC", "REDEXC")
        junta = cid == "JOINT"
        for w in (self.c_fim, self.l_fim):
            w.setVisible(not sup and not red)
        for w in (self.c_para, self.l_para):
            w.setVisible(red)
        for w in (self.s_alt, self.l_alt, self.e_alvo, self.l_alvo):
            w.setVisible(sup)
        self.k_inv.setVisible(not sup and not junta)
        self.g4.setVisible(not junta)

    def _limites(self):
        try:
            P = self.l["pontos"]
            seg = self.s_seg.value() - 1
            if seg >= len(P) - 1:
                return
            L = M.vlen(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
            lo, hi = M.limites_trecho(self.l, seg)
            self.l_lim.setText("trecho de %.0f mm · útil de %.0f a %.0f mm" % (L, lo, hi))
        except Exception:
            self.l_lim.setText("")

    def _escolher(self):
        def ao(seg, pos):
            self.ed.show()
            self.ed.raise_()
            self.s_seg.setValue(seg + 1)
            self.s_pos.setValue(pos)
        self.s.escolher_pos(self.g, ao)

    # ---- aplicar
    def aplicar(self):
        l = host.dados(self.g)
        old = l["itens"][self.idx]
        P = l["pontos"]
        seg = self.s_seg.value() - 1
        pos = self.s_pos.value()
        if seg < 0 or seg >= len(P) - 1:
            self.msg.setText("Trecho inexistente.")
            return
        L = M.vlen(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
        if pos < 0 or pos > L:
            self.msg.setText("A posição (%.0f mm) está fora do trecho (0 a %.0f mm)." % (pos, L))
            return
        tag = self.e_tag.text().strip()
        if tag and tag in self.s.usados(None) - {old.get("tag", "")}:
            self.msg.setText("A tag %s já existe em outro elemento." % tag)
            return
        cid = self._tipo_atual()
        o = dict(giro=self.s_giro.value(), tag=tag, fim=self.c_fim.currentData(), inv=self.k_inv.isChecked(),
                 para=self.c_para.currentData(), alt=self.s_alt.value(), alvo=self.e_alvo.text().strip())
        new = M.item_para(cid, l, seg, pos, o)
        if new is None:
            self.msg.setText("Tipo não suportado.")
            return
        padrao = set(new) | {"seg", "pos", "tipo", "ins", "sup", "fim", "para", "exc", "giro", "alt", "tag", "alvo", "inv"}
        for k, v in old.items():                      # preserva campos extras que o editor não conhece
            if k not in padrao:
                new[k] = v
        if cid.startswith("SUP_"):
            new["alvo"] = o["alvo"]
        new.update(fluido_i=self.e_fluido.text().strip(), faixa_min=self.s_fmin.value(), faixa_max=self.s_fmax.value(),
                   unid=self.e_unid.text().strip(), ponto_aj=self.s_aj.value(), obs=self.o_obs.toPlainText().strip())
        l["itens"][self.idx] = new
        if self.s.aplicar(self.g, l):
            self.ed.depois_de_aplicar(("I", id(self.g), self.idx))

    def remover(self):
        l = host.dados(self.g)
        del l["itens"][self.idx]
        if self.s.aplicar(self.g, l):
            self.ed.depois_de_aplicar(("L", id(self.g)))


# =================================================================== página: equipamento
class PaginaEquip(QWidget):
    def __init__(self, ed_):
        super().__init__()
        self.ed = ed_
        self.s = ed_.s
        self.g = None
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        self.banner = banner("", "edicao")
        v.addWidget(self.banner)
        corpo = QWidget()
        cv = QVBoxLayout(corpo)

        g1 = QGroupBox("① Identificação e dimensões")
        f1 = QFormLayout(g1)
        self.e_tag = ed(QLineEdit())
        self.c_tipo = _combo([(c["nome"], k) for k, c in E.EQUIPAMENTOS.items()])
        self.s_D = _spin(100, 60000, 1000, " mm", 0, 100)
        self.s_L = _spin(0, 100000, 1000, " mm", 0, 100)
        self.s_e = _spin(0.4, 4.0, 1.0, " ×", 2, 0.1)
        f1.addRow("Tag:", self.e_tag)
        f1.addRow("Tipo:", self.c_tipo)
        f1.addRow("Diâmetro (D):", self.s_D)
        f1.addRow("Comprimento / altura (L):", self.s_L)
        f1.addRow("Porte (escala):", self.s_e)
        cv.addWidget(g1)

        g2 = QGroupBox("② Posição (base) e giro")
        f2 = QFormLayout(g2)
        self.s_x = _spin(-1e7, 1e7, 0, " mm", 1, 100)
        self.s_y = _spin(-1e7, 1e7, 0, " mm", 1, 100)
        self.s_z = _spin(-1e5, 1e6, 0, " mm", 1, 100)
        self.s_yaw = _spin(-360, 360, 0, " °", 1, 15)
        self.k_levar = ed(QCheckBox("Levar junto as linhas ligadas aos bocais (movimento rígido)"))
        self.k_levar.setChecked(True)
        for r, w in (("X:", self.s_x), ("Y:", self.s_y), ("Z (elevação):", self.s_z), ("Rotação em Z:", self.s_yaw)):
            f2.addRow(r, w)
        f2.addRow(self.k_levar)
        cv.addWidget(g2)

        g3 = QGroupBox("③ Bocais — padrão do equipamento")
        f3 = QFormLayout(g3)
        self.c_p, self.c_a, self.c_c = _combo([]), _combo([]), _combo([])
        for nps in E.NPS_ORDEM:
            r = T.linha("ACO_B3610", nps)
            for cb in (self.c_p, self.c_a):
                cb.addItem('NPS %s"  (DN %d)' % (nps, r["dn"]), nps)
        for cl in T.CLASSES_FLANGE:
            self.c_c.addItem(cl, cl)
        f3.addRow("DN principais:", self.c_p)
        f3.addRow("DN secundários:", self.c_a)
        f3.addRow("Classe/PN:", self.c_c)
        cv.addWidget(g3)

        g4 = QGroupBox("④ Cada bocal (DN, classe e projeção podem ser diferentes do padrão)")
        v4 = QVBoxLayout(g4)
        self.t = QTableWidget(0, 6)
        self.t.setHorizontalHeaderLabels(["Bocal", "Função", "DN", "Classe/PN", "Projeção (mm; 0=auto)", "Ligado a"])
        self.t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.t.verticalHeader().setVisible(False)
        self.t.setMinimumHeight(190)
        v4.addWidget(self.t)
        cv.addWidget(g4)

        g5 = QGroupBox("⑤ Dados de processo e mecânicos (folha de dados)")
        f5 = QFormLayout(g5)
        self.e_fluido = ed(QLineEdit())
        self.s_pp = _spin(-1, 2000, 0, " bar(g)", 2, 1)
        self.s_tp = _spin(-273, 1500, 0, " °C", 0, 10)
        self.e_mat = ed(QLineEdit())
        self.o_obs = ed(QPlainTextEdit())
        self.o_obs.setFixedHeight(70)
        f5.addRow("Fluido / serviço:", self.e_fluido)
        f5.addRow("Pressão de projeto:", self.s_pp)
        f5.addRow("Temperatura de projeto:", self.s_tp)
        f5.addRow("Material / norma:", self.e_mat)
        f5.addRow("Observações:", self.o_obs)
        cv.addWidget(g5)
        cv.addStretch(1)
        v.addWidget(_scroll(corpo), 1)

        h = QHBoxLayout()
        b = QPushButton("APLICAR AO EQUIPAMENTO")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self.aplicar)
        bd = QPushButton("⎘ Reler do desenho")
        bd.clicked.connect(lambda: self.carregar(self.g))
        for x in (b, bd):
            h.addWidget(x)
        v.addLayout(h)
        self.msg = QLabel("")
        self.msg.setWordWrap(True)
        v.addWidget(self.msg)
        self.c_tipo.currentIndexChanged.connect(self._ao_tipo)
        self._bloq = False

    def _ao_tipo(self):
        if self._bloq:
            return
        t = self.c_tipo.currentData()
        d = E.defaults(t)
        self._bloq = True
        self.s_D.setValue(d["D"] or 100)
        self.s_L.setValue(d["L"])
        self.s_e.setValue(d["escala"])
        _set(self.c_p, d["dn_proc"])
        _set(self.c_a, d["dn_aux"])
        self._bloq = False
        self._habilita()
        self.msg.setText("Tipo alterado: dimensões e DN voltaram aos padrões do novo tipo. Os ajustes por bocal foram descartados.")
        self._tabela({}, {})

    def _habilita(self):
        cat = E.EQUIPAMENTOS[self.c_tipo.currentData()]
        self.s_D.setEnabled("D" in cat["editaveis"])
        self.s_L.setEnabled("L" in cat["editaveis"])
        self.s_e.setEnabled("escala" in cat["editaveis"])

    def carregar(self, g):
        self.g = g
        eq = host.dados_eq(g)
        self.eq = eq
        self._bloq = True
        self.e_tag.setText(eq["tag"])
        _set(self.c_tipo, eq["tipo"])
        self.s_D.setValue(eq["D"] or 100)
        self.s_L.setValue(eq["L"])
        self.s_e.setValue(eq["escala"])
        for w, k in ((self.s_x, "x"), (self.s_y, "y"), (self.s_z, "z")):
            w.setValue(eq[k])
        self.s_yaw.setValue(eq["yaw"])
        _set(self.c_p, eq["dn_proc"])
        _set(self.c_a, eq["dn_aux"])
        _set(self.c_c, eq["classe"])
        self.e_fluido.setText(eq.get("fluido", ""))
        self.s_pp.setValue(float(eq.get("p_proj", 0.0) or 0.0))
        self.s_tp.setValue(float(eq.get("t_proj", 0.0) or 0.0))
        self.e_mat.setText(eq.get("material", ""))
        self.o_obs.setPlainText(eq.get("obs", ""))
        self._bloq = False
        self._habilita()
        self.banner.setText("✎  EDITANDO o equipamento  %s  —  %s." % (eq["tag"], E.EQUIPAMENTOS[eq["tipo"]]["nome"]))
        self.msg.setText("")
        self._tabela(eq.get("bocais_ov") or {}, None)

    def _tabela(self, ov, _):
        eq = host.dados_eq(self.g)
        bocais = eq.get("bocais", []) if self.c_tipo.currentData() == eq["tipo"] else []
        linhas = [l for _g, l in self.s.linhas_cache()]
        from .dialogos_equip import _ligado
        self.t.setRowCount(len(bocais))
        self._ini = {}
        for i, bc in enumerate(bocais):
            for j, txt in ((0, bc["nome"]), (1, bc["desc"]), (5, _ligado(bc, linhas) or "—")):
                it = QTableWidgetItem(txt)
                it.setFlags(it.flags() & ~Qt.ItemIsEditable)
                self.t.setItem(i, j, it)
            cb = _combo([])
            for nps in E.NPS_ORDEM:
                cb.addItem('%s"' % nps, nps)
            _set(cb, bc["nps"])
            cc = _combo([(c, c) for c in T.CLASSES_FLANGE])
            _set(cc, bc["classe"])
            sp = _spin(0, 5000, float((ov.get(bc["nome"]) or {}).get("proj", 0.0)), " mm", 0, 10)
            self.t.setCellWidget(i, 2, cb)
            self.t.setCellWidget(i, 3, cc)
            self.t.setCellWidget(i, 4, sp)
            self._ini[bc["nome"]] = (bc["nps"], bc["classe"], float((ov.get(bc["nome"]) or {}).get("proj", 0.0)))
        self.t.resizeColumnsToContents()

    # ---- aplicar
    def aplicar(self):
        g = self.g
        old = host.dados_eq(g)
        eq = copy.deepcopy(old)
        tipo_mudou = self.c_tipo.currentData() != old["tipo"]
        eq.update(tag=self.e_tag.text().strip() or old["tag"], tipo=self.c_tipo.currentData(), D=self.s_D.value(),
                  L=self.s_L.value(), escala=self.s_e.value(), x=self.s_x.value(), y=self.s_y.value(), z=self.s_z.value(),
                  yaw=self.s_yaw.value() % 360.0, dn_proc=self.c_p.currentData(), dn_aux=self.c_a.currentData(),
                  classe=self.c_c.currentData(), fluido=self.e_fluido.text().strip(), p_proj=self.s_pp.value(),
                  t_proj=self.s_tp.value(), material=self.e_mat.text().strip(), obs=self.o_obs.toPlainText().strip())
        ov = {} if tipo_mudou else dict(eq.get("bocais_ov") or {})
        if not tipo_mudou:
            for i in range(self.t.rowCount()):
                nome = self.t.item(i, 0).text()
                nps = self.t.cellWidget(i, 2).currentData()
                cl = self.t.cellWidget(i, 3).currentData()
                pj = self.t.cellWidget(i, 4).value()
                if (nps, cl, pj) != self._ini.get(nome):
                    ov[nome] = dict(nps=nps, classe=cl, proj=pj)
        eq["bocais_ov"] = ov
        levar = self.k_levar.isChecked() and not tipo_mudou
        mexeu = any(abs(eq[k] - old[k]) > 1e-6 for k in ("x", "y", "z")) or abs(((eq["yaw"] - old["yaw"] + 180) % 360) - 180) > 1e-6
        if not levar or not mexeu:
            if self.s.aplicar_equip(g, eq):
                self.ed.depois_de_aplicar(("E", id(g)))
            return
        self._aplicar_levando(g, old, eq)

    def _aplicar_levando(self, g, old, eq):
        """Move o equipamento e leva as linhas ligadas aos bocais (translação + giro em Z em torno da base)."""
        s = self.s
        outros = {d["tag"] for gg, d in s.equips_cache() if gg is not g}
        if eq["tag"] in outros:
            s.erro("A tag %s já existe em outro equipamento." % eq["tag"])
            return
        ang = math.radians(eq["yaw"] - old["yaw"])
        ca, sa = math.cos(ang), math.sin(ang)
        o0 = (old["x"], old["y"], old["z"])
        o1 = (eq["x"], eq["y"], eq["z"])

        def mov(p):
            dx, dy = p[0] - o0[0], p[1] - o0[1]
            return [o1[0] + dx * ca - dy * sa, o1[1] + dx * sa + dy * ca, o1[2] + (p[2] - o0[2])]
        bocas = [tuple(b["pos"]) for b in old.get("bocais", [])]
        cmds = []
        eq["ped"] = s.altura_base(eq)
        cmds.append(host.cmd_rebuild(g, host.partes_eq(eq)))
        n = 0
        for gl, l in s.linhas_cache():
            P = l["pontos"]
            if len(P) < 2 or not any(M.vlen(M.sub(tuple(p), b)) < 130.0 for b in bocas for p in (P[0], P[-1])):
                continue
            l2 = host.dados(gl)
            l2["pontos"] = [mov(p) for p in l2["pontos"]]
            for r in l2.get("ramais", []):
                d = r["dir"]
                r["dir"] = [d[0] * ca - d[1] * sa, d[0] * sa + d[1] * ca, d[2]]
            cmds.append(host.cmd_rebuild(gl, s.partes_linha(l2, gl), selecionar=False))
            n += 1
        err = host.executar(s.viewport, host.cmd_varios(cmds))
        if err:
            s.erro(err)
            return
        s.flash("Equipamento %s movido; %d linha(s) acompanharam." % (eq["tag"], n), 5000)
        s.atualizar()
        self.ed.depois_de_aplicar(("E", id(g)))


# =================================================================== diálogo principal
class DialogoEditor(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Editor do projeto — linhas, equipamentos, peças e instrumentos")
        self.resize(1120, 800)
        self.setStyleSheet(ESTILO)
        from PySide6.QtGui import QColor
        self.cor_edit = QColor(183, 119, 61, 70)
        self._nos = {}
        self._grupos = {}
        self._assinatura = None
        self._seguindo = None
        lay = QVBoxLayout(self)
        lay.addWidget(banner("✎  EDITOR DO PROJETO — escolha à esquerda uma linha, peça, instrumento, suporte ou equipamento e "
                             "altere qualquer parâmetro, a qualquer momento. Ctrl+Z desfaz cada aplicação.", "edicao"))
        lay.addWidget(legenda())
        sp = QSplitter(Qt.Horizontal)
        lay.addWidget(sp, 1)
        esq = QWidget()
        ev = QVBoxLayout(esq)
        ev.setContentsMargins(0, 0, 0, 0)
        self.busca = ed(QLineEdit())
        self.busca.setPlaceholderText("Filtrar por tag ou nome…")
        self.busca.textChanged.connect(self._filtrar)
        ev.addWidget(self.busca)
        self.arv = QTreeWidget()
        self.arv.setHeaderLabels(["Elemento", "Detalhe"])
        self.arv.itemSelectionChanged.connect(self._ao_escolher)
        ev.addWidget(self.arv, 1)
        self.k_seguir = QCheckBox("Seguir a seleção do desenho")
        self.k_seguir.setChecked(True)
        ev.addWidget(self.k_seguir)
        sp.addWidget(esq)
        self.pilha = QStackedWidget()
        self.p_vazio = QLabel("Escolha um elemento na árvore (ou selecione-o no desenho).")
        self.p_vazio.setAlignment(Qt.AlignCenter)
        self.p_linha = PaginaLinha(self)
        self.p_item = PaginaItem(self)
        self.p_equip = PaginaEquip(self)
        for w in (self.p_vazio, self.p_linha, self.p_item, self.p_equip):
            self.pilha.addWidget(w)
        sp.addWidget(self.pilha)
        sp.setStretchFactor(0, 0)
        sp.setStretchFactor(1, 1)
        sp.setSizes([440, 700])
        self.s.paineis.append(self)
        self.destroyed.connect(lambda *_: self.s.paineis.remove(self) if self in self.s.paineis else None)
        self.reconstruir()

    # ---- árvore
    def _assina(self):
        return tuple((id(g), host.chave(g)) for g, _l in self.s.linhas_cache()) + \
            tuple((id(g), host.chave(g)) for g, _e in self.s.equips_cache())

    def reconstruir(self, escolher=None):
        atual = escolher or self._chave_atual()
        self.arv.blockSignals(True)
        self.arv.clear()
        self._nos.clear()
        self._grupos.clear()
        top_l = QTreeWidgetItem(["Linhas de tubulação", ""])
        top_e = QTreeWidgetItem(["Equipamentos", ""])
        self.arv.addTopLevelItem(top_l)
        self.arv.addTopLevelItem(top_e)
        for g, l in self.s.linhas_cache():
            self._grupos[id(g)] = g
            sv = T.SERVICOS.get(l["servico"], {}).get("nome", "")
            nl = QTreeWidgetItem(["%s" % l["tag"], "%s · %s" % (sv, M._dnlabel(l, M.dim(l)))])
            nl.setData(0, Qt.UserRole, ("L", id(g)))
            top_l.addChild(nl)
            self._nos[("L", id(g))] = nl
            for i, it in enumerate(l["itens"]):
                tag = it.get("tag") or "(sem tag)"
                ico = "📡" if eh_instrumento(it) else ("⛯" if it.get("tipo") == "SUPPORT" else "⚙")
                ni = QTreeWidgetItem(["%s %s" % (ico, tag), "%s · trecho %d · %.0f mm" % (nome_item(it), it["seg"] + 1, it["pos"])])
                ni.setData(0, Qt.UserRole, ("I", id(g), i))
                nl.addChild(ni)
                self._nos[("I", id(g), i)] = ni
        for g, e in self.s.equips_cache():
            self._grupos[id(g)] = g
            ne = QTreeWidgetItem([e["tag"], E.EQUIPAMENTOS.get(e["tipo"], {}).get("nome", e["tipo"])])
            ne.setData(0, Qt.UserRole, ("E", id(g)))
            top_e.addChild(ne)
            self._nos[("E", id(g))] = ne
        top_l.setText(0, "Linhas de tubulação (%d)" % top_l.childCount())
        top_e.setText(0, "Equipamentos (%d)" % top_e.childCount())
        self.arv.expandAll()
        self.arv.resizeColumnToContents(0)
        self.arv.blockSignals(False)
        self._assinatura = self._assina()
        if atual in self._nos:
            self.arv.setCurrentItem(self._nos[atual])
        else:
            self._mostrar(None)
        self._filtrar(self.busca.text())

    def _chave_atual(self):
        it = self.arv.currentItem()
        return it.data(0, Qt.UserRole) if it is not None else None

    def _filtrar(self, txt):
        t = txt.strip().lower()
        for k, no in self._nos.items():
            vis = (not t) or t in no.text(0).lower() or t in no.text(1).lower()
            no.setHidden(not vis)
        for k, no in self._nos.items():       # linha com item filtrado continua visível
            if k[0] == "I" and not no.isHidden():
                self._nos[("L", k[1])].setHidden(False)

    def _ao_escolher(self):
        self._mostrar(self._chave_atual())

    def _mostrar(self, chave):
        if not chave:
            self.pilha.setCurrentWidget(self.p_vazio)
            return
        g = self._grupos.get(chave[1])
        if g is None:
            return
        try:
            if chave[0] == "L":
                self.p_linha.carregar(g)
                self.pilha.setCurrentWidget(self.p_linha)
            elif chave[0] == "I":
                self.p_item.carregar(g, chave[2])
                self.pilha.setCurrentWidget(self.p_item)
            else:
                self.p_equip.carregar(g)
                self.pilha.setCurrentWidget(self.p_equip)
            if self.k_seguir.isChecked():
                self._seguindo = id(g)
                self.s.selecionar(g)
        except Exception:
            log.exception("editor do projeto")

    # ---- integração
    def depois_de_aplicar(self, chave):
        self.reconstruir(chave)
        w = self.pilha.currentWidget()
        if hasattr(w, "msg"):
            w.msg.setStyleSheet("color:#4aa86a;")
            w.msg.setText("✔ Aplicado. (Ctrl+Z desfaz.)")

    def atualizar(self, forcar=False):
        """Chamado pela sessão a cada mudança do documento: refaz a árvore e acompanha a seleção do desenho."""
        try:
            ass = self._assina()
        except Exception:
            return
        if ass != self._assinatura:
            self.reconstruir()
        if self.k_seguir.isChecked():
            g = self.s.selecionada()
            if g is None:
                gs = host.selecionados_eq(self.s.scene)
                g = gs[0] if len(gs) == 1 else None
            if g is not None and id(g) != self._seguindo:
                self._seguindo = id(g)
                chave = ("E", id(g)) if host.is_equip(g) else ("L", id(g))
                no = self._nos.get(chave)
                if no is not None:
                    self.arv.blockSignals(True)
                    self.arv.setCurrentItem(no)
                    self.arv.blockSignals(False)
                    self._mostrar_sem_selecionar(chave)

    def _mostrar_sem_selecionar(self, chave):
        old = self.k_seguir.isChecked()
        self.k_seguir.setChecked(False)
        try:
            self._mostrar(chave)
        finally:
            self.k_seguir.setChecked(old)

    def selecionar_elemento(self, g):
        chave = ("E", id(g)) if host.is_equip(g) else ("L", id(g))
        no = self._nos.get(chave)
        if no is not None:
            self.arv.setCurrentItem(no)
