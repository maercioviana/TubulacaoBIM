"""python -X utf8 tests_tubulacaobim/modelos.py [pasta com .step]  — leitura de arquivos 3D."""
import os
import sys
import tempfile

RAIZ = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, RAIZ)
from tubulacaobim import modelos3d as M3  # noqa: E402


def volume(tris):
    return sum(a[0] * (b[1] * c[2] - b[2] * c[1]) - a[1] * (b[0] * c[2] - b[2] * c[0])
               + a[2] * (b[0] * c[1] - b[1] * c[0]) for a, b, c, _ in tris) / 6.0


with tempfile.TemporaryDirectory() as tmp:
    # tetraedro de aresta 10, normais para fora
    p = [(0, 0, 0), (10, 0, 0), (0, 10, 0), (0, 0, 10)]
    faces = [(0, 2, 1), (0, 1, 3), (0, 3, 2), (1, 2, 3)]
    stl = os.path.join(tmp, "peça.stl")
    open(stl, "w").write("solid t\n" + "".join(
        "facet normal 0 0 0\nouter loop\n" + "".join("vertex %d %d %d\n" % p[i] for i in f) + "endloop\nendfacet\n"
        for f in faces) + "endsolid t\n")
    t = M3.ler(stl, "cm")
    assert len(t) == 4 and abs(volume(t) - 100.0 ** 3 / 6) < 1, (len(t), volume(t))
    obj = os.path.join(tmp, "p.obj")
    open(obj, "w").write("".join("v %d %d %d\n" % q for q in p) + "".join("f %d %d %d\n" % tuple(i + 1 for i in f) for f in faces))
    assert len(M3.ler(obj, "mm")) == 4
    ruim = os.path.join(tmp, "ruim.step")
    open(ruim, "w").write("isto não é um STEP")
    for arq in (ruim, os.path.join(tmp, "x.exe"), os.path.join(tmp, "nao.stl")):
        try:
            M3.ler(arq)
            raise SystemExit("devia recusar " + arq)
        except ValueError as e:
            print("recusado:", str(e)[:90])

for pasta in [a for a in sys.argv[1:] if a != "--rede"]:
    for n in sorted(os.listdir(pasta)):
        if n.lower().endswith((".step", ".stp")):
            t = M3.ler(os.path.join(pasta, n))
            pts = [q for x in t for q in x[:3]]
            tam = [round(max(q[i] for q in pts) - min(q[i] for q in pts), 1) for i in range(3)]
            cores = {x[3] for x in t}
            print(n, len(t), "tri", tam, "mm; volume %.0f; cores %d %s" % (volume(t), len(cores), list(cores)[:3]))
            assert volume(t) > 0
# download: recusas e conversões, sem rede
import io as _io  # noqa: E402
from pathlib import Path  # noqa: E402

from tubulacaobim import baixar as BX  # noqa: E402

assert BX.preparar_endereco("https://github.com/o/r/blob/main/a%20b/x.STEP")[0].startswith(
    "https://raw.githubusercontent.com/o/r/main/")
assert BX.preparar_endereco("https://x.com/..%2F..%5Cmal:1.stl")[1] == "mal_1.stl"
for ruim in ("http://x.com/a.step", "file:///c:/a.step", "https://x.com/a.exe", "https://x.com/", "a.step"):
    try:
        BX.preparar_endereco(ruim)
        raise SystemExit("aceitou " + ruim)
    except ValueError:
        pass


class Resposta:
    def __init__(self, corpo, tam=None):
        self.f, self.headers = _io.BytesIO(corpo), {} if tam is None else {"Content-Length": str(tam)}
        self.read = self.f.read


with tempfile.TemporaryDirectory() as tmp:
    dest = Path(tmp) / "a.stl"
    assert BX.receber(Resposta(b"solid x", 7), dest).read_bytes() == b"solid x"
    teto, BX.TETO = BX.TETO, 100
    for r in (Resposta(b"<!DOCTYPE html>"), Resposta(b"x" * 200), Resposta(b"x", 200), Resposta(b"abc", 9),
              Resposta(b"")):
        try:
            BX.receber(r, dest)
            raise SystemExit("aceitou download ruim")
        except ValueError as e:
            print("recusado:", e)
    BX.TETO = teto
assert BX.itens_da_pasta([dict(type="file", name="a.FCStd", path="a.FCStd"), dict(type="file", name="b.step",
                         path="p/b.step", size=3), dict(type="dir", name="z", path="p/z")]) == [
    (True, "z", "p/z", 0), (False, "b.step", "p/b.step", 3)]
if "--rede" in sys.argv:                      # um modelo já autorizado, da FreeCAD-library
    with tempfile.TemporaryDirectory() as tmp:
        itens = BX.listar_pasta("Mechanical Parts/Racor")
        print("pasta Racor:", [i[1] for i in itens][:6])
        arq = BX.baixar(BX.endereco_na_biblioteca([i for i in itens if i[1].lower().endswith(".step")][0][2]), tmp)
        print("baixado", arq.name, arq.stat().st_size, "bytes;", len(M3.ler(arq)), "triângulos")
print("modelos OK")
