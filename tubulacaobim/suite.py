# SPDX-License-Identifier: GPL-3.0-or-later
"""Comunicação com os programas da mesma suíte: ArchBIM, EletricaBIM, EstrutCALC e ClashBIM.

Segue o combinado entre eles (o EletricaBIM e o ArchBIM fazem igual):

* pasta de troca única, Documentos\\ArchBIM\\Troca. O fim do nome do arquivo diz para quem ele vai
  («-ArchBIM», «-ClashBIM»…); quem lê ignora o que vai para os outros;
* conversa direta com os programas feitos sobre o IngeTrazo (ArchBIM, e este) pela ponte local: um soquete só deste
  computador (127.0.0.1), uma linha JSON por pedido, registro das portas em %LOCALAPPDATA%\\<programa>\\ai-bridges.

O que vai para cada um: ArchBIM e EletricaBIM recebem a tubulação em .igz (o EletricaBIM a lê como contornos em
planta); ClashBIM e EstrutCALC recebem IFC (o exportador do IngeTrazo grava cada linha e equipamento como
IfcBuildingElementProxy, com a tag no nome e GlobalId estável). Daqui se recebe: o modelo do ArchBIM
(ao vivo ou .igz), a elétrica do EletricaBIM (.igz), a estrutura do EstrutCALC (.ecalc) e os choques do ClashBIM
(.clashbim), com os tubos envolvidos selecionáveis."""
from __future__ import annotations

import json
import os
import re
import socket
import subprocess
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

PROGRAMAS = {
    "ArchBIM": {"papel": "arquitetura: manda paredes, pisos e lajes; recebe a tubulação em 3D",
                "formato": "igz", "linha_de_comando": True, "ponte": True},
    "EletricaBIM": {"papel": "elétrica: manda eletrodutos e pontos; recebe a tubulação (vê em planta)",
                    "formato": "igz", "linha_de_comando": False, "ponte": False},
    "EstrutCALC": {"papel": "estrutura: manda pilares, vigas e lajes (.ecalc); recebe a tubulação em IFC",
                   "formato": "ifc", "linha_de_comando": False, "ponte": False},
    "ClashBIM": {"papel": "interferências: recebe os IFC da suíte e devolve os choques encontrados",
                 "formato": "ifc", "linha_de_comando": True, "ponte": False},
}
#: marca nos grupos que vieram de outro programa: não voltam para lá nem vão adiante
MARCA = "suite_recebido"
PROTOCOLO = 2
LIMITE_RESPOSTA = 64 * 1024 * 1024
LIMITE_ARQUIVO = 200 * 1024 * 1024
LIDOS = (".igz", ".ecalc", ".clashbim", ".dxf", ".dwg")


class ErroSuite(ValueError):
    pass


def nome_de_arquivo(nome: str) -> str:
    return re.sub(r"[^\w\- ]", "_", nome or "").strip() or "projeto"


def pasta_de_troca() -> Path:
    base = Path(os.environ.get("USERPROFILE", str(Path.home()))) / "Documents" / "ArchBIM" / "Troca"
    base.mkdir(parents=True, exist_ok=True)
    return base


def executavel(programa: str) -> Path | None:
    exe = f"{programa}.exe"
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER,
                            rf"Software\Microsoft\Windows\CurrentVersion\Uninstall\{programa}") as k:
            achado = Path(winreg.QueryValueEx(k, "InstallLocation")[0]) / exe
            if achado.is_file():
                return achado
    except (ImportError, OSError):
        pass
    padrao = Path(os.environ.get("LOCALAPPDATA", "")) / "Programs" / programa / exe
    return padrao if padrao.is_file() else None


def abrir(programa: str, arquivos=()) -> None:
    exe = executavel(programa)
    if exe is None:
        raise ErroSuite(f"O {programa} não está instalado neste computador.")
    extras = [str(a) for a in arquivos] if PROGRAMAS[programa]["linha_de_comando"] else []
    try:
        subprocess.Popen([str(exe), *extras], cwd=str(exe.parent))
    except OSError as e:
        raise ErroSuite(f"Não consegui abrir o {programa}: {e}") from e


def recebidos(pasta: Path) -> list:
    """Arquivos da pasta que outro programa deixou e este sabe ler, do mais novo ao mais antigo.
    Ficam fora o que este programa gravou («-tubulacao») e o que vai para outro programa («-ArchBIM»…)."""
    outros = tuple(f"-{n}" for n in PROGRAMAS)
    achados = [f for f in Path(pasta).iterdir() if f.is_file() and f.suffix.lower() in LIDOS
               and "-tubulacao" not in f.stem and not f.stem.endswith(outros)]
    return sorted(achados, key=lambda f: f.stat().st_mtime, reverse=True)


def origem(arquivo: Path) -> str:
    """De que programa o arquivo provavelmente veio (pelo nome e pela extensão)."""
    n = arquivo.name.lower()
    if arquivo.suffix.lower() == ".ecalc":
        return "EstrutCALC"
    if arquivo.suffix.lower() == ".clashbim":
        return "ClashBIM"
    if "-eletrica-" in n:
        return "EletricaBIM"
    return "ArchBIM" if arquivo.suffix.lower() == ".igz" else "desenho"


# -- o que sai daqui ----------------------------------------------------------------

def _veio_de_fora(g) -> bool:
    ext = getattr(g, "ext", None)
    return isinstance(ext, dict) and bool({MARCA, "eletricabim"} & set(ext))


def gravar_envio(scene, programa: str, nome_projeto: str, pasta: Path | None = None) -> Path:
    """Grava na pasta de troca a tubulação deste projeto no formato do programa; o que veio de fora fica de fora."""
    from core.scene import Scene
    from formats import igz
    formato = PROGRAMAS[programa]["formato"]
    destino = (pasta or pasta_de_troca()) / f"{nome_de_arquivo(nome_projeto)}-tubulacao-{programa}.{formato}"
    if not [g for g in scene.groups if not _veio_de_fora(g)]:
        raise ErroSuite("O projeto ainda não tem tubulação nem equipamentos para enviar.")
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        copia = Scene()
        igz.save_scene(scene, Path(tmp) / "copia.igz")
        igz.load_into(copia, Path(tmp) / "copia.igz")
    copia.groups[:] = [g for g in copia.groups if not _veio_de_fora(g)]
    if formato == "ifc":
        from formats import ifc
        try:
            ifc.save_ifc(copia, destino, nome_projeto or "TubulacaoBIM")
        except ValueError as e:
            raise ErroSuite(f"Não consegui gravar o IFC: {e}") from e
    else:
        igz.save_scene(copia, destino)
    return destino


def outros_ifc(pasta: Path, excluindo: Path) -> list:
    """Os .ifc dos outros programas na pasta, para o ClashBIM comparar com a tubulação."""
    return sorted(p for p in Path(pasta).glob("*.ifc")
                  if p.resolve() != Path(excluindo).resolve() and "-tubulacao" not in p.stem)


# -- o que entra aqui ---------------------------------------------------------------

def _trocar_grupo(scene, chave: str, novo) -> None:
    """Põe ``novo`` no lugar do que veio antes com a mesma chave (receber de novo não duplica)."""
    scene.groups[:] = [g for g in scene.groups if (getattr(g, "ext", None) or {}).get(MARCA) != chave]
    novo.ext = {MARCA: chave}
    scene.groups.append(novo)


def igz_como_grupo(scene, arquivo: Path, nome: str):
    """O arquivo inteiro vira um grupo só, marcado como recebido."""
    from core.group import Group
    from core.insert import import_document_as_component
    from core.mesh import Mesh
    from core.scene import Scene
    from formats import igz
    if Path(arquivo).stat().st_size > LIMITE_ARQUIVO:
        raise ErroSuite("O arquivo é grande demais.")
    origem_ = Scene()
    igz.load_into(origem_, Path(arquivo))
    comp = import_document_as_component(scene, origem_, nome)
    if comp is None:
        raise ErroSuite("O arquivo não tem nada para mostrar.")
    g = Group(Mesh(), name=nome)
    g.adopt([comp])
    _trocar_grupo(scene, nome, g)
    return g


def _caixa(mesh, x0, y0, z0, x1, y1, z1):
    from PySide6.QtGui import QVector3D
    lo = [QVector3D(x0, y0, z0), QVector3D(x1, y0, z0), QVector3D(x1, y1, z0), QVector3D(x0, y1, z0)]
    hi = [QVector3D(p.x(), p.y(), z1) for p in lo]
    for i in range(4):
        j = (i + 1) % 4
        mesh.add_face([lo[i], lo[j], hi[j], hi[i]])
    mesh.add_face(list(reversed(lo)))
    mesh.add_face(hi)


def ler_ecalc(arquivo: Path) -> list:
    """[(tipo, nome, (x0, y0, z0, x1, y1, z1))] em metros: pilares, vigas e lajes de todos os pavimentos."""
    try:
        if Path(arquivo).stat().st_size > LIMITE_ARQUIVO:
            raise ErroSuite("O arquivo é grande demais.")
        d = json.loads(Path(arquivo).read_text(encoding="utf-8"))
        if d.get("versao") != 1:
            raise ErroSuite("Este projeto é de uma versão do EstrutCALC que o TubulacaoBIM ainda não conhece.")
        pavs = (d.get("modelo") or {}).get("pavimentos") or []
        if not any(v.get("pilares") for v in pavs) and d.get("edificio"):
            e = d["edificio"]
            pavs = [{**e, "nome": f"Pavimento {k + 1}"} for k in range(int(e.get("n_pavimentos", 1)))]
        saida, z = [], 0.0
        for v in pavs:
            pe = float(v["pe_direito"])
            topo = z + pe
            por_nome = {q["nome"]: q for q in v["pilares"]}
            for q in v["pilares"]:
                x, y, bx, by = float(q["x"]), float(q["y"]), float(q["bx"]), float(q["by"])
                saida.append(("pilar", q["nome"], (x - bx / 2, y - by / 2, z, x + bx / 2, y + by / 2, topo)))
            for q in v["vigas"]:
                a, b = por_nome[q["p1"]], por_nome[q["p2"]]
                ax, ay, bx_, by_ = float(a["x"]), float(a["y"]), float(b["x"]), float(b["y"])
                m = float(q["b"]) / 2
                if abs(ax - bx_) >= abs(ay - by_):            # viga em X ou em Y (o EstrutCALC só faz ortogonais)
                    caixa = (min(ax, bx_), (ay + by_) / 2 - m, topo - float(q["h"]), max(ax, bx_), (ay + by_) / 2 + m, topo)
                else:
                    caixa = ((ax + bx_) / 2 - m, min(ay, by_), topo - float(q["h"]), (ax + bx_) / 2 + m, max(ay, by_), topo)
                saida.append(("viga", q.get("nome", "V"), caixa))
            for q in v["lajes"]:
                x0, x1 = sorted((float(q["x0"]), float(q["x1"])))
                y0, y1 = sorted((float(q["y0"]), float(q["y1"])))
                saida.append(("laje", q.get("nome", "L"), (x0, y0, topo - float(q["h"]), x1, y1, topo)))
            z = topo
        return saida
    except (OSError, ValueError, KeyError, TypeError) as e:
        if isinstance(e, ErroSuite):
            raise
        raise ErroSuite(f"Não consegui ler o projeto do EstrutCALC: {e}") from e


_CORES = {"pilar": (0.62, 0.62, 0.60), "viga": (0.70, 0.68, 0.64), "laje": (0.80, 0.79, 0.76)}


def ecalc_como_grupo(scene, arquivo: Path, nome: str):
    """A estrutura em volumes simples (um subgrupo por tipo), para traçar desviando e ver as passagens."""
    from core.group import Group
    from core.mesh import Mesh
    pecas = ler_ecalc(arquivo)
    if not pecas:
        raise ErroSuite("O projeto do EstrutCALC não tem pilares, vigas nem lajes.")
    filhos = []
    for tipo in ("pilar", "viga", "laje"):
        m = Mesh()
        for t, _n, c in pecas:
            if t == tipo:
                _caixa(m, *c)
        if m.faces:
            f = Group(m, name={"pilar": "Pilares", "viga": "Vigas", "laje": "Lajes"}[tipo])
            f.material = {"color": _CORES[tipo], "opacity": 0.55}
            filhos.append(f)
    g = Group(Mesh(), name=nome)
    g.adopt(filhos)
    _trocar_grupo(scene, nome, g)
    return g


# -- choques do ClashBIM ------------------------------------------------------------

@dataclass(frozen=True)
class Choque:
    tag: str                      # tag da linha ou do equipamento daqui
    outro: str
    teste: str
    ponto: tuple
    profundidade: float
    situacao: str
    comentario: str


def guids_da_tubulacao(scene, host) -> dict:
    """{GlobalId do IFC: (grupo, tag)} de linhas e equipamentos, como o exportador de IFC os numera."""
    from core.ifc_identity import stable_guid
    saida = {}
    for g, d in list(host.linhas_da_cena(scene)) + list(host.equips_da_cena(scene)):
        saida[stable_guid(scene.ifc_namespace, "element", "group", g.uid)] = (g, (d or {}).get("tag") or g.name)
    return saida


def ler_choques(scene, host, arquivo: Path) -> list:
    """Os choques em que um dos lados é deste projeto, do mais fundo ao mais raso."""
    meus = guids_da_tubulacao(scene, host)
    try:
        with zipfile.ZipFile(arquivo) as z:
            if z.getinfo("project.json").file_size > LIMITE_ARQUIVO:
                raise ErroSuite("O arquivo é grande demais.")
            d = json.loads(z.read("project.json"))
        saida = []
        for teste, itens in (d.get("results") or {}).items():
            for c in itens:
                a, b = meus.get(c["a_id"]), meus.get(c["b_id"])
                if a or b:
                    aqui = (a or b)[1]
                    outro = b[1] if a and b else (c["b_id"] if a else c["a_id"])
                    saida.append(Choque(aqui, outro, teste, tuple(float(v) for v in c["point"]),
                                        abs(float(c.get("depth") or 0.0)), str(c.get("status") or ""),
                                        str(c.get("comment") or "")))
    except (OSError, ValueError, KeyError, TypeError, zipfile.BadZipFile) as e:
        if isinstance(e, ErroSuite):
            raise
        raise ErroSuite(f"Não consegui ler o projeto do ClashBIM: {e}") from e
    return sorted(saida, key=lambda c: -c.profundidade)


# -- conversa direta (ArchBIM aberto com a ponte ligada) -------------------------------

@dataclass(frozen=True)
class Documento:
    programa: str
    porta: int
    instancia: str
    ident: str
    nome: str


def _pedir(porta: int, ferramenta: str, tempo: float, **extra) -> dict:
    pedido = json.dumps({"id": 1, "tool": ferramenta, **extra}) + "\n"
    try:
        with socket.create_connection(("127.0.0.1", porta), timeout=min(tempo, 2.0)) as s:
            s.settimeout(tempo)
            s.sendall(pedido.encode())
            resposta = b""
            while not resposta.endswith(b"\n") and len(resposta) < LIMITE_RESPOSTA:
                parte = s.recv(65536)
                if not parte:
                    break
                resposta += parte
        r = json.loads(resposta)
    except (OSError, ValueError) as e:
        raise ErroSuite(f"O outro programa não respondeu: {e}") from e
    if not isinstance(r, dict) or not r.get("ok"):
        raise ErroSuite(f"O outro programa recusou o pedido: {r.get('error') if isinstance(r, dict) else r}")
    return r.get("result") or {}


def documentos(programa: str, registro: Path | None = None) -> list:
    """Os documentos abertos agora no programa, com a ponte ligada lá."""
    if not PROGRAMAS[programa]["ponte"]:
        return []
    registro = registro or Path(os.environ.get("LOCALAPPDATA", "")) / programa / "ai-bridges"
    saida = []
    for arquivo in sorted(Path(registro).glob("*.json")):
        try:
            d = json.loads(arquivo.read_text(encoding="utf-8"))
            if d.get("protocol") != PROTOCOLO or d.get("host") != "127.0.0.1" or not 0 < int(d["port"]) < 65536:
                continue
            for x in _pedir(int(d["port"]), "list_documents", 3.0).get("documents", []):
                saida.append(Documento(programa, int(d["port"]), x["instance_id"], x["document_id"],
                                       x.get("name") or "Sem título"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue                                  # registro de uma janela que já fechou
    return saida


def _rodar(doc: Documento, codigo: str) -> None:
    r = _pedir(doc.porta, "run_python", 120.0, instance_id=doc.instancia, document_id=doc.ident, args={"code": codigo})
    if r.get("error"):
        raise ErroSuite(f"O {doc.programa} não concluiu: {str(r['error']).strip().splitlines()[-1]}")


_ENVIAR = """
from pathlib import Path
from core.group import Group
from core.insert import import_document_as_component
from core.mesh import Mesh
from core.scene import Scene
from formats import igz
_c = Scene()
igz.load_into(_c, Path({arquivo!r}))
for _g in [g for g in groups if (getattr(g, "ext", None) or {{}}).get("tubulacaobim") == {projeto!r}]:
    groups.remove(_g)
_m = import_document_as_component(scene, _c, {nome!r})
_g = Group(Mesh(), name={nome!r})
_g.adopt([_m])
_g.ext = {{"tubulacaobim": {projeto!r}}}
groups.append(_g)
"""
_RECEBER = """
from pathlib import Path
from formats import igz
igz.save_scene(scene, Path({arquivo!r}))
"""


def enviar_ao_vivo(scene, doc: Documento, nome_projeto: str, pasta: Path | None = None) -> Path:
    """Põe a tubulação no documento aberto, num grupo só. Mandar de novo troca o grupo; lá, Ctrl+Z desfaz."""
    arquivo = gravar_envio(scene, doc.programa, nome_projeto, pasta)
    _rodar(doc, _ENVIAR.format(arquivo=str(arquivo), projeto=nome_projeto, nome=f"Tubulação · {nome_projeto}"))
    return arquivo


def receber_ao_vivo(doc: Documento, pasta: Path | None = None) -> Path:
    """Uma cópia do documento como está na tela de lá, mesmo sem salvar. O documento de lá não muda."""
    destino = (pasta or pasta_de_troca()) / f"{nome_de_arquivo(Path(doc.nome).stem)}-{doc.programa}-TubulacaoBIM.igz"
    destino.unlink(missing_ok=True)
    _rodar(doc, _RECEBER.format(arquivo=str(destino)))
    if not destino.is_file():
        raise ErroSuite(f"O {doc.programa} não gravou o modelo.")
    return destino
