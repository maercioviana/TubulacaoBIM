# SPDX-License-Identifier: GPL-3.0-or-later
"""Gera o manual (HTML autônomo e PDF) a partir das capturas de tests_tubulacaobim/fluxo.py.

Uso: python manual/gerar_manual.py <pasta das capturas> <pasta de saída>
As tabelas de comandos, peças, equipamentos, serviços e atalhos saem do próprio código.
"""
import base64
import html
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(RAIZ), str(RAIZ / "plugins")]
os.environ["QT_QPA_PLATFORM"] = "offscreen"
_p = tempfile.mkdtemp()
os.environ.update(APPDATA=_p, LOCALAPPDATA=_p)

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QSize, Qt  # noqa: E402
from PySide6.QtGui import QColor, QImage, QPainter  # noqa: E402
from PySide6.QtPdf import QPdfDocument  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication.instance() or QApplication([])

from tubulacao_industrial import equip as E  # noqa: E402
from tubulacao_industrial import tabelas as T  # noqa: E402
from tubulacao_industrial import visual as V  # noqa: E402
from tubulacaobim import __version__  # noqa: E402
from tubulacaobim import comandos as C  # noqa: E402
from tubulacaobim.icones import imagem_programa  # noqa: E402
from tubulacaobim.tema import (AZUL, AZUL_CLARO, BRANCO, CARAMELO, CARAMELO_CLARO, LINHA, MANTEIGA, MARINHO,  # noqa: E402
                               TEXTO)

CAP, SAIDA = Path(sys.argv[1]).resolve(), Path(sys.argv[2]).resolve()
e = html.escape


def _uri(img: QImage, fmt="PNG") -> str:
    dados = QByteArray()
    b = QBuffer(dados)
    b.open(QIODevice.WriteOnly)
    assert img.save(b, fmt)
    return "data:image/png;base64," + base64.b64encode(bytes(dados)).decode()


def uri(nome: str, largura=1500) -> str:
    img = QImage(str(CAP / (nome + ".png")))
    assert not img.isNull(), "falta a captura " + nome
    if img.width() > largura:
        img = img.scaledToWidth(largura, Qt.SmoothTransformation)
    return _uri(img)


def uri_pdf(nome: str) -> str:
    d = QPdfDocument()
    d.load(str(CAP / (nome + ".pdf")))
    tam = d.pagePointSize(0)
    s = QSize(1600, int(1600 * tam.height() / tam.width()))
    pagina = d.render(0, s)
    fundo = QImage(s, QImage.Format_RGB32)
    fundo.fill(QColor("white"))
    p = QPainter(fundo)
    p.drawImage(0, 0, pagina)
    p.end()
    return _uri(fundo)


def figura(nome, legenda, classe="", src=None):
    return f'<figure class="{classe}"><img src="{src or uri(nome)}" alt="{e(legenda)}"><figcaption>{e(legenda)}</figcaption></figure>'


def teclas(texto):
    return " + ".join(f"<kbd>{e(t)}</kbd>" for t in texto.split("+"))


def tabela(cab, linhas, classe=""):
    h = "".join(f"<th>{c}</th>" for c in cab)
    b = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in l) + "</tr>" for l in linhas)
    return f'<table class="{classe}"><thead><tr>{h}</tr></thead><tbody>{b}</tbody></table>'


def passos(*itens):
    return '<ol class="passos">' + "".join(f"<li><b>{t}</b><span>{d}</span></li>" for t, d in itens) + "</ol>"


def nota(tipo, texto):
    titulo = {"dica": "Dica", "atencao": "Atenção", "norma": "Valores de referência"}[tipo]
    return f'<div class="nota {tipo}"><b>{titulo}</b> {texto}</div>'


def tabela_comandos(aba):
    linhas = []
    for a, grupo, rotulo, origem, apelido, _ic, atalho, desc in C.todos():
        if a != aba:
            continue
        tecla = atalho or atalhos_por_nome.get(origem.split("/")[-1], "")
        linhas.append((f'<img class="ic" src="{uri("ico/" + apelido)}" alt="">', f"<b>{e(rotulo.replace(chr(10), ' '))}</b>",
                       e(desc), f"<code>{apelido}</code>", teclas(tecla) if tecla else "—"))
    return tabela(("", "Comando", "Para que serve", "Digite", "Atalho"), linhas, "cmd")


atalhos = [l.split("\t") for l in (CAP / "atalhos.txt").read_text(encoding="utf-8").splitlines()]
atalhos_por_nome = {n: t for t, n in atalhos}
regioes = json.loads((CAP / "regioes.json").read_text(encoding="utf-8"))
abas = [a for a, _ in C.FAIXA]

# ---------------------------------------------------------------- esquemas em SVG
def seta(x1, y1, x2, y2, cor):
    import math
    a = math.atan2(y2 - y1, x2 - x1)
    pts = " ".join(f"{x2 - 12 * math.cos(a + d):.1f},{y2 - 12 * math.sin(a + d):.1f}" for d in (0.4, -0.4))
    return (f'<line x1="{x1}" y1="{y1}" x2="{x2}" y2="{y2}" stroke="{cor}" stroke-width="4"/>'
            f'<polygon points="{x2},{y2} {pts}" fill="{cor}"/>')


def svg(w, h, corpo):
    return f'<svg viewBox="0 0 {w} {h}" xmlns="http://www.w3.org/2000/svg" font-family="Segoe UI,Arial">{corpo}</svg>'


def caixa(x, y, w, h, titulo, sub="", fundo=BRANCO, cor=MARINHO):
    return (f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="10" fill="{fundo}" stroke="{CARAMELO}" stroke-width="2"/>'
            f'<text x="{x + w / 2}" y="{y + h / 2 - (6 if sub else -5)}" text-anchor="middle" font-size="15" '
            f'font-weight="600" fill="{cor}">{titulo}</text>'
            + (f'<text x="{x + w / 2}" y="{y + h / 2 + 16}" text-anchor="middle" font-size="11" fill="{cor}">{sub}</text>' if sub else ""))


def esquema_fluxo():
    etapas = [("1 · Equipamentos", "bombas, tanques, vasos"), ("2 · Traçar", "linhas nos eixos X Y Z"),
              ("3 · Peças", "válvulas, suportes, instrumentos"), ("4 · Verificar", "corrigir avisos"),
              ("5 · Calcular", "engenharia e simulação"), ("6 · Documentar", "listas, isométricos, pranchas")]
    c = ""
    for i, (t, s) in enumerate(etapas):
        x, y = (i % 3) * 250 + 10, (i // 3) * 110 + 10
        c += caixa(x, y, 210, 70, t, s, MARINHO if i % 2 == 0 else AZUL, BRANCO)
        if i % 3 < 2:
            c += seta(x + 212, y + 35, x + 248, y + 35, CARAMELO)
    c += seta(615, 82, 615, 100, CARAMELO) + f'<path d="M615 100 H115" stroke="{CARAMELO}" stroke-width="4" fill="none"/>' + seta(115, 100, 115, 118, CARAMELO)
    return svg(750, 200, c)


def esquema_eixos():
    c = (seta(190, 180, 360, 250, "#C0392B") + seta(190, 180, 350, 100, "#27874A") + seta(190, 180, 190, 20, "#2F5C9E")
         + f'<text x="368" y="262" font-size="16" fill="#C0392B" font-weight="700">X</text>'
         + f'<text x="358" y="98" font-size="16" fill="#27874A" font-weight="700">Y (norte)</text>'
         + f'<text x="200" y="28" font-size="16" fill="#2F5C9E" font-weight="700">Z (altura)</text>')
    for i, (k, t) in enumerate((("→", "trava o eixo X"), ("←", "trava o eixo Y"), ("↑", "trava o eixo Z"))):
        y = 60 + i * 62
        c += (f'<rect x="470" y="{y}" width="46" height="42" rx="7" fill="{BRANCO}" stroke="{MARINHO}" stroke-width="2"/>'
              f'<text x="493" y="{y + 29}" text-anchor="middle" font-size="22" fill="{MARINHO}">{k}</text>'
              f'<text x="532" y="{y + 27}" font-size="15" fill="{TEXTO}">{t}</text>')
    return svg(700, 275, c)


def esquema_mouse():
    c = (f'<rect x="270" y="20" width="160" height="230" rx="75" fill="{BRANCO}" stroke="{MARINHO}" stroke-width="3"/>'
         f'<line x1="270" y1="115" x2="430" y2="115" stroke="{MARINHO}" stroke-width="2"/>'
         f'<line x1="350" y1="20" x2="350" y2="115" stroke="{MARINHO}" stroke-width="2"/>'
         f'<rect x="338" y="45" width="24" height="48" rx="12" fill="{CARAMELO}"/>')
    for x, y, t, s, x2, y2 in ((10, 30, "Botão esquerdo", "seleciona e marca pontos", 290, 60),
                               (470, 20, "Girar a roda", "aproxima e afasta no cursor", 362, 50),
                               (470, 110, "Arrastar com a roda", "orbita (gira a vista)", 362, 80),
                               (470, 200, "Shift + arrastar a roda", "desloca a vista", 362, 90),
                               (10, 180, "Botão direito", "menu do objeto: editar, cortar…", 405, 70)):
        c += caixa(x, y, 220, 58, t, s, MANTEIGA)
        ax = x + 220 if x < 300 else x
        c += f'<line x1="{ax}" y1="{y + 29}" x2="{x2}" y2="{y2}" stroke="{CARAMELO}" stroke-width="1.5" stroke-dasharray="5 4"/>'
    return svg(700, 270, c)


def esquema_peca():
    def tubo(y):
        return f'<rect x="40" y="{y}" width="620" height="22" rx="3" fill="{AZUL_CLARO}"/>'
    c = tubo(80)
    c += (f'<polygon points="300,66 340,91 300,116" fill="{MARINHO}"/><polygon points="380,66 340,91 380,116" fill="{MARINHO}"/>'
          f'<rect x="292" y="66" width="8" height="50" fill="{CARAMELO}"/><rect x="380" y="66" width="8" height="50" fill="{CARAMELO}"/>'
          f'<line x1="340" y1="91" x2="340" y2="38" stroke="{MARINHO}" stroke-width="5"/><ellipse cx="340" cy="36" rx="30" ry="7" fill="{CARAMELO}"/>'
          + seta(430, 62, 510, 62, "#C9A227"))
    for x, y, t in ((40, 30, "R / [ ]  giram o volante"), (440, 38, "F  inverte o fluxo"), (235, 145, "T  flangeada ou solda"),
                    (40, 145, "nó")):
        c += f'<text x="{x}" y="{y}" font-size="14" fill="{TEXTO}">{t}</text>'
    c += (seta(45, 128, 290, 128, CARAMELO) + f'<text x="110" y="170" font-size="14" fill="{TEXTO}">distância digitada (m) + Enter</text>')
    return svg(700, 180, c)


def esquema_nivel():
    c = (f'<text x="20" y="22" font-size="14" font-weight="700" fill="{MARINHO}">Antes: bocal fora da cota</text>'
         f'<rect x="20" y="70" width="190" height="18" fill="{AZUL_CLARO}"/><rect x="230" y="105" width="70" height="90" fill="{MARINHO}"/>'
         f'<rect x="215" y="112" width="15" height="14" fill="{CARAMELO}"/>' + seta(320, 120, 380, 120, CARAMELO)
         + f'<text x="400" y="22" font-size="14" font-weight="700" fill="{MARINHO}">Depois: eixos coincidentes</text>'
         f'<rect x="400" y="110" width="195" height="18" fill="{AZUL_CLARO}"/><rect x="610" y="103" width="70" height="92" fill="{MARINHO}"/>'
         f'<rect x="595" y="112" width="15" height="14" fill="{CARAMELO}"/>'
         f'<line x1="400" y1="119" x2="685" y2="119" stroke="#C0392B" stroke-dasharray="8 5"/>')
    return svg(700, 205, c)


# ---------------------------------------------------------------- áreas da tela numeradas
AREAS = [("menu", "Barra de menus", "Todos os comandos, inclusive os de modelagem 3D."),
         ("faixa", "Faixa de comandos", "Abas por assunto; a roda do mouse rola a faixa e «Mais ▾» mostra o que não coube."),
         ("navegador", "Navegador do projeto", "Linhas, equipamentos, vistas e pranchas. Clique seleciona; duplo clique edita. "
          "Atrás dele ficam as abas Camadas e Cenas."),
         ("propriedades", "Propriedades", "Dados do objeto selecionado, camada, materiais e componentes."),
         ("desenho", "Área de desenho 3D", "Onde se traça e se insere. Cada projeto aberto é uma guia."),
         ("paletas", "Paletas de peças / Linha de tubulação", "Busca e inserção de peças; a outra guia edita a linha."),
         ("comando", "Linha de comando", "Digite um apelido (TUBO, PECA, LM…) e Enter. Ctrl+K leva o cursor para cá."),
         ("status", "Barra de situação", "Instruções da ferramenta ativa e guias Modelo / folhas.")]


def tela_numerada():
    marcas = ""
    for i, (chave, _t, _d) in enumerate(AREAS, 1):
        x, y, w, h = regioes[chave]
        marcas += (f'<div class="area" style="left:{x}%;top:{y}%;width:{w}%;height:{h}%"></div>'
                   f'<div class="num" style="left:{x + w * (0.75 if chave in ("menu", "faixa", "comando", "status") else 0.5)}%;'
                   f'top:{y + h / 2}%">{i}</div>')
    legenda = "".join(f'<li><b>{t}</b> — {e(d)}</li>' for _c, t, d in AREAS)
    return f'<div class="anotada"><img src="{uri("02-projeto-iso")}" alt="Tela principal">{marcas}</div><ol class="legenda">{legenda}</ol>'


def catalogo_pecas():
    grupos = {}
    for cid, nome, grupo, desc in V.COMPONENTES:
        grupos.setdefault(grupo, []).append((cid, nome.replace("\n", " "), desc))
    saida = ""
    for grupo, itens in grupos.items():
        cartas = ""
        for cid, nome, desc in itens:
            img = f'<img src="{uri("ico/" + cid)}" alt="">' if (CAP / "ico" / (cid + ".png")).is_file() else ""
            cartas += f'<div class="carta">{img}<div><b>{e(nome)}</b><p>{e(desc)}</p></div></div>'
        saida += f'<h3>{e(grupo)}</h3><div class="grade">{cartas}</div>'
    return saida


CSS = f"""
@page {{ size: A4; margin: 15mm 14mm 17mm; @bottom-right {{ content: counter(page); color: {MARINHO}; font: 9pt 'Segoe UI'; }}
  @bottom-left {{ content: "TubulacaoBIM {__version__} · Manual do usuário"; color: {CARAMELO}; font: 8.5pt 'Segoe UI'; }} }}
@page capa {{ margin: 0; @bottom-right {{ content: none }} @bottom-left {{ content: none }} }}
* {{ box-sizing: border-box; -webkit-print-color-adjust: exact; print-color-adjust: exact; }}
body {{ margin: 0; font: 10.2pt/1.5 'Segoe UI', Arial, sans-serif; color: {TEXTO}; background: {BRANCO}; }}
.capa {{ page: capa; width: 210mm; height: 296mm; background: {MARINHO}; color: {BRANCO}; padding: 28mm 20mm; position: relative; overflow: hidden; }}
.capa img.logo {{ width: 34mm; }}
.capa h1 {{ font-size: 40pt; margin: 8mm 0 0; letter-spacing: -.5px; }}
.capa h2 {{ font-weight: 300; font-size: 17pt; color: {CARAMELO_CLARO}; margin: 2mm 0 12mm; background: none; border: 0; padding: 0; }}
.capa .tela {{ width: 100%; border: 3px solid {CARAMELO}; border-radius: 8px; }}
.capa .faixinha {{ position: absolute; left: 0; right: 0; bottom: 0; background: {MANTEIGA}; color: {MARINHO}; padding: 9mm 20mm; border-top: 4mm solid {CARAMELO}; }}
section {{ break-before: page; }}
h2 {{ font-size: 18pt; color: {BRANCO}; background: {MARINHO}; padding: 7px 14px; border-left: 9px solid {CARAMELO}; border-radius: 4px; margin: 0 0 12px; }}
h3 {{ color: {AZUL}; font-size: 12.5pt; border-bottom: 2px solid {CARAMELO_CLARO}; padding-bottom: 2px; margin: 15px 0 8px; break-after: avoid; }}
figure {{ margin: 9px 0; text-align: center; break-inside: avoid; }}
figure img {{ max-width: 100%; max-height: 150mm; border: 1px solid {LINHA}; border-radius: 5px; box-shadow: 0 2px 7px #14294a26; }}
figure.media img {{ max-height: 108mm; }} figure.baixa img {{ max-height: 80mm; }}
figcaption {{ font-size: 8.5pt; color: {CARAMELO}; margin-top: 3px; }}
.duas {{ display: grid; grid-template-columns: 1fr 1fr; gap: 10px; align-items: start; }}
table {{ width: 100%; border-collapse: collapse; margin: 8px 0; font-size: 9.2pt; }}
th {{ background: {AZUL}; color: {BRANCO}; text-align: left; padding: 5px 7px; }}
td {{ padding: 4px 7px; border-bottom: 1px solid {LINHA}; vertical-align: middle; }}
tbody tr:nth-child(even) {{ background: {MANTEIGA}; }}
tr {{ break-inside: avoid; }}
img.ic {{ width: 22px; height: 22px; }}
kbd {{ background: {BRANCO}; border: 1px solid {MARINHO}; border-bottom-width: 3px; border-radius: 4px; padding: 0 6px; font: 600 8.6pt 'Segoe UI'; color: {MARINHO}; white-space: nowrap; }}
code {{ background: {MARINHO}; color: {BRANCO}; border-radius: 3px; padding: 1px 5px; font-size: 8.4pt; }}
.nota {{ border-radius: 6px; padding: 8px 12px; margin: 9px 0; break-inside: avoid; background: {MANTEIGA}; border-left: 6px solid {CARAMELO}; }}
.nota.atencao {{ background: {CARAMELO_CLARO}; border-color: {MARINHO}; }}
.nota.norma {{ background: #E9F0FA; border-color: {AZUL}; }}
ol.passos {{ list-style: none; counter-reset: p; padding: 0; }}
ol.passos li {{ counter-increment: p; position: relative; padding: 6px 10px 6px 46px; margin: 6px 0; background: {MANTEIGA}; border-radius: 7px; break-inside: avoid; }}
ol.passos li::before {{ content: counter(p); position: absolute; left: 9px; top: 8px; width: 26px; height: 26px; border-radius: 50%; background: {CARAMELO}; color: {BRANCO}; font-weight: 700; text-align: center; line-height: 26px; }}
ol.passos li > b {{ display: block; color: {MARINHO}; }}
.anotada {{ position: relative; }} .anotada img {{ width: 100%; display: block; }}
.area {{ position: absolute; border: 2px solid {CARAMELO}; border-radius: 3px; }}
.num {{ position: absolute; transform: translate(-50%, -50%); width: 25px; height: 25px; border-radius: 50%; background: {CARAMELO}; color: {BRANCO}; border: 2px solid {BRANCO}; font-weight: 700; text-align: center; line-height: 21px; }}
ol.legenda li::marker {{ color: {CARAMELO}; font-weight: 700; }}
.grade {{ display: grid; grid-template-columns: 1fr 1fr; gap: 6px; }}
.carta {{ display: flex; gap: 8px; align-items: center; border: 1px solid {LINHA}; border-radius: 6px; padding: 5px 8px; break-inside: avoid; }}
.carta img {{ width: 48px; height: 48px; }} .carta p {{ margin: 1px 0 0; font-size: 8.4pt; line-height: 1.35; }}
.sumario {{ columns: 2; }} .sumario a {{ display: block; padding: 5px 0; border-bottom: 1px dotted {CARAMELO}; color: {MARINHO}; text-decoration: none; break-inside: avoid; }}
svg {{ width: 100%; height: auto; display: block; margin: 6px 0; break-inside: avoid; }}
@media screen {{ body {{ background: #e9e4d4; }} main {{ max-width: 900px; margin: auto; background: {BRANCO}; }}
  section {{ padding: 26px 34px; }} .capa {{ width: 100%; }} }}
"""

capitulos = []


def esquema_biblioteca():
    c = ""
    for i, (t, sub) in enumerate((("Desenhar", "Modelar 3D"), ("Importar", "STEP · STL · OBJ"),
                                  ("Baixar", "FreeCAD · https"))):
        c += caixa(10, 10 + i * 70, 170, 54, t, sub, MANTEIGA) + seta(182, 37 + i * 70, 232, 107, CARAMELO)
    for i, (t, sub) in enumerate((("Cadastro", "marcar conexões"), ("Biblioteca", "paletas"), ("Projeto", "tag e listas"))):
        c += caixa(240 + i * 200, 80, 150, 54, t, sub)
        if i < 2:
            c += seta(392 + i * 200, 107, 436 + i * 200, 107, CARAMELO)
    return '<div class="esquema">' + svg(800, 214, c) + "</div>"


def capitulo(titulo, corpo):
    capitulos.append((titulo, corpo))


capitulo("Instalar e abrir", f"""
<p>O TubulacaoBIM é um programa para Windows 10 ou 11 (64 bits) para projetar em 3D tubulação industrial e
instalações hidrossanitárias residenciais (água fria, água quente e esgoto): traçado, peças, equipamentos, louças,
conferência, cálculo, simulação e documentação, integrado à suíte ArchBIM, EletricaBIM, EstrutCALC e ClashBIM. Ele <b>não precisa do IngeTrazo</b> instalado.</p>
{passos(("Execute o instalador", f"<code>TubulacaoBIM-{__version__}-instalador.exe</code>. Não pede senha de administrador."),
        ("Se o Windows avisar «protegeu o computador»", "Clique em <i>Mais informações</i> e em <i>Executar assim mesmo</i>. O instalador não tem assinatura digital."),
        ("Aceite a licença e conclua", "A instalação vai para <code>%LOCALAPPDATA%\\Programs\\TubulacaoBIM</code> e cria atalhos na área de trabalho e no menu Iniciar."),
        ("Abra o programa", "A primeira abertura pode levar alguns segundos a mais."),
        ("Escolha a modalidade", f"<img class='ic' style='width:46%;display:block;margin:2mm 0' src='{uri("59-escolha-modalidade", 900)}' alt=''><b>Residencial</b> (água fria, água quente, esgoto, louças e caixas) ou <b>Industrial</b>. A tela, a faixa e as bibliotecas mudam conforme a escolha; troque quando quiser em <i>Início ▸ Modalidade</i>."))}
<h3>Onde ficam os arquivos</h3>
{tabela(("O quê", "Onde"), [("Projetos", "Onde você salvar, com extensão <code>.igz</code>"),
 ("Tabelas alteradas, modelo de carimbo e dados da simulação", "<code>%APPDATA%\\TubulacaoBIM\\dados</code>"),
 ("Sua biblioteca de peças e equipamentos", "<code>%APPDATA%\\TubulacaoBIM\\biblioteca</code>"),
 ("Registro de erros", "<code>%LOCALAPPDATA%\\TubulacaoBIM</code>"),
 ("Este manual, licenças e código-fonte", "Pasta de instalação")])}
{nota("dica", "A extensão <code>.igz</code> é a mesma do IngeTrazo: desenhos feitos lá com o plugin de tubulação abrem aqui. O instalador não associa a extensão ao TubulacaoBIM; use <i>Arquivo ▸ Abrir</i>.")}
<h3>Desinstalar</h3><p><i>Configurações do Windows ▸ Aplicativos ▸ TubulacaoBIM ▸ Desinstalar</i>. Seus projetos e dados não são apagados.</p>
""")

capitulo("Conheça a tela", tela_numerada())

capitulo("Navegar no 3D", f"""
{esquema_mouse()}
<p>Para selecionar vários objetos, use <kbd>Shift</kbd> + clique (adiciona ou remove) ou <kbd>Ctrl</kbd> + clique
(adiciona). Se preferir inverter órbita e deslocamento no arraste da roda, mude em <i>Janela ▸ Preferências</i>.</p>
<h3>Vistas rápidas (aba Vista ou Navegador)</h3>
<div class="duas">{figura("03-vista-planta", "Planta")}{figura("03-vista-frente", "Frente")}</div>
{tabela_comandos("Vista")}
""")

capitulo("Seu primeiro projeto", f"""
<p>Este é o caminho mais comum, do terreno vazio à folha impressa.</p>{esquema_fluxo()}
{passos(("Coloque os equipamentos", "<kbd>F5</kbd>, escolha a bomba ou o tanque na lista e clique no desenho. <kbd>R</kbd> gira 90°."),
        ("Escolha serviço, material e diâmetro", "Guia <i>Linha de tubulação</i> (à direita), aba <i>Dados</i>, sem nada selecionado: vale para as próximas linhas."),
        ("Trace a linha", "<kbd>F2</kbd>. Comece clicando na face de um bocal: o diâmetro e o flange acompanham. Clique os pontos e termine com <kbd>Enter</kbd>."),
        ("Insira válvulas e suportes", "<kbd>F4</kbd> ou a paleta à direita. Passe o mouse sobre o tubo, confira a peça fantasma e clique."),
        ("Verifique", "<kbd>Shift</kbd> + <kbd>F8</kbd>. Clique duas vezes em um aviso para ir até ele; itens com chave têm <i>Aplicar solução</i>."),
        ("Calcule", "Aba <i>Calcular</i>: engenharia da linha, simulação hidráulica e listas."),
        ("Documente", "<kbd>F12</kbd> para pranchas, <kbd>Shift</kbd> + <kbd>F6</kbd> para isométricos."),
        ("Salve", "<kbd>Ctrl</kbd> + <kbd>S</kbd>."))}
{figura("02-projeto-iso", "Projeto de exemplo: bomba, tanque e duas linhas de incêndio", "media")}
""")

abas_res = [a for a, _ in C.FAIXA_RES if a not in abas]
equip_res = [(e(c["nome"]), e(c["grupo"]), e(c.get("bocais", ""))) for c in E.EQUIPAMENTOS.values()
             if c.get("residencial")]
capitulo("Modalidade residencial", f"""
<p>Para instalações prediais de <b>água fria e quente</b> (NBR 5626) e <b>esgoto sanitário</b> (NBR 8160). Escolha
<i>Residencial</i> ao abrir o programa ou em <i>Início ▸ Modalidade</i>. A faixa ganha as abas {", ".join("<i>%s</i>" % e(a) for a in abas_res)};
os serviços, materiais, a biblioteca visual e o <i>Inserir peça</i> mostram só o que é da obra residencial. O projeto é o
mesmo arquivo <code>.igz</code>: trocar de modalidade não apaga nada.</p>
{figura("60-residencial", "Modalidade residencial: louças, caixas, água fria e esgoto", "media")}
{passos(("Coloque louças e caixas", "Aba <i>Peças e louças ▸ Louças e metais</i> (<kbd>F5</kbd>) ou <i>Esgoto ▸ Caixas</i>. Clique no piso; <kbd>R</kbd> gira 90°."),
        ("Trace a água", "<kbd>F2</kbd> traça PVC soldável marrom; os outros botões da aba <i>Água</i> traçam PVC roscável branco, CPVC, PP-R e cobre. Comece no bocal da louça: o diâmetro acompanha."),
        ("Trace o esgoto", "<kbd>Shift</kbd> + <kbd>F3</kbd>. DN 40 a 200; a verificação confere o declive mínimo da NBR 8160."),
        ("Insira registros e conexões", "<kbd>F4</kbd>: luvas, uniões, registros de gaveta, pressão e esfera, hidrômetro, joelho azul, adaptador de caixa d'água e terminal de ventilação."),
        ("Liste os materiais", "<kbd>F11</kbd>: joelhos, tês, junções, buchas e reduções com o nome comercial."))}
<div class="duas">{figura("62-inserir-peca-residencial", "Inserir peça na modalidade residencial")}{figura("63-loucas-e-caixas", "Louças, metais e caixas")}</div>
<h3>Louças, metais e caixas</h3>
{tabela(("Item", "Grupo", "Bocais"), equip_res)}
<div class="duas">{figura("64-lista-materiais-residencial", "Lista de materiais com nomes comerciais")}{figura("65-catalogo-residencial", "Catálogo visual residencial")}</div>
""" + "".join(f'<h3>Aba {e(a)}</h3>' + figura(f"faixa-res-{i}", f"Aba {a}", "baixa") + tabela_comandos(a)
              for i, (a, _g) in enumerate(C.FAIXA_RES) if a in abas_res)
    + nota("norma", "Diâmetros e conexões seguem as linhas comerciais (NBR 5648, 5688, 15884, 15813, 13206). Confira o catálogo do fabricante escolhido antes de comprar."))

from tubulacaobim import assistente as _A  # noqa: E402
from tubulacaobim import suite as _S  # noqa: E402
capitulo("Assistente do projeto residencial", f"""
<p>Uma janela flutuante que conduz o projeto hidrossanitário residencial na ordem certa. Liga e desliga em
<i>Início ▸ Assistente</i> (ou no X da janela); a escolha fica guardada e, ligado, ele abre junto com a modalidade
residencial. A janela pode ser arrastada para qualquer lugar ou encaixada ao lado do desenho.</p>
{figura("67-assistente", "O assistente: passos feitos (✓), o próximo (▶), antecessores e sucessores", "baixa")}
<ul><li>Cada passo mostra <b>o que fazer</b>, <b>antes deste</b> (antecessores) e <b>depois deste</b> (sucessores); clique num
nome para ir até ele.</li><li>O botão azul faz o passo: abre a ferramenta certa da faixa.</li>
<li>O assistente olha o desenho e marca sozinho o que já existe (louças, caixas, linhas, registros, arquitetura recebida).
O que não deixa marca (verificar, lista de materiais) fica feito ao ser aberto por ele ou em «Já fiz este passo».</li>
<li>Passos em cinza ainda esperam um antecessor; o ▶ é o primeiro pendente com tudo o que precisa pronto.</li></ul>
{tabela(("Nº", "Passo", "Depende de", "Na faixa"), [(str(k), e(x.titulo), e(", ".join(_A.POR_ID[i].titulo for i in x.antes) or "—"), e(x.aba or "—"))
                                                     for k, x in enumerate(_A.PASSOS, 1)])}
""")

capitulo("Integração com a suíte BIM", f"""
<p>O TubulacaoBIM conversa com o <b>ArchBIM</b>, o <b>EletricaBIM</b>, o <b>EstrutCALC</b> e o <b>ClashBIM</b> pela aba
<i>Integração</i>. Todos usam a mesma <b>pasta de troca</b>, <code>Documentos\\ArchBIM\\Troca</code>; o fim do nome do
arquivo diz para quem ele vai.</p>
{figura("66-central-suite", "Central da suíte: um programa por aba e, embaixo, o que os outros deixaram", "media")}
{tabela(("Programa", "Papel", "Daqui vai", "Para cá vem"), [
 ("ArchBIM", e(_S.PROGRAMAS["ArchBIM"]["papel"]), "tubulação em .igz, ou direto no documento aberto", "o modelo aberto (direto) ou o .igz"),
 ("EletricaBIM", e(_S.PROGRAMAS["EletricaBIM"]["papel"]), "tubulação em .igz (ele mostra em planta)", "a elétrica em .igz"),
 ("EstrutCALC", e(_S.PROGRAMAS["EstrutCALC"]["papel"]), "tubulação em IFC", "pilares, vigas e lajes (.ecalc)"),
 ("ClashBIM", e(_S.PROGRAMAS["ClashBIM"]["papel"]), "IFC, abrindo junto os IFC da suíte", "os choques (.clashbim)")])}
<h3>Conversa direta</h3>
<p>Com o ArchBIM aberto e a <i>Ponte de IA (MCP)</i> ligada nele, <i>Procurar</i> acha o documento e a troca é na hora,
com o modelo como está na tela, mesmo sem salvar. Marque <i>Conversa direta</i> na central para que o ArchBIM e o EletricaBIM
também achem este programa. A conversa usa um soquete só deste computador (127.0.0.1).</p>
<h3>Receber</h3>
{passos(("Abra a central", "<i>Integração ▸ Central da suíte</i>."),
        ("Escolha na lista de recebidos", "Clique duas vezes ou em <i>Trazer para o projeto</i>."),
        ("Pronto", "O modelo entra como um grupo só, num passo de <kbd>Ctrl</kbd> + <kbd>Z</kbd>. Receber de novo troca o grupo; o que veio de fora não volta junto quando você envia."))}
{nota("dica", "Choques do ClashBIM: clique duas vezes numa linha da tabela para selecionar a tubulação envolvida.")}
""")

capitulo("A faixa de comandos", "".join(
    f'<h3>Aba {e(a)}</h3>' + figura(f"faixa-{i}", f"Aba {a}", "baixa") + ("" if a == "Vista" else tabela_comandos(a))
    for i, a in enumerate(abas)) + nota("dica", "Os comandos da coluna <i>Digite</i> funcionam na linha de comando. Também dá para digitar parte do nome e escolher na lista. <kbd>F3</kbd> busca em todos os menus."))

capitulo("Traçar tubulação", f"""
{passos(("Ative", "<kbd>F2</kbd>, comando <code>TUBO</code> ou aba <i>Tubulação ▸ Traçar</i>."),
        ("Clique o ponto inicial", "Sobre um bocal, a linha nasce ligada ao equipamento. Sobre outra tubulação, nasce um <b>ramal com tê</b>."),
        ("Aponte a direção", "O traçado se prende aos eixos; use as setas para travar um deles."),
        ("Informe o comprimento", "Digite o valor em <b>metros</b> e <kbd>Enter</kbd>, ou clique o próximo ponto."),
        ("Termine", "<kbd>Enter</kbd>, duplo clique ou <kbd>Esc</kbd>. As curvas saem sozinhas."))}
{esquema_eixos()}
{tabela(("Tecla", "Efeito durante o traçado"), [("<kbd>→</kbd> ou <kbd>X</kbd>", "trava o eixo X"), ("<kbd>←</kbd> ou <kbd>Y</kbd>", "trava o eixo Y"),
 ("<kbd>↑</kbd> ou <kbd>Z</kbd>", "trava o eixo Z"), ("número + <kbd>Enter</kbd>", "trecho com o comprimento exato, em metros"),
 ("<kbd>⌫</kbd>", "desfaz o último ponto"), ("<kbd>Enter</kbd> / duplo clique / <kbd>Esc</kbd>", "termina a linha")])}
{nota("dica", "Sem mouse: na guia <i>Linha de tubulação</i>, aba <i>Eixos X Y Z</i>, acrescente trechos ±X ±Y ±Z em milímetros ao fim da linha selecionada.")}
<h3>Serviços disponíveis (cor da NBR 6493 e material típico)</h3>
{tabela(("Serviço", "Cor"), [(e(s["nome"]), f'<span style="display:inline-block;width:15px;height:11px;border:1px solid #666;background:rgb({",".join(str(int(c * 255)) for c in s["cor"][:3])})"></span> {e(s["nbr"])}') for s in T.SERVICOS.values()])}
""")

capitulo("Editar linhas", f"""
<p>Selecione uma linha. A guia <i>Linha de tubulação</i> passa ao modo <b>EDITANDO</b>. A janela completa abre com
<kbd>Shift</kbd> + <kbd>F2</kbd> ou pelo clique direito.</p>
<div class="nota"><b>Cores dos campos</b> Faixa <b style="color:{CARAMELO}">caramelo</b>: editando a linha. Faixa <b style="color:{AZUL}">azul</b>: padrão das novas linhas. Faixa marinho: somente leitura. Campo com borda caramelo é editável; caixa tracejada é valor calculado.</div>
<div class="duas">{figura("20-editor-linha", "Janela de edição da linha")}<div>
{tabela(("Aba", "O que se faz"), [("Dados", "Tag, serviço, material e norma, DN, série, classe do flange, extremidades e raio das curvas"),
 ("Visual", "Biblioteca com miniaturas 3D no diâmetro da linha; vista giratória e medidas"),
 ("Eixos X Y Z", "Trechos exatos por eixo, em mm"), ("Pontos", "Coordenadas dos vértices; inserir, remover, seccionar"),
 ("Itens", "Válvulas, juntas e reduções com posição editável (ícone 📍 escolhe no desenho)"),
 ("Spools", "Novo comprimento de um spool, indicando o tubo que absorve a diferença")])}
<p>Clique em <i>APLICAR</i> para gravar. Cada aplicação é um passo de <kbd>Ctrl</kbd> + <kbd>Z</kbd>.</p></div></div>
<h3>Inverter o fluxo da linha</h3>
<p>O fluxo nasce do primeiro ponto traçado para o último. Para trocar, <b>sem redesenhar</b> e sem mexer nas conexões,
selecione a linha (ou o ramal) e clique em <i>Inverter o fluxo</i>, abaixo do botão de aplicar. O mesmo botão está no
editor do projeto. Clicar outra vez, ou <kbd>Ctrl</kbd> + <kbd>Z</kbd>, volta ao sentido anterior.</p>
<div class="duas">{figura("42-inverter-fluxo", "O botão mostra o sentido atual")}<div>
<p>Acompanham o novo sentido: setas no 3D e nas peças, cesta do filtro Y, avisos de retenção, rotâmetro, trecho reto e
declividade (a correção automática passa a subir o lado de montante), fluxograma, simulação, desnível do cálculo, colunas
Início e Fim das listas e arquivo PCF.</p>
{nota("atencao", "O fluxo é um só em cada linha: se uma linha alimentada pelo meio corre para os dois lados, divida-a em duas. Uma peça invertida individualmente continua ao contrário da linha.")}</div></div>
<h3>Editor do projeto <kbd>F8</kbd></h3>
<p>Árvore com todas as linhas (com peças, instrumentos e suportes) e equipamentos, com filtro por tag. Em uma peça é
possível trocar o tipo, a tag, o trecho, a posição, o giro, o sentido e a folha de dados.</p>
{figura("21-editor-projeto", "Editor do projeto", "media")}
<h3>Seccionar e remover trechos</h3>
{passos(("Marcar no desenho", "Comando <code>CORTAR</code> ou clique direito na linha."),
        ("Clique dois pontos da mesma linha", "O trecho entre eles fica marcado. Repita para outros trechos."),
        ("Ajuste e aplique", "<kbd>F</kbd> troca as pontas criadas (livre, flange, tampão) · <kbd>⌫</kbd> desfaz a última marca · <kbd>Enter</kbd> aplica · <kbd>Esc</kbd> cancela."))}
<p>No editor, aba <i>Pontos</i>, há também <i>Seccionar a linha</i>, <i>Remover trecho(s)</i> e <i>Cortar o trecho em partes e suprimir</i>.
O primeiro pedaço mantém a tag; o outro vira uma linha nova.</p>
<h3>Mover e girar</h3>
<p>Ao mover ou girar uma linha ou equipamento, peças, suportes, tags e balões acompanham. Linhas ligadas não são
arrastadas junto: selecione-as juntas.</p>
{nota("atencao", "Editar a malha à mão ou aplicar escala irregular faz o objeto deixar de acompanhar os dados. Ao mover a linha-tronco, ajuste o ramal.")}
""")

capitulo("Inserir peças e suportes", f"""
<p>Escolha na paleta da direita (com busca) ou abra a janela com <kbd>F4</kbd>. Passe o mouse sobre o tubo: a peça
fantasma se alinha ao eixo e já desconta o tubo. Um clique insere; <kbd>Esc</kbd> sai.</p>
{esquema_peca()}
{tabela(("Tecla", "Efeito"), [("<kbd>R</kbd>", "gira 90° (volante, atuador, derivação)"), ("<kbd>[</kbd> <kbd>]</kbd>", "gira 15° para um lado ou outro"),
 ("<kbd>F</kbd>", "inverte o sentido do fluxo"), ("<kbd>T</kbd> ou <kbd>Tab</kbd>", "alterna flangeada / solda"),
 ("<kbd>S</kbd>", "suportes: troca o modo de fixação"), ("<kbd>N</kbd>", "suportes: próximo candidato de fixação"),
 ("número + <kbd>Enter</kbd>", "distância a partir do nó mais próximo, em metros"), ("<kbd>Esc</kbd>", "sai da ferramenta")])}
<div class="duas">{figura("22-inserir-peca", "Janela Inserir peça, com opções de inserção")}{figura("25-catalogo", "Catálogo visual: especificação, vista 3D e pontos P1, P2, P3")}</div>
{nota("dica", "<b>Auto-suportes</b> (comando <code>SUPORTES</code>) distribui apoios pelo vão máximo de referência. Apoio, guia e ancoragem descem ao piso ou nível 0; pendural e abraçadeira vão à laje, viga, pilar ou parede mais próxima.")}
{nota("atencao", "Válvula ou instrumento com diâmetro diferente do tubo recebe redução antes e depois. Em trecho curto, o programa alonga o lado livre; se as duas pontas estiverem presas a equipamentos, afaste um deles.")}
""")

capitulo("Catálogo de peças e instrumentos", catalogo_pecas())

capitulo("Instrumentos de medição", f"""
<p><kbd>F6</kbd> abre a lista. Os instrumentos <b>em linha</b> cortam o tubo e levam flanges; os de <b>tomada</b> ficam
sobre o tubo, com válvula de bloqueio. As teclas são as mesmas das peças. A tag segue o padrão ISA (FT-001, PT-002…)
e um balão aparece no desenho.</p>
<div class="duas">{figura("23-inserir-instrumento", "Inserir instrumento")}{figura("36-instrumentos", "Índice e catálogo de instrumentos")}</div>
{nota("norma", "A verificação confere trecho reto a montante e a jusante e a posição do rotâmetro. Valores típicos de catálogo: confirme com o fabricante.")}
""")

capitulo("Equipamentos", f"""
<p><kbd>F5</kbd> abre a lista com vista 3D. Equipamentos saem com bocais flangeados, tag automática e pedestal.</p>
{tabela(("Grupo", "Equipamento", "Prefixo", "Norma de referência"), [(e(c["grupo"]), f'<b>{e(c["nome"])}</b>', c["pref"], e(c["norma"])) for c in E.EQUIPAMENTOS.values()])}
<div class="duas">{figura("24-inserir-equipamento", "Inserir equipamento")}<div>
{tabela(("Tecla", "Efeito na inserção"), [("<kbd>R</kbd> ou número", "gira 90° / ângulo digitado"), ("<kbd>N</kbd>", "troca o bocal (ou o par de bocais)"),
 ("<kbd>E</kbd>", "liga/desliga o encaixe automático"), ("<kbd>B</kbd>", "liga/desliga o pedestal"), ("<kbd>Esc</kbd>", "sai")])}
<p>Perto da <b>ponta</b> de uma linha, o equipamento se alinha e liga o bocal. Sobre um <b>trecho reto</b>, a linha é
cortada e religada à entrada e à saída.</p></div></div>
{figura("35-equipamentos", "Lista de equipamentos e bocais", "baixa")}
<h3>Nivelamento e adaptação automáticos</h3>{esquema_nivel()}
<p>A cada criação, edição ou movimento, o bocal e o trecho que chega são nivelados: ajusta-se a altura do
equipamento ou cria-se um desvio em Z. Diâmetros e flanges diferentes recebem redução, flange ou junta de transição.
Alcance: ponta a até 30 cm do bocal em planta. A caixa <i>Nivelar… AUTOMATICAMENTE</i> desliga o recurso;
<code>NIVELAR</code> trata o desenho inteiro.</p>
{nota("norma", "Dimensões típicas e esquemáticas: use a folha de dados do fabricante. Vasos, caldeiras e trocadores: atenção à NR-13.")}
""")

capitulo("Biblioteca própria e modelos prontos", f"""
<p>Você pode desenhar, importar ou baixar um equipamento, instrumento ou peça e guardá-lo na <b>sua biblioteca</b>.
O item vira uma peça de verdade do programa: liga na tubulação, recebe tag e entra nas listas. Tudo fica na aba
<b>Biblioteca</b> da faixa.</p>{esquema_biblioteca()}
<h3>Os cinco tipos</h3>
{tabela(("Tipo", "Conexões que você marca", "No projeto"), [
 ("<b>Equipamento</b>", "1 ou mais bocais", "Tubulação liga nos bocais; tag, listas; escala uniforme"),
 ("<b>Peça em linha</b> (válvula, filtro…)", "2, alinhadas", "Corta o tubo, ocupa o face a face; flangeada ou não"),
 ("<b>Instrumento em linha</b>", "2, alinhadas", "Como a peça em linha, com balão e lista de instrumentos"),
 ("<b>Instrumento de tomada</b>", "1: a base", "Assenta sobre o tubo, com balão"),
 ("<b>Suporte</b>", "1: a face onde o tubo apoia", "Tamanho fixo (não estica até o piso)")])}
<h3>1. Criar o modelo</h3>
{passos(("Desenhar no próprio programa", "Aba <i>Modelar 3D</i>: retângulo, círculo, <i>Empurrar/Puxar</i>. Selecione a peça inteira e use <i>Grupo</i>."),
        ("Ou importar um arquivo", "<i>Biblioteca ▸ Importar modelo</i>: STEP, STL, OBJ, glTF/GLB ou COLLADA, até 60 MB."),
        ("Ou baixar", "<i>Biblioteca ▸ Baixar modelos</i> (veja adiante)."))}
<h3>2. Cadastrar</h3>
<p>Com o grupo selecionado, <i>Guardar na biblioteca</i> (<kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>B</kbd>).</p>
{figura("50-cadastro", "Cadastro de uma peça em linha: duas conexões marcadas", "media")}
{passos(("Preencha nome, tipo e prefixo da tag", "A descrição é o texto da lista de materiais. A massa é opcional."),
        ("Confira o tamanho", "STL e OBJ não dizem a unidade: escolha em <i>Unidade do arquivo</i> e veja as dimensões."),
        ("Ponha em pé", "Z é a vertical. Use <i>Girar 90°</i> se o modelo vier deitado."),
        ("Marque as conexões", "Arraste para girar a vista, a roda aproxima, e um <b>clique numa face plana</b> cria a conexão no centro dela."),
        ("Escolha o DN e confira a seta", "A seta aponta para fora da peça; em instrumento de tomada e suporte, para o lado do tubo. <i>Inverter direção</i> corrige."),
        ("Guarde", "O item aparece nas paletas, no grupo <i>Minha biblioteca</i>."))}
{nota("atencao", "Em peça em linha a 1ª conexão é a entrada e a 2ª a saída; as duas precisam estar alinhadas, de costas uma para a outra. Numa bomba, N1 é a sucção e N2 a descarga.")}
<p>Se as coordenadas da face não forem o ponto certo (um bocal sem face plana, por exemplo), digite X, Y, Z e a direção
na tabela.</p>
{figura("51-cadastro-equipamento", "Cadastro de um equipamento importado de STEP, com a função «tanque» na simulação", "media")}
<h3>3. Usar no desenho</h3>
<div class="duas">{figura("55-pecas-proprias", "«Inserir peça» com os itens próprios")}{figura("54-equipamentos-proprios", "«Inserir equipamento»")}</div>
{figura("57-projeto-com-itens", "Peça, instrumento, suporte e equipamento próprios no projeto", "media")}
<p>Insira como qualquer peça: pela paleta lateral, por <kbd>F4</kbd>, <kbd>F5</kbd> ou <kbd>F6</kbd>. Se o DN
cadastrado for diferente do tubo, o programa põe as reduções. <b>O projeto leva uma cópia dos itens usados</b>: ele abre
em outro computador mesmo sem a sua biblioteca.</p>
<h3>4. Gerenciar</h3>
{figura("52-minha-biblioteca", "Minha biblioteca", "media")}
<p><i>Editar</i> grava o item como novo: o que já está desenhado continua como era. <i>Excluir</i> apaga da biblioteca,
sem alterar projetos. A biblioteca fica em <code>%APPDATA%\\TubulacaoBIM\\biblioteca</code>; para levar a outro
computador, copie essa pasta e reabra o programa.</p>
<h3>Baixar modelos prontos</h3>
{figura("53-baixar", "Baixar modelos", "media")}
{tabela(("Aba", "Como usar"), [
 ("Biblioteca do FreeCAD", "Abra uma pasta, escolha um arquivo e <i>Baixar</i>. Licença CC-BY 3.0: cite a origem. Tem poucas peças de tubulação."),
 ("Endereço de um arquivo", "Cole o endereço <b>https</b> que termina no nome do arquivo (STEP, STL, OBJ ou GLB), até 50 MB."),
 ("Sites de fabricantes", "Abrem no navegador. Baixe em STEP e use <i>Importar modelo</i>. Leia as condições de uso de cada site.")])}
<p>Autor, licença e endereço de origem ficam gravados no item.</p>
{nota("atencao", "Modelo baixado é de terceiros: confira dimensões, norma e face a face com a folha de dados do fabricante antes de usar no projeto.")}
<h3>Limites da biblioteca</h3>
<ul><li>Não há peças de três ou mais vias (tês especiais).</li>
<li>O item tem tamanho fixo: outro DN é outro item (use <i>Duplicar</i> e troque o DN; a geometria não é redimensionada, exceto a escala dos equipamentos).</li>
<li>Até 200 mil triângulos por modelo; acima de 50 mil o programa avisa.</li>
<li>Não importa SketchUp, Revit nem desenhos nativos do AutoCAD 3D para a biblioteca.</li></ul>
""")

capitulo("Verificar o desenho", f"""
<p><kbd>Shift</kbd> + <kbd>F8</kbd>. Níveis: <b>Erro</b>, <b>Aviso</b> e <b>Info</b>. Clique duas vezes para selecionar
o item; os que têm solução permitem <i>Aplicar solução selecionada</i>.</p>
{figura("30-verificar", "Verificação do projeto de exemplo", "media")}
{tabela(("Grupo", "O que é conferido"), [("Interferências", "Tubo que invade equipamento, laje, viga ou parede modelados, ou fica a menos de 25 mm (mais o isolamento)"),
 ("Ligações", "Juntas, ângulos, declividade, bocais, derivações e transições de diâmetro, classe e material"),
 ("Suportes", "Vãos sem suporte"), ("Orientação", "Gaveta com volante para baixo, retenção em fluxo descendente, filtro mal orientado"),
 ("Fabricação", "Trechos curtos, pontas abertas, espessura ou classe insuficiente"), ("Tags", "Faltando ou repetidas")])}
{nota("atencao", "Aberturas em faces não são consideradas nas interferências. A verificação ajuda, mas não substitui a revisão do projetista.")}
""")

capitulo("Engenharia e simulação", f"""
<h3>Engenharia da linha (comando <code>ENG</code>)</h3>
<p>Informe material, pressão, temperatura, sobreespessura, fluido, vazão e isolamento. A memória de cálculo traz
espessura ASME B31.3 e série mínima, pressão máxima, teste hidrostático, classe de flange, perda de carga
(Darcy-Weisbach), pesos, pintura e flexibilidade simplificada. A segunda aba traz spools, soldas e lista de cortes.</p>
{figura("31-engenharia", "Engenharia da linha", "media")}
<h3>Simulação hidráulica <kbd>Shift</kbd> + <kbd>F5</kbd></h3>
{passos(("Informe a operação", "Bombas (ligada, vazão e altura nominais), vasos e tanques (nível e pressão), pontas livres e abertura das válvulas."),
        ("Simule", "Resultados por trecho, bombas com NPSH disponível, leituras de instrumentos e avisos."),
        ("Opere ao vivo", "No 3D, cinza sem fluxo, azul abaixo de 1 m/s, verde até 3 m/s e vermelho acima; setas no sentido real."),
        ("Simule no tempo", "Duração e passo, alarmes de nível, comandos de bomba e controle PI de válvula; gráfico, eventos e linha do tempo."))}
{figura("32-simulacao", "Simulação hidráulica", "media")}
{nota("atencao", "Modelo de estudo para líquidos, quase-estático: sem gás, vapor, compressores, inércia, golpe de aríete ou temperatura. Flexibilidade só entre dois ancoramentos. Para decisão de projeto, use ferramentas validadas.")}
""")

capitulo("Listas, tags e tabelas", f"""
<h3>Lista de materiais <kbd>F11</kbd></h3>
{figura("26-lista-materiais", "Quantitativos de todas as linhas ou da seleção, com exportação CSV", "baixa")}
<h3>Listas de projeto e pesos (<code>PESOS</code>)</h3>
{figura("29-listas-pesos", "Linhas com comprimento, pesos e centro de gravidade; válvulas, soldas, suportes, bocais e spools", "baixa")}
<h3>Tags (<code>TAGS</code> e <code>COMPLETAR</code>)</h3>
<p>Tudo sai com tag: linhas pela sigla do serviço, válvulas (HV, NRV), instrumentos (ISA), suportes, equipamentos e
bocais. <i>Completar tags</i> cria as que faltam e corrige repetidas.</p>
{figura("28-tags", "Lista de tags", "baixa")}
<h3>Tabelas dimensionais (<code>TABELAS</code>)</h3>
<p>Aço carbono, inox, galvanizado, PVC, CPVC, PEAD, PP-R, cobre, ferro fundido e dúctil; flanges ASME B16.5 e PN;
conexões B16.9; válvulas B16.10. Ative o <i>modo edição</i>, altere e salve como tabelas do usuário.</p>
{figura("27-tabelas", "Tabelas de referência", "media")}
{nota("norma", "Parte das tabelas foi lançada de memória das normas e itens marcados «aprox.» são estimativas. <b>Confira com a norma vigente e o catálogo do fabricante antes de comprar ou fabricar.</b> As regras de normas Petrobras não foram confirmadas.")}
""")

capitulo("Pranchas, isométricos e fluxograma", f"""
<h3>Pranchas <kbd>F12</kbd></h3>
{passos(("Prancha", "Formato A0 a A5, ANSI, ARCH, alongado ou personalizado; orientação e margem."),
        ("Vistas", "Planta, frentes, laterais e isométricos em janelas virtuais (o contorno não é impresso); escala automática, igual ou fixa."),
        ("Carimbo", "O padrão, com campos editáveis, ou importado de DXF/DWG com marcadores <code>{{CAMPO}}</code>."),
        ("Criar e exportar", "<i>Criar prancha</i>, ajuste no compositor e <i>Exportar PDF</i>. A guia <i>Modelo</i>, embaixo, volta ao 3D."))}
<div class="duas">{figura("33-pranchas", "Janela de pranchas")}{figura("40-prancha", "Compositor de folhas")}</div>
{figura("", "Prancha de exemplo exportada em PDF", "media", uri_pdf("40-prancha"))}
<h3>Isométrico automático <kbd>Shift</kbd> + <kbd>F6</kbd></h3>
<p>Uma folha A3 por linha (as selecionadas ou todas): cotas centro a centro, coordenadas, ligação das pontas, peças,
soldas numeradas, lista de materiais, lista de cortes e carimbo. <code>ISODXF</code> grava em DXF.</p>
{figura("", "Isométrico gerado da linha INC-001", "media", uri_pdf("41-isometrico"))}
{nota("atencao", "O isométrico não tem escala e não detecta cruzamentos na projeção. Seccione linhas muito longas. Um novo isométrico não substitui o anterior.")}
<h3>Fluxograma esquemático (<code>FLUXO</code>)</h3>
<p>Gera do 3D uma folha (ou DXF) com equipamentos, linhas no sentido do fluxo, válvulas, instrumentos, legenda e carimbo.</p>
{figura("34-fluxograma", "Opções do fluxograma", "baixa")}
<h3>Trocar arquivos</h3>
{tabela(("Formato", "Entrada", "Saída"), [("DXF / DWG", "sim", "vista em DXF; isométrico e fluxograma em DXF"), ("PCF (Isogen)", "—", "sim"),
 ("CSV", "—", "listas de materiais, projeto, tags e instrumentos"), ("PDF", "—", "pranchas e isométricos"),
 ("PNG / JPG", "como imagem", "foto da vista"), ("glTF, OBJ, STL, COLLADA", "sim (Arquivo ▸ Importar)", "sim (Arquivo ▸ Exportar)")])}
""")

por_apelido = [(f"<code>{a}</code>", e(r.replace(chr(10), " ")), e(g)) for g, _gr, r, _o, a, _i, _t, _d in C.todos()]
capitulo("Atalhos e linha de comando", f"""
<h3>Atalhos do teclado</h3>
<p>Lista tirada do próprio programa (também em <i>Ajuda ▸ Atalhos</i>).</p>
{tabela(("Tecla", "Comando"), [(teclas(t), e(n)) for t, n in atalhos])}
<h3>Apelidos da linha de comando <kbd>Ctrl</kbd> + <kbd>K</kbd></h3>
{tabela(("Digite", "Comando", "Aba"), por_apelido)}
""")

capitulo("Problemas comuns e limites", f"""
{tabela(("Sintoma", "O que fazer"), [("«Não há linhas de tubulação no desenho»", "Trace uma linha antes de inserir peças."),
 ("Item do catálogo desabilitado", "Não se aplica ao material ou diâmetro (ex.: flange em PVC)."),
 ("A peça não entra no trecho", "Trecho curto com as duas pontas presas: afaste um equipamento."),
 ("A simulação não reflete o desenho", "Depois de alterar o desenho, simule de novo."),
 ("Painel sumiu", "<i>Janela ▸ Painéis</i>. A posição padrão volta ao reabrir o programa."),
 ("A vista 3D fica em branco", "Atualize o driver de vídeo (é preciso OpenGL 3.3)."),
 ("O modelo importado ficou gigante ou minúsculo", "Troque a <i>Unidade do arquivo</i> no cadastro (STL e OBJ)."),
 ("«As duas conexões precisam estar alinhadas»", "Marque faces opostas e confira as setas, uma para cada lado."),
 ("O programa avisa um erro", "Envie o arquivo de registro em <code>%LOCALAPPDATA%\\TubulacaoBIM</code>.")])}
<h3>O que esta versão não faz</h3>
<ul><li>Não importa SketchUp (.skp) nem exporta o pacote IFC de entrega.</li>
<li>Não abre arquivos nativos de AVEVA, Plant 3D ou Revit.</li>
<li>Não verifica tensões e flexibilidade como CAESAR II ou AutoPIPE.</li>
<li>Os painéis voltam à posição padrão a cada abertura.</li>
<li>No IFC, linhas e equipamentos saem como <i>IfcBuildingElementProxy</i> (com a tag no nome), não como IfcPipeSegment.</li>
<li>O IFC do ArchBIM ou do EstrutCALC não se importa aqui: use o .igz do ArchBIM e o .ecalc do EstrutCALC.</li></ul>
<h3>Licença e créditos</h3>
<p>TubulacaoBIM {__version__}, software livre sob GPL-3.0-or-later, sem qualquer garantia. Baseado no IngeTrazo 0.6.4.2,
© 2026 Marco Sumari Tellez e colaboradores. Conversor DWG: LibreDWG (GPL-3.0). Leitor de STEP: gmsh (GPL-2.0-or-later). Qt e PySide6: LGPL-3.0.
O código-fonte acompanha a instalação.</p>
""")

sumario = "".join(f'<a href="#c{i}">{i}. {e(t)}</a>' for i, (t, _c) in enumerate(capitulos, 1))
logo = _uri(imagem_programa(256).toImage())
corpo = f"""<!doctype html><html lang="pt-BR"><head><meta charset="utf-8"><title>Manual do usuário — TubulacaoBIM</title>
<style>{CSS}</style></head><body><main>
<div class="capa"><img class="logo" src="{logo}" alt=""><h1>TubulacaoBIM</h1><h2>Manual do usuário · versão {__version__}</h2>
<img class="tela" src="{uri("02-projeto-iso")}" alt="Tela do programa">
<div class="faixinha"><b>Tubulação industrial e instalações residenciais em 3D</b><br>Traçado · peças · louças · equipamentos · verificação · cálculo · isométricos · pranchas · suíte BIM</div></div>
<section><h2>Sumário</h2><div class="sumario">{sumario}</div>
<h3>Como ler este manual</h3><p><kbd>Tecla</kbd> é uma tecla do teclado. <code>COMANDO</code> se digita na linha de comando.
<i>Menu ▸ Item</i> indica o caminho nos menus.</p>{nota("norma", "Tabelas e cálculos são de referência para pré-projeto. A responsabilidade técnica é de quem assina o projeto.")}</section>
""" + "".join(f'<section id="c{i}"><h2>{i}. {e(t)}</h2>{c}</section>' for i, (t, c) in enumerate(capitulos, 1)) + "</main></body></html>"

SAIDA.mkdir(parents=True, exist_ok=True)
pagina, pdf = SAIDA / "Manual_TubulacaoBIM.html", SAIDA / "Manual_TubulacaoBIM.pdf"
pagina.write_text(corpo, encoding="utf-8")
edge = next(p for p in (Path(r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"),
                        Path(r"C:\Program Files\Microsoft\Edge\Application\msedge.exe")) if p.is_file())
pdf.unlink(missing_ok=True)
with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as perfil:
    subprocess.run([str(edge), "--headless", "--disable-gpu", f"--user-data-dir={perfil}", "--no-pdf-header-footer",
                    f"--print-to-pdf={pdf}", pagina.as_uri()], timeout=180, check=True, capture_output=True)
d = QPdfDocument()
d.load(str(pdf))
assert d.pageCount() >= 15, d.pageCount()
print("manual:", d.pageCount(), "páginas,", pdf.stat().st_size // 1024, "KB")
if os.environ.get("PREVIA"):
    destino = Path(os.environ["PREVIA"])
    destino.mkdir(parents=True, exist_ok=True)
    minis = []
    for i in range(d.pageCount()):
        pg = d.render(i, QSize(420, 594))
        f = QImage(420, 594, QImage.Format_RGB32)
        f.fill(QColor("white"))
        q = QPainter(f)
        q.drawImage(0, 0, pg)
        q.end()
        minis.append(f)
    for k in range(0, len(minis), 8):
        folha = QImage(4 * 426, 2 * 600, QImage.Format_RGB32)
        folha.fill(QColor("#777"))
        q = QPainter(folha)
        for j, m in enumerate(minis[k:k + 8]):
            q.drawImage((j % 4) * 426 + 3, (j // 4) * 600 + 3, m)
        q.end()
        folha.save(str(destino / f"pag-{k // 8 + 1}.png"))
