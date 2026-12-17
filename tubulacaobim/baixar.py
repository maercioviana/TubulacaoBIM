# SPDX-License-Identifier: GPL-3.0-or-later
"""Baixar modelos prontos. Todo arquivo baixado é dado não confiável: só https, extensões da lista, teto de
tamanho, nada é executado; depois passa pelo mesmo cadastro de um arquivo importado."""
from __future__ import annotations

import json
import re
import shutil
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QApplication, QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QProgressDialog,
                               QPushButton, QTabWidget, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import cadastro

TETO = 50 * 1024 * 1024
EXTENSOES = (".step", ".stp", ".stl", ".obj", ".glb")        # formatos que vêm inteiros num arquivo só
REPO = "FreeCAD/FreeCAD-library"
LICENCA = "CC-BY 3.0"
PASTAS = (("Tubos e conexões", "Pipes and tubes"), ("Dutos (HVAC)", "HVAC/Pipes"),
          ("Bombas", "Hydraulics/Pump"), ("Racor (filtro/conexão)", "Mechanical Parts/Racor"),
          ("Toda a biblioteca", ""))
SITES = (("TraceParts", "https://www.traceparts.com"), ("3D ContentCentral", "https://www.3dcontentcentral.com"),
         ("PARTcommunity (CADENAS)", "https://b2b.partcommunity.com"), ("GrabCAD Library", "https://grabcad.com/library"),
         ("McMaster-Carr", "https://www.mcmaster.com"))


def preparar_endereco(url: str):
    """-> (url pronta para baixar, nome de arquivo seguro). Levanta ValueError."""
    url = url.strip()
    p = urllib.parse.urlsplit(url)
    if p.scheme.lower() != "https" or not p.hostname:
        raise ValueError("o endereço precisa começar com https://")
    m = re.match(r"^/([^/]+)/([^/]+)/blob/(.+)$", p.path)
    if p.hostname == "github.com" and m:                      # página do GitHub -> o arquivo em si
        url = "https://raw.githubusercontent.com/%s/%s/%s" % m.groups()
        p = urllib.parse.urlsplit(url)
    nome = urllib.parse.unquote(p.path).replace("\\", "/").rsplit("/", 1)[-1]
    nome = re.sub(r'[<>:"|?*\x00-\x1f]', "_", nome).strip(" .")
    ext = Path(nome).suffix.lower()
    if ext not in EXTENSOES:
        raise ValueError("o endereço deve terminar no nome de um arquivo %s" % ", ".join(EXTENSOES))
    return url, nome[:-len(ext)][:80] + ext


class _SoHttps(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.lower().startswith("https://"):
            raise ValueError("o site redirecionou para um endereço sem https; download recusado")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _abrir(url):
    pedido = urllib.request.Request(url, headers={"User-Agent": "TubulacaoBIM"})
    return urllib.request.build_opener(_SoHttps).open(pedido, timeout=20)


def receber(resposta, destino: Path, andamento=None):
    """Grava a resposta em ``destino`` respeitando o teto. ``andamento(lidos, total)`` devolve False para cancelar."""
    total = int(resposta.headers.get("Content-Length") or 0)
    grande = ValueError("arquivo grande demais (limite de %d MB)" % (TETO // 1048576))
    if total > TETO:
        raise grande
    lidos = 0
    with open(destino, "wb") as f:
        while True:
            bloco = resposta.read(65536)
            if not bloco:
                break
            if not lidos and bloco.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
                raise ValueError("o endereço devolveu uma página da internet, não o arquivo do modelo")
            lidos += len(bloco)
            if lidos > TETO:
                raise grande
            f.write(bloco)
            if andamento and andamento(lidos, total) is False:
                raise ValueError("download cancelado")
    if not lidos or (total and lidos < total):
        raise ValueError("o download veio incompleto")
    return destino


def baixar(url, pasta, andamento=None) -> Path:
    url, nome = preparar_endereco(url)
    destino = Path(pasta) / nome
    try:
        with _abrir(url) as r:
            return receber(r, destino, andamento)
    except (urllib.error.URLError, OSError) as e:
        raise ValueError("não foi possível baixar: %s" % getattr(e, "reason", e)) from e


def itens_da_pasta(dados):
    """Resposta da API do GitHub -> [(é_pasta, nome, caminho, bytes)], pastas primeiro."""
    if not isinstance(dados, list):
        raise ValueError("resposta inesperada do GitHub")
    out = []
    for d in dados:
        pasta = d.get("type") == "dir"
        if pasta or (d.get("type") == "file" and Path(str(d.get("name"))).suffix.lower() in EXTENSOES):
            out.append((pasta, str(d["name"]), str(d["path"]), int(d.get("size") or 0)))
    return sorted(out, key=lambda x: (not x[0], x[1].lower()))


def listar_pasta(caminho):
    url = "https://api.github.com/repos/%s/contents/%s" % (REPO, urllib.parse.quote(caminho))
    try:
        with _abrir(url) as r:
            return itens_da_pasta(json.loads(r.read(8 * 1024 * 1024).decode("utf-8")))
    except urllib.error.HTTPError as e:
        extra = " (o GitHub limita consultas sem conta: tente de novo em uma hora)" if e.code in (403, 429) else ""
        raise ValueError("o GitHub respondeu %d%s" % (e.code, extra)) from e
    except (urllib.error.URLError, OSError) as e:
        raise ValueError("sem acesso ao GitHub: %s" % getattr(e, "reason", e)) from e


def endereco_na_biblioteca(caminho):
    return "https://raw.githubusercontent.com/%s/master/%s" % (REPO, urllib.parse.quote(caminho))


class BaixarModelos(QDialog):
    def __init__(self, casca):
        super().__init__(casca.window)
        self.casca = casca
        g = cadastro._plug()
        self.setWindowTitle("Baixar modelos")
        self.setStyleSheet(g.est.ESTILO)
        self.resize(760, 620)
        v = QVBoxLayout(self)
        v.addWidget(g.est.banner("⬇  BAIXAR MODELOS — o arquivo baixado abre no cadastro, onde você marca as "
                                 "conexões e guarda na biblioteca.", "nova"))
        abas = self.abas = QTabWidget()
        v.addWidget(abas, 1)

        w = QWidget()
        a = QVBoxLayout(w)
        texto = QLabel("Biblioteca pública do FreeCAD (github.com/%s), licença <b>%s</b>: ao usar um modelo, "
                       "cite a origem. Tem poucas peças de tubulação; para válvulas e equipamentos use os sites "
                       "de fabricantes." % (REPO, LICENCA))
        texto.setWordWrap(True)
        a.addWidget(texto)
        self.arvore = QTreeWidget()
        self.arvore.setHeaderLabels(["Pasta / arquivo", "Tamanho"])
        self.arvore.setColumnWidth(0, 520)
        for rotulo, caminho in PASTAS:
            self._pasta(self.arvore.invisibleRootItem(), rotulo, caminho)
        self.arvore.itemExpanded.connect(self.expandir)
        self.arvore.itemDoubleClicked.connect(lambda it, _c: self.baixar_selecionado())
        a.addWidget(self.arvore, 1)
        b = QPushButton("Baixar o arquivo selecionado")
        b.setProperty("acao", "primaria")
        b.setAutoDefault(False)
        b.clicked.connect(lambda: self.baixar_selecionado())
        a.addWidget(b)
        abas.addTab(w, "Biblioteca do FreeCAD")

        w = QWidget()
        a = QVBoxLayout(w)
        texto = QLabel("Cole o endereço <b>https</b> direto de um arquivo STEP, STL, OBJ ou GLB (limite de 50 MB). "
                       "Confira no site a licença de uso do modelo.")
        texto.setWordWrap(True)
        a.addWidget(texto)
        self.ed_url = g.est.ed(QLineEdit())
        self.ed_url.setPlaceholderText("https://…/modelo.step")
        self.ed_url.returnPressed.connect(self.baixar_endereco)
        a.addWidget(self.ed_url)
        b = QPushButton("Baixar")
        b.setProperty("acao", "primaria")
        b.setAutoDefault(False)
        b.clicked.connect(lambda: self.baixar_endereco())
        a.addWidget(b)
        a.addStretch(1)
        abas.addTab(w, "Endereço de um arquivo")

        w = QWidget()
        a = QVBoxLayout(w)
        texto = QLabel("Estes sites abrem no seu navegador. Em geral pedem cadastro gratuito; baixe o modelo em "
                       "<b>STEP</b> e depois use «Importar modelo». As condições de uso são de cada site.")
        texto.setWordWrap(True)
        a.addWidget(texto)
        for nome, url in SITES:
            b = QPushButton("%s  —  %s" % (nome, url))
            b.setAutoDefault(False)
            b.clicked.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            a.addWidget(b)
        b = QPushButton("Importar um arquivo já baixado…")
        b.setAutoDefault(False)
        b.clicked.connect(lambda: (self.accept(), cadastro.importar_arquivo(self.casca)))
        a.addWidget(b)
        a.addStretch(1)
        abas.addTab(w, "Sites de fabricantes")

    def _pasta(self, pai, rotulo, caminho):
        it = QTreeWidgetItem(pai, [rotulo, ""])
        it.setData(0, Qt.UserRole, (True, caminho, False))        # (é pasta, caminho, já lida)
        it.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        return it

    def expandir(self, item):
        pasta, caminho, lida = item.data(0, Qt.UserRole)
        if not pasta or lida:
            return
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            itens = listar_pasta(caminho)
        except ValueError as e:
            item.setExpanded(False)
            QMessageBox.warning(self, "Biblioteca do FreeCAD", str(e))
            return
        finally:
            QApplication.restoreOverrideCursor()
        item.setData(0, Qt.UserRole, (True, caminho, True))
        for eh_pasta, nome, cam, tam in itens:
            if eh_pasta:
                self._pasta(item, nome, cam)
            else:
                f = QTreeWidgetItem(item, [nome, "%.0f KB" % (tam / 1024)])
                f.setData(0, Qt.UserRole, (False, cam, True))
        if not itens:
            QTreeWidgetItem(item, ["(nenhum modelo em formato aceito)", ""]).setData(0, Qt.UserRole, (False, "", True))

    def baixar_selecionado(self):
        it = self.arvore.currentItem()
        dado = it.data(0, Qt.UserRole) if it else None
        if not dado or dado[0] or not dado[1]:
            return None
        url = endereco_na_biblioteca(dado[1])
        return self._receber(url, dict(licenca=LICENCA, autor="colaboradores da FreeCAD-library", origem=url,
                                       nome=Path(dado[1]).stem))

    def baixar_endereco(self):
        url = self.ed_url.text().strip()
        if not url:
            return None
        return self._receber(url, dict(licenca="não informada: confira no site", autor="não informado", origem=url))

    def _receber(self, url, origem):
        pasta = tempfile.mkdtemp(prefix="tbim-modelo-")
        barra = QProgressDialog("Baixando…", "Cancelar", 0, 100, self)
        barra.setWindowModality(Qt.WindowModal)
        barra.setMinimumDuration(300)

        def andamento(lidos, total):
            barra.setLabelText("Baixando… %.1f MB" % (lidos / 1048576))
            barra.setValue(min(99, lidos * 100 // total) if total else 0)
            QApplication.processEvents()
            return not barra.wasCanceled()
        # shortcut: baixa na própria interface (até 20 s parada se o site não responder); usar QThread se incomodar
        try:
            arquivo = baixar(url, pasta, andamento)
        except ValueError as e:
            shutil.rmtree(pasta, ignore_errors=True)
            QMessageBox.warning(self, "Baixar modelos", str(e))
            return None
        finally:
            barra.close()
        self.accept()
        d = cadastro.importar_arquivo(self.casca, str(arquivo), origem)
        if d is None:
            shutil.rmtree(pasta, ignore_errors=True)
        else:
            d.finished.connect(lambda _r, p=pasta: shutil.rmtree(p, ignore_errors=True))
        return d
