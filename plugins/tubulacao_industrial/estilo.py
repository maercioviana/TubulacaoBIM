# SPDX-License-Identifier: GPL-3.0-or-later
"""Identidade visual: tudo que o usuário pode editar tem borda e fundo LARANJA; valores
calculados são cinza tracejados; cada janela abre com uma faixa colorida dizendo o que está em edição."""
from __future__ import annotations

from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

LARANJA = "#C98A4B"

ESTILO = """
QLabel#banner { padding: 7px 10px; font-weight: bold; font-size: 12px; border-radius: 5px; color: white; }
QLabel#banner[modo="edicao"] { background: #B7773D; }
QLabel#banner[modo="nova"] { background: #2F5C9E; }
QLabel#banner[modo="leitura"] { background: #14294A; }
QLineEdit[editavel="true"], QComboBox[editavel="true"], QDoubleSpinBox[editavel="true"],
QSpinBox[editavel="true"] {
    border: 2px solid #C98A4B; border-radius: 4px; padding: 2px 5px; background: rgba(183,119,61,0.13);
}
QLineEdit[editavel="true"]:focus, QComboBox[editavel="true"]:focus, QDoubleSpinBox[editavel="true"]:focus,
QSpinBox[editavel="true"]:focus { border: 2px solid #E8C79A; background: rgba(183,119,61,0.25); }
QLabel[calculado="true"] {
    border: 1px dashed #8a8f99; border-radius: 4px; padding: 2px 6px; color: palette(text);
    background: rgba(128,128,128,0.10);
}
QGroupBox { border: 1px solid rgba(128,128,128,0.55); border-radius: 6px; margin-top: 12px; padding-top: 6px; }
QGroupBox::title { subcontrol-origin: margin; left: 8px; padding: 0 4px; font-weight: bold; }
QPushButton[acao="primaria"] { background: #B7773D; color: white; font-weight: bold; padding: 7px 12px;
    border-radius: 5px; border: none; }
QPushButton[acao="primaria"]:hover { background: #C98A4B; }
QPushButton[acao="primaria"]:disabled { background: rgba(128,128,128,0.4); }
QPushButton[eixo="X"] { color: #E03C3C; font-weight: bold; }
QPushButton[eixo="Y"] { color: #2FA84F; font-weight: bold; }
QPushButton[eixo="Z"] { color: #3D7BE0; font-weight: bold; }
"""


def banner(texto, modo="leitura"):
    b = QLabel(texto)
    b.setObjectName("banner")
    b.setProperty("modo", modo)
    b.setWordWrap(True)
    return b


def ed(w):
    """Marca o widget como EDITÁVEL (borda/fundo caramelo)."""
    w.setProperty("editavel", True)
    return w


def calc(texto=""):
    """Rótulo de valor CALCULADO (somente leitura, tracejado)."""
    lb = QLabel(texto)
    lb.setProperty("calculado", True)
    lb.setTextInteractionFlags(lb.textInteractionFlags())
    return lb


def legenda():
    w = QWidget()
    h = QHBoxLayout(w)
    h.setContentsMargins(0, 0, 0, 0)
    a = QLabel("  campo editável  ")
    a.setStyleSheet("border:2px solid #C98A4B; background: rgba(183,119,61,0.13); border-radius:4px;")
    c = QLabel("  valor calculado (somente leitura)  ")
    c.setStyleSheet("border:1px dashed #8a8f99; background: rgba(128,128,128,0.10); border-radius:4px;")
    h.addWidget(QLabel("Legenda:"))
    h.addWidget(a)
    h.addWidget(c)
    h.addStretch(1)
    return w
