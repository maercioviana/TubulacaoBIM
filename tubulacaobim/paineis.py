# SPDX-License-Identifier: GPL-3.0-or-later
"""Navegador do projeto (esquerda) e paleta de peças (direita)."""
from __future__ import annotations

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import QLabel, QLineEdit, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget


def _no(pai, texto, dado=None, dica=""):
    it = QTreeWidgetItem(pai, [texto])
    it.setData(0, Qt.UserRole, dado)
    if dica:
        it.setToolTip(0, dica)
    return it


class Navegador(QWidget):
    """Linhas, equipamentos, vistas e pranchas do desenho aberto."""

    def __init__(self, s, plug, abrir_compositor):
        super().__init__()
        self.s, self.plug, self.abrir_compositor = s, plug, abrir_compositor
        self.arvore = QTreeWidget()
        self.arvore.setHeaderHidden(True)
        self.arvore.setAlternatingRowColors(True)
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        v.addWidget(self.arvore)
        self.arvore.itemClicked.connect(self._clique)
        self.arvore.itemDoubleClicked.connect(self._duplo)
        self._retrato = None
        # o plugin não avisa toda mudança (desfazer, mover): comparar um retrato curto é o mais simples
        self.relogio = QTimer(self)
        self.relogio.timeout.connect(self.atualizar)
        self.relogio.start(800)
        self.atualizar()

    def _conteudo(self):
        host = self.plug.host
        linhas = [(g, "%s — %s" % (l["tag"], self.plug.T.SERVICOS.get(l["servico"], {}).get("nome", l["servico"])))
                  for g, l in self.s.linhas_cache()]
        equips = [(g, "%s — %s" % (e["tag"], self.plug.E.EQUIPAMENTOS[e["tipo"]]["nome"]))
                  for g, e in host.equips_da_cena(self.s.scene)]
        folhas = [getattr(c, "name", "Prancha") for c in getattr(self.s.scene, "compositions", []) or []]
        return linhas, equips, folhas, self.plug.R.ATUAL

    def atualizar(self):
        linhas, equips, folhas, modo = self._conteudo()
        retrato = ([(id(g), t) for g, t in linhas], [(id(g), t) for g, t in equips], folhas, modo)
        if retrato == self._retrato:
            return
        self._retrato = retrato
        a = self.arvore
        a.clear()
        r = _no(a, "Linhas de tubulação (%d)" % len(linhas))
        for g, t in linhas:
            _no(r, t, ("linha", g), "Clique seleciona; duplo clique edita")
        r2 = _no(a, "%s (%d)" % ("Louças, metais e caixas" if modo == "residencial" else "Equipamentos", len(equips)))
        for g, t in equips:
            _no(r2, t, ("equip", g), "Clique seleciona; duplo clique edita")
        r3 = _no(a, "Vistas")
        for chave, nome in (("iso", "Isométrica"), ("planta", "Planta"), ("frente", "Frente"), ("lado", "Lado")):
            _no(r3, nome, ("vista", chave))
        r4 = _no(a, "Pranchas (%d)" % len(folhas))
        for nome in folhas:
            _no(r4, nome, ("folha", None), "Duplo clique abre o compositor de folhas")
        a.expandAll()

    def _clique(self, item, _col):
        tipo, alvo = item.data(0, Qt.UserRole) or (None, None)
        if tipo in ("linha", "equip"):
            self.s.selecionar(alvo)
        elif tipo == "vista":
            self.s.vista(alvo)

    def _duplo(self, item, _col):
        tipo, alvo = item.data(0, Qt.UserRole) or (None, None)
        if tipo == "linha":
            QTimer.singleShot(0, lambda: self.s.abrir_editor_projeto(alvo))
        elif tipo == "equip":
            QTimer.singleShot(0, lambda: self.s.abrir_editor_projeto(alvo))
        elif tipo == "folha":
            QTimer.singleShot(0, self.abrir_compositor)


class PaletaLateral(QWidget):
    """Todas as peças, instrumentos e equipamentos num só lugar, com busca."""

    def __init__(self, s, plug):
        super().__init__()
        self.s, self.plug = s, plug
        v = QVBoxLayout(self)
        v.setContentsMargins(4, 4, 4, 4)
        self.busca = QLineEdit()
        self.busca.setPlaceholderText("Buscar peça, terminal, instrumento ou equipamento…")
        self.busca.setClearButtonEnabled(True)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderHidden(True)
        self.arvore.setIconSize(QSize(34, 34))
        dica = QLabel("Clique em um item e depois no desenho. Esc encerra.")
        dica.setWordWrap(True)
        for w in (self.busca, self.arvore, dica):
            v.addWidget(w, 1 if w is self.arvore else 0)

        self.recarregar()
        self.arvore.itemClicked.connect(self._clique)
        self.busca.textChanged.connect(self.filtrar)

    def recarregar(self):
        """Refaz a árvore (a biblioteca do usuário muda com o programa aberto)."""
        s, plug = self.s, self.plug
        self.arvore.clear()
        nomes = {c[0]: (c[1].replace("\n", " "), c[3]) for c in plug.V.COMPONENTES + plug.R.COMPONENTES}
        modelo = s.tpl
        R = plug.R
        grupos = list(R.grupos_pecas(plug.P.GRUPOS))
        if not R.residencial():
            grupos += [("Instrumentos — " + g.split(" (")[0], i) for g, i in plug.P.GRUPOS_INSTR]
        for grupo, ids in grupos:
            if not ids:
                continue
            raiz = _no(self.arvore, grupo)
            for cid in ids:
                it = _no(raiz, nomes[cid][0], ("peca", cid), nomes[cid][1])
                ic = plug.V.icone_para(modelo, cid)
                if ic is not None:
                    it.setIcon(0, ic)
        grupos = {}
        vistos = R.grupos_equip(plug.E.GRUPOS_EQUIP)
        for tipo, cat in plug.E.EQUIPAMENTOS.items():
            if not cat["grupo"] or cat["grupo"] not in vistos:    # excluído da biblioteca, ou de outra modalidade
                continue
            raiz = grupos.get(cat["grupo"])
            if raiz is None:
                raiz = grupos[cat["grupo"]] = _no(self.arvore, ("" if R.residencial() and cat["grupo"] != R.MEUS else "Equipamentos — ")
                                                         + cat["grupo"])
            _no(raiz, cat["nome"], ("equip", tipo), cat["descricao"])
        self.arvore.topLevelItem(0).setExpanded(True)
        for i in range(self.arvore.topLevelItemCount()):
            if plug.meus.GRUPO in self.arvore.topLevelItem(i).text(0):
                self.arvore.topLevelItem(i).setExpanded(True)
        self.filtrar(self.busca.text())

    def filtrar(self, texto):
        t = texto.strip().lower()
        for i in range(self.arvore.topLevelItemCount()):
            raiz = self.arvore.topLevelItem(i)
            algum = False
            for k in range(raiz.childCount()):
                f = raiz.child(k)
                ok = not t or t in f.text(0).lower() or t in raiz.text(0).lower()
                f.setHidden(not ok)
                algum |= ok
            raiz.setHidden(not algum)
            if t:
                raiz.setExpanded(True)

    def _clique(self, item, _col):
        tipo, alvo = item.data(0, Qt.UserRole) or (None, None)
        if tipo == "peca":
            QTimer.singleShot(0, lambda: self.s.ativar_insercao(alvo))
        elif tipo == "equip":
            QTimer.singleShot(0, lambda: self.s.ativar_insercao_equip(alvo))
        else:
            item.setExpanded(not item.isExpanded())
