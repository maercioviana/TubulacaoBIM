# SPDX-License-Identifier: GPL-3.0-or-later
"""Cola entre o modelo (dict em mm) e os objetos do IngeTrazo (Mesh, Group, comandos)."""
from __future__ import annotations

import copy
import logging
import math

from PySide6.QtGui import QVector3D

from . import EXT_VERSION, KEY
from . import modelo as M
from . import tabelas as T

log = logging.getLogger("ingetrazo.plugins.tubulacao_industrial")
ESCALA = 0.001          # mm -> m


# ------------------------------------------------------------------ dados na cena
def is_linha(group) -> bool:
    ext = getattr(group, "ext", None)
    blk = ext.get(KEY) if isinstance(ext, dict) else None
    return isinstance(blk, dict) and isinstance(blk.get("linha"), dict)


def dados(group):
    """Cópia profunda do dict da linha guardado no grupo (ou None)."""
    ext = getattr(group, "ext", None)
    blk = ext.get(KEY) if isinstance(ext, dict) else None
    if not isinstance(blk, dict) or not isinstance(blk.get("linha"), dict):
        return None
    if blk["linha"].get("modelos"):
        from . import meus
        meus.registrar_embutidos(blk["linha"]["modelos"].values())
    l = M.preencher(copy.deepcopy(blk["linha"]))
    tr = _transformada(group, blk)
    if tr is not None:
        l["pontos"] = [list(tr.ponto(p)) for p in l["pontos"]]
        for r in l.get("ramais", []):
            r["dir"] = list(tr.dir(r["dir"]))
    return l


def iter_groups(scene):
    stack = list(reversed(list(getattr(scene, "groups", []) or [])))
    while stack:
        g = stack.pop()
        yield g
        stack.extend(reversed(list(getattr(g, "children", None) or [])))


def linhas_da_cena(scene):
    return [(g, dados(g)) for g in iter_groups(scene) if is_linha(g)]


def tag_livre(scene, prefixo="L-"):
    usados = {d["tag"] for _, d in linhas_da_cena(scene)}
    n = 1
    while "%s%03d" % (prefixo, n) in usados:
        n += 1
    return "%s%03d" % (prefixo, n)


# ------------------------------------------------------------------ geometria
def _qv(p):
    return QVector3D(p[0] * ESCALA, p[1] * ESCALA, p[2] * ESCALA)


def montar_mesh(malha):
    from core.mesh import Mesh
    mesh = Mesh()
    objs = []
    for pts, buracos, cor in malha.f:
        try:
            if buracos:
                f = mesh.add_face([_qv(p) for p in pts], [[_qv(p) for p in h] for h in buracos])
            else:
                f = mesh.add_face([_qv(p) for p in pts])
        except Exception:
            f = None
        if f is not None:
            try:
                f.attrs["color"] = (cor[0], cor[1], cor[2], 1.0)
            except Exception:
                pass
        objs.append(f)
    if getattr(malha, "macia", False):
        from formats.fuse import soften_smooth_edges
        soften_smooth_edges(mesh, cos_threshold=0.82)
    for i, j in malha.suave:
        fi, fj = objs[i], objs[j]
        if fi is None or fj is None:
            continue
        for ed in mesh.edges:
            if len(ed.faces) == 2 and ((ed.faces[0] is fi and ed.faces[1] is fj) or
                                       (ed.faces[0] is fj and ed.faces[1] is fi)):
                ed.soft = True
    return mesh


def partes(l):
    """Tudo o que um grupo de linha precisa: malha, nome, ifc, ext."""
    M.preencher(l)
    from . import meus
    meus.incorporar(l)
    analise = M.analisar(l)
    malha = M.construir(l, analise)
    sv = T.SERVICOS.get(l["servico"], T.SERVICOS["GENERICO"])
    mesh = montar_mesh(malha)
    return {"mesh": mesh, "name": "%s · %s" % (l["tag"], sv["nome"]),
            "ifc": {"class": "IfcPipeSegment", "name": l["tag"]},
            "ext": {KEY: {"v": EXT_VERSION, "linha": copy.deepcopy(l), "ref": _gravar_refs(mesh)}},
            "avisos": analise["avisos"], "analise": analise}


def make_group(p, layer=None):
    from core.group import Group
    g = Group(mesh=p["mesh"], name=p["name"])
    g.component = False
    g.ifc = dict(p["ifc"])
    g.ext = copy.deepcopy(p["ext"])
    if layer:
        g.layer = layer
    return g


# ------------------------------------------------------------------ comandos
def _base():
    from core.history import Command
    return Command


class RebuildLineaCommand(_base()):
    """Troca malha, nome e parâmetros do grupo; desfazer devolve tudo."""

    def __init__(self, group, p, selecionar=True):
        self.group, self.p, self.sel, self._antes = group, p, selecionar, None

    def _aplicar(self, scene, mesh, name, ifc, ext):
        g = self.group
        g.mesh, g.name = mesh, name
        g.ifc = copy.deepcopy(ifc)
        g.ext = copy.deepcopy(ext)
        try:
            from core.history import _dirty_group_chunks
            _dirty_group_chunks(scene)
        except Exception:
            pass
        sel = getattr(scene, "selection", None)
        if sel is not None and self.sel:
            sel.clear()
            sel.add(g)
        scene.version += 1

    def do(self, scene):
        g = self.group
        if self._antes is None:
            self._antes = (g.mesh, g.name, copy.deepcopy(g.ifc), copy.deepcopy(g.ext))
        p = self.p
        self._aplicar(scene, p["mesh"], p["name"], p["ifc"], p["ext"])

    def undo(self, scene):
        self._aplicar(scene, *self._antes)


def cmd_inserir(group, extra=None):
    from core.history import CompoundCommand, InsertGroupCommand
    return CompoundCommand([InsertGroupCommand(group)] + list(extra or []))


def cmd_rebuild(group, p, selecionar=True):
    return RebuildLineaCommand(group, p, selecionar)


def cmd_varios(cmds):
    from core.history import CompoundCommand
    return CompoundCommand(list(cmds))


def executar(viewport, comando):
    """Executa pelo histórico (um passo de desfazer). Devolve texto de erro ou None."""
    h = viewport.history
    h.execute(comando)
    err = getattr(h, "last_error", None)
    if err:
        return str(err)
    notify = getattr(viewport, "notify_scene_changed", None)
    if callable(notify):
        notify()
    viewport.update()
    return None


def selecionadas(scene):
    """Grupos de linha dentro da seleção atual."""
    out = []
    sel = getattr(scene, "selection", None)
    for item in list(sel) if sel is not None else []:
        g = getattr(item, "owner", None) or item
        if is_linha(g) and g not in out:
            out.append(g)
    return out


# ------------------------------------------------------------------ equipamentos
def is_equip(group) -> bool:
    ext = getattr(group, "ext", None)
    blk = ext.get(KEY) if isinstance(ext, dict) else None
    return isinstance(blk, dict) and isinstance(blk.get("eq"), dict)


def dados_eq(group):
    """Cópia profunda do dict do equipamento (ou None)."""
    ext = getattr(group, "ext", None)
    blk = ext.get(KEY) if isinstance(ext, dict) else None
    if not isinstance(blk, dict) or not isinstance(blk.get("eq"), dict):
        return None
    from . import equip as E
    if blk["eq"].get("modelo"):
        from . import meus
        meus.registrar_embutidos([blk["eq"]["modelo"]])
    eq = E.preencher(copy.deepcopy(blk["eq"]))
    tr = _transformada(group, blk)
    if tr is not None:
        o0 = (eq["x"], eq["y"], eq["z"])
        o1 = tr.ponto(o0)
        d0 = (math.cos(math.radians(eq["yaw"])), math.sin(math.radians(eq["yaw"])), 0.0)
        d1 = tr.dir(d0)
        eq["x"], eq["y"], eq["z"] = o1
        eq["yaw"] = math.degrees(math.atan2(d1[1], d1[0])) % 360.0
        for b in eq.get("bocais", []):
            b["pos"] = list(tr.ponto(b["pos"]))
            b["dir"] = list(tr.dir(b["dir"]))
        if "altura" in eq:
            eq["altura"] = float(eq["altura"]) + (o1[2] - o0[2])
    return eq


def equips_da_cena(scene):
    return [(g, dados_eq(g)) for g in iter_groups(scene) if is_equip(g)]


def tag_livre_eq(scene, pref):
    usados = {d["tag"] for _, d in equips_da_cena(scene)}
    n = 101
    while "%s-%d" % (pref, n) in usados:
        n += 1
    return "%s-%d" % (pref, n)


def partes_eq(eq):
    """malha, nome, ifc e ext (com bocais calculados) de um equipamento."""
    from . import equip as E
    E.preencher(eq)
    r = E.construir(eq)
    gravar = copy.deepcopy(eq)
    gravar["bocais"] = [dict(nome=b["nome"], desc=b["desc"], pos=[float(c) for c in b["pos"]],
                             dir=[float(c) for c in b["dir"]], nps=b["nps"], dn=b["dn"], de=b["de"],
                             classe=b["classe"], row=b["row"], tag=b.get("tag", ""),
                             **{k: b[k] for k in ("spec", "servico") if k in b}) for b in r["bocais"]]
    gravar["altura"] = float(r["altura"])
    mesh = montar_mesh(r["malha"])
    return {"mesh": mesh, "name": E.nome_equip(eq),
            "ifc": {"class": E.IFC.get(eq["tipo"], "IfcBuildingElementProxy"), "name": eq["tag"] or eq["tipo"]},
            "ext": {KEY: {"v": EXT_VERSION, "eq": gravar, "ref": _gravar_refs(mesh)}}, "avisos": []}


def selecionados_eq(scene):
    out = []
    sel = getattr(scene, "selection", None)
    for item in list(sel) if sel is not None else []:
        g = getattr(item, "owner", None) or item
        if is_equip(g) and g not in out:
            out.append(g)
    return out


# ------------------------------------------------------------------ acompanhar mover / girar / escalar o grupo
# O Move/Rotate/Scale do IngeTrazo desloca os VÉRTICES do grupo. Os dados do plugin (pontos da linha, bocais,
# posição do equipamento…) ficam em ext; por isso gravamos 3 vértices de referência (índice + posição) e, a cada
# leitura, calculamos a transformação rígida entre a posição gravada e a atual e a aplicamos aos dados. Assim tags,
# balões, etiquetas, setas, suportes, bocais e peças acompanham o grupo em QUALQUER eixo (e desfazer também funciona).
def _vertices(mesh):
    try:
        vs = mesh.vertices
        return vs if hasattr(vs, "__getitem__") else list(vs)
    except Exception:
        return []


def _gravar_refs(mesh):
    vs = _vertices(mesh)
    n = len(vs)
    if n < 3:
        return None
    pos = [(v.position.x() * 1000.0, v.position.y() * 1000.0, v.position.z() * 1000.0) for v in vs]
    i0 = 0
    a = pos[0]

    def d2(p, q):
        return (p[0] - q[0]) ** 2 + (p[1] - q[1]) ** 2 + (p[2] - q[2]) ** 2
    i1 = max(range(n), key=lambda k: d2(pos[k], a))
    b = pos[i1]
    ex = M.unit(M.sub(b, a))

    def perp(k):
        w = M.sub(pos[k], a)
        w = M.sub(w, M.mul(ex, M.dot(w, ex)))
        return M.dot(w, w)
    i2 = max(range(n), key=perp)
    return {"i": [i0, i1, i2], "p": [list(pos[i0]), list(pos[i1]), list(pos[i2])], "n": n}


def _refs_atuais(group, ref):
    vs = _vertices(group.mesh)
    try:
        if len(vs) != ref.get("n", len(vs)):
            return None                       # a malha foi editada: não dá para confiar nas referências
        out = []
        for i in ref["i"]:
            q = vs[i].position
            out.append((q.x() * 1000.0, q.y() * 1000.0, q.z() * 1000.0))
        return out
    except Exception:
        return None


def assinatura(group):
    """Posição atual das referências (para invalidar caches quando o grupo é movido)."""
    ext = getattr(group, "ext", None)
    blk = ext.get(KEY) if isinstance(ext, dict) else None
    ref = blk.get("ref") if isinstance(blk, dict) else None
    if not ref:
        return None
    cur = _refs_atuais(group, ref)
    if cur is None:
        return None
    return tuple(round(c, 2) for p in cur for c in p)


def chave(group):
    return (group.ext, assinatura(group))


def mudou(chave_antiga, group):
    return chave_antiga[0] is not group.ext or chave_antiga[1] != assinatura(group)


class _Transf:
    def __init__(self, a0, s, fa, fb, b0):
        self.a0, self.s, self.fa, self.fb, self.b0 = a0, s, fa, fb, b0

    def dir(self, v):
        if self.fa is None:
            return tuple(v)
        c = [M.dot(self.fa[k], v) for k in range(3)]
        return tuple(sum(self.fb[k][j] * c[k] for k in range(3)) for j in range(3))

    def ponto(self, p):
        w = M.sub(tuple(p), self.a0)
        r = self.dir(w)
        return M.add(self.b0, M.mul(r, self.s))


def _frame(p0, p1, p2):
    e1 = M.unit(M.sub(p1, p0))
    e3 = M.cross(e1, M.sub(p2, p0))
    if M.vlen(e3) < 1e-9:
        return None
    e3 = M.unit(e3)
    return (e1, M.cross(e3, e1), e3)


def _transformada(group, blk):
    ref = blk.get("ref") if isinstance(blk, dict) else None
    if not ref:
        return None
    A = [tuple(p) for p in ref["p"]]
    B = _refs_atuais(group, ref)
    if B is None:
        return None
    if all(M.vlen(M.sub(B[k], A[k])) < 0.05 for k in range(3)):
        return None                           # não se moveu
    la, lb = M.vlen(M.sub(A[1], A[0])), M.vlen(M.sub(B[1], B[0]))
    if la < 1e-6:
        return _Transf(A[0], 1.0, None, None, B[0])
    s = lb / la
    if abs(s - 1.0) < 0.002:
        s = 1.0
    la2, lb2 = M.vlen(M.sub(A[2], A[0])), M.vlen(M.sub(B[2], B[0]))
    if la2 > 1e-6 and abs(lb2 / la2 - s) > 0.02 * max(s, 1.0):
        return None                           # deformação irregular (malha editada): ignora
    fa, fb = _frame(*A), _frame(*B)
    if fa is None or fb is None:
        return _Transf(A[0], s, None, None, B[0])
    return _Transf(A[0], s, fa, fb, B[0])
