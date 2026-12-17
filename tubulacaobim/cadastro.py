# SPDX-License-Identifier: GPL-3.0-or-later
"""Biblioteca do usuário: cadastro de um item (prévia clicável) e a janela «Minha biblioteca»."""
from __future__ import annotations

import importlib
import math
import os
import shutil
from pathlib import Path
from types import SimpleNamespace

from PySide6.QtCore import QPointF, QRectF, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QBrush, QColor, QDesktopServices, QIcon, QPainter, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout,
                               QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QTableWidget,
                               QTableWidgetItem, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import modelos3d as M3
from .tema import CARAMELO, MARINHO

_PLUGIN = "ingetrazo_plugin_tubulacao_industrial"
COLUNAS = ["Nome", "Descrição", "DN (NPS)", "Classe", "X", "Y", "Z", "Dir. X", "Dir. Y", "Dir. Z"]


def _mod(nome):
    return importlib.import_module(f"{_PLUGIN}.{nome}")


def _plug():
    return SimpleNamespace(meus=_mod("meus"), V=_mod("visual"), E=_mod("equip"), T=_mod("tabelas"),
                           est=_mod("estilo"))


def _cena(g, tris):
    return g.V.Cena(SimpleNamespace(f=[([t[0], t[1], t[2]], None, t[3] or g.meus.CINZA) for t in tris]))


class Previa(QWidget):
    """Vista 3D: arraste gira, roda aproxima, clique (sem arrastar) escolhe uma face."""
    clicou = Signal(int)

    def __init__(self):
        super().__init__()
        self.setMinimumSize(380, 380)
        self.g = _plug()
        self.tris, self.marcas, self.sel = [], [], -1
        self.az, self.el, self.zoom = self.g.V.AZ0, self.g.V.EL0, 1.0
        self._ult = self._ini = None
        self.cena = None

    def definir(self, tris, marcas=(), sel=-1):
        if tris is not self.tris:
            self.tris = tris
            self.cena = _cena(self.g, tris)
        self.marcas, self.sel = [m for m in marcas if m["pos"]], sel
        self.update()

    def _retangulo(self):
        w, h = self.width() * self.zoom, self.height() * self.zoom
        return QRectF((self.width() - w) / 2, (self.height() - h) / 2, w, h)

    def _projetor(self):
        """ponto 3D -> (x, y na tela, profundidade); o mesmo cálculo de visual.desenhar."""
        ca, sa = math.cos(self.az), math.sin(self.az)
        ce, se = math.cos(self.el), math.sin(self.el)
        r = self._retangulo()
        cx, cy, cz = self.cena.c
        esc = min(r.width(), r.height()) / (2 * self.cena.raio)
        ox, oy = r.center().x(), r.center().y()

        def tr(q):
            x, y, z = q[0] - cx, q[1] - cy, q[2] - cz
            xr, yr = x * ca - y * sa, x * sa + y * ca
            return ox + xr * esc, oy - (yr * se + z * ce) * esc, yr * ce - z * se
        return tr

    def triangulo_em(self, x, y) -> int:
        """Índice do triângulo da frente sob o ponto da tela, ou -1."""
        tr = self._projetor()
        melhor, qual = None, -1
        for i, t in enumerate(self.tris):
            (ax, ay, az), (bx, by, bz), (cx, cy, cz) = tr(t[0]), tr(t[1]), tr(t[2])
            d = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
            if abs(d) < 1e-9:
                continue
            u = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / d
            v = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / d
            w = 1 - u - v
            if min(u, v, w) < -1e-6:
                continue
            prof = u * az + v * bz + w * cz
            if melhor is None or prof < melhor:
                melhor, qual = prof, i
        return qual

    def paintEvent(self, _e):
        p = QPainter(self)
        p.fillRect(self.rect(), QColor("#FBF4DF"))
        if not self.cena or not self.cena.faces:
            return
        cena = self.cena
        if self._ult is not None and len(cena.faces) > 12000:      # girando um modelo pesado: amostra
            cena = SimpleNamespace(faces=cena.faces[::len(cena.faces) // 8000 + 1], c=cena.c, raio=cena.raio)
        self.g.V.desenhar(p, self._retangulo(), cena, self.az, self.el)
        tr = self._projetor()
        p.setRenderHint(QPainter.Antialiasing, True)
        for i, m in enumerate(self.marcas):
            a = m["pos"]
            pa, pb = tr(a), tr([a[k] + m["dir"][k] * self.cena.raio * 0.28 for k in range(3)])
            cor = QColor(CARAMELO if i == self.sel else MARINHO)
            p.setPen(QPen(cor, 3))
            p.drawLine(QPointF(pa[0], pa[1]), QPointF(pb[0], pb[1]))
            p.setBrush(QBrush(cor))
            p.drawEllipse(QPointF(pa[0], pa[1]), 5, 5)
            p.drawText(QPointF(pb[0] + 4, pb[1] - 4), m["nome"])

    def mousePressEvent(self, e):
        self._ini = self._ult = e.position()

    def mouseMoveEvent(self, e):
        if self._ult is None:
            return
        d = e.position() - self._ult
        self._ult = e.position()
        self.az -= d.x() * 0.012
        self.el = max(-1.55, min(1.55, self.el + d.y() * 0.012))
        self.update()

    def mouseReleaseEvent(self, e):
        parado = self._ini is not None and (e.position() - self._ini).manhattanLength() < 5
        self._ult = self._ini = None
        self.update()
        if parado and e.button() == Qt.LeftButton and self.cena:
            i = self.triangulo_em(e.position().x(), e.position().y())
            if i >= 0:
                self.clicou.emit(i)

    def wheelEvent(self, e):
        self.zoom = max(0.4, min(12.0, self.zoom * (1.18 if e.angleDelta().y() > 0 else 1 / 1.18)))
        self.update()


class CadastroItem(QDialog):
    """``tris`` em mm. ``caminho``: arquivo importado (guarda cópia; STL/OBJ pedem a unidade).
    ``item``: item existente (editar grava com identificador novo; ``duplicar`` mantém o antigo)."""

    def __init__(self, casca, tris=None, caminho=None, origem=None, item=None, duplicar=False):
        super().__init__(casca.window)
        self.casca, self.caminho, self.origem = casca, Path(caminho) if caminho else None, dict(origem or {})
        self.antigo, self.duplicar = item, duplicar
        self.salvo = None
        g = self.g = _plug()
        self.setWindowTitle("Guardar na biblioteca" if item is None else
                            ("Duplicar item" if duplicar else "Editar item da biblioteca"))
        self.setStyleSheet(g.est.ESTILO)
        self.resize(1180, 740)
        self.tris = list(g.meus.triangulos(item) if item else tris)
        self.unidade = "mm"
        self.conexoes = []
        ed = g.est.ed

        raiz = QVBoxLayout(self)
        raiz.addWidget(g.est.banner("📦  BIBLIOTECA — preencha o cadastro e clique nas faces do modelo para marcar "
                                    "as conexões.", "nova"))
        meio = QHBoxLayout()
        raiz.addLayout(meio, 1)
        esq = QVBoxLayout()
        self.previa = Previa()
        self.previa.clicou.connect(self.marcar_face)
        esq.addWidget(self.previa, 1)
        h = QHBoxLayout()
        for n, eixo in enumerate("XYZ"):
            b = QPushButton("Girar 90° em %s" % eixo)
            b.setProperty("eixo", eixo)
            b.clicked.connect(lambda _=False, k=n: self.girar(k))
            h.addWidget(b)
        esq.addLayout(h)
        self.l_tam = g.est.calc("")
        esq.addWidget(self.l_tam)
        ajuda = QLabel("Arraste para girar a vista · a roda aproxima · <b>clique numa face plana</b> para criar uma "
                       "conexão no centro dela. Z é a vertical: use «Girar» se o modelo vier deitado.")
        ajuda.setWordWrap(True)
        esq.addWidget(ajuda)
        meio.addLayout(esq, 5)

        dir_ = QVBoxLayout()
        meio.addLayout(dir_, 6)
        f = QFormLayout()
        dir_.addLayout(f)
        self.ed_nome = ed(QLineEdit(self.origem.get("nome") or (self.caminho.stem if self.caminho else "")))
        self.ed_desc = ed(QLineEdit())
        self.ed_desc.setPlaceholderText("texto que sai na lista de materiais (vazio = o nome)")
        self.cb_tipo = ed(QComboBox())
        for k, t in g.meus.TIPOS.items():
            self.cb_tipo.addItem(t, k)
        self.cb_fun = ed(QComboBox())
        for k, t in g.meus.FUNCOES.items():
            self.cb_fun.addItem(t, k)
        self.ed_pref = ed(QLineEdit())
        self.ed_pref.setMaxLength(6)
        self.ed_pref.setPlaceholderText("ex.: XV, FT, P")
        self.sp_massa = ed(QDoubleSpinBox())
        self.sp_massa.setRange(0, 1e6)
        self.sp_massa.setDecimals(1)
        self.sp_massa.setSuffix(" kg")
        self.sp_massa.setSpecialValueText("não informada")
        self.chk_fl = ed(QCheckBox("Peça flangeada (o programa coloca contraflanges, juntas e parafusos)"))
        self.chk_fl.setChecked(True)
        self.ed_norma = ed(QLineEdit())
        self.ed_norma.setPlaceholderText("norma, fabricante, modelo (opcional)")
        f.addRow("Nome:", self.ed_nome)
        f.addRow("Descrição:", self.ed_desc)
        f.addRow("Tipo:", self.cb_tipo)
        f.addRow("Função na simulação:", self.cb_fun)
        f.addRow("Prefixo da tag:", self.ed_pref)
        f.addRow("Massa:", self.sp_massa)
        f.addRow(self.chk_fl)
        f.addRow("Referência:", self.ed_norma)
        self.cb_un = None
        if self.caminho and self.caminho.suffix.lower() in M3.COM_UNIDADE:
            self.cb_un = ed(QComboBox())
            for u, t in (("mm", "milímetros"), ("cm", "centímetros"), ("m", "metros"), ("pol", "polegadas")):
                self.cb_un.addItem(t, u)
            self.cb_un.currentIndexChanged.connect(self.trocar_unidade)
            f.addRow("Unidade do arquivo:", self.cb_un)
        self.l_regra = QLabel()
        self.l_regra.setWordWrap(True)
        dir_.addWidget(self.l_regra)
        self.tab = QTableWidget(0, len(COLUNAS))
        self.tab.setHorizontalHeaderLabels(COLUNAS)
        self.tab.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.tab.setSelectionBehavior(QTableWidget.SelectRows)
        self.tab.itemSelectionChanged.connect(self.redesenhar)
        self.tab.itemChanged.connect(self._celula)
        dir_.addWidget(self.tab, 1)
        h = QHBoxLayout()
        for texto, fn in (("Inverter direção", self.inverter), ("Remover conexão", self.remover)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        dir_.addLayout(h)
        if self.origem.get("licenca") or self.origem.get("origem") or (item and item.get("licenca")):
            self.l_origem = QLabel()
            self.l_origem.setWordWrap(True)
            self.l_origem.setTextInteractionFlags(Qt.TextSelectableByMouse)
            dir_.addWidget(self.l_origem)

        h = QHBoxLayout()
        h.addStretch(1)
        b = QPushButton("Cancelar")
        b.clicked.connect(self.reject)
        h.addWidget(b)
        b = QPushButton("Guardar na biblioteca")
        b.setProperty("acao", "primaria")
        b.clicked.connect(self.guardar)
        h.addWidget(b)
        raiz.addLayout(h)
        for w in self.findChildren(QPushButton):
            w.setAutoDefault(False)

        if item:
            self._carregar(item)
        if hasattr(self, "l_origem"):
            self.l_origem.setText("Origem: %s\nAutor: %s · Licença: %s" % (
                self.origem.get("origem", "—"), self.origem.get("autor", "—"), self.origem.get("licenca", "—")))
            self.l_origem.setTextFormat(Qt.PlainText)          # texto vindo de fora
        self.cb_tipo.currentIndexChanged.connect(self._tipo_mudou)
        self._tipo_mudou()
        self.preencher_tabela()

    def _carregar(self, d):
        self.ed_nome.setText(d["nome"] + (" (cópia)" if self.duplicar else ""))
        self.ed_desc.setText(d.get("descricao", ""))
        self.cb_tipo.setCurrentIndex(self.cb_tipo.findData(d["tipo"]))
        self.cb_fun.setCurrentIndex(max(0, self.cb_fun.findData(d.get("funcao", ""))))
        self.ed_pref.setText(d["prefixo"])
        self.sp_massa.setValue(float(d.get("massa") or 0))
        self.chk_fl.setChecked(bool(d.get("flangeada", True)))
        self.ed_norma.setText(d.get("norma", ""))
        self.origem = {k: d[k] for k in ("origem", "autor", "licenca") if d.get(k)}
        self.conexoes = [dict(c, pos=list(c["pos"]), dir=list(c["dir"])) for c in d["conexoes"]]

    # ------------------------------------------------------------ modelo
    def tipo(self):
        return self.cb_tipo.currentData()

    def _tipo_mudou(self, *_):
        t = self.tipo()
        self.cb_fun.setEnabled(t == "equip")
        self.chk_fl.setEnabled(t in ("linha", "instr_linha"))
        duas = "<b>Duas conexões</b> alinhadas: a 1ª é a entrada e a 2ª a saída (sentido do fluxo)."
        self.l_regra.setText({
            "equip": "<b>Bocais:</b> marque a face de cada bocal (N1, N2…). Numa bomba, N1 é a sucção e N2 a descarga.",
            "linha": duas, "instr_linha": duas,
            "tomada": "<b>Uma conexão:</b> a face da base do instrumento, que assenta no tubo (a seta aponta para o tubo).",
            "suporte": "<b>Uma conexão:</b> a face onde o tubo apoia (a seta aponta para o tubo, em geral para cima).",
        }[t])

    def redesenhar(self):
        self.previa.definir(self.tris, self.conexoes, self.tab.currentRow())
        mn, mx = self.g.meus.caixa_de(self.tris)
        self.l_tam.setText("Dimensões (X × Y × Z): %.0f × %.0f × %.0f mm · %d triângulos"
                           % (mx[0] - mn[0], mx[1] - mn[1], mx[2] - mn[2], len(self.tris)))

    def _transformar(self, ponto, direcao=None):
        self.tris = [(ponto(t[0]), ponto(t[1]), ponto(t[2]), t[3]) for t in self.tris]
        for c in self.conexoes:
            c["pos"] = list(ponto(c["pos"]))
            if direcao:
                c["dir"] = list(direcao(c["dir"]))
        self.preencher_tabela(self.tab.currentRow())

    def girar(self, eixo):
        i, j = [(1, 2), (2, 0), (0, 1)][eixo]

        def r(p):
            q = list(p)
            q[i], q[j] = -p[j], p[i]
            return tuple(q)
        self._transformar(r, r)

    def trocar_unidade(self, *_):
        nova = self.cb_un.currentData()
        k = M3.UNIDADES[nova] / M3.UNIDADES[self.unidade]
        self.unidade = nova
        self._transformar(lambda p: (p[0] * k, p[1] * k, p[2] * k))

    # ------------------------------------------------------------ conexões
    def marcar_face(self, indice):
        meus = self.g.meus
        centro, normal, ids = meus.regiao_plana(self.tris, indice)
        raio = max(math.dist(centro, p) for i in ids for p in self.tris[i][:3])
        maximo = meus.N_CONEXOES[self.tipo()][1]
        if len(self.conexoes) < maximo:
            nomes = {c["nome"] for c in self.conexoes}
            n = next(i for i in range(1, 100) if "N%d" % i not in nomes)
            self.conexoes.append(dict(nome="N%d" % n, desc="", nps="4", classe="", pos=[], dir=[]))
            linha = len(self.conexoes) - 1
        else:                                       # já tem todas: o clique move a selecionada
            linha = max(0, self.tab.currentRow())
        self.conexoes[linha].update(pos=[round(x, 2) for x in centro], dir=[round(x, 4) for x in normal])
        self.preencher_tabela(linha)
        self.l_regra.setText("%s: face de Ø %.0f mm marcada. Confira o DN na tabela. A seta deve apontar para %s." % (
            self.conexoes[linha]["nome"], 2 * raio,
            "o lado do tubo" if self.tipo() in ("tomada", "suporte") else "fora da peça"))

    def preencher_tabela(self, linha=0):
        t = self.tab
        t.blockSignals(True)
        t.setRowCount(len(self.conexoes))
        for r, c in enumerate(self.conexoes):
            t.setItem(r, 0, QTableWidgetItem(c["nome"]))
            t.setItem(r, 1, QTableWidgetItem(c.get("desc", "")))
            for col, chave, opcoes in ((2, "nps", [(n, n) for n in self.g.E.NPS_ORDEM]),
                                       (3, "classe", [("padrão", "")] + [(x, x) for x in self.g.T.CLASSES_FLANGE])):
                cb = QComboBox()
                for texto, val in opcoes:
                    cb.addItem(texto, val)
                cb.setCurrentIndex(max(0, cb.findData(c.get(chave) or "")))
                cb.currentIndexChanged.connect(
                    lambda _i, w=cb, rr=r, k=chave: self.conexoes[rr].update({k: w.currentData()}))
                t.setCellWidget(r, col, cb)
            for k in range(3):
                t.setItem(r, 4 + k, QTableWidgetItem("%.1f" % c["pos"][k]))
                t.setItem(r, 7 + k, QTableWidgetItem("%.3f" % c["dir"][k]))
        if self.conexoes:
            t.selectRow(max(0, min(linha, len(self.conexoes) - 1)))
        t.blockSignals(False)
        self.redesenhar()

    def _celula(self, it):
        r, col = it.row(), it.column()
        c = self.conexoes[r]
        if col == 0:
            c["nome"] = it.text().strip() or c["nome"]
        elif col == 1:
            c["desc"] = it.text().strip()
        else:
            chave, k = ("pos", col - 4) if col < 7 else ("dir", col - 7)
            try:
                v = float(it.text().replace(",", "."))
                if not math.isfinite(v):
                    raise ValueError
                c[chave][k] = v
            except ValueError:
                self.preencher_tabela(r)
                return
        self.redesenhar()

    def inverter(self):
        r = self.tab.currentRow()
        if 0 <= r < len(self.conexoes):
            self.conexoes[r]["dir"] = [-x for x in self.conexoes[r]["dir"]]
            self.preencher_tabela(r)

    def remover(self):
        r = self.tab.currentRow()
        if 0 <= r < len(self.conexoes):
            del self.conexoes[r]
            self.preencher_tabela(r)

    # ------------------------------------------------------------ gravação
    def guardar(self):
        meus = self.g.meus
        nome = self.ed_nome.text().strip()
        equip = self.tipo() == "equip"
        dados = dict(self.origem, nome=nome, tipo=self.tipo(), descricao=self.ed_desc.text().strip() or nome,
                     funcao=self.cb_fun.currentData() if equip else "",
                     prefixo=self.ed_pref.text().strip().upper(), massa=self.sp_massa.value(),
                     flangeada=self.chk_fl.isChecked(), norma=self.ed_norma.text().strip())
        try:
            if dados["funcao"] == "bomba" and len(self.conexoes) < 2:
                raise ValueError("uma bomba precisa de dois bocais: N1 (sucção) e N2 (descarga)")
            d = meus.montar_item(dados, self.tris, self.conexoes)
            n = len(d["malha"]["f"])
            if n > meus.AVISO_TRI and QMessageBox.question(
                    self, "Modelo pesado", "O modelo tem %d triângulos e pode deixar o desenho lento. Guardar assim?"
                    % n) != QMessageBox.Yes:
                return
            pasta = meus.gravar(d)
            if self.caminho and self.caminho.is_file():
                shutil.copyfile(self.caminho, os.path.join(pasta, "original" + self.caminho.suffix.lower()))
            elif self.antigo:
                for arq in (Path(meus.DIR) / self.antigo["id"]).glob("original.*"):
                    shutil.copy(arq, pasta)
            meus.registrar(d)
            if self.antigo and not self.duplicar:
                meus.excluir(self.antigo["id"])
                meus.esconder(meus.chave(self.antigo))
        except (ValueError, OSError) as e:
            QMessageBox.warning(self, "Não foi possível guardar", str(e))
            return
        self.salvo = d
        atualizar_paletas(self.casca)
        self.casca.s.flash("«%s» guardado na biblioteca, no grupo «%s»." % (d["nome"], meus.GRUPO), 6000)
        self.accept()


def atualizar_paletas(casca):
    s = casca.s
    for atributo in ("paleta", "paleta_i", "paleta_e"):          # são recriadas na próxima abertura
        d = getattr(s, atributo)
        if d is not None:
            d.close()
            setattr(s, atributo, None)
    casca.paleta.recarregar()


# ------------------------------------------------------------------ comandos
def mostrar(casca, d):
    d.setAttribute(Qt.WA_DeleteOnClose)
    d.open()
    return d


def guardar_selecao(casca):
    try:
        tris = M3.da_selecao(casca.s.scene)
    except ValueError as e:
        QMessageBox.warning(casca.window, "Guardar na biblioteca", str(e))
        return None
    if not tris:
        QMessageBox.information(casca.window, "Guardar na biblioteca",
                                "Selecione primeiro as faces ou o grupo que formam a peça. (Na aba Modelar 3D: "
                                "desenhe a peça, selecione tudo dela e crie um Grupo.)")
        return None
    return mostrar(casca, CadastroItem(casca, tris))


def importar_arquivo(casca, caminho=None, origem=None):
    if caminho is None:
        caminho, _ = QFileDialog.getOpenFileName(
            casca.window, "Importar modelo para a biblioteca", "",
            "Modelos 3D (%s)" % " ".join("*" + e for e in M3.EXTENSOES))
        if not caminho:
            return None
    casca.window.setCursor(Qt.WaitCursor)
    try:
        tris = M3.ler(caminho)
    except ValueError as e:
        QMessageBox.warning(casca.window, "Importar modelo", str(e))
        return None
    finally:
        casca.window.unsetCursor()
    return mostrar(casca, CadastroItem(casca, tris, caminho=caminho, origem=origem))


class MinhaBiblioteca(QDialog):
    def __init__(self, casca):
        super().__init__(casca.window)
        self.casca = casca
        g = self.g = _plug()
        self.setWindowTitle("Minha biblioteca")
        self.setStyleSheet(g.est.ESTILO)
        self.resize(860, 560)
        v = QVBoxLayout(self)
        v.addWidget(g.est.banner("📚  MINHA BIBLIOTECA — peças, instrumentos, suportes e equipamentos guardados neste "
                                 "computador.", "leitura"))
        self.lista = QTreeWidget()
        self.lista.setHeaderLabels(["Nome", "Tipo", "Tag", "Conexões", "Licença"])
        self.lista.setIconSize(QSize(48, 48))
        self.lista.setRootIsDecorated(False)
        self.lista.header().setSectionResizeMode(0, QHeaderView.Stretch)
        self.lista.header().setStretchLastSection(False)
        self.lista.itemDoubleClicked.connect(lambda *_: self.inserir())
        v.addWidget(self.lista, 1)
        self.l_aviso = QLabel()
        self.l_aviso.setWordWrap(True)
        v.addWidget(self.l_aviso)
        h = QHBoxLayout()
        for texto, fn in (("Inserir no desenho", self.inserir), ("Editar…", lambda: self.editar()),
                          ("Duplicar…", lambda: self.editar(True)), ("Excluir", self.excluir),
                          ("Importar arquivo…", self.importar), ("Abrir a pasta", self.pasta)):
            b = QPushButton(texto)
            b.setAutoDefault(False)
            if fn == self.inserir:
                b.setProperty("acao", "primaria")
            b.clicked.connect(lambda _=False, f=fn: f())
            h.addWidget(b)
        v.addLayout(h)
        self.atualizar()

    def atualizar(self):
        meus = self.g.meus
        itens, ruins = meus.listar()
        self.lista.clear()
        for d in itens:
            it = QTreeWidgetItem([d["nome"], meus.TIPOS[d["tipo"]].split(" (")[0], d["prefixo"],
                                  ", ".join('%s %s"' % (c["nome"], c["nps"]) for c in d["conexoes"]),
                                  d.get("licenca", "")])
            it.setData(0, Qt.UserRole, d["id"])
            it.setIcon(0, QIcon(self.g.V.miniatura(_cena(self.g, meus.triangulos(d)), 48)))
            self.lista.addTopLevelItem(it)
        if itens:
            self.lista.setCurrentItem(self.lista.topLevelItem(0))
        for k in range(1, 5):
            self.lista.resizeColumnToContents(k)
        self.l_aviso.setText("%d item(ns).%s" % (len(itens), " Ilegíveis (ignorados): %s" % ", ".join(
            n for n, _e in ruins) if ruins else " Use «Guardar na biblioteca» ou «Importar arquivo» para acrescentar."))

    def atual(self):
        it = self.lista.currentItem()
        return self.g.meus.ler(it.data(0, Qt.UserRole)) if it else None

    def inserir(self):
        d = self.atual()
        if d:
            meus = self.g.meus
            k = meus.registrar(d)
            self.accept()
            if d["tipo"] == "equip":
                self.casca.s.ativar_insercao_equip(k)
            else:
                self.casca.s.ativar_insercao(meus.cid(d))

    def editar(self, duplicar=False):
        d = self.atual()
        if d:
            CadastroItem(self.casca, item=d, duplicar=duplicar).exec()
            self.atualizar()

    def excluir(self):
        d = self.atual()
        if not d or QMessageBox.question(
                self, "Excluir da biblioteca", "Excluir «%s» da biblioteca? Os arquivos do item serão apagados. "
                "Projetos que já o usam continuam com a cópia deles." % d["nome"]) != QMessageBox.Yes:
            return
        try:
            self.g.meus.excluir(d["id"])
        except OSError as e:
            QMessageBox.warning(self, "Excluir", str(e))
        else:
            self.g.meus.esconder(self.g.meus.chave(d))
            atualizar_paletas(self.casca)
        self.atualizar()

    def importar(self):
        self.accept()
        importar_arquivo(self.casca)

    def pasta(self):
        os.makedirs(self.g.meus.DIR, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(self.g.meus.DIR))
