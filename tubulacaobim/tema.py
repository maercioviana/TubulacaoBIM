# SPDX-License-Identifier: GPL-3.0-or-later
"""Paleta do TubulacaoBIM: azul-marinho a médio, manteiga, caramelo e branco."""

MARINHO, AZUL, AZUL_CLARO = "#14294A", "#2F5C9E", "#5B86C4"
MANTEIGA, MANTEIGA_2, LINHA = "#FBF4DF", "#F4EACB", "#E1D3AC"
CARAMELO, CARAMELO_CLARO, BRANCO = "#B7773D", "#E8C79A", "#FFFFFF"
TEXTO, APAGADO = "#1B2B45", "#5E6B82"

#: Tons no formato dos temas «de folha» de views/theme.py.
CORES = {"deep": BRANCO, "window": MANTEIGA, "raised": MANTEIGA_2, "button": BRANCO, "border": LINHA,
         "edge": "#CFBE8F", "thumb": "#D9B98C", "grip": CARAMELO, "active": CARAMELO, "text": TEXTO,
         "bright": MARINHO, "muted": APAGADO, "disabled": "#A39D8B"}
EXTRAS = {"ink": MARINHO, "highlight": AZUL, "link": AZUL, "shadow": "#8A7F62"}

#: Regras que só este tema tem; entram depois da folha comum.
FOLHA = f"""
QMenuBar {{ background: {MARINHO}; color: {BRANCO}; }}
QMenuBar::item {{ color: {BRANCO}; padding: 4px 10px; }}
QMenuBar::item:selected, QMenuBar::item:pressed {{ background: {CARAMELO}; color: {BRANCO}; }}
QMenu {{ background: {BRANCO}; color: {TEXTO}; }}
QMenu::item:selected {{ background: {CARAMELO_CLARO}; color: {MARINHO}; }}
QDockWidget::title {{ background: {CARAMELO_CLARO}; color: {MARINHO}; padding: 5px 8px; }}
QStatusBar {{ background: {MARINHO}; color: {BRANCO}; }}
QStatusBar QLabel {{ color: {BRANCO}; }}
QStatusBar QToolButton, QStatusBar QPushButton {{ background: {MANTEIGA}; color: {MARINHO}; border: 1px solid {CARAMELO_CLARO}; }}
QHeaderView::section {{ background: {AZUL}; color: {BRANCO}; border: none; padding: 4px 6px; }}
QTreeView, QListView, QTableView {{ background: {BRANCO}; alternate-background-color: {MANTEIGA};
    selection-background-color: {AZUL}; selection-color: {BRANCO}; }}
QTabWidget#faixa::pane {{ border: 0; border-bottom: 3px solid {CARAMELO}; background: {MANTEIGA}; }}
QTabWidget#faixa > QTabBar {{ background: {MARINHO}; }}
QTabWidget#faixa > QTabBar::tab {{ background: {MARINHO}; color: {BRANCO}; padding: 5px 16px; border: 0; }}
QTabWidget#faixa > QTabBar::tab:hover {{ background: {AZUL}; }}
QTabWidget#faixa > QTabBar::tab:selected {{ background: {MANTEIGA}; color: {MARINHO}; font-weight: 600;
    border-top: 3px solid {CARAMELO}; }}
QTabWidget#faixa QScrollArea, QWidget#pagina {{ background: {MANTEIGA}; }}
QTabWidget#faixa QToolButton {{ background: transparent; color: {MARINHO}; border: 1px solid transparent;
    border-radius: 4px; padding: 2px 6px; }}
QTabWidget#faixa QToolButton:hover {{ background: {BRANCO}; border-color: {CARAMELO}; }}
QTabWidget#faixa QToolButton:checked {{ background: {CARAMELO_CLARO}; border-color: {CARAMELO}; }}
QLabel#grupo {{ color: {APAGADO}; font-size: 10px; }}
QFrame#traco {{ color: {LINHA}; }}
QToolBar#tb_faixa {{ padding: 0; border: 0; }}
QToolBar#tb_comando {{ background: {MANTEIGA_2}; border-top: 1px solid {CARAMELO}; padding: 3px 8px; }}
QToolBar#tb_comando QLabel {{ color: {MARINHO}; font-weight: 600; padding-right: 6px; }}
"""
