# SPDX-License-Identifier: GPL-3.0-or-later
"""Modelos 3D (arquivo ou desenho) -> triângulos em mm, no formato da biblioteca: (p0, p1, p2, cor).

O STEP é lido pelo gmsh num processo separado: um arquivo ruim pode derrubar o leitor, nunca o programa."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

MAX_BYTES = 60 * 1024 * 1024
MAX_TRI = 200_000                     # o mesmo teto de meus.MAX_TRI (este módulo roda sem o plugin)
TEMPO_STEP = 180
EXTENSOES = (".step", ".stp", ".stl", ".obj", ".glb", ".gltf", ".dae")
COM_UNIDADE = (".stl", ".obj")        # formatos que não dizem a unidade
UNIDADES = {"mm": 1.0, "cm": 10.0, "m": 1000.0, "pol": 25.4}


def _excesso(n):
    if n > MAX_TRI:
        raise ValueError("o modelo tem triângulos demais (%d; o limite é %d). Simplifique-o antes de importar."
                         % (n, MAX_TRI))


def de_faces(pares):
    """[(face, atributos)] do programa (m) -> triângulos em mm."""
    from formats.meshexport import export_triangles
    tris = []
    for face, attrs in pares:
        cor = (attrs or {}).get("color")
        cor = tuple(cor[:3]) if cor else None
        for t in export_triangles(face):
            tris.append(tuple((p.x() * 1000.0, p.y() * 1000.0, p.z() * 1000.0) for p in t) + (cor,))
        _excesso(len(tris))
    return tris


def da_cena(scene):
    from formats.meshexport import world_faces_painted
    return de_faces(world_faces_painted(scene))


def da_selecao(scene):
    """Faces e grupos selecionados no desenho -> triângulos em mm."""
    from formats.meshexport import _group_faces
    pares = []
    for it in list(getattr(scene, "selection", ()) or ()):
        if hasattr(it, "mesh"):
            pares.extend(_group_faces(it))
        elif hasattr(it, "triangulate"):
            pares.append((it, it.attrs))
    return de_faces(pares)


def ler(caminho, unidade="mm"):
    """Lê um arquivo 3D. ``unidade`` só vale para STL e OBJ. Levanta ValueError com mensagem para o usuário."""
    p = Path(caminho)
    ext = p.suffix.lower()
    if ext not in EXTENSOES:
        raise ValueError("formato não aceito: %s (use STEP, STL, OBJ, glTF ou COLLADA)" % (ext or "sem extensão"))
    if not p.is_file():
        raise ValueError("arquivo não encontrado: %s" % p)
    if p.stat().st_size > MAX_BYTES:
        raise ValueError("arquivo grande demais (limite de %d MB)" % (MAX_BYTES // 1048576))
    try:
        if ext in (".step", ".stp"):
            tris = _step(p)
        else:
            from core.scene import Scene
            cena = Scene()
            if ext == ".stl":
                from formats.stl import load_stl
                load_stl(cena, p, scale=UNIDADES[unidade] / 1000.0)
            elif ext == ".obj":
                from formats.obj import load_obj
                load_obj(cena, p, scale=UNIDADES[unidade] / 1000.0)
            elif ext == ".dae":
                from formats.dae import load_dae
                load_dae(cena, p)
            else:
                from formats.glb import load_glb
                load_glb(cena, p)
            tris = da_cena(cena)
    except ValueError:
        raise
    except Exception as e:                       # leitores de formato: qualquer defeito vira mensagem
        raise ValueError("não foi possível ler %s (%s: %s)" % (p.name, type(e).__name__, e)) from e
    if not tris:
        raise ValueError("o arquivo %s não tem superfícies" % p.name)
    return tris


def _step(p: Path):
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        shutil.copyfile(p, os.path.join(tmp, "m.step"))          # nome sem acentos para o leitor
        saida = os.path.join(tmp, "m.json")
        if getattr(sys, "frozen", False):
            cmd, cwd = [sys.executable, "--ler-step"], tmp
        else:
            cmd, cwd = [sys.executable, "-X", "utf8", os.path.abspath(__file__), "--ler-step"], tmp
        try:
            r = subprocess.run(cmd + ["m.step", "m.json"], cwd=cwd, timeout=TEMPO_STEP, capture_output=True,
                               creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        except subprocess.TimeoutExpired:
            raise ValueError("a leitura do STEP passou de %d s e foi interrompida" % TEMPO_STEP) from None
        if not os.path.isfile(saida):
            raise ValueError("o leitor de STEP não conseguiu abrir o arquivo (código %s)" % r.returncode)
        with open(saida, encoding="utf-8") as f:
            res = json.load(f)
    if "erro" in res:
        raise ValueError(res["erro"])
    return [((t[0], t[1], t[2]), (t[3], t[4], t[5]), (t[6], t[7], t[8]), tuple(t[9]) if t[9] else None)
            for t in res["tris"]]


def _malha_step(caminho):
    import math

    import gmsh
    gmsh.initialize(interruptible=False)
    try:
        gmsh.option.setNumber("General.Terminal", 0)
        gmsh.option.setString("Geometry.OCCTargetUnit", "MM")
        gmsh.model.occ.importShapes(caminho)
        gmsh.model.occ.synchronize()
        bb = gmsh.model.getBoundingBox(-1, -1)
        diag = math.dist(bb[:3], bb[3:])
        for k, v in (("Mesh.MeshSizeFromCurvature", 14), ("Mesh.MeshSizeMin", diag / 120),
                     ("Mesh.MeshSizeMax", diag / 8), ("Mesh.Algorithm", 6)):
            gmsh.option.setNumber(k, v)
        gmsh.model.mesh.generate(2)
        sentido, cor_vol = {}, {}
        for vol in gmsh.model.getEntities(3):
            cv = gmsh.model.getColor(*vol)
            for _d, s in gmsh.model.getBoundary([vol], combined=False, oriented=True):
                sentido[abs(s)] = 1 if s > 0 else -1          # normal para fora do sólido
                cor_vol[abs(s)] = cv
        nos, xyz, _ = gmsh.model.mesh.getNodes()
        pos = {int(n): (xyz[3 * i], xyz[3 * i + 1], xyz[3 * i + 2]) for i, n in enumerate(nos)}
        tris = []
        for _d, s in gmsh.model.getEntities(2):
            cor = gmsh.model.getColor(2, s)
            if not cor[3] or tuple(cor[:3]) == (0, 0, 255):
                cor = cor_vol.get(s, cor)
            cor = [round(x / 255.0, 3) for x in cor[:3]] if cor[3] and tuple(cor[:3]) != (0, 0, 255) else None
            tipos, _ids, ligas = gmsh.model.mesh.getElements(2, s)
            for tipo, liga in zip(tipos, ligas):
                if tipo != 2:                                    # só triângulos de 3 nós
                    continue
                for i in range(0, len(liga), 3):
                    a, b, c = (pos[int(n)] for n in liga[i:i + 3])
                    if sentido.get(s, 1) < 0:
                        b, c = c, b
                    tris.append([*map(float, a), *map(float, b), *map(float, c), cor])
            _excesso(len(tris))
        return tris
    finally:
        gmsh.finalize()


def ler_step_filho(entrada: str, saida: str) -> int:
    """Corpo do processo separado (``--ler-step entrada saída``)."""
    try:
        res = {"tris": _malha_step(entrada)}
    except ValueError as e:
        res = {"erro": str(e)}
    except Exception as e:
        res = {"erro": "o arquivo STEP não pôde ser convertido (%s)" % e}
    with open(saida, "w", encoding="utf-8") as f:
        json.dump(res, f)
    return 0


if __name__ == "__main__" and sys.argv[1:2] == ["--ler-step"]:
    os._exit(ler_step_filho(*sys.argv[2:4]))
