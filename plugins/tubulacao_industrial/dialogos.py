# SPDX-License-Identifier: GPL-3.0-or-later
"""Diálogos: navegador/editor de tabelas e lista de materiais."""
from __future__ import annotations

import csv
import json
import os

from PySide6.QtCore import Qt
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QHeaderView, QLabel,
    QMessageBox, QPushButton, QRadioButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget,
)

from . import equip as E_
from . import host
from . import modelo as M
from . import tabelas as T
from .estilo import ESTILO, banner, legenda

LARANJA = QColor(183, 119, 61, 70)


def _item(txt, editavel=False, alinhar=Qt.AlignCenter):
    it = QTableWidgetItem(str(txt))
    it.setTextAlignment(alinhar)
    fl = it.flags()
    if editavel:
        it.setFlags(fl | Qt.ItemIsEditable)
        it.setBackground(QBrush(LARANJA))
    else:
        it.setFlags(fl & ~Qt.ItemIsEditable)
    return it


def _tabela(colunas):
    t = QTableWidget(0, len(colunas))
    t.setHorizontalHeaderLabels(colunas)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
    t.verticalHeader().setVisible(False)
    t.setAlternatingRowColors(True)
    return t


# =================================================================== tabelas
class DialogoTabelas(QDialog):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Tabelas de tubulação industrial")
        self.resize(980, 640)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        self.banner = banner("")
        lay.addWidget(self.banner)
        top = QHBoxLayout()
        self.chk = QCheckBox("Modo edição (células editáveis ficam em caramelo)")
        self.chk.toggled.connect(self._modo)
        top.addWidget(self.chk)
        top.addStretch(1)
        self.b_salvar = QPushButton("Salvar como tabelas do usuário")
        self.b_salvar.clicked.connect(self._salvar)
        self.b_pasta = QPushButton("Abrir pasta")
        self.b_pasta.clicked.connect(lambda: os.startfile(T.AQUI))
        top.addWidget(self.b_salvar)
        top.addWidget(self.b_pasta)
        lay.addLayout(top)
        self.tabs = QTabWidget()
        lay.addWidget(self.tabs, 1)
        aviso = QLabel("Valores de REFERÊNCIA (parte de memória das normas). Confira com a norma e o catálogo do "
                       "fabricante antes de fabricar. Linhas “aprox.” são estimativas. As alterações salvas ficam "
                       "em tabelas_usuario.json e valem para todo o TubulacaoBIM.")
        aviso.setWordWrap(True)
        lay.addWidget(aviso)
        lay.addWidget(legenda())
        self._monta()
        self._modo(False)

    # ---------------------------------------------------------- montagem
    def _monta(self):
        self.tabs.clear()
        # tubos
        w = QWidget()
        v = QVBoxLayout(w)
        h = QHBoxLayout()
        h.addWidget(QLabel("Material / norma:"))
        self.cb_spec = QComboBox()
        for sid, s in T.ESPECS.items():
            self.cb_spec.addItem(s["nome"], sid)
        self.cb_spec.currentIndexChanged.connect(self._tubos)
        h.addWidget(self.cb_spec, 1)
        v.addLayout(h)
        self.info = QLabel()
        self.info.setWordWrap(True)
        v.addWidget(self.info)
        self.t_tubos = _tabela(["Diâmetro"])
        v.addWidget(self.t_tubos, 1)
        self.tabs.addTab(w, "Tubos (DE e espessuras)")
        # flanges
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        h2 = QHBoxLayout()
        h2.addWidget(QLabel("Classe / PN:"))
        self.cb_fl = QComboBox()
        for c in T.CLASSES_FLANGE:
            self.cb_fl.addItem(c)
        self.cb_fl.currentIndexChanged.connect(self._flanges)
        h2.addWidget(self.cb_fl)
        self.l_bar = QLabel()
        h2.addWidget(self.l_bar, 1)
        v2.addLayout(h2)
        self.t_fl = _tabela(["NPS / DN", "DE flange", "Espessura", "Círc. furos", "Nº furos", "Parafuso",
                             "Comprimento total (pescoço)"])
        v2.addWidget(self.t_fl, 1)
        self.tabs.addTab(w2, "Flanges (ASME B16.5 / PN)")
        # conexões
        w3 = QWidget()
        v3 = QVBoxLayout(w3)
        self.t_cx = _tabela(["NPS", "DN", "Curva LR 90° (raio)", "Tê C=M", "Redução H", "Tampão E",
                             "Gaveta 150", "Gaveta 300", "Gaveta 600", "Globo 150", "Globo 300",
                             "Borboleta wafer"])
        v3.addWidget(self.t_cx, 1)
        self.tabs.addTab(w3, "Conexões e válvulas (B16.9 / B16.10)")
        # serviços
        w4 = QWidget()
        v4 = QVBoxLayout(w4)
        self.t_sv = _tabela(["Serviço (classe de utilização)", "Cor", "Cor NBR 6493", "Material padrão", "Série",
                             "DN", "Flange"])
        v4.addWidget(self.t_sv, 1)
        self.tabs.addTab(w4, "Serviços e cores")
        self._tubos()
        self._flanges()
        self._conexoes()
        self._servicos()

    def _modo(self, on):
        self.editando = on
        if on:
            self.banner.setText("✎  MODO EDIÇÃO — as células em caramelo podem ser alteradas")
            self.banner.setProperty("modo", "edicao")
        else:
            self.banner.setText("▤  TABELAS DE REFERÊNCIA — somente leitura (ative o modo edição para alterar)")
            self.banner.setProperty("modo", "leitura")
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)
        self.b_salvar.setEnabled(on)
        self._tubos()

    # ---------------------------------------------------------- tubos
    def _tubos(self):
        sid = self.cb_spec.currentData()
        s = T.ESPECS[sid]
        self.info.setText("<b>%s</b><br>Material: %s  ·  Ligação: %s<br>Uso: %s" %
                          (s["norma"], s["material"], s["ligacao"], s["uso"]))
        series = s["series"]
        cols = ["Diâmetro", "DE (mm)"] + ["%s (mm)" % x for x in series]
        pn = s["pn"]
        if pn:
            cols += ["PN por série"]
        cols += ["kg/m (série padrão)"]
        self.t_tubos.clear()
        self.t_tubos.setColumnCount(len(cols))
        self.t_tubos.setHorizontalHeaderLabels(cols)
        self.t_tubos.setRowCount(len(s["rows"]))
        self._series = series
        ed = getattr(self, "editando", False)
        for i, r in enumerate(s["rows"]):
            it = _item(T.rotulo_dn(sid, r), False, Qt.AlignLeft | Qt.AlignVCenter)
            it.setData(Qt.UserRole, r["id"])
            self.t_tubos.setItem(i, 0, it)
            self.t_tubos.setItem(i, 1, _item("%g" % r["de"], ed))
            for j, sc in enumerate(series):
                v = r["esp"].get(sc)
                self.t_tubos.setItem(i, 2 + j, _item("" if v is None else "%g" % v, ed))
            c = 2 + len(series)
            if pn:
                txt = "  ".join("%s=%g" % (k, x) for k, x in pn.items() if k in r["esp"])
                self.t_tubos.setItem(i, c, _item(txt))
                c += 1
            ser = s["serie_pad"] if s["serie_pad"] in r["esp"] else next(iter(r["esp"]))
            self.t_tubos.setItem(i, c, _item("%.2f  (%s)" % (T.kg_por_m(sid, r["id"], ser), ser)))
        self.t_tubos.resizeColumnsToContents()

    # ---------------------------------------------------------- flanges
    def _flanges(self):
        cls = self.cb_fl.currentText()
        self.l_bar.setText("Pressão de trabalho a 38 °C (grupo 1.1 / PN): %g bar" % T.PRESSAO_CLASSE.get(cls, 0))
        if cls in T._B165:
            ent = [(n, T.flange_dados(cls, nps=n), 'NPS %s"' % n) for n in T._FL_NPS]
        else:
            ent = [(None, T.flange_dados(cls, dn=dn), "DN %d" % dn) for dn in T._PN_DN]
        self.t_fl.setRowCount(len(ent))
        for i, (_, f, rot) in enumerate(ent):
            vals = [rot, "%g" % f["od"], "%g" % f["t"], "%g" % f["bc"], f["nb"], f["parafuso"], "%g" % f["y"]]
            for j, x in enumerate(vals):
                self.t_fl.setItem(i, j, _item(x))
        self.t_fl.resizeColumnsToContents()

    # ---------------------------------------------------------- conexões
    def _conexoes(self):
        nps = T._C9
        self.t_cx.setRowCount(len(nps))
        for i, n in enumerate(nps):
            R = 38.1 if n == "1/2" else 1.5 * T.nps_pol(n) * 25.4
            dn = T.NPS_DN[n]
            vals = [n + '"', dn, "%.1f" % R, "%g" % T.tee_c(n), "%g" % T.reducer_h(n), "%g" % T.cap_e(n)]
            for k in (("ASME 150", "GATE"), ("ASME 300", "GATE"), ("ASME 600", "GATE"), ("ASME 150", "GLOBE"),
                      ("ASME 300", "GLOBE")):
                vals.append("%g" % T.valvula_ftf(k[1], k[0], n, dn, 0, True))
            vals.append("%g" % T._BFLY[i])
            for j, x in enumerate(vals):
                self.t_cx.setItem(i, j, _item(x))
        self.t_cx.resizeColumnsToContents()

    # ---------------------------------------------------------- serviços
    def _servicos(self):
        self.t_sv.setRowCount(len(T.SERVICOS))
        for i, (sid, d) in enumerate(T.SERVICOS.items()):
            sp = T.ESPECS.get(d["spec"], {})
            self.t_sv.setItem(i, 0, _item(d["nome"], False, Qt.AlignLeft | Qt.AlignVCenter))
            c = _item("")
            c.setBackground(QBrush(QColor.fromRgbF(*d["cor"])))
            self.t_sv.setItem(i, 1, c)
            for j, x in enumerate([d.get("nbr", ""), sp.get("nome", d["spec"]), d["serie"], d["dn"],
                                   d.get("flange", "—")]):
                self.t_sv.setItem(i, 2 + j, _item(x))
        self.t_sv.resizeColumnsToContents()

    # ---------------------------------------------------------- salvar
    def _salvar(self):
        sid = self.cb_spec.currentData()
        s = T.ESPECS[sid]
        rows = []
        try:
            for i, r in enumerate(s["rows"]):
                de = float(self.t_tubos.item(i, 1).text().replace(",", "."))
                esp = {}
                for j, sc in enumerate(self._series):
                    tx = self.t_tubos.item(i, 2 + j).text().strip().replace(",", ".")
                    if tx:
                        esp[sc] = float(tx)
                rows.append(dict(id=r["id"], de=de, esp=esp))
        except ValueError:
            QMessageBox.warning(self, "Tabelas", "Há um valor que não é número. Corrija as células caramelo.")
            return
        dados = {}
        if os.path.exists(T.ARQ_USUARIO):
            try:
                with open(T.ARQ_USUARIO, "r", encoding="utf-8") as f:
                    dados = json.load(f)
            except Exception:
                dados = {}
        dados.setdefault("especs", {})[sid] = dict(rows=rows)
        with open(T.ARQ_USUARIO, "w", encoding="utf-8") as f:
            json.dump(dados, f, ensure_ascii=False, indent=1)
        T.recarregar()
        QMessageBox.information(self, "Tabelas", "Salvo em tabelas_usuario.json. Linhas já desenhadas só mudam "
                                "quando forem reaplicadas.")
        self._tubos()


# =================================================================== lista de materiais
class DialogoLM(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Lista de materiais — tubulação")
        self.resize(900, 560)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        self.banner = banner("▤  LISTA DE MATERIAIS (calculada do desenho — somente leitura)")
        self.banner.setProperty("modo", "leitura")
        lay.addWidget(self.banner)
        h = QHBoxLayout()
        self.r_sel = QRadioButton("Linhas selecionadas")
        self.r_todas = QRadioButton("Todas as linhas do desenho")
        self.r_todas.setChecked(True)
        for r in (self.r_sel, self.r_todas):
            r.toggled.connect(self.atualizar)
            h.addWidget(r)
        h.addStretch(1)
        b = QPushButton("Atualizar")
        b.clicked.connect(self.atualizar)
        h.addWidget(b)
        lay.addLayout(h)
        self.t = _tabela(["Item", "Descrição", "Qtd.", "Un.", "Linhas", "Tags"])
        lay.addWidget(self.t, 1)
        self.l_tot = QLabel()
        self.l_tot.setWordWrap(True)
        lay.addWidget(self.l_tot)
        h2 = QHBoxLayout()
        h2.addStretch(1)
        bc = QPushButton("Exportar CSV…")
        bc.clicked.connect(self._csv)
        h2.addWidget(bc)
        lay.addLayout(h2)
        self.atualizar()

    def _analises(self):
        sc = self.s.scene
        if self.r_sel.isChecked():
            gs = host.selecionadas(sc)
            return [M.analisar(host.dados(g)) for g in gs]
        return [M.analisar(d) for _, d in host.linhas_da_cena(sc)]

    def atualizar(self, *_):
        an = self._analises()
        rows, peso = M.lista_materiais(an)
        self.rows = rows
        self.t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            self.t.setItem(i, 0, _item(r["item"]))
            self.t.setItem(i, 1, _item(r["desc"], False, Qt.AlignLeft | Qt.AlignVCenter))
            self.t.setItem(i, 2, _item(r["qtd"]))
            self.t.setItem(i, 3, _item(r["un"]))
            self.t.setItem(i, 4, _item(r["linhas"], False, Qt.AlignLeft | Qt.AlignVCenter))
            self.t.setItem(i, 5, _item(r.get("tags", ""), False, Qt.AlignLeft | Qt.AlignVCenter))
        self.t.resizeColumnsToContents()
        avisos = [a_ for x in an for a_ in x["avisos"]]
        txt = "Linhas: %d  ·  Massa de tubo (vazio): %.1f kg" % (len(an), peso)
        if avisos:
            txt += "<br><span style='color:#C98A4B'>Avisos: %s</span>" % "; ".join(sorted(set(avisos))[:6])
        self.l_tot.setText(txt)

    def _csv(self):
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar lista de materiais", "lista_materiais.csv",
                                              "CSV (*.csv)")
        if not nome:
            return
        with open(nome, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Item", "Descrição", "Qtd", "Un", "Linhas", "Tags"])
            for r in self.rows:
                w.writerow([r["item"], r["desc"], r["qtd"].replace(".", ","), r["un"], r["linhas"], r.get("tags", "")])


# =================================================================== verificação
class DialogoVerificacao(QDialog):
    CORES = {"erro": QColor(220, 60, 60, 90), "aviso": QColor(183, 119, 61, 80), "info": QColor(128, 128, 128, 50)}
    ROTULO = {"erro": "✖ Erro", "aviso": "⚠ Aviso", "info": "ℹ Info"}

    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Verificação do desenho de tubulação")
        self.resize(820, 520)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        self.banner = banner("✔  VERIFICAÇÃO: interferências, vãos sem suporte, válvulas mal orientadas, trechos curtos "
                             "e pontas abertas. Clique duas vezes numa linha para selecioná-la no desenho.")
        self.banner.setProperty("modo", "leitura")
        lay.addWidget(self.banner)
        self.t = _tabela(["Nível", "Linha", "Mensagem"])
        self.t.itemDoubleClicked.connect(self._ir)
        lay.addWidget(self.t, 1)
        self.l_res = QLabel()
        lay.addWidget(self.l_res)
        h = QHBoxLayout()
        h.addStretch(1)
        ba = QPushButton("🔧 Aplicar solução selecionada")
        ba.setProperty("acao", "primaria")
        ba.setToolTip("Aplica a correção das linhas marcadas com 🔧 (um passo de desfazer cada)")
        ba.clicked.connect(self._aplicar)
        h.addWidget(ba)
        b = QPushButton("Verificar de novo")
        b.clicked.connect(self.atualizar)
        h.addWidget(b)
        lay.addLayout(h)
        self.acoes = {}
        self.grupos = {}
        self.atualizar()

    def atualizar(self):
        import copy
        pares = [(id(g), copy.deepcopy(l)) for g, l in self.s.linhas_cache()]
        self.grupos = {id(g): g for g, _ in self.s.linhas_cache()}
        res = M.verificar(pares)
        try:
            from . import equip as E
            eqs = [(id(g), eq) for g, eq in self.s.equips_cache()]
            self.grupos.update({id(g): g for g, _ in self.s.equips_cache()})
            res += E.verificar_equip(eqs, pares)
        except Exception:
            pass
        self.acoes = {}
        try:                                   # tubo x equipamentos e construção
            from . import interferencias as I
            res += I.verificar(pares, self.s.obstaculos())
        except Exception:
            import logging
            logging.getLogger(__name__).exception("interferências")
            res.append(("erro", "-", None, "A verificação de interferências falhou (veja o log)."))
        try:                                   # juntas, eixos, declividade e transições, com solução
            from . import juncoes as J
            eqs = [(id(g), eq) for g, eq in self.s.equips_cache()]
            self.grupos.update({id(g): g for g, _ in self.s.equips_cache()})
            for nivel, tag, ch, txt, acao in J.verificar(pares, eqs):
                if acao:
                    txt = "🔧 " + txt
                    self.acoes[(ch, txt)] = acao
                res.append((nivel, tag, ch, txt))
        except Exception:
            import logging
            logging.getLogger(__name__).exception("verificação de juntas")
            res.append(("erro", "-", None, "A verificação de juntas falhou (veja o log)."))
        ordem = {"erro": 0, "aviso": 1, "info": 2}
        res.sort(key=lambda r: (ordem[r[0]], r[1]))
        self.t.setRowCount(len(res))
        for i, (nivel, tag, ch, txt) in enumerate(res):
            it0 = _item(self.ROTULO[nivel])
            it0.setBackground(QBrush(self.CORES[nivel]))
            it0.setData(Qt.UserRole, ch)
            self.t.setItem(i, 0, it0)
            it1 = _item(tag)
            it1.setData(Qt.UserRole, ch)
            self.t.setItem(i, 1, it1)
            self.t.setItem(i, 2, _item(txt, False, Qt.AlignLeft | Qt.AlignVCenter))
        self.t.resizeColumnsToContents()
        n = {k: sum(1 for r in res if r[0] == k) for k in ("erro", "aviso", "info")}
        if not pares:
            self.l_res.setText("Não há linhas de tubulação no desenho.")
        elif not res:
            self.l_res.setText("✔ Nenhum problema encontrado em %d linha(s)." % len(pares))
        else:
            self.l_res.setText("%d erro(s) · %d aviso(s) · %d informação(ões) em %d linha(s)." %
                               (n["erro"], n["aviso"], n["info"], len(pares)))

    def _ir(self, item):
        ch = self.t.item(item.row(), 0).data(Qt.UserRole)
        g = self.grupos.get(ch)
        if g is not None:
            self.s.selecionar(g)

    def _aplicar(self):
        from . import host, juncoes as J
        r = self.t.currentRow()
        if r < 0:
            self.l_res.setText("Selecione na tabela um item marcado com 🔧.")
            return
        ch, txt = self.t.item(r, 0).data(Qt.UserRole), self.t.item(r, 2).text()
        acao, g = self.acoes.get((ch, txt)), self.grupos.get(ch)
        if acao is None or g is None:
            self.l_res.setText("Este item não tem solução automática: siga a orientação da mensagem.")
            return
        try:
            ok = self.s.aplicar(g, J.aplicar(host.dados(g), acao))
        except ValueError as e:
            self.l_res.setText(str(e))
            return
        if ok:
            self.atualizar()


# =================================================================== instrumentos
class DialogoInstrumentos(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Instrumentos de medição")
        self.resize(1040, 600)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        self.banner = banner("📡  INSTRUMENTOS DE MEDIÇÃO — índice do desenho (calculado) e catálogo de referência "
                             "(valores típicos; confira com o fabricante).")
        self.banner.setProperty("modo", "leitura")
        lay.addWidget(self.banner)
        self.abas = QTabWidget()
        lay.addWidget(self.abas, 1)
        # índice
        w = QWidget()
        v = QVBoxLayout(w)
        self.t_idx = _tabela(["Tag", "ISA", "Instrumento", "Grandeza", "Montagem", "Linha", "Diâmetro", "Trecho",
                              "Posição (mm)"])
        self.t_idx.itemDoubleClicked.connect(self._ir)
        v.addWidget(self.t_idx, 1)
        self.l_res = QLabel()
        v.addWidget(self.l_res)
        h = QHBoxLayout()
        h.addStretch(1)
        b1 = QPushButton("Atualizar")
        b1.clicked.connect(self.atualizar)
        b2 = QPushButton("Exportar CSV…")
        b2.clicked.connect(self._csv)
        h.addWidget(b1)
        h.addWidget(b2)
        v.addLayout(h)
        self.abas.addTab(w, "No desenho (índice)")
        # catálogo
        w2 = QWidget()
        v2 = QVBoxLayout(w2)
        cols = ["ISA", "Instrumento", "Grandeza", "Montagem", "Princípio de medição", "Faixa típica", "Exatidão típica",
                "Aplicação", "Restrição", "Trecho reto", "Norma"]
        self.t_cat = _tabela(cols)
        self.t_cat.setRowCount(len(T.INSTRUMENTOS))
        for i, (k, d) in enumerate(T.INSTRUMENTOS.items()):
            vals = [d["isa"], d["nome"], d["grupo"], "Em linha" if d["montagem"] == "linha" else "Tomada", d["principio"],
                    d["faixa"], d["exatidao"], d["aplicacao"], d["restricao"], d["reto"], d["norma"]]
            for j, x in enumerate(vals):
                self.t_cat.setItem(i, j, _item(x, False, Qt.AlignLeft | Qt.AlignVCenter))
        self.t_cat.resizeColumnsToContents()
        v2.addWidget(self.t_cat, 1)
        self.abas.addTab(w2, "Catálogo de referência")
        self.chaves = {}
        self.atualizar()

    def atualizar(self):
        import copy
        pares = self.s.linhas_cache()
        self.chaves = {id(g): g for g, _ in pares}
        lista = M.instrumentos_do_desenho([(id(g), copy.deepcopy(l)) for g, l in pares])
        lista.sort(key=lambda r: (r["tag"] or "~", r["linha"], r["pos"]))
        self.rows = lista
        self.t_idx.setRowCount(len(lista))
        for i, r in enumerate(lista):
            vals = [r["tag"] or "(sem tag)", r["isa"], r["nome"], r["grupo"], r["montagem"], r["linha"], r["dn"],
                    r["seg"], "%.0f" % r["pos"]]
            for j, x in enumerate(vals):
                it = _item(x, False, Qt.AlignLeft | Qt.AlignVCenter if j in (2, 6) else Qt.AlignCenter)
                it.setData(Qt.UserRole, r["chave"])
                self.t_idx.setItem(i, j, it)
        self.t_idx.resizeColumnsToContents()
        self.l_res.setText("%d instrumento(s) em %d linha(s). Clique duas vezes para selecionar a linha no desenho."
                           % (len(lista), len(pares)))

    def _ir(self, item):
        g = self.chaves.get(self.t_idx.item(item.row(), 0).data(Qt.UserRole))
        if g is not None:
            self.s.selecionar(g)

    def _csv(self):
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar lista de instrumentos", "lista_instrumentos.csv",
                                              "CSV (*.csv)")
        if not nome:
            return
        with open(nome, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Tag", "ISA", "Instrumento", "Grandeza", "Montagem", "Linha", "Diâmetro", "Trecho", "Posição (mm)"])
            for r in self.rows:
                w.writerow([r["tag"], r["isa"], r["nome"], r["grupo"], r["montagem"], r["linha"], r["dn"], r["seg"],
                            "%.0f" % r["pos"]])


# =================================================================== registro de tags
class DialogoTags(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.setWindowTitle("Lista de tags do projeto")
        self.resize(1100, 640)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        bn = banner("🏷  LISTA DE TAGS — toda linha, peça, instrumento, suporte e equipamento sai com tag. "
                    "Os componentes automáticos (curvas, flanges, tubos…) usam a tag da linha + sequência.")
        bn.setProperty("modo", "leitura")
        lay.addWidget(bn)
        h = QHBoxLayout()
        self.chk = QCheckBox("Incluir componentes automáticos (curvas, flanges, juntas, parafusos, tubos)")
        self.chk.toggled.connect(self.atualizar)
        h.addWidget(self.chk)
        h.addStretch(1)
        lay.addLayout(h)
        self.t = _tabela(["Categoria", "Tag", "Descrição", "Linha / equipamento", "Posição (x; y; z) m", "Origem"])
        self.t.itemDoubleClicked.connect(self._ir)
        lay.addWidget(self.t, 1)
        self.l_res = QLabel()
        self.l_res.setWordWrap(True)
        lay.addWidget(self.l_res)
        h2 = QHBoxLayout()
        h2.addStretch(1)
        b1 = QPushButton("🏷 Completar tags faltantes ou repetidas")
        b1.setProperty("acao", "primaria")
        b1.clicked.connect(self._completar)
        b2 = QPushButton("Atualizar")
        b2.clicked.connect(self.atualizar)
        b3 = QPushButton("Exportar CSV…")
        b3.clicked.connect(self._csv)
        for b in (b1, b2, b3):
            h2.addWidget(b)
        lay.addLayout(h2)
        self.rows = []
        self.chaves = {}
        self.atualizar()

    def atualizar(self, *_):
        import copy
        reg = []
        self.chaves = {}
        for g, eq in self.s.equips_cache():
            self.chaves[id(g)] = g
            cat = E_.EQUIPAMENTOS[eq["tipo"]]
            reg.append(("Equipamento", eq["tag"], cat["nome"], eq["tag"], (eq["x"], eq["y"], eq["z"]), "Inserida", id(g)))
            for b in eq.get("bocais", []):
                reg.append(("Bocal", b.get("tag") or "", "%s — %s %s" % (b["desc"], E_.rotulo_bocal(b), b["classe"]),
                            eq["tag"], tuple(b["pos"]), "Automática", id(g)))
        for g, l in self.s.linhas_cache():
            self.chaves[id(g)] = g
            for cat, tag, desc, pos, auto in M.tags_da_linha(copy.deepcopy(l)):
                if auto and not self.chk.isChecked():
                    continue
                reg.append((cat, tag, desc, l["tag"], pos, "Automática" if auto else "Inserida", id(g)))
        ordem = {"Linha": 0, "Equipamento": 1}
        reg.sort(key=lambda r: (ordem.get(r[0], 2), r[3], r[1]))
        self.rows = reg
        self.t.setRowCount(len(reg))
        falt = 0
        for i, r in enumerate(reg):
            pos = "—" if r[4] is None else "%.2f; %.2f; %.2f" % tuple(c / 1000.0 for c in r[4])
            vals = [r[0], r[1] or "(SEM TAG)", r[2], r[3], pos, r[5]]
            if not r[1]:
                falt += 1
            for j, x in enumerate(vals):
                it = _item(x, False, Qt.AlignLeft | Qt.AlignVCenter if j in (0, 2) else Qt.AlignCenter)
                it.setData(Qt.UserRole, r[6])
                if not r[1]:
                    it.setBackground(QBrush(QColor(220, 60, 60, 90)))
                self.t.setItem(i, j, it)
        self.t.resizeColumnsToContents()
        pares = [(id(g), copy.deepcopy(l)) for g, l in self.s.linhas_cache()]
        aud = M.verificar_tags(pares)
        n = len(reg)
        txt = "%d tag(s) listadas." % n
        if aud or falt:
            txt += "  ⚠ %d problema(s): %s" % (len(aud) + falt, "; ".join(sorted({a[3] for a in aud})[:3]))
        else:
            txt += "  ✔ Nenhuma tag faltando ou repetida."
        self.l_res.setText(txt)

    def _completar(self):
        n = self.s.completar_tags()
        self.atualizar()
        self.l_res.setText(self.l_res.text() + "  (%d tag(s) criadas/corrigidas agora)" % n)

    def _ir(self, item):
        g = self.chaves.get(self.t.item(item.row(), 0).data(Qt.UserRole))
        if g is not None:
            self.s.selecionar(g)

    def _csv(self):
        nome, _ = QFileDialog.getSaveFileName(self, "Exportar lista de tags", "lista_tags.csv", "CSV (*.csv)")
        if not nome:
            return
        with open(nome, "w", newline="", encoding="utf-8-sig") as f:
            w = csv.writer(f, delimiter=";")
            w.writerow(["Categoria", "Tag", "Descrição", "Linha/equipamento", "X (m)", "Y (m)", "Z (m)", "Origem"])
            for r in self.rows:
                p = r[4] or (None, None, None)
                w.writerow([r[0], r[1], r[2], r[3]] + (["%.3f" % (c / 1000.0) for c in p] if r[4] else ["", "", ""]) + [r[5]])
