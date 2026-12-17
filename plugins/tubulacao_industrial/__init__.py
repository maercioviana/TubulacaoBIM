# SPDX-License-Identifier: GPL-3.0-or-later
"""Tubulação Industrial — tabelas brasileiras, desenho 3D nos três eixos e listas de materiais."""
from __future__ import annotations

KEY = "tubulacao_industrial"
EXT_VERSION = 1
__version__ = "1.0.0"


def setup(app):
    from .ui import setup as _setup
    _setup(app)
