# SPDX-License-Identifier: GPL-3.0-or-later
"""Tabelas de tubulação industrial usadas no Brasil (dimensões em mm).

ATENÇÃO: valores de REFERÊNCIA para pré-projeto e modelagem 3D. Parte vem de
memória das normas (ASME B36.10M/B36.19M/B16.5/B16.9/B16.10, ABNT NBR 5580,
5590, 5648, 5688, 13206, 15561, 15813, 7675). Confira com a norma/catálogo do
fabricante antes de fabricar. Linhas marcadas "aprox." são estimativas.

Tudo é editável sem mexer no código: crie ``tabelas_usuario.json`` nesta
pasta (veja ``tabelas_usuario_exemplo.json``) para sobrescrever ou acrescentar.
"""
from __future__ import annotations

import json
import math
import os

AQUI = os.path.dirname(os.path.abspath(__file__))
DADOS = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "TubulacaoBIM", "dados")
os.makedirs(DADOS, exist_ok=True)
ARQ_USUARIO = os.path.join(DADOS, "tabelas_usuario.json")

# ---------------------------------------------------------------- aço B36.10
# nps: (OD, {schedule: espessura})
_ACO = {
    "1/8": (10.3, {"10S": 1.24, "40": 1.73, "80": 2.41}),
    "1/4": (13.7, {"10S": 1.65, "40": 2.24, "80": 3.02}),
    "3/8": (17.1, {"10S": 1.65, "40": 2.31, "80": 3.20}),
    "1/2": (21.3, {"5S": 1.65, "10S": 2.11, "40": 2.77, "80": 3.73, "160": 4.78, "XXS": 7.47}),
    "3/4": (26.7, {"5S": 1.65, "10S": 2.11, "40": 2.87, "80": 3.91, "160": 5.56, "XXS": 7.82}),
    "1": (33.4, {"5S": 1.65, "10S": 2.77, "40": 3.38, "80": 4.55, "160": 6.35, "XXS": 9.09}),
    "1-1/4": (42.2, {"5S": 1.65, "10S": 2.77, "40": 3.56, "80": 4.85, "160": 6.35, "XXS": 9.70}),
    "1-1/2": (48.3, {"5S": 1.65, "10S": 2.77, "40": 3.68, "80": 5.08, "160": 7.14, "XXS": 10.15}),
    "2": (60.3, {"5S": 1.65, "10S": 2.77, "40": 3.91, "80": 5.54, "160": 8.74, "XXS": 11.07}),
    "2-1/2": (73.0, {"5S": 2.11, "10S": 3.05, "40": 5.16, "80": 7.01, "160": 9.53, "XXS": 14.02}),
    "3": (88.9, {"5S": 2.11, "10S": 3.05, "40": 5.49, "80": 7.62, "160": 11.13, "XXS": 15.24}),
    "3-1/2": (101.6, {"5S": 2.11, "10S": 3.05, "40": 5.74, "80": 8.08, "XXS": 16.15}),
    "4": (114.3, {"5S": 2.11, "10S": 3.05, "40": 6.02, "80": 8.56, "120": 11.13, "160": 13.49, "XXS": 17.12}),
    "5": (141.3, {"5S": 2.77, "10S": 3.40, "40": 6.55, "80": 9.53, "120": 12.70, "160": 15.88, "XXS": 19.05}),
    "6": (168.3, {"5S": 2.77, "10S": 3.40, "40": 7.11, "80": 10.97, "120": 14.27, "160": 18.26, "XXS": 21.95}),
    "8": (219.1, {"5S": 2.77, "10S": 3.76, "10": 3.76, "20": 6.35, "30": 7.04, "40": 8.18, "60": 10.31,
                  "80": 12.70, "100": 15.09, "120": 18.26, "140": 20.62, "160": 23.01, "XXS": 22.23}),
    "10": (273.1, {"5S": 3.40, "10S": 4.19, "10": 4.19, "20": 6.35, "30": 7.80, "40": 9.27, "60": 12.70,
                   "80": 15.09, "100": 18.26, "120": 21.44, "140": 25.40, "160": 28.58, "STD": 9.27,
                   "XS": 12.70, "XXS": 25.40}),
    "12": (323.9, {"5S": 3.96, "10S": 4.57, "10": 4.57, "20": 6.35, "30": 8.38, "40": 10.31, "60": 14.27,
                   "80": 17.48, "100": 21.44, "120": 25.40, "140": 28.58, "160": 33.32, "STD": 9.53,
                   "XS": 12.70, "XXS": 25.40}),
    "14": (355.6, {"5S": 3.96, "10S": 4.78, "10": 6.35, "20": 7.92, "30": 9.53, "40": 11.13, "60": 15.09,
                   "80": 19.05, "100": 23.83, "120": 27.76, "140": 31.75, "160": 35.71, "STD": 9.53,
                   "XS": 12.70}),
    "16": (406.4, {"5S": 4.19, "10S": 4.78, "10": 6.35, "20": 7.92, "30": 9.53, "40": 12.70, "60": 16.66,
                   "80": 21.44, "100": 26.19, "120": 30.96, "140": 36.53, "160": 40.49, "STD": 9.53,
                   "XS": 12.70}),
    "18": (457.2, {"5S": 4.19, "10S": 4.78, "10": 6.35, "20": 7.92, "30": 11.13, "40": 14.27, "60": 19.05,
                   "80": 23.83, "100": 29.36, "120": 34.93, "140": 39.67, "160": 45.24, "STD": 9.53,
                   "XS": 12.70}),
    "20": (508.0, {"5S": 4.78, "10S": 5.54, "10": 6.35, "20": 9.53, "30": 12.70, "40": 15.09, "60": 20.62,
                   "80": 26.19, "100": 32.54, "120": 38.10, "140": 44.45, "160": 50.01, "STD": 9.53,
                   "XS": 12.70}),
    "24": (609.6, {"5S": 5.54, "10S": 6.35, "10": 6.35, "20": 9.53, "30": 14.27, "40": 17.48, "60": 24.59,
                   "80": 30.96, "100": 38.89, "120": 46.02, "140": 52.37, "160": 59.54, "STD": 9.53,
                   "XS": 12.70}),
    "26": (660.4, {"10": 7.92, "20": 12.70, "STD": 9.53, "XS": 12.70}),
    "28": (711.2, {"10": 7.92, "20": 12.70, "30": 15.88, "STD": 9.53, "XS": 12.70}),
    "30": (762.0, {"5S": 6.35, "10S": 7.92, "10": 7.92, "20": 12.70, "30": 15.88, "STD": 9.53, "XS": 12.70}),
    "32": (812.8, {"10": 7.92, "20": 12.70, "30": 15.88, "40": 17.48, "STD": 9.53, "XS": 12.70}),
    "36": (914.4, {"10": 7.92, "20": 12.70, "30": 15.88, "40": 19.05, "STD": 9.53, "XS": 12.70}),
}
NPS_DN = {"1/8": 6, "1/4": 8, "3/8": 10, "1/2": 15, "3/4": 20, "1": 25, "1-1/4": 32, "1-1/2": 40,
          "2": 50, "2-1/2": 65, "3": 80, "3-1/2": 90, "4": 100, "5": 125, "6": 150, "8": 200,
          "10": 250, "12": 300, "14": 350, "16": 400, "18": 450, "20": 500, "24": 600, "26": 650,
          "28": 700, "30": 750, "32": 800, "36": 900}

SERIES_ACO = ["10", "20", "30", "STD", "40", "60", "XS", "80", "100", "120", "140", "160", "XXS"]


def _aco_rows(inox=False):
    rows = []
    for nps, (od, d) in _ACO.items():
        d = dict(d)
        if inox:
            std = d.get("STD", d.get("40"))
            xs = d.get("XS", d.get("80"))
            d = {k: v for k, v in d.items() if k in ("5S", "10S")}
            if std:
                d["40S"] = std
            if xs:
                d["80S"] = xs
            if nps in ("1/8", "1/4", "3/8"):
                continue
        else:
            d.pop("5S", None)
            d.pop("10S", None)
            if "STD" not in d and "40" in d:
                d["STD"] = d["40"]
            if "XS" not in d and "80" in d:
                d["XS"] = d["80"]
        if not d:
            continue
        rows.append(dict(id=nps, nps=nps, dn=NPS_DN[nps], de=od, esp=d))
    return rows


# ---------------------------------------------------------------- outros
def _rotulo_sdr(sdr):
    return "SDR %g" % sdr


def _poli_rows(des, sdrs, minimo=1.8, passo=0.1):
    rows = []
    for de in des:
        esp = {}
        for sdr in sdrs:
            e = max(minimo, math.ceil(de / sdr / passo - 1e-9) * passo)
            esp[_rotulo_sdr(sdr)] = round(e, 2)
        rows.append(dict(id=str(de), nps="", dn=de, de=float(de), esp=esp))
    return rows


def _pn_pe(sdr):
    pn = 160.0 / (sdr - 1)
    for v in (4, 5, 6.3, 8, 10, 12.5, 16, 20, 25):
        if pn <= v * 1.04:
            return v
    return round(pn)


_PEAD_DE = [20, 25, 32, 40, 50, 63, 75, 90, 110, 125, 140, 160, 180, 200, 225, 250, 280, 315,
            355, 400, 450, 500, 560, 630, 710, 800, 900, 1000]
_PEAD_SDR = [41, 33, 26, 21, 17, 13.6, 11, 9, 7.4]
_PPR_DE = [20, 25, 32, 40, 50, 63, 75, 90, 110]
_PPR_SDR = [11, 7.4, 6]
_PPR_PN = {11: 10, 7.4: 16, 6: 20}
_CPVC_DE = [15, 22, 28, 35, 42, 54, 73, 89, 114]
_PVC_ISO_DE = [20, 25, 32, 40, 50, 63, 75, 90, 110, 125, 140, 160, 180, 200, 225, 250, 280, 315,
               355, 400, 450, 500, 560, 630]
_PVC_ISO_SDR = [41, 33, 26, 21, 17]
# PVC soldável NBR 5648: (DE, DN ref., espessura)
_PVC_AF = [(20, 15, 1.5), (25, 20, 1.7), (32, 25, 2.1), (40, 32, 2.4), (50, 40, 3.0), (60, 50, 3.3),
           (75, 65, 4.2), (85, 80, 4.7), (110, 100, 6.1)]
# PVC roscável (linha branca) NBR 5648: (pol, DN, DE, e)  (aprox., catálogos de fabricantes)
_PVC_ROSCA = [("1/2", 15, 21.0, 2.5), ("3/4", 20, 26.2, 2.6), ("1", 25, 33.2, 3.2), ("1-1/4", 32, 42.2, 3.6),
              ("1-1/2", 40, 47.8, 4.0), ("2", 50, 59.4, 4.6), ("2-1/2", 65, 75.1, 5.5), ("3", 80, 88.0, 6.2),
              ("4", 100, 113.0, 7.6)]
# PVC esgoto NBR 5688: (DN, DE, e normal, e reforçada)  (aprox.)
_PVC_ESG = [(40, 40, 1.2, 1.8), (50, 50, 1.2, 1.8), (75, 75, 1.7, 2.2), (100, 110, 1.8, 3.0),
            (150, 160, 2.5, 4.0), (200, 200, 3.2, 5.0)]
# cobre NBR 13206: (DN, DE, E, A, I)  (aprox.)
_COBRE = [(15, 15, 0.50, 0.70, 1.00), (22, 22, 0.60, 0.90, 1.20), (28, 28, 0.60, 0.90, 1.20),
          (35, 35, 0.70, 1.10, 1.50), (42, 42, 0.80, 1.20, 1.50), (54, 54, 0.90, 1.40, 2.00),
          (66, 66, 1.10, 1.50, 2.00), (79, 79, 1.30, 1.60, 2.50), (104, 104, 1.50, 2.00, 2.50)]
# aço rosca NBR 5580 (ISO 65): (DN, pol, DE, L, M, P)
_NBR5580 = [(15, "1/2", 21.3, 2.0, 2.65, 3.25), (20, "3/4", 26.9, 2.3, 2.65, 3.25),
            (25, "1", 33.7, 2.6, 3.25, 4.05), (32, "1-1/4", 42.4, 2.6, 3.25, 4.05),
            (40, "1-1/2", 48.3, 2.9, 3.25, 4.05), (50, "2", 60.3, 2.9, 3.65, 4.5),
            (65, "2-1/2", 76.1, 3.2, 3.65, 4.5), (80, "3", 88.9, 3.2, 4.05, 4.85),
            (90, "3-1/2", 101.6, 3.6, 4.05, 4.85), (100, "4", 114.3, 3.6, 4.5, 5.4),
            (125, "5", 139.7, 4.0, 4.85, 5.4), (150, "6", 165.1, 4.0, 4.85, 5.4)]
# ferro fundido esgoto NBR 8161 (aprox.): (DN, DE, e)
_FOFO = [(50, 58, 3.0), (75, 83, 3.5), (100, 110, 4.0), (150, 160, 5.0), (200, 210, 6.0), (250, 262, 7.0),
         (300, 315, 8.0)]
# ferro dúctil NBR 7675 / ISO 2531: DN -> DE
_FD = {80: 98, 100: 118, 125: 144, 150: 170, 200: 222, 250: 274, 300: 326, 350: 378, 400: 429,
       450: 480, 500: 532, 600: 635, 700: 738, 800: 842, 900: 945, 1000: 1048, 1200: 1255}


def _fd_rows():
    rows = []
    for dn, de in _FD.items():
        esp = {}
        for k, mn in ((7, 4.7), (9, 6.0)):
            esp["K%d" % k] = round(max(mn, k * (0.5 + 0.001 * dn)), 1)
        rows.append(dict(id="DN%d" % dn, nps="", dn=dn, de=float(de), esp=esp))
    return rows


def _row(id_, dn, de, esp, nps=""):
    return dict(id=id_, nps=nps, dn=dn, de=float(de), esp=esp)


# Cada especificação: ``familia`` define a regra de conexões.
#   aco/inox -> conexões ASME B16.9 + flanges B16.5; demais -> calculadas pelo DE.
ESPECS = {}


def _reg(id_, nome, norma, material, familia, dens, rows, series, pn=None, serie_pad=None,
         ligacao="", flange=False, uso="", res=""):
    # res: estilo das conexões da linha residencial (sold, rosca, termo, esg); vazio = industrial
    ESPECS[id_] = dict(id=id_, nome=nome, norma=norma, material=material, familia=familia, dens=dens,
                       rows=rows, series=series, pn=pn or {}, serie_pad=serie_pad or series[0],
                       ligacao=ligacao, flange=flange, uso=uso, res=res)


def _montar():
    ESPECS.clear()
    _reg("ACO_B3610", "Aço carbono — ASME B36.10M (NBR 5590)", "ASME B36.10M / ABNT NBR 5590",
         "Aço carbono (A106 / A53 / API 5L)", "aco", 7.85, _aco_rows(False), list(SERIES_ACO), serie_pad="STD",
         ligacao="Solda de topo (BW) / flange", flange=True,
         uso="Vapor, óleo, gás, ar comprimido, água industrial, incêndio")
    _reg("INOX_B3619", "Aço inoxidável — ASME B36.19M", "ASME B36.19M / A312",
         "Aço inox 304/316", "inox", 8.0, _aco_rows(True), ["5S", "10S", "40S", "80S"], serie_pad="10S",
         ligacao="Solda de topo (BW) / flange", flange=True, uso="Químicos, alimentos, farmacêutico")
    r58 = [_row("DN%d" % dn, dn, de, {"Leve": l, "Média": m, "Pesada": p}, nps=pol)
           for dn, pol, de, l, m, p in _NBR5580]
    _reg("ACO_NBR5580", "Aço carbono rosqueável / galvanizado — NBR 5580", "ABNT NBR 5580 (ISO 65)",
         "Aço carbono preto ou galvanizado", "aco_rosca", 7.85, r58, ["Leve", "Média", "Pesada"],
         serie_pad="Média", ligacao="Rosca BSP / luva", uso="Incêndio (sprinklers), gás, água, ar comprimido")
    r_af = [_row("DE%d" % de, dn, de, {"PN 7,5 bar": e}) for de, dn, e in _PVC_AF]
    _reg("PVC_5648", "PVC rígido soldável (marrom) — água fria", "ABNT NBR 5648", "PVC-U", "pvc", 1.4, r_af,
         ["PN 7,5 bar"], pn={"PN 7,5 bar": 7.5}, ligacao="Solda solvente", uso="Água fria predial", res="sold")
    r_ro = [_row("DN%d" % dn, dn, de, {"Roscável": e}, nps=pol) for pol, dn, de, e in _PVC_ROSCA]
    _reg("PVC_ROSCA", "PVC roscável (linha branca) — água fria", "ABNT NBR 5648 (roscável, aprox.)", "PVC-U", "pvc",
         1.4, r_ro, ["Roscável"], pn={"Roscável": 7.5}, ligacao="Rosca BSP com vedante",
         uso="Água fria predial, cavaletes e barriletes", res="rosca")
    r_es = [_row("DN%d" % dn, dn, de, {"Normal (N)": n, "Reforçada (R)": r}) for dn, de, n, r in _PVC_ESG]
    _reg("PVC_5688", "PVC esgoto predial (série N e R)", "ABNT NBR 5688", "PVC-U", "pvc", 1.4, r_es,
         ["Normal (N)", "Reforçada (R)"], ligacao="Ponta e bolsa com anel / solda", uso="Esgoto e águas pluviais",
         res="esg")
    _reg("PVC_ISO", "PVC-U pressão (SDR) — ISO 1452", "ISO 1452", "PVC-U", "pvc", 1.4,
         _poli_rows(_PVC_ISO_DE, _PVC_ISO_SDR, 1.5), [_rotulo_sdr(s) for s in _PVC_ISO_SDR],
         pn={_rotulo_sdr(s): {41: 4, 33: 5, 26: 6.3, 21: 8, 17: 10}[s] for s in _PVC_ISO_SDR},
         serie_pad="SDR 21", ligacao="Ponta e bolsa JEI", uso="Adução e distribuição de água")
    _reg("CPVC_15884", "CPVC água quente — SDR 11", "ABNT NBR 15884", "CPVC", "cpvc", 1.55,
         _poli_rows(_CPVC_DE, [11], 1.7), ["SDR 11"], pn={"SDR 11": 6.0}, ligacao="Solda solvente",
         uso="Água quente predial (até 80 °C)", res="sold")
    _reg("PEAD_15561", "PEAD PE80/PE100 (SDR) — água e gás", "ABNT NBR 15561 / NBR 14462 / ISO 4427",
         "PEAD", "pe", 0.95, _poli_rows(_PEAD_DE, _PEAD_SDR, 2.0),
         [_rotulo_sdr(s) for s in _PEAD_SDR], pn={_rotulo_sdr(s): _pn_pe(s) for s in _PEAD_SDR},
         serie_pad="SDR 11", ligacao="Termofusão / eletrofusão / flange stub-end", flange=True,
         uso="Água, esgoto pressurizado, gás natural (SDR 11), efluentes, mineração")
    _reg("PPR_15813", "PP-R (polipropileno) — água quente/fria", "ABNT NBR 15813 / ISO 15874", "PP-R", "ppr",
         0.90, _poli_rows(_PPR_DE, _PPR_SDR, 1.9), [_rotulo_sdr(s) for s in _PPR_SDR],
         pn={_rotulo_sdr(s): _PPR_PN[s] for s in _PPR_SDR}, serie_pad="SDR 7.4",
         ligacao="Termofusão", uso="Água quente e fria predial / industrial", res="termo")
    r_cu = [_row("DE%d" % de, dn, de, {"Classe E": e, "Classe A": a, "Classe I": i}) for dn, de, e, a, i in _COBRE]
    _reg("COBRE_13206", "Cobre sem costura (classes E, A, I)", "ABNT NBR 13206", "Cobre", "cobre", 8.94, r_cu,
         ["Classe E", "Classe A", "Classe I"], serie_pad="Classe A", ligacao="Solda capilar / compressão",
         uso="Água quente, gás (classe I), refrigeração", res="sold")
    r_ff = [_row("DN%d" % dn, dn, de, {"Padrão": e}) for dn, de, e in _FOFO]
    _reg("FOFO_8161", "Ferro fundido esgoto (aprox.)", "ABNT NBR 8161", "Ferro fundido cinzento", "fofo", 7.2,
         r_ff, ["Padrão"], ligacao="Junta de compressão / flange", uso="Esgoto predial, ventilação")
    _reg("FD_7675", "Ferro dúctil K7/K9 (adutoras)", "ABNT NBR 7675 / ISO 2531", "Ferro fundido dúctil", "fd",
         7.05, _fd_rows(), ["K7", "K9"], serie_pad="K9", ligacao="Junta elástica / flange PN", flange=True,
         uso="Adutoras, redes de água e esgoto sob pressão")


# ---------------------------------------------------------------- flanges
_FL_NPS = ["1/2", "3/4", "1", "1-1/4", "1-1/2", "2", "2-1/2", "3", "3-1/2", "4", "5", "6", "8",
           "10", "12", "14", "16", "18", "20", "24"]
# od, espessura, círculo de furos, n parafusos, diâmetro (pol), y = comprimento total do flange WN
_B165 = {
    "ASME 150": dict(
        od=[88.9, 98.6, 108.0, 117.3, 127.0, 152.4, 177.8, 190.5, 215.9, 228.6, 254.0, 279.4, 342.9, 406.4, 482.6, 533.4, 596.9, 635.0, 698.5, 812.8],
        t=[11.2, 12.7, 14.3, 15.9, 17.5, 19.1, 22.3, 23.9, 23.9, 23.9, 23.9, 25.4, 28.6, 30.2, 31.8, 35.1, 36.6, 39.7, 42.9, 47.8],
        bc=[60.3, 69.9, 79.4, 88.9, 98.4, 120.7, 139.7, 152.4, 177.8, 190.5, 215.9, 241.3, 298.5, 362.0, 431.8, 476.3, 539.8, 577.9, 635.0, 749.3],
        nb=[4, 4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 12, 12, 12, 16, 16, 20, 20],
        bd=["1/2", "1/2", "1/2", "1/2", "1/2", "5/8", "5/8", "5/8", "5/8", "5/8", "3/4", "3/4", "3/4", "7/8", "7/8", "1", "1", "1-1/8", "1-1/8", "1-1/4"],
        y=[48, 52, 56, 57, 62, 64, 70, 70, 73, 76, 89, 89, 102, 102, 114, 127, 140, 152, 159, 168], bar=19.6),
    "ASME 300": dict(
        od=[95.3, 117.3, 123.8, 133.4, 155.4, 165.1, 190.5, 209.6, 228.6, 254.0, 279.4, 317.5, 381.0, 444.5, 520.7, 584.2, 647.7, 711.2, 774.7, 914.4],
        t=[14.3, 15.9, 17.5, 19.1, 20.6, 22.3, 25.4, 28.6, 30.2, 31.8, 35.1, 36.6, 41.1, 47.8, 50.8, 53.8, 57.2, 60.4, 63.5, 69.9],
        bc=[66.7, 82.6, 88.9, 98.4, 114.3, 127.0, 149.2, 168.3, 184.2, 200.0, 235.0, 269.9, 330.2, 387.4, 450.8, 514.4, 571.5, 628.6, 685.8, 812.8],
        nb=[4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 12, 12, 16, 16, 20, 20, 24, 24, 24],
        bd=["1/2", "5/8", "5/8", "3/4", "7/8", "5/8", "3/4", "3/4", "3/4", "3/4", "3/4", "3/4", "7/8", "1", "1-1/8", "1-1/8", "1-1/4", "1-1/4", "1-1/4", "1-1/2"],
        y=[51, 57, 62, 65, 68, 70, 79, 79, 82, 86, 98, 98, 111, 117, 130, 143, 146, 159, 162, 168], bar=51.1),
    "ASME 600": dict(
        od=[95.3, 117.3, 123.8, 133.4, 155.4, 165.1, 190.5, 209.6, 228.6, 273.1, 330.2, 355.6, 419.1, 508.0, 558.8, 603.3, 685.8, 742.9, 812.8, 939.8],
        t=[14.3, 15.9, 17.5, 20.6, 22.3, 25.4, 28.6, 31.8, 35.1, 38.1, 44.5, 47.8, 55.6, 63.5, 66.7, 69.9, 76.2, 82.6, 88.9, 101.6],
        bc=[66.7, 82.6, 88.9, 98.4, 114.3, 127.0, 149.2, 168.3, 184.2, 215.9, 266.7, 292.1, 349.2, 431.8, 489.0, 527.0, 603.3, 654.0, 723.9, 838.2],
        nb=[4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 12, 12, 16, 20, 20, 20, 20, 24, 24],
        bd=["1/2", "5/8", "5/8", "3/4", "7/8", "5/8", "3/4", "3/4", "7/8", "7/8", "1", "1", "1-1/8", "1-1/4", "1-1/4", "1-3/8", "1-1/2", "1-5/8", "1-5/8", "1-7/8"],
        y=None, bar=102.1),
    "ASME 900 (aprox.)": dict(
        od=[120.7, 130.0, 149.4, 158.8, 177.8, 215.9, 244.3, 241.3, 266.7, 292.1, 349.2, 381.0, 469.9, 546.1, 609.6, 641.4, 704.8, 787.4, 857.2, 1041.4],
        t=[22.3, 25.4, 28.6, 28.6, 31.8, 38.1, 41.1, 38.1, 41.1, 44.5, 50.8, 55.6, 62.7, 69.9, 79.4, 85.9, 88.9, 101.6, 108.0, 139.7],
        bc=[82.6, 88.9, 101.6, 111.1, 123.8, 165.1, 190.5, 190.5, 209.6, 235.0, 279.4, 317.5, 393.7, 469.9, 533.4, 558.8, 616.0, 685.8, 749.3, 901.7],
        nb=[4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 12, 12, 16, 20, 20, 20, 20, 20, 20],
        bd=["3/4", "3/4", "7/8", "7/8", "1-1/8", "1", "1-1/8", "7/8", "1", "1-1/4", "1-1/4", "1-1/8", "1-3/8", "1-3/8", "1-3/8", "1-1/2", "1-5/8", "1-7/8", "2", "2-1/2"],
        y=None, bar=153.2),
    "ASME 1500 (aprox.)": dict(
        od=[120.7, 130.0, 149.4, 158.8, 177.8, 215.9, 244.3, 266.7, 285.8, 311.2, 374.7, 393.7, 482.6, 584.2, 673.1, 749.3, 825.5, 914.4, 984.2, 1168.4],
        t=[22.3, 25.4, 28.6, 28.6, 31.8, 38.1, 41.1, 47.8, 50.8, 53.8, 73.2, 82.6, 91.9, 108.0, 123.9, 133.4, 146.1, 162.0, 177.8, 203.2],
        bc=[82.6, 88.9, 101.6, 111.1, 123.8, 165.1, 190.5, 203.2, 222.3, 241.3, 292.1, 317.5, 393.7, 482.6, 571.5, 635.0, 705.0, 774.7, 832.0, 990.6],
        nb=[4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 8, 12, 12, 12, 12, 16, 16, 16, 16, 16],
        bd=["3/4", "3/4", "7/8", "7/8", "1-1/8", "1", "1-1/8", "1-1/4", "1-3/8", "1-1/2", "1-3/4", "1-5/8", "1-7/8", "2", "2-1/4", "2-1/2", "2-3/4", "3", "3-1/4", "4"],
        y=None, bar=255.3),
}


def _y_alta(cls):
    y150, t150 = _B165["ASME 150"]["y"], _B165["ASME 150"]["t"]
    t = _B165[cls]["t"]
    return [round(tt + (y - t0) * 1.15, 0) for tt, y, t0 in zip(t, y150, t150)]


for _c in ("ASME 600", "ASME 900 (aprox.)", "ASME 1500 (aprox.)"):
    _B165[_c]["y"] = _y_alta(_c)

# ISO 7005 / EN 1092-1 (aprox.)
_PN_DN = [15, 20, 25, 32, 40, 50, 65, 80, 100, 125, 150, 200, 250, 300, 350, 400, 500, 600]
_PNF = {
    "PN 10": dict(od=[95, 105, 115, 140, 150, 165, 185, 200, 220, 250, 285, 340, 395, 445, 505, 565, 670, 780],
                  bc=[65, 75, 85, 100, 110, 125, 145, 160, 180, 210, 240, 295, 350, 400, 460, 515, 620, 725],
                  nb=[4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 12, 12, 16, 16, 20, 20],
                  bm=[12, 12, 12, 16, 16, 16, 16, 16, 16, 16, 20, 20, 20, 20, 20, 24, 24, 27], bar=10),
    "PN 16": dict(od=[95, 105, 115, 140, 150, 165, 185, 200, 220, 250, 285, 340, 405, 460, 520, 580, 715, 840],
                  bc=[65, 75, 85, 100, 110, 125, 145, 160, 180, 210, 240, 295, 355, 410, 470, 525, 650, 770],
                  nb=[4, 4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 12, 12, 12, 16, 16, 20, 20],
                  bm=[12, 12, 12, 16, 16, 16, 16, 16, 16, 16, 20, 20, 24, 24, 24, 27, 30, 33], bar=16),
    "PN 40": dict(od=[95, 105, 115, 140, 150, 165, 185, 200, 235, 270, 300, 375, 450, 515, 580, 660, 755, 890],
                  bc=[65, 75, 85, 100, 110, 125, 145, 160, 190, 220, 250, 320, 385, 450, 510, 585, 670, 795],
                  nb=[4, 4, 4, 4, 4, 4, 8, 8, 8, 8, 8, 12, 12, 16, 16, 16, 20, 20],
                  bm=[12, 12, 12, 16, 16, 16, 16, 16, 20, 24, 24, 27, 30, 30, 33, 36, 39, 45], bar=40),
}
_PN_T = [14, 16, 16, 18, 18, 20, 20, 20, 20, 22, 22, 24, 26, 28, 30, 32, 36, 40]
for _k, _d in _PNF.items():
    _d["t"] = [t + (4 if _k == "PN 40" and i >= 6 else 0) for i, t in enumerate(_PN_T)]
    _d["y"] = [t + 28 + 0.12 * dn for t, dn in zip(_d["t"], _PN_DN)]

CLASSES_FLANGE = list(_B165) + list(_PNF)


def _frac(txt):
    tot = 0.0
    for p in txt.split("-"):
        if "/" in p:
            a, b = p.split("/")
            tot += float(a) / float(b)
        else:
            tot += float(p)
    return tot


def nps_pol(nps):
    return _frac(nps)


def _nps_proximo(dn):
    return min(_FL_NPS, key=lambda n: abs(NPS_DN[n] - (dn or 0)))


def flange_dados(classe, nps=None, dn=None):
    """dict(od, t, bc, nb, bd [mm], y, bar, parafuso) ou None."""
    if classe in _B165:
        d = _B165[classe]
        if nps is None or nps not in _FL_NPS:
            nps = _nps_proximo(dn)
        i = _FL_NPS.index(nps)
        return dict(od=d["od"][i], t=d["t"][i], bc=d["bc"][i], nb=d["nb"][i],
                    bd=_frac(d["bd"][i]) * 25.4, y=float(d["y"][i]), bar=d["bar"],
                    parafuso='%s"' % d["bd"][i])
    if classe in _PNF:
        d = _PNF[classe]
        i = min(range(len(_PN_DN)), key=lambda k: abs(_PN_DN[k] - (dn or 0)))
        return dict(od=d["od"][i], t=d["t"][i], bc=d["bc"][i], nb=d["nb"][i], bd=float(d["bm"][i]),
                    y=float(d["y"][i]), bar=d["bar"], parafuso="M%d" % d["bm"][i])
    return None


# ---------------------------------------------------------------- conexões B16.9 / válvulas B16.10
_C9 = ["1/2", "3/4", "1", "1-1/4", "1-1/2", "2", "2-1/2", "3", "3-1/2", "4", "5", "6", "8", "10", "12", "14",
       "16", "18", "20", "24"]
_TEE = [25, 29, 38, 48, 57, 64, 76, 86, 95, 105, 124, 143, 178, 216, 254, 279, 305, 343, 381, 432]
_RED = [38, 38, 51, 51, 64, 76, 89, 89, 102, 102, 127, 140, 152, 178, 203, 330, 356, 381, 508, 508]
_CAP = [25, 38, 38, 38, 38, 38, 38, 51, 64, 64, 76, 89, 102, 127, 152, 165, 178, 203, 229, 267]
# itens da biblioteca do usuário (preenchidos por meus.registrar)
FTF_USUARIO, DESC_USUARIO, MASSA_USUARIO = {}, {}, {}
# peças da linha residencial (preenchidos por residencial.py): comprimento por DE e terminais de ponta
FTF_RES, TERMINAIS = {}, {}
VALVULAS = {"GATE": "Válvula gaveta", "GLOBE": "Válvula globo", "BALL": "Válvula esfera",
            "CHECK": "Válvula de retenção", "BUTTERFLY": "Válvula borboleta (wafer)",
            "STRAINER": "Filtro Y", "EXPJOINT": "Junta de expansão (fole)", "FLOWMETER": "Medidor de vazão"}
# peças em linha que seguem o fluxo (têm seta de sentido)
COM_SENTIDO = ("GLOBE", "CHECK", "STRAINER", "FLOWMETER")
# suportes de tubulação
SUPORTES = {"SHOE": "Apoio deslizante (sapata)", "GUIDE": "Guia", "ANCHOR": "Ancoragem (ponto fixo)",
            "HANGER": "Pendural (tirante)", "CLAMP": "Abraçadeira / suporte lateral"}
_FTF = {
    ("ASME 150", "GATE"): [108, 117, 127, 140, 165, 178, 190, 203, 216, 229, 254, 267, 292, 330, 356, 381, 406, 432, 457, 508],
    ("ASME 150", "GLOBE"): [108, 117, 127, 140, 165, 203, 216, 241, 267, 292, 330, 356, 495, 622, 698, 787, 914, 978, 978, 1295],
    ("ASME 300", "GATE"): [140, 152, 165, 178, 190, 216, 241, 283, 295, 305, 381, 403, 419, 457, 502, 762, 838, 914, 991, 1143],
    ("ASME 300", "GLOBE"): [152, 165, 178, 191, 216, 267, 292, 318, 337, 356, 400, 444, 559, 622, 711, 838, 864, 978, 1016, 1346],
    ("ASME 600", "GATE"): [165, 190, 216, 229, 241, 292, 330, 356, 394, 432, 508, 559, 660, 787, 838, 889, 991, 1092, 1194, 1397],
}
_BFLY = [33, 33, 33, 38, 40, 43, 46, 46, 52, 52, 56, 56, 60, 68, 78, 78, 102, 114, 127, 154]


def _i9(nps, dn=None):
    if nps in _C9:
        return _C9.index(nps)
    return _C9.index(_nps_proximo(dn))


def tee_c(nps, dn=None):
    return float(_TEE[_i9(nps, dn)])


def reducer_h(nps, dn=None):
    return float(_RED[_i9(nps, dn)])


def cap_e(nps, dn=None):
    return float(_CAP[_i9(nps, dn)])


def valvula_ftf(tipo, classe, nps, dn, de, flangeada):
    """Comprimento face a face (mm). Filtro Y, fole e medidor são aproximados."""
    if tipo in FTF_USUARIO:
        return FTF_USUARIO[tipo]
    if tipo in FTF_RES:
        return float(FTF_RES[tipo](de))
    if tipo in INSTR_LINHA:
        return float({"MAG": max(150.0, 1.9 * de), "CORIOLIS": max(350.0, 4.0 * de), "TURBINE": max(100.0, 1.6 * de),
                      "VORTEX": max(100.0, 1.0 * de), "VENTURI": max(400.0, 5.5 * de), "ORIFICE": 25.0,
                      "ROTAMETER": max(320.0, 4.0 * de), "SIGHT": max(120.0, 1.8 * de)}[tipo])
    if tipo == "EXPJOINT":
        return float(max(4.0 * de, 150.0))
    if tipo == "FLOWMETER":
        return float(max(3.0 * de, 150.0))
    if tipo == "STRAINER":
        tipo = "GLOBE"
    if flangeada:
        i = _i9(nps, dn)
        if tipo == "BUTTERFLY":
            return float(_BFLY[i])
        base = "GATE" if tipo in ("GATE", "BALL") else "GLOBE"
        if classe in ("ASME 150", "ASME 300"):
            return float(_FTF[(classe, base)][i])
        return float(_FTF[("ASME 600", "GATE")][i])
    return float(max(70.0, 3.2 * de)) if tipo != "BUTTERFLY" else float(max(40.0, 0.9 * de))


PRESSAO_CLASSE = {k: v["bar"] for k, v in _B165.items()}
PRESSAO_CLASSE.update({k: v["bar"] for k, v in _PNF.items()})

# ---------------------------------------------------------------- serviços (classes de utilização)
# Cores segundo NBR 6493 (identificação de tubulações) — confira o texto da norma.
SERVICOS = {
    "AGUA_FRIA": dict(nome="Água fria potável", cor=(0.18, 0.62, 0.30), nbr="Verde", spec="PVC_5648", serie="PN 7,5 bar", dn="DE25"),
    "AGUA_QUENTE": dict(nome="Água quente (PP-R)", cor=(0.18, 0.62, 0.30), nbr="Verde (faixa)", spec="PPR_15813", serie="SDR 7.4", dn="25"),
    "ESGOTO": dict(nome="Esgoto sanitário / águas servidas", cor=(0.45, 0.30, 0.18), nbr="Marrom", spec="PVC_5688", serie="Normal (N)", dn="DN100"),
    "PLUVIAL": dict(nome="Águas pluviais", cor=(0.55, 0.78, 0.55), nbr="Verde claro", spec="PVC_5688", serie="Normal (N)", dn="DN100"),
    "INCENDIO": dict(nome="Combate a incêndio (hidrantes)", cor=(0.85, 0.10, 0.10), nbr="Vermelho", spec="ACO_B3610", serie="40", dn="4", flange="ASME 150"),
    "INCENDIO_ROSCA": dict(nome="Incêndio — sprinklers (rosca NBR 5580)", cor=(0.85, 0.10, 0.10), nbr="Vermelho", spec="ACO_NBR5580", serie="Pesada", dn="DN50"),
    "GAS_GLP": dict(nome="Gás combustível (GLP/GN) — cobre", cor=(0.96, 0.80, 0.10), nbr="Amarelo", spec="COBRE_13206", serie="Classe I", dn="DE22"),
    "GAS_PEAD": dict(nome="Gás natural enterrado (PEAD SDR 11)", cor=(0.96, 0.80, 0.10), nbr="Amarelo", spec="PEAD_15561", serie="SDR 11", dn="63"),
    "VAPOR": dict(nome="Vapor", cor=(0.90, 0.90, 0.88), nbr="Branco", spec="ACO_B3610", serie="40", dn="3", flange="ASME 300"),
    "CONDENSADO": dict(nome="Condensado", cor=(0.80, 0.80, 0.78), nbr="Branco (faixa)", spec="ACO_B3610", serie="80", dn="2", flange="ASME 300"),
    "AR_COMPRIMIDO": dict(nome="Ar comprimido", cor=(0.12, 0.33, 0.80), nbr="Azul", spec="ACO_B3610", serie="40", dn="2", flange="ASME 150"),
    "OLEO_PESADO": dict(nome="Óleo combustível / alta viscosidade", cor=(0.08, 0.08, 0.08), nbr="Preto", spec="ACO_B3610", serie="STD", dn="4", flange="ASME 150"),
    "COMBUSTIVEL": dict(nome="Combustível leve / GLP líquido", cor=(0.78, 0.80, 0.82), nbr="Alumínio", spec="ACO_B3610", serie="40", dn="3", flange="ASME 150"),
    "QUIMICO": dict(nome="Produtos químicos / ácidos (inox)", cor=(0.95, 0.50, 0.08), nbr="Laranja", spec="INOX_B3619", serie="10S", dn="2", flange="ASME 150"),
    "ALCALIS": dict(nome="Álcalis (PEAD)", cor=(0.55, 0.35, 0.75), nbr="Lilás", spec="PEAD_15561", serie="SDR 11", dn="63"),
    "VACUO": dict(nome="Vácuo", cor=(0.78, 0.78, 0.78), nbr="Cinza claro", spec="ACO_B3610", serie="STD", dn="2", flange="ASME 150"),
    "AGUA_INDUSTRIAL": dict(nome="Água industrial / resfriamento", cor=(0.18, 0.62, 0.30), nbr="Verde", spec="ACO_B3610", serie="STD", dn="6", flange="ASME 150"),
    "ADUTORA": dict(nome="Adutora / rede pressurizada (ferro dúctil)", cor=(0.12, 0.45, 0.70), nbr="Azul-aço", spec="FD_7675", serie="K9", dn="DN300", flange="PN 10"),
    "SANEAMENTO_PEAD": dict(nome="Água/esgoto pressurizado (PEAD)", cor=(0.10, 0.10, 0.12), nbr="Preto", spec="PEAD_15561", serie="SDR 17", dn="110"),
    "GENERICO": dict(nome="Genérico / outro", cor=(0.60, 0.62, 0.66), nbr="—", spec="ACO_B3610", serie="STD", dn="4", flange="ASME 150"),
    # linha residencial (NBR 5626 / NBR 8160): a cor é a do material, como sai da loja
    "AF_PVC": dict(nome="Água fria — PVC soldável marrom", cor=(0.52, 0.30, 0.16), nbr="Marrom (PVC)", spec="PVC_5648", serie="PN 7,5 bar", dn="DE25"),
    "AF_ROSCA": dict(nome="Água fria — PVC roscável (linha branca)", cor=(0.93, 0.93, 0.91), nbr="Branco (PVC)", spec="PVC_ROSCA", serie="Roscável", dn="DN20"),
    "AQ_CPVC": dict(nome="Água quente — CPVC soldável", cor=(0.88, 0.78, 0.52), nbr="Bege (CPVC)", spec="CPVC_15884", serie="SDR 11", dn="22"),
    "AQ_COBRE": dict(nome="Água quente — cobre (solda capilar)", cor=(0.78, 0.45, 0.25), nbr="Cobre", spec="COBRE_13206", serie="Classe E", dn="DE22"),
    "ESG_PVC": dict(nome="Esgoto sanitário — PVC série normal", cor=(0.95, 0.95, 0.93), nbr="Branco (PVC)", spec="PVC_5688", serie="Normal (N)", dn="DN100"),
    "VENTILACAO": dict(nome="Ventilação sanitária — PVC", cor=(0.84, 0.86, 0.90), nbr="Branco (PVC)", spec="PVC_5688", serie="Normal (N)", dn="DN50"),
}
COR_FLANGE = (0.34, 0.36, 0.42)
COR_VALVULA = (0.20, 0.25, 0.55)
COR_VOLANTE = (0.80, 0.12, 0.12)
COR_JUNTA = (0.10, 0.10, 0.10)
COR_PARAFUSO = (0.55, 0.55, 0.58)
COR_SUPORTE = (0.12, 0.48, 0.34)
COR_ANCORA = (0.78, 0.22, 0.20)
COR_SETA = (0.97, 0.86, 0.12)


# ---------------------------------------------------------------- instrumentos de medição
# Valores TÍPICOS de catálogo (referência): faixas, exatidões e trechos retos variam por fabricante/modelo.
# montagem: "linha" = corta o tubo (flangeado/wafer); "tomada" = montado numa derivação (boss/niple) sem cortar o tubo.
INSTRUMENTOS = {
    "MAG": dict(nome="Medidor de vazão eletromagnético", isa="FT", grupo="Vazão", montagem="linha",
                principio="Lei de Faraday (tensão induzida no líquido condutivo)",
                faixa="0,3 a 10 m/s; DN 3 a DN 2000", exatidao="±0,2 a ±0,5 % da leitura",
                aplicacao="Água, esgoto, polpas, ácidos e bases (líquidos condutivos > 5 µS/cm)",
                restricao="Não mede gás, vapor nem hidrocarbonetos não condutivos", reto="5 D a montante / 3 D a jusante",
                norma="ISO 6817 · IEC 61298"),
    "CORIOLIS": dict(nome="Medidor de vazão mássico Coriolis", isa="FT", grupo="Vazão", montagem="linha",
                     principio="Força de Coriolis em tubos vibrantes (vazão mássica e densidade)",
                     faixa="Vazão mássica de 0,1 kg/h a 2.000 t/h", exatidao="±0,1 a ±0,2 % da leitura",
                     aplicacao="Transferência de custódia, químicos, alimentos, gases e líquidos",
                     restricao="Custo elevado; sensível a vibração externa", reto="Não exige trecho reto",
                     norma="ISO 10790"),
    "TURBINE": dict(nome="Medidor de vazão tipo turbina", isa="FT", grupo="Vazão", montagem="linha",
                    principio="Rotação de rotor proporcional à velocidade do fluido",
                    faixa="Rangeabilidade típica 10:1", exatidao="±0,25 a ±0,5 % da leitura",
                    aplicacao="Combustíveis, solventes e líquidos limpos de baixa viscosidade",
                    restricao="Não indicado para fluidos sujos ou viscosos", reto="15 D a montante / 5 D a jusante",
                    norma="ISO 9951 · API MPMS 5.3"),
    "VORTEX": dict(nome="Medidor de vazão vortex", isa="FT", grupo="Vazão", montagem="linha",
                   principio="Frequência de vórtices de Kármán gerados por um obstáculo",
                   faixa="Rangeabilidade típica 20:1", exatidao="±0,75 a ±1 % da leitura",
                   aplicacao="Vapor, gases e líquidos de baixa viscosidade", restricao="Exige número de Reynolds mínimo",
                   reto="20 D a montante / 5 D a jusante", norma="ISO 12764"),
    "VENTURI": dict(nome="Tubo Venturi", isa="FE", grupo="Vazão", montagem="linha",
                    principio="Pressão diferencial entre a entrada e a garganta convergente",
                    faixa="DN 50 a DN 1200+", exatidao="±0,5 a ±1,5 % da leitura",
                    aplicacao="Grandes diâmetros, baixa perda de carga, água e esgoto, gases",
                    restricao="Longo e caro; requer transmissor de pressão diferencial", reto="5 D a montante / 2 D a jusante",
                    norma="ISO 5167-4"),
    "ORIFICE": dict(nome="Placa de orifício com transmissor diferencial", isa="FE/FT", grupo="Vazão", montagem="linha",
                    principio="Pressão diferencial antes e depois de uma placa com furo calibrado",
                    faixa="DN 50 a DN 1000; rangeabilidade 3:1", exatidao="±1 a ±2 % da leitura",
                    aplicacao="Vapor, gases, líquidos limpos; muito usada na indústria", restricao="Perda de carga permanente",
                    reto="15 D a montante / 5 D a jusante (depende de β)", norma="ISO 5167-2 · AGA 3"),
    "ROTAMETER": dict(nome="Rotâmetro (área variável)", isa="FI", grupo="Vazão", montagem="linha",
                      principio="Flutuador que sobe num tubo cônico conforme a vazão",
                      faixa="Vazões baixas, DN 6 a DN 100", exatidao="±1 a ±2 % do fundo de escala",
                      aplicacao="Indicação local, dosagem, ar e água", restricao="Montagem VERTICAL, fluxo ascendente",
                      reto="Não exige trecho reto", norma="VDI/VDE 3513"),
    "SIGHT": dict(nome="Visor de fluxo", isa="FG", grupo="Vazão", montagem="linha",
                  principio="Janela de vidro para observar o escoamento", faixa="DN 15 a DN 200",
                  exatidao="Indicação qualitativa", aplicacao="Verificar presença de fluxo, cor e bolhas",
                  restricao="Sem medição", reto="Não exige trecho reto", norma="DIN 28120"),
    "PI": dict(nome="Manômetro (Bourdon)", isa="PI", grupo="Pressão", montagem="tomada",
               principio="Tubo de Bourdon que se deforma com a pressão", faixa="-1 a 1000 bar",
               exatidao="Classe 1,0 a 1,6 % do fundo de escala", aplicacao="Indicação local de pressão",
               restricao="Usar sifão em vapor e válvula de bloqueio", reto="—", norma="EN 837-1 · ASME B40.100"),
    "PT": dict(nome="Transmissor de pressão", isa="PT", grupo="Pressão", montagem="tomada",
               principio="Sensor piezoresistivo/capacitivo com saída 4–20 mA HART", faixa="-1 a 700 bar",
               exatidao="±0,075 a ±0,25 % do span", aplicacao="Controle e monitoramento remoto",
               restricao="Usar bloqueio/manifold para manutenção", reto="—", norma="IEC 61298"),
    "PDT": dict(nome="Transmissor de pressão diferencial", isa="PDT", grupo="Pressão", montagem="tomada",
                principio="Diferença de pressão entre duas tomadas, com manifold de 3 vias",
                faixa="0 a 500 bar de pressão estática", exatidao="±0,04 a ±0,1 % do span",
                aplicacao="Vazão (com orifício), nível, perda de carga em filtros", restricao="Exige manifold de 3 válvulas",
                reto="—", norma="IEC 61298"),
    "PSH": dict(nome="Pressostato", isa="PSH", grupo="Pressão", montagem="tomada",
                principio="Contato elétrico acionado ao atingir a pressão de ajuste", faixa="0,1 a 600 bar",
                exatidao="±1 % do fundo de escala", aplicacao="Alarme e intertravamento (alta/baixa)",
                restricao="Ajuste e reset conforme o processo", reto="—", norma="IEC 60947-5-1"),
    "TI": dict(nome="Termômetro bimetálico com termopoço", isa="TI", grupo="Temperatura", montagem="tomada",
               principio="Lâmina bimetálica que se enrola com a temperatura", faixa="-50 a 600 °C",
               exatidao="±1 % do fundo de escala", aplicacao="Indicação local de temperatura",
               restricao="Termopoço dimensionado para a velocidade do fluido", reto="—", norma="EN 13190 · ASME B40.200"),
    "TT": dict(nome="Transmissor de temperatura (Pt100/termopar)", isa="TT", grupo="Temperatura", montagem="tomada",
               principio="Sensor Pt100 ou termopar em termopoço com transmissor 4–20 mA", faixa="-200 a 1200 °C",
               exatidao="Classe A/B (Pt100) ou ±0,5 °C", aplicacao="Controle e monitoramento de temperatura",
               restricao="Comprimento de inserção em ~⅓ a ½ do diâmetro", reto="—", norma="IEC 60751 · IEC 60584"),
    "AT": dict(nome="Analisador em linha (pH / condutividade)", isa="AT", grupo="Análise", montagem="tomada",
               principio="Eletrodo de inserção com transmissor", faixa="pH 0–14; 0–2000 mS/cm",
               exatidao="±0,02 pH (típico)", aplicacao="Tratamento de água, efluentes, processos químicos",
               restricao="Calibração periódica; usar célula/porta-sensor", reto="—", norma="IEC 60746"),
}
INSTR_LINHA = [k for k, v in INSTRUMENTOS.items() if v["montagem"] == "linha"]
INSTR_TOMADA = [k for k, v in INSTRUMENTOS.items() if v["montagem"] == "tomada"]
for _k in INSTR_LINHA:
    VALVULAS[_k] = INSTRUMENTOS[_k]["nome"]
COM_SENTIDO = tuple(COM_SENTIDO) + ("TURBINE", "VORTEX", "VENTURI", "ROTAMETER", "ORIFICE")
# trecho reto recomendado (diâmetros) a montante / a jusante
RETOS = {"MAG": (5, 3), "TURBINE": (15, 5), "VORTEX": (20, 5), "VENTURI": (5, 2), "ORIFICE": (15, 5)}
COR_INSTR = (0.10, 0.42, 0.72)
COR_INSTR2 = (0.80, 0.82, 0.86)
COR_VIDRO = (0.72, 0.86, 0.93)


# ---------------------------------------------------------------- acesso
def especs():
    return ESPECS


def linha(spec_id, row_id):
    s = ESPECS[spec_id]
    for r in s["rows"]:
        if r["id"] == row_id:
            return r
    return s["rows"][0]


def rotulo_dn(spec_id, r):
    f = ESPECS[spec_id]["familia"]
    if f in ("aco", "inox"):
        return 'NPS %s"  (DN %d)  ·  DE %.1f mm' % (r["nps"], r["dn"], r["de"])
    if f == "aco_rosca":
        return 'DN %d  (%s")  ·  DE %.1f mm' % (r["dn"], r["nps"], r["de"])
    if f in ("pvc", "fofo", "fd", "cobre") and abs(r["dn"] - r["de"]) > 0.01:
        return "DN %d  ·  DE %.1f mm" % (r["dn"], r["de"])
    return "DE %g mm" % r["de"]


def espessura(spec_id, row_id, serie):
    e = linha(spec_id, row_id)["esp"]
    if serie in e:
        return e[serie]
    return list(e.values())[0] if e else 3.0


def series_da_linha(spec_id, row_id):
    e = linha(spec_id, row_id)["esp"]
    return [s for s in ESPECS[spec_id]["series"] if s in e] or list(e)


def kg_por_m(spec_id, row_id, serie):
    s = ESPECS[spec_id]
    r = linha(spec_id, row_id)
    t = espessura(spec_id, row_id, serie)
    area = math.pi / 4.0 * (r["de"] ** 2 - (r["de"] - 2 * t) ** 2)      # mm²
    return area * 1e-6 * s["dens"] * 1000.0                             # kg/m


def pressao_serie(spec_id, serie):
    return ESPECS[spec_id]["pn"].get(serie)


# ---------------------------------------------------------------- tabelas do usuário
def _carregar_usuario():
    if not os.path.exists(ARQ_USUARIO):
        return
    try:
        with open(ARQ_USUARIO, "r", encoding="utf-8") as f:
            dados = json.load(f)
    except Exception:
        return
    for sid, d in (dados.get("especs") or {}).items():
        base = ESPECS.get(sid)
        if base is None:
            if not {"nome", "rows", "series"} <= set(d):
                continue
            _reg(sid, d["nome"], d.get("norma", "usuário"), d.get("material", ""), d.get("familia", "pvc"),
                 float(d.get("dens", 1.0)), d["rows"], d["series"], pn=d.get("pn"),
                 ligacao=d.get("ligacao", ""), flange=bool(d.get("flange")), uso=d.get("uso", ""))
        else:
            for r in d.get("rows", []):
                alvo = next((x for x in base["rows"] if x["id"] == r.get("id")), None)
                if alvo:
                    alvo["esp"].update(r.get("esp", {}))
                    for k in ("de", "dn", "nps"):
                        if k in r:
                            alvo[k] = r[k]
                else:
                    base["rows"].append(r)
    for sid, d in (dados.get("servicos") or {}).items():
        SERVICOS[sid] = d


def recarregar():
    _montar()
    _carregar_usuario()


recarregar()


# ---------------------------------------------------------------- tags (identificação de tudo que é desenhado)
# Prefixo da tag dos itens inseridos (numeração 001, 002… por prefixo, única no projeto).
PREFIXO_TAG = {"GATE": "HV", "GLOBE": "HV", "BALL": "HV", "BUTTERFLY": "HV", "CHECK": "NRV", "STRAINER": "STR",
               "EXPJOINT": "EJ", "JOINT": "JF", "REDUCER": "RD"}
PREFIXO_SUPORTE = {"SHOE": "AP", "GUIDE": "GD", "ANCHOR": "AF", "HANGER": "PD", "CLAMP": "AB"}
# Prefixo da tag dos componentes automáticos de cada linha (tag da linha + prefixo + sequência: INC-001-CV01).
PREFIXO_DERIVADO = {"PIPE": "TB", "ELBOW": "CV", "TEE": "TE", "CAP": "TP", "FLANGE": "FL", "GASKET": "JT", "BOLTS": "PF",
                    "REDUCER": "RD", "VALVE": "VL", "SUPPORT": "PS", "INSTR": "IN"}
NOME_DERIVADO = {"PIPE": "Tubo (trecho)", "ELBOW": "Curva", "TEE": "Tê", "CAP": "Tampão", "FLANGE": "Flange",
                 "GASKET": "Junta", "BOLTS": "Parafusos", "REDUCER": "Redução", "VALVE": "Válvula", "SUPPORT": "Suporte",
                 "INSTR": "Instrumento"}
_SIGLAS = {"AGUA_FRIA": "AF", "AGUA_QUENTE": "AQ", "ESGOTO": "ES", "PLUVIAL": "AP", "INCENDIO": "INC",
           "INCENDIO_ROSCA": "INC", "GAS_GLP": "GAS", "GAS_PEAD": "GN", "VAPOR": "VP", "CONDENSADO": "CD",
           "AR_COMPRIMIDO": "AR", "OLEO_PESADO": "OL", "COMBUSTIVEL": "CB", "QUIMICO": "QM", "ALCALIS": "AL",
           "VACUO": "VC", "AGUA_INDUSTRIAL": "AI", "ADUTORA": "AD", "SANEAMENTO_PEAD": "SN", "GENERICO": "L",
           "AF_PVC": "AF", "AF_ROSCA": "AFR", "AQ_CPVC": "AQ", "AQ_COBRE": "AQC", "ESG_PVC": "ES", "VENTILACAO": "VS"}
for _k, _v in _SIGLAS.items():
    if _k in SERVICOS:
        SERVICOS[_k].setdefault("sigla", _v)


def sigla(servico):
    return (SERVICOS.get(servico) or {}).get("sigla") or "L"
