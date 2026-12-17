# SPDX-License-Identifier: GPL-3.0-or-later
"""Interface: sessão, editor da linha (caramelo = editável), painel lateral, menu, barra e etiquetas."""
from __future__ import annotations

import copy
import logging
import math
import os

from PySide6.QtCore import QSize, Qt, QTimer, Signal
from PySide6.QtGui import QAction, QColor, QFont, QIcon, QPalette, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QGridLayout, QGroupBox,
    QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMessageBox, QPushButton, QScrollArea, QSpinBox, QTableWidget,
    QTableWidgetItem, QTabWidget, QToolBar, QVBoxLayout, QWidget,
)

from . import host
from . import modelo as M
from . import tabelas as T
from .estilo import ESTILO, banner, calc, ed, legenda

log = logging.getLogger("ingetrazo.plugins.tubulacao_industrial")
ICONES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
TOOLBAR = "tubulacao_industrial_toolbar"
_SESSOES = {}

RAIOS = [("Padrão da norma / família", 0.0), ("1,0 D (curva curta)", 1.0), ("1,5 D (curva longa)", 1.5),
         ("2 D", 2.0), ("3 D", 3.0), ("5 D", 5.0)]
EXTR = [("Livre (sem conexão)", "LIVRE"), ("Flange", "FLANGE"), ("Tampão (cap)", "TAMPAO")]
EXTR_INICIO = [("Livre (sem conexão)", "LIVRE"), ("Flange", "FLANGE")]


def _diferido(fn):
    return lambda _checked=False, f=fn: QTimer.singleShot(0, f)


def _icone(nome, janela):
    escuro = True
    try:
        escuro = janela.palette().color(QPalette.Window).lightness() < 128
    except Exception:
        pass
    ordem = ["%s.svg" % nome, "%s_light.svg" % nome] if escuro else ["%s_light.svg" % nome, "%s.svg" % nome]
    for fn in ordem:
        p = os.path.join(ICONES, fn)
        if os.path.exists(p):
            return QIcon(p)
    return QIcon()


def _combo(itens, editavel=True):
    c = QComboBox()
    for txt, dado in itens:
        c.addItem(txt, dado)
    return ed(c) if editavel else c


def _spin(minv, maxv, val, suf=" mm", dec=1, passo=100.0):
    s = QDoubleSpinBox()
    s.setRange(minv, maxv)
    s.setDecimals(dec)
    s.setSingleStep(passo)
    s.setSuffix(suf)
    s.setValue(val)
    s.setGroupSeparatorShown(False)
    return ed(s)


def _set_combo(c, dado):
    i = c.findData(dado)
    if i >= 0:
        c.setCurrentIndex(i)


def _garante(c, dado, nome):
    """Seleciona ``dado``; se a modalidade não o oferece (projeto de outra modalidade), acrescenta-o ao fim da lista."""
    if c.findData(dado) < 0 and nome:
        c.addItem(nome, dado)
    _set_combo(c, dado)


# ===================================================================== sessão
class Sessao:
    def __init__(self, app):
        self.app = app
        self.tpl = M.nova_linha("INCENDIO", "L-001")
        self.painel = None
        self.paineis = []
        self.dialogos = []
        self.etiquetas = True
        self.fluxo = True
        self._cache_etq = {}
        self._cache_l = {}
        self.opts_peca = dict(giro=0.0, fim=None, tag="", inv=False, meio=True, alt=300.0, para=None, fixar="auto",
                              alvo_idx=0)
        self._indice = None
        self.paleta = None
        self.paleta_i = None
        self.paleta_e = None
        self.tags_pecas = True
        self.tags_todas = False
        self._cache_tags = {}
        self.bolhas = True
        self._cache_e = {}
        self.opts_equip = dict(tag="", D=None, L=None, escala=None, dn_proc=None, dn_aux=None, classe="ASME 150", yaw=0.0,
                               z_extra=0.0)
        self.tool_tracar = None

    @property
    def viewport(self):
        return self.app.viewport

    @property
    def scene(self):
        return self.app.viewport.scene

    @property
    def janela(self):
        return self.app.window

    # ---------------------------------------------------------- mensagens
    def flash(self, txt, ms=4000):
        fn = getattr(self.viewport, "flash_status", None)
        if callable(fn):
            try:
                fn(txt, ms)
            except Exception:
                pass

    def erro(self, txt):
        QMessageBox.warning(self.janela, "Tubulação", txt)

    # ---------------------------------------------------------- consultas
    def selecionada(self):
        gs = host.selecionadas(self.scene)
        return gs[0] if len(gs) == 1 else None

    def selecionar(self, g):
        sel = getattr(self.scene, "selection", None)
        if sel is not None:
            sel.clear()
            sel.add(g)
        self.viewport.update()

    def linhas_cache(self):
        """[(grupo, linha)] — dicts compartilhados, SOMENTE LEITURA (evita copiar a cada movimento do mouse)."""
        out, vivos = [], set()
        for g in host.iter_groups(self.scene):
            if not host.is_linha(g):
                continue
            vivos.add(id(g))
            c = self._cache_l.get(id(g))
            if c is None or host.mudou(c[0], g):
                c = (host.chave(g), host.dados(g), g)
                self._cache_l[id(g)] = c
            out.append((g, c[1]))
        for k in list(self._cache_l):
            if k not in vivos:
                del self._cache_l[k]
        return out

    def equips_cache(self):
        """[(grupo, equipamento)] — dicts compartilhados, SOMENTE LEITURA."""
        out, vivos = [], set()
        for g in host.iter_groups(self.scene):
            if not host.is_equip(g):
                continue
            vivos.add(id(g))
            c = self._cache_e.get(id(g))
            if c is None or host.mudou(c[0], g):
                c = (host.chave(g), host.dados_eq(g), g)
                self._cache_e[id(g)] = c
            out.append((g, c[1]))
        for k in list(self._cache_e):
            if k not in vivos:
                del self._cache_e[k]
        return out

    def usados(self, excluir=None):
        """Todas as tags em uso no projeto (linhas, itens, tês e equipamentos), exceto as do grupo ``excluir``."""
        u = set()
        for g, l in self.linhas_cache():
            if g is excluir:
                continue
            u.add(l["tag"])
            for it in l["itens"]:
                if it.get("tag"):
                    u.add(it["tag"])
            for r in l.get("ramais", []):
                if r.get("tag_te"):
                    u.add(r["tag_te"])
        for _g, eq in self.equips_cache():
            if eq.get("tag"):
                u.add(eq["tag"])
        return u

    notas_adaptacao = ()

    def partes_linha(self, l, grupo=None, eq_extra=(), trocadas=None):
        """Monta a linha ADAPTANDO diâmetros/ligações e GARANTINDO tags. ``eq_extra``: equipamentos que entram no
        mesmo passo; ``trocadas``: {tag: linha nova} de outras linhas alteradas no mesmo passo."""
        from . import adaptar as A
        novos_eq = {e.get("tag") for e in eq_extra}           # versão nova substitui a antiga do mesmo equipamento
        equips = [e for _g, e in self.equips_cache() if e.get("tag") not in novos_eq] + list(eq_extra)
        trocadas = trocadas or {}
        outras = [trocadas.get(d["tag"], d) for g, d in host.linhas_da_cena(self.scene)
                  if g is not grupo and d["tag"] != l.get("tag")]
        outras += [d for t, d in trocadas.items() if t != l.get("tag") and all(o.get("tag") != t for o in outras)]
        nova, notas = A.adaptar(l, equips, outras)
        l.clear()
        l.update(nova)
        self.notas_adaptacao = notas
        u = self.usados(grupo)
        for outra in trocadas.values():                  # linhas refeitas no mesmo passo ainda não estão na cena
            if outra.get("tag") != l.get("tag"):
                u |= {it["tag"] for it in outra.get("itens", []) if it.get("tag")}
        if not (l.get("tag") or "").strip() or l["tag"] in u:
            l["tag"] = host.tag_livre(self.scene, T.sigla(l.get("servico")) + "-")
        u.add(l["tag"])
        M.garantir_tags(l, u)
        p = host.partes(l)
        p["avisos"] = list(notas) + list(p["avisos"])
        return p

    def dependentes(self, l, grupo=None, feitas=()):
        """Comandos que refazem o que depende de ``l``: tronco com o diâmetro do tê e vizinhas que já a adaptavam."""
        from . import adaptar as A
        from . import juncoes as J
        cmds = []
        pontas = [tuple(l["pontos"][0]), tuple(l["pontos"][-1])]
        for g, d in host.linhas_da_cena(self.scene):
            if g is grupo or d["tag"] == l["tag"] or d["tag"] in feitas:
                continue
            muda = False
            for r in d.get("ramais", []):
                if r.get("tag") == l["tag"]:
                    od = min(M.dim(l)["od"], M.dim(d)["od"])
                    row = J._linha_de(d["spec"], od)["id"]
                    muda, r["dn"] = muda or row != r.get("dn"), row
            for lado, q in (("inicio", d["pontos"][0]), ("fim", d["pontos"][-1])):
                muda = muda or (A.tem_auto(d, lado) and any(M.vlen(M.sub(tuple(q), p)) <= 60.0 for p in pontas))
            if muda:
                cmds.append(host.cmd_rebuild(g, self.partes_linha(d, g, trocadas={l["tag"]: l}), selecionar=False))
        return cmds

    def piso_sob(self, eq):
        """Cota (mm) do piso modelado mais próximo abaixo do equipamento, ou o nível 0."""
        try:
            c = self.indice_construcao().candidatos((eq["x"], eq["y"], max(eq["z"], 0.0) + 20.0), 0.0, (1.0, 0.0, 0.0),
                                                    "SHOE")
            return c[0]["z"] if c else 0.0                  # a base nunca fica abaixo do piso (ou do nível 0)
        except Exception:
            log.exception("tubulação: piso sob o equipamento")
            return 0.0

    def adaptar_tudo(self):
        """Nivela os equipamentos e refaz as adaptações do desenho todo, em um passo de desfazer."""
        if not self.auto.ajustar(None):
            self.flash("Nada a ajustar: níveis, diâmetros e ligações já conferem.", 6000)

    def ligar_automatico(self, ligado):
        self.auto.ligado = bool(ligado)
        self.flash("Nivelamento e adaptação automáticos %s." % ("LIGADOS" if ligado else "desligados"), 4000)

    def completar_tags(self):
        """Completa/corrige tags de TODO o desenho (inclusive de desenhos antigos). -> nº de tags criadas."""
        cmds, total, acum = [], 0, set()
        for g, l in host.linhas_da_cena(self.scene):
            base = self.usados(g) | acum
            antes = l["tag"]
            if not (l.get("tag") or "").strip() or l["tag"] in base:
                l["tag"] = host.tag_livre(self.scene, T.sigla(l.get("servico")) + "-")
                while l["tag"] in base:
                    l["tag"] = M.proxima_tag(T.sigla(l.get("servico")), base)
                total += 1
            base.add(l["tag"])
            n = M.garantir_tags(l, base)
            total += n
            acum.add(l["tag"])
            acum.update(i["tag"] for i in l["itens"] if i.get("tag"))
            acum.update(r["tag_te"] for r in l.get("ramais", []) if r.get("tag_te"))
            if n or l["tag"] != antes:
                cmds.append(host.cmd_rebuild(g, host.partes(l), selecionar=False))
        usados_eq = set()
        for g, eq in host.equips_da_cena(self.scene):
            from . import equip as E
            if not (eq.get("tag") or "").strip() or eq["tag"] in usados_eq:
                eq["tag"] = host.tag_livre_eq(self.scene, E.EQUIPAMENTOS[eq["tipo"]]["pref"])
                cmds.append(host.cmd_rebuild(g, host.partes_eq(eq), selecionar=False))
                total += 1
            usados_eq.add(eq["tag"])
        if cmds:
            err = host.executar(self.viewport, host.cmd_varios(cmds))
            if err:
                self.erro(err)
        self.flash("%d tag(s) criadas/corrigidas." % total if total else "Todas as tags já estão completas.", 4000)
        self.atualizar()
        return total

    def abrir_tags(self):
        from .dialogos import DialogoTags
        d = DialogoTags(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def nome_equip(self, tipo):
        from . import equip as E
        return E.EQUIPAMENTOS[tipo]["nome"]

    def altura_base(self, eq):
        """Altura do pedestal (mm) do equipamento até o piso mais próximo abaixo (laje/plataforma) ou o nível 0."""
        if not self.opts_equip.get("pedestal", True):
            return 0.0
        z = float(eq.get("z", 0.0))
        if z < 5.0:
            return 0.0
        try:
            c = self.indice_construcao().candidatos((eq["x"], eq["y"], z + 20.0), 0.0, (1.0, 0.0, 0.0), "SHOE")
            zf = min(z, c[0]["z"]) if c else 0.0
        except Exception:
            zf = 0.0
        return z - zf if z - zf > 5.0 else 0.0

    def inserir_equip(self, eq, enc=None):
        from . import equip as E
        eq = dict(eq)
        eq["ped"] = self.altura_base(eq)
        cat = E.EQUIPAMENTOS[eq["tipo"]]
        eq["tag"] = (self.opts_equip.get("tag") or "").strip() or host.tag_livre_eq(self.scene, cat["pref"])
        usados = {d["tag"] for _g, d in self.equips_cache()}
        if eq["tag"] in usados:
            eq["tag"] = host.tag_livre_eq(self.scene, cat["pref"])
        p = host.partes_eq(eq)
        g = host.make_group(p)
        extra = []
        msg_enc = ""
        if enc and enc.get("tipo") == "trecho":   # em série: a linha é cortada e religada aos bocais de entrada e saída
            from . import encaixe as EN
            from core.history import InsertGroupCommand
            up, dn, perdidos = EN.dividir(enc)
            dn["tag"] = host.tag_livre(self.scene, T.sigla(dn.get("servico")) + "-")
            eqw = [p["ext"][host.KEY]["eq"]]
            extra.append(host.cmd_rebuild(enc["g"], self.partes_linha(up, enc["g"], eqw), selecionar=False))
            extra.append(InsertGroupCommand(host.make_group(self.partes_linha(dn, None, eqw, {up["tag"]: up}))))
            msg_enc = " Linha %s cortada: entrada/saída %s alinhadas; trecho a jusante = %s. %s%s" % (
                enc["l"]["tag"], enc["noz"], dn["tag"], "; ".join(enc["aviso"]),
                (" (%d peça(s) sobre o equipamento removida(s))" % perdidos) if perdidos > 0 else "")
        elif enc:                                 # ligado à ponta de uma linha: terminal ajustado no mesmo passo
            from . import encaixe as EN
            l2 = EN.linha_ajustada(enc)
            extra.append(host.cmd_rebuild(enc["g"], self.partes_linha(l2, enc["g"], [p["ext"][host.KEY]["eq"]]),
                                          selecionar=False))
            msg_enc = " Ligado a %s (bocal %s, alinhado). %s" % (enc["l"]["tag"], enc["noz"], "; ".join(enc["aviso"]))
        err = host.executar(self.viewport, host.cmd_inserir(g, extra))
        if err:
            self.erro(err)
            return None
        self.selecionar(g)
        if enc:
            self.flash("%s inserido.%s%s" % (eq["tag"], msg_enc, (" Pedestal de %.0f mm até o piso/nível 0." % eq["ped"])
                                            if eq.get("ped") else ""), 7000)
        else:
            self.flash("%s inserido: %d bocal(is) flangeado(s). Trace uma linha começando num bocal para ligar a "
                       "tubulação." % (eq["tag"], len(p["ext"][host.KEY]["eq"]["bocais"])), 6000)
        self.atualizar()
        return g

    def aplicar_equip(self, grupo, eq):
        eq["ped"] = self.altura_base(eq)
        outros = {d["tag"] for g, d in self.equips_cache() if g is not grupo}
        if not (eq.get("tag") or "").strip():
            from . import equip as E
            eq["tag"] = host.tag_livre_eq(self.scene, E.EQUIPAMENTOS[eq["tipo"]]["pref"])
        if eq["tag"] in outros:
            self.erro("A tag %s já existe em outro equipamento." % eq["tag"])
            return False
        p = host.partes_eq(eq)
        err = host.executar(self.viewport, host.cmd_rebuild(grupo, p))
        if err:
            self.erro(err)
            return False
        self.atualizar()
        return True

    def ativar_insercao_equip(self, tipo):
        from .tools import InserirEquipTool
        self.viewport.set_active_tool(InserirEquipTool(self, tipo, self.opts_equip))

    def abrir_paleta_equip(self):
        from .paleta_equip import PaletaEquip
        if self.paleta_e is None or not self.paleta_e.isVisible():
            self.paleta_e = PaletaEquip(self)
        self.paleta_e.show()
        self.paleta_e.raise_()
        self.paleta_e.refrescar()

    def abrir_equipamentos(self):
        from .dialogos_equip import DialogoEquipamentos
        d = DialogoEquipamentos(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def abrir_editor_equip(self, grupo=None):
        from .dialogos_equip import DialogoEditarEquip
        if grupo is None:
            gs = host.selecionados_eq(self.scene)
            grupo = gs[0] if len(gs) == 1 else None
        if grupo is None:
            self.erro("Selecione um equipamento no desenho.")
            return
        d = DialogoEditarEquip(self, grupo, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def procurar_bocal(self, pmm):
        """(grupo, equipamento, bocal) cujo flange está junto a ``pmm``, ou None."""
        melhor = None
        for g, eq in self.equips_cache():
            for b in eq.get("bocais", []):
                d = M.vlen(M.sub(pmm, tuple(b["pos"])))
                lim = max(160.0, b["de"] * 0.9)
                if d <= lim and (melhor is None or d < melhor[0]):
                    bb = dict(b)
                    bb["pos"] = tuple(b["pos"])
                    bb["dir"] = tuple(b["dir"])
                    melhor = (d, g, eq, bb)
        return melhor[1:] if melhor else None

    def nome_peca(self, cid):
        from .visual import _DADOS
        return _DADOS[cid][1].replace("\n", " ") if cid in _DADOS else cid

    def procurar_ramal(self, pmm):
        """Ponto inicial de um ramal: (grupo, linha, seg, pos, ponto, idx_te|None) ou None.
        Se o ponto está na saída de um tê já inserido (idx_te), o ramal continua dele."""
        pares = self.linhas_cache()
        for g, l in pares:
            P = l["pontos"]
            for idx, r in enumerate(l.get("ramais", [])):
                if r.get("tag"):
                    continue
                if r["seg"] >= len(P) - 1:
                    continue
                ax = M.unit(M.sub(tuple(P[r["seg"] + 1]), tuple(P[r["seg"]])))
                centro = M.add(tuple(P[r["seg"]]), M.mul(ax, r["pos"]))
                saida = M.add(centro, M.mul(M.unit(tuple(r["dir"])), M.tee_c(l, M.dim(l))))
                if M.vlen(M.sub(pmm, saida)) < 45.0:
                    return (g, l, r["seg"], r["pos"], saida, idx)
        r = M.achar_ramal([copy.deepcopy(d) for _, d in pares], pmm)
        if r is None:
            return None
        linha, seg, pos, pt = r
        for g, d in pares:
            if d["tag"] == linha["tag"]:
                return (g, d, seg, pos, pt, None)
        return None

    # ---------------------------------------------------------- operações
    def criar_linha(self, pts, ramal=None, bocal=None):
        l = copy.deepcopy(self.tpl)
        if bocal and bocal[2].get("servico") in T.SERVICOS:       # bocal de PVC (louça, caixa): a linha segue o bocal
            noz = bocal[2]
            l.update(servico=noz["servico"], spec=noz["spec"], dn=noz["row"], serie=T.SERVICOS[noz["servico"]]["serie"])
        l.update(tag=host.tag_livre(self.scene, T.sigla(l.get("servico")) + "-"),
                 pontos=[list(map(float, p)) for p in pts], itens=[], ramais=[], anexo_M=0.0)
        extra = []
        msg = ""
        if bocal:
            _g, _eq, noz = bocal
            if noz["classe"] in T.CLASSES_FLANGE:
                l["flange"] = noz["classe"]
            if M.flangeavel(l):
                l["inicio"] = "FLANGE"
            msg = "Ligada ao bocal %s de %s." % (noz["nome"], _eq["tag"])
        if ramal and ramal[5] is not None:                 # continua a saída de um tê já inserido
            grupo, pl, seg, pos, _pt, idx = ramal
            pl = copy.deepcopy(pl)
            pl["ramais"][idx].update(tag=l["tag"], dn=l["dn"])
            pp = self.partes_linha(pl, grupo)
            extra.append(host.cmd_rebuild(grupo, pp, selecionar=False))
            msg = "Ramal ligado ao tê de %s." % pl["tag"]
        elif ramal:
            grupo, pl, seg, pos, _pt, _i = ramal
            pl = copy.deepcopy(pl)
            P = pl["pontos"]
            dpar = M.unit(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
            d1 = M.unit(M.sub(tuple(pts[1]), tuple(pts[0])))
            if M.vlen(M.cross(dpar, d1)) < 0.3:
                msg = "Ramal quase paralelo ao tubo: criado sem tê."
            else:
                ds = M.dim(pl)
                l["anexo_M"] = M.tee_c(pl, ds)
                from . import juncoes as J                # derivação nunca maior que o tronco: o ramal reduz
                br = J._linha_de(pl["spec"], min(M.dim(l)["od"], ds["od"]))["id"]
                pl["ramais"].append(dict(seg=seg, pos=pos, dn=br, dir=list(d1), tag=l["tag"]))
                pp = self.partes_linha(pl, grupo)
                extra.append(host.cmd_rebuild(grupo, pp, selecionar=False))
                msg = "Ramal de %s criado com tê." % pl["tag"]
        p = self.partes_linha(l, trocadas={pl["tag"]: pl} if ramal else None)
        g = host.make_group(p)
        err = host.executar(self.viewport, host.cmd_inserir(g, extra))
        if err:
            self.erro(err)
            return None
        self.selecionar(g)
        self.flash("%s criada. %s %s" % (l["tag"], msg, " ".join(p["avisos"])), 5000)
        self.atualizar()
        return g

    def aplicar(self, grupo, l):
        outros = {d["tag"] for g, d in host.linhas_da_cena(self.scene) if g is not grupo}
        if l["tag"] in outros:
            self.erro("A tag %s já existe em outra linha. Escolha outra." % l["tag"])
            return False
        p = self.partes_linha(l, grupo)
        deps = self.dependentes(l, grupo)
        cmd = host.cmd_rebuild(grupo, p)
        err = host.executar(self.viewport, host.cmd_varios([cmd] + deps) if deps else cmd)
        if err:
            self.erro(err)
            return False
        if p["avisos"]:
            self.flash("Atenção: " + " ".join(p["avisos"][:3]), 6000)
        self.atualizar()
        return True

    def indice_construcao(self):
        """Índice de pisos, lajes, vigas, pilares e paredes do desenho (cache por versão da cena)."""
        from .superficies import Indice
        if self._indice is None:
            self._indice = Indice(self.scene)
        self._indice.atualizar()
        return self._indice

    def opcoes_suporte(self, l, seg, pos, cid, o):
        """Para suportes: resolve a fixação (piso/nível 0 · laje/viga · parede/pilar) e devolve as opções com
        altura, giro e destino. Para as demais peças devolve ``o`` como veio."""
        if not cid.startswith("SUP_") or cid.startswith("SUP_U_"):     # suporte do usuário tem tamanho fixo
            return o
        from . import superficies as SF
        P = l["pontos"]
        a, b = tuple(P[seg]), tuple(P[seg + 1])
        ax = M.unit(M.sub(b, a))
        p = M.add(a, M.mul(ax, pos))
        ro = M.dim(l)["od"] / 2.0
        r = SF.alvo_suporte(self.indice_construcao(), p, ro, ax, cid[4:], o.get("fixar", "auto"), o.get("alvo_idx", 0),
                            o.get("alt"))
        o2 = dict(o)
        o2.update(alt=r["alt"], alvo=r["alvo"])
        if cid[4:] in ("HANGER", "CLAMP") and r["kind"] not in ("manual", "nenhum"):
            o2["giro"] = r["giro"]
        o2["_n"] = r.get("n", 0)
        return o2

    def opts_mudaram(self):
        if self.paleta is not None and self.paleta.isVisible():
            self.paleta.carregar_opts()

    def alongar_trecho(self, l, seg, falta):
        """Alonga o trecho ``seg`` em ``falta`` mm deslocando o lado livre (nunca o preso a um bocal).
        Devolve o deslocamento aplicado ao início do trecho (para reposicionar itens), ou None se impossível."""
        P = l["pontos"]
        ax = M.unit(M.sub(tuple(P[seg + 1]), tuple(P[seg])))
        fixos = [tuple(b["pos"]) for _g, e in self.equips_cache() for b in e.get("bocais", [])]

        def preso(p):
            return any(M.vlen(M.sub(tuple(p), f)) < 40.0 for f in fixos)
        if not preso(P[-1]):                                  # desloca tudo depois do trecho
            for k in range(seg + 1, len(P)):
                P[k] = list(M.add(tuple(P[k]), M.mul(ax, falta)))
            return 0.0
        if not preso(P[0]) and float(l.get("anexo_M", 0) or 0) <= 0:
            for k in range(0, seg + 1):                       # desloca tudo antes do trecho (para trás)
                P[k] = list(M.sub(tuple(P[k]), M.mul(ax, falta)))
            return falta
        return None

    def inserir_peca(self, grupo, cid, seg, pos, opts, tee=None, alongar=0.0):
        l = host.dados(grupo)
        if alongar > 0.5:
            desl = self.alongar_trecho(l, seg, alongar)
            if desl is None:
                self.erro("Trecho curto demais e as duas pontas estão presas a equipamentos: afaste o equipamento.")
                return False
            if desl:
                pos += desl
                for it in l["itens"]:
                    if it["seg"] == seg:
                        it["pos"] += desl
                for r in l.get("ramais", []):
                    if r["seg"] == seg:
                        r["pos"] += desl
        if cid in ("TEE", "TEEREDUCAO"):
            br = l["dn"] if cid == "TEE" else M.outra_linha(l, -2)
            l["ramais"].append(dict(seg=seg, pos=pos, dn=br, dir=[float(c) for c in tee["dir"]], tag=""))
        else:
            opts = self.opcoes_suporte(l, seg, pos, cid, opts)
            it = M.item_para(cid, l, seg, pos, opts)
            if it is None:
                return False
            dn_peca = opts.get("dn_item")
            chave_u = it.get("tipo") if it.get("tipo") in T.FTF_USUARIO else None
            if chave_u:                                  # item do usuário tem diâmetro próprio: reduções se preciso
                from . import meus
                row = meus.linha_dn(l["spec"], meus.DEFS[chave_u]["conexoes"][0]["nps"])
                dn_peca = row if row != M.dim(l)["row"] else None
            if dn_peca and it["tipo"] in set(T.VALVULAS) | set(T.INSTR_LINHA):
                from . import adaptar as A
                try:
                    A.com_reducoes(l, it, dn_peca)
                except (ValueError, KeyError) as e:
                    self.erro(str(e))
                    return False
            else:
                l["itens"].append(it)
        ok = self.aplicar(grupo, l)
        if ok:
            self.flash("%s inserido(a) em %s (trecho %d, %.0f mm)." % (self.nome_peca(cid), l["tag"], seg + 1, pos), 3500)
        return ok

    def aplicar_extremidade(self, grupo, lado, cid):
        l = host.dados(grupo)
        if cid == "FLANGE":
            l[lado] = "FLANGE"
        elif cid in T.TERMINAIS:                  # residencial: joelho com bucha, adaptador de caixa, terminal de ventilação
            l["fim"] = cid
            l["giro_fim"] = float(self.opts_peca.get("giro", 0.0))
        else:
            l["fim"] = "TAMPAO"
        return self.aplicar(grupo, l)

    def auto_suportes(self, grupo=None):
        grupo = grupo or self.selecionada()
        if grupo is None:
            self.erro("Selecione uma linha para distribuir os suportes.")
            return
        l = host.dados(grupo)
        from . import superficies as SF
        idx = self.indice_construcao()
        modo = self.opts_peca.get("fixar", "auto")
        n, vao = M.auto_suportes(l, alvo_fn=lambda p, tipo, ax, ro: SF.alvo_suporte(idx, p, ro, ax, tipo, modo, 0,
                                                                                    self.opts_peca.get("alt")))
        if self.aplicar(grupo, l):
            self.flash("%d suporte(s) em %s, espaçados no máximo a %.2f m (referência)." % (n, l["tag"], vao / 1000.0), 6000)

    def ativar_insercao(self, cid):
        from .tools import InserirPecaTool
        if not self.linhas_cache():
            self.erro("Não há linhas de tubulação no desenho. Trace uma linha primeiro.")
            return
        self.viewport.set_active_tool(InserirPecaTool(self, cid, self.opts_peca))

    def abrir_paleta(self, modo="pecas"):
        from .paleta import PaletaPecas
        atr = "paleta" if modo == "pecas" else "paleta_i"
        pal = getattr(self, atr)
        if pal is None or not pal.isVisible():
            pal = PaletaPecas(self, modo)
            setattr(self, atr, pal)
        pal.show()
        pal.raise_()
        pal.refrescar()

    def abrir_paleta_instr(self):
        self.abrir_paleta("instrumentos")

    def abrir_instrumentos(self):
        from .dialogos import DialogoInstrumentos
        d = DialogoInstrumentos(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def proxima_tag_instr(self, ins):
        """Tag ISA 5.1 livre para o instrumento (ex.: FT-001, PT-002)."""
        pref = T.INSTRUMENTOS[ins]["isa"].split("/")[-1]
        usados = set()
        for _g, l in self.linhas_cache():
            for it in l["itens"]:
                if it.get("tag"):
                    usados.add(it["tag"])
        n = 1
        while "%s-%03d" % (pref, n) in usados:
            n += 1
        return "%s-%03d" % (pref, n)

    def abrir_fluxograma(self):
        from . import pranchas as PR
        from .dialogo_fluxograma import DialogoFluxograma
        PR.registrar_formatos()
        PR.silenciar_gizmos(self.viewport)
        d = DialogoFluxograma(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def isometricos(self, dxf=False):
        """Isométrico das linhas selecionadas (ou de todas): uma folha A3 por linha, ou um DXF por linha."""
        from PySide6.QtWidgets import QFileDialog
        from . import fluxograma as FX
        from . import isometrico as ISO
        from . import pranchas as PR
        gs = [g for g in host.selecionadas(self.scene) if host.is_linha(g)]
        linhas = [host.dados(g) for g in (gs or [g for g, _ in host.linhas_da_cena(self.scene)])]
        linhas = [l for l in linhas if len(l["pontos"]) >= 2]
        if not linhas:
            self.erro("Não há linhas de tubulação no desenho.")
            return
        pasta = QFileDialog.getExistingDirectory(self.janela, "Pasta para os isométricos DXF") if dxf else ""
        if dxf and not pasta:
            return
        comp, avisos, feitos = None, [], 0
        for l in linhas:
            try:
                r = ISO.gerar(self, l)
                if dxf:
                    nome = "".join(c if c.isalnum() or c in "-_" else "_" for c in l["tag"])
                    FX.exportar_dxf(self, {}, os.path.join(pasta, "ISO_%s.dxf" % nome), r)
                else:
                    comp, _av = FX.criar_folha(self.viewport, self, dict(numero="ISO-" + l["tag"]), r)
                avisos += ["%s: %s" % (l["tag"], a) for a in r["avisos"]]
                feitos += 1
            except Exception as e:  # noqa: BLE001
                log.exception("isométrico %s", l.get("tag"))
                avisos.append("%s: falhou (%s)" % (l.get("tag"), e))
        if comp is not None:
            PR.mostrar_no_compositor(self.janela, comp)
        txt = "%d isométrico(s) %s." % (feitos, "gravado(s) em " + pasta if dxf else "criado(s) nas pranchas")
        if avisos:
            self.erro(chr(10).join([txt, ""] + avisos[:15]))
        else:
            self.flash(txt, 6000)

    def abrir_simulacao(self):
        from .dialogo_sim import DialogoSimulacao
        d = DialogoSimulacao(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def abrir_listas(self):
        from .dialogo_listas import DialogoListas
        d = DialogoListas(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def obstaculos(self):
        """[(nome, bocais, faces mm)] dos equipamentos e da construção modelada, para as interferências."""
        from . import equip as E
        out = []
        for _g, e in self.equips_cache():
            faces = [f[0] for f in E.construir(dict(e))["malha"].f]
            out.append((e.get("tag") or e["tipo"], [b["pos"] for b in e.get("bocais", [])], faces))
        obra = {}
        for f in self.indice_construcao().faces:
            obra.setdefault(f["nome"] or "construção", []).append(f["p"])
        return out + [(nome, [], faces) for nome, faces in obra.items()]

    def abrir_catalogo(self):
        from .catalogo import DialogoCatalogo
        d = DialogoCatalogo(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def abrir_pranchas(self):
        from . import pranchas as PR
        from .dialogo_pranchas import DialogoPranchas
        PR.registrar_formatos()
        PR.silenciar_gizmos(self.viewport)
        d = DialogoPranchas(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def abrir_engenharia(self, grupo=None):
        grupo = grupo or self.selecionada()
        if grupo is None or not host.is_linha(grupo):
            self.erro("Selecione uma linha de tubulação no desenho.")
            return
        from .dialogo_eng import DialogoEngenharia
        d = DialogoEngenharia(self, grupo, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.destroyed.connect(lambda *_: self.dialogos.remove(d) if d in self.dialogos else None)
        d.show()

    def exportar_pcf(self):
        """PCF de todas as linhas do desenho (ou só das selecionadas)."""
        from PySide6.QtWidgets import QFileDialog
        from . import pcf as PCF
        gs = host.selecionadas(self.scene)
        pares = []
        for g in (gs if gs and all(host.is_linha(x) for x in gs) else [g for g, _ in host.linhas_da_cena(self.scene)]):
            if not host.is_linha(g):
                continue
            l = host.dados(g)
            if len(l["pontos"]) >= 2:
                pares.append((l, M.analisar(l)))
        if not pares:
            self.erro("Não há linhas de tubulação no desenho.")
            return
        nome, _ = QFileDialog.getSaveFileName(self.janela, "Exportar PCF (Isogen)", "projeto.pcf", "PCF (*.pcf)")
        if nome:
            PCF.escrever(pares, nome)
            self.flash("PCF gravado: %s (%d linha(s))" % (nome, len(pares)))

    def abrir_verificacao(self):
        from .dialogos import DialogoVerificacao
        d = DialogoVerificacao(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def vista(self, nome):
        import math as _m
        cam = self.viewport.camera
        pts = [p for _, l in self.linhas_cache() for p in l["pontos"]]
        try:
            if nome == "iso":
                cam.yaw, cam.pitch = _m.radians(-45.0), _m.radians(35.264)
                cam.perspective = False
            else:
                cam.set_view({"planta": "top", "frente": "front", "lado": "right"}[nome])
                cam.perspective = False
            if pts:
                from PySide6.QtGui import QVector3D
                xs, ys, zs = ([p[k] * 0.001 for p in pts] for k in range(3))
                c = QVector3D((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, (min(zs) + max(zs)) / 2)
                ext = max(max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs), 1.0)
                cam.target = c
                cam.distance = ext * 1.8
        except Exception:
            log.exception("tubulação: vista")
        self.viewport.update()

    def adicionar_trecho(self, grupo, vec):
        l = host.dados(grupo)
        u = l["pontos"][-1]
        l["pontos"].append([u[0] + vec[0], u[1] + vec[1], u[2] + vec[2]])
        return self.aplicar(grupo, l)

    def remover_ultimo(self, grupo):
        l = host.dados(grupo)
        if len(l["pontos"]) <= 2:
            self.erro("A linha precisa de ao menos 2 pontos. Apague o grupo para remover a linha.")
            return False
        l["pontos"].pop()
        n = len(l["pontos"]) - 1
        l["itens"] = [i for i in l["itens"] if i["seg"] < n]
        l["ramais"] = [r for r in l["ramais"] if r["seg"] < n]
        return self.aplicar(grupo, l)

    def escolher_pos(self, grupo, callback):
        from .tools import EscolherPontoTool

        def ao(pmm):
            l = host.dados(grupo)
            P = l["pontos"]
            best = None
            for i in range(len(P) - 1):
                dist, s, L = M.ponto_seg(pmm, tuple(P[i]), tuple(P[i + 1]))
                if best is None or dist < best[0]:
                    best = (dist, i, s)
            if best:
                callback(best[1], best[2])
        self.viewport.set_active_tool(EscolherPontoTool(ao))

    def ativar_tracado(self):
        from .tools import TracarLinhaTool
        self.tool_tracar = TracarLinhaTool(self)
        self.viewport.set_active_tool(self.tool_tracar)

    # ---------------------------------------------------------- janelas
    def inverter_fluxo(self, grupo, l):
        """Troca o sentido do fluxo da linha ``l`` (dados do grupo, com o que está na tela). -> bool"""
        l["fluxo_inv"] = not l.get("fluxo_inv")
        ok = self.aplicar(grupo, l)
        if ok:
            self.flash("Linha %s: fluxo %s (Ctrl+Z desfaz)." % (l["tag"], "invertido" if l["fluxo_inv"] else
                                                             "no sentido do traçado"), 5000)
        return ok

    def abrir_editor(self, grupo=None):
        grupo = grupo or self.selecionada()
        if grupo is None:
            self.erro("Selecione uma linha de tubulação no desenho.")
            return
        d = QDialog(self.janela)
        d.setWindowTitle("Editar linha %s" % host.dados(grupo)["tag"])
        d.resize(460, 720)
        d.setStyleSheet(ESTILO)
        lay = QVBoxLayout(d)
        lay.addWidget(Painel(self, grupo_fixo=grupo))
        b = QPushButton("Fechar")
        b.clicked.connect(d.close)
        lay.addWidget(b)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.destroyed.connect(lambda *_: self.dialogos.remove(d) if d in self.dialogos else None)
        d.show()

    def ativar_corte(self, grupo=None):
        """Ferramenta visual: marque dois pontos na tubulação e o trecho entre eles é suprimido."""
        from .tool_corte import CortarTrechoTool
        if grupo is not None and not host.is_linha(grupo):
            grupo = None
        self.viewport.set_active_tool(CortarTrechoTool(self, grupo))

    def gravar_cortes(self, trabalhos, msg):
        """trabalhos = [(grupo, [linha, ...])]: a 1ª linha fica no grupo; as demais viram grupos novos. Um passo de desfazer."""
        from core.history import InsertGroupCommand
        cmds = []
        for g, pecas in trabalhos:
            cmds.append(host.cmd_rebuild(g, self.partes_linha(pecas[0], g), selecionar=False))
            for l2 in pecas[1:]:
                cmds.append(InsertGroupCommand(host.make_group(self.partes_linha(l2, g), layer=getattr(g, "layer", None))))
        err = host.executar(self.viewport, host.cmd_varios(cmds))
        if err:
            self.erro(err)
            return False
        self.flash(msg, 6000)
        self.atualizar()
        return True

    def abrir_editor_projeto(self, grupo=None):
        """Editor único de linhas, peças, instrumentos, suportes e equipamentos (todos os parâmetros, a qualquer momento)."""
        from .dialogo_editor import DialogoEditor
        d = getattr(self, "editor_projeto", None)
        try:
            vivo = d is not None and d.isVisible()
        except RuntimeError:
            vivo = False
        if not vivo:
            d = DialogoEditor(self, self.janela)
            d.setAttribute(Qt.WA_DeleteOnClose, True)
            self.editor_projeto = d
            self.dialogos.append(d)
            d.destroyed.connect(lambda *_: self.dialogos.remove(d) if d in self.dialogos else None)
        d.show()
        d.raise_()
        d.activateWindow()
        g = grupo or self.selecionada()
        if g is None:
            gs = host.selecionados_eq(self.scene)
            g = gs[0] if len(gs) == 1 else None
        if g is not None:
            d.selecionar_elemento(g)

    def abrir_tabelas(self):
        from .dialogos import DialogoTabelas
        d = DialogoTabelas(self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def abrir_lm(self):
        from .dialogos import DialogoLM
        d = DialogoLM(self, self.janela)
        d.setAttribute(Qt.WA_DeleteOnClose, True)
        self.dialogos.append(d)
        d.show()

    def aplicar_modo(self, modo):
        """Modalidade residencial ou industrial: serviços, materiais, peças, biblioteca e padrão das novas linhas."""
        from . import residencial as RES
        RES.definir(modo)
        self.tpl = M.nova_linha(RES.PADRAO[RES.ATUAL], "L-001")
        for atr in ("paleta", "paleta_i", "paleta_e"):          # as paletas se montam de novo na próxima abertura
            pal = getattr(self, atr)
            if pal is not None:
                try:
                    pal.close()
                    pal.deleteLater()
                except RuntimeError:
                    pass
                setattr(self, atr, None)
        for p in list(self.paineis):
            try:
                p.editor.aplicar_modo()
                p.aba_vis.aplicar_modo()
                p.atualizar(forcar=True)
            except RuntimeError:
                self.paineis.remove(p)

    def usar_servico(self, servico):
        """Padrão das próximas linhas = serviço dado (água fria, quente, esgoto…); o painel mostra o padrão."""
        self.tpl = M.nova_linha(servico, "L-001")
        sel = getattr(self.scene, "selection", None)
        if sel is not None:
            sel.clear()
        self.atualizar()
        for p in list(self.paineis):
            try:
                p.atualizar(forcar=True)
            except RuntimeError:
                pass

    def sincronizar(self):
        for p in list(self.paineis):
            try:
                p.atualizar()
            except RuntimeError:
                self.paineis.remove(p)

    def atualizar(self):
        self.sincronizar()
        try:
            self.viewport.update()
        except Exception:
            pass

    # ---------------------------------------------------------- etiquetas 3D
    def desenhar_fluxo(self, vp, painter):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QPolygonF, QVector3D
        for g, l in self.linhas_cache():
            P = l["pontos"]
            cor = QColor.fromRgbF(*T.SERVICOS.get(l["servico"], T.SERVICOS["GENERICO"])["cor"])
            for i in range(len(P) - 1):
                a, b = P[i], P[i + 1]
                if M.vlen(M.sub(tuple(b), tuple(a))) < 300:
                    continue
                m_ = [(a[k] + b[k]) / 2000.0 for k in range(3)]
                d = M.mul(M.unit(M.sub(tuple(b), tuple(a))), M.sentido(l))
                pa = vp._world_to_pixel(QVector3D(*(m_[k] - d[k] * 0.15 for k in range(3))))
                pb = vp._world_to_pixel(QVector3D(*(m_[k] + d[k] * 0.15 for k in range(3))))
                if pa is None or pb is None:
                    continue
                dx, dy = pb[0] - pa[0], pb[1] - pa[1]
                n = math.hypot(dx, dy)
                if n < 10:
                    continue
                ux, uy = dx / n, dy / n
                cx, cy = (pa[0] + pb[0]) / 2, (pa[1] + pb[1]) / 2
                tri = QPolygonF([QPointF(cx + ux * 9, cy + uy * 9), QPointF(cx - ux * 5 - uy * 6, cy - uy * 5 + ux * 6),
                                 QPointF(cx - ux * 5 + uy * 6, cy - uy * 5 - ux * 6)])
                painter.setPen(QPen(QColor(0, 0, 0, 200), 1))
                painter.setBrush(cor.lighter(125))
                painter.drawPolygon(tri)

    def desenhar_bolhas(self, vp, painter):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QVector3D
        fonte = QFont()
        fonte.setPointSize(7)
        fonte.setBold(True)
        painter.setFont(fonte)
        for g, l in self.linhas_cache():
            P = l["pontos"]
            for it in l["itens"]:
                k = it["tipo"]
                ins = it.get("ins") if k == "INSTR" else (k if k in T.INSTR_LINHA else None)
                if not ins or it["seg"] >= len(P) - 1:
                    continue
                a, b = P[it["seg"]], P[it["seg"] + 1]
                ax = M.unit(M.sub(tuple(b), tuple(a)))
                pt = M.add(tuple(a), M.mul(ax, it["pos"]))
                topo = QVector3D(pt[0] / 1000.0, pt[1] / 1000.0, pt[2] / 1000.0 + 0.62)
                base_ = QVector3D(pt[0] / 1000.0, pt[1] / 1000.0, pt[2] / 1000.0 + 0.30)
                pa, pb = vp._world_to_pixel(topo), vp._world_to_pixel(base_)
                if pa is None:
                    continue
                tag = it.get("tag") or ""
                letras, _s, num = tag.partition("-")
                if not tag:
                    letras, num = T.INSTRUMENTOS[ins]["isa"].split("/")[-1], "?"
                painter.setPen(QPen(QColor(20, 20, 20), 1.2))
                if pb is not None:
                    painter.drawLine(QPointF(pa[0], pa[1]), QPointF(pb[0], pb[1]))
                painter.setBrush(QColor(255, 255, 255, 235))
                painter.drawEllipse(QPointF(pa[0], pa[1]), 16, 16)
                painter.drawLine(QPointF(pa[0] - 16, pa[1]), QPointF(pa[0] + 16, pa[1]))
                painter.drawText(int(pa[0]) - 16, int(pa[1]) - 16, 32, 16, Qt.AlignCenter, letras)
                painter.drawText(int(pa[0]) - 16, int(pa[1]), 32, 16, Qt.AlignCenter, num)

    def desenhar_equip(self, vp, painter):
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QVector3D
        fonte = QFont()
        fonte.setPointSize(9)
        fonte.setBold(True)
        painter.setFont(fonte)
        for g, eq in self.equips_cache():
            topo = QVector3D(eq["x"] / 1000.0, eq["y"] / 1000.0, eq.get("altura", 3000.0) / 1000.0 + 0.5)
            px = vp._world_to_pixel(topo)
            if px is None:
                continue
            from . import equip as E
            txt = "%s  %s" % (eq["tag"], E.EQUIPAMENTOS[eq["tipo"]]["nome"].split(" (")[0])
            w = painter.fontMetrics().horizontalAdvance(txt) + 14
            painter.setPen(QPen(QColor(30, 30, 30), 1))
            painter.setBrush(QColor(255, 244, 225, 235))
            painter.drawRoundedRect(int(px[0] - w / 2), int(px[1]) - 20, w, 22, 5, 5)
            painter.setBrush(QColor(217, 115, 26))
            painter.drawRect(int(px[0] - w / 2), int(px[1]) - 20, 5, 22)
            painter.drawText(int(px[0] - w / 2) + 9, int(px[1]) - 4, txt)
        fonte.setPointSize(7)
        painter.setFont(fonte)
        for g, eq in self.equips_cache():
            for b in eq.get("bocais", []):
                p = QVector3D(*(c / 1000.0 + d * 0.22 for c, d in zip(b["pos"], b["dir"])))
                px = vp._world_to_pixel(p)
                if px is None:
                    continue
                painter.setPen(QPen(QColor(20, 20, 20), 1))
                painter.setBrush(QColor(255, 255, 255, 230))
                painter.drawRoundedRect(int(px[0]) - 11, int(px[1]) - 8, 22, 15, 3, 3)
                painter.drawText(int(px[0]) - 11, int(px[1]) - 8, 22, 15, Qt.AlignCenter, b["nome"])

    def desenhar_tags_pecas(self, vp, painter):
        from PySide6.QtGui import QVector3D
        fonte = QFont()
        fonte.setPointSize(7)
        painter.setFont(fonte)
        vivos = set()
        for g, l in self.linhas_cache():
            vivos.add(id(g))
            c = self._cache_tags.get(id(g))
            if c is None or host.mudou(c[0], g):
                lst = []
                try:
                    for cat, tag, desc, pos, auto in M.tags_da_linha(copy.deepcopy(l)):
                        if pos is not None and tag:
                            lst.append((tuple(x / 1000.0 for x in pos), tag, auto, cat))
                except Exception:
                    lst = []
                c = (host.chave(g), lst)
                self._cache_tags[id(g)] = c
            for pos, tag, auto, cat in c[1]:
                if auto and not self.tags_todas:
                    continue
                if not auto and cat.startswith("Instrumento") or (not auto and cat in
                                                                  [n["nome"] for n in T.INSTRUMENTOS.values()]):
                    continue
                px = vp._world_to_pixel(QVector3D(pos[0], pos[1], pos[2] + (0.18 if auto else 0.42)))
                if px is None:
                    continue
                w = painter.fontMetrics().horizontalAdvance(tag) + 8
                painter.setPen(QPen(QColor(40, 40, 40), 1))
                painter.setBrush(QColor(235, 245, 255, 225) if auto else QColor(255, 250, 205, 235))
                painter.drawRoundedRect(int(px[0] - w / 2), int(px[1]) - 10, w, 14, 3, 3)
                painter.drawText(int(px[0] - w / 2) + 4, int(px[1]), tag)
        for k in list(self._cache_tags):
            if k not in vivos:
                del self._cache_tags[k]

    sim = None                                   # (rede, resultado) enquanto a janela de simulação está aberta

    def desenhar_simulacao(self, vp, painter):
        from PySide6.QtCore import QPointF, QRectF
        from PySide6.QtGui import QPolygonF, QVector3D
        rede, r = self.sim
        fonte = QFont()
        fonte.setPointSize(8)
        fonte.setBold(True)
        painter.setFont(fonte)

        def px(p):
            q = vp._world_to_pixel(QVector3D(p[0] / 1000.0, p[1] / 1000.0, p[2] / 1000.0))
            return None if q is None else QPointF(q[0], q[1])

        def rotulo(p, texto, cor, dy=0):
            q = px(p)
            if q is None:
                return
            caixa = QRectF(painter.fontMetrics().boundingRect(texto)).adjusted(-4, -2, 4, 2)
            caixa.moveCenter(QPointF(q.x(), q.y() + dy))
            painter.setPen(QPen(cor, 1.5))
            painter.setBrush(QColor(20, 22, 28, 225))
            painter.drawRoundedRect(caixa, 4, 4)
            painter.setPen(QColor(255, 255, 255))
            painter.drawText(caixa, Qt.AlignCenter, texto)
        for t, x in zip(rede.trechos, r["trechos"]):
            if t["tipo"] != "tubo" or "pts" not in t:
                continue
            q, v = x["q"], abs(x["v"])
            cor = QColor(150, 150, 150) if v < 0.01 else QColor(60, 140, 255) if v < 1.0 else (
                QColor(40, 190, 90) if v <= 3.0 else QColor(230, 50, 50))
            pts = [px(p) for p in t["pts"]]
            painter.setPen(QPen(cor, 5, Qt.SolidLine, Qt.RoundCap))
            for a, b in zip(pts, pts[1:]):
                if a is not None and b is not None:
                    painter.drawLine(a, b)
            segs = list(zip(t["pts"], t["pts"][1:]))
            a, b = max(segs, key=lambda s: M.vlen(M.sub(tuple(s[1]), tuple(s[0]))))
            meio = M.mul(M.add(tuple(a), tuple(b)), 0.5)
            pa, pb = px(a), px(b)
            if v >= 0.01 and pa is not None and pb is not None:          # seta no sentido real do fluxo
                dx, dy = (pb.x() - pa.x()) * (1 if q > 0 else -1), (pb.y() - pa.y()) * (1 if q > 0 else -1)
                n = math.hypot(dx, dy)
                m = (pa + pb) / 2
                if n > 180:
                    ux, uy = dx / n, dy / n
                    c = QPointF(m.x() + ux * 80, m.y() + uy * 80)         # fora do rótulo de vazão
                    painter.setPen(QPen(QColor(0, 0, 0), 1))
                    painter.setBrush(cor)
                    painter.drawPolygon(QPolygonF([QPointF(c.x() + ux * 11, c.y() + uy * 11),
                                                   QPointF(c.x() - ux * 6 - uy * 8, c.y() - uy * 6 + ux * 8),
                                                   QPointF(c.x() - ux * 6 + uy * 8, c.y() - uy * 6 - ux * 8)]))
            rotulo(meio, "%.1f m³/h · %.1f m/s" % (abs(q), v) if v >= 0.01 else "sem fluxo", cor)
            for p, bar in ((t["pts"][0], x["p1"]), (t["pts"][-1], x["p2"])):
                if bar is not None:
                    rotulo(p, "%.2f bar" % bar, QColor(180, 180, 190), 16)
        bombas = {b["tag"]: b for b in r["bombas"]}
        for p, tipo, tag in rede.marcas:
            if tipo == "bomba" and tag in bombas:
                b = bombas[tag]
                ligada = b["ligada"]
                rotulo(p, "%s %s %.1f m³/h" % (tag, "LIGADA" if ligada else "DESLIGADA", b["q"]),
                       QColor(40, 190, 90) if ligada else QColor(230, 50, 50), -22)
            elif tipo == "valvula":
                ab = rede.entradas["valvulas"].get(tag, 100.0)
                rotulo(p, "%s %s" % (tag, "FECHADA" if ab <= 0 else "%.0f %%" % ab),
                       QColor(230, 50, 50) if ab <= 0 else QColor(183, 119, 61), -22)
        leituras = dict(r["instrumentos"])
        for tag, _isa, _i, _fr, p in rede.instrumentos:
            if tag in leituras:
                rotulo(p, "%s = %s" % (tag, leituras[tag]), QColor(120, 200, 255), -40)

    def desenhar_etiquetas(self, vp, painter):
        try:                                   # renderizações da prancha (QImage) usam outra câmera: não desenhar aqui
            from PySide6.QtGui import QImage
            if isinstance(painter.device(), QImage):
                return
        except Exception:
            pass
        if self.sim is not None:                # durante a simulação o 3D mostra só os resultados
            try:
                self.desenhar_simulacao(vp, painter)
            except Exception:
                log.exception("tubulação: simulação no 3D")
            return
        if self.tags_pecas or self.tags_todas:
            try:
                self.desenhar_tags_pecas(vp, painter)
            except Exception:
                log.exception("tubulação: tags das peças")
        if self.etiquetas:
            try:
                self.desenhar_equip(vp, painter)
            except Exception:
                log.exception("tubulação: equipamentos")
        if self.bolhas:
            try:
                self.desenhar_bolhas(vp, painter)
            except Exception:
                log.exception("tubulação: balões ISA")
        if self.fluxo:
            try:
                self.desenhar_fluxo(vp, painter)
            except Exception:
                log.exception("tubulação: fluxo")
        if not self.etiquetas:
            return
        try:
            fonte = QFont()
            fonte.setPointSize(9)
            fonte.setBold(True)
            painter.setFont(fonte)
            vivos = set()
            for g in host.iter_groups(self.scene):
                if not host.is_linha(g):
                    continue
                ext = g.ext
                vivos.add(id(g))
                c = self._cache_etq.get(id(g))
                if c is None or host.mudou(c[0], g):
                    l = host.dados(g)
                    P = l["pontos"]
                    if len(P) < 2:
                        continue
                    i = max(range(len(P) - 1), key=lambda k: M.vlen(M.sub(tuple(P[k + 1]), tuple(P[k]))))
                    mid = tuple((P[i][k] + P[i + 1][k]) / 2000.0 for k in range(3))
                    d = M.dim(l)
                    sp = T.ESPECS[l["spec"]]
                    txt = "%s  %s" % (l["tag"], _tam(sp, d))
                    c = (host.chave(g), mid, txt, T.SERVICOS.get(l["servico"], T.SERVICOS["GENERICO"])["cor"])
                    self._cache_etq[id(g)] = c
                from PySide6.QtGui import QVector3D
                px = vp._world_to_pixel(QVector3D(*c[1]))
                if px is None:
                    continue
                cor = QColor.fromRgbF(*c[3])
                painter.setPen(QPen(QColor(0, 0, 0, 200), 1))
                painter.setBrush(QColor(255, 255, 255, 215))
                w = painter.fontMetrics().horizontalAdvance(c[2]) + 12
                painter.drawRoundedRect(int(px[0]) - 6, int(px[1]) - 30, w, 20, 4, 4)
                painter.setBrush(cor)
                painter.drawRect(int(px[0]) - 6, int(px[1]) - 30, 5, 20)
                painter.setPen(QPen(QColor(20, 20, 20)))
                painter.drawText(int(px[0]) + 1, int(px[1]) - 15, c[2])
            for k in list(self._cache_etq):
                if k not in vivos:
                    del self._cache_etq[k]
        except Exception:
            log.exception("tubulação: etiquetas")


def _tam(sp, d):
    if sp["familia"] in ("aco", "inox") and d["nps"]:
        return '%s" %s' % (d["nps"], d["serie"])
    return "DE%g %s" % (d["od"], d["serie"])


# ===================================================================== editor da linha
class EditorLinha(QWidget):
    mudou = Signal()

    def __init__(self):
        super().__init__()
        self._bloq = False
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)

        g1 = QGroupBox("① Identificação e serviço (classe de utilização)")
        f1 = QFormLayout(g1)
        self.tag = ed(QLineEdit())
        self.tag.setToolTip("Identificação da linha (ex.: L-001, 6\"-INC-0001)")
        self.cb_serv = _combo([(d["nome"], k) for k, d in T.SERVICOS.items()])
        self.cb_serv.setToolTip("Escolher o serviço carrega material, série, DN e flange típicos e a cor NBR 6493.")
        self.l_cor = QLabel()
        self.l_cor.setFixedHeight(18)
        f1.addRow("Tag:", self.tag)
        f1.addRow("Serviço:", self.cb_serv)
        f1.addRow("Cor (NBR 6493):", self.l_cor)
        lay.addWidget(g1)

        g2 = QGroupBox("② Material e norma")
        f2 = QFormLayout(g2)
        self.cb_spec = _combo([(s["nome"], k) for k, s in T.ESPECS.items()])
        self.l_info = calc()
        self.l_info.setWordWrap(True)
        f2.addRow("Material:", self.cb_spec)
        f2.addRow("Norma / uso:", self.l_info)
        lay.addWidget(g2)

        g3 = QGroupBox("③ Diâmetro e série / schedule")
        f3 = QFormLayout(g3)
        self.cb_dn = _combo([])
        self.cb_serie = _combo([])
        f3.addRow("Diâmetro (DN):", self.cb_dn)
        f3.addRow("Série / schedule:", self.cb_serie)
        lay.addWidget(g3)

        g4 = QGroupBox("④ Conexões e extremidades")
        f4 = QFormLayout(g4)
        self.cb_fl = _combo([(c, c) for c in T.CLASSES_FLANGE])
        self.cb_ini = _combo(EXTR_INICIO)
        self.cb_fim = _combo(EXTR)
        self.cb_raio = _combo(RAIOS)
        self.chk_par = ed(QCheckBox("Desenhar parafusos e porcas nos flanges"))
        self.chk_oco = ed(QCheckBox("Tubo oco (parede com espessura real)"))
        f4.addRow("Classe/PN do flange:", self.cb_fl)
        f4.addRow("Início da linha:", self.cb_ini)
        f4.addRow("Fim da linha:", self.cb_fim)
        f4.addRow("Raio das curvas:", self.cb_raio)
        f4.addRow(self.chk_par)
        f4.addRow(self.chk_oco)
        lay.addWidget(g4)

        g5 = QGroupBox("⑤ Valores da tabela (calculados)")
        f5 = QFormLayout(g5)
        self.c_de, self.c_e, self.c_di = calc(), calc(), calc()
        self.c_kg, self.c_kga, self.c_p = calc(), calc(), calc()
        f5.addRow("Diâmetro externo:", self.c_de)
        f5.addRow("Espessura de parede:", self.c_e)
        f5.addRow("Diâmetro interno:", self.c_di)
        f5.addRow("Massa do tubo vazio:", self.c_kg)
        f5.addRow("Massa com água:", self.c_kga)
        f5.addRow("Pressão (tabela):", self.c_p)
        lay.addWidget(g5)

        g6 = QGroupBox("⑥ Projeto, fluido e fabricação")
        f6 = QFormLayout(g6)
        self.cb_mat = _combo([])
        self.k_p = _spin(0.0, 500.0, 10.0, " bar(g)", 2, 1.0)
        self.k_t = _spin(-200.0, 600.0, 60.0, " °C", 0, 10.0)
        self.k_c = _spin(0.0, 20.0, 1.5, " mm", 2, 0.25)
        self.k_q = _spin(0.0, 1e6, 0.0, " m³/h", 2, 5.0)
        self.k_rho = _spin(1.0, 3000.0, 998.0, " kg/m³", 1, 10.0)
        self.k_mu = _spin(0.001, 1e5, 1.0, " cP", 3, 0.5)
        self.k_is = _spin(0.0, 400.0, 0.0, " mm", 0, 10.0)
        self.k_sp = _spin(0.0, 50000.0, 6000.0, " mm", 0, 500.0)
        self.k_gap = _spin(0.0, 10.0, 2.0, " mm", 1, 0.5)
        self.k_ex = _spin(0.0, 500.0, 0.0, " mm", 0, 10.0)
        for rot, w in (("Material (norma de cálculo):", self.cb_mat), ("Pressão de projeto:", self.k_p),
                       ("Temperatura de projeto:", self.k_t), ("Sobreespessura (corrosão/erosão):", self.k_c),
                       ("Vazão:", self.k_q), ("Massa específica:", self.k_rho), ("Viscosidade:", self.k_mu),
                       ("Isolamento térmico:", self.k_is), ("Comprimento máx. do spool (0 = inteira):", self.k_sp),
                       ("Abertura de raiz:", self.k_gap), ("Sobremetal de campo:", self.k_ex)):
            f6.addRow(rot, w)
        lay.addWidget(g6)
        self.g_eng = g6

        self.cb_serv.currentIndexChanged.connect(self._ao_servico)
        self.cb_spec.currentIndexChanged.connect(self._ao_spec)
        self.cb_dn.currentIndexChanged.connect(self._ao_dn)
        for w in (self.cb_serie, self.cb_fl, self.cb_ini, self.cb_fim, self.cb_raio):
            w.currentIndexChanged.connect(self._ao_qualquer)
        for c in (self.chk_par, self.chk_oco):
            c.toggled.connect(self._ao_qualquer)
        for w in (self.k_p, self.k_t, self.k_c, self.k_q, self.k_rho, self.k_mu, self.k_is, self.k_sp, self.k_gap,
                  self.k_ex):
            w.valueChanged.connect(lambda *_: self.mudou.emit() if not self._bloq else None)
        self.cb_mat.currentIndexChanged.connect(lambda *_: self.mudou.emit() if not self._bloq else None)
        self.tag.textEdited.connect(lambda *_: self.mudou.emit())
        self.aplicar_modo()

    # ---------------------------------------------------------- carregar / ler
    def carregar(self, l):
        M.preencher(l)
        self._bloq = True
        try:
            self.tag.setText(l["tag"])
            _garante(self.cb_serv, l["servico"], T.SERVICOS.get(l["servico"], {}).get("nome"))
            _garante(self.cb_spec, l["spec"], T.ESPECS.get(l["spec"], {}).get("nome"))
            self._enche_dn(l["spec"], l["dn"])
            self._enche_serie(l["spec"], self.cb_dn.currentData(), l["serie"])
            _set_combo(self.cb_fl, l["flange"])
            _set_combo(self.cb_ini, l["inicio"])
            _garante(self.cb_fim, l["fim"], T.TERMINAIS.get(l["fim"]))
            _set_combo(self.cb_raio, float(l.get("raio") or 0.0))
            self.chk_par.setChecked(bool(l.get("parafusos", True)))
            self.chk_oco.setChecked(bool(l.get("oco", True)))
            self._enche_mat(l)
            self.k_p.setValue(l["p_bar"]); self.k_t.setValue(l["t_c"]); self.k_c.setValue(l["corr"])
            self.k_q.setValue(l["vazao"]); self.k_rho.setValue(l["rho"]); self.k_mu.setValue(l["mu"])
            self.k_is.setValue(l["isol_mm"]); self.k_sp.setValue(l["max_spool"]); self.k_gap.setValue(l["gap"])
            self.k_ex.setValue(l["extra_campo"])
        finally:
            self._bloq = False
        self._recalcula()

    def aplicar_modo(self):
        """Só os serviços, materiais e pontas da modalidade escolhida (residencial ou industrial)."""
        from . import residencial as RES
        terminais = [(n, k) for k, n in T.TERMINAIS.items()] if RES.residencial() else []
        self._bloq = True
        try:
            for cb, itens in ((self.cb_serv, [(T.SERVICOS[k]["nome"], k) for k in RES.servicos()]),
                              (self.cb_spec, [(T.ESPECS[k]["nome"], k) for k in RES.especs()]),
                              (self.cb_fim, EXTR + terminais)):
                atual = cb.currentData()
                cb.clear()
                for txt, dado in itens:
                    cb.addItem(txt, dado)
                _set_combo(cb, atual)
        finally:
            self._bloq = False
        self.g_eng.setVisible(not RES.residencial())          # B31.3, spools e isolamento: só no industrial

    def ler(self, base):
        l = copy.deepcopy(base)
        l.update(tag=self.tag.text().strip() or base["tag"], servico=self.cb_serv.currentData(),
                 spec=self.cb_spec.currentData(), dn=self.cb_dn.currentData(), serie=self.cb_serie.currentData(),
                 flange=self.cb_fl.currentData(), inicio=self.cb_ini.currentData(), fim=self.cb_fim.currentData(),
                 raio=float(self.cb_raio.currentData() or 0.0), parafusos=self.chk_par.isChecked(),
                 oco=self.chk_oco.isChecked(), p_bar=self.k_p.value(), t_c=self.k_t.value(), corr=self.k_c.value(),
                 vazao=self.k_q.value(), rho=self.k_rho.value(), mu=self.k_mu.value(), isol_mm=self.k_is.value(),
                 max_spool=self.k_sp.value(), gap=self.k_gap.value(), extra_campo=self.k_ex.value())
        mk = self.cb_mat.currentData()
        if mk:
            l["mat_key"] = mk
        return l

    def _enche_mat(self, l):
        from . import engenharia as E
        self.cb_mat.clear()
        alvo = {"aco": "fer", "inox": "aus"}.get(M._fam(l))
        if alvo:
            for k, m in E.MATERIAIS.items():
                if m["fam"] == alvo:
                    self.cb_mat.addItem(m["nome"], k)
            _set_combo(self.cb_mat, M.mat_eng(l))
            self.cb_mat.setEnabled(True)
        else:
            self.cb_mat.addItem("Material sem cálculo B31.3 (hidráulica e pesos)", None)
            self.cb_mat.setEnabled(False)

    # ---------------------------------------------------------- listas dependentes
    def _enche_dn(self, spec, dn):
        self.cb_dn.blockSignals(True)
        self.cb_dn.clear()
        for r in T.ESPECS[spec]["rows"]:
            self.cb_dn.addItem(T.rotulo_dn(spec, r), r["id"])
        _set_combo(self.cb_dn, dn)
        self.cb_dn.blockSignals(False)

    def _enche_serie(self, spec, dn, serie):
        self.cb_serie.blockSignals(True)
        self.cb_serie.clear()
        pn = T.ESPECS[spec]["pn"]
        for s in T.series_da_linha(spec, dn):
            txt = s if s not in pn else "%s  (PN %g)" % (s, pn[s])
            self.cb_serie.addItem("%s — %.2f mm" % (txt, T.espessura(spec, dn, s)), s)
        if self.cb_serie.findData(serie) < 0:
            serie = T.ESPECS[spec]["serie_pad"]
        _set_combo(self.cb_serie, serie)
        self.cb_serie.blockSignals(False)

    def _ao_servico(self):
        if self._bloq:
            return
        sv = T.SERVICOS[self.cb_serv.currentData()]
        self._bloq = True
        _set_combo(self.cb_spec, sv["spec"])
        self._enche_dn(sv["spec"], sv["dn"])
        self._enche_serie(sv["spec"], self.cb_dn.currentData(), sv["serie"])
        self._enche_mat(dict(spec=sv["spec"], mat_key=""))
        if sv.get("flange"):
            _set_combo(self.cb_fl, sv["flange"])
        self._bloq = False
        self._recalcula()
        self.mudou.emit()

    def _ao_spec(self):
        if self._bloq:
            return
        sp = self.cb_spec.currentData()
        row = self.cb_dn.currentData()
        self._bloq = True
        self._enche_dn(sp, row if any(r["id"] == row for r in T.ESPECS[sp]["rows"]) else T.ESPECS[sp]["rows"][0]["id"])
        self._enche_serie(sp, self.cb_dn.currentData(), self.cb_serie.currentData())
        self._enche_mat(dict(spec=sp, mat_key=self.cb_mat.currentData() or ""))
        self._bloq = False
        self._recalcula()
        self.mudou.emit()

    def _ao_dn(self):
        if self._bloq:
            return
        self._bloq = True
        self._enche_serie(self.cb_spec.currentData(), self.cb_dn.currentData(), self.cb_serie.currentData())
        self._bloq = False
        self._recalcula()
        self.mudou.emit()

    def _ao_qualquer(self):
        if self._bloq:
            return
        self._recalcula()
        self.mudou.emit()

    # ---------------------------------------------------------- cálculos
    def _recalcula(self):
        sv = T.SERVICOS[self.cb_serv.currentData()]
        c = QColor.fromRgbF(*sv["cor"])
        self.l_cor.setText("  %s  " % sv.get("nbr", ""))
        luz = c.lightness() > 150
        self.l_cor.setStyleSheet("background:%s; color:%s; border-radius:3px; font-weight:bold;" %
                                 (c.name(), "#111" if luz else "#fff"))
        spec, dn, serie = self.cb_spec.currentData(), self.cb_dn.currentData(), self.cb_serie.currentData()
        if not spec or dn is None or serie is None:
            return
        s = T.ESPECS[spec]
        r = T.linha(spec, dn)
        e = T.espessura(spec, dn, serie)
        di = r["de"] - 2 * e
        kg = T.kg_por_m(spec, dn, serie)
        agua = math.pi / 4 * di * di * 1e-6 * 1000.0
        self.l_info.setText("%s\nMaterial: %s · Ligação: %s\nUso: %s" % (s["norma"], s["material"], s["ligacao"],
                                                                       s["uso"]))
        self.c_de.setText("%.1f mm" % r["de"])
        self.c_e.setText("%.2f mm" % e)
        self.c_di.setText("%.1f mm" % di)
        self.c_kg.setText("%.2f kg/m" % kg)
        self.c_kga.setText("%.2f kg/m" % (kg + agua))
        pn = T.pressao_serie(spec, serie)
        fl = self.cb_fl.currentData()
        if pn:
            self.c_p.setText("PN %g bar (a 20 °C)" % pn)
        elif s["flange"]:
            self.c_p.setText("%s: %g bar a 38 °C" % (fl, T.PRESSAO_CLASSE.get(fl, 0)))
        else:
            self.c_p.setText("conforme norma / fabricante")
        self.cb_fl.setEnabled(bool(s["flange"]))
        self.cb_ini.setEnabled(bool(s["flange"]))
        fim_flange = self.cb_fim.findData("FLANGE")
        it = self.cb_fim.model().item(fim_flange)
        if it is not None:
            it.setEnabled(bool(s["flange"]))
        self.chk_par.setEnabled(bool(s["flange"]))
        if not s["flange"]:
            if self.cb_ini.currentData() == "FLANGE":
                _set_combo(self.cb_ini, "LIVRE")
            if self.cb_fim.currentData() == "FLANGE":
                _set_combo(self.cb_fim, "LIVRE")


# ===================================================================== painel
class Painel(QWidget):
    """Painel lateral (ou conteúdo do diálogo de edição)."""

    def __init__(self, sessao, grupo_fixo=None):
        super().__init__()
        self.s = sessao
        self.fixo = grupo_fixo
        self.grupo = None
        self._chave = None
        self.setStyleSheet(ESTILO)
        self.s.paineis.append(self)
        self.destroyed.connect(lambda *_: self.s.paineis.remove(self) if self in self.s.paineis else None)
        raiz = QVBoxLayout(self)
        raiz.setContentsMargins(6, 6, 6, 6)
        self.banner = banner("")
        raiz.addWidget(self.banner)
        raiz.addWidget(legenda())

        barra = QGridLayout()
        for k, (txt, fn) in enumerate((("✎ Traçar no desenho", self.s.ativar_tracado),
                                       ("▤ Lista de materiais", self.s.abrir_lm),
                                       ("▦ Tabelas", self.s.abrir_tabelas))):
            b = QPushButton(txt)
            b.clicked.connect(_diferido(fn))
            if k == 0:
                b.setProperty("acao", "primaria")
            barra.addWidget(b, 0, k)
        bi = QPushButton("➕ INSERIR PEÇA…")
        bi.setProperty("acao", "primaria")
        bi.setToolTip("Abre a paleta de peças e insere na tubulação, alinhada ao eixo do tubo")
        bi.clicked.connect(_diferido(self.s.abrir_paleta))
        barra.addWidget(bi, 1, 0, 1, 2)
        bv = QPushButton("◧ Biblioteca")
        bv.clicked.connect(lambda: self.abas.setCurrentWidget(self.w_vis))
        barra.addWidget(bv, 1, 2)
        bc = QPushButton("✔ Verificar o desenho")
        bc.setToolTip("Interferências, vãos sem suporte, válvulas mal orientadas, trechos curtos…")
        bc.clicked.connect(_diferido(self.s.abrir_verificacao))
        bn = QPushButton("📡 INSERIR INSTRUMENTO…")
        bn.setProperty("acao", "primaria")
        bn.setToolTip("Abre a paleta de instrumentos de medição (vazão, pressão, temperatura, análise)")
        bn.clicked.connect(_diferido(self.s.abrir_paleta_instr))
        barra.addWidget(bn, 2, 0, 1, 2)
        bl = QPushButton("📋 Instrumentos")
        bl.setToolTip("Índice de instrumentos do desenho e catálogo de referência")
        bl.clicked.connect(_diferido(self.s.abrir_instrumentos))
        barra.addWidget(bl, 2, 2)
        be = QPushButton("🏭 INSERIR EQUIPAMENTO…")
        be.setProperty("acao", "primaria")
        be.setToolTip("Vasos de pressão, tanques, bombas, compressores, trocadores e caldeira, com bocais flangeados")
        be.clicked.connect(_diferido(self.s.abrir_paleta_equip))
        barra.addWidget(be, 3, 0, 1, 2)
        bed = QPushButton("✎ EDITOR DO PROJETO (linhas, equipamentos, instrumentos)…")
        bed.setProperty("acao", "primaria")
        bed.setToolTip("Edita todos os parâmetros de qualquer linha, peça, instrumento, suporte ou equipamento, mesmo "
                       "depois de lançados")
        bed.clicked.connect(_diferido(self.s.abrir_editor_projeto))
        barra.addWidget(bed, 8, 0, 1, 3)
        bq = QPushButton("📋 Equipamentos")
        bq.setToolTip("Lista de equipamentos, bocais e catálogo")
        bq.clicked.connect(_diferido(self.s.abrir_equipamentos))
        barra.addWidget(bq, 3, 2)
        barra.addWidget(bc, 4, 0, 1, 2)
        vistas = QHBoxLayout()
        for txt, nome in (("Iso", "iso"), ("Planta", "planta"), ("Frente", "frente"), ("Lado", "lado")):
            bb = QPushButton(txt)
            bb.setToolTip("Vista %s (projeção paralela, enquadrando as tubulações)" % txt.lower())
            bb.clicked.connect(lambda _c=False, n=nome: self.s.vista(n))
            vistas.addWidget(bb)
        barra.addLayout(vistas, 4, 2)
        bt = QPushButton("🏷 LISTA DE TAGS")
        bt.setToolTip("Todas as tags do projeto: linhas, peças, instrumentos, suportes, equipamentos e bocais")
        bt.clicked.connect(_diferido(self.s.abrir_tags))
        barra.addWidget(bt, 5, 0, 1, 2)
        bt2 = QPushButton("Completar tags")
        bt2.setToolTip("Cria as tags que faltam e corrige as repetidas em todo o desenho")
        bt2.clicked.connect(_diferido(self.s.completar_tags))
        barra.addWidget(bt2, 5, 2)
        bp = QPushButton("🖨 PRANCHAS (FORMATOS, VISTAS E CARIMBO)…")
        bp.setProperty("acao", "primaria")
        bp.setToolTip("Gera pranchas A0–A5/ANSI/personalizado com várias vistas em janelas virtuais e carimbo "
                      "editável ou importado de DXF/DWG")
        bp.clicked.connect(_diferido(self.s.abrir_pranchas))
        barra.addWidget(bp, 6, 0, 1, 3)
        bfx = QPushButton("🗺 FLUXOGRAMA ESQUEMÁTICO DO PROJETO…")
        bfx.setProperty("acao", "primaria")
        bfx.setToolTip("Gera o fluxograma (equipamentos, linhas, válvulas e instrumentos) em uma prancha ou DXF")
        bfx.clicked.connect(_diferido(self.s.abrir_fluxograma))
        barra.addWidget(bfx, 7, 0, 1, 3)
        bcat = QPushButton("📚 CATÁLOGO VISUAL (ESPECIFICAÇÃO E P-POINTS)…")
        bcat.setProperty("acao", "primaria")
        bcat.setToolTip("Catálogo classificado por tipo, com vista 3D, pontos de ligação, normas e medidas")
        bcat.clicked.connect(_diferido(self.s.abrir_catalogo))
        barra.addWidget(bcat, 8, 0, 1, 3)
        biso = QPushButton("📐 ISOMÉTRICO (LINHA SELECIONADA OU TODAS)")
        biso.setProperty("acao", "primaria")
        biso.setToolTip("Uma folha A3 por linha: cotas, coordenadas, soldas, materiais, cortes e carimbo")
        biso.clicked.connect(_diferido(self.s.isometricos))
        barra.addWidget(biso, 9, 0, 1, 3)
        bsim = QPushButton("💧 SIMULAÇÃO HIDRÁULICA DA REDE…")
        bsim.setProperty("acao", "primaria")
        bsim.setToolTip("Vazões, pressões e bombas em regime permanente; abra e feche válvulas")
        bsim.clicked.connect(_diferido(self.s.abrir_simulacao))
        barra.addWidget(bsim, 10, 0, 1, 3)
        blis = QPushButton("📋 LISTAS DE PROJETO, PESOS E CENTRO DE GRAVIDADE…")
        blis.setProperty("acao", "primaria")
        blis.setToolTip("Linhas, válvulas, soldas, suportes, bocais e spools, com exportação para Excel")
        blis.clicked.connect(_diferido(self.s.abrir_listas))
        barra.addWidget(blis, 11, 0, 1, 3)
        k_auto = QCheckBox("Nivelar equipamentos e adaptar ligações AUTOMATICAMENTE")
        k_auto.setChecked(True)
        k_auto.toggled.connect(self.s.ligar_automatico)
        barra.addWidget(k_auto, 13, 0, 1, 3)
        bad = QPushButton("🔩 NIVELAR E ADAPTAR O DESENHO TODO")
        bad.setProperty("acao", "primaria")
        bad.setToolTip("Ajusta a altura dos equipamentos (ou cria desvios em Z) e insere reduções, flanges e juntas")
        bad.clicked.connect(_diferido(self.s.adaptar_tudo))
        barra.addWidget(bad, 12, 0, 1, 3)
        raiz.addLayout(barra)
        # TubulacaoBIM: estes comandos estão na faixa; no painel fica só a caixa do automático
        for botao in self.findChildren(QPushButton):
            botao.hide()

        self.abas = QTabWidget()
        raiz.addWidget(self.abas, 1)

        # --- aba dados
        self.editor = EditorLinha()
        self.editor.mudou.connect(self._ao_mudar_editor)
        sc = QScrollArea()
        sc.setWidgetResizable(True)
        sc.setWidget(self.editor)
        w = QWidget()
        v = QVBoxLayout(w)
        v.setContentsMargins(0, 0, 0, 0)
        v.addWidget(sc, 1)
        self.b_aplicar = QPushButton("")
        self.b_aplicar.setProperty("acao", "primaria")
        self.b_aplicar.clicked.connect(self._aplicar_dados)
        v.addWidget(self.b_aplicar)
        self.b_inverter = QPushButton("")
        self.b_inverter.setToolTip("Troca o sentido do fluxo desta linha; o desenho e as conexões não mudam")
        self.b_inverter.clicked.connect(self._inverter_fluxo)
        v.addWidget(self.b_inverter)
        self.abas.addTab(w, "Dados")

        # --- aba traçado 3 eixos
        from .visual import AbaVisual
        self.aba_vis = AbaVisual(self)
        sv = QScrollArea()
        sv.setWidgetResizable(True)
        sv.setWidget(self.aba_vis)
        self.w_vis = sv
        self.abas.addTab(sv, "◧ Visual")
        self.w_eixos = self._aba_tracado()
        self.abas.addTab(self.w_eixos, "Eixos X Y Z")
        self.t_pts = None
        self.w_pts = self._aba_pontos()
        self.abas.addTab(self.w_pts, "Pontos")
        self.w_comp = self._aba_comp()
        self.abas.addTab(self.w_comp, "Itens")
        from .aba_spool import AbaSpools
        self.w_spool = AbaSpools(self)
        self.abas.addTab(self.w_spool, "📏 Spools")
        self.abas.currentChanged.connect(self._ao_aba)
        self.l_aviso = QLabel("")
        self.l_aviso.setWordWrap(True)
        raiz.addWidget(self.l_aviso)
        self.atualizar(forcar=True)

    # ---------------------------------------------------------- abas
    def _aba_tracado(self):
        w = QWidget()
        v = QVBoxLayout(w)
        info = QLabel("Acrescente trechos exatos pelos três eixos. Com uma linha selecionada, o trecho é "
                      "acrescentado ao FIM dela; sem seleção, nasce uma nova linha no ponto inicial abaixo.")
        info.setWordWrap(True)
        v.addWidget(info)
        g = QGroupBox("Comprimento do trecho")
        f = QFormLayout(g)
        self.sp_len = _spin(1.0, 1e7, 1000.0)
        f.addRow("Comprimento:", self.sp_len)
        v.addWidget(g)
        g2 = QGroupBox("Direção")
        gr = QGridLayout(g2)
        for r, (eixo, vet) in enumerate((("X", (1, 0, 0)), ("Y", (0, 1, 0)), ("Z", (0, 0, 1)))):
            for c, sg in enumerate((1, -1)):
                b = QPushButton("%s%s" % ("+" if sg > 0 else "−", eixo))
                b.setProperty("eixo", eixo)
                b.setMinimumHeight(34)
                b.clicked.connect(lambda _c=False, vv=vet, ss=sg: self._trecho(tuple(x * ss for x in vv)))
                gr.addWidget(b, r, c)
        v.addWidget(g2)
        self.g_ini = QGroupBox("Ponto inicial da nova linha (mm)")
        fi = QFormLayout(self.g_ini)
        self.sp_ini = [_spin(-1e8, 1e8, 0.0) for _ in range(3)]
        for nome, sp in zip("XYZ", self.sp_ini):
            fi.addRow(nome + ":", sp)
        v.addWidget(self.g_ini)
        b = QPushButton("⌫ Remover o último trecho")
        b.clicked.connect(self._remover_ultimo)
        v.addWidget(b)
        dica = QLabel("No desenho: clique os pontos; ← → ↑ travam os eixos Y X Z; digite o comprimento e "
                      "Enter; duplo-clique ou Esc termina. Começar sobre outra linha cria um ramal com tê.")
        dica.setWordWrap(True)
        v.addWidget(dica)
        self.chk_fluxo = QCheckBox("Mostrar setas do sentido do fluxo")
        self.chk_fluxo.setChecked(self.s.fluxo)
        self.chk_fluxo.toggled.connect(self._fluxo)
        v.addWidget(self.chk_fluxo)
        self.chk_tp = QCheckBox("Mostrar tags das peças (válvulas, reduções, suportes, tês…)")
        self.chk_tp.setChecked(self.s.tags_pecas)
        self.chk_tp.toggled.connect(lambda on: (setattr(self.s, "tags_pecas", on), self.s.viewport.update()))
        v.addWidget(self.chk_tp)
        self.chk_tt = QCheckBox("Mostrar tags de TODOS os componentes (curvas, flanges, tubos, juntas…)")
        self.chk_tt.setChecked(self.s.tags_todas)
        self.chk_tt.toggled.connect(lambda on: (setattr(self.s, "tags_todas", on), self.s.viewport.update()))
        v.addWidget(self.chk_tt)
        self.chk_bol = QCheckBox("Mostrar balões ISA dos instrumentos")
        self.chk_bol.setChecked(self.s.bolhas)
        self.chk_bol.toggled.connect(self._bolhas)
        v.addWidget(self.chk_bol)
        self.chk_etq = QCheckBox("Mostrar etiquetas (tag e diâmetro) no desenho")
        self.chk_etq.setChecked(self.s.etiquetas)
        self.chk_etq.toggled.connect(self._etq)
        v.addWidget(self.chk_etq)
        v.addStretch(1)
        return w

    def _aba_pontos(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.l_pts = QLabel("Coordenadas absolutas dos vértices (mm). As células caramelo são editáveis.")
        self.l_pts.setWordWrap(True)
        v.addWidget(self.l_pts)
        self.t_pts = QTableWidget(0, 5)
        self.t_pts.setHorizontalHeaderLabels(["Ponto", "X (mm)", "Y (mm)", "Z (mm)", "Trecho (mm)"])
        self.t_pts.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch)
        self.t_pts.verticalHeader().setVisible(False)
        v.addWidget(self.t_pts, 1)
        h = QHBoxLayout()
        b1 = QPushButton("＋ Ponto")
        b1.clicked.connect(self._pt_mais)
        b2 = QPushButton("− Ponto")
        b2.clicked.connect(self._pt_menos)
        h.addWidget(b1)
        h.addWidget(b2)
        v.addLayout(h)
        self.b_pts = QPushButton("APLICAR PONTOS")
        self.b_pts.setProperty("acao", "primaria")
        self.b_pts.clicked.connect(self._aplicar_pontos)
        v.addWidget(self.b_pts)
        return w

    def _aba_comp(self):
        w = QWidget()
        v = QVBoxLayout(w)
        self.l_comp = QLabel("Peças e suportes ficam sobre um trecho, a uma distância (mm) do início dele, medida até "
                             "o CENTRO. Giro = orientação do volante/atuador/derivação em torno do eixo do tubo.")
        self.l_comp.setWordWrap(True)
        v.addWidget(self.l_comp)
        self.t_comp = QTableWidget(0, 9)
        self.t_comp.setHorizontalHeaderLabels(["Peça", "Trecho", "Posição (mm)", "Extremid.", "Reduz p/", "Tag", "Giro",
                                               "Alt. (mm)", "📍"])
        self.t_comp.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.t_comp.verticalHeader().setVisible(False)
        v.addWidget(self.t_comp, 1)
        h = QHBoxLayout()
        b0 = QPushButton("➕ Inserir peça…")
        b0.clicked.connect(_diferido(self.s.abrir_paleta))
        b1 = QPushButton("＋ Linha")
        b1.clicked.connect(lambda: self._comp_linha(None))
        b2 = QPushButton("− Remover")
        b2.clicked.connect(self._comp_menos)
        for x in (b0, b1, b2):
            h.addWidget(x)
        v.addLayout(h)
        b3 = QPushButton("⛯ Auto-suportes (espaçamento máximo por trecho)")
        b3.clicked.connect(lambda: self.s.auto_suportes(self.grupo))
        v.addWidget(b3)
        self.b_comp = QPushButton("APLICAR ITENS")
        self.b_comp.setProperty("acao", "primaria")
        self.b_comp.clicked.connect(self._aplicar_comp)
        v.addWidget(self.b_comp)
        return w

    # ---------------------------------------------------------- sincronização
    def _grupo_atual(self):
        if self.fixo is not None:
            return self.fixo if host.is_linha(self.fixo) else None
        return self.s.selecionada()

    def atualizar(self, forcar=False):
        g = self._grupo_atual()
        chave = (id(g), id(g.ext), host.assinatura(g)) if g is not None else None
        if not forcar and chave == self._chave:
            return
        self._chave = chave
        self.grupo = g
        if g is not None:
            l = host.dados(g)
            self.editor.carregar(l)
            self._modo_edicao(l)
            self._carrega_pontos(l)
            self._carrega_comp(l)
            self.w_spool.carregar(l)
        else:
            self.editor.carregar(copy.deepcopy(self.s.tpl))
            self._modo_nova()
            self._carrega_pontos(None)
            self._carrega_comp(None)
            self.w_spool.carregar(None)
        if self.abas.currentWidget() is self.w_vis:
            self.aba_vis.refresh()

    def _ao_aba(self, i):
        if self.abas.widget(i) is self.w_vis:
            self.aba_vis.refresh()

    def _modo_edicao(self, l):
        sv = T.SERVICOS.get(l["servico"], T.SERVICOS["GENERICO"])
        self.banner.setText("✎  EDITANDO a linha  %s  —  %s.\nAlterne as abas e use o botão caramelo para aplicar."
                            % (l["tag"], sv["nome"]))
        self.banner.setProperty("modo", "edicao")
        self.b_aplicar.setText("APLICAR ALTERAÇÕES À LINHA %s" % l["tag"])
        self.b_inverter.setText("⇄ INVERTER O FLUXO (hoje: %s)" % ("do fim para o P1" if l.get("fluxo_inv")
                                                                  else "do P1 para o fim"))
        self.b_inverter.setVisible(True)
        self.g_ini.setVisible(False)
        for w in (self.w_pts, self.w_comp, self.w_spool):
            self.abas.setTabEnabled(self.abas.indexOf(w), True)
        self._repolish()

    def _modo_nova(self):
        self.banner.setText("＋  NOVA LINHA — nada selecionado.\nO que você escolher aqui vale para as próximas linhas "
                            "traçadas. Selecione uma linha no desenho para editá-la.")
        self.banner.setProperty("modo", "nova")
        self.b_aplicar.setText("✎ TRAÇAR NOVA LINHA NO DESENHO")
        self.b_inverter.setVisible(False)
        self.g_ini.setVisible(True)
        for w in (self.w_pts, self.w_comp, self.w_spool):
            self.abas.setTabEnabled(self.abas.indexOf(w), False)
        self._repolish()

    def _repolish(self):
        self.banner.style().unpolish(self.banner)
        self.banner.style().polish(self.banner)

    # ---------------------------------------------------------- dados
    def _ao_mudar_editor(self):
        if self.grupo is None:
            self.s.tpl = self.editor.ler(self.s.tpl)
        if self.abas.currentWidget() is self.w_vis:
            self.aba_vis.refresh()

    def _aplicar_dados(self):
        if self.grupo is None:
            self.s.tpl = self.editor.ler(self.s.tpl)
            self.s.ativar_tracado()
            return
        l = self.editor.ler(host.dados(self.grupo))
        self._pos_aplicar(self.s.aplicar(self.grupo, l))

    def _pos_aplicar(self, ok):
        self.l_aviso.setText("✔ Aplicado." if ok else "")
        QTimer.singleShot(2500, lambda: self.l_aviso.setText(""))

    def _inverter_fluxo(self):
        if self.grupo is not None:
            self._pos_aplicar(self.s.inverter_fluxo(self.grupo, self.editor.ler(host.dados(self.grupo))))

    # ---------------------------------------------------------- eixos
    def _trecho(self, vet):
        L = self.sp_len.value()
        vec = tuple(c * L for c in vet)
        if self.grupo is not None:
            self.s.adicionar_trecho(self.grupo, vec)
        else:
            self.s.tpl = self.editor.ler(self.s.tpl)
            p0 = [sp.value() for sp in self.sp_ini]
            g = self.s.criar_linha([p0, [p0[i] + vec[i] for i in range(3)]])
            if g is not None:
                self.abas.setCurrentWidget(self.w_eixos)

    def _remover_ultimo(self):
        if self.grupo is not None:
            self.s.remover_ultimo(self.grupo)

    def _bolhas(self, on):
        self.s.bolhas = on
        self.s.viewport.update()

    def _fluxo(self, on):
        self.s.fluxo = on
        self.s.viewport.update()

    def _etq(self, on):
        self.s.etiquetas = on
        self.s.viewport.update()

    # ---------------------------------------------------------- pontos
    def _carrega_pontos(self, l):
        t = self.t_pts
        t.blockSignals(True)
        t.setRowCount(0)
        if l is not None:
            P = l["pontos"]
            for i, p in enumerate(P):
                self._pt_linha(i, p, M.vlen(M.sub(tuple(p), tuple(P[i - 1]))) if i else 0.0)
        t.blockSignals(False)

    def _pt_linha(self, i, p, comp):
        t = self.t_pts
        t.insertRow(i)
        it = QTableWidgetItem("P%d" % (i + 1))
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
        t.setItem(i, 0, it)
        for k in range(3):
            c = QTableWidgetItem("%.1f" % p[k])
            c.setBackground(QColor(183, 119, 61, 70))
            t.setItem(i, 1 + k, c)
        c = QTableWidgetItem("—" if i == 0 else "%.1f" % comp)
        c.setFlags(c.flags() & ~Qt.ItemIsEditable)
        t.setItem(i, 4, c)

    def _pt_mais(self):
        n = self.t_pts.rowCount()
        if n == 0:
            return
        p = [float(self.t_pts.item(n - 1, 1 + k).text().replace(",", ".")) for k in range(3)]
        p[0] += 1000.0
        self._pt_linha(n, p, 1000.0)

    def _pt_menos(self):
        n = self.t_pts.rowCount()
        if n > 2:
            self.t_pts.removeRow(n - 1)

    def _aplicar_pontos(self):
        if self.grupo is None:
            return
        try:
            P = [[float(self.t_pts.item(i, 1 + k).text().replace(",", ".")) for k in range(3)]
                 for i in range(self.t_pts.rowCount())]
        except (ValueError, AttributeError):
            self.s.erro("Há uma coordenada que não é número. Corrija as células caramelo.")
            return
        l = host.dados(self.grupo)
        n = len(P) - 1
        l["pontos"] = P
        l["itens"] = [i for i in l["itens"] if i["seg"] < n]
        l["ramais"] = [r for r in l["ramais"] if r["seg"] < n]
        self._pos_aplicar(self.s.aplicar(self.grupo, l))

    # ---------------------------------------------------------- componentes
    def _carrega_comp(self, l):
        self.t_comp.setRowCount(0)
        self._orig = []
        if l is None:
            return
        for it in l["itens"]:
            self._comp_linha(it, l)

    def _tipos_itens(self):
        t = [(n, k) for k, n in T.VALVULAS.items()] + [("Junta flangeada", "JOINT"), ("Redução", "REDUCER")]
        t += [("Suporte — " + n, "SUP_" + k) for k, n in T.SUPORTES.items()]
        return t + [("Instrumento — " + T.INSTRUMENTOS[k]["nome"], "INS_" + k) for k in T.INSTR_TOMADA]

    def _comp_linha(self, it, l=None):
        if self.grupo is None:
            return
        l = l or host.dados(self.grupo)
        t = self.t_comp
        i = t.rowCount()
        t.insertRow(i)
        if it is None:
            it = dict(tipo="GATE", seg=0, pos=M.vlen(M.sub(tuple(l["pontos"][1]), tuple(l["pontos"][0]))) / 2,
                      fim="FL" if T.ESPECS[l["spec"]]["flange"] else "BW")
        self._orig.append(copy.deepcopy(it))
        cb = _combo(self._tipos_itens())
        _set_combo(cb, ("SUP_" + it.get("sup", "SHOE")) if it["tipo"] == "SUPPORT" else
                   ("INS_" + it.get("ins", "PI")) if it["tipo"] == "INSTR" else it["tipo"])
        t.setCellWidget(i, 0, cb)
        sp = QSpinBox()
        sp.setRange(1, max(1, len(l["pontos"]) - 1))
        sp.setValue(it["seg"] + 1)
        t.setCellWidget(i, 1, ed(sp))
        t.setCellWidget(i, 2, _spin(0.0, 1e8, float(it["pos"]), suf=" mm", dec=1, passo=50.0))
        cf = _combo([("Flangeada", "FL"), ("Solda / simples", "BW")])
        _set_combo(cf, it.get("fim", "FL"))
        t.setCellWidget(i, 3, cf)
        cr = _combo([(T.rotulo_dn(l["spec"], r), r["id"]) for r in T.ESPECS[l["spec"]]["rows"]])
        _set_combo(cr, it.get("para", l["dn"]))
        t.setCellWidget(i, 4, cr)
        t.setCellWidget(i, 5, ed(QLineEdit(it.get("tag", ""))))
        cg = _spin(0.0, 359.0, float(it.get("giro", 0.0) or 0.0) % 360.0, suf=" °", dec=0, passo=15.0)
        cg.setWrapping(True)
        cg.setToolTip("Ângulo de rotação em torno do tubo (0° = para cima)")
        t.setCellWidget(i, 6, cg)
        t.setCellWidget(i, 7, _spin(40.0, 1e5, float(it.get("alt", 300.0)), suf=" mm", dec=0, passo=50.0))
        b = QPushButton("📍")
        b.setToolTip("Escolher a posição clicando sobre a tubulação no desenho")
        b.clicked.connect(lambda _c=False, row=i: self._pick(row))
        t.setCellWidget(i, 8, b)
        t.resizeRowsToContents()

    def _pick(self, row):
        if self.grupo is None:
            return

        def volta(seg, pos):
            if row < self.t_comp.rowCount():
                self.t_comp.cellWidget(row, 1).setValue(seg + 1)
                self.t_comp.cellWidget(row, 2).setValue(pos)
            self.s.viewport.set_active_tool(None)
        self.s.escolher_pos(self.grupo, volta)

    def _comp_menos(self):
        r = self.t_comp.currentRow()
        if r < 0:
            r = self.t_comp.rowCount() - 1
        if r >= 0:
            self.t_comp.removeRow(r)
            if r < len(self._orig):
                del self._orig[r]

    def _aplicar_comp(self):
        if self.grupo is None:
            return
        l = host.dados(self.grupo)
        itens = []
        for i in range(self.t_comp.rowCount()):
            w = self.t_comp.cellWidget
            cid = w(i, 0).currentData()
            orig = copy.deepcopy(self._orig[i]) if i < len(self._orig) else {}
            seg, pos = w(i, 1).value() - 1, w(i, 2).value()
            giro = float(w(i, 6).value())
            if cid.startswith("SUP_"):
                it = dict(tipo="SUPPORT", sup=cid[4:], seg=seg, pos=pos, giro=giro, alt=w(i, 7).value(),
                          tag=w(i, 5).text().strip())
            elif cid.startswith("INS_"):
                it = dict(tipo="INSTR", ins=cid[4:], seg=seg, pos=pos, giro=giro, tag=w(i, 5).text().strip())
            else:
                orig.pop("sup", None)
                it = dict(orig, tipo=cid, seg=seg, pos=pos, fim=w(i, 3).currentData(), giro=giro,
                          tag=w(i, 5).text().strip())
                if cid == "REDUCER":
                    it["para"] = w(i, 4).currentData()
            itens.append(it)
        l["itens"] = itens
        self._pos_aplicar(self.s.aplicar(self.grupo, l))


# ===================================================================== instalação
def _instala_barra(app, s):
    win = app.window
    if win is None or not hasattr(win, "addToolBar") or win.findChild(QToolBar, TOOLBAR) is not None:
        return None
    tb = None
    maker = getattr(win, "_new_toolbar", None)
    if callable(maker):
        try:
            tb = maker("Tubulação", TOOLBAR)
        except Exception:
            tb = None
    if tb is None:
        tb = QToolBar("Tubulação", win)
        tb.setObjectName(TOOLBAR)
        tb.setIconSize(QSize(24, 24))
        tb.setToolButtonStyle(Qt.ToolButtonIconOnly)
        win.addToolBar(Qt.TopToolBarArea, tb)
    refs = []
    for icone, txt, fn in (("tb_tracar", "Traçar tubulação (3D)", s.ativar_tracado),
                           ("tb_inserir", "Inserir peça…", s.abrir_paleta),
                           ("tb_instrumento", "Inserir instrumento…", s.abrir_paleta_instr),
                           ("tb_equip", "Inserir equipamento…", s.abrir_paleta_equip),
                           ("tb_editar", "Editar linha selecionada…", s.abrir_editor),
                           ("tb_lm", "Lista de materiais…", s.abrir_lm),
                           ("tb_tabelas", "Tabelas de tubulação…", s.abrir_tabelas),
                           ("tb_eng", "Engenharia da linha (B31.3, hidráulica, spools)…", s.abrir_engenharia),
                           ("tb_verificar", "Verificar o desenho…", s.abrir_verificacao),
                           ("tb_tags", "Lista de tags…", s.abrir_tags),
                           ("tb_pranchas", "Pranchas (formatos, vistas e carimbo)…", s.abrir_pranchas),
                           ("tb_fluxo", "Fluxograma esquemático do projeto…", s.abrir_fluxograma)):
        a = QAction(_icone(icone, win), txt, win)
        a.setToolTip(txt)
        a.triggered.connect(_diferido(fn))
        tb.addAction(a)
        refs.append(a)
    tb._tub_refs = refs
    return tb


def setup(app):
    s = Sessao(app)
    _SESSOES[id(app)] = s
    s.painel = Painel(s)
    app.add_panel("Tubulação", s.painel)
    app.on_document_changed(s.sincronizar)
    from .automatico import Automatico
    s.auto = Automatico(s)
    app.on_document_changed(s.auto.agendar)
    s.auto.agendar()                                      # primeiro retrato: o desenho aberto não é alterado
    try:
        from . import pranchas as _PR
        _PR.registrar_formatos()
        QTimer.singleShot(5000, lambda: _PR.silenciar_gizmos(s.viewport))
    except Exception:
        log.exception("tubulação: pranchas")
    app.add_overlay(lambda vp, painter: s.desenhar_etiquetas(vp, painter))
    try:
        tb = _instala_barra(app, s)
    except Exception:
        log.exception("tubulação: barra")
        tb = None
    menu = app.add_menu("Tubulação")
    if menu is not None:
        for txt, fn in (("Editor do projeto (linhas, equipamentos, instrumentos)…", s.abrir_editor_projeto),
                        ("Cortar e suprimir trecho (marcar no desenho)", s.ativar_corte),
                        ("Traçar tubulação (3D)", s.ativar_tracado), ("Inserir peça…", s.abrir_paleta),
                        ("Inserir instrumento…", s.abrir_paleta_instr), ("Lista de instrumentos…", s.abrir_instrumentos),
                        ("Inserir equipamento…", s.abrir_paleta_equip), ("Lista de equipamentos…", s.abrir_equipamentos),
                        ("Editar equipamento selecionado…", s.abrir_editor_equip),
                        ("Editar linha selecionada…", s.abrir_editor), ("Auto-suportes na linha selecionada", s.auto_suportes),
                        ("Engenharia da linha (B31.3, hidráulica, spools)…", s.abrir_engenharia),
                        ("Exportar PCF (Isogen)…", s.exportar_pcf),
                        ("Verificar o desenho…", s.abrir_verificacao), ("Lista de tags…", s.abrir_tags),
                        ("Completar tags", s.completar_tags), ("Pranchas (formatos, vistas e carimbo)…", s.abrir_pranchas),
                        ("Fluxograma esquemático…", s.abrir_fluxograma),
                        ("Catálogo visual de componentes…", s.abrir_catalogo),
                        ("Listas de projeto e pesos…", s.abrir_listas),
                        ("Nivelar e adaptar o desenho todo", s.adaptar_tudo),
                        ("Simulação hidráulica…", s.abrir_simulacao),
                        ("Isométrico (folhas)", s.isometricos),
                        ("Isométrico (exportar DXF)…", lambda: s.isometricos(True)),
                        ("Lista de materiais…", s.abrir_lm), ("Tabelas de tubulação…", s.abrir_tabelas)):
            menu.addAction(txt, _diferido(fn))
        if tb is not None:
            menu.addSeparator()
            tg = tb.toggleViewAction()
            tg.setText("Mostrar barra de tubulação")
            menu.addAction(tg)

    def contexto(menu, selecao):
        gs, es = [], []
        for item in selecao:
            g = getattr(item, "owner", None) or item
            if host.is_linha(g) and g not in gs:
                gs.append(g)
            if host.is_equip(g) and g not in es:
                es.append(g)
        if es:
            menu.addSeparator()
            e1 = menu.addAction("✎ Editar equipamento (todos os parâmetros)…")
            e1.triggered.connect(_diferido(lambda: s.abrir_editor_projeto(es[0])))
            e2 = menu.addAction("✎ Ligar tubulação a um bocal (traçar)")
            e2.triggered.connect(_diferido(s.ativar_tracado))
            e3 = menu.addAction("📋 Lista de equipamentos e bocais…")
            e3.triggered.connect(_diferido(s.abrir_equipamentos))
        if not gs:
            return
        menu.addSeparator()
        a = menu.addAction("✎ Editar linha, peças e instrumentos (todos os parâmetros)…")
        a.triggered.connect(_diferido(lambda: s.abrir_editor_projeto(gs[0])))
        ce = menu.addAction("⚙ Engenharia da linha (cálculo, spools)…")
        ce.triggered.connect(_diferido(lambda: s.abrir_engenharia(gs[0])))
        cc = menu.addAction("✂ Cortar e suprimir trecho (marcar no desenho)")
        cc.triggered.connect(_diferido(lambda: s.ativar_corte(gs[0])))
        ci = menu.addAction("📡 Inserir instrumento nesta linha…")
        ci.triggered.connect(_diferido(s.abrir_paleta_instr))
        c0 = menu.addAction("➕ Inserir peça nesta linha…")
        c0.triggered.connect(_diferido(s.abrir_paleta))
        c1 = menu.addAction("⛯ Auto-suportes nesta linha")
        c1.triggered.connect(_diferido(lambda: s.auto_suportes(gs[0])))
        b = menu.addAction("▤ Lista de materiais da seleção…")
        b.triggered.connect(_diferido(s.abrir_lm))
    app.add_context_menu(contexto)

    def saida(group):
        if host.is_equip(group):
            from . import equip as E
            eq = host.dados_eq(group)
            cat = E.EQUIPAMENTOS[eq["tipo"]]
            return {"type": "Equipamento de processo",
                    "props": [("Tag", eq["tag"]), ("Tipo", cat["nome"]), ("Dimensões", E.dimensoes_txt(eq)),
                              ("Bocais", str(len(eq.get("bocais", [])))), ("NR-13", cat["nr13"])]}
        if not host.is_linha(group):
            return None
        l = host.dados(group)
        d = M.dim(l)
        sp = T.ESPECS[l["spec"]]
        comp = sum(M.vlen(M.sub(tuple(l["pontos"][i + 1]), tuple(l["pontos"][i]))) for i in range(len(l["pontos"]) - 1))
        return {"type": "Linha de tubulação",
                "props": [("Tag", l["tag"]), ("Serviço", T.SERVICOS.get(l["servico"], {}).get("nome", "")),
                          ("Material", sp["nome"]), ("Diâmetro", _tam(sp, d)),
                          ("Comprimento", "%.2f m" % (comp / 1000.0))]}
    outliner = getattr(app, "add_outliner_kind", None)
    if callable(outliner):
        outliner(saida)
