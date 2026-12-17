# SPDX-License-Identifier: GPL-3.0-or-later
"""Central da suíte: a janela que envia e recebe modelos de ArchBIM, EletricaBIM, EstrutCALC e ClashBIM.

A lógica fica em suite.py; aqui só a tela. O que entra no desenho entra num passo só de Desfazer."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QHBoxLayout, QLabel, QListWidget, QListWidgetItem,
                               QMessageBox, QPushButton, QTableWidget, QTableWidgetItem, QTabWidget, QVBoxLayout,
                               QWidget)

from . import suite as S

CHAVE_PONTE = "suite/ponte"
ABAS = ("ArchBIM", "EletricaBIM", "EstrutCALC", "ClashBIM")


def nome_projeto(window) -> str:
    p = getattr(window, "_current_path", None)
    return Path(p).stem if p else "projeto"


def mudar_cena(s, fn):
    """Roda ``fn(scene)`` como um passo de Desfazer; devolve o que ela devolveu ou levanta o erro."""
    from core.history import SnapshotImport
    volta = []
    h = s.viewport.history
    h.execute(SnapshotImport(lambda cena: volta.append(fn(cena))))
    s.viewport.notify_scene_changed()
    if h.last_error:
        raise S.ErroSuite(str(h.last_error))
    return volta[0] if volta else None


def trazer(casca, arquivo: Path) -> str:
    """Põe no desenho o arquivo recebido; devolve o recado para a barra de status."""
    s, nome = casca.s, Path(arquivo).stem
    suf = Path(arquivo).suffix.lower()
    if suf == ".igz":
        prog = S.origem(Path(arquivo))
        mudar_cena(s, lambda cena: S.igz_como_grupo(cena, Path(arquivo), f"{prog} · {nome}"))
        return f"{prog}: «{nome}» entrou como um grupo só (receber de novo troca o grupo)."
    if suf == ".ecalc":
        mudar_cena(s, lambda cena: S.ecalc_como_grupo(cena, Path(arquivo), f"Estrutura · {nome}"))
        return f"Estrutura de «{nome}»: pilares, vigas e lajes em volumes transparentes."
    if suf == ".dxf":
        casca.window._import_dxf_path(Path(arquivo))
        return f"Planta «{nome}» importada do DXF."
    if suf == ".dwg":
        casca.window._import_dwg_path(Path(arquivo))
        return f"Planta «{nome}» importada do DWG."
    raise S.ErroSuite("Este tipo de arquivo se lê na aba do ClashBIM.")


def ponte_ligada(window) -> bool:
    b = getattr(window, "_ai_bridge", None)
    return bool(b is not None and b.running)


def ligar_ponte(window, ligar: bool) -> bool:
    """A ponte local que deixa os outros programas falarem com este. Devolve se ficou ligada."""
    QSettings().setValue(CHAVE_PONTE, "1" if ligar else "0")
    secao = getattr(window, "_ai_bridge_section", None)        # a mesma da aba «IA» do programa-base
    if secao is None:
        return False
    if ligar:
        return secao.start()
    secao.stop()
    return False


class CentralSuite(QDialog):
    def __init__(self, casca, aba: str = ""):
        super().__init__(casca.window)
        self.casca, self.s = casca, casca.s
        self.setWindowTitle("Central da suíte BIM")
        self.resize(760, 620)
        v = QVBoxLayout(self)
        self.pasta = S.pasta_de_troca()
        topo = QHBoxLayout()
        topo.addWidget(QLabel(f"Pasta de troca: <code>{self.pasta}</code>"), 1)
        b = QPushButton("Abrir pasta")
        b.clicked.connect(lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.pasta))))
        topo.addWidget(b)
        v.addLayout(topo)
        self.ponte = QCheckBox("Conversa direta: deixar os programas da suíte abertos neste computador falarem com este "
                               "(soquete local 127.0.0.1)")
        self.ponte.setChecked(ponte_ligada(casca.window))
        self.ponte.toggled.connect(self._ponte)
        v.addWidget(self.ponte)
        self.abas = QTabWidget()
        v.addWidget(self.abas, 1)
        for nome in ABAS:
            self.abas.addTab(getattr(self, "_aba_" + nome.lower())(), nome)
        v.addWidget(QLabel("<b>Recebidos na pasta de troca</b> (o que os outros programas deixaram para este)"))
        self.lista = QListWidget()
        self.lista.itemDoubleClicked.connect(lambda _i: self._trazer())
        v.addWidget(self.lista, 1)
        h = QHBoxLayout()
        for rotulo, fn in (("Trazer para o projeto", self._trazer), ("Atualizar a lista", self.atualizar)):
            b = QPushButton(rotulo)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch(1)
        v.addLayout(h)
        self.status = QLabel(wordWrap=True)
        v.addWidget(self.status)
        if aba in ABAS:
            self.abas.setCurrentIndex(ABAS.index(aba))
        self.atualizar()

    # ---------------------------------------------------------- abas
    def _cabecalho(self, nome, v):
        exe = S.executavel(nome)
        v.addWidget(QLabel(f"<b>{nome}</b>: {S.PROGRAMAS[nome]['papel']}.<br>"
                           + (f"Instalado em <code>{exe.parent}</code>." if exe else
                              "<span style='color:#9a3412'>Não está instalado neste computador: a troca vai pela pasta.</span>")))

    def _botao(self, v, rotulo, fn):
        b = QPushButton(rotulo)
        b.clicked.connect(lambda: self._tentar(fn))
        v.addWidget(b)
        return b

    def _aba_archbim(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self._cabecalho("ArchBIM", v)
        v.addWidget(QLabel("Com o ArchBIM aberto e a «Ponte de IA (MCP)» ligada lá, a troca é direta, com o modelo como "
                           "está na tela:"))
        h = QHBoxLayout()
        self.docs = QComboBox()
        h.addWidget(self.docs, 1)
        b = QPushButton("Procurar")
        b.clicked.connect(self._procurar_docs)
        h.addWidget(b)
        v.addLayout(h)
        self._botao(v, "Receber a arquitetura aberta no ArchBIM", self._receber_ao_vivo)
        self._botao(v, "Enviar a tubulação ao documento aberto no ArchBIM", self._enviar_ao_vivo)
        v.addWidget(QLabel("Sem a ponte:"))
        self._botao(v, "Gravar a tubulação para o ArchBIM e abrir o ArchBIM com ela", lambda: self._gravar("ArchBIM", True))
        v.addStretch(1)
        return w

    def _aba_eletricabim(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self._cabecalho("EletricaBIM", v)
        v.addWidget(QLabel("O EletricaBIM lê a tubulação da pasta de troca em <i>Importar/Exportar ▸ Receber</i> e mostra "
                           "os tubos em planta, para os eletrodutos desviarem. A elétrica que ele grava "
                           "(«…-eletrica-…igz») aparece na lista de recebidos, abaixo."))
        self._botao(v, "Gravar a tubulação para o EletricaBIM", lambda: self._gravar("EletricaBIM", False))
        self._botao(v, "Abrir o EletricaBIM", lambda: S.abrir("EletricaBIM"))
        v.addStretch(1)
        return w

    def _aba_estrutcalc(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self._cabecalho("EstrutCALC", v)
        v.addWidget(QLabel("Salve o projeto do EstrutCALC (.ecalc) na pasta de troca: ele aparece nos recebidos e entra "
                           "como pilares, vigas e lajes transparentes. O EstrutCALC recebe a tubulação em IFC "
                           "(<i>Troca de arquivos ▸ Importar IFC</i>)."))
        self._botao(v, "Gravar a tubulação em IFC para o EstrutCALC", lambda: self._gravar("EstrutCALC", False))
        self._botao(v, "Abrir o EstrutCALC", lambda: S.abrir("EstrutCALC"))
        v.addStretch(1)
        return w

    def _aba_clashbim(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self._cabecalho("ClashBIM", v)
        v.addWidget(QLabel("Manda a tubulação em IFC e abre o ClashBIM junto com os IFC da suíte que estão na pasta. "
                           "Salve lá o projeto do ClashBIM (.clashbim) para ler os choques aqui."))
        self._botao(v, "Enviar ao ClashBIM (com os IFC da suíte)", self._clash)
        h = QHBoxLayout()
        self.clashes = QComboBox()
        h.addWidget(self.clashes, 1)
        b = QPushButton("Ler choques")
        b.clicked.connect(lambda: self._tentar(self._ler_choques))
        h.addWidget(b)
        v.addLayout(h)
        self.tab_choques = QTableWidget(0, 5)
        self.tab_choques.setHorizontalHeaderLabels(["Daqui", "Com", "Teste", "Profundidade", "Situação"])
        self.tab_choques.horizontalHeader().setStretchLastSection(True)
        self.tab_choques.setEditTriggers(QTableWidget.NoEditTriggers)
        self.tab_choques.cellDoubleClicked.connect(self._ir_ao_choque)
        v.addWidget(self.tab_choques, 1)
        return w

    # ---------------------------------------------------------- ações
    def _tentar(self, fn):
        try:
            r = fn()
        except S.ErroSuite as e:
            QMessageBox.warning(self, "Suíte BIM", str(e))
            return None
        if isinstance(r, str):
            self.status.setText(r)
            self.s.flash(r, 6000)
        self.atualizar()
        return r

    def _ponte(self, sim):
        ok = ligar_ponte(self.casca.window, sim)
        if sim and not ok:
            QMessageBox.warning(self, "Suíte BIM", "Não consegui ligar a conversa direta.")
        self.status.setText("Conversa direta ligada: o ArchBIM e o EletricaBIM já acham este programa."
                            if ok else "Conversa direta desligada.")

    def _gravar(self, programa, abrir_junto):
        destino = S.gravar_envio(self.s.scene, programa, nome_projeto(self.casca.window), self.pasta)
        if abrir_junto:
            S.abrir(programa, [destino])
        return f"Gravado para o {programa}: {destino.name}"

    def _procurar_docs(self):
        self.docs.clear()
        for d in S.documentos("ArchBIM"):
            self.docs.addItem(d.nome, d)
        self.status.setText("Nenhum ArchBIM aberto com a ponte ligada." if not self.docs.count()
                            else f"{self.docs.count()} documento(s) aberto(s) no ArchBIM.")

    def _doc(self):
        if not self.docs.count():
            self._procurar_docs()
        d = self.docs.currentData()
        if d is None:
            raise S.ErroSuite("Abra o ArchBIM e ligue lá a «Ponte de IA (MCP)» (menu Extensões), depois clique em "
                              "Procurar. Sem a ponte, use a pasta de troca.")
        return d

    def _receber_ao_vivo(self):
        arquivo = S.receber_ao_vivo(self._doc(), self.pasta)
        return trazer(self.casca, arquivo)

    def _enviar_ao_vivo(self):
        d = self._doc()
        S.enviar_ao_vivo(self.s.scene, d, nome_projeto(self.casca.window), self.pasta)
        return f"Tubulação colocada em «{d.nome}» no ArchBIM (lá, Ctrl+Z desfaz)."

    def _clash(self):
        destino = S.gravar_envio(self.s.scene, "ClashBIM", nome_projeto(self.casca.window), self.pasta)
        outros = S.outros_ifc(self.pasta, destino)
        S.abrir("ClashBIM", [destino, *outros])
        return f"ClashBIM aberto com a tubulação e {len(outros)} outro(s) IFC da suíte."

    def _ler_choques(self):
        arq = self.clashes.currentData()
        if arq is None:
            raise S.ErroSuite("Não há projeto do ClashBIM (.clashbim) na pasta de troca.")
        self.choques = S.ler_choques(self.s.scene, self.casca.plug.host, Path(arq))
        t = self.tab_choques
        t.setRowCount(len(self.choques))
        for i, c in enumerate(self.choques):
            for j, txt in enumerate((c.tag, c.outro, c.teste, f"{c.profundidade * 1000:.0f} mm", c.situacao)):
                t.setItem(i, j, QTableWidgetItem(txt))
        return f"{len(self.choques)} choque(s) com a tubulação. Clique duas vezes para selecionar."

    def _ir_ao_choque(self, linha, _col):
        tag = self.choques[linha].tag
        host = self.casca.plug.host
        for g, d in list(host.linhas_da_cena(self.s.scene)) + list(host.equips_da_cena(self.s.scene)):
            if (d or {}).get("tag") == tag:
                self.s.selecionar(g)
                self.s.flash(f"{tag} selecionado: {self.choques[linha].teste}.", 5000)
                return

    def _trazer(self):
        it = self.lista.currentItem()
        if it is None:
            return
        arq = Path(it.data(Qt.UserRole))
        if arq.suffix.lower() == ".clashbim":
            self.abas.setCurrentIndex(ABAS.index("ClashBIM"))
            self.clashes.setCurrentIndex(max(0, self.clashes.findData(str(arq))))
            self._tentar(self._ler_choques)
            return
        self._tentar(lambda: trazer(self.casca, arq))

    def atualizar(self):
        self.lista.clear()
        self.clashes.clear()
        for f in S.recebidos(self.pasta):
            it = QListWidgetItem(f"{f.name}   ({S.origem(f)})")
            it.setData(Qt.UserRole, str(f))
            self.lista.addItem(it)
            if f.suffix.lower() == ".clashbim":
                self.clashes.addItem(f.name, str(f))
