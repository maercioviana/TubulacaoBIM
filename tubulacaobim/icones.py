# SPDX-License-Identifier: GPL-3.0-or-later
"""Ícones próprios em SVG (traço marinho, detalhe caramelo) e o ícone do programa."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtSvg import QSvgRenderer

from .tema import AZUL, CARAMELO, CARAMELO_CLARO, MANTEIGA, MARINHO

PLUGIN = Path(__file__).resolve().parent.parent / "plugins" / "tubulacao_industrial" / "icons"

# «A» = caramelo. Caixa 24x24.
_SVG = {
    "novo": '<path d="M6 3h9l4 4v14H6z"/><path d="M15 3v4h4"/><path stroke="A" d="M12 11v6M9 14h6"/>',
    "abrir": '<path d="M3 6h6l2 2h10v11H3z"/><path stroke="A" d="M3 11h18"/>',
    "salvar": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h8V4"/><path stroke="A" d="M8 20v-6h8v6"/>',
    "salvarcomo": '<path d="M4 4h13l3 3v13H4z"/><path d="M8 4v5h8V4"/><path stroke="A" d="M8 16h8M13 13l3 3-3 3"/>',
    "cortar": '<path d="M2 12h6M16 12h6"/><path stroke="A" d="M9 6l6 12M15 6L9 18"/>',
    "catalogo": '<path d="M4 4h7v7H4zM13 4h7v7h-7zM4 13h7v7H4z"/><path stroke="A" d="M13 13h7v7h-7z"/>',
    "suporte": '<path d="M3 8h18"/><path stroke="A" d="M8 9v9M16 9v9M5 20h6M13 20h6"/>',
    "nivelar": '<path d="M3 17h7V7h11"/><path stroke="A" d="M6 4v8M3 7l3-3 3 3"/>',
    "tag": '<path d="M3 12V4h8l10 10-8 7z"/><circle stroke="A" cx="8" cy="9" r="1.6"/>',
    "lista": '<path d="M9 6h12M9 12h12M9 18h12"/><path stroke="A" d="M3 6h2M3 12h2M3 18h2"/>',
    "simular": '<path d="M12 3s6 7 6 11a6 6 0 0 1-12 0c0-4 6-11 6-11z"/><path stroke="A" d="M10 11l5 3-5 3z"/>',
    "peso": '<path d="M5 9h14l2 11H3z"/><circle stroke="A" cx="12" cy="6" r="3"/>',
    "folha": '<path d="M3 5h18v14H3z"/><path stroke="A" d="M13 14h8v5h-8z"/>',
    "iso": '<path d="M12 3l8 4.5v9L12 21l-8-4.5v-9z"/><path stroke="A" d="M4 7.5l8 4.5 8-4.5M12 12v9"/>',
    "dxf": '<path d="M6 3h9l4 4v14H6z"/><path stroke="A" d="M9 17l6-7M9 10l6 7"/>',
    "pcf": '<path d="M6 3h9l4 4v14H6z"/><path stroke="A" d="M9 12h6M9 16h6"/>',
    "importar": '<path d="M4 15v5h16v-5"/><path stroke="A" d="M12 3v12M7 10l5 5 5-5"/>',
    "imagem": '<path d="M3 5h18v14H3z"/><path stroke="A" d="M3 17l6-6 4 4 3-3 5 5"/>',
    "grupo": '<path d="M3 3h12v12H3z"/><path stroke="A" d="M9 9h12v12H9z"/>',
    "planta": '<path d="M4 4h16v16H4z"/><path stroke="A" d="M8 8h8v8H8z"/>',
    "frente": '<path d="M4 8h16v12H4z"/><path stroke="A" d="M4 8l8-5 8 5"/>',
    "lado": '<path d="M7 4h10v16H7z"/><path stroke="A" d="M17 8l4 2v10l-4 0"/>',
    "projecao": '<path d="M3 20h18L16 5H8z"/><path stroke="A" d="M12 5v15"/>',
    "grade": '<path d="M4 4h16v16H4z"/><path stroke="A" d="M4 12h16M12 4v16"/>',
    "raiox": '<path d="M4 8h12v12H4zM8 4h12v12H8z"/><path stroke="A" d="M4 8l4-4M16 20l4-4"/>',
    "opcoes": '<circle cx="12" cy="12" r="7"/><circle stroke="A" cx="12" cy="12" r="2.5"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3"/>',
    "manual": '<path d="M12 6C9 4 6 4 3 5v14c3-1 6-1 9 1 3-2 6-2 9-1V5c-3-1-6-1-9 1z"/><path stroke="A" d="M12 6v14"/>',
    "atalhos": '<path d="M3 6h18v12H3z"/><path stroke="A" d="M6 10h2M11 10h2M16 10h2M8 14h8"/>',
    "sobre": '<circle cx="12" cy="12" r="9"/><path stroke="A" d="M12 11v6M12 7v.5"/>',
    "linha": '<path d="M3 18h10V6h8"/><path stroke="A" d="M3 15v6M21 3v6"/>',
    "guardar": '<path d="M12 3l8 4v10l-8 4-8-4V7z"/><path stroke="A" d="M12 8v8M8 12h8"/>',
    "biblioteca": '<path d="M4 4h4v16H4zM8 4h4v16H8z"/><path stroke="A" d="M14 5l4-1 3 15-4 1z"/>',
    "baixar": '<path d="M7 18a4 4 0 0 1-.5-8 6 6 0 0 1 11.5 1 3.5 3.5 0 0 1 0 7"/><path stroke="A" d="M12 11v9M8.5 16.5L12 20l3.5-3.5"/>',
    "equip": '<path d="M7 7a5 3 0 0 1 10 0v10a5 3 0 0 1-10 0z"/><path stroke="A" d="M3 14h4M17 10h4"/>',
    "modo": '<path d="M3 20V10l5-4 5 4v10z"/><path stroke="A" d="M14 20V6h7v14M16 9h3M16 13h3"/>',
    "agua": '<path d="M3 16h8v-6h10"/><path stroke="A" d="M17 3s3 3.5 3 5.5a3 3 0 0 1-6 0C14 6.5 17 3 17 3z"/>',
    "aguaquente": '<path d="M3 16h8v-6h10"/><path stroke="A" d="M15 3c-1 1.5 1 2.5 0 4M19 3c-1 1.5 1 2.5 0 4"/>',
    "rosca": '<path d="M3 12h18"/><path stroke="A" d="M8 8v8M11 8v8M14 8v8M17 8v8"/>',
    "esgoto": '<path d="M3 8h8l10 5"/><path stroke="A" d="M11 8v9M7 20h8"/>',
    "ventilacao": '<path d="M12 21V8"/><path stroke="A" d="M6 9l6-5 6 5z"/>',
    "caixa": '<path d="M3 7h18M5 7v13h14V7"/><path stroke="A" d="M1 13h4M19 15h4"/>',
    "loucas": '<path d="M6 12h12a6 5 0 0 1-12 0z"/><path d="M8 3h8v9"/><path stroke="A" d="M10 17v4h4v-4"/>',
    "suite": '<circle cx="12" cy="12" r="3"/><path stroke="A" d="M12 3v6M12 15v6M3 12h6M15 12h6"/>',
    "arquitetura": '<path d="M3 11l9-7 9 7M5 10v10h14V10"/><path stroke="A" d="M10 20v-6h4v6"/>',
    "eletrica": '<path stroke="A" d="M13 2L5 13h6l-1 9 8-12h-6z"/>',
    "estrutura": '<path d="M4 4h16M4 9h16M6 4v16M18 4v16"/><path stroke="A" d="M3 20h18"/>',
    "choque": '<path d="M2 9h9M13 15h9"/><path stroke="A" d="M9 4l6 16M15 4L9 20"/>',
    "assistente": '<circle cx="12" cy="12" r="9"/><path stroke="A" d="M9.5 9a2.5 2.5 0 1 1 3.5 2.3c-.6.3-1 .9-1 1.7M12 17h.01"/>',
}


def _render(svg: str) -> QIcon:
    r = QSvgRenderer(QByteArray(svg.encode()))
    ic = QIcon()
    for t in (16, 24, 32, 56):
        pm = QPixmap(t, t)
        pm.fill(Qt.transparent)
        p = QPainter(pm)
        r.render(p)
        p.end()
        ic.addPixmap(pm)
    return ic


def icone(nome: str) -> QIcon:
    if nome.startswith("tb_"):
        return QIcon(str(PLUGIN / f"{nome}_light.svg"))
    corpo = _SVG[nome].replace('stroke="A"', f'stroke="{CARAMELO}"')
    return _render(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24" fill="none" stroke="{MARINHO}" '
                   f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{corpo}</svg>')


def imagem_programa(lado: int) -> QPixmap:
    """Curva de tubo manteiga com flanges caramelo sobre fundo marinho."""
    pm = QPixmap(lado, lado)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(lado / 100, lado / 100)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(MARINHO))
    p.drawRoundedRect(QRectF(2, 2, 96, 96), 20, 20)
    curva = QPainterPath(QPointF(16, 68))
    curva.lineTo(42, 68)
    curva.cubicTo(58, 68, 66, 60, 66, 44)
    curva.lineTo(66, 18)
    for cor, larg in ((AZUL, 30), (MANTEIGA, 20)):
        p.strokePath(curva, QPen(QColor(cor), larg, Qt.SolidLine, Qt.FlatCap))
    p.setBrush(QColor(CARAMELO))
    p.drawRoundedRect(QRectF(13, 49, 10, 38), 3, 3)
    p.drawRoundedRect(QRectF(47, 15, 38, 10), 3, 3)
    p.setBrush(QColor(CARAMELO_CLARO))
    p.drawEllipse(QPointF(76, 76), 8, 8)
    p.end()
    return pm
