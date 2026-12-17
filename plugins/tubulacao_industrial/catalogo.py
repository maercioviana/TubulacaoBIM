# SPDX-License-Identifier: GPL-3.0-or-later
"""Catálogo visual classificado, inspirado no catálogo/especificação do AVEVA E3D: a ESPECIFICAÇÃO (material +
diâmetro + classe) filtra os componentes; cada um tem tipo genérico (GTYPE), código, norma e P-POINTS (pontos de
ligação numerados, com direção, diâmetro e tipo de extremidade), desenhados sobre a vista 3D."""
from __future__ import annotations

import copy

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QComboBox, QDialog, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSplitter, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from . import equip as E
from . import modelo as M
from . import residencial as RES
from . import tabelas as T
from . import visual as V
from .estilo import ESTILO, banner, calc, ed

# cid -> (categoria, GTYPE, norma para aço)
CLASSES = {
    "PIPE": ("Tubos", "TUBI", ""), "CURVA90LR": ("Conexões", "ELBO", "ASME B16.9"),
    "CURVA90SR": ("Conexões", "ELBO", "ASME B16.28 / B16.9"), "CURVA45": ("Conexões", "ELBO", "ASME B16.9"),
    "TEE": ("Conexões", "TEE", "ASME B16.9"), "TEEREDUCAO": ("Conexões", "TEE", "ASME B16.9"),
    "REDCONC": ("Conexões", "REDU", "ASME B16.9"), "REDEXC": ("Conexões", "REDU", "ASME B16.9"),
    "CAP": ("Conexões", "CAP", "ASME B16.9"), "FLANGE": ("Flanges e juntas", "FLAN", "ASME B16.5 / ISO 7005"),
    "JOINT": ("Flanges e juntas", "GASK", "ASME B16.20 / B16.21"), "GATE": ("Válvulas", "VALV", "API 600 / 602"),
    "GLOBE": ("Válvulas", "VALV", "BS 1873 / API 602"), "BALL": ("Válvulas", "VALV", "API 608 / 6D"),
    "CHECK": ("Válvulas", "VALV", "API 594 / 6D"), "BUTTERFLY": ("Válvulas", "VALV", "API 609"),
    "STRAINER": ("Acessórios em linha", "FILT", "fabricante"), "EXPJOINT": ("Acessórios em linha", "PCOM", "EJMA"),
    "FLOWMETER": ("Acessórios em linha", "INST", "fabricante"),
}
EXTREMIDADE = {"aco": "BW — solda de topo", "inox": "BW — solda de topo", "aco_rosca": "SCR — rosca BSP",
               "pvc": "SOL — solda solvente / JE ponta-bolsa", "cpvc": "SOL — solda solvente", "pe": "FUS — termofusão",
               "ppr": "FUS — termofusão", "cobre": "CAP — solda capilar", "fofo": "JE — junta de compressão",
               "fd": "JE — junta elástica"}
CORES_P = ((0.10, 0.72, 0.25), (0.90, 0.15, 0.12), (0.12, 0.38, 0.95))        # P1 chegada, P2 saída, P3+ derivação


def classe_de(cid):
    if cid in CLASSES:
        return CLASSES[cid]
    if cid.startswith(("R_", "JOELHO")):
        gt = ("VALV" if cid.startswith(("R_REG", "R_RETENCAO")) else "INST" if cid == "R_HIDROMETRO"
              else "ELBO" if cid.startswith(("JOELHO", "R_JOELHO")) else "PCOM")
        return (V._DADOS[cid][2], gt, "NBR 5626 / NBR 8160 — PVC, CPVC, PP-R, cobre")
    if cid.startswith("SUP_"):
        return ("Suportes", "ATTA", "PETROBRAS N-1758 / MSS SP-58")
    return (V._DADOS[cid][2].replace("Instrumentos — ", "Instrumentos / "), "INST",
            T.INSTRUMENTOS.get(cid[4:], {}).get("norma", "ISA 5.1"))


def p_pontos(l, cid):
    """[(nº, função, ponto, direção para fora, DN, extremidade)] do componente na especificação da linha ``l``."""
    ld = V.linha_demo(l, cid)
    if ld is None or cid.startswith(("SUP_", "INS_PI", "INS_PT", "INS_PD", "INS_PS", "INS_TI", "INS_TT", "INS_AT")):
        return []
    els = [e for e in M.analisar(ld)["elementos"] if e["kind"] not in ("BOLTS", "SUPPORT", "INSTR")]
    if cid != "PIPE":
        els = [e for e in els if e["kind"] != "PIPE"]
    if not els:
        return []
    a, b = els[0], els[-1]
    ponta = EXTREMIDADE[T.ESPECS[ld["spec"]]["familia"]]

    def tipo(e):
        if e["kind"] == "FLANGE":
            return "FL — face flangeada %s" % ld.get("flange", "")
        return ponta
    eixo = M.unit(M.sub(b["b"], a["a"]))
    d_in = a.get("d0") or eixo
    d_out = b.get("d1") or eixo
    ult = b["d2"] if b["kind"] == "REDUCER" else b["d"]
    ext_a, ext_b = tipo(a), tipo(b)
    if a["kind"] == "FLANGE" and len(els) == 1:                       # flange avulso: pescoço soldado + face
        ext_a = ponta
    out = [(1, "chegada (PA)", a["a"], M.mul(d_in, -1.0), M._dnlabel(ld, a["d"]), ext_a)]
    if cid != "CAP":
        out.append((2, "saída (PL)", b["b"], d_out, M._dnlabel(ld, ult), ext_b))
    for e in els:
        if e["kind"] == "TEE":
            out.append((3, "derivação", e["branch_pt"], M.unit(M.sub(e["branch_pt"], e["centro"])),
                        M._dnlabel(ld, e["d2"]), ponta))
    return out


def _setas(malha, pontos, tam):
    for no, _f, p, d, *_ in pontos:
        cor = CORES_P[min(no, 3) - 1]
        meio, fim = M.add(p, M.mul(d, tam * 0.65)), M.add(p, M.mul(d, tam))
        M.tubo(malha, p, meio, tam * 0.045, 0.0, cor, 8, True, True)
        M.tubo(malha, meio, fim, tam * 0.12, 0.0, cor, 8, True, True)


def cena(l, cid):
    """Cena 3D do componente com os P-points marcados, ou None se não se aplica."""
    ld = V.linha_demo(l, cid)
    if ld is None:
        return None
    els = M.analisar(ld)["elementos"]
    if cid != "PIPE" and not cid.startswith(("SUP_", "INS_")):    # sem os tocos de tubo, que escondem as setas
        els = [e for e in els if e["kind"] != "PIPE"]
    malha = M.construir_elementos(ld, els)
    _setas(malha, p_pontos(l, cid), max(1.1 * M.dim(ld)["od"], 90.0))
    return V.Cena(malha)


def cena_equip(tipo):
    malha, bocais = E.construir_local(E.defaults(tipo))
    xs = [p[0] for f in malha.f for p in f[0]]
    pts = [(1 if k == 0 else 2 if k == 1 else 3, b["nome"], b["pos"], b["dir"]) for k, b in enumerate(bocais)]
    _setas(malha, pts, max((max(xs) - min(xs)) * 0.16, 250.0))
    return V.Cena(malha), bocais


def _eixo(d):
    k = max(range(3), key=lambda i: abs(d[i]))
    return ("+" if d[k] > 0 else "−") + "XYZ"[k] if abs(d[k]) > 0.999 else "(%.2f; %.2f; %.2f)" % tuple(d)


class DialogoCatalogo(QDialog):
    def __init__(self, sessao, parent=None):
        super().__init__(parent)
        self.s = sessao
        self.l = M.preencher(copy.deepcopy(sessao.tpl))
        self.sel = None
        self.setWindowTitle("Catálogo de componentes — especificação, classificação e P-points")
        self.resize(1180, 780)
        self.setStyleSheet(ESTILO)
        lay = QVBoxLayout(self)
        lay.addWidget(banner("📚  CATÁLOGO — escolha a ESPECIFICAÇÃO; o catálogo mostra só o que se aplica a ela. Setas: "
                             "P1 chegada (verde) · P2 saída (vermelha) · P3 derivação/bocais (azul).", "nova"))
        h = QHBoxLayout()
        self.c_spec, self.c_dn, self.c_fl = ed(QComboBox()), ed(QComboBox()), ed(QComboBox())
        for k, sp in T.ESPECS.items():
            self.c_spec.addItem(sp["nome"], k)
        for c in T.CLASSES_FLANGE:
            self.c_fl.addItem(c, c)
        self.e_busca = ed(QLineEdit())
        self.e_busca.setPlaceholderText("Pesquisar por nome, GTYPE ou norma…")
        for rot, w, st in (("Especificação", self.c_spec, 2), ("DN", self.c_dn, 1), ("Flange", self.c_fl, 1),
                           ("Busca", self.e_busca, 2)):
            h.addWidget(QLabel(rot))
            h.addWidget(w, st)
        lay.addLayout(h)
        sp = QSplitter()
        self.arv = QTreeWidget()
        self.arv.setHeaderLabels(["Componente", "GTYPE"])
        self.arv.setIconSize(QSize(72, 72))
        self.arv.setColumnWidth(0, 300)
        sp.addWidget(self.arv)
        dir_ = QWidget()
        v = QVBoxLayout(dir_)
        self.vista = V.VistaComponente()
        v.addWidget(self.vista, 3)
        self.ficha = calc("")
        self.ficha.setWordWrap(True)
        self.ficha.setTextFormat(Qt.RichText)
        self.ficha.setAlignment(Qt.AlignTop)
        rolagem = QScrollArea()
        rolagem.setWidgetResizable(True)
        rolagem.setWidget(self.ficha)
        v.addWidget(rolagem, 2)
        self.b_ins = QPushButton("➕ INSERIR NO DESENHO")
        self.b_ins.setProperty("acao", "primaria")
        self.b_ins.setEnabled(False)
        self.b_ins.clicked.connect(self._inserir)
        v.addWidget(self.b_ins)
        sp.addWidget(dir_)
        sp.setSizes([470, 690])
        lay.addWidget(sp, 1)
        self.c_spec.setCurrentIndex(self.c_spec.findData(self.l["spec"]))
        self._dns()
        self.c_fl.setCurrentIndex(max(0, self.c_fl.findData(self.l.get("flange"))))
        self.c_spec.currentIndexChanged.connect(lambda _i: (self._dns(), self._montar()))
        self.c_dn.currentIndexChanged.connect(lambda _i: self._montar())
        self.c_fl.currentIndexChanged.connect(lambda _i: self._montar())
        self.e_busca.textChanged.connect(self._filtrar)
        self.arv.currentItemChanged.connect(lambda it, _a: self._mostrar(it))
        self._montar()

    def _dns(self):
        spec = self.c_spec.currentData()
        self.c_dn.blockSignals(True)
        self.c_dn.clear()
        for r in T.ESPECS[spec]["rows"]:
            self.c_dn.addItem(T.rotulo_dn(spec, r), r["id"])
        i = self.c_dn.findData(self.l["dn"])
        self.c_dn.setCurrentIndex(i if i >= 0 else min(6, self.c_dn.count() - 1))
        self.c_dn.blockSignals(False)

    def _montar(self):
        spec = self.c_spec.currentData()
        sp = T.ESPECS[spec]
        series = list(sp["series"])
        self.l.update(spec=spec, dn=self.c_dn.currentData(), flange=self.c_fl.currentData(),
                      serie=self.l["serie"] if self.l["serie"] in series else sp["serie_pad"])
        self.c_fl.setEnabled(bool(sp["flange"]))
        atual = self.sel
        self.arv.clear()
        cats = {}
        alvo = None

        def cat(nome):
            if nome not in cats:
                cats[nome] = QTreeWidgetItem(self.arv, [nome])
                cats[nome].setExpanded(True)
            return cats[nome]
        for cid, nome, _g, _d in [V._DADOS[c] for c in RES.componentes_visuais(V.COMPONENTES)]:
            ic = V.icone_para(self.l, cid, 72)
            if ic is None:
                continue
            c, gtype, _n = classe_de(cid)
            it = QTreeWidgetItem(cat(c), [nome.replace("\n", " "), gtype])
            it.setIcon(0, ic)
            it.setData(0, Qt.UserRole, cid)
            if cid == atual:
                alvo = it
        grupos_eq = RES.grupos_equip(E.GRUPOS_EQUIP)
        for tipo, info in E.EQUIPAMENTOS.items():
            if not info["grupo"] or info["grupo"] not in grupos_eq:
                continue
            it = QTreeWidgetItem(cat("Equipamentos"), [info["nome"], "EQUI"])
            it.setData(0, Qt.UserRole, "EQ:" + tipo)
            if "EQ:" + tipo == atual:
                alvo = it
            try:
                it.setIcon(0, QIcon(V.miniatura(cena_equip(tipo)[0], 72)))
            except Exception:
                pass
        self._filtrar()
        if alvo is not None:
            self.arv.setCurrentItem(alvo)
        else:
            self._mostrar(None)

    def _filtrar(self, *_a):
        q = self.e_busca.text().strip().lower()
        for i in range(self.arv.topLevelItemCount()):
            pai = self.arv.topLevelItem(i)
            visiveis = 0
            for k in range(pai.childCount()):
                it = pai.child(k)
                cid = it.data(0, Qt.UserRole)
                norma = "" if cid.startswith("EQ:") else classe_de(cid)[2]
                ok = not q or q in ("%s %s %s %s" % (it.text(0), it.text(1), norma, pai.text(0))).lower()
                it.setHidden(not ok)
                visiveis += ok
            pai.setHidden(not visiveis)

    def _mostrar(self, it):
        cid = it.data(0, Qt.UserRole) if it is not None else None
        self.b_ins.setEnabled(bool(cid))
        if not cid:
            self.vista.definir(None)
            self.ficha.setText("Escolha um componente na árvore.")
            return
        self.sel = cid
        if cid.startswith("EQ:"):
            c, bocais = cena_equip(cid[3:])
            info = E.EQUIPAMENTOS[cid[3:]]
            html = "<b>%s</b> · GTYPE EQUI<br>%s<br>" % (info["nome"], info.get("descricao", ""))
            html += "<table cellpadding=3><tr><th>Bocal</th><th>Serviço</th><th>Eixo</th><th>DN</th><th>Classe</th></tr>"
            for b in bocais:
                html += "<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                    b["nome"], b["desc"], _eixo(b["dir"]), E.rotulo_bocal(b), b["classe"])
        else:
            c = cena(self.l, cid)
            _cat, gtype, norma = classe_de(cid)
            sp = T.ESPECS[self.l["spec"]]
            if sp["familia"] not in ("aco", "inox") and gtype in ("TUBI", "ELBO", "TEE", "REDU", "CAP") or gtype == "TUBI":
                norma = sp["norma"]
            codigo = "%s/%s/%s" % (self.l["spec"], cid, self.l["dn"])
            html = "<b>%s</b> · GTYPE %s · código %s<br>Norma: %s<br>%s<br>" % (
                V._DADOS[cid][1].replace("\n", " "), gtype, codigo, norma, V._DADOS[cid][3])
            pts = p_pontos(self.l, cid)
            if pts:
                html += "<table cellpadding=3><tr><th>P</th><th>Função</th><th>Eixo</th><th>DN</th><th>Extremidade</th></tr>"
                for no, f, _p, d, dn, ext in pts:
                    html += "<tr><td>P%d</td><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>" % (no, f, _eixo(d), dn, ext)
                html += "</table><table cellpadding=3>"
            else:
                html += "<table cellpadding=3>"
            for k, val in V.medidas(self.l, cid):
                html += "<tr><td>%s</td><td><b>%s</b></td></tr>" % (k, val)
        self.vista.definir(c)
        self.ficha.setText(html + "</table>")

    def _inserir(self):
        cid = self.sel
        self.s.tpl.update(spec=self.l["spec"], dn=self.l["dn"], serie=self.l["serie"], flange=self.l["flange"])
        if cid.startswith("EQ:"):
            self.s.ativar_insercao_equip(cid[3:])
        elif cid in ("PIPE", "CURVA90LR", "CURVA90SR", "CURVA45"):
            self.s.ativar_tracado()                     # tubo e curvas nascem do traçado
        else:
            self.s.ativar_insercao(cid)
        self.close()
