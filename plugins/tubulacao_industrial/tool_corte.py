# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramenta visual «Cortar e suprimir trecho»: clique um ponto da tubulação e depois outro; o trecho entre os dois fica
marcado (traços de corte e cruzes) para ser SUPRIMIDO. Vários trechos podem ser marcados antes de aplicar com Enter."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D

from tools.base import Tool

from . import corte as C
from . import host
from . import modelo as M
from .tools import _flash, _sair, _xyz


def _v(p):
    return QVector3D(p[0] * 0.001, p[1] * 0.001, p[2] * 0.001)


class CortarTrechoTool(Tool):
    """Marque dois pontos na tubulação: o trecho entre eles é suprimido.
    Enter aplica · ⌫ desfaz a última marca · F alterna a extremidade criada (livre/flange/tampão) · Esc cancela."""
    name = "Cortar e suprimir trecho"
    description = "Marque dois pontos na tubulação: o trecho entre eles é suprimido."
    uses_snap = True
    vcb_label = ""
    EXTS = (("LIVRE", "extremidades livres"), ("FLANGE", "extremidades flangeadas"), ("TAMPAO", "extremidades com tampão"))

    def __init__(self, sessao, grupo=None):
        self.s = sessao
        self.fixo = grupo               # se dado, só essa linha pode ser cortada
        self.alvo = None                # sob o mouse: dict(g, l, arc, pt, u, od)
        self.pend = None                # primeira marca de um trecho
        self.spans = []                 # [(g, l, arc_a, arc_b)]
        self.ext = 0
        self.start_point = None

    # ------------------------------------------------------------ protocolo
    def on_activate(self, viewport):
        self.alvo, self.pend, self.spans = None, None, []
        _flash(viewport, "Cortar: clique o PRIMEIRO ponto do trecho a suprimir e depois o SEGUNDO  •  Enter aplica  •  "
                         "⌫ desfaz  •  F extremidades  •  Esc cancela", 7000)

    def on_deactivate(self, viewport):
        self.alvo, self.pend, self.spans = None, None, []

    def _candidatos(self):
        if self.fixo is not None:
            return [(self.fixo, host.dados(self.fixo))]
        return self.s.linhas_cache()

    def _procura(self, pmm):
        melhor = None
        for g, l in self._candidatos():
            P = l["pontos"]
            if len(P) < 2:
                continue
            od = M.dim(l)["od"]
            tol = od + 120.0
            cum = C.acumulado(P)
            for i in range(len(P) - 1):
                dist, s, _L = M.ponto_seg(pmm, tuple(P[i]), tuple(P[i + 1]))
                if dist <= tol and (melhor is None or dist < melhor[0]):
                    melhor = (dist, g, l, i, cum[i] + s, od)
        if melhor is None:
            return None
        _, g, l, _i, arc, od = melhor
        P = l["pontos"]
        for ck in C.acumulado(P):                          # ímã nos vértices
            if abs(ck - arc) < max(60.0, od * 0.6):
                arc = ck
                break
        pt, u, _seg, _s = C.ponto_em(P, arc)
        return dict(g=g, l=l, arc=arc, pt=pt, u=u, od=od)

    def on_hover(self, ctx):
        self.alvo = self._procura(tuple(c * 1000.0 for c in _xyz(ctx.world)))
        ctx.viewport.update()

    def on_click(self, ctx):
        self.alvo = self._procura(tuple(c * 1000.0 for c in _xyz(ctx.world)))
        a = self.alvo
        if a is None:
            _flash(ctx.viewport, "Clique sobre uma tubulação.", 2500)
            return
        if self.pend is None:
            self.pend = a
            _flash(ctx.viewport, "Primeiro ponto marcado em %s, a %.0f mm. Clique o segundo ponto." % (a["l"]["tag"], a["arc"]), 4000)
        else:
            if a["g"] is not self.pend["g"]:
                _flash(ctx.viewport, "O segundo ponto deve estar na MESMA linha (%s)." % self.pend["l"]["tag"], 4000)
                return
            if abs(a["arc"] - self.pend["arc"]) < 5.0:
                _flash(ctx.viewport, "Os dois pontos coincidem: escolha outro.", 3000)
                return
            lo, hi = sorted((self.pend["arc"], a["arc"]))
            self.spans.append((a["g"], a["l"], lo, hi))
            self.pend = None
            _flash(ctx.viewport, "Trecho de %.0f mm marcado (%d no total). Marque outro ou pressione Enter para suprimir." %
                   (hi - lo, len(self.spans)), 5000)
        ctx.viewport.update()

    def on_key(self, viewport, key, modifiers) -> bool:
        k = int(key)
        if k in (int(Qt.Key_Return), int(Qt.Key_Enter)):
            self.aplicar(viewport)
            return True
        if k in (int(Qt.Key_Backspace), int(Qt.Key_Delete)):
            if self.pend is not None:
                self.pend = None
            elif self.spans:
                self.spans.pop()
            viewport.update()
            return True
        if k == int(Qt.Key_F):
            self.ext = (self.ext + 1) % len(self.EXTS)
            _flash(viewport, "Nos cortes: " + self.EXTS[self.ext][1], 3000)
            return True
        return False

    def on_cancel(self, viewport):
        if self.pend is not None or self.spans:
            self.pend, self.spans = None, []
            viewport.update()
            _flash(viewport, "Marcas descartadas.", 2000)
            return
        _sair(viewport)

    # ------------------------------------------------------------ aplicar
    def aplicar(self, viewport):
        if not self.spans:
            _flash(viewport, "Marque ao menos um trecho (dois cliques) antes do Enter.", 3500)
            return False
        por = {}
        for g, _l, a, b in self.spans:
            por.setdefault(id(g), (g, []))[1].append((a, b))
        usados = set(self.s.usados(None))
        trabalhos, perdidos, rams = [], 0, 0
        for g, ivs in por.values():
            l = host.dados(g)
            r = C.cortar_trechos(l, ivs, self.EXTS[self.ext][0], usados)
            if r is None:
                self.s.erro("Isso suprimiria a linha %s inteira. Para apagá-la, exclua o grupo no desenho." % l["tag"])
                return False
            trabalhos.append((g, r["pecas"]))
            perdidos += len(r["itens_perdidos"])
            rams += len(r["ramais_perdidos"])
        if perdidos or rams:
            from PySide6.QtWidgets import QMessageBox
            r = QMessageBox.question(self.s.janela, "Suprimir trechos", "Serão removidas também %d peça(s)/instrumento(s)/"
                                     "suporte(s) e %d derivação(ões) sobre os trechos suprimidos. Continuar?" % (perdidos, rams))
            if r != QMessageBox.Yes:
                return False
        ok = self.s.gravar_cortes(trabalhos, "%d trecho(s) suprimido(s)." % len(self.spans))
        if ok:
            self.alvo, self.pend, self.spans = None, None, []
            _sair(viewport)
        return ok

    # ------------------------------------------------------------ feedback
    def status_clause(self):
        ext = self.EXTS[self.ext][1]
        if self.pend is None:
            return ("Cortar: clique o PRIMEIRO ponto do trecho a suprimir  •  %d marcado(s)  •  %s (F)  •  Enter aplica  •  "
                    "⌫ desfaz  •  Esc cancela" % (len(self.spans), ext))
        d = ""
        if self.alvo is not None and self.alvo["g"] is self.pend["g"]:
            d = " (%.0f mm)" % abs(self.alvo["arc"] - self.pend["arc"])
        return "Cortar: clique o SEGUNDO ponto%s  •  ⌫ desfaz  •  Esc cancela" % d

    @staticmethod
    def _tique(pt, u, od, f=1.0):
        """Traços atravessando o tubo (perpendiculares ao eixo)."""
        v, w = M.base(u)
        r = od * 0.9 * f
        return [(_v(M.add(pt, M.mul(d, r))), _v(M.sub(pt, M.mul(d, r)))) for d in (v, w)]

    @staticmethod
    def _faixa(l, a, b, od):
        """Eixo entre os arcos a e b, com diagonais cruzando (marca de supressão)."""
        P = l["pontos"]
        out = []
        marcas = [a] + [c for c in C.acumulado(P) if a < c < b] + [b]
        for x, y in zip(marcas, marcas[1:]):
            out.append((_v(C.ponto_em(P, x)[0]), _v(C.ponto_em(P, y)[0])))
        passo = max(od * 2.0, 120.0)
        x = a + passo / 2
        while x < b:
            p, u, _, _ = C.ponto_em(P, x)
            v, _w = M.base(u)
            r = od * 0.75
            for sg in (1, -1):
                p1 = M.add(M.add(p, M.mul(v, r * sg)), M.mul(u, -passo * 0.2))
                p2 = M.add(M.sub(p, M.mul(v, r * sg)), M.mul(u, passo * 0.2))
                out.append((_v(p1), _v(p2)))
            x += passo
        return out

    def rubber_band_lines(self):
        out = []
        for _g, l, a, b in self.spans:
            od = max(80.0, M.dim(l)["od"])
            out += self._faixa(l, a, b, od)
            for arc in (a, b):
                p, u, _, _ = C.ponto_em(l["pontos"], arc)
                out += self._tique(p, u, od, 1.4)
        al, pp = self.alvo, self.pend
        if pp is not None:
            out += self._tique(pp["pt"], pp["u"], pp["od"], 1.4)
            if al is not None and al["g"] is pp["g"] and abs(al["arc"] - pp["arc"]) > 1.0:
                lo, hi = sorted((pp["arc"], al["arc"]))
                out += self._faixa(pp["l"], lo, hi, pp["od"])
        if al is not None:
            out += self._tique(al["pt"], al["u"], al["od"], 1.0)
        return out
