# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptação AUTOMÁTICA de diâmetros e ligações (Python puro, mm): quando a ponta de uma linha encontra um bocal,
outra linha ou um tronco de diâmetro diferente, a linha mantém o seu diâmetro nominal e recebe as peças
necessárias — redução(ões), flange na classe do bocal e junta de transição de material.

Peças criadas aqui são marcadas (``auto`` / ``kit_auto``) e refeitas a cada alteração. No início da linha o
diâmetro da ponta fica em ``dn_ini``; ``dn`` continua sendo o nominal."""
from __future__ import annotations

import copy

from . import juncoes as J
from . import modelo as M
from . import tabelas as T

TOL_OD = 1.5
RAZAO_MIN = 0.5            # redução única só até metade do diâmetro; salto maior leva reduções em série


def limpar(linha):
    """Cópia sem as peças de adaptação automáticas."""
    l = M.preencher(copy.deepcopy(linha))
    # reduções empilhadas no mesmo ponto são lixo de aplicações repetidas: saem todas e a adaptação recoloca uma
    lugar = [(it["seg"], it.get("para"), round(it["pos"])) if it["tipo"] == "REDUCER" else None for it in l["itens"]]
    l["itens"] = [it for it, k in zip(l["itens"], lugar) if not it.get("auto") and (k is None or lugar.count(k) == 1)]
    l.pop("dn_ini", None)
    for lado in l.pop("kit_auto", []):
        l.pop("kit_" + lado, None)
    return l


def tem_auto(l, lado):
    return any(it.get("auto") == lado for it in l.get("itens", [])) or lado in l.get("kit_auto", [])


def passos(spec, od_de, od_para):
    """[linhas de tabela] depois de ``od_de`` até a mais próxima de ``od_para``, sem salto além de RAZAO_MIN."""
    alvo = J._linha_de(spec, od_para)
    out, atual = [], od_de
    while min(atual, alvo["de"]) / max(atual, alvo["de"]) < RAZAO_MIN:
        meta = atual * 0.55 if alvo["de"] < atual else atual / 0.55
        r = J._linha_de(spec, meta)
        if abs(r["de"] - atual) < TOL_OD or r["id"] == alvo["id"]:
            break
        out.append(r["id"])
        atual = r["de"]
    return out + [alvo["id"]]


def _od(l, row):
    return M.dim(l, row)["od"]


def _cadeia(l, lado, od_alvo, succao, onde, notas):
    P = [tuple(p) for p in l["pontos"]]
    fim = lado == "fim"
    seg = len(P) - 2 if fim else 0
    atual = J.dim_ponta(l, lado)
    alvo = J._linha_de(l["spec"], od_alvo)
    if J.mesmo_diametro(alvo["de"], atual["od"]) or J.mesmo_diametro(od_alvo, atual["od"]):
        return
    if abs(alvo["de"] - od_alvo) > 0.12 * od_alvo:
        notas.append("%s: não há diâmetro próximo de %.0f mm neste material." % (onde, od_alvo))
        return
    if fim:
        linhas = passos(l["spec"], atual["od"], alvo["de"])
        pares = list(zip([atual["row"]] + linhas[:-1], linhas))             # (de, para) no sentido do fluxo
    else:
        linhas = passos(l["spec"], alvo["de"], atual["od"])
        linhas[-1] = atual["row"]
        pares = list(zip([alvo["id"]] + linhas[:-1], linhas))
    alturas = [M.red_h(l, M.dim(l, a), M.dim(l, b)) for a, b in pares]
    lo, hi = M.limites_trecho(l, seg)
    folga = 0.0
    if M.flangeavel(l) and l.get(lado) == "FLANGE":
        folga = M.flange_info(l, M.dim(l, alvo["id"]))["y"] + (M.GASKET if l.get("kit_" + lado) else 0.0)
    if sum(alturas) + folga > hi - lo + 0.5:
        notas.append("%s: trecho curto para %d redução(ões) (%.0f mm necessários, %.0f disponíveis). Alongue o trecho." %
                     (onde, len(pares), sum(alturas) + folga, hi - lo))
        return
    u = M.unit(M.sub(P[seg + 1], P[seg]))
    x = (hi - folga - sum(alturas)) if fim else (lo + folga)
    for (_de, para), h in zip(pares, alturas):
        l["itens"].append(dict(tipo="REDUCER", seg=seg, pos=x + h / 2.0, para=para, exc=abs(u[2]) < 0.5,
                               giro=0.0 if succao else 180.0, tag="", auto=lado))
        x += h
    if not fim:
        l["dn_ini"] = alvo["id"]
    notas.append("%s: %d redução(ões) automática(s) %s ↔ %s." % (onde, len(pares), atual["row"], alvo["id"]))


def _ponta(l, lado, equips, outras):
    """O que a ponta encontra: dict(od, onde, bocal|None, linha|None) ou None."""
    P = l["pontos"]
    p = tuple(P[0] if lado == "inicio" else P[-1])
    if lado == "inicio" and float(l.get("anexo_M") or 0) > 0:               # ramal: o que manda é o tronco
        for o in outras:
            if any(r.get("tag") == l["tag"] for r in o.get("ramais", [])):
                tronco = M.dim(o)
                if M.dim(l)["od"] > tronco["od"] + TOL_OD:
                    return dict(od=tronco["od"], onde="Derivação de %s" % o["tag"], bocal=None, linha=None, eq=None)
        return None
    for e in equips:
        for b in e.get("bocais", []):
            if M.vlen(M.sub(p, tuple(b["pos"]))) < J.TOL_BOCAL:
                return dict(od=b["de"], onde="%s bocal %s" % (e.get("tag") or e["tipo"], b["nome"]), bocal=b, linha=None,
                            eq=e)
    for o in outras:
        if len(o.get("pontos", [])) < 2:
            continue
        for lado_o, q in (("inicio", o["pontos"][0]), ("fim", o["pontos"][-1])):
            if lado_o == "inicio" and float(o.get("anexo_M") or 0) > 0:
                continue
            if M.vlen(M.sub(p, tuple(q))) <= J.TOL_JUNTA:
                if tem_auto(o, lado_o):                                     # a outra linha já faz a adaptação
                    return None
                return dict(od=J.dim_ponta(o, lado_o)["od"], onde="União com %s" % o["tag"], bocal=None, linha=o,
                            lado=lado_o, eq=None)
    return None


def adaptar(linha, equips=(), outras=()):
    """(linha adaptada, [notas]). ``equips`` com 'bocais' em coordenadas do desenho; ``outras`` = demais linhas."""
    l = limpar(linha)
    notas = []
    if len(l["pontos"]) < 2:
        return l, notas
    for lado in ("inicio", "fim"):
        c = _ponta(l, lado, equips, outras)
        if c is None:
            continue
        b, o = c["bocal"], c["linha"]
        if b is not None and M.flangeavel(l):
            l[lado] = "FLANGE"
            if b.get("classe") in T.CLASSES_FLANGE:
                l["flange"] = b["classe"]
        metal = "aço carbono"
        outro = J.grupo_mat(o) if o is not None else (metal if b is not None else None)
        meu = J.grupo_mat(l)
        precisa = outro is not None and meu != outro and (o is not None or meu not in (metal, "inox"))
        if precisa and not (o is not None and o.get("kit_" + c["lado"])) and not l.get("kit_" + lado):
            if M.flangeavel(l):
                kit = J.transicao(meu, outro)[0]
                l[lado], l["kit_" + lado] = "FLANGE", kit
                l.setdefault("kit_auto", []).append(lado)
                notas.append("%s: junta de transição (%s → %s)." % (c["onde"], meu, outro))
            else:
                notas.append("%s: %s não aceita flange: use o adaptador do fabricante." % (c["onde"], meu))
        succao = bool(c["eq"]) and str(c["eq"].get("tipo", "")).startswith("BOMBA") and b["nome"] == "N1"
        _cadeia(l, lado, c["od"], succao, c["onde"], notas)
    return l, notas


def com_reducoes(l, item, dn_peca):
    """Insere ``item`` (válvula ou instrumento em linha) no diâmetro ``dn_peca``, com redução antes e depois.
    Altera ``l``. ValueError se o trecho não comportar."""
    P = [tuple(p) for p in l["pontos"]]
    seg = item["seg"]
    base = M.dim(l)
    for r in sorted((r for r in l["itens"] if r["tipo"] == "REDUCER" and (r["seg"], r["pos"]) < (seg, item["pos"])),
                    key=lambda r: (r["seg"], r["pos"])):
        base = M.dim(l, r.get("para"))
    peca = M.dim(l, dn_peca)
    if abs(peca["od"] - base["od"]) <= TOL_OD:
        l["itens"].append(item)
        return
    if min(peca["od"], base["od"]) / max(peca["od"], base["od"]) < 0.3:
        raise ValueError("Salto de diâmetro grande demais para uma peça: reduza a linha antes.")
    h = M.red_h(l, base, peca)
    Lc = M.comprimento_item(dict(l, dn=dn_peca), peca, item)
    lo, hi = M.limites_trecho(l, seg)
    if 2 * h + Lc > hi - lo:
        raise ValueError("Trecho curto: a peça com as duas reduções precisa de %.0f mm." % (2 * h + Lc))
    pos = min(max(item["pos"], lo + h + Lc / 2), hi - h - Lc / 2)
    u = M.unit(M.sub(P[seg + 1], P[seg]))
    for p, para in ((pos - Lc / 2 - h / 2, peca["row"]), (pos + Lc / 2 + h / 2, base["row"])):
        l["itens"].append(dict(tipo="REDUCER", seg=seg, pos=p, para=para, exc=abs(u[2]) < 0.5, giro=180.0, tag=""))
    l["itens"].append(dict(item, pos=pos))
