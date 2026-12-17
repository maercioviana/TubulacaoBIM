# SPDX-License-Identifier: GPL-3.0-or-later
"""Ferramentas de viewport: traçar linha nos 3 eixos e escolher posição sobre a linha.

Ambas expõem ``start_point`` (QVector3D) quando há um primeiro ponto, porque o motor de
inferência do IngeTrazo o usa para o ímã de eixos. Valores digitados chegam em metros.
"""
from __future__ import annotations

import math

import math

from PySide6.QtCore import Qt
from PySide6.QtGui import QVector3D

from tools.base import Tool

EIXOS = {"X": (1.0, 0.0, 0.0), "Y": (0.0, 1.0, 0.0), "Z": (0.0, 0.0, 1.0)}
TECLAS = {Qt.Key_Right: "X", Qt.Key_Left: "Y", Qt.Key_Up: "Z", Qt.Key_X: "X", Qt.Key_Y: "Y", Qt.Key_Z: "Z"}


def _xyz(p):
    if isinstance(p, QVector3D):
        return (float(p.x()), float(p.y()), float(p.z()))
    return (float(p[0]), float(p[1]), float(p[2]))


def _flash(vp, texto, ms=3500):
    fn = getattr(vp, "flash_status", None)
    if callable(fn):
        try:
            fn(texto, ms)
        except Exception:
            pass


def _sair(vp):
    try:
        vp.set_active_tool(None)
    except Exception:
        pass


def _dist(a, b):
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


class TracarLinhaTool(Tool):
    name = "Traçar tubulação"
    description = ("Traça uma linha de tubulação: clique os pontos, trave o eixo com ← (Y) → (X) ↑ (Z) "
                   "e digite o comprimento.")
    uses_snap = True
    vcb_label = "Comprimento"
    magnetic_axis_deg = 3.0
    screen_axis_px = 9.0

    def __init__(self, sessao):
        self.s = sessao
        self.pts = []              # metros
        self.hover = None
        self.trava = None          # 'X' | 'Y' | 'Z' | None
        self.ramal = None          # (grupo, linha, seg, pos, ponto_mm) se começou sobre outra linha
        self.bocal = None          # (grupo, equipamento, bocal) se começou num bocal de equipamento
        self.start_point = None

    # ------------------------------------------------------------ protocolo
    def on_activate(self, viewport):
        self._zerar()
        _flash(viewport, "Tubulação: clique o ponto inicial (começar sobre outra linha cria ramal com tê)  •  "
                         "← → ↑ travam eixos  •  Esc sai", 5000)

    def on_deactivate(self, viewport):
        self._zerar()

    def _zerar(self):
        self.pts, self.hover, self.trava, self.ramal, self.start_point = [], None, None, None, None
        self.bocal = None

    def on_hover(self, ctx):
        self.hover = _xyz(ctx.world)
        ctx.viewport.update()

    def on_click(self, ctx):
        p = self._alvo(_xyz(ctx.world))
        if not self.pts:
            self._primeiro_ponto(p)
        else:
            if _dist(p, self.pts[-1]) < 0.002:
                return
            self._add(p)
        ctx.viewport.update()

    def on_double_click(self, ctx):
        self._terminar(ctx.viewport)

    def on_value(self, viewport, value):
        if isinstance(value, tuple):
            if len(value) != 3:
                return False
            v = _xyz(value)
            if not self.pts:
                self._primeiro_ponto(v)
                return True
            u = self.pts[-1]
            self._add((u[0] + v[0], u[1] + v[1], u[2] + v[2]))
            viewport.update()
            return True
        if not self.pts:
            return False
        try:
            L = float(value)
        except (TypeError, ValueError):
            return False
        if abs(L) < 0.001:
            return False
        d = self._direcao()
        if d is None:
            return False
        u = self.pts[-1]
        self._add((u[0] + d[0] * L, u[1] + d[1] * L, u[2] + d[2] * L))
        viewport.update()
        return True

    def on_key(self, viewport, key, modifiers) -> bool:
        k = int(key)
        eixo = TECLAS.get(k)
        if eixo is not None:
            self.trava = None if self.trava == eixo else eixo
            _flash(viewport, "Eixo %s travado" % self.trava if self.trava else "Eixo livre", 1800)
            viewport.update()
            return True
        if k in (int(Qt.Key_Return), int(Qt.Key_Enter)) and self.pts:
            self._terminar(viewport)
            return True
        if k == int(Qt.Key_Backspace) and self.pts:
            self.pts.pop()
            self._atualiza_start()
            viewport.update()
            return True
        return False

    def on_cancel(self, viewport):
        if len(self.pts) >= 2:
            self._terminar(viewport)
        elif self.pts:
            self._zerar()
            viewport.update()
        else:
            _sair(viewport)

    # ------------------------------------------------------------ lógica
    def _direcao(self):
        if self.trava:
            d = list(EIXOS[self.trava])
            if self.hover is not None and self.pts:
                u = self.pts[-1]
                i = "XYZ".index(self.trava)
                if self.hover[i] - u[i] < 0:
                    d = [-c for c in d]
            return tuple(d)
        if self.hover is None or not self.pts:
            return None
        u = self.pts[-1]
        v = (self.hover[0] - u[0], self.hover[1] - u[1], self.hover[2] - u[2])
        n = math.sqrt(sum(c * c for c in v))
        return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else None

    def _alvo(self, p):
        if self.trava and self.pts:
            u = self.pts[-1]
            i = "XYZ".index(self.trava)
            q = list(u)
            q[i] = p[i]
            return tuple(q)
        return p

    def _atualiza_start(self):
        self.start_point = QVector3D(*self.pts[-1]) if self.pts else None
        if not self.pts:
            self.ramal = None

    def _primeiro_ponto(self, p):
        self.ramal = None
        self.bocal = None
        pmm = tuple(c * 1000.0 for c in p)
        b = self.s.procurar_bocal(pmm)
        if b is not None:
            self.bocal = b
            g, eq, noz = b
            self.pts = [tuple(c * 0.001 for c in noz["pos"])]
            d = noz["dir"]
            self.trava = "XYZ"[max(range(3), key=lambda k: abs(d[k]))]
            self._atualiza_start()
            _flash(self.s.viewport, "Ligando ao bocal %s (%s) de %s — eixo %s travado na saída do bocal" %
                   (noz["nome"], noz["desc"], eq["tag"], self.trava), 5000)
            return
        r = self.s.procurar_ramal(pmm)
        if r is not None:
            grupo, linha, seg, pos, pt, _idx = r
            self.ramal = r
            p = tuple(c * 0.001 for c in pt)
            _flash(self.s.viewport, "Ramal sobre %s — o tê será criado automaticamente" % linha["tag"], 3500)
        self.pts = [p]
        self._atualiza_start()

    def _add(self, p):
        self.pts.append(p)
        self._atualiza_start()

    def _terminar(self, viewport):
        pts = self.pts
        ramal = self.ramal
        bocal = self.bocal
        self._zerar()
        if len(pts) >= 2:
            self.s.criar_linha([[c * 1000.0 for c in p] for p in pts], ramal, bocal)
        viewport.update()

    # ------------------------------------------------------------ feedback
    def status_clause(self):
        eixo = "  •  eixo %s travado" % self.trava if self.trava else ""
        if not self.pts:
            return "Tubulação: clique o ponto inicial  •  Esc sai"
        extra = ""
        if self.hover is not None:
            d = _dist(self.pts[-1], self._alvo(self.hover))
            extra = "  •  %.0f mm" % (d * 1000.0)
        return ("Tubulação%s%s  •  clique/digite comprimento  •  ← Y  → X  ↑ Z  •  Enter/duplo-clique termina  "
                "•  ⌫ desfaz" % (eixo, extra))

    def rubber_band_lines(self):
        segs = []
        for a, b in zip(self.pts, self.pts[1:]):
            segs.append((QVector3D(*a), QVector3D(*b)))
        if self.pts and self.hover is not None:
            segs.append((QVector3D(*self.pts[-1]), QVector3D(*self._alvo(self.hover))))
        return segs


class EscolherPontoTool(Tool):
    """Escolhe um ponto no desenho (p.ex. posição de um componente sobre a linha)."""
    name = "Escolher posição na tubulação"
    description = "Clique sobre a tubulação para escolher a posição."
    uses_snap = True
    vcb_label = ""

    def __init__(self, ao_escolher, texto="Clique sobre a tubulação para escolher a posição  •  Esc cancela"):
        self.ao_escolher = ao_escolher
        self.texto = texto
        self.start_point = None

    def on_activate(self, viewport):
        _flash(viewport, self.texto, 4000)

    def on_click(self, ctx):
        p = _xyz(ctx.world)
        _sair(ctx.viewport)
        self.ao_escolher(tuple(c * 1000.0 for c in p))

    def on_cancel(self, viewport):
        _sair(viewport)

    def status_clause(self):
        return self.texto


# ====================================================================== inserir peça
TEXTO_ORIENT = {0: "para cima", 90: "para o lado (90°)", 180: "para baixo", 270: "para o outro lado (270°)"}


class InserirPecaTool(Tool):
    """Insere uma peça sobre a tubulação: segue o eixo do tubo, mostra a peça fantasma,
    orienta o atuador/derivação e tira o tubo do caminho (o corte do tubo é automático).

    Teclas: R gira a orientação 90° · F inverte o sentido do fluxo · T alterna flangeada/solda ·
    digite uma distância (m) a partir do nó mais próximo · clique insere · Esc sai."""
    name = "Inserir peça"
    description = "Insere uma peça na tubulação, alinhada ao eixo do tubo."
    uses_snap = True
    vcb_label = "Distância do nó"
    magnetic_axis_deg = 3.0
    screen_axis_px = 9.0

    def __init__(self, sessao, cid, opts):
        self.s = sessao
        self.cid = cid
        self.o = opts            # compartilhado com a paleta (R, [ ], S, N atualizam as opções)
        self.alvo = None            # dict com grupo/linha/seg/pos/ponto...
        self.hover = None
        self.fantasma = []
        self._chave = None
        self.msg = ""
        self.start_point = None

    # ------------------------------------------------------------ tipos
    def _eh_extremidade(self):
        return self.cid in ("FLANGE", "CAP") or self.cid in _T.TERMINAIS

    def _eh_te(self):
        return self.cid in ("TEE", "TEEREDUCAO")

    # ------------------------------------------------------------ protocolo
    def on_activate(self, viewport):
        self.alvo, self.fantasma, self._chave = None, [], None
        _flash(viewport, "Inserir %s: passe o mouse sobre a tubulação (a peça segue o eixo)  •  R gira  •  F inverte "
                         "fluxo  •  T flange/solda  •  Esc sai" % self.s.nome_peca(self.cid), 6000)

    def on_deactivate(self, viewport):
        self.alvo, self.fantasma, self._chave = None, [], None

    def on_hover(self, ctx):
        p = _xyz(ctx.world)
        self.hover = tuple(c * 1000.0 for c in p)
        self._atualiza()
        ctx.viewport.update()

    def on_click(self, ctx):
        self.hover = tuple(c * 1000.0 for c in _xyz(ctx.world))
        self._atualiza()
        self._inserir(ctx.viewport)

    def on_value(self, viewport, value):
        if self.alvo is None or isinstance(value, tuple) or self._eh_extremidade():
            return False
        try:
            v = float(value) * 1000.0
        except (TypeError, ValueError):
            return False
        a = self.alvo
        L = a["L"]
        pos = v if a["s_raw"] <= L / 2 else L - v
        self._posiciona(pos)
        self._inserir(viewport)
        return True

    def on_key(self, viewport, key, modifiers) -> bool:
        k = int(key)
        if k == int(Qt.Key_R):
            passo = -90.0 if (int(modifiers) & int(Qt.ShiftModifier)) else 90.0
            self.o["giro"] = (float(self.o.get("giro", 0.0)) + passo) % 360.0
        elif k in (int(Qt.Key_BracketRight), int(Qt.Key_BracketLeft)):
            self.o["giro"] = (float(self.o.get("giro", 0.0)) + (15.0 if k == int(Qt.Key_BracketRight) else -15.0)) % 360.0
        elif k == int(Qt.Key_S) and self.cid.startswith("SUP_"):
            modos = (["auto", "piso", "nivel0", "manual"] if self.cid[4:] in ("SHOE", "GUIDE", "ANCHOR")
                     else ["auto", "laje", "parede", "manual"])
            atual = self.o.get("fixar", "auto")
            self.o["fixar"] = modos[(modos.index(atual) + 1) % len(modos)] if atual in modos else modos[0]
            self.o["alvo_idx"] = 0
        elif k == int(Qt.Key_N) and self.cid.startswith("SUP_"):
            self.o["alvo_idx"] = int(self.o.get("alvo_idx", 0)) + 1
        elif k == int(Qt.Key_F):
            self.o["inv"] = not self.o.get("inv")
        elif k in (int(Qt.Key_T), int(Qt.Key_Tab)):
            self.o["fim"] = "BW" if (self.o.get("fim") or "FL") == "FL" else "FL"
        else:
            return False
        self._chave = None
        self._atualiza()
        viewport.update()
        self.s.opts_mudaram()
        alvo_txt = ("  •  fixação: " + self._o2.get("alvo", "")) if self.cid.startswith("SUP_") and getattr(self, "_o2", None) \
            else ""
        _flash(viewport, "Ângulo %.0f°%s%s%s%s" % (float(self.o.get("giro", 0.0)), alvo_txt,
                                                "  •  fluxo invertido" if self.o.get("inv") else "",
                                                "  •  flangeada" if (self.o.get("fim") or "FL") == "FL" else
                                                "  •  solda/simples", ""), 3500)
        return True

    def on_cancel(self, viewport):
        self.fantasma = []
        _sair(viewport)

    # ------------------------------------------------------------ busca do alvo
    def _atualiza(self):
        self.alvo = None
        self.msg = ""
        if self.hover is None:
            self.fantasma = []
            return
        if self._eh_extremidade():
            self._alvo_extremidade()
        else:
            self._alvo_trecho()
        self._fantasma()

    def _alvo_trecho(self):
        from . import modelo as M
        melhor = None
        for g, l in self.s.linhas_cache():
            P = l["pontos"]
            if len(P) < 2:
                continue
            od = M.dim(l)["od"]
            tol = od + 90.0
            for i in range(len(P) - 1):
                dist, s, L = M.ponto_seg(self.hover, tuple(P[i]), tuple(P[i + 1]))
                if dist <= tol and (melhor is None or dist < melhor[0]):
                    melhor = (dist, g, l, i, s, L)
        if melhor is None:
            self.msg = "passe o mouse sobre uma tubulação"
            return
        dist, g, l, i, s, L = melhor
        P = l["pontos"]
        ax = M.unit(M.sub(tuple(P[i + 1]), tuple(P[i])))
        self.alvo = dict(g=g, l=l, seg=i, s_raw=s, L=L, ax=ax, ponto=M.add(tuple(P[i]), M.mul(ax, s)))
        self._posiciona(s)

    def _posiciona(self, s):
        from . import modelo as M
        a = self.alvo
        l, seg = a["l"], a["seg"]
        d = M.dim(l)
        lo, hi = M.limites_trecho(l, seg)
        if self._eh_te():
            Lc = 2 * M.tee_c(l, d)
        else:
            it = M.item_para(self.cid, l, seg, 0.0, self.o)
            Lc = M.comprimento_item(l, d, it) if it else 0.0
        a["Lc"] = Lc
        mn, mx = lo + Lc / 2 + (20.0 if Lc == 0 else 0.0), hi - Lc / 2 - (20.0 if Lc == 0 else 0.0)
        a["alongar"] = 0.0
        if mx < mn:
            falta = (mn - mx)
            a["alongar"] = falta + 5.0
            a["pos"] = (lo + hi + a["alongar"]) / 2.0
            a["s_raw"] = s
            a["ponto"] = M.add(tuple(l["pontos"][seg]), M.mul(a["ax"], a["pos"]))
            self.msg = "trecho curto: será alongado em %.0f mm para caber a peça" % a["alongar"]
            if self._eh_te():
                a["dir"] = self._dir_te()
            return
        pos = max(mn, min(mx, s))
        meio = (lo + hi) / 2
        if self.o.get("meio", True) and abs(pos - meio) < 35.0 and mn <= meio <= mx:
            pos = meio
        a["pos"] = pos
        a["s_raw"] = s
        a["ponto"] = M.add(tuple(l["pontos"][seg]), M.mul(a["ax"], pos))
        if self._eh_te():
            a["dir"] = self._dir_te()

    def _dir_te(self):
        from . import modelo as M
        a = self.alvo
        ax = a["ax"]
        off = M.sub(self.hover, a["ponto"])
        off = M.sub(off, M.mul(ax, M.dot(off, ax)))
        if M.vlen(off) > M.dim(a["l"])["od"] * 0.6:             # segue o mouse, em passos de 15°
            b = M.up_vec(ax, 0.0)
            c = M.cross(ax, b)
            ang = math.degrees(math.atan2(M.dot(off, c), M.dot(off, b)))
            return M.up_vec(ax, round(ang / 15.0) * 15.0)
        return M.up_vec(ax, float(self.o.get("giro", 0.0)))                # ângulo escolhido (livre)

    def _alvo_extremidade(self):
        from . import modelo as M
        melhor = None
        for g, l in self.s.linhas_cache():
            P = l["pontos"]
            if len(P) < 2:
                continue
            od = M.dim(l)["od"]
            lados = (("inicio", tuple(P[0])), ("fim", tuple(P[-1]))) if self.cid == "FLANGE" else (("fim", tuple(P[-1])),)
            for lado, pt in lados:                       # tampão e terminais vão sempre no fim da linha
                dist = M.vlen(M.sub(self.hover, pt))
                if dist <= 3 * od + 60 and (melhor is None or dist < melhor[0]):
                    melhor = (dist, g, l, lado)
        if melhor is None:
            self.msg = "aproxime-se da PONTA de uma tubulação"
            return
        _d, g, l, lado = melhor
        if lado == "inicio" and l.get("anexo_M", 0) > 0:
            self.msg = "o início desta linha é um ramal (já ligado ao tê)"
            return
        self.alvo = dict(g=g, l=l, lado=lado)

    # ------------------------------------------------------------ fantasma
    def _fantasma(self):
        import copy
        from . import modelo as M
        a = self.alvo
        if a is None or (not self._eh_extremidade() and a.get("pos") is None):
            self.fantasma = []
            return
        chave = (id(a["g"]), id(a["g"].ext), a.get("seg"), round(a.get("pos", 0.0), 0), a.get("lado"), self.cid,
                 float(self.o.get("giro", 0.0)), bool(self.o.get("inv")), self.o.get("fim"), self.o.get("para"),
                 tuple(round(c, 2) for c in a.get("dir", ())), self.o.get("fixar"), self.o.get("alvo_idx"),
                 self.o.get("alt"), getattr(self.s.scene, "version", 0))
        if chave == self._chave:
            return
        self._chave = chave
        l = a["l"]
        lt = copy.deepcopy(l)
        P = [tuple(p) for p in lt["pontos"]]
        lt.update(itens=[], ramais=[], parafusos=False, anexo_M=0.0, inicio="LIVRE", fim="LIVRE")
        try:
            if self._eh_extremidade():
                if a["lado"] == "inicio":
                    lt["pontos"] = [list(P[0]), list(P[1])]
                    lt["inicio"] = "FLANGE" if self.cid == "FLANGE" else "LIVRE"
                else:
                    lt["pontos"] = [list(P[-2]), list(P[-1])]
                    lt["fim"] = "FLANGE" if self.cid == "FLANGE" else (self.cid if self.cid in _T.TERMINAIS else "TAMPAO")
                    lt["giro_fim"] = float(self.o.get("giro", 0.0))
                alvo_k = ("FLANGE", "CAP", "VALVE")
            else:
                seg = a["seg"]
                lt["pontos"] = [list(P[seg]), list(P[seg + 1])]
                if self._eh_te():
                    d = M.dim(l)
                    br = l["dn"] if self.cid == "TEE" else M.outra_linha(l, -2)
                    lt["ramais"] = [dict(seg=0, pos=a["pos"], dn=br, dir=list(a["dir"]), tag="")]
                else:
                    o2 = self.s.opcoes_suporte(l, a["seg"], a["pos"], self.cid, self.o)
                    self._o2 = o2
                    it = M.item_para(self.cid, l, 0, a["pos"], o2)
                    lt["itens"] = [it]
                alvo_k = None
            an = M.analisar(lt)
            els = [e for e in an["elementos"] if e["kind"] not in ("PIPE", "ELBOW")]
            if alvo_k:
                els = [e for e in els if e["kind"] in alvo_k]
            malha = M.construir_elementos(lt, els)
        except Exception:
            self.fantasma = []
            return
        from core.geometry import Face as PreviewFace
        out = []
        for pts, buracos, cor in malha.f:
            c = (cor[0] * 0.55 + 0.30, cor[1] * 0.55 + 0.33, cor[2] * 0.55 + 0.40)
            out.append(PreviewFace(vertices=[QVector3D(q[0] * 0.001, q[1] * 0.001, q[2] * 0.001) for q in pts],
                                   holes=[[QVector3D(q[0] * 0.001, q[1] * 0.001, q[2] * 0.001) for q in h]
                                          for h in (buracos or [])],
                                   attrs={"color": c}))
        self.fantasma = out

    def preview_faces(self):
        return list(self.fantasma)

    # ------------------------------------------------------------ inserir
    def _inserir(self, viewport):
        a = self.alvo
        if a is None:
            _flash(viewport, "Sem alvo: " + (self.msg or "passe o mouse sobre a tubulação"), 3000)
            return
        if self._eh_extremidade():
            ok = self.s.aplicar_extremidade(a["g"], a["lado"], self.cid)
        else:
            if a.get("pos") is None:
                _flash(viewport, self.msg, 3500)
                return
            tee = dict(dir=a.get("dir")) if self._eh_te() else None
            ok = self.s.inserir_peca(a["g"], self.cid, a["seg"], a["pos"], dict(self.o), tee, a.get("alongar", 0.0))
        self._chave = None
        self.alvo = None
        self.fantasma = []
        viewport.update()

    # ------------------------------------------------------------ feedback
    def status_clause(self):
        nome = self.s.nome_peca(self.cid)
        a = self.alvo
        if a is None:
            return "Inserir %s: %s  •  Esc sai" % (nome, self.msg or "passe o mouse sobre a tubulação")
        if self._eh_extremidade():
            return "Inserir %s na ponta (%s) de %s  •  clique confirma" % (nome, a["lado"], a["l"]["tag"])
        if a.get("pos") is None:
            return "Inserir %s: %s" % (nome, self.msg)
        extra = ""
        if self.cid in T_VALV or self.cid.startswith(("SUP_", "INS_")) or self.cid == "REDEXC":
            extra = "  •  ângulo %.0f° ([ ] 15°, R 90°)" % float(self.o.get("giro", 0.0))
        if self.cid.startswith("SUP_") and getattr(self, "_o2", None):
            extra += "  •  fixação: %s, perna %.0f mm (S modo, N próximo)" % (self._o2.get("alvo", ""),
                                                                            self._o2.get("alt", 0.0))
        if self.o.get("inv"):
            extra += "  •  fluxo invertido"
        if a.get("alongar", 0.0) > 0.5:
            extra += "  •  " + self.msg
        return ("Inserir %s em %s, trecho %d, a %.0f mm do início%s  •  R gira  F fluxo  T flange  •  digite a "
                "distância do nó  •  clique insere" % (nome, a["l"]["tag"], a["seg"] + 1, a["pos"], extra))

    def rubber_band_lines(self):
        a = self.alvo
        if a is None:
            return []
        out = []
        if self._eh_extremidade():
            return out
        P = a["l"]["pontos"]
        s0, s1 = P[a["seg"]], P[a["seg"] + 1]
        out.append((QVector3D(*(c * 0.001 for c in s0)), QVector3D(*(c * 0.001 for c in s1))))
        if a.get("pos") is not None:
            p = a["ponto"]
            q = tuple(c * 0.001 for c in p)
            r = 0.06
            for ax_ in ((r, 0, 0), (0, r, 0), (0, 0, r)):
                out.append((QVector3D(q[0] - ax_[0], q[1] - ax_[1], q[2] - ax_[2]),
                            QVector3D(q[0] + ax_[0], q[1] + ax_[1], q[2] + ax_[2])))
            if self._eh_te() and a.get("dir"):
                d = a["dir"]
                out.append((QVector3D(*q), QVector3D(q[0] + d[0] * 0.3, q[1] + d[1] * 0.3, q[2] + d[2] * 0.3)))
        return out


from . import tabelas as _T  # noqa: E402

T_VALV = _T.VALVULAS          # vivo: a biblioteca do usuário acrescenta itens


# ====================================================================== inserir equipamento
class InserirEquipTool(Tool):
    """Insere um equipamento (vaso, bomba, compressor…) com peça fantasma. Clique posiciona a base do
    equipamento no ponto; R gira 90° (ou digite o ângulo em graus); Esc sai."""
    name = "Inserir equipamento"
    description = "Posiciona um equipamento de processo no desenho."
    uses_snap = True
    vcb_label = "Rotação (°)"
    magnetic_axis_deg = 3.0
    screen_axis_px = 9.0

    def __init__(self, sessao, tipo, params):
        self.s = sessao
        self.tipo = tipo
        self.p = params          # compartilhado com a paleta (opções em tempo real)
        self.hover = None
        self.start_point = None
        self._local = None
        self._chave = None
        self._pre = None
        self._enc = None
        self._ncand = 0

    def on_activate(self, viewport):
        _flash(viewport, "Inserir %s: aproxime de uma ponta de linha OU de qualquer trecho reto (corta a linha e liga entrada/saída)  •  clique "
                         "posiciona  •  R gira 90°  •  N troca o bocal  •  E liga/desliga o encaixe  •  Esc sai" %
               self.s.nome_equip(self.tipo), 7000)

    def on_deactivate(self, viewport):
        self._pre = None

    def _eq(self):
        from . import equip as E
        eq = E.defaults(self.tipo)
        for k in ("D", "L", "escala", "dn_proc", "dn_aux", "classe", "yaw"):
            if self.p.get(k) is not None:
                eq[k] = self.p[k]
        h = self.hover or (0.0, 0.0, 0.0)
        eq.update(x=h[0], y=h[1], z=h[2] + float(self.p.get("z_extra", 0.0)))
        return eq

    def on_hover(self, ctx):
        self.hover = tuple(c * 1000.0 for c in _xyz(ctx.world))
        self._prever()
        ctx.viewport.update()

    def on_click(self, ctx):
        self.hover = tuple(c * 1000.0 for c in _xyz(ctx.world))
        self._prever()
        eq = self._enc["eq"] if self._enc else self._eq()
        self.s.inserir_equip(eq, self._enc)

    def on_value(self, viewport, value):
        try:
            self.p["yaw"] = float(value) % 360.0
        except (TypeError, ValueError):
            return False
        self._prever()
        viewport.update()
        return True

    def on_key(self, viewport, key, modifiers) -> bool:
        if int(key) == int(Qt.Key_N):
            self.p["enc_idx"] = int(self.p.get("enc_idx", 0)) + 1
            self._prever()
            viewport.update()
            return True
        if int(key) == int(Qt.Key_B):
            self.p["pedestal"] = not self.p.get("pedestal", True)
            self._prever()
            viewport.update()
            _flash(viewport, "Pedestal até o piso %s" % ("ligado" if self.p["pedestal"] else "desligado"), 1800)
            return True
        if int(key) == int(Qt.Key_E):
            self.p["encaixar"] = not self.p.get("encaixar", True)
            self.p["enc_idx"] = 0
            self._prever()
            viewport.update()
            _flash(viewport, "Encaixe automático %s" % ("ligado" if self.p["encaixar"] else "desligado"), 1800)
            return True
        if int(key) == int(Qt.Key_R):
            self.p["yaw"] = (float(self.p.get("yaw", 0.0)) + 90.0) % 360.0
            self._prever()
            viewport.update()
            _flash(viewport, "Rotação %.0f°" % self.p["yaw"], 1800)
            return True
        return False

    def on_cancel(self, viewport):
        self._pre = None
        _sair(viewport)

    def _prever(self):
        from . import equip as E
        from . import encaixe as EN
        from . import modelo as M_
        self._enc = None
        if self.hover is None:
            self._pre = None
            return
        eq = self._eq()
        if self.p.get("encaixar", True):
            try:
                linhas, equips = self.s.linhas_cache(), self.s.equips_cache()
                pontas = EN.pontas_livres(linhas, equips)
                perto_ponta = any(M_.vlen(M_.sub(q[3], self.hover)) < 1000.0 for q in pontas)
                cat = E.EQUIPAMENTOS[self.tipo]
                em_serie = not cat.get("residencial") or self.tipo.startswith("CX_")   # louça não corta a linha
                cands = [] if perto_ponta or not em_serie else EN.candidatos_trecho(eq, self.hover, linhas, equips)
                serie = bool(cands)
                if not serie:
                    cands = EN.candidatos(eq, self.hover, pontas)
                self._ncand = len(cands)
                if cands:
                    c = cands[int(self.p.get("enc_idx", 0)) % len(cands)]
                    self._enc = (EN.resolver_trecho(eq, c, self.hover, equips) if serie
                                 else EN.resolver(eq, c, self.hover))
                    eq = self._enc["eq"]
            except Exception:
                self._enc = None
        eq["ped"] = self.s.altura_base(eq)
        chave = (self.tipo, eq["D"], eq["L"], eq["escala"], eq["dn_proc"], eq["dn_aux"], eq["classe"], round(eq["ped"]))
        if chave != self._chave:
            try:
                self._local = E.construir_local(eq)
            except Exception:
                self._local = None
            self._chave = chave
        if self._local is None:
            self._pre = None
            return
        from core.geometry import Face as PreviewFace
        m, _b, _alt = E.para_mundo(eq, self._local[0], self._local[1])
        out = []
        for pts, buracos, cor in m.f:
            c = (cor[0] * 0.55 + 0.30, cor[1] * 0.55 + 0.33, cor[2] * 0.55 + 0.40)
            out.append(PreviewFace(vertices=[QVector3D(q[0] * 0.001, q[1] * 0.001, q[2] * 0.001) for q in pts],
                                   holes=[[QVector3D(q[0] * 0.001, q[1] * 0.001, q[2] * 0.001) for q in h]
                                          for h in (buracos or [])],
                                   attrs={"color": c}))
        self._pre = out

    def preview_faces(self):
        return list(self._pre or [])

    def status_clause(self):
        h = self.hover
        pos = "  •  base em (%.2f; %.2f; %.2f) m" % tuple(c * 0.001 for c in h) if h else ""
        if self._enc:
            e = self._enc
            if e.get("tipo") == "trecho":
                return "Inserir %s  •  EM SÉRIE no trecho %d de %s: entrada/saída %s alinhadas com o eixo%s  •  N troca "                        "os bocais (%d)  •  E desliga" % (self.s.nome_equip(self.tipo), e["c"]["k"] + 1, e["l"]["tag"], e["noz"],
                                                         ("  •  " + "; ".join(e["aviso"])) if e["aviso"] else "", self._ncand)
            return "Inserir %s  •  encaixa em %s (%s) pelo bocal %s, alinhado%s  •  N troca o bocal (%d)  •  E desliga" % (
                self.s.nome_equip(self.tipo), e["l"]["tag"], "ponta final" if e["lado"] == "fim" else "ponta inicial",
                e["noz"], ("  •  " + "; ".join(e["aviso"])) if e["aviso"] else "", self._ncand)
        return "Inserir %s%s  •  rotação %.0f°  •  clique posiciona  •  R gira  •  E liga o encaixe  •  Esc sai" % (
            self.s.nome_equip(self.tipo), pos, float(self.p.get("yaw", 0.0)))

    def rubber_band_lines(self):
        if self.hover is None:
            return []
        q = tuple(c * 0.001 for c in self.hover)
        r = 0.4
        return [(QVector3D(q[0] - r, q[1], q[2]), QVector3D(q[0] + r, q[1], q[2])),
                (QVector3D(q[0], q[1] - r, q[2]), QVector3D(q[0], q[1] + r, q[2]))]
