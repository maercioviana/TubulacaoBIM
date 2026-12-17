# SPDX-License-Identifier: GPL-3.0-or-later
"""Pranchas (folhas de impressão) da tubulação: vários formatos, várias vistas e carimbo editável ou importado.

Usa o compositor do IngeTrazo (``core.composition``):
  • cada vista é uma *moldura de vista* (``MarcoVista``) — uma janela virtual com câmera própria (planta, frentes,
    laterais, isométricos). A moldura NÃO desenha contorno por padrão (``border=False``): a janela existe para
    posicionar e escalar a vista, mas não aparece na impressão;
  • o carimbo é o ``Cajetin`` nativo (campos editáveis) ou um carimbo IMPORTADO de DXF/DWG, convertido em linhas e
    textos da folha (``FormaItem``/``TextoItem``), com os campos preenchidos por marcadores ``{CAMPO}``.
Tudo em mm sobre o papel (origem no canto superior esquerdo, y para baixo).
"""
from __future__ import annotations

import copy
import datetime
import glob
import json
import math
import os
import subprocess
import sys
import tempfile
import uuid
from pathlib import Path

MARCA = "ptc_prancha"                 # texto oculto: a folha foi criada por este plugin
GRUPO_CARIMBO = "ptc_carimbo"         # itens do carimbo importado
TITULO_H = 9.0                        # mm reservados sob cada janela para o título
PRETO = "#1e242c"

# ---------------------------------------------------------------------------------------------- formatos
FORMATOS_EXTRA = {
    "A5": (148.0, 210.0),
    "ANSI A (8,5×11 pol)": (215.9, 279.4),
    "ANSI B (11×17 pol)": (279.4, 431.8),
    "ANSI C (17×22 pol)": (431.8, 558.8),
    "ANSI D (22×34 pol)": (558.8, 863.6),
    "ANSI E (34×44 pol)": (863.6, 1117.6),
    "ARCH D (24×36 pol)": (609.6, 914.4),
    "ARCH E (36×48 pol)": (914.4, 1219.2),
    "A0 alongada (841×1500)": (841.0, 1500.0),
    "A1 alongada (594×1050)": (594.0, 1050.0),
}
PERSONALIZADO = "Personalizado"


def registrar_formatos():
    """Acrescenta os formatos extras ao compositor (A0–A4 já existem)."""
    from core import composition as C
    for k, v in FORMATOS_EXTRA.items():
        C.PAPER_SIZES_MM.setdefault(k, v)


def formatos():
    from core import composition as C
    registrar_formatos()
    return [k for k in C.PAPER_SIZES_MM if not k.startswith("Personalizado ")] + [PERSONALIZADO]


def formato_personalizado(w, h):
    """Registra e devolve o nome de um formato w × h (mm; lado menor primeiro)."""
    from core import composition as C
    a, b = sorted((float(w), float(h)))
    nome = "Personalizado %g×%g mm" % (a, b)
    C.PAPER_SIZES_MM[nome] = (a, b)
    return nome


# ---------------------------------------------------------------------------------------------- vistas
# (título, yaw°, pitch°) — convenções do IngeTrazo (Z para cima): yaw −90° pitch 90° = planta com X à direita
VISTAS = {
    "planta": ("PLANTA", -90.0, 90.0),
    "frente": ("VISTA FRONTAL", -90.0, 0.0),
    "lado_dir": ("VISTA LATERAL DIREITA", 0.0, 0.0),
    "lado_esq": ("VISTA LATERAL ESQUERDA", 180.0, 0.0),
    "posterior": ("VISTA POSTERIOR", 90.0, 0.0),
    "iso_se": ("ISOMÉTRICO (SE)", -45.0, 35.264),
    "iso_ne": ("ISOMÉTRICO (NE)", 45.0, 35.264),
    "iso_nw": ("ISOMÉTRICO (NO)", 135.0, 35.264),
    "iso_sw": ("ISOMÉTRICO (SO)", -135.0, 35.264),
}
PRESETS_VISTAS = {
    "4 vistas (planta, frente, lateral, isométrico)": ["planta", "frente", "lado_dir", "iso_se"],
    "Planta + isométrico": ["planta", "iso_se"],
    "Só planta": ["planta"],
    "Só isométrico": ["iso_se"],
    "Planta, frente e lateral": ["planta", "frente", "lado_dir"],
}
ESTILOS = {"Sombreado (renderizado)": "sombreado", "Vetorial (linhas de desenho)": "vectorial",
           "Estilo atual do desenho": None}


def _base_vista(yaw_deg, pitch_deg):
    """Eixos (direita, cima) da câmera ortogonal, no mundo."""
    from PySide6.QtGui import QVector3D
    from core.camera import OrbitCamera
    from core.hlr import camera_basis
    cam = OrbitCamera()
    cam.target = QVector3D(0, 0, 0)
    cam.up = QVector3D(0, 0, 1)
    cam.perspective = False
    cam.yaw, cam.pitch = math.radians(yaw_deg), math.radians(pitch_deg)
    _e, r, u, _f = camera_basis(cam)
    return tuple(float(x) for x in r), tuple(float(x) for x in u)


def extensao_vista(lo, hi, yaw_deg, pitch_deg):
    """Largura e altura (m) do paralelepípedo lo–hi visto de (yaw, pitch)."""
    r, u = _base_vista(yaw_deg, pitch_deg)
    xs, ys = [], []
    for i in (0, 1):
        for j in (0, 1):
            for k in (0, 1):
                p = (hi[0] if i else lo[0], hi[1] if j else lo[1], hi[2] if k else lo[2])
                xs.append(sum(p[n] * r[n] for n in range(3)))
                ys.append(sum(p[n] * u[n] for n in range(3)))
    return max(xs) - min(xs), max(ys) - min(ys)


ESCALAS = (1, 2, 5, 10, 15, 20, 25, 30, 40, 50, 75, 100, 125, 150, 200, 250, 300, 400, 500, 750, 1000, 1500, 2000)


def escala_para(w_m, h_m, fw, fh, folga=0.88):
    """Menor escala padrão (1:N) em que a extensão cabe na janela fw × fh (mm)."""
    n_req = max(w_m * 1000.0 / max(fw * folga, 1.0), h_m * 1000.0 / max(fh * folga, 1.0), 1e-6)
    for s in ESCALAS:
        if s >= n_req:
            return float(s)
    return float(math.ceil(n_req / 100.0) * 100.0)


# ---------------------------------------------------------------------------------------------- modelo
def _vertices(g):
    from . import host
    return host._vertices(g.mesh) if getattr(g, "mesh", None) is not None else []


def limites(scene, alvo="tub", selecao=None):
    """(lo, hi) em metros do que vai nas vistas, ou None."""
    from . import host
    grupos = []

    def varrer(lista):
        for g in list(lista or []):
            grupos.append(g)
            varrer(getattr(g, "children", None))
    varrer(getattr(scene, "groups", []))
    grupos = [g for g in grupos if not getattr(g, "hidden", False)
              and str(getattr(g, "name", "")).strip().lower() not in ("engenheiro", "engineer")]
    if alvo == "sel" and selecao:
        sel = []
        for it in selecao:
            g = getattr(it, "owner", None) or it
            if g not in sel:
                sel.append(g)
        grupos = sel or grupos
    elif alvo == "tub":
        t = [g for g in grupos if host.is_linha(g) or host.is_equip(g)]
        grupos = t or grupos
    pts = []
    for g in grupos:
        xf = getattr(g, "xform", None)
        for v in _vertices(g):
            q = v.position
            if xf is not None:
                q = xf.map(q)
            pts.append((q.x(), q.y(), q.z()))
    if not pts:
        return None
    lo = tuple(min(p[k] for p in pts) for k in range(3))
    hi = tuple(max(p[k] for p in pts) for k in range(3))
    return lo, hi


def dados_projeto(sessao):
    """Sugestões para os campos do carimbo, a partir das linhas e equipamentos do desenho."""
    try:
        linhas = [l["tag"] for _g, l in sessao.linhas_cache()]
        equips = [e["tag"] for _g, e in sessao.equips_cache()]
    except Exception:
        linhas, equips = [], []
    return dict(linhas=linhas, equips=equips)


# ---------------------------------------------------------------------------------------------- carimbo nativo
CAMPOS_PADRAO = [
    ["PROJETO", ""], ["CLIENTE", ""], ["LOCAL / OBRA", ""], ["TÍTULO DO DESENHO", ""],
    ["Nº DO DESENHO", "{lamina}"], ["REVISÃO", "0"], ["ESCALA", "{escala}"], ["DATA", "{fecha}"],
    ["DESENHO", ""], ["VERIFICAÇÃO", ""], ["APROVAÇÃO", ""], ["RESP. TÉCNICO / CREA-ART", ""],
    ["FOLHA", "{hoja}/{total}"],
]


def _desenho(cj, chave):
    from core import composition as C
    for k, _nome, attrs in C.CAJETIN_DESIGNS:
        if k == chave:
            for a, v in attrs.items():
                try:
                    setattr(cj, a, v)
                except Exception:
                    pass


def designs():
    from core import composition as C
    return [(k, nome) for k, nome, _a in C.CAJETIN_DESIGNS]


def montar_cajetin(comp, car):
    """Cajetin nativo na posição inferior direita da folha."""
    from core.composition import Cajetin
    campos = [list(map(str, c)) for c in car.get("campos", CAMPOS_PADRAO) if str(c[0]).strip()]
    cols = max(1, int(car.get("colunas", 2)))
    linhas = max(1, math.ceil(len(campos) / cols))
    w = float(car.get("largura", 180.0))
    h = max(16.0, linhas * float(car.get("alt_linha", 7.2)))
    pw, ph = comp.page_size_mm()
    m = float(comp.margin_mm)
    cj = Cajetin(x_mm=pw - m - w, y_mm=ph - m - h, w_mm=w, h_mm=h, campos=campos, columns=cols,
                 lamina=str(car.get("numero", "") or "L-01"), list_name="Carimbo")
    _desenho(cj, car.get("desenho", "classic"))
    return cj


# ---------------------------------------------------------------------------------------------- carimbo importado
_UNID_MM = {1: 25.4, 2: 304.8, 4: 1.0, 5: 10.0, 6: 1000.0, 3: 1609344.0, 7: 1e6, 8: 0.0000254, 9: 0.0254, 10: 914.4}


def _exe_dwg2dxf():
    bases = [Path(sys.executable).parent / "_internal", Path(sys.executable).parent]
    mp = getattr(sys, "_MEIPASS", None)
    if mp:
        bases.insert(0, Path(mp))
    pf = os.environ.get("ProgramFiles", r"C:\Program Files")
    bases.append(Path(pf) / "IngeTrazo" / "_internal")
    for b in bases:
        p = b / "vendor" / "libredwg" / "bin" / "dwg2dxf.exe"
        if p.is_file():
            return p
    return None


def _exe_oda():
    for raiz in (os.environ.get("ProgramFiles", r"C:\Program Files"),
                 os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)")):
        hits = sorted(glob.glob(os.path.join(raiz, "ODA", "*", "ODAFileConverter.exe")))
        if hits:
            return hits[-1]
    return None


def _cache_dir():
    base = os.environ.get("LOCALAPPDATA") or os.environ.get("APPDATA") or os.path.expanduser("~")
    d = Path(base) / "ingetrazo" / "ptc_dxf"
    d.mkdir(parents=True, exist_ok=True)
    return d


def dwg_para_dxf(caminho):
    """DWG → DXF (LibreDWG do IngeTrazo; depois ODA File Converter; depois um .dxf de mesmo nome ao lado)."""
    p = Path(caminho)
    irmao = next((p.with_suffix(s) for s in (".dxf", ".DXF") if p.with_suffix(s).is_file()), None)
    erros = []
    exe = _exe_dwg2dxf()
    if exe is not None:
        saida = _cache_dir() / ("%s_%d.dxf" % (p.stem[:40], int(p.stat().st_mtime)))
        try:
            if not (saida.is_file() and saida.stat().st_size > 500):
                subprocess.run([str(exe), "-y", "-o", str(saida), str(p)], cwd=str(exe.parent), capture_output=True,
                               timeout=300, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            if saida.is_file() and saida.stat().st_size > 500:
                return saida
        except Exception as e:  # noqa: BLE001
            erros.append("LibreDWG: %s" % e)
    oda = _exe_oda()
    if oda:
        try:
            with tempfile.TemporaryDirectory() as ind, tempfile.TemporaryDirectory() as outd:
                import shutil
                shutil.copy2(p, Path(ind) / "in.dwg")
                subprocess.run([oda, ind, outd, "ACAD2018", "DXF", "0", "1", "in.dwg"], timeout=600,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
                got = Path(outd) / "in.dxf"
                if got.is_file() and got.stat().st_size > 500:
                    dst = _cache_dir() / ("%s_oda.dxf" % p.stem[:40])
                    shutil.copy2(got, dst)
                    return dst
        except Exception as e:  # noqa: BLE001
            erros.append("ODA: %s" % e)
    if irmao is not None:
        return irmao
    raise RuntimeError("Não foi possível converter este DWG (o conversor do IngeTrazo não lê todas as versões). "
                       "No AutoCAD use SALVAR COMO → «AutoCAD 2018 DXF» com o mesmo nome, na mesma pasta, e "
                       "importe de novo (ou instale o ODA File Converter, gratuito). %s" % " ".join(erros))


def abrir_cad(caminho):
    """Documento ezdxf de um DXF ou DWG."""
    import ezdxf
    p = Path(caminho)
    if not p.is_file():
        raise RuntimeError("Arquivo não encontrado: %s" % p)
    if p.suffix.lower() == ".dwg":
        p = dwg_para_dxf(p)
    try:
        return ezdxf.readfile(str(p))
    except Exception:
        from ezdxf import recover
        doc, _aud = recover.readfile(str(p))
        return doc


def _hex(rgb):
    return "#%02x%02x%02x" % tuple(int(max(0, min(255, c))) for c in rgb)


def _cor_ent(doc, e, colorido):
    if not colorido:
        return PRETO
    try:
        from ezdxf import colors as ec
        if e.dxf.hasattr("true_color"):
            return _hex(ec.int2rgb(e.dxf.true_color))
        aci = int(e.dxf.color)
        if aci in (0, 256):
            aci = int(doc.layers.get(e.dxf.layer).color)
        if aci in (7, 0) or aci < 0:
            return PRETO
        return _hex(ec.aci2rgb(abs(aci)))
    except Exception:
        return PRETO


def _peso_ent(doc, e):
    try:
        lw = int(e.dxf.lineweight)
        if lw < 0:
            lw = int(doc.layers.get(e.dxf.layer).dxf.lineweight)
        if lw > 0:
            return max(0.13, min(1.0, lw / 100.0))
    except Exception:
        pass
    return 0.25


def _entidades(doc):
    msp = doc.modelspace()
    ents = list(msp)
    if not ents:
        for lay in doc.layouts:
            if lay.name.lower() != "model":
                ents = list(lay)
                if ents:
                    break
    return ents


def _expandir(ents, prof=0):
    """Entidades planas (INSERT explodido, atributos incluídos)."""
    for e in ents:
        t = e.dxftype()
        if t == "INSERT" and prof < 4:
            try:
                yield from _expandir(list(e.virtual_entities()), prof + 1)
            except Exception:
                pass
            try:
                for a in e.attribs:
                    yield a
            except Exception:
                pass
        else:
            yield e


def _segmentos(e, dist):
    """Polilinhas (listas de pontos 2D) de uma entidade gráfica."""
    t = e.dxftype()
    if t == "LINE":
        s, f = e.dxf.start, e.dxf.end
        return [[(s.x, s.y), (f.x, f.y)]]
    if t in ("SOLID", "TRACE"):
        v = [e.dxf.get("vtx%d" % k) for k in range(4)]
        v = [(p.x, p.y) for p in v if p is not None]
        if len(v) == 4:
            v = [v[0], v[1], v[3], v[2]]
        return [v + [v[0]]] if len(v) >= 3 else []
    if t in ("LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "ELLIPSE", "SPLINE"):
        from ezdxf import path as ep
        p = ep.make_path(e)
        pts = [(v.x, v.y) for v in p.flattening(dist)]
        return [pts] if len(pts) >= 2 else []
    if t == "HATCH":
        from ezdxf import path as ep
        out = []
        for p in ep.from_hatch(e):
            pts = [(v.x, v.y) for v in p.flattening(dist)]
            if len(pts) >= 2:
                out.append(pts)
        return out
    return []


def _texto_de(e):
    t = e.dxftype()
    try:
        if t == "MTEXT":
            return e.plain_text(), float(e.dxf.char_height), e.dxf.insert, float(e.dxf.get("rotation", 0.0)), \
                   int(e.dxf.get("attachment_point", 1))
        if t in ("TEXT", "ATTRIB"):
            ha, va = int(e.dxf.get("halign", 0)), int(e.dxf.get("valign", 0))
            pos = e.dxf.align_point if (ha or va) and e.dxf.hasattr("align_point") else e.dxf.insert
            ap = {0: 1, 1: 2, 2: 3, 4: 5}.get(ha, 1)           # nó de ancoragem (1=esq-topo,2=centro…) simplificado
            return e.dxf.text, float(e.dxf.height), pos, float(e.dxf.get("rotation", 0.0)), (ap + (6 if va in (0, 1) else
                                                                                                  3 if va == 2 else 0))
    except Exception:
        return None
    return None


def _norm_chave(s):
    return "".join(ch for ch in str(s).upper() if ch.isalnum())


def _substituir(txt, valores):
    """Troca {CAMPO} / <CAMPO> pelos valores (sem diferenciar maiúsculas e acentos simples)."""
    if not valores:
        return txt
    mapa = {_norm_chave(k): v for k, v in valores.items()}
    import re

    def r(m):
        return str(mapa.get(_norm_chave(m.group(1)), m.group(0)))
    return re.sub(r"[{<]\s*([^{}<>]+?)\s*[}>]", r, txt)


def info_carimbo(caminho):
    """Resumo do arquivo para o diálogo: largura/altura em mm (unidades do arquivo), nº de entidades."""
    doc = abrir_cad(caminho)
    ents = list(_expandir(_entidades(doc)))
    xs, ys = [], []
    n = 0
    for e in ents:
        try:
            for pl in _segmentos(e, 1.0):
                for x, y in pl:
                    xs.append(x)
                    ys.append(y)
                n += 1
        except Exception:
            pass
    if not xs:
        raise RuntimeError("O arquivo não tem linhas desenháveis (só blocos vazios, imagens ou objetos 3D).")
    f = _UNID_MM.get(int(doc.header.get("$INSUNITS", 4) or 4), 1.0)
    return dict(w=(max(xs) - min(xs)) * f, h=(max(ys) - min(ys)) * f, n=len(ents), unidade=f)


def carimbo_importado(caminho, valores, largura_mm, comp, colorido=False, ancora="dir"):
    """Itens de folha (shapes, texts, w, h) do carimbo DXF/DWG, ajustado a ``largura_mm`` e colado no canto
    inferior direito (``ancora='dir'``) ou esquerdo."""
    from core.composition import FormaItem, TextoItem, PT_TO_MM
    doc = abrir_cad(caminho)
    ents = list(_expandir(_entidades(doc)))
    # extensão
    todos = []
    for e in ents:
        try:
            todos += _segmentos(e, 1.0)
        except Exception:
            pass
    xs = [p[0] for pl in todos for p in pl]
    ys = [p[1] for pl in todos for p in pl]
    if not xs:
        raise RuntimeError("O arquivo não tem linhas desenháveis.")
    x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
    fu = _UNID_MM.get(int(doc.header.get("$INSUNITS", 4) or 4), 1.0)
    esc = (float(largura_mm) / (x1 - x0)) if largura_mm and x1 > x0 else fu
    w_mm, h_mm = (x1 - x0) * esc, (y1 - y0) * esc
    pw, ph = comp.page_size_mm()
    m = float(comp.margin_mm)
    ox = (pw - m - w_mm) if ancora == "dir" else m
    oy_base = ph - m                                       # base do carimbo no papel (y para baixo)
    dist = max(x1 - x0, y1 - y0) / 1500.0

    def pg(x, y):
        return ox + (x - x0) * esc, oy_base - (y - y0) * esc

    shapes, textos, girados = [], [], 0
    for e in ents:
        t = e.dxftype()
        tx = _texto_de(e) if t in ("TEXT", "MTEXT", "ATTRIB") else None
        if tx is not None:
            txt, h, pos, rot, ap = tx
            txt = _substituir(txt.replace("\\P", "\n").replace("%%u", "").replace("%%U", ""), valores)
            if not txt.strip():
                continue
            if abs(rot % 360.0) > 0.5:
                girados += 1
                continue
            hm = max(h * esc, 0.8)
            linhas = txt.split("\n")
            wt = max(len(s) for s in linhas) * hm * 0.62 + 1.0
            xp, yp = pg(pos.x, pos.y)
            col = (ap - 1) % 3                              # 0 esquerda, 1 centro, 2 direita
            lin = (ap - 1) // 3                             # 0 topo, 1 meio, 2 base
            em_mm = hm * 1.4
            alt_caixa = em_mm * 1.2 * len(linhas)
            if lin == 2:
                ytop = yp - alt_caixa + em_mm * 0.22
            elif lin == 1:
                ytop = yp - alt_caixa / 2
            else:
                ytop = yp
            xl = xp - (wt / 2 if col == 1 else wt if col == 2 else 0.0)
            ti = TextoItem(x_mm=xl, y_mm=ytop, w_mm=wt, text="\n".join(linhas), size_pt=em_mm / PT_TO_MM,
                           align=("left", "center", "right")[col], color=_cor_ent(doc, e, colorido), group_id=GRUPO_CARIMBO,
                           list_name="Carimbo importado · texto", follow=False)
            textos.append(ti)
            continue
        try:
            polis = _segmentos(e, dist)
        except Exception:
            continue
        cor, peso = _cor_ent(doc, e, colorido), _peso_ent(doc, e)
        for pl in polis:
            for a, b in zip(pl[:-1], pl[1:]):
                pa, pb = pg(*a), pg(*b)
                dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                if abs(dx) < 1e-4 and abs(dy) < 1e-4:
                    continue
                shapes.append(FormaItem(kind="linea", x_mm=min(pa[0], pb[0]), y_mm=min(pa[1], pb[1]),
                                        w_mm=max(abs(dx), 0.001), h_mm=max(abs(dy), 0.001), invert=dx * dy < 0.0,
                                        stroke_mm=peso, color=cor, group_id=GRUPO_CARIMBO,
                                        list_name="Carimbo importado · linha"))
    if len(shapes) > 25000:
        raise RuntimeError("O carimbo tem linhas demais (%d). Simplifique o desenho no CAD." % len(shapes))
    return shapes, textos, w_mm, h_mm, girados


# ---------------------------------------------------------------------------------------------- comandos
def _comando_adicionar(comp):
    from core.history import Command

    class _Add(Command):
        def do(self, sc) -> None:
            if comp not in sc.compositions:
                sc.compositions.append(comp)
            sc.version += 1

        def undo(self, sc) -> None:
            if comp in sc.compositions:
                sc.compositions.remove(comp)
            sc.version += 1
    return _Add()


def _comando_carimbo(comp, cajetin, shapes, textos):
    from core.history import Command

    class _Car(Command):
        def do(self, sc) -> None:
            self.antes = (comp.cajetin, list(comp.shapes), list(comp.texts))
            comp.shapes[:] = [s for s in comp.shapes if getattr(s, "group_id", "") != GRUPO_CARIMBO] + list(shapes)
            comp.texts[:] = [s for s in comp.texts if getattr(s, "group_id", "") != GRUPO_CARIMBO] + list(textos)
            comp.cajetin = cajetin
            sc.version += 1

        def undo(self, sc) -> None:
            comp.cajetin, comp.shapes[:], comp.texts[:] = self.antes[0], self.antes[1], self.antes[2]
            sc.version += 1
    return _Car()


def executar(viewport, cmd):
    h = viewport.history
    h.execute(cmd)
    err = getattr(h, "last_error", None)
    if err:
        raise RuntimeError(str(err))
    viewport.update()


# ---------------------------------------------------------------------------------------------- prancha
def _grade(n, paisagem):
    if n <= 1:
        return 1, 1
    if n == 2:
        return (2, 1) if paisagem else (1, 2)
    if n <= 4:
        return 2, 2
    if n <= 6:
        return (3, 2) if paisagem else (2, 3)
    return 3, 3


def cfg_padrao():
    return dict(nome="", numero="PR-01", formato="A3", pers_w=500.0, pers_h=700.0, paisagem=True, margem=10.0,
                moldura_folha=True, alvo="tub", tags=True, vistas=list(PRESETS_VISTAS["4 vistas (planta, frente, lateral, isométrico)"]),
                escala="auto", escala_igual=False, estilo="sombreado", moldura_vistas=False, titulos=True,
                carimbo=dict(modo="nativo", campos=copy.deepcopy(CAMPOS_PADRAO), colunas=2, largura=180.0,
                             desenho="classic", arquivo="", largura_import=180.0, colorido=False))


def valores_campos(car, nome, numero, escala_txt):
    """Dicionário nome-do-campo → valor, para os marcadores {CAMPO} dos carimbos importados."""
    v = {c[0]: c[1] for c in car.get("campos", [])}
    hoje = datetime.date.today().strftime("%d/%m/%Y")
    for k, val in list(v.items()):
        v[k] = (str(val).replace("{lamina}", numero).replace("{fecha}", hoje).replace("{nombre}", nome))
    v.setdefault("NOME", nome)
    v.setdefault("NUMERO", numero)
    v.setdefault("ESCALA", "{escala}")
    v.setdefault("DATA", hoje)
    return v


def criar_prancha(viewport, cfg, selecao=None):
    """Cria a folha no desenho (um passo de desfazer). Devolve (composição, avisos)."""
    from core import composition as C
    scene = viewport.scene
    registrar_formatos()
    formato = cfg["formato"]
    if formato == PERSONALIZADO:
        formato = formato_personalizado(cfg["pers_w"], cfg["pers_h"])
    avisos = []
    n_exist = len(scene.compositions)
    nome = cfg.get("nome") or "Prancha %02d" % (n_exist + 1)
    comp = C.Composicion(name=nome, paper=formato, landscape=bool(cfg["paisagem"]), margin_mm=float(cfg["margem"]))
    comp.border = bool(cfg["moldura_folha"])
    comp.border_mm = 0.6
    pw, ph = comp.page_size_mm()
    m, gap = float(comp.margin_mm), 4.0
    lim = limites(scene, cfg.get("alvo", "tub"), selecao)
    if lim is None:
        lim = ((-1.0, -1.0, 0.0), (1.0, 1.0, 1.0))
        avisos.append("Não há tubulação/modelo para enquadrar: foi usada uma área padrão.")
    lo, hi = lim
    centro = tuple((lo[k] + hi[k]) / 2.0 for k in range(3))
    # --- carimbo (define a reserva inferior)
    car = cfg["carimbo"]
    cajetin, c_shapes, c_textos, reserva = None, [], [], 0.0
    numero = cfg.get("numero") or "PR-%02d" % (n_exist + 1)
    chaves = [k for k in cfg["vistas"] if k in VISTAS] or ["planta"]
    # --- grade de janelas
    cols, linhas = _grade(len(chaves), bool(cfg["paisagem"]))
    if car.get("modo") == "nativo":
        c = dict(car, numero=numero)
        cajetin = montar_cajetin(comp, c)
        reserva = cajetin.h_mm + gap
    elif car.get("modo") == "importado" and car.get("arquivo"):
        pass                                         # reserva depois de importar
    zx0, zy0, zx1 = m + gap, m + gap, pw - m - gap
    # escalas (provisórias: dependem da altura de cada célula, que depende da reserva)
    def calcular_zona(res):
        zy1 = ph - m - gap - res
        cw, ch = (zx1 - zx0) / cols, (zy1 - zy0) / linhas
        return zy1, cw, ch
    if car.get("modo") == "importado" and car.get("arquivo"):
        esc_txt = ""
        valores = valores_campos(car, nome, numero, "")
        c_shapes, c_textos, cw_mm, ch_mm, girados = carimbo_importado(
            car["arquivo"], valores, float(car.get("largura_import") or 0.0) or None, comp,
            bool(car.get("colorido")))
        reserva = ch_mm + gap
        if girados:
            avisos.append("%d texto(s) girado(s) do carimbo foram ignorados (o compositor não gira textos)." % girados)
    zy1, cw, ch = calcular_zona(reserva)
    fw, fh = cw - gap, ch - gap - (TITULO_H if cfg.get("titulos", True) else 0.0)
    if fw < 40 or fh < 30:
        raise RuntimeError("A folha é pequena demais para %d vista(s) com este carimbo. Use um formato maior." %
                           len(chaves))
    escalas = {}
    for k in chaves:
        _t, yaw, pitch = VISTAS[k]
        wm, hm = extensao_vista(lo, hi, yaw, pitch)
        escalas[k] = escala_para(wm, hm, fw, fh)
    if cfg.get("escala") not in ("auto", None, ""):
        try:
            fix = float(cfg["escala"])
            escalas = {k: fix for k in chaves}
        except (TypeError, ValueError):
            pass
    elif cfg.get("escala_igual"):
        mx = max(escalas.values())
        escalas = {k: mx for k in chaves}
    # --- molduras (janelas virtuais)
    estilo = cfg.get("estilo") or C.NEW_FRAME_STYLE
    for i, k in enumerate(chaves):
        titulo, yaw, pitch = VISTAS[k]
        r, c = divmod(i, cols)
        x = zx0 + c * cw + gap / 2.0
        y = zy0 + r * ch + gap / 2.0
        fr = C.MarcoVista(x_mm=x, y_mm=y, w_mm=fw, h_mm=fh, scale_n=escalas[k], view_key="__current__", style=estilo,
                          paper_bg=True, show_title=bool(cfg.get("titulos", True)), title_text=titulo,
                          title_number=str(i + 1), title_sheet=numero, title_scale=True, title_pos="below",
                          uid=uuid.uuid4().hex, cam_target=centro, cam_yaw=math.radians(yaw),
                          cam_pitch=math.radians(pitch), perspective=False, border=bool(cfg.get("moldura_vistas")),
                          list_name="Janela · %s" % titulo)
        comp.frames.append(fr)
    # --- carimbo e marca
    esc_txt = _texto_escala(escalas)
    _resolver_tokens(c_textos, esc_txt, n_exist + 1, n_exist + 1)
    if cajetin is not None:
        comp.cajetin = cajetin
    comp.shapes.extend(c_shapes)
    comp.texts.extend(c_textos)
    if cfg.get("tags", True):
        try:
            comp.texts.extend(etiquetas_tags(comp, cfg.get("_sessao")))
        except Exception as e:  # noqa: BLE001
            avisos.append("Não foi possível etiquetar as vistas: %s" % e)
    comp.texts.append(C.TextoItem(x_mm=0.0, y_mm=0.0, w_mm=10.0, text=json.dumps({"v": 1}), size_pt=1.0, hidden=True,
                                  list_name=MARCA))
    executar(viewport, _comando_adicionar(comp))
    return comp, avisos


def _texto_escala(escalas):
    vals = sorted({float(v) for v in (escalas.values() if isinstance(escalas, dict) else escalas)})
    if not vals:
        return ""
    return "1:%g" % vals[0] if len(vals) == 1 else "INDICADAS"


def _resolver_tokens(textos, esc_txt, hoja, total):
    for t in textos:
        t.text = t.text.replace("{escala}", esc_txt).replace("{hoja}", str(hoja)).replace("{total}", str(total))


def aplicar_carimbo(viewport, comp, car, nome=None, numero=None, reorganizar=True, sessao=None):
    """Troca o carimbo de uma folha existente (nativo, importado ou nenhum). Um passo de desfazer."""
    avisos = []
    cajetin, shapes, textos = None, [], []
    nome = nome or comp.name
    numero = numero or "L-01"
    if car.get("modo") == "nativo":
        cajetin = montar_cajetin(comp, dict(car, numero=numero))
    elif car.get("modo") == "importado" and car.get("arquivo"):
        valores = valores_campos(car, nome, numero, "")
        shapes, textos, _w, _h, girados = carimbo_importado(car["arquivo"], valores,
                                                           float(car.get("largura_import") or 0.0) or None, comp,
                                                           bool(car.get("colorido")))
        if girados:
            avisos.append("%d texto(s) girado(s) do carimbo foram ignorados." % girados)
    _resolver_tokens(textos, _texto_escala([f.scale_n for f in comp.frames]),
                     viewport.scene.compositions.index(comp) + 1 if comp in viewport.scene.compositions else 1,
                     len(viewport.scene.compositions))
    executar(viewport, _comando_carimbo(comp, cajetin, shapes, textos))
    if reorganizar and comp.frames:
        avisos += reorganizar_vistas(viewport, comp, sessao=sessao)
    return avisos


def mostrar_no_compositor(janela, comp):
    """Abre o compositor da janela principal na folha ``comp``."""
    cw = janela._ensure_composer()
    cw._reload_comp_combo()
    scene = cw._scene()
    try:
        cw.comp_combo.setCurrentIndex(scene.compositions.index(comp))
    except Exception:
        cw.comp = comp
    try:
        cw._rebuild_canvas()
    except Exception:
        pass
    try:
        janela._refresh_sheet_tabs()
    except Exception:
        pass
    try:
        cw.show()
        cw.raise_()
    except Exception:
        pass
    return cw


# ---------------------------------------------------------------------------------------------- reorganizar vistas
def _altura_reserva(comp):
    pw, ph = comp.page_size_mm()
    m = float(comp.margin_mm)
    if comp.cajetin is not None:
        return float(comp.cajetin.h_mm) + 4.0
    ys = [min(s.y_mm, s.y_mm + s.h_mm) for s in comp.shapes if getattr(s, "group_id", "") == GRUPO_CARIMBO]
    ys += [t.y_mm for t in comp.texts if getattr(t, "group_id", "") == GRUPO_CARIMBO]
    return (ph - m - min(ys) + 4.0) if ys else 0.0


def reorganizar_vistas(viewport, comp, sessao=None, alvo="tub", selecao=None):
    """Refaz a grade das janelas (posição, tamanho e escala automática) respeitando o carimbo atual."""
    from core.history import Command
    quadros = [f for f in comp.frames if f.cam_yaw is not None]
    if not quadros:
        return []
    pw, ph = comp.page_size_mm()
    m, gap = float(comp.margin_mm), 4.0
    lim = limites(viewport.scene, alvo, selecao)
    cols, linhas = _grade(len(quadros), pw > ph)
    zx0, zy0, zx1 = m + gap, m + gap, pw - m - gap
    zy1 = ph - m - gap - _altura_reserva(comp)
    cw, ch = (zx1 - zx0) / cols, (zy1 - zy0) / linhas
    titulos = any(f.show_title for f in quadros)
    fw, fh = cw - gap, ch - gap - (TITULO_H if titulos else 0.0)
    if fw < 40 or fh < 30:
        return ["O carimbo ocupa espaço demais: as janelas não cabem. Reduza o carimbo ou use um formato maior."]
    novos = []
    for i, f in enumerate(quadros):
        r, c = divmod(i, cols)
        esc = f.scale_n
        if lim is not None:
            wm, hm = extensao_vista(lim[0], lim[1], math.degrees(f.cam_yaw), math.degrees(f.cam_pitch))
            esc = escala_para(wm, hm, fw, fh)
        novos.append((zx0 + c * cw + gap / 2.0, zy0 + r * ch + gap / 2.0, fw, fh, esc))

    class _Reflow(Command):
        def do(self, sc) -> None:
            self.antes = [(f.x_mm, f.y_mm, f.w_mm, f.h_mm, f.scale_n) for f in quadros]
            self.tags = list(comp.texts)
            for f, (x, y, w, h, e) in zip(quadros, novos):
                f.x_mm, f.y_mm, f.w_mm, f.h_mm, f.scale_n = x, y, w, h, e
            if any(getattr(t, "group_id", "") == GRUPO_TAGS for t in comp.texts):
                comp.texts[:] = [t for t in comp.texts if getattr(t, "group_id", "") != GRUPO_TAGS] + \
                                etiquetas_tags(comp, sessao)
            sc.version += 1

        def undo(self, sc) -> None:
            for f, a in zip(quadros, self.antes):
                f.x_mm, f.y_mm, f.w_mm, f.h_mm, f.scale_n = a
            comp.texts[:] = self.tags
            sc.version += 1
    executar(viewport, _Reflow())
    return []


# ---------------------------------------------------------------------------------------------- tags nas vistas
GRUPO_TAGS = "ptc_tags"


def _projetor(frame):
    """Mundo (m) → papel (mm) através da janela ``frame``."""
    import numpy as np
    from PySide6.QtGui import QVector3D
    from core.camera import OrbitCamera
    from core.composition import frame_page_projector, ortho_distance_for_height
    from core.hlr import _to_cam, camera_basis
    cam = OrbitCamera()
    t = frame.cam_target
    cam.target = QVector3D(*t) if not hasattr(t, "x") else t
    cam.yaw, cam.pitch = float(frame.cam_yaw), float(frame.cam_pitch)
    cam.up = QVector3D(0.0, 0.0, 1.0)
    w_px, h_px = frame.render_px()
    cam.aspect = w_px / h_px
    cam.perspective = False
    cam.distance = ortho_distance_for_height(frame.model_height_m(), cam.fov_deg)
    e, r, u, f = camera_basis(cam)
    local = frame_page_projector(frame, cam)

    def to_page(p):
        c = _to_cam(np.asarray([p], dtype=np.float64), e, r, u, f)[0]
        px, py = local(float(c[0]), float(c[1]), float(c[2]))
        return frame.x_mm + px, frame.y_mm + py
    return to_page


def _pontos_tag(sessao):
    """[(tag, (x, y, z) em m, nível)] — linhas, equipamentos, instrumentos e válvulas com tag."""
    from . import modelo as M
    out = []
    if sessao is None:
        return out
    for _g, l in sessao.linhas_cache():
        P = [tuple(p) for p in l["pontos"]]
        if len(P) < 2:
            continue
        i = max(range(len(P) - 1), key=lambda k: M.vlen(M.sub(P[k + 1], P[k])))
        mid = M.add(P[i], M.mul(M.sub(P[i + 1], P[i]), 0.5))
        out.append((l["tag"], tuple(c * 0.001 for c in mid), 0))
        for it in l.get("itens", []):
            if it.get("tag") and it["seg"] < len(P) - 1:
                ax = M.unit(M.sub(P[it["seg"] + 1], P[it["seg"]]))
                q = M.add(P[it["seg"]], M.mul(ax, it["pos"]))
                out.append((it["tag"], tuple(c * 0.001 for c in q), 1))
    for _g, e in sessao.equips_cache():
        if e.get("tag"):
            out.append((e["tag"], (e["x"] * 0.001, e["y"] * 0.001, (e["z"] + float(e.get("altura", 0.0)) * 0.5) * 0.001), 0))
    return out


def etiquetas_tags(comp, sessao):
    """TextoItem das tags sobre cada janela (posição calculada pela projeção da própria janela)."""
    from core.composition import TextoItem
    pts = _pontos_tag(sessao)
    out = []
    for fr in comp.frames:
        if fr.cam_yaw is None:
            continue
        proj = _projetor(fr)
        usados = []
        for tag, p, nivel in pts:
            x, y = proj(p)
            if not (fr.x_mm + 1 < x < fr.x_mm + fr.w_mm - 1 and fr.y_mm + 1 < y < fr.y_mm + fr.h_mm - 1):
                continue
            w = max(8.0, len(tag) * 1.6 + 1.5)
            yy = y - 5.0 - 3.0 * nivel
            for (ux, uy) in usados:                       # evita sobrepor etiquetas
                if abs(ux - x) < w and abs(uy - yy) < 3.2:
                    yy = uy - 3.4
            usados.append((x, yy))
            out.append(TextoItem(x_mm=x - w / 2.0, y_mm=yy, w_mm=w, text=tag, size_pt=6.0, align="center",
                                 bold=nivel == 0, bg_color="#ffffff", bg_opacity=0.85, color=PRETO,
                                 frame_uid=fr.uid, follow=True, group_id=GRUPO_TAGS, list_name="Tag · %s" % tag))
    return out


# ---------------------------------------------------------------------------------------------- gizmos de outros plugins
def silenciar_gizmos(viewport):
    """O cubo/gizmo de navegação de outros plugins não deve sair nas pranchas (renderizações em QImage)."""
    try:
        from PySide6.QtGui import QImage
        lista = viewport._ext_overlays
        for i, f in enumerate(list(lista)):
            if "navorbit" in str(getattr(f, "__module__", "")) and not getattr(f, "_ptc_wrap", False):
                def w(*a, _f=f, **k):
                    p = a[-1] if a else None
                    try:
                        if isinstance(p.device(), QImage):
                            return None
                    except Exception:
                        pass
                    return _f(*a, **k)
                w._ptc_wrap = True
                lista[i] = w
    except Exception:
        pass
