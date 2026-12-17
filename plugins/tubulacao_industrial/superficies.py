# SPDX-License-Identifier: GPL-3.0-or-later
"""Consulta à construção (pisos, lajes, vigas, pilares e paredes) para ancorar os suportes.

Lê as faces dos grupos do desenho (exceto as tubulações/equipamentos deste plugin e o boneco de escala) e responde:
  • piso mais próximo ABAIXO de um ponto (ou o nível 0, z = 0);
  • laje/viga mais próxima ACIMA;
  • parede/pilar mais próximo NA LATERAL.
Tudo em mm. ``Indice`` guarda as faces em cache e só é refeito quando a cena muda.
"""
from __future__ import annotations

import math

from . import host

IGNORAR = ("engenheiro", "engineer")
KIND_IFC = {"ifcslab": "laje", "ifcbeam": "viga", "ifccolumn": "pilar", "ifcwall": "parede",
            "ifcwallstandardcase": "parede", "ifcfooting": "fundação", "ifcrailing": "guarda-corpo",
            "ifcstair": "escada", "ifcroof": "cobertura"}


def _newell(pts):
    nx = ny = nz = 0.0
    n = len(pts)
    for i in range(n):
        a, b = pts[i], pts[(i + 1) % n]
        nx += (a[1] - b[1]) * (a[2] + b[2])
        ny += (a[2] - b[2]) * (a[0] + b[0])
        nz += (a[0] - b[0]) * (a[1] + b[1])
    m = math.sqrt(nx * nx + ny * ny + nz * nz)
    return (nx / m, ny / m, nz / m) if m > 1e-9 else None


def _dentro_2d(pt, poly):
    """Ponto em polígono (2D, regra par-ímpar)."""
    x, y = pt
    dentro = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi:
            dentro = not dentro
        j = i
    return dentro


class Indice:
    def __init__(self, scene):
        self.scene = scene
        self.chave = None
        self.faces = []

    def _chave(self):
        return (getattr(self.scene, "version", 0), len(getattr(self.scene, "groups", []) or []))

    def atualizar(self):
        ch = self._chave()
        if ch == self.chave:
            return
        self.chave = ch
        self.faces = []
        try:
            self._construir()
        except Exception:
            self.faces = []

    def _construir(self):
        from PySide6.QtGui import QMatrix4x4
        pilha = [(g, None) for g in list(getattr(self.scene, "groups", []) or [])]
        while pilha:
            g, pai = pilha.pop()
            if getattr(g, "hidden", False) or host.is_linha(g) or host.is_equip(g):
                continue
            nome = str(getattr(g, "name", "") or "")
            xf = getattr(g, "xform", None)
            tot = pai
            if xf is not None:
                tot = xf if pai is None else QMatrix4x4(pai * xf)
            for ch in list(getattr(g, "children", None) or []):
                pilha.append((ch, tot))
            if nome.strip().lower() in IGNORAR:
                continue
            mesh = getattr(g, "mesh", None)
            if mesh is None:
                continue
            ifc = getattr(g, "ifc", None)
            cls = str((ifc or {}).get("class", "")).lower() if isinstance(ifc, dict) else ""
            for f in list(getattr(mesh, "faces", []) or []):
                try:
                    vs = list(f.vertices)
                except Exception:
                    continue
                if len(vs) < 3:
                    continue
                if tot is not None:
                    vs = [tot.map(v) for v in vs]
                pts = [(v.x() * 1000.0, v.y() * 1000.0, v.z() * 1000.0) for v in vs]
                n = _newell(pts)
                if n is None:
                    continue
                self.faces.append(dict(p=pts, n=n, nome=nome, cls=cls,
                                       bb=(min(p[0] for p in pts), max(p[0] for p in pts), min(p[1] for p in pts),
                                           max(p[1] for p in pts), min(p[2] for p in pts), max(p[2] for p in pts))))

    # ------------------------------------------------------------------ consultas
    @staticmethod
    def _tipo(f, orient):
        k = KIND_IFC.get(f["cls"])
        if k:
            return k
        return {"cima": "piso", "baixo": "laje/viga", "lado": "parede/pilar"}[orient]

    def _vertical(self, p, para_cima):
        """Faces atingidas por um raio vertical a partir de p. -> [(z, face)] por proximidade."""
        out = []
        for f in self.faces:
            nz = f["n"][2]
            if para_cima and nz > -0.5:
                continue
            if not para_cima and nz < 0.5:
                continue
            bb = f["bb"]
            if not (bb[0] - 1 <= p[0] <= bb[1] + 1 and bb[2] - 1 <= p[1] <= bb[3] + 1):
                continue
            if not _dentro_2d((p[0], p[1]), [(q[0], q[1]) for q in f["p"]]):
                continue
            x0, y0, z0 = f["p"][0]
            nx, ny, nzz = f["n"]
            z = z0 - (nx * (p[0] - x0) + ny * (p[1] - y0)) / nzz
            out.append((z, f))
        return out

    def _lateral(self, p, d, ro):
        """Parede mais próxima ao longo de d (horizontal, unitário). -> (dist_do_eixo, face) ou None."""
        melhor = None
        for f in self.faces:
            n = f["n"]
            if abs(n[2]) > 0.35:
                continue
            dn = d[0] * n[0] + d[1] * n[1]
            if dn > -0.2:
                continue
            x0, y0, z0 = f["p"][0]
            t = ((x0 - p[0]) * n[0] + (y0 - p[1]) * n[1] + (z0 - p[2]) * n[2]) / (d[0] * n[0] + d[1] * n[1])
            if t <= ro + 1 or t > 15000:
                continue
            h = (p[0] + d[0] * t, p[1] + d[1] * t, p[2])
            bb = f["bb"]
            if not (bb[0] - 2 <= h[0] <= bb[1] + 2 and bb[2] - 2 <= h[1] <= bb[3] + 2 and bb[4] - 2 <= h[2] <= bb[5] + 2):
                continue
            # projeta no plano dominante
            if abs(n[0]) >= abs(n[1]):
                poly = [(q[1], q[2]) for q in f["p"]]
                pt = (h[1], h[2])
            else:
                poly = [(q[0], q[2]) for q in f["p"]]
                pt = (h[0], h[2])
            if not _dentro_2d(pt, poly):
                continue
            if melhor is None or t < melhor[0]:
                melhor = (t, f)
        return melhor

    def candidatos(self, p, ro, ax, tipo):
        """Lista de alvos de fixação ordenada por proximidade.
        Cada alvo: dict(kind, nome, dist, dir, z, desc)."""
        self.atualizar()
        piso_tipo = tipo in ("SHOE", "GUIDE", "ANCHOR")
        out = []
        if piso_tipo:
            for z, f in self._vertical(p, False):
                if z <= p[2] - ro - 5:
                    out.append(dict(kind="piso", z=z, dist=p[2] - z, dir=(0, 0, -1), nome=f["nome"],
                                    rotulo=self._tipo(f, "cima"), f=f))
            out.sort(key=lambda c: c["dist"])
            if p[2] - ro - 5 > 0 and not any(abs(c["z"]) < 1.0 for c in out):
                out.append(dict(kind="nivel0", z=0.0, dist=p[2], dir=(0, 0, -1), nome="Nível 0", rotulo="Nível 0 (z = 0)",
                                f=None))
            out.sort(key=lambda c: c["dist"])
            return out
        vert = abs(ax[2]) > 0.9
        if not vert:
            for z, f in self._vertical(p, True):
                if p[2] + ro + 5 <= z <= p[2] + 6000.0:
                    out.append(dict(kind="laje", z=z, dist=z - p[2], dir=(0, 0, 1), nome=f["nome"],
                                    rotulo=self._tipo(f, "baixo"), f=f))
        if vert:
            dirs = [(math.cos(a * math.pi / 4), math.sin(a * math.pi / 4), 0.0) for a in range(8)]
        else:
            lat = (ax[1] * 1.0 - 0.0, -ax[0] * 1.0, 0.0)          # horizontal ⟂ ao eixo (ax × z)
            n = math.hypot(lat[0], lat[1])
            dirs = []
            if n > 1e-6:
                lat = (lat[0] / n, lat[1] / n, 0.0)
                dirs = [lat, (-lat[0], -lat[1], 0.0)]
        for d in dirs:
            r = self._lateral(p, d, ro)
            if r and r[0] <= 3000.0 + ro:                 # braço lateral de no máximo ~3 m
                t, f = r
                out.append(dict(kind="parede", z=None, dist=t, dir=d, nome=f["nome"], rotulo=self._tipo(f, "lado"), f=f))
        out.sort(key=lambda c: c["dist"])
        return out


def escolher(cands, modo, idx):
    """Aplica o modo escolhido pelo usuário e o índice de ciclagem. -> candidato ou None."""
    if modo == "nivel0":
        base = [c for c in cands if c["kind"] == "nivel0"] or [dict(kind="nivel0", z=0.0, dist=None, dir=(0, 0, -1),
                                                                 nome="Nível 0", rotulo="Nível 0 (z = 0)", f=None)]
    elif modo == "piso":
        base = [c for c in cands if c["kind"] in ("piso", "nivel0")] or cands
    elif modo == "laje":
        base = [c for c in cands if c["kind"] == "laje"] or cands
    elif modo == "parede":
        base = [c for c in cands if c["kind"] == "parede"] or cands
    else:
        base = cands
    if not base:
        return None
    return base[int(idx) % len(base)]


def alvo_suporte(indice, p, ro, ax, tipo, modo="auto", idx=0, manual=None):
    """Resolve onde o suporte se fixa. -> dict(alt, giro, alvo, kind, n) em mm/graus.
    p = centro do tubo (mm); ro = raio do tubo; ax = eixo do tubo (unitário)."""
    piso_tipo = tipo in ("SHOE", "GUIDE", "ANCHOR")
    if modo == "manual":
        return dict(alt=float(manual or 300.0), giro=0.0, alvo="Altura manual", kind="manual", n=0)
    cands = indice.candidatos(p, ro, ax, tipo) if indice is not None else []
    if piso_tipo and not cands:
        cands = [dict(kind="nivel0", z=0.0, dist=p[2], dir=(0, 0, -1), nome="Nível 0", rotulo="Nível 0 (z = 0)", f=None)]
    c = escolher(cands, modo, idx)
    if c is None:
        return dict(alt=float(manual or 400.0), giro=0.0, alvo="Sem construção por perto — altura padrão", kind="nenhum",
                    n=0)
    nome = c["rotulo"] + ((" “%s”" % c["nome"]) if c.get("nome") and c["kind"] != "nivel0" else "")
    if piso_tipo:
        zf = c["z"]
        alt = max(40.0, p[2] - ro - 12.0 - zf)
        return dict(alt=alt, giro=0.0, alvo="%s (z = %.2f m)" % (nome, zf / 1000.0), kind=c["kind"], n=len(cands))
    d = c["dir"]
    dist = c["dist"] if c["dist"] is not None else 500.0
    alt = max(40.0, dist - ro * 1.14 - 10.0)
    # giro do atuador/braço em torno do eixo do tubo, apontando para a fixação
    b = (0.0, 0.0, 1.0) if abs(ax[2]) < 0.9 else (1.0, 0.0, 0.0)
    dp = b[0] * ax[0] + b[1] * ax[1] + b[2] * ax[2]
    bb = (b[0] - ax[0] * dp, b[1] - ax[1] * dp, b[2] - ax[2] * dp)
    nb = math.sqrt(sum(x * x for x in bb)) or 1.0
    bb = tuple(x / nb for x in bb)
    cc = (ax[1] * bb[2] - ax[2] * bb[1], ax[2] * bb[0] - ax[0] * bb[2], ax[0] * bb[1] - ax[1] * bb[0])
    giro = math.degrees(math.atan2(sum(d[i] * cc[i] for i in range(3)), sum(d[i] * bb[i] for i in range(3))))
    return dict(alt=alt, giro=giro % 360.0, alvo="%s (a %.2f m)" % (nome, dist / 1000.0), kind=c["kind"], n=len(cands))
