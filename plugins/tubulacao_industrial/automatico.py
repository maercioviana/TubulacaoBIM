# SPDX-License-Identifier: GPL-3.0-or-later
"""Nivelamento e adaptação AUTOMÁTICOS depois de qualquer mudança no desenho (criar, editar, mover).

Regras de segurança: abrir um desenho não o altera; só o que mudou (e o que está ligado a ele) é ajustado; se o
usuário desfizer o ajuste, o mesmo estado não é ajustado de novo."""
from __future__ import annotations

import copy
import logging

from PySide6.QtCore import QTimer

from . import host
from . import nivelar as N

log = logging.getLogger(__name__)


def _marca(v):
    if isinstance(v, float):
        return round(v, 0)
    if isinstance(v, (list, tuple)):
        return tuple(_marca(x) for x in v)
    if isinstance(v, dict):
        return tuple((k, _marca(v[k])) for k in sorted(v))
    return v


class Automatico:
    def __init__(self, sessao):
        self.s = sessao
        self.ligado = True
        self.inst = None
        self.cena = None
        self.vistos = set()
        self.timer = QTimer()
        self.timer.setSingleShot(True)
        self.timer.setInterval(450)
        self.timer.timeout.connect(self.processar)
        self.rodando = False

    def agendar(self, *_a):
        if not self.rodando:
            self.timer.start()

    def retrato(self):
        r = {}
        for _g, l in host.linhas_da_cena(self.s.scene):
            r[("L", l["tag"])] = _marca([l["pontos"], l.get("dn"), l.get("spec"), l.get("inicio"), l.get("fim")])
        for _g, e in host.equips_da_cena(self.s.scene):
            r[("E", e.get("tag"))] = _marca([e["x"], e["y"], e["z"], e["yaw"], e.get("dn_proc"), e.get("dn_aux")])
        return r

    def processar(self):
        try:
            atual = self.retrato()
            antes, self.inst = self.inst, atual
            carregou = antes is None or self.cena is not self.s.scene or (not antes and len(atual) > 2) or (
                bool(antes) and bool(atual) and not set(antes) & set(atual))
            self.cena = self.s.scene
            if carregou or not self.ligado:
                return
            mud = {k for k in atual if antes.get(k) != atual[k]}
            if any(k[0] == "E" for k in set(antes) - set(atual)):                # equipamento apagado
                mud |= {k for k in atual if k[0] == "L"}
            chave = hash(tuple(sorted(atual.items(), key=repr)))
            if not mud or chave in self.vistos:
                return
            self.vistos.add(chave)
            self.ajustar(mud)
        except Exception:  # noqa: BLE001
            log.exception("tubulação: ajuste automático")

    def ajustar(self, alvo=None):
        """Nivela e adapta. ``alvo``: {("L"|"E", tag)} que mudou; None = o desenho todo."""
        s = self.s
        linhas = host.linhas_da_cena(s.scene)
        equips = host.equips_da_cena(s.scene)
        tags_l = None if alvo is None else {t for k, t in alvo if k == "L"}
        tags_e = None if alvo is None else {t for k, t in alvo if k == "E"}
        por_tag = {l["tag"]: l for _g, l in linhas}
        escolhidos = []
        for _g, e in equips:
            lig = {t for t, _lado, _b in N._ligacoes(e, por_tag)}
            if alvo is None or e.get("tag") in tags_e or lig & tags_l:
                escolhidos.append(e)
                if tags_l is not None:
                    tags_l |= lig
        planta = {}
        mov, novas, notas = N.nivelar(escolhidos, [l for _g, l in linhas], s.piso_sob, planta)
        cmds, eqs = [], []
        for g, e in equips:
            e = copy.deepcopy(e)
            dz = mov.get(e.get("tag"))
            xy = planta.get(e.get("tag"))
            if dz or xy:
                e["x"], e["y"] = e["x"] + (xy or (0, 0))[0], e["y"] + (xy or (0, 0))[1]
                e["z"] += dz or 0.0
                e["ped"] = s.altura_base(e)
                p = host.partes_eq(e)
                cmds.append(host.cmd_rebuild(g, p, selecionar=False))
                e = p["ext"][host.KEY]["eq"]
                eqs.append(e)
        trocadas = {}
        for g, d in linhas:
            if not (tags_l is None or d["tag"] in tags_l or d["tag"] in novas):
                continue
            l = copy.deepcopy(novas.get(d["tag"], d))
            p = s.partes_linha(l, g, eqs, trocadas)
            if _marca(l) != _marca(d):
                trocadas[d["tag"]] = l
                cmds.append(host.cmd_rebuild(g, p, selecionar=False))
                notas += list(s.notas_adaptacao)
        if cmds:
            self.rodando = True
            try:
                erro = host.executar(s.viewport, host.cmd_varios(cmds))
            finally:
                self.rodando = False
            if erro:
                s.erro(erro)
                return 0
            self.inst = self.retrato()
            self.vistos.add(hash(tuple(sorted(self.inst.items(), key=repr))))
            s.atualizar()
        if notas:
            s.flash("Ajuste automático (Ctrl+Z desfaz): " + " ".join(dict.fromkeys(notas))[:400], 9000)
        return len(cmds)
