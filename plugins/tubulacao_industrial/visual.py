# SPDX-License-Identifier: GPL-3.0-or-later
"""Aba visual: galeria de componentes (miniaturas 3D reais), vista giratória, medidas e inserção."""
from __future__ import annotations

import copy
import math

from PySide6.QtCore import QPointF, QRectF, QSize, Qt
from PySide6.QtGui import QBrush, QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap, QPolygonF
from PySide6.QtWidgets import (
    QComboBox, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
    QToolButton, QVBoxLayout, QWidget,
)

from . import host
from . import modelo as M
from . import residencial as RES
from . import tabelas as T
from .estilo import calc, ed

# (id, nome, grupo, descrição)
COMPONENTES = [
    ("PIPE", "Tubo reto", "Tubos e conexões", "Trecho reto de tubo no diâmetro e série escolhidos."),
    ("CURVA90LR", "Curva 90°\nlonga 1,5D", "Tubos e conexões",
     "Curva de raio longo (ASME B16.9). É a padrão em aço; reduz a perda de carga."),
    ("CURVA90SR", "Curva 90°\ncurta 1,0D", "Tubos e conexões",
     "Curva de raio curto: ocupa menos espaço, perde mais carga."),
    ("CURVA45", "Curva 45°", "Tubos e conexões",
     "Mudança de direção de 45°. As curvas do traçado saem sozinhas, com o ângulo que você desenhar."),
    ("TEE", "Tê reto", "Tubos e conexões", "Derivação com a mesma bitola do tronco (B16.9: C = M)."),
    ("TEEREDUCAO", "Tê de\nredução", "Tubos e conexões", "Derivação com bitola menor que a do tronco."),
    ("REDCONC", "Redução\nconcêntrica", "Tubos e conexões", "Troca de bitola mantendo o mesmo eixo."),
    ("REDEXC", "Redução\nexcêntrica", "Tubos e conexões", "Troca de bitola com a geratriz alinhada (evita bolsas de ar)."),
    ("CAP", "Tampão (cap)", "Tubos e conexões", "Fecha a ponta da linha."),
    ("FLANGE", "Flange de\npescoço", "Flanges e juntas", "Flange WN com furação conforme a classe/PN escolhida."),
    ("JOINT", "Junta flangeada", "Flanges e juntas", "Par de flanges + junta + conjunto de parafusos e porcas."),
    ("GATE", "Válvula\ngaveta", "Válvulas", "Bloqueio. Comprimento face a face conforme ASME B16.10."),
    ("GLOBE", "Válvula\nglobo", "Válvulas", "Regulagem e bloqueio com maior perda de carga."),
    ("BALL", "Válvula\nesfera", "Válvulas", "Bloqueio rápido (¼ de volta)."),
    ("CHECK", "Válvula de\nretenção", "Válvulas", "Impede o retorno do fluido."),
    ("BUTTERFLY", "Válvula\nborboleta", "Válvulas", "Bloqueio compacto entre flanges."),
    ("STRAINER", "Filtro Y", "Acessórios em linha", "Retém sujeira; a cesta fica para baixo. Tem seta de fluxo."),
    ("EXPJOINT", "Junta de\nexpansão", "Acessórios em linha", "Fole que absorve dilatação térmica (comprimento aprox.)."),
    ("FLOWMETER", "Medidor\nde vazão", "Acessórios em linha", "Medidor em linha com cabeçote transmissor (comprimento aprox.)."),
    ("SUP_SHOE", "Apoio\n(sapata)", "Suportes", "Apoio deslizante sob o tubo, com base até o piso."),
    ("SUP_GUIDE", "Guia", "Suportes", "Apoio que permite só o movimento axial."),
    ("SUP_ANCHOR", "Ancoragem\n(ponto fixo)", "Suportes", "Trava o tubo nas três direções."),
    ("SUP_HANGER", "Pendural\n(tirante)", "Suportes", "Tirante fixado no teto/estrutura acima do tubo."),
    ("SUP_CLAMP", "Abraçadeira\nlateral", "Suportes", "Abraçadeira com braço, para tubos verticais ou junto à parede."),
    ("INS_MAG", "Medidor\neletromagnético", "Instrumentos — vazão", "FT: mede a vazão de líquidos condutivos (lei de Faraday)."),
    ("INS_CORIOLIS", "Medidor\nCoriolis", "Instrumentos — vazão", "FT: vazão mássica e densidade (tubos vibrantes)."),
    ("INS_TURBINE", "Medidor\nturbina", "Instrumentos — vazão", "FT: rotor de turbina; líquidos limpos."),
    ("INS_VORTEX", "Medidor\nvortex", "Instrumentos — vazão", "FT: vórtices de Kármán; vapor, gases e líquidos."),
    ("INS_VENTURI", "Tubo\nVenturi", "Instrumentos — vazão", "FE: pressão diferencial na garganta; grandes diâmetros."),
    ("INS_ORIFICE", "Placa de\norifício + FT", "Instrumentos — vazão", "FE/FT: placa de orifício entre flanges com transmissor diferencial."),
    ("INS_ROTAMETER", "Rotâmetro", "Instrumentos — vazão", "FI: área variável; instalação vertical, fluxo ascendente."),
    ("INS_SIGHT", "Visor\nde fluxo", "Instrumentos — vazão", "FG: janela de vidro para ver o escoamento."),
    ("INS_PI", "Manômetro", "Instrumentos — pressão", "PI: indicador local de pressão (Bourdon) com válvula de bloqueio."),
    ("INS_PT", "Transmissor\nde pressão", "Instrumentos — pressão", "PT: sinal 4–20 mA HART com válvula de bloqueio."),
    ("INS_PDT", "Transmissor\ndiferencial", "Instrumentos — pressão", "PDT: duas tomadas e manifold de 3 vias."),
    ("INS_PSH", "Pressostato", "Instrumentos — pressão", "PSH: contato elétrico de alarme/intertravamento."),
    ("INS_TI", "Termômetro\nbimetálico", "Instrumentos — temperatura", "TI: indicação local com termopoço."),
    ("INS_TT", "Transmissor de\ntemperatura", "Instrumentos — temperatura", "TT: Pt100/termopar em termopoço com transmissor."),
    ("INS_AT", "Analisador\npH/condutiv.", "Instrumentos — análise", "AT: eletrodo de inserção com transmissor."),
]
_DADOS = {c[0]: c for c in COMPONENTES}
_DADOS.update({c[0]: c for c in RES.COMPONENTES})        # peças residenciais (a aba mostra conforme a modalidade)


FIXAR_ITENS = [("Automático (a construção mais próxima)", "auto"),
               ("Piso / construção abaixo (apoio, guia, ancoragem)", "piso"),
               ("Nível 0 (z = 0)", "nivel0"),
               ("Laje ou viga acima (pendural, abraçadeira)", "laje"),
               ("Parede ou pilar ao lado (pendural, abraçadeira)", "parede"),
               ("Altura manual", "manual")]


# ------------------------------------------------------------------ linha de demonstração
def _outra_linha(l, delta):
    return M.outra_linha(l, delta)


def linha_demo(base, comp):
    """dict de linha mínimo que mostra o componente (ou None se não se aplica)."""
    l = copy.deepcopy(base)
    M.preencher(l)
    l.update(inicio="LIVRE", fim="LIVRE", itens=[], ramais=[], anexo_M=0.0, parafusos=True, oco=True)
    d = M.dim(l)
    od = d["od"]
    pf = M.flangeavel(l)
    if comp == "PIPE":
        L = max(4 * od, 250.0)
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
    elif comp in ("CURVA90LR", "CURVA90SR", "CURVA45", "JOELHO90", "JOELHO45"):
        if comp == "CURVA90LR":
            l["raio"] = 1.5
        elif comp == "CURVA90SR":
            l["raio"] = 1.0
        elif comp.startswith("JOELHO"):
            l["raio"] = 0.0
        ang = math.radians(45 if comp.endswith("45") else 90)
        leg = M.tangente(l, d, ang) + max(1.6 * od, 80.0)
        l["pontos"] = [[0, 0, 0], [leg, 0, 0], [leg + leg * math.cos(ang), leg * math.sin(ang), 0]]
    elif comp in ("TEE", "TEEREDUCAO"):
        C = M.tee_c(l, d)
        L = 2 * C + 2.4 * od
        br = l["dn"] if comp == "TEE" else _outra_linha(l, -2)
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["ramais"] = [dict(seg=0, pos=L / 2, dn=br, dir=[0, 1, 0], tag="")]
    elif comp in ("REDCONC", "REDEXC"):
        para = _outra_linha(l, -2)
        if para == l["dn"]:
            return None
        d2 = M.dim(l, para)
        h = M.red_h(l, d, d2)
        L = h + 4 * od
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["itens"] = [dict(tipo="REDUCER", seg=0, pos=L / 2, para=para, exc=(comp == "REDEXC"))]
    elif comp == "CAP":
        L = M.cap_len(l, d) + 3 * od
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["fim"] = "TAMPAO"
    elif comp == "FLANGE":
        if not pf:
            return None
        fi = M.flange_info(l, d)
        L = fi["y"] + 2.5 * od
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["fim"] = "FLANGE"
    elif comp == "JOINT":
        if not pf:
            return None
        fi = M.flange_info(l, d)
        L = 2 * fi["y"] + M.GASKET + 3 * od
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["itens"] = [dict(tipo="JOINT", seg=0, pos=L / 2, fim="FL")]
    elif comp in T.TERMINAIS:
        L = RES.comprimento_terminal(comp, od) + 3 * od + 60.0
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["fim"] = comp
    elif comp in T.VALVULAS:
        fl = pf
        ftf = T.valvula_ftf(comp, l["flange"], d["nps"], d["dn"], od, fl)
        extra = 0.0
        if fl:
            fi = M.flange_info(l, d)
            extra = 2 * fi["y"] + 2 * M.GASKET
        L = ftf + extra + 3 * od
        l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["itens"] = [dict(tipo=comp, seg=0, pos=L / 2, fim="FL" if fl else "BW")]
    elif comp.startswith("INS_") and comp[4:] in T.INSTR_LINHA:
        ins = comp[4:]
        fl = pf
        ftf = T.valvula_ftf(ins, l["flange"], d["nps"], d["dn"], od, fl)
        extra = 0.0
        if fl:
            fi = M.flange_info(l, d)
            extra = 2 * fi["y"] + 2 * M.GASKET
        L = ftf + extra + 3 * od
        if ins == "ROTAMETER":
            l["pontos"] = [[0, 0, 0], [0, 0, L]]
        else:
            l["pontos"] = [[0, 0, 0], [L, 0, 0]]
        l["itens"] = [dict(tipo=ins, seg=0, pos=L / 2, fim="FL" if fl else "BW")]
    elif comp.startswith("INS_"):
        L = max(6 * od, 600.0)
        l["pontos"] = [[0, 0, 700], [L, 0, 700]]
        l["itens"] = [dict(tipo="INSTR", ins=comp[4:], seg=0, pos=L / 2, giro=0.0)]
    elif comp.startswith("SUP_"):
        L = max(5 * od, 400.0)
        l["pontos"] = [[0, 0, 600], [L, 0, 600]]
        l["itens"] = [dict(tipo="SUPPORT", seg=0, pos=L / 2, sup=comp[4:], giro=0.0, alt=450.0)]
    else:
        return None
    return l


# ------------------------------------------------------------------ renderização
class Cena:
    def __init__(self, malha):
        self.faces = []
        for pts, buracos, cor in malha.f:
            n = _normal(pts)
            if n is None:
                continue
            self.faces.append((pts, buracos, cor, n))
        xs = [p for f in self.faces for p in f[0]]
        if xs:
            self.c = tuple((min(p[k] for p in xs) + max(p[k] for p in xs)) / 2 for k in range(3))
            self.raio = max(math.sqrt(sum((p[k] - self.c[k]) ** 2 for k in range(3))) for p in xs) * 1.08
        else:
            self.c, self.raio = (0, 0, 0), 1.0


def _normal(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    m = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / m, ny / m, nz / m) if m > 1e-9 else None


def desenhar(p, rect, cena, az, el, fundo=None):
    """Projeta e pinta (algoritmo do pintor + remoção de faces de trás)."""
    if not cena.faces:
        return
    ca, sa, ce, se = math.cos(az), math.sin(az), math.cos(el), math.sin(el)
    cx, cy, cz = cena.c

    def tr(x, y, z):
        x, y, z = x - cx, y - cy, z - cz
        xr = x * ca - y * sa
        yr = x * sa + y * ca
        return xr, -(yr * se + z * ce), yr * ce - z * se      # direita, baixo, profundidade

    esc = min(rect.width(), rect.height()) / (2 * cena.raio)
    ox, oy = rect.center().x(), rect.center().y()
    if fundo is not None:
        p.fillRect(rect, fundo)
    p.setRenderHint(QPainter.Antialiasing, True)
    lista = []
    for pts, buracos, cor, n in cena.faces:
        nxr = n[0] * ca - n[1] * sa
        nyr = n[0] * sa + n[1] * ca
        nd = nyr * ce - n[2] * se                 # componente na direção de visão
        if nd >= 0:
            continue
        nr = nxr
        nu = nyr * se + n[2] * ce
        luz = 0.38 + 0.62 * max(0.0, -0.42 * nr + 0.55 * nu + 0.72 * (-nd))
        proj = [tr(*q) for q in pts]
        prof = sum(q[2] for q in proj) / len(proj)
        lista.append((prof, proj, buracos, cor, luz))
    lista.sort(key=lambda t: -t[0])
    for prof, proj, buracos, cor, luz in lista:
        k = min(1.0, luz)
        c = QColor.fromRgbF(min(1, cor[0] * k * 1.05), min(1, cor[1] * k * 1.05), min(1, cor[2] * k * 1.05))
        pol = QPolygonF([QPointF(ox + q[0] * esc, oy + q[1] * esc) for q in proj])
        p.setBrush(QBrush(c))
        p.setPen(QPen(c.darker(135), 0.6))
        if buracos:
            path = QPainterPath()
            path.setFillRule(Qt.OddEvenFill)
            path.addPolygon(pol)
            for h in buracos:
                path.addPolygon(QPolygonF([QPointF(ox + q2[0] * esc, oy + q2[1] * esc)
                                           for q2 in (tr(*q) for q in h)]))
            path.closeSubpath()
            p.drawPath(path)
        else:
            p.drawPolygon(pol)


AZ0, EL0 = math.radians(-32), math.radians(28)


def miniatura(cena, tam):
    pm = QPixmap(tam, tam)
    pm.fill(QColor(0, 0, 0, 0))
    p = QPainter(pm)
    desenhar(p, QRectF(0, 0, tam, tam), cena, AZ0, EL0)
    p.end()
    return pm


class VistaComponente(QWidget):
    """Vista 3D do componente; arraste com o mouse para girar."""

    def __init__(self):
        super().__init__()
        self.cena = None
        self.az, self.el = AZ0, EL0
        self._ult = None
        self.setMinimumHeight(300)
        self.setCursor(Qt.OpenHandCursor)
        self.setToolTip("Arraste para girar; duplo-clique restaura a vista")

    def definir(self, cena):
        self.cena = cena
        self.az, self.el = AZ0, EL0
        self.update()

    def mousePressEvent(self, e):
        self._ult = e.position()
        self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        if self._ult is None:
            return
        d = e.position() - self._ult
        self._ult = e.position()
        self.az -= d.x() * 0.012
        self.el = max(-1.45, min(1.45, self.el + d.y() * 0.012))
        self.update()

    def mouseReleaseEvent(self, e):
        self._ult = None
        self.setCursor(Qt.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.az, self.el = AZ0, EL0
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        p.setPen(QPen(QColor(128, 128, 128, 120), 1, Qt.DashLine))
        p.setBrush(QColor(128, 128, 128, 30))
        p.drawRoundedRect(r, 6, 6)
        if self.cena is None:
            p.setPen(self.palette().text().color())
            p.drawText(r, Qt.AlignCenter, "Escolha um componente")
        else:
            desenhar(p, r.adjusted(6, 6, -6, -6), self.cena, self.az, self.el)
        p.end()


# ------------------------------------------------------------------ medidas
def medidas(l, comp):
    d = M.dim(l)
    sp = T.ESPECS[l["spec"]]
    kg = T.kg_por_m(l["spec"], d["row"], d["serie"])
    out = []
    if comp == "PIPE":
        out = [("Diâmetro externo", "%.1f mm" % d["od"]), ("Espessura", "%.2f mm" % d["wt"]),
               ("Diâmetro interno", "%.1f mm" % d["id"]), ("Massa (vazio)", "%.2f kg/m" % kg)]
        pn = T.pressao_serie(l["spec"], d["serie"])
        if pn:
            out.append(("Pressão (tabela)", "PN %g bar" % pn))
    elif comp in ("CURVA90LR", "CURVA90SR", "CURVA45", "JOELHO90", "JOELHO45"):
        ll = dict(l, raio=1.5 if comp == "CURVA90LR" else 1.0 if comp == "CURVA90SR" else
                  0.0 if comp.startswith("JOELHO") else (l.get("raio") or 0.0))
        R = M.raio_curva(ll, d)
        ang = math.radians(45 if comp.endswith("45") else 90)
        out = [("Raio de curvatura", "%.1f mm" % R), ("Centro a ponta", "%.1f mm" % (R * math.tan(ang / 2))),
               ("Diâmetro externo", "%.1f mm" % d["od"]), ("Espessura", "%.2f mm" % d["wt"])]
    elif comp in ("TEE", "TEEREDUCAO"):
        C = M.tee_c(l, d)
        br = d if comp == "TEE" else M.dim(l, _outra_linha(l, -2))
        out = [("Centro a ponta (C = M)", "%.0f mm" % C), ("Tronco (DE)", "%.1f mm" % d["od"]),
               ("Derivação (DE)", "%.1f mm" % br["od"])]
    elif comp in ("REDCONC", "REDEXC"):
        d2 = M.dim(l, _outra_linha(l, -2))
        out = [("Comprimento H", "%.0f mm" % M.red_h(l, d, d2)), ("DE grande", "%.1f mm" % d["od"]),
               ("DE pequeno", "%.1f mm" % d2["od"])]
    elif comp == "CAP":
        out = [("Comprimento E", "%.0f mm" % M.cap_len(l, d)), ("Diâmetro externo", "%.1f mm" % d["od"])]
    elif comp in RES.PECAS or comp in T.TERMINAIS:
        f = T.valvula_ftf(comp, l["flange"], d["nps"], d["dn"], d["od"], False)
        out = [("Comprimento (aprox.)", "%.0f mm" % f), ("Para tubo", T.rotulo_dn(l["spec"], T.linha(l["spec"], l["dn"]))),
               ("Bolsa (aprox.)", "%.0f mm" % RES.bolsa(d["od"])), ("Ligação", sp["ligacao"])]
        if comp in T.TERMINAIS:
            out.append(("Onde vai", "Na ponta final da linha"))
    elif comp.startswith("INS_"):
        i = T.INSTRUMENTOS[comp[4:]]
        out = [("Tag ISA 5.1", i["isa"]), ("Grandeza", i["grupo"]), ("Montagem", "Em linha (corta o tubo)"
               if i["montagem"] == "linha" else "Tomada (boss/niple, não corta o tubo)"),
               ("Princípio", i["principio"]), ("Faixa típica", i["faixa"]), ("Exatidão típica", i["exatidao"]),
               ("Aplicação", i["aplicacao"]), ("Restrição", i["restricao"]), ("Trecho reto", i["reto"]),
               ("Norma", i["norma"])]
        if i["montagem"] == "linha":
            f = T.valvula_ftf(comp[4:], l["flange"], d["nps"], d["dn"], d["od"], bool(M.flange_info(l, d)))
            out.insert(4, ("Face a face (aprox.)", "%.0f mm" % f))
    elif comp.startswith("SUP_"):
        out = [("Vão máximo de referência", "%.2f m" % (M.vao_maximo(l, d) / 1000.0)),
               ("Para tubo", "DE %.1f mm" % d["od"])]
    elif comp in ("FLANGE", "JOINT") or comp in T.VALVULAS:
        fi = M.flange_info(l, d)
        if fi:
            out = [("Classe / PN", l["flange"]), ("DE do flange", "%.1f mm" % fi["od"]),
                   ("Espessura", "%.1f mm" % fi["t"]), ("Círculo de furos", "%.1f mm" % fi["bc"]),
                   ("Parafusos", "%d × %s" % (fi["nb"], fi["parafuso"])), ("Comprimento total WN", "%.0f mm" % fi["y"]),
                   ("Pressão a 38 °C", "%g bar" % fi["bar"])]
        if comp in T.VALVULAS:
            f = T.valvula_ftf(comp, l["flange"], d["nps"], d["dn"], d["od"], bool(fi))
            out.insert(0, ("Face a face", "%.0f mm" % f))
        if comp == "JOINT":
            out.insert(0, ("Junta", "%g mm" % M.GASKET))
    return out


# ------------------------------------------------------------------ aba
ESTILO_CARTA = """
QToolButton { border: 2px solid rgba(128,128,128,0.35); border-radius: 8px; padding: 4px; }
QToolButton:hover { border-color: #E8C79A; }
QToolButton:checked { border: 2px solid #C98A4B; background: rgba(183,119,61,0.16); }
QToolButton:disabled { color: rgba(128,128,128,0.7); }
"""


class AbaVisual(QWidget):
    def __init__(self, painel):
        super().__init__()
        self.p = painel
        self.setStyleSheet(ESTILO_CARTA)
        self._cache = {}
        self._chave = None
        self.sel = None
        self.cartas = {}
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(0, 0, 0, 0)
        self.l_ctx = calc("")
        self.l_ctx.setWordWrap(True)
        raiz.addWidget(self.l_ctx)
        self.grade = QVBoxLayout()
        self.grade.setContentsMargins(2, 2, 2, 2)
        self._montar_grade()
        raiz.addLayout(self.grade)
        self._resto(raiz)

    def _montar_grade(self):
        """Cartas da modalidade atual (residencial ou industrial), agrupadas como no catálogo."""
        def limpar(lay):
            while lay.count():
                it = lay.takeAt(0)
                if it.widget() is not None:
                    it.widget().deleteLater()
                elif it.layout() is not None:
                    limpar(it.layout())
        limpar(self.grade)
        self.cartas = {}
        grupo_atual = None
        g = None
        for cid in RES.componentes_visuais(COMPONENTES):
            if cid not in _DADOS:
                continue
            _cid, nome, grp, _desc = _DADOS[cid]
            if grp != grupo_atual:
                grupo_atual = grp
                self.grade.addWidget(QLabel("<b>%s</b>" % grp))
                g = QGridLayout()
                self.grade.addLayout(g)
                n = 0
            b = QToolButton()
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setToolButtonStyle(Qt.ToolButtonTextUnderIcon)
            b.setIconSize(QSize(96, 96))
            b.setText(nome)
            b.setFixedSize(118, 140)
            b.setToolTip(_desc)
            b.clicked.connect(lambda _c=False, c=cid: self.escolher(c))
            g.addWidget(b, n // 3, n % 3)
            self.cartas[cid] = b
            n += 1

    def aplicar_modo(self):
        self.sel = None
        self._chave = None
        self._montar_grade()
        if hasattr(self, "vista"):
            self.vista.definir(None)
            self._limpa_acoes()
            self.l_nome.setText("")
            self.l_med.setText("")

    def _resto(self, raiz):
        self.vista = VistaComponente()
        raiz.addWidget(self.vista, 2)
        self.l_nome = QLabel("")
        self.l_nome.setWordWrap(True)
        raiz.addWidget(self.l_nome)
        self.l_med = QLabel("")
        self.l_med.setWordWrap(True)
        self.l_med.setTextFormat(Qt.RichText)
        raiz.addWidget(self.l_med)
        self.acoes = QVBoxLayout()
        raiz.addLayout(self.acoes)

    # ---------------------------------------------------------- dados da linha atual
    def linha_base(self):
        base = host.dados(self.p.grupo) if self.p.grupo is not None else copy.deepcopy(self.p.s.tpl)
        try:
            return self.p.editor.ler(base)
        except Exception:
            return base

    def refresh(self):
        """Reconstrói as miniaturas se o material/diâmetro/série/flange mudou."""
        l = self.linha_base()
        chave = (l["spec"], l["dn"], l["serie"], l["flange"], l.get("raio"))
        if chave == self._chave and self._cache:
            return
        self._chave = chave
        self._cache.clear()
        sp = T.ESPECS[l["spec"]]
        d = M.dim(l)
        self.l_ctx.setText("Componentes para:  %s  ·  %s  ·  %s%s" % (
            sp["nome"], T.rotulo_dn(l["spec"], T.linha(l["spec"], l["dn"])), d["serie"],
            ("  ·  " + l["flange"]) if sp["flange"] else ""))
        for cid, b in self.cartas.items():
            cena = self._cena(l, cid)
            if cena is None:
                b.setEnabled(False)
                b.setIcon(QIcon())
                b.setToolTip("%s\n(não se aplica a este material / diâmetro)" % _DADOS[cid][3])
            else:
                b.setEnabled(True)
                b.setIcon(QIcon(miniatura(cena, 96)))
                b.setToolTip(_DADOS[cid][3])
        if self.sel and self.cartas[self.sel].isEnabled():
            self.escolher(self.sel)
        elif self.sel:
            self.sel = None
            self.vista.definir(None)
            self._limpa_acoes()
            self.l_nome.setText("")
            self.l_med.setText("")

    def _cena(self, l, cid):
        if cid in self._cache:
            return self._cache[cid]
        cena = None
        try:
            ld = linha_demo(l, cid)
            if ld is not None:
                cena = Cena(M.construir(ld))
                if not cena.faces:
                    cena = None
        except Exception:
            cena = None
        self._cache[cid] = cena
        return cena

    # ---------------------------------------------------------- seleção
    def escolher(self, cid):
        self.sel = cid
        self.cartas[cid].setChecked(True)
        l = self.linha_base()
        cena = self._cena(l, cid)
        self.vista.definir(cena)
        self.l_nome.setText("<b>%s</b><br>%s" % (_DADOS[cid][1].replace("\n", " "), _DADOS[cid][3]))
        linhas = "".join("<tr><td>%s&nbsp;&nbsp;</td><td><b>%s</b></td></tr>" % m for m in medidas(l, cid))
        self.l_med.setText("<table>%s</table>" % linhas)
        self._monta_acoes(cid, l)

    def _limpa_acoes(self):
        while self.acoes.count():
            it = self.acoes.takeAt(0)
            w = it.widget()
            if w is not None:
                w.deleteLater()

    def _btn(self, txt, fn, primaria=False):
        b = QPushButton(txt)
        if primaria:
            b.setProperty("acao", "primaria")
        b.clicked.connect(fn)
        return b

    def _monta_acoes(self, cid, l):
        self._limpa_acoes()
        g = self.p.grupo
        s = self.p.s
        box = QGroupBox("Usar este componente")
        v = QVBoxLayout(box)
        if cid == "PIPE" or cid in ("TEE", "TEEREDUCAO"):
            txt = "Traçar tubulação no desenho" if cid == "PIPE" else "Criar ramal com tê (clique sobre a tubulação)"
            v.addWidget(self._btn("✎ " + txt, s.ativar_tracado, True))
        elif cid.startswith("JOELHO"):
            v.addWidget(QLabel("Os joelhos aparecem nos cantos do traçado."))
            alvo = ("nas curvas da linha %s" % host.dados(g)["tag"]) if g is not None else "nas próximas linhas"
            v.addWidget(self._btn("Usar joelhos %s" % alvo, lambda: self._set_campo(raio=0.0), True))
        elif cid.startswith("CURVA"):
            v.addWidget(QLabel("As curvas aparecem nos cantos do traçado."))
            if cid != "CURVA45" and g is not None:
                v.addWidget(self._btn("Usar este raio em todas as curvas da linha %s" % host.dados(g)["tag"],
                                      lambda: self._set_campo(raio=1.5 if cid == "CURVA90LR" else 1.0), True))
            elif cid != "CURVA45":
                v.addWidget(self._btn("Usar este raio nas próximas linhas",
                                      lambda: self._set_campo(raio=1.5 if cid == "CURVA90LR" else 1.0), True))
        elif cid == "CAP":
            v.addWidget(self._btn("Fechar o fim da linha com tampão", lambda: self._set_campo(fim="TAMPAO"), True))
        elif cid in T.TERMINAIS:
            v.addWidget(self._btn("Colocar na ponta final da linha", lambda: self._set_campo(fim=cid), True))
        elif cid == "FLANGE":
            v.addWidget(self._btn("Flange no INÍCIO da linha", lambda: self._set_campo(inicio="FLANGE"), True))
            v.addWidget(self._btn("Flange no FIM da linha", lambda: self._set_campo(fim="FLANGE"), True))
        else:
            self._acao_item(v, cid, l)
        self.acoes.addWidget(box)

    def _set_campo(self, **kw):
        g = self.p.grupo
        if g is None:
            self.p.s.tpl.update(kw)
            self.p.editor.carregar(copy.deepcopy(self.p.s.tpl))
            self.p.s.flash("Padrão das próximas linhas atualizado.")
            self._chave = None
            self.refresh()
            return
        l = host.dados(g)
        l.update(kw)
        if self.p.s.aplicar(g, l):
            self.p.s.flash("Linha %s atualizada." % l["tag"])

    def _acao_item(self, v, cid, l):
        g = self.p.grupo
        if g is None:
            v.addWidget(QLabel("Selecione uma linha no desenho para inserir este componente nela."))
            return
        ld = host.dados(g)
        from PySide6.QtWidgets import QDoubleSpinBox, QSpinBox
        f = QFormLayout()
        self.sp_seg = ed(QSpinBox())
        self.sp_seg.setRange(1, max(1, len(ld["pontos"]) - 1))
        self.sp_pos = ed(QDoubleSpinBox())
        self.sp_pos.setRange(0, 1e8)
        self.sp_pos.setDecimals(1)
        self.sp_pos.setSuffix(" mm")
        self.sp_pos.setSingleStep(50)
        L0 = M.vlen(M.sub(tuple(ld["pontos"][1]), tuple(ld["pontos"][0])))
        self.sp_pos.setValue(L0 / 2)
        self.cb_fim = ed(QComboBox())
        self.cb_fim.addItem("Flangeada", "FL")
        self.cb_fim.addItem("Solda / simples", "BW")
        if not T.ESPECS[ld["spec"]]["flange"] or cid == "JOINT":
            self.cb_fim.setCurrentIndex(0 if cid == "JOINT" else 1)
            self.cb_fim.setEnabled(T.ESPECS[ld["spec"]]["flange"] and cid != "JOINT")
        self.ed_tag = ed(QLineEdit())
        self.ed_tag.setPlaceholderText("ex.: XV-101")
        self.cb_giro = ed(QDoubleSpinBox())
        self.cb_giro.setRange(0, 359)
        self.cb_giro.setDecimals(0)
        self.cb_giro.setSingleStep(15)
        self.cb_giro.setSuffix(" °")
        self.cb_giro.setWrapping(True)
        self.cb_giro.setToolTip("Ângulo de rotação em torno do eixo do tubo (0° = para cima)")
        self.cb_fix = ed(QComboBox())
        for txt, val in FIXAR_ITENS:
            self.cb_fix.addItem(txt, val)
        self.cb_fix.setCurrentIndex(max(0, self.cb_fix.findData(self.p.s.opts_peca.get("fixar", "auto"))))
        f.addRow("Trecho nº:", self.sp_seg)
        f.addRow("Posição (centro):", self.sp_pos)
        if cid in T.VALVULAS or (cid.startswith("INS_") and cid[4:] in T.INSTR_LINHA):
            f.addRow("Extremidades:", self.cb_fim)
        if cid in T.VALVULAS or cid.startswith("INS_"):
            f.addRow("Tag:", self.ed_tag)
        if cid in T.VALVULAS or cid.startswith("SUP_") or cid.startswith("INS_") or cid == "REDEXC":
            f.addRow("Ângulo de rotação:", self.cb_giro)
        if cid.startswith("SUP_"):
            f.addRow("Fixar em:", self.cb_fix)
        v.addLayout(f)
        h = QHBoxLayout()
        h.addWidget(self._btn("📍 Escolher no desenho", self._pick))
        h.addWidget(self._btn("INSERIR NA LINHA %s" % ld["tag"], lambda: self._inserir(cid), True))
        v.addLayout(h)

    def _pick(self):
        def volta(seg, pos):
            self.sp_seg.setValue(seg + 1)
            self.sp_pos.setValue(pos)
        self.p.s.escolher_pos(self.p.grupo, volta)

    def _inserir(self, cid):
        g = self.p.grupo
        l = host.dados(g)
        o = dict(fim=self.cb_fim.currentData(), tag=self.ed_tag.text().strip(), giro=float(self.cb_giro.value()))
        if cid.startswith("SUP_"):
            op = self.p.s.opts_peca
            o.update(fixar=self.cb_fix.currentData(), alvo_idx=0, alt=op.get("alt", 300.0))
        self.p.s.inserir_peca(g, cid, self.sp_seg.value() - 1, self.sp_pos.value(), o)


_MINI = {}


def icone_para(l, cid, tam=72):
    """QIcon da miniatura do componente para a linha ``l`` (com cache) ou None se não se aplica."""
    chave = (l["spec"], l["dn"], l["serie"], l["flange"], l.get("raio"), cid, tam)
    if chave in _MINI:
        return _MINI[chave]
    ic = None
    try:
        ld = linha_demo(l, cid)
        if ld is not None:
            cena = Cena(M.construir(ld))
            if cena.faces:
                ic = QIcon(miniatura(cena, tam))
    except Exception:
        ic = None
    _MINI[chave] = ic
    return ic
