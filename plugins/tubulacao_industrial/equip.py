# SPDX-License-Identifier: GPL-3.0-or-later
"""Equipamentos de processo: vasos de pressão, tanques, bombas, compressores, trocadores e caldeira.

Python puro (sem Qt). Cada equipamento é um dict (mm, graus)::

    dict(tipo, tag, x, y, z, yaw, D, L, escala, dn_proc, dn_aux, classe)

``construir`` devolve a malha em coordenadas do mundo e a lista de bocais (nozzles) com a posição da
face do flange e a direção de saída — é onde a tubulação se liga. As dimensões são TÍPICAS de projeto
(referência): o equipamento real vem do fabricante / folha de dados.
"""
from __future__ import annotations

import math

from . import modelo as M
from . import tabelas as T
from .modelo import Malha, add, base, caixa, casca, cross, mul, sub, tubo, unit, vlen

COR_VASO = (0.62, 0.68, 0.74)
COR_TANQUE = (0.78, 0.80, 0.82)
COR_BOMBA = (0.12, 0.38, 0.70)
COR_MOTOR = (0.18, 0.55, 0.36)
COR_COMP = (0.88, 0.55, 0.12)
COR_BASE = (0.28, 0.30, 0.34)
COR_SELA = (0.38, 0.41, 0.46)
COR_TROC = (0.70, 0.72, 0.75)
COR_PLACAS = (0.28, 0.55, 0.85)
COR_CALD = (0.78, 0.22, 0.20)
COR_FLANGE = T.COR_FLANGE

# ------------------------------------------------------------------ catálogo
EQUIPAMENTOS = {
    "VASO_VERT": dict(nome="Vaso de pressão vertical (com saia)", pref="V", grupo="Vasos de pressão",
                      descricao="Separador, pulmão ou reator vertical com tampos elípticos 2:1 e saia.",
                      norma="ASME VIII Div. 1 · ABNT NR-13", nr13="Sim (vaso de pressão — NR-13)",
                      aplicacao="Separação de fases, acumulação, reação, purga", editaveis=("D", "L"), D=1600.0, L=4000.0,
                      bocais="N1 entrada · N2 saída de gás (topo) · N3 saída de líquido · N4 PSV · M1 boca de visita"),
    "COLUNA": dict(nome="Coluna / torre", pref="C", grupo="Vasos de pressão",
                   descricao="Vaso vertical esbelto (destilação, absorção, stripping) com saia.",
                   norma="ASME VIII Div. 1 · ABNT NR-13", nr13="Sim (vaso de pressão — NR-13)",
                   aplicacao="Destilação, absorção, retificação", editaveis=("D", "L"), D=1200.0, L=12000.0,
                   bocais="N1 carga · N2 vapor (topo) · N3 refluxo · N4 fundo · M1 boca de visita"),
    "VASO_HORIZ": dict(nome="Vaso de pressão horizontal (2 selas)", pref="V", grupo="Vasos de pressão",
                       descricao="Separador bifásico, acumulador ou reservatório horizontal em selas (inclui pulmão de ar).",
                       norma="ASME VIII Div. 1 · ABNT NR-13", nr13="Sim (vaso de pressão — NR-13)",
                       aplicacao="Separação gás/líquido, pulmão de ar comprimido, acumulador", editaveis=("D", "L"),
                       D=1800.0, L=5000.0,
                       bocais="N1 entrada · N2 saída de gás · N3 saída de líquido · N4 dreno · N5 PSV · M1 boca de visita"),
    "VASO_ESF": dict(nome="Esfera de armazenamento", pref="V", grupo="Vasos de pressão",
                     descricao="Esfera sobre colunas para GLP e gases liquefeitos.", norma="ASME VIII Div. 1 · NR-13",
                     nr13="Sim (vaso de pressão — NR-13)", aplicacao="Armazenamento de GLP, propano, amônia", editaveis=("D",),
                     D=5000.0, L=0.0, bocais="N1 topo · N2 fundo · N3 PSV · M1 boca de visita"),
    "TANQUE_ATM": dict(nome="Tanque atmosférico vertical (teto cônico)", pref="TQ", grupo="Tanques",
                       descricao="Tanque cilíndrico vertical de fundo plano e teto cônico.",
                       norma="API 650 · ABNT NBR 7821", nr13="Não (atmosférico)",
                       aplicacao="Armazenamento de água, combustíveis e produtos químicos", editaveis=("D", "L"),
                       D=8000.0, L=8000.0, bocais="N1 saída · N2 entrada · N3 dreno · M1 manhole · N4 respiro (teto)"),
    "BOMBA_CENT": dict(nome="Bomba centrífuga horizontal", pref="P", grupo="Bombas",
                       descricao="Bomba de sucção axial com acionamento por motor elétrico sobre base comum.",
                       norma="API 610 · ISO 5199 · ABNT NBR 12285", nr13="Não",
                       aplicacao="Transferência de líquidos em geral", editaveis=("escala",), escala=1.0,
                       bocais="N1 sucção (axial) · N2 descarga (topo)"),
    "BOMBA_VERT": dict(nome="Bomba vertical in-line", pref="P", grupo="Bombas",
                       descricao="Bomba com bocais alinhados e motor vertical; ocupa pouco espaço.",
                       norma="ISO 5199 · API 610 (OH3)", nr13="Não", aplicacao="Recirculação, água gelada, pressurização",
                       editaveis=("escala",), escala=1.0, bocais="N1 sucção · N2 descarga (alinhados)"),
    "COMP_PARAF": dict(nome="Compressor de parafuso (skid)", pref="K", grupo="Compressores e sopradores",
                       descricao="Unidade de ar comprimido com motor, elemento de parafuso, separador e filtro de sucção.",
                       norma="API 619 · ISO 1217 · ABNT NR-13", nr13="Sim (vaso separador — NR-13)",
                       aplicacao="Ar comprimido industrial", editaveis=("escala",), escala=1.0,
                       bocais="N1 sucção (filtro) · N2 descarga (separador) · N3 dreno"),
    "COMP_ALT": dict(nome="Compressor alternativo (pistão)", pref="K", grupo="Compressores e sopradores",
                     descricao="Compressor de pistões opostos com garrafas de pulsação de sucção e descarga.",
                     norma="API 618 · ISO 13631", nr13="Sim (garrafas/vasos — NR-13)",
                     aplicacao="Gás natural, hidrogênio, ar de alta pressão", editaveis=("escala",), escala=1.0,
                     bocais="N1 sucção (garrafa) · N2 descarga (garrafa)"),
    "SOPRADOR": dict(nome="Soprador / ventilador centrífugo", pref="B", grupo="Compressores e sopradores",
                     descricao="Soprador de baixa pressão com voluta, entrada axial e motor.", norma="ISO 5801 · API 673",
                     nr13="Não", aplicacao="Aeração, transporte pneumático, combustão", editaveis=("escala",), escala=1.0,
                     bocais="N1 sucção (axial) · N2 descarga (topo)"),
    "TROC_CT": dict(nome="Trocador casco e tubos", pref="E", grupo="Trocadores e caldeira",
                    descricao="Trocador de calor horizontal (TEMA) com cabeçotes, selas e quatro bocais.",
                    norma="TEMA · ASME VIII Div. 1 · NR-13", nr13="Sim (vaso de pressão — NR-13)",
                    aplicacao="Aquecimento, resfriamento e condensação de processo", editaveis=("D", "L"), D=700.0,
                    L=4500.0, bocais="N1/N2 lado do casco · N3/N4 lado dos tubos"),
    "TROC_PLACAS": dict(nome="Trocador de placas gaxetado", pref="E", grupo="Trocadores e caldeira",
                        descricao="Pacote de placas entre dois cabeçotes, com quatro bocais no cabeçote fixo.",
                        norma="ASME VIII · EN 13445 · NR-13", nr13="Sim (conforme P×V — NR-13)",
                        aplicacao="Água gelada, utilidades, alimentos e bebidas", editaveis=("escala",), escala=1.0,
                        bocais="N1/N2 fluido quente · N3/N4 fluido frio"),
    "CALDEIRA": dict(nome="Caldeira flamotubular", pref="B", grupo="Trocadores e caldeira",
                     descricao="Gerador de vapor horizontal com porta, queimador, chaminé e selas.",
                     norma="ASME I · ABNT NR-13", nr13="Sim (caldeira — NR-13)",
                     aplicacao="Geração de vapor saturado", editaveis=("D", "L"), D=2000.0, L=5000.0,
                     bocais="N1 vapor · N2 água de alimentação · N3 purga · N4 PSV"),
}
GRUPOS_EQUIP = ["Vasos de pressão", "Tanques", "Bombas", "Compressores e sopradores", "Trocadores e caldeira"]
IFC = {"VASO_VERT": "IfcTank", "COLUNA": "IfcTank", "VASO_HORIZ": "IfcTank", "VASO_ESF": "IfcTank",
       "TANQUE_ATM": "IfcTank", "BOMBA_CENT": "IfcPump", "BOMBA_VERT": "IfcPump", "COMP_PARAF": "IfcCompressor",
       "COMP_ALT": "IfcCompressor", "SOPRADOR": "IfcFan", "TROC_CT": "IfcHeatExchanger",
       "TROC_PLACAS": "IfcHeatExchanger", "CALDEIRA": "IfcBoiler"}
NPS_ORDEM = [r["nps"] for r in sorted(T.ESPECS["ACO_B3610"]["rows"], key=lambda r: r["de"]) if r["dn"] >= 15]
DN_PROC_PADRAO = {"VASO_VERT": "6", "COLUNA": "8", "VASO_HORIZ": "6", "VASO_ESF": "8", "TANQUE_ATM": "8",
                  "BOMBA_CENT": "4", "BOMBA_VERT": "4", "COMP_PARAF": "3", "COMP_ALT": "4", "SOPRADOR": "6",
                  "TROC_CT": "4", "TROC_PLACAS": "3", "CALDEIRA": "4"}


def defaults(tipo, tag=""):
    c = EQUIPAMENTOS[tipo]
    extra = {"modelo": c["usuario"]} if "usuario" in c else {}       # a cópia vai junto no projeto
    return dict(**extra, tipo=tipo, tag=tag, x=0.0, y=0.0, z=0.0, yaw=0.0, D=float(c.get("D", 0.0)), L=float(c.get("L", 0.0)),
                escala=float(c.get("escala", 1.0)), ped=0.0, dn_proc=DN_PROC_PADRAO[tipo],
                dn_aux=nps_menor(DN_PROC_PADRAO[tipo], 2), classe="ASME 150")


def preencher(eq):
    ref = defaults(eq.get("tipo", "VASO_VERT"), eq.get("tag", ""))
    for k, v in ref.items():
        eq.setdefault(k, v)
    return eq


def nps_menor(nps, passos=1):
    i = NPS_ORDEM.index(nps) if nps in NPS_ORDEM else 0
    return NPS_ORDEM[max(0, i - passos)]


# ------------------------------------------------------------------ primitivas
def _seg(r):
    return 16 if r < 80 else (24 if r < 400 else 40)


def _cupula(m, centro, eixo, r, h, cor, seg=None, n=8):
    """Tampo elíptico (semi-elipsoide) com base em ``centro``, apontando para ``eixo``."""
    seg = seg or _seg(r)
    u, v = base(eixo)
    cs, rs = [], []
    for k in range(n + 1):
        b = (math.pi / 2) * k / n
        cs.append(add(centro, mul(eixo, h * math.sin(b))))
        rs.append(r * math.cos(b))
    casca(m, cs, [u] * (n + 1), [v] * (n + 1), rs, [0.0] * (n + 1), cor, seg, suave_long=True)


def _cil(m, p0, p1, r, cor, caps=True, seg=None):
    tubo(m, p0, p1, r, 0.0, cor, seg or _seg(r), caps, caps)


def _box(m, c, hx, hy, hz, cor):
    caixa(m, c, (1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0), hx, hy, hz, cor)


class _Ctx:
    def __init__(self, eq):
        self.eq = eq
        self.m = Malha()
        self.bocais = []
        self.s = float(eq.get("escala", 1.0) or 1.0)

    def _row(self, tam, nome=None):
        ov = (self.eq.get("bocais_ov") or {}).get(nome or "", {})
        nps = ov.get("nps") or {"proc": self.eq["dn_proc"], "sec": self.eq["dn_aux"]}.get(tam, tam)
        if nps not in NPS_ORDEM:
            nps = min(NPS_ORDEM, key=lambda n: abs(T.nps_pol(n) - T.nps_pol(str(nps))))
        return T.linha("ACO_B3610", nps)

    def bocal(self, nome, desc, pos, direcao, tam="proc", cor=COR_VASO, proj=None):
        """Bocal flangeado: pescoço + flange. ``pos`` está na superfície do equipamento."""
        eq = self.eq
        ov = (eq.get("bocais_ov") or {}).get(nome, {})
        r = self._row(tam, nome)
        d = unit(direcao)
        classe = ov.get("classe") or eq["classe"]
        fi = T.flange_dados(classe, nps=r["nps"] or None, dn=r["dn"])
        de = r["de"]
        t = T.espessura("ACO_B3610", r["id"], "STD")
        proj = proj if proj is not None else max(200.0, fi["y"] + 110.0) * max(0.6, min(1.4, self.s))
        if ov.get("proj"):
            proj = float(ov["proj"])
        face = add(pos, mul(d, proj))
        tubo(self.m, pos, face, de / 2.0, max(de / 2.0 - t, 0.1), cor, _seg(de / 2.0), False, False)
        tubo(self.m, sub(face, mul(d, fi["t"])), face, fi["od"] / 2.0, max(de / 2.0 - t, 0.1), COR_FLANGE,
             _seg(fi["od"] / 2.0), True, True)
        self.bocais.append(dict(nome=nome, desc=desc, pos=face, dir=d, nps=r["nps"], dn=r["dn"], de=de, classe=classe,
                                row=r["id"], tag=("%s-%s" % (eq["tag"], nome)) if eq.get("tag") else ""))


# ------------------------------------------------------------------ construtores por tipo
def _vaso_vertical(c, coluna=False):
    eq, m = c.eq, c.m
    D, H = eq["D"], eq["L"]
    r, h = D / 2.0, D / 4.0
    zs = 1000.0 if coluna else max(600.0, 0.18 * D)
    _cil(m, (0, 0, 0), (0, 0, zs), r * 0.98, COR_SELA)
    _cil(m, (0, 0, 0), (0, 0, 30), r * 1.15, COR_BASE)
    _cil(m, (0, 0, zs), (0, 0, zs + H), r, COR_VASO, False)
    _cupula(m, (0, 0, zs), (0, 0, -1), r, h, COR_VASO)
    _cupula(m, (0, 0, zs + H), (0, 0, 1), r, h, COR_VASO)
    topo = zs + H + h
    if not coluna:
        c.bocal("N1", "Entrada", (r, 0, zs + 0.70 * H), (1, 0, 0), "proc")
        c.bocal("N2", "Saída de gás", (0, 0, topo), (0, 0, 1), "proc")
        c.bocal("N3", "Saída de líquido", (-r, 0, zs + 0.08 * H), (-1, 0, 0), "proc")
        x = 0.45 * r
        c.bocal("N4", "PSV (válvula de segurança)", (x, 0, zs + H + h * math.sqrt(1 - (x / r) ** 2)), (0, 0, 1), "3")
        c.bocal("M1", "Boca de visita 20\"", (0, r, zs + 0.38 * H), (0, 1, 0), "20", proj=180.0)
    else:
        c.bocal("N1", "Carga", (r, 0, zs + 0.50 * H), (1, 0, 0), "proc")
        c.bocal("N2", "Vapor de topo", (0, 0, topo), (0, 0, 1), "proc")
        c.bocal("N3", "Refluxo", (-r, 0, zs + 0.92 * H), (-1, 0, 0), "sec")
        c.bocal("N4", "Produto de fundo", (-r, 0, zs + 0.03 * H), (-1, 0, 0), "sec")
        c.bocal("M1", "Boca de visita 20\"", (0, r, zs + 0.25 * H), (0, 1, 0), "20", proj=180.0)
    # escada vertical simples
    _box(m, (0, -(r + 140.0), (zs + H) / 2.0), 20, 160, (zs + H) / 2.0, COR_BASE)


def _vaso_horizontal(c):
    eq, m = c.eq, c.m
    D, L = eq["D"], eq["L"]
    r, h = D / 2.0, D / 4.0
    zc = 700.0 + r
    _cil(m, (-L / 2, 0, zc), (L / 2, 0, zc), r, COR_VASO, False)
    _cupula(m, (-L / 2, 0, zc), (-1, 0, 0), r, h, COR_VASO)
    _cupula(m, (L / 2, 0, zc), (1, 0, 0), r, h, COR_VASO)
    for sx in (-0.32, 0.32):
        x = sx * L
        hz = (zc - r * 0.8) / 2.0
        _box(m, (x, 0, hz), 150, r * 0.9, hz, COR_SELA)
        _box(m, (x, 0, 12), 190, r * 1.0, 12, COR_BASE)
        tubo(m, (x - 120, 0, zc), (x + 120, 0, zc), r * 1.035, r * 0.99, COR_SELA, _seg(r), False, False)
    c.bocal("N1", "Entrada", (-0.32 * L, 0, zc + r), (0, 0, 1), "proc")
    c.bocal("N2", "Saída de gás", (0.32 * L, 0, zc + r), (0, 0, 1), "proc")
    c.bocal("N3", "Saída de líquido", (0.22 * L, 0, zc - r), (0, 0, -1), "proc")
    c.bocal("N4", "Dreno", (-0.22 * L, 0, zc - r), (0, 0, -1), "sec")
    c.bocal("N5", "PSV (válvula de segurança)", (0.10 * L, 0, zc + r), (0, 0, 1), "3")
    c.bocal("M1", "Boca de visita 20\"", (-0.08 * L, 0, zc + r), (0, 0, 1), "20", proj=180.0)


def _esfera(c):
    eq, m = c.eq, c.m
    D = eq["D"]
    r = D / 2.0
    zc = r + 1800.0
    _cupula(m, (0, 0, zc), (0, 0, 1), r, r, COR_VASO, 32, 12)
    _cupula(m, (0, 0, zc), (0, 0, -1), r, r, COR_VASO, 32, 12)
    for k in range(8):
        a = math.pi * k / 4.0
        x, y = 0.9 * r * math.cos(a), 0.9 * r * math.sin(a)
        zt = zc - math.sqrt(r * r - (0.9 * r) ** 2)
        _cil(m, (x, y, 0), (x, y, zt), 130.0, COR_SELA)
        _cil(m, (x, y, 0), (x, y, 25), 240.0, COR_BASE)
    c.bocal("N1", "Topo (entrada/saída)", (0, 0, zc + r), (0, 0, 1), "proc")
    c.bocal("N2", "Fundo (saída)", (0, 0, zc - r), (0, 0, -1), "proc")
    xs = 0.3 * r
    zz = math.sqrt(r * r - xs * xs)
    c.bocal("N3", "PSV (válvula de segurança)", (xs, 0, zc + zz), (0, 0, 1), "4")
    c.bocal("M1", "Boca de visita 20\"", (-xs, 0, zc + zz), (0, 0, 1), "20", proj=180.0)


def _tanque(c):
    eq, m = c.eq, c.m
    D, H = eq["D"], eq["L"]
    r = D / 2.0
    _cil(m, (0, 0, 0), (0, 0, H), r, COR_TANQUE, False, 48)
    _cil(m, (0, 0, 0), (0, 0, 14), r * 1.02, COR_BASE, True, 48)
    rise = r / 6.0
    u, v = base((0, 0, 1))
    casca(m, [(0, 0, H), (0, 0, H + rise)], [u, u], [v, v], [r * 1.01, 0.0], [0.0, 0.0], (0.86, 0.87, 0.88), 48)
    _cil(m, (0, 0, H * 0.985), (0, 0, H * 0.985 + 90), r * 1.03, COR_BASE, False, 48)
    c.bocal("N1", "Saída", (r, 0, 300), (1, 0, 0), "proc", COR_TANQUE)
    c.bocal("N2", "Entrada", (0, r, 0.85 * H), (0, 1, 0), "proc", COR_TANQUE)
    c.bocal("N3", "Dreno", (0, -r, 150), (0, -1, 0), "sec", COR_TANQUE)
    c.bocal("M1", "Manhole 24\"", (-r, 0, 900), (-1, 0, 0), "24", COR_TANQUE, 220.0)
    c.bocal("N4", "Respiro (teto)", (0, 0, H + rise), (0, 0, 1), "4", COR_TANQUE, 250.0)
    # escada
    _box(m, (-(r * 0.72), -(r * 0.72), H / 2.0), 30, 160, H / 2.0, COR_BASE)


def _bomba_centrifuga(c):
    m, s = c.m, c.s
    zc = 150 + 260 * s
    _box(m, (0, 0, 75), 950 * s, 320 * s, 75, COR_BASE)
    _cil(m, (-650 * s, 0, zc), (-380 * s, 0, zc), 260 * s, COR_BOMBA, True, 32)
    _cil(m, (-380 * s, 0, zc), (-300 * s, 0, zc), 200 * s, COR_BOMBA, True, 32)
    _cil(m, (-300 * s, 0, zc), (-150 * s, 0, zc), 120 * s, COR_SELA, True, 24)
    _box(m, (-30 * s, 0, zc), 120 * s, 150 * s, 150 * s, (0.8, 0.8, 0.2))
    _cil(m, (90 * s, 0, zc), (900 * s, 0, zc), 230 * s, COR_MOTOR, True, 32)
    _box(m, (500 * s, 0, zc + 270 * s), 110 * s, 90 * s, 70 * s, COR_BASE)
    _box(m, (-480 * s, 0, 150 + 60 * s), 120 * s, 150 * s, 60 * s, COR_BOMBA)
    c.bocal("N1", "Sucção", (-650 * s, 0, zc), (-1, 0, 0), "proc", COR_BOMBA)
    c.bocal("N2", "Descarga", (-500 * s, 0, zc + 260 * s), (0, 0, 1), "sec", COR_BOMBA)


def _bomba_vertical(c):
    m, s = c.m, c.s
    zc = 800 * s
    _cil(m, (-260 * s, 0, zc), (260 * s, 0, zc), 200 * s, COR_BOMBA, True, 32)
    _cil(m, (0, 0, zc), (0, 0, zc + 320 * s), 130 * s, COR_SELA, True, 24)
    _cil(m, (0, 0, zc + 320 * s), (0, 0, zc + 970 * s), 230 * s, COR_MOTOR, True, 32)
    _box(m, (0, 0, zc + 1040 * s), 90 * s, 90 * s, 70 * s, COR_BASE)
    for sx in (-170, 170):
        _cil(m, (sx * s, 0, 0), (sx * s, 0, zc - 200 * s), 40 * s, COR_SELA, True, 12)
        _box(m, (sx * s, 0, 12), 120 * s, 120 * s, 12, COR_BASE)
    c.bocal("N1", "Sucção", (-260 * s, 0, zc), (-1, 0, 0), "proc", COR_BOMBA)
    c.bocal("N2", "Descarga", (260 * s, 0, zc), (1, 0, 0), "proc", COR_BOMBA)


def _comp_parafuso(c):
    m, s = c.m, c.s
    _box(m, (0, 0, 100), 1600 * s, 750 * s, 100, COR_BASE)
    zc = 200 + 330 * s
    _cil(m, (-1300 * s, 0, zc), (-250 * s, 0, zc), 330 * s, COR_MOTOR, True, 32)
    _box(m, (150 * s, 0, 200 + 310 * s), 380 * s, 320 * s, 310 * s, COR_COMP)
    _cil(m, (150 * s, 0, 200 + 620 * s), (150 * s, 0, 200 + 1050 * s), 150 * s, COR_BASE, True, 24)
    xs = 1100 * s
    _cil(m, (xs, 0, 200), (xs, 0, 200 + 1300 * s), 300 * s, COR_COMP, True, 32)
    _cupula(m, (xs, 0, 200 + 1300 * s), (0, 0, 1), 300 * s, 120 * s, COR_COMP, 32)
    _box(m, (-300 * s, 0, 200 + 330 * s * 2 + 220 * s), 650 * s, 330 * s, 190 * s, (0.55, 0.58, 0.62))
    c.bocal("N1", "Sucção (filtro)", (150 * s, 0, 200 + 1050 * s), (0, 0, 1), "proc", COR_COMP)
    c.bocal("N2", "Descarga (ar comprimido)", (xs, 0, 200 + 1420 * s), (0, 0, 1), "sec", COR_COMP)
    c.bocal("N3", "Dreno de condensado", (xs + 300 * s, 0, 350), (1, 0, 0), "1", COR_COMP)


def _comp_alternativo(c):
    m, s = c.m, c.s
    _box(m, (0, 0, 120), 1500 * s, 1500 * s, 120, COR_BASE)
    zc = 240 + 400 * s
    _box(m, (0, 0, zc), 500 * s, 450 * s, 400 * s, COR_COMP)
    _cil(m, (-1450 * s, 0, zc), (-520 * s, 0, zc), 330 * s, COR_MOTOR, True, 32)
    for sg in (-1, 1):
        _cil(m, (0, sg * 450 * s, zc), (0, sg * 1050 * s, zc), 230 * s, COR_COMP, True, 28)
        _cil(m, (0, sg * 1050 * s, zc), (0, sg * 1150 * s, zc), 260 * s, COR_BASE, True, 28)
        _cil(m, (0, sg * 800 * s, zc + 230 * s), (0, sg * 800 * s, zc + 1500 * s), 210 * s, COR_VASO, True, 28)
        _cupula(m, (0, sg * 800 * s, zc + 1500 * s), (0, 0, 1), 210 * s, 70 * s, COR_VASO, 28)
    c.bocal("N1", "Sucção", (0, -800 * s, zc + 1570 * s), (0, 0, 1), "proc", COR_VASO)
    c.bocal("N2", "Descarga", (0, 800 * s, zc + 1570 * s), (0, 0, 1), "sec", COR_VASO)


def _soprador(c):
    m, s = c.m, c.s
    _box(m, (0, 0, 80), 900 * s, 700 * s, 80, COR_BASE)
    zc = 160 + 520 * s
    _cil(m, (0, -200 * s, zc), (0, 200 * s, zc), 520 * s, COR_BOMBA, True, 40)
    _box(m, (0, 0, zc + 560 * s), 230 * s, 190 * s, 190 * s, COR_BOMBA)
    u, v = base((0, -1, 0))
    casca(m, [(0, -200 * s, zc), (0, -520 * s, zc)], [u, u], [v, v], [260 * s, 200 * s], [0.0, 0.0], COR_BOMBA, 32)
    _cil(m, (0, 200 * s, zc), (0, 1000 * s, zc), 260 * s, COR_MOTOR, True, 32)
    c.bocal("N1", "Sucção", (0, -520 * s, zc), (0, -1, 0), "proc", COR_BOMBA)
    c.bocal("N2", "Descarga", (0, 0, zc + 750 * s), (0, 0, 1), "proc", COR_BOMBA)


def _troc_casco_tubos(c):
    eq, m = c.eq, c.m
    D, L = eq["D"], eq["L"]
    r = D / 2.0
    zc = 650.0 + r
    xs0, xs1 = -0.40 * L, 0.40 * L
    _cil(m, (xs0, 0, zc), (xs1, 0, zc), r, COR_TROC, False)
    for sg in (-1, 1):
        x0, x1 = sg * 0.40 * L, sg * 0.50 * L
        _cil(m, (x0, 0, zc), (x1, 0, zc), r * 1.0, COR_PLACAS, False)
        _cil(m, (x0 - 30, 0, zc), (x0 + 30, 0, zc), r * 1.14, COR_FLANGE, True)
        _cupula(m, (x1, 0, zc), (sg, 0, 0), r, r * 0.5, COR_PLACAS)
    for sx in (-0.25, 0.25):
        x = sx * L
        hz = (zc - r * 0.8) / 2.0
        _box(m, (x, 0, hz), 120, r * 0.9, hz, COR_SELA)
        _box(m, (x, 0, 12), 160, r * 1.0, 12, COR_BASE)
    c.bocal("N1", "Casco — entrada", (-0.30 * L, 0, zc + r), (0, 0, 1), "proc", COR_TROC)
    c.bocal("N2", "Casco — saída", (0.30 * L, 0, zc - r), (0, 0, -1), "proc", COR_TROC)
    c.bocal("N3", "Tubos — entrada", (-0.45 * L, 0, zc + r), (0, 0, 1), "sec", COR_PLACAS)
    c.bocal("N4", "Tubos — saída", (0.45 * L, 0, zc + r), (0, 0, 1), "sec", COR_PLACAS)


def _troc_placas(c):
    m, s = c.m, c.s
    Lq = 1400.0 * s
    zc = 150 + 620 * s
    _box(m, (0, 0, 75), (Lq / 2 + 250 * s), 420 * s, 75, COR_BASE)
    _box(m, (-Lq / 2, 0, zc), 40 * s, 360 * s, 620 * s, COR_TROC)
    _box(m, (Lq / 2, 0, zc), 40 * s, 360 * s, 620 * s, COR_TROC)
    _box(m, (0, 0, zc), (Lq / 2 - 40 * s), 300 * s, 570 * s, COR_PLACAS)
    for sz in (-1, 1):
        _cil(m, (-Lq / 2 - 90 * s, 0, zc + sz * 520 * s), (Lq / 2 + 90 * s, 0, zc + sz * 520 * s), 18 * s, COR_SELA, True, 12)
    _cil(m, (-Lq / 2 - 90 * s, 0, zc + 560 * s - 20), (-Lq / 2 - 90 * s, 0, zc + 560 * s + 20), 36 * s, COR_BASE, True, 12)
    ys = 180 * s
    zs = 440 * s
    c.bocal("N1", "Quente — entrada", (-Lq / 2 - 40 * s, -ys, zc + zs), (-1, 0, 0), "proc", COR_TROC)
    c.bocal("N2", "Quente — saída", (-Lq / 2 - 40 * s, ys, zc - zs), (-1, 0, 0), "proc", COR_TROC)
    c.bocal("N3", "Frio — entrada", (-Lq / 2 - 40 * s, ys, zc + zs), (-1, 0, 0), "proc", COR_TROC)
    c.bocal("N4", "Frio — saída", (-Lq / 2 - 40 * s, -ys, zc - zs), (-1, 0, 0), "proc", COR_TROC)


def _caldeira(c):
    eq, m = c.eq, c.m
    D, L = eq["D"], eq["L"]
    r = D / 2.0
    zc = 500.0 + r
    _cil(m, (-L / 2, 0, zc), (L / 2, 0, zc), r, COR_CALD, False)
    _cupula(m, (L / 2, 0, zc), (1, 0, 0), r, r * 0.25, COR_CALD)
    _cil(m, (-L / 2 - 140, 0, zc), (-L / 2, 0, zc), r * 1.04, (0.55, 0.15, 0.14), True)
    _box(m, (-L / 2 - 420, 0, zc), 280, 380, 330, COR_BASE)
    _cil(m, (-L / 2 - 140, 0, zc), (-L / 2 - 560, 0, zc), 160, (0.2, 0.2, 0.22), True, 24)
    _cil(m, (0.42 * L, 0, zc + r * 0.5), (0.42 * L, 0, zc + r + 3500), 260, COR_BASE, True, 28)
    for sx in (-0.30, 0.30):
        x = sx * L
        hz = (zc - r * 0.8) / 2.0
        _box(m, (x, 0, hz), 140, r * 0.9, hz, COR_SELA)
        _box(m, (x, 0, 12), 180, r * 1.0, 12, COR_BASE)
    c.bocal("N1", "Vapor", (0.0, 0, zc + r), (0, 0, 1), "proc", COR_CALD)
    c.bocal("N2", "Água de alimentação", (-0.25 * L, 0, zc + r), (0, 0, 1), "sec", COR_CALD)
    c.bocal("N3", "Purga", (0.20 * L, 0, zc - r), (0, 0, -1), "2", COR_CALD)
    c.bocal("N4", "PSV (válvula de segurança)", (0.18 * L, 0, zc + r), (0, 0, 1), "3", COR_CALD)


_CONSTRUTORES = {
    "VASO_VERT": lambda c: _vaso_vertical(c, False), "COLUNA": lambda c: _vaso_vertical(c, True),
    "VASO_HORIZ": _vaso_horizontal, "VASO_ESF": _esfera, "TANQUE_ATM": _tanque, "BOMBA_CENT": _bomba_centrifuga,
    "BOMBA_VERT": _bomba_vertical, "COMP_PARAF": _comp_parafuso, "COMP_ALT": _comp_alternativo, "SOPRADOR": _soprador,
    "TROC_CT": _troc_casco_tubos, "TROC_PLACAS": _troc_placas, "CALDEIRA": _caldeira,
}


# ------------------------------------------------------------------ montagem
def _rot(p, ca, sa):
    return (p[0] * ca - p[1] * sa, p[0] * sa + p[1] * ca, p[2])


def _mundo(eq, p):
    ca, sa = math.cos(math.radians(eq["yaw"])), math.sin(math.radians(eq["yaw"]))
    q = _rot(p, ca, sa)
    return (q[0] + eq["x"], q[1] + eq["y"], q[2] + eq["z"])


def _pedestal(c):
    """Base de concreto (pedestal) sob o equipamento, até o piso/nível 0 — mesmo princípio das bases de tubulação."""
    h = float(c.eq.get("ped", 0.0) or 0.0)
    if h <= 5.0:
        return
    pts = [p for f in c.m.f for p in f[0]]
    if not pts:
        return
    base = [p for p in pts if p[2] <= 60.0] or pts
    x0, x1 = min(p[0] for p in base) - 80.0, max(p[0] for p in base) + 80.0
    y0, y1 = min(p[1] for p in base) - 80.0, max(p[1] for p in base) + 80.0
    _box(c.m, ((x0 + x1) / 2, (y0 + y1) / 2, -h / 2), (x1 - x0) / 2, (y1 - y0) / 2, h / 2, (0.66, 0.66, 0.64))


def construir_local(eq):
    """Malha e bocais no referencial do equipamento (origem na base, +X no comprimento)."""
    preencher(eq)
    c = _Ctx(eq)
    _CONSTRUTORES[eq["tipo"]](c)
    _pedestal(c)
    return c.m, c.bocais


def para_mundo(eq, malha, bocais):
    """Aplica rotação (yaw) + translação. -> (Malha, bocais, altura)."""
    out = Malha()
    ca, sa = math.cos(math.radians(eq["yaw"])), math.sin(math.radians(eq["yaw"]))
    zmax = 0.0
    for pts, bur, cor in malha.f:
        np_ = [(_rot(p, ca, sa)[0] + eq["x"], _rot(p, ca, sa)[1] + eq["y"], p[2] + eq["z"]) for p in pts]
        nb = [[(_rot(p, ca, sa)[0] + eq["x"], _rot(p, ca, sa)[1] + eq["y"], p[2] + eq["z"]) for p in h] for h in bur] \
            if bur else None
        out.f.append((np_, nb, cor))
        zmax = max(zmax, max(p[2] for p in pts))
    out.suave = set(malha.suave)
    out.macia = malha.macia
    bs = []
    for b in bocais:
        d = dict(b)
        d["pos"] = _mundo(eq, b["pos"])
        dr = _rot(b["dir"], ca, sa)
        d["dir"] = dr
        bs.append(d)
    return out, bs, zmax + eq["z"]


def construir(eq):
    """-> dict(malha, bocais, altura) em coordenadas do mundo."""
    ml, bocais = construir_local(eq)
    m, bs, alt = para_mundo(eq, ml, bocais)
    return dict(malha=m, bocais=bs, altura=alt)


def rotulo_bocal(b):
    """Diâmetro do bocal para listas: NPS (aço) ou DE/DN (bocal de PVC da linha residencial)."""
    if b.get("nps"):
        return 'NPS %s"' % b["nps"]
    return ("DN %d" % b["dn"]) if b.get("spec") == "PVC_5688" else "DE %g" % b["de"]


def nome_equip(eq):
    cat = EQUIPAMENTOS[eq["tipo"]]
    return "%s · %s" % (eq["tag"] or cat["pref"], cat["nome"])


def dimensoes_txt(eq):
    cat = EQUIPAMENTOS[eq["tipo"]]
    ed = cat["editaveis"]
    if "D" in ed and "L" in ed:
        return "Ø%.0f × %.0f mm" % (eq["D"], eq["L"])
    if "D" in ed:
        return "Ø%.0f mm" % eq["D"]
    return "porte ×%.2f" % eq["escala"]


# ------------------------------------------------------------------ verificações
def verificar_equip(equips, linhas):
    """equips = [(chave, eq com 'bocais')], linhas = [(chave, linha)] -> [(nivel, tag, chave, texto)]."""
    out = []
    pontas = []
    for _c, l in linhas:
        P = l.get("pontos") or []
        if len(P) >= 2:
            pontas += [tuple(P[0]), tuple(P[-1])]
    for ch, eq in equips:
        for b in eq.get("bocais", []):
            if not any(vlen(sub(p, tuple(b["pos"]))) < 130.0 for p in pontas):
                out.append(("info", eq["tag"] or eq["tipo"], ch, "Bocal %s (%s, %s) sem tubulação ligada." %
                            (b["nome"], b["desc"], rotulo_bocal(b))))
    return out


from . import equip_res  # noqa: E402,F401  (louças, metais e caixas da linha residencial)
