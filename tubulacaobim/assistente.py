# SPDX-License-Identifier: GPL-3.0-or-later
"""Assistente: janela flutuante que conduz o projeto hidrossanitário residencial passo a passo (NBR 5626 e
NBR 8160), do arquivo salvo à emissão, no mesmo jeito do assistente do EletricaBIM.

Cada passo diz de quais depende (antecessores) e quais libera (sucessores) e olha o desenho para saber se já foi
feito. O que não deixa marca no desenho (verificar, conferir a lista) conta como feito quando a pessoa o abre por
aqui ou marca «Já fiz este passo». Liga e desliga em Início ▸ Assistente; a escolha fica guardada."""
from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import QSettings, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QDockWidget, QGridLayout, QLabel, QListWidget, QListWidgetItem,
                               QProgressBar, QPushButton, QVBoxLayout, QWidget)

CHAVE = "assistente/ligado"


@dataclass(frozen=True)
class Passo:
    id: str
    titulo: str
    texto: str
    antes: tuple                  # ids dos antecessores
    botao: str
    acao: object                  # fn(casca)
    feito: object = None          # fn(casca) -> bool; None: só marcando
    aba: str = ""                 # onde o comando fica na faixa


def _linhas(c, *servicos):
    return [l for _g, l in c.plug.host.linhas_da_cena(c.s.scene) if l and l.get("servico") in servicos]


def _equips(c, *tipos):
    return [d for _g, d in c.plug.host.equips_da_cena(c.s.scene) if d and d.get("tipo") in tipos]


def _tem_item(c, servicos, tipos) -> bool:
    return any(it.get("tipo") in tipos or l.get("fim") in tipos
               for l in _linhas(c, *servicos) for it in (l.get("itens") or [])) or \
        any(l.get("fim") in tipos for l in _linhas(c, *servicos))


def _recebido(c) -> bool:
    from .suite import MARCA
    return any(isinstance(getattr(g, "ext", None), dict) and MARCA in g.ext for g in c.s.scene.groups)


_AF = ("AF_PVC", "AF_ROSCA")
_AQ = ("AQ_CPVC", "AGUA_QUENTE", "AQ_COBRE")
_LOUCAS = ("BACIA", "PIA", "LAVATORIO")
_CAIXAS = ("CX_GORDURA", "CX_INSPECAO", "CX_SIFONADA")
_REGISTROS = ("R_REG_GAVETA", "R_REG_PRESSAO", "R_REG_ESFERA")
_ENTRADA = ("R_HIDROMETRO", "R_ADAPT_CAIXA")
_acao = lambda apelido: (lambda c: c.acoes[apelido].trigger())                     # noqa: E731

PASSOS = (
    Passo("arquivo", "Criar e salvar o projeto", "Salve logo no começo: o arquivo .igz guarda linhas, louças e pranchas, "
          "e as trocas com a suíte usam o nome dele.", (), "Salvar projeto", _acao("SALVAR"),
          lambda c: getattr(c.window, "_current_path", None) is not None, "Início"),
    Passo("base", "Trazer a arquitetura", "Receba o modelo aberto no ArchBIM (ou o .igz da pasta de troca) ou importe a "
          "planta em DWG/DXF. As paredes e lajes são a referência para passar a tubulação.", ("arquivo",),
          "Abrir a central da suíte", lambda c: c.suite_archbim(),
          lambda c: _recebido(c) or any(g.name.lower().startswith(("dxf", "dwg")) for g in c.s.scene.groups),
          "Integração"),
    Passo("estrutura", "Conferir a estrutura", "Com o projeto do EstrutCALC, traga pilares, vigas e lajes: a tubulação "
          "desvia dos pilares e as passagens por vigas ficam visíveis. Sem estrutura calculada, marque como feito.",
          ("base",), "Trazer do EstrutCALC", lambda c: c.suite_estrut(), None, "Integração"),
    Passo("entrada", "Entrada de água e reservatório", "Hidrômetro no ramal predial (Inserir peça ▸ Registros e "
          "válvulas) e o adaptador de caixa d'água na saída do reservatório, que alimenta as colunas (NBR 5626).",
          ("base",), "Inserir peça", _acao("PECA"), lambda c: _tem_item(c, _AF, _ENTRADA), "Peças e louças"),
    Passo("loucas", "Posicionar louças e metais", "Bacia sanitária, pia de cozinha e lavatórios no piso, encostados na "
          "parede (R gira 90°). Os bocais de PVC dizem onde chegam a água e o esgoto.", ("base",), "Louças e metais",
          _acao("EQUIP"), lambda c: bool(_equips(c, *_LOUCAS)), "Peças e louças"),
    Passo("caixas", "Posicionar caixas de esgoto", "Caixa sifonada no banheiro, caixa de gordura na saída da cozinha e "
          "caixas de inspeção nas mudanças de direção do coletor (NBR 8160).", ("loucas",), "Caixa de inspeção",
          _acao("CI"), lambda c: bool(_equips(c, *_CAIXAS)), "Esgoto"),
    Passo("af", "Traçar a água fria", "Do reservatório às colunas e aos ramais, em PVC soldável marrom (ou roscável "
          "branco). Comece no bocal da louça para o diâmetro acompanhar.", ("entrada", "loucas"), "Traçar água fria",
          _acao("AF"), lambda c: bool(_linhas(c, *_AF)), "Água"),
    Passo("registros", "Registros e conexões", "Registro de gaveta em cada ramal de banheiro e cozinha, registro de "
          "pressão no chuveiro; uniões onde for preciso desmontar.", ("af",), "Inserir peça", _acao("PECA"),
          lambda c: _tem_item(c, _AF + _AQ, _REGISTROS), "Peças e louças"),
    Passo("aq", "Traçar a água quente", "Do aquecedor aos pontos de consumo em CPVC, PP-R ou cobre. Sem água quente no "
          "projeto, marque como feito.", ("af",), "Traçar água quente (CPVC)", _acao("AQ"),
          lambda c: bool(_linhas(c, *_AQ)), "Água"),
    Passo("esgoto", "Traçar o esgoto", "Ramais de descarga e de esgoto até as caixas e o subcoletor, com declive "
          "(2 % até DN 75, 1 % acima). A bacia sai em DN 100.", ("loucas", "caixas"), "Traçar esgoto",
          _acao("ESG"), lambda c: bool(_linhas(c, "ESG_PVC")), "Esgoto"),
    Passo("ventilacao", "Traçar a ventilação", "Coluna de ventilação DN 50 ou 75 a partir do ramal da bacia, subindo "
          "acima do telhado com o terminal de ventilação.", ("esgoto",), "Traçar ventilação", _acao("VENT"),
          lambda c: bool(_linhas(c, "VENTILACAO")), "Esgoto"),
    Passo("verificar", "Verificar o desenho", "Confere pontas soltas, declives, diâmetros e peças. Clique duas vezes num "
          "aviso para ir até ele.", ("af", "esgoto"), "Verificar", _acao("VERIFICAR"), None, "Calcular"),
    Passo("compatibilizar", "Compatibilizar com a suíte", "Mande os IFC ao ClashBIM, leia os choques com a arquitetura, "
          "a estrutura e a elétrica e corrija o traçado.", ("verificar",), "Abrir ClashBIM", lambda c: c.suite_clash(),
          None, "Integração"),
    Passo("materiais", "Levantar materiais", "Tubos por diâmetro e conexões com o nome comercial (joelhos, tês, "
          "junções, buchas, registros).", ("verificar",), "Lista de materiais", _acao("LM"), None, "Calcular"),
    Passo("isometricos", "Gerar os isométricos", "Selecione a linha e gere a folha do isométrico de água fria, quente ou "
          "esgoto.", ("verificar",), "Isométrico", _acao("ISOMETRICO"),
          lambda c: len(getattr(c.s.scene, "compositions", []) or []) > 0, "Documentos"),
    Passo("pranchas", "Montar as pranchas", "Formato, vistas e carimbo.", ("isometricos",), "Gerar pranchas",
          _acao("PRANCHA"), None, "Documentos"),
    Passo("emitir", "Emitir e devolver à suíte", "Exporte as pranchas em PDF e mande a tubulação ao ArchBIM e ao "
          "EletricaBIM. A conferência e a responsabilidade técnica são do profissional.",
          ("pranchas", "materiais", "compatibilizar"), "Abrir a central da suíte", lambda c: c.suite(), None,
          "Integração"),
)
POR_ID = {x.id: x for x in PASSOS}


def depois_de(ident: str) -> list:
    """Os sucessores diretos."""
    return [x.id for x in PASSOS if ident in x.antes]


def ordem_valida() -> bool:
    """Todo antecessor existe e vem antes na lista."""
    vistos = set()
    for x in PASSOS:
        if not set(x.antes) <= vistos:
            return False
        vistos.add(x.id)
    return True


class PainelAssistente(QWidget):
    def __init__(self, casca):
        super().__init__()
        self.casca = casca
        self.marcados: dict = {}               # id -> True, dos passos que o desenho não mostra; vale nesta sessão
        self._cena = None
        self.feitos: set = set()
        self.atual = PASSOS[0].id
        v = QVBoxLayout(self)
        self.aviso = QLabel(wordWrap=True)
        self.aviso.setStyleSheet("background:#fdf3d7;padding:4px")
        v.addWidget(self.aviso)
        self.progresso = QProgressBar(maximum=len(PASSOS), format="%v de %m passos")
        v.addWidget(self.progresso)
        self.lista = QListWidget()
        self.lista.setAccessibleName("Passos do projeto")
        for k, x in enumerate(PASSOS, 1):
            self.lista.addItem(QListWidgetItem(f"{k}. {x.titulo}"))
        self.lista.currentRowChanged.connect(lambda k: k >= 0 and self.ir_para(PASSOS[k].id))
        v.addWidget(self.lista, 1)
        self.titulo, self.texto, self.antes, self.depois, self.onde = (QLabel(wordWrap=True) for _ in range(5))
        self.titulo.setStyleSheet("font-weight:600;font-size:14px")
        for r in (self.antes, self.depois):
            r.setTextFormat(Qt.RichText)
            r.linkActivated.connect(self.ir_para)
        for r in (self.titulo, self.texto, self.antes, self.depois, self.onde):
            v.addWidget(r)
        self.marca = QCheckBox("Já fiz este passo")
        self.marca.clicked.connect(self._marcar)
        v.addWidget(self.marca)
        botoes = QGridLayout()
        self.fazer = QPushButton()
        self.fazer.setStyleSheet("QPushButton{background:#1f3a68;color:white;padding:6px;font-weight:600}"
                                 "QPushButton:hover{background:#2c5190}")
        self.fazer.clicked.connect(self.executar)
        self.voltar, self.seguir = QPushButton("Anterior"), QPushButton("Próximo")
        self.voltar.clicked.connect(lambda: self._andar(-1))
        self.seguir.clicked.connect(lambda: self._andar(1))
        botoes.addWidget(self.fazer, 0, 0, 1, 2)
        botoes.addWidget(self.voltar, 1, 0)
        botoes.addWidget(self.seguir, 1, 1)
        v.addLayout(botoes)
        self._relogio = QTimer(self, interval=1500)          # o desenho muda por muitas ferramentas: olha de tempos em tempos
        self._relogio.timeout.connect(self._se_mudou)
        self._versao = None

    def showEvent(self, ev):
        super().showEvent(ev)
        self._relogio.start()
        self.atualizar()

    def hideEvent(self, ev):
        super().hideEvent(ev)
        self._relogio.stop()

    def _se_mudou(self):
        cena = self.casca.s.scene
        marca = (id(cena), getattr(cena, "version", None), getattr(self.casca.window, "_current_path", None))
        if marca != self._versao:
            self._versao = marca
            self.atualizar()

    def proximo_a_fazer(self) -> str:
        """O primeiro pendente com os antecessores feitos."""
        return next((x.id for x in PASSOS if x.id not in self.feitos and set(x.antes) <= self.feitos), PASSOS[-1].id)

    def atualizar(self):
        c = self.casca
        nova = self._cena is not c.s.scene
        if nova:
            self._cena, self.marcados = c.s.scene, {}
        era_feito = self.atual in self.feitos
        feitos = set()
        for x in PASSOS:
            try:
                ok = x.feito(c) if x.feito else x.id in self.marcados
            except Exception:                 # um desenho a meio caminho não pode derrubar o assistente
                ok = False
            if ok or x.id in self.marcados:
                feitos.add(x.id)
        self.feitos = feitos
        if nova or (not era_feito and self.atual in self.feitos):       # terminou este: segue sozinho
            self.atual = self.proximo_a_fazer()
        self._mostrar()

    def ir_para(self, ident: str):
        self.atual = ident
        self._mostrar()

    def _andar(self, passo: int):
        k = [x.id for x in PASSOS].index(self.atual) + passo
        self.ir_para(PASSOS[min(max(k, 0), len(PASSOS) - 1)].id)

    def _marcar(self, sim: bool):
        self.marcados.pop(self.atual, None)
        if sim:
            self.marcados[self.atual] = True
        self.atualizar()

    def executar(self):
        self.fazer_passo(self.atual)

    def fazer_passo(self, ident: str):
        x = POR_ID[ident]
        if self.casca.modo != "residencial" and x.aba in ("Água", "Esgoto", "Peças e louças"):
            self.casca.trocar_modalidade("residencial")
        x.acao(self.casca)
        if x.feito is None:
            self.marcados[x.id] = True
        QTimer.singleShot(300, self.atualizar)

    def _ligados(self, ids) -> str:
        return "; ".join(f"<a href='{i}'>{POR_ID[i].titulo}</a>" + (" ✓" if i in self.feitos else " (falta)") for i in ids)

    def _mostrar(self):
        x, proximo = POR_ID[self.atual], self.proximo_a_fazer()
        self.aviso.setVisible(self.casca.modo != "residencial")
        self.aviso.setText("O roteiro é do projeto residencial. Os botões de água e esgoto trocam a modalidade.")
        self.progresso.setValue(len(self.feitos))
        for k, y in enumerate(PASSOS):
            sinal = "✓" if y.id in self.feitos else "▶" if y.id == proximo else "•"
            item = self.lista.item(k)
            item.setText(f"{sinal}  {k + 1}. {y.titulo}")
            item.setForeground(Qt.darkGreen if y.id in self.feitos else
                               self.palette().text() if set(y.antes) <= self.feitos else Qt.gray)
        k = PASSOS.index(x)
        self.lista.blockSignals(True)
        self.lista.setCurrentRow(k)
        self.lista.blockSignals(False)
        self.titulo.setText(f"{k + 1}. {x.titulo}")
        self.texto.setText(x.texto)
        self.antes.setText("<b>Antes deste:</b> " + (self._ligados(x.antes) or "nada, é o primeiro"))
        self.depois.setText("<b>Depois deste:</b> " + (self._ligados(depois_de(x.id)) or "nada, é o último"))
        self.onde.setText(f"Na faixa: aba {x.aba}" if x.aba else "")
        self.fazer.setText(x.botao)
        self.marca.setVisible(x.feito is None or x.id in ("estrutura", "aq"))
        self.marca.setChecked(x.id in self.marcados)
        self.voltar.setEnabled(k > 0)
        self.seguir.setEnabled(k < len(PASSOS) - 1)


def ligado() -> bool:
    return str(QSettings().value(CHAVE, "1")) == "1"


class _Janela(QDockWidget):
    def closeEvent(self, ev):          # fechar no X desliga de vez, como o botão da faixa
        QSettings().setValue(CHAVE, "0")
        super().closeEvent(ev)


def montar(casca) -> QDockWidget:
    """A janela flutuante (pode ser encaixada ao lado), escondida até ser ligada."""
    d = _Janela("Assistente do projeto hidráulico", casca.window)
    d.setObjectName("tb_assistente")
    d.setWidget(PainelAssistente(casca))
    casca.window.addDockWidget(Qt.RightDockWidgetArea, d)
    d.setFloating(True)
    tela = casca.window.screen().availableGeometry()
    d.resize(380, min(720, tela.height() - 80))
    d.move(tela.right() - 420, tela.top() + 160)
    d.hide()
    d.visibilityChanged.connect(lambda _v: _sincronizar(casca))
    return d


def _sincronizar(casca):
    a = casca.acoes.get("ASSISTENTE")
    if a is not None:
        a.setChecked(casca.dock_assistente.isVisible())


def alternar(casca, ligar: bool | None = None):
    d = casca.dock_assistente
    ligar = (not d.isVisible()) if ligar is None else ligar
    QSettings().setValue(CHAVE, "1" if ligar else "0")
    d.setVisible(ligar)
    if ligar:
        d.raise_()
    _sincronizar(casca)
