# SPDX-License-Identifier: GPL-3.0-or-later
"""Autoteste do programa empacotado: TubulacaoBIM.exe --new-window --autoteste <relatório>."""
from __future__ import annotations

import importlib
import os
import sys
import tempfile
import traceback
from pathlib import Path

from PySide6.QtWidgets import QApplication, QDialog, QMessageBox

from core.paths import app_root

from .casca import _PLUGIN, manual_pdf


def sair(codigo: int):
    """Encerra sem desmontar a janela de teste: o os._exit ainda passa pelas DLLs gráficas e quebra ali (0xC0000005).
    O fechamento normal do programa não é afetado."""
    sys.stdout and sys.stdout.flush()
    if os.name == "nt":
        import ctypes
        k = ctypes.windll.kernel32
        k.GetCurrentProcess.restype = ctypes.c_void_p
        k.TerminateProcess(ctypes.c_void_p(k.GetCurrentProcess()), codigo)
    os._exit(codigo)


def _biblioteca(c, confere, avisos, app):
    """STEP lido pelo processo separado do pacote -> equipamento próprio no desenho (nada é gravado no disco)."""
    import gmsh

    from . import cadastro, modelos3d
    s, meus = c.s, c.plug.meus
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        arq = Path(tmp) / "caixa.step"
        gmsh.initialize(interruptible=False)
        try:
            gmsh.option.setNumber("General.Terminal", 0)
            gmsh.model.occ.addBox(0, 0, 0, 800, 600, 500)
            gmsh.model.occ.synchronize()
            gmsh.write(str(arq))
        finally:
            gmsh.finalize()
        tris = modelos3d.ler(arq)
    confere(len(tris) >= 12, "leitura de STEP (%d triângulos)" % len(tris))
    mn, mx = meus.caixa_de(tris)
    confere(abs(mx[0] - mn[0] - 800) < 1, "STEP em milímetros")
    d = meus.montar_item(dict(nome="Teste", tipo="equip", prefixo="TST", funcao="tanque"), tris,
                         [dict(nome="N1", pos=(400, 300, 500), dir=(0, 0, 1), nps="4")])
    chave = meus.registrar(d)
    eq = c.plug.E.defaults(chave)
    eq.update(x=9000.0, y=9000.0, z=0.0)
    confere(s.inserir_equip(eq) is not None, "equipamento próprio inserido %s" % avisos[-2:])
    for nome, abrir in (("cadastro", lambda: cadastro.mostrar(c, cadastro.CadastroItem(c, tris))),
                        ("minha biblioteca", c.minha_biblioteca), ("baixar modelos", c.baixar_modelos)):
        janela = abrir()
        app.processEvents()
        confere(janela.isVisible(), "janela " + nome)
        janela.close()
    meus.esconder(chave)


def rodar(window, saida: str):
    linhas = []

    def confere(cond, texto):
        if not cond:
            raise AssertionError(texto)
        linhas.append("ok - " + texto)

    codigo = 1
    try:
        avisos = []
        for n in ("warning", "information", "critical"):
            setattr(QMessageBox, n, staticmethod(lambda *a, **k: (avisos.append(str(a[2])), QMessageBox.Ok)[1]))
        app = QApplication.instance()
        app.processEvents()
        c = window._casca
        s, host = c.s, c.plug.host
        confere(not c.faltando, "comandos da faixa (%s)" % c.faltando)
        modulos = sorted(p.stem for p in (app_root() / "plugins" / "tubulacao_industrial").glob("*.py")
                         if not p.stem.startswith(("teste_", "__")))
        for m in modulos:
            importlib.import_module(f"{_PLUGIN}.{m}")
        confere(len(modulos) > 30, "%d módulos do plugin carregam" % len(modulos))
        import ezdxf
        import manifold3d  # noqa: F401
        from formats import igz
        from core.scene import Scene
        ezdxf.new()
        confere(True, "bibliotecas DXF e sólidos")
        E = c.plug.E
        bomba = E.defaults("BOMBA_CENT")
        bomba.update(x=-2500.0, y=0.0, z=0.0)
        confere(s.inserir_equip(bomba) is not None, "equipamento")
        g = s.criar_linha([(0, 0, 1500), (4000, 0, 1500), (4000, 3000, 1500)])
        confere(g is not None, "linha traçada")
        confere(s.inserir_peca(g, "GATE", 0, 1200.0, dict(s.opts_peca)), "válvula inserida")
        g = next(gr for gr, _ in host.linhas_da_cena(s.scene))
        for nome, abrir in (("editor", lambda: s.abrir_editor(g)), ("catálogo", s.abrir_catalogo),
                            ("materiais", s.abrir_lm), ("verificação", s.abrir_verificacao),
                            ("engenharia", lambda: s.abrir_engenharia(g)), ("simulação", s.abrir_simulacao),
                            ("pranchas", s.abrir_pranchas), ("sobre", c.sobre)):
            antes = set(app.topLevelWidgets())
            s.selecionar(g)
            abrir()
            app.processEvents()
            novas = [x for x in app.topLevelWidgets() if x not in antes and x.isVisible() and isinstance(x, QDialog)]
            confere(novas, "janela " + nome)
            for x in novas:
                x.close()
        PR = importlib.import_module(f"{_PLUGIN}.pranchas")
        antes = len(s.scene.compositions)
        s.selecionar(g)
        s.isometricos()
        app.processEvents()
        confere(len(s.scene.compositions) == antes + 1, "isométrico")
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
            cw = PR.mostrar_no_compositor(window, s.scene.compositions[-1])
            app.processEvents()
            pdf = Path(tmp) / "iso.pdf"
            cw.export_pdf(str(pdf))
            confere(pdf.is_file() and pdf.stat().st_size > 5000, "PDF do isométrico")
            cw.window().hide()
            arq = Path(tmp) / "teste ç.igz"
            igz.save_scene(s.scene, arq)
            outra = Scene()
            igz.load_into(outra, arq)
            confere(len(host.linhas_da_cena(outra)) == 1, "salvar e reabrir")
        _biblioteca(c, confere, avisos, app)
        confere(manual_pdf().is_file(), "manual em %s" % manual_pdf())
        confere((app_root() / "vendor" / "libredwg" / "bin" / "dwg2dxf.exe").is_file(), "conversor DWG")
        linhas.append("congelado=%s" % getattr(sys, "frozen", False))
        linhas.append("OK")
        codigo = 0
    except Exception:
        linhas.append(traceback.format_exc())
    Path(saida).write_text("\n".join(linhas) + "\n", encoding="utf-8")
    sair(codigo)          # sem perguntar se quer salvar
