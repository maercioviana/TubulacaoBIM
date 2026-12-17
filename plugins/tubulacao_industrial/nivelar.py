# SPDX-License-Identifier: GPL-3.0-or-later
"""Nivelamento das conexões tubulação ↔ equipamento (Python puro, mm).

1º ajusta a ALTURA DO EQUIPAMENTO para o bocal ficar na cota do trecho que chega (o pedestal cobre o vão até o piso);
2º quando isso não é possível (equipamento teria de entrar no piso, ou várias ligações em cotas diferentes), cria um
DESVIO EM Z na tubulação junto ao bocal: duas curvas de 90° com trecho vertical, ou duas de 45° para desníveis
pequenos. Antes do desvio, a própria corrida da tubulação muda de cota se um trecho vertical puder absorver a diferença.
Os EIXOS têm de coincidir: erro em planta e falta de reta (proximidade) são resolvidos afastando o equipamento."""
from __future__ import annotations

import copy
import math

from . import adaptar as A
from . import juncoes as J
from . import modelo as M

ALCANCE_PLANTA = 300.0      # ponta a menos disso do bocal, em planta, é uma ligação
ALCANCE_Z = 5000.0
TRECHO = 120.0              # reta mínima entre o bocal e o desvio


def _inverter(l):
    """A mesma linha escrita do fim para o início (para tratar a ponta inicial como final)."""
    r = copy.deepcopy(l)
    P = [tuple(p) for p in l["pontos"]]
    n = len(P) - 1
    r["pontos"] = [list(p) for p in reversed(P)]
    for it in r["itens"] + r.get("ramais", []):
        i = it["seg"]
        if i < n:
            it["pos"] = M.vlen(M.sub(P[i + 1], P[i])) - it["pos"]
            it["seg"] = n - 1 - i
    r["fluxo_inv"] = not l.get("fluxo_inv")                # o fluxo físico continua o mesmo
    for it in r["itens"]:
        if it.get("giro"):
            it["giro"] = (-it["giro"]) % 360.0             # o giro é medido em torno do eixo, que virou
    r["inicio"], r["fim"] = l.get("fim", "LIVRE"), l.get("inicio", "LIVRE")
    ki, kf = l.get("kit_inicio"), l.get("kit_fim")
    for k in ("kit_inicio", "kit_fim"):
        r.pop(k, None)
    if kf:
        r["kit_inicio"] = kf
    if ki:
        r["kit_fim"] = ki
    return r


def _ligacoes(eq, linhas):
    """[(tag, lado, bocal)] das pontas que chegam a este equipamento."""
    out = []
    for tag, l in linhas.items():
        for lado, i, j in (("inicio", 0, 1), ("fim", -1, -2)):
            if lado == "inicio" and float(l.get("anexo_M") or 0) > 0:
                continue
            p, q = l["pontos"][i], l["pontos"][j]
            achou = [(math.hypot(p[0] - b["pos"][0], p[1] - b["pos"][1]) + abs(p[2] - b["pos"][2]) * 0.01, b)
                     for b in eq.get("bocais", [])
                     if math.hypot(p[0] - b["pos"][0], p[1] - b["pos"][1]) <= ALCANCE_PLANTA
                     and abs(q[2] - b["pos"][2]) <= ALCANCE_Z]
            if achou:
                b = min(achou, key=lambda a: a[0])[1]
                horizontal = abs(b["dir"][2]) < 0.5
                chega = math.hypot(p[0] - q[0], p[1] - q[1]) > abs(p[2] - q[2])         # trecho mais horizontal
                if horizontal == chega:
                    out.append((tag, lado, b))
    return out


def _minimos(l):
    d = M.dim(l)
    t90 = M.tangente(l, d, math.pi / 2)
    t45 = M.tangente(l, d, math.pi / 4)
    tubo = max(50.0, 3.0 * d["wt"]) + 5.0                                  # menor peça de tubo entre as curvas
    return t90, t45, 2 * t90 + tubo, (2 * t45 + tubo) / math.sqrt(2.0)      # t90, t45, desnível mín. 90°, mín. 45°


def _reserva(l, bocal):
    """Reta necessária junto ao bocal para o flange e a(s) redução(ões) que a adaptação vai colocar."""
    row = J._linha_de(l["spec"], bocal.get("de") or M.dim(l)["od"])
    y = M.flange_info(l, M.dim(l, row["id"]))["y"] if M.flangeavel(l) else 0.0
    if abs(row["de"] - M.dim(l)["od"]) > A.TOL_OD:
        somas = []                                       # a ordem dos degraus depende da ponta: vale a mais longa
        for de, para in ((M.dim(l)["od"], row["de"]), (row["de"], M.dim(l)["od"])):
            ids = A.passos(l["spec"], de, para)
            ids = [J._linha_de(l["spec"], de)["id"]] + ids
            somas.append(sum(M.red_h(l, M.dim(l, a), M.dim(l, b)) for a, b in zip(ids, ids[1:])))
        y += max(somas)
    return max(TRECHO, y + max(50.0, 3.0 * M.dim(l)["wt"]) + 50.0)       # + tubo mínimo entre a curva e a peça


def _deslocar(r, d, j, minimo):
    """Translada de ``d`` o ponto ``j`` e os anteriores até um trecho paralelo a ``d`` absorver a diferença.
    Altera ``r`` e devolve True; sem trecho que absorva, não altera nada."""
    P = [list(map(float, p)) for p in r["pontos"]]
    for i in range(j, 0, -1):
        seg = M.sub(tuple(P[i]), tuple(P[i - 1]))
        P[i] = list(M.add(tuple(P[i]), d))
        if M.vlen(M.cross(seg, d)) <= 0.01 * M.vlen(seg) * M.vlen(d):
            novo = M.sub(tuple(P[i]), tuple(P[i - 1]))
            if M.dot(novo, seg) <= 0 or M.vlen(novo) < min(minimo, M.vlen(seg)):
                return False
            for it in r["itens"] + r.get("ramais", []):
                if it["seg"] == i - 1:
                    it["pos"] = min(it["pos"], max(M.vlen(novo) - 100.0, 0.0))
            r["pontos"] = P
            return True
    return False                                                    # chegaria à outra ponta: não arrasta a linha toda


def _chegada(l, lado, bocal):
    """(linha com a ligação no fim, (reta à frente do bocal, vetor lateral)) ou (linha, None) se não segue o eixo."""
    r = _inverter(l) if lado == "inicio" else copy.deepcopy(l)
    q, fim = r["pontos"][-2], r["pontos"][-1]
    a = M.unit((bocal["dir"][0], bocal["dir"][1], 0.0))
    s = (fim[0] - q[0], fim[1] - q[1], 0.0)
    if M.vlen(s) < 1.0 or -M.dot(M.unit(s), a) < 0.99:
        return r, None
    v = (q[0] - bocal["pos"][0], q[1] - bocal["pos"][1], 0.0)
    reta = M.dot(v, a)
    return r, (reta, M.sub(v, M.mul(a, reta)))


def _falta(r, bocal, desvio):
    """Reta mínima, à frente do bocal, para a ligação com ``desvio`` mm em Z."""
    t90, t45, min90, min45 = _minimos(r)
    reta = _reserva(r, bocal)
    d = abs(desvio)
    antes = t90 if len(r["pontos"]) > 2 else 0.0                        # curva já existente no início do trecho
    if d < 1.0:
        return antes + reta
    if d >= min90:
        return antes + 2 * t90 + reta + 55.0
    if d >= min45 - 0.5:
        return antes + 2 * t45 + reta + d + 55.0
    return 0.0


def _absorve(l, lado, dz):
    r = _inverter(l) if lado == "inicio" else copy.deepcopy(l)
    return _deslocar(r, (0.0, 0.0, dz), len(r["pontos"]) - 2, _minimos(r)[2])


def _ligar(l, lado, bocal, h, onde, notas):
    """Leva a ponta ``lado`` ao bocal; o trecho de chegada corre na cota ``h``. Devolve a linha."""
    inverteu = lado == "inicio"
    r, c = _chegada(l, lado, bocal)
    if c is None:
        notas.append("%s: o último trecho não segue o eixo do bocal." % onde)
        return l
    N = list(map(float, bocal["pos"]))
    n = len(r["pontos"])
    lateral = M.vlen(c[1])
    if lateral > 0.5:
        if not _deslocar(r, M.mul(c[1], -1.0), n - 2, _minimos(r)[2]):
            notas.append("%s: eixos fora %.0f mm em planta e a linha não tem trecho que absorva." % (onde, lateral))
            return l
        notas.append("%s: corrida deslocada %.0f mm em planta para o eixo do bocal." % (onde, lateral))
    desvio = r["pontos"][n - 2][2] - N[2] if abs(h - N[2]) >= 1.0 else 0.0
    if abs(desvio) >= 1.0 and _deslocar(r, (0.0, 0.0, -desvio), n - 2, _minimos(r)[2]):
        notas.append("%s: cota da tubulação ajustada em %+.0f mm." % (onde, -desvio))
        desvio = 0.0
    P = [list(map(float, p)) for p in r["pontos"]]
    q = P[-2]
    H = math.hypot(N[0] - q[0], N[1] - q[1])
    if abs(desvio) < 1.0:
        P[-1] = N
        q[2] = N[2]
    else:
        u = ((N[0] - q[0]) / H, (N[1] - q[1]) / H, 0.0)
        t90, t45, min90, min45 = _minimos(r)
        d = abs(desvio)
        falta = _falta(r, bocal, desvio)
        reta = _reserva(r, bocal)
        if d >= min90:
            a, hx, tipo = t90 + reta, 0.0, "90°"
        elif d >= min45 - 0.5:
            a, hx, tipo = t45 + reta, d, "45°"
        else:
            notas.append("%s: desnível de %.0f mm pequeno demais para curvas." % (onde, d))
            return l
        if H < falta - 0.5:
            notas.append("%s: trecho curto para o desvio em Z (%.0f mm necessários, %.0f disponíveis)." % (onde, falta, H))
            return l
        c2 = [N[0] - u[0] * a, N[1] - u[1] * a, N[2]]
        c1 = [c2[0] - u[0] * hx, c2[1] - u[1] * hx, h]
        seg = len(P) - 2
        resta = H - a - hx
        P[-1:] = [c1, c2, N]
        for it in r["itens"] + r.get("ramais", []):
            if it["seg"] == seg:
                it["pos"] = min(it["pos"], max(resta - t90 - 100.0, 0.0))
        notas.append("%s: desvio em Z de %.0f mm com duas curvas de %s." % (onde, d, tipo))
    r["pontos"] = P
    return _inverter(r) if inverteu else r


def _unir_linhas(L, equips, notas):
    """Pontas de duas linhas que se encontram em cotas diferentes: a linha que vai a um equipamento passa a correr na
    cota da outra (o desnível até o bocal é resolvido depois, no equipamento)."""
    no_eq = {(t, lado) for e in equips for t, lado, _b in _ligacoes(e, L)}
    for tb, b in L.items():
        for lado_b, i, j, outro in (("inicio", 0, 1, "fim"), ("fim", -1, -2, "inicio")):
            if (tb, outro) not in no_eq or (tb, lado_b) in no_eq:
                continue
            p, q = b["pontos"][i], b["pontos"][j]
            if abs(p[2] - q[2]) > 1.0:                              # só o trecho horizontal muda de cota
                continue
            for ta, a in L.items():
                if ta == tb:
                    continue
                for ia in (0, -1):
                    r = a["pontos"][ia]
                    if math.hypot(p[0] - r[0], p[1] - r[1]) <= 60.0 and 1.0 < abs(p[2] - r[2]) <= 500.0:
                        notas.append("%s ↔ %s: pontas em cotas diferentes (%.0f mm): %s passa à cota de %s." % (
                            ta, tb, abs(p[2] - r[2]), tb, ta))
                        b["pontos"][j] = [q[0], q[1], r[2]]
                        p = b["pontos"][i] = [float(c) for c in r]
                        q = b["pontos"][j]


def nivelar(equips, linhas, piso=lambda e: 0.0, planta=None):
    """equips: [dict com tag, z, bocais]; linhas: [dict]. -> ({tag equip: dz}, {tag linha: linha nova}, [notas]).
    ``planta`` (dict) recebe {tag equip: (dx, dy)} dos equipamentos alinhados/afastados em planta."""
    L = {l["tag"]: A.limpar(l) for l in linhas if len(l.get("pontos", [])) >= 2}
    original = copy.deepcopy(L)
    E = {e["tag"]: copy.deepcopy(e) for e in equips if e.get("tag")}
    movidos, notas = {}, []
    _unir_linhas(L, list(E.values()), notas)
    for tag_e in sorted(E, key=lambda t: len(_ligacoes(E[t], L))):
        eq = E[tag_e]
        lig = _ligacoes(eq, L)
        horiz = [(t, lado, b) for t, lado, b in lig if abs(b["dir"][2]) < 0.5]
        if not horiz:
            continue
        cota = {(t, lado): L[t]["pontos"][1 if lado == "inicio" else -2][2] for t, lado, _b in horiz}
        deltas = [(cota[(t, lado)] - b["pos"][2], M.dim(L[t])["od"], t, lado, b) for t, lado, b in horiz]
        # altura que nivela mais ligações; em empate, a de maior diâmetro
        melhor = max(deltas, key=lambda c: (sum(abs(c[0] - o[0]) < 1.0 for o in deltas), c[1]))
        dz = melhor[0]
        minimo = piso(eq) - eq["z"]
        if dz < minimo:
            dz = minimo                                    # não entra no piso: a diferença vira desvio na tubulação
        for _d, _od, t, lado, b in deltas:                 # desnível não construível: eleva um pouco mais
            r = cota[(t, lado)] - (b["pos"][2] + dz)
            _t90, _t45, _m90, m45 = _minimos(L[t])
            if 1.0 <= abs(r) < m45 and not _absorve(L[t], lado, -r):
                novo = cota[(t, lado)] - b["pos"][2] + m45
                if len(deltas) == 1 and novo >= minimo:
                    dz = novo
                    notas.append("%s: elevado para permitir o desvio com curvas de 45°." % tag_e)
        if dz < minimo:
            dz = minimo
        if abs(dz) >= 1.0:
            movidos[tag_e] = dz
            eq["z"] += dz
            for b in eq["bocais"]:
                b["pos"] = [b["pos"][0], b["pos"][1], b["pos"][2] + dz]
            notas.append("%s: altura ajustada em %+.0f mm (base a %.0f mm)." % (tag_e, dz, eq["z"]))
        mx = my = 0.0
        # 1º a ligação principal põe o equipamento no eixo do tubo; depois cada ligação curta o afasta o necessário
        for _d, _od, t, lado, b0 in sorted(deltas, key=lambda c: c[2:4] != melhor[2:4]):
            b = next(x for x in eq["bocais"] if x["nome"] == b0["nome"])
            r, c = _chegada(L[t], lado, b)
            if c is None:
                continue
            reta, lat = c
            v = lat if (t, lado) == melhor[2:4] else (0.0, 0.0, 0.0)
            h = cota[(t, lado)] - b["pos"][2]
            falta = _falta(r, b, 0.0 if abs(h) < 1.0 or _absorve(L[t], lado, -h) else h) - reta
            if falta > 0.5:
                a = M.unit((b["dir"][0], b["dir"][1], 0.0))
                v = M.sub(v, M.mul(a, math.ceil(falta)))
                notas.append("%s ↔ %s %s: equipamento afastado %.0f mm." % (t, tag_e, b["nome"], math.ceil(falta)))
            if M.vlen(v) > 0.5:
                mx, my = mx + v[0], my + v[1]
                for x in eq["bocais"]:
                    x["pos"] = [x["pos"][0] + v[0], x["pos"][1] + v[1], x["pos"][2]]
        if math.hypot(mx, my) > 0.5:
            if planta is not None:
                planta[tag_e] = (mx, my)
            notas.append("%s: movido %.0f mm em X e %.0f mm em Y." % (tag_e, mx, my))
        for t, lado, b0 in lig:
            b = next(x for x in eq["bocais"] if x["nome"] == b0["nome"])
            onde = "%s ↔ %s %s" % (t, tag_e, b["nome"])
            if abs(b["dir"][2]) < 0.5:
                L[t] = _ligar(L[t], lado, b, cota[(t, lado)], onde, notas)
            else:                                          # bocal vertical: o trecho vertical acompanha a altura
                r = _inverter(L[t]) if lado == "inicio" else copy.deepcopy(L[t])
                n = len(r["pontos"])
                p = r["pontos"][-1]
                if math.hypot(p[0] - b["pos"][0] + mx, p[1] - b["pos"][1] + my) < 5.0:     # estava no eixo antes de mover
                    for v in ((b["pos"][0] - p[0], 0.0, 0.0), (0.0, b["pos"][1] - p[1], 0.0)):
                        if M.vlen(v) > 0.5 and not _deslocar(r, v, n - 1, _minimos(r)[2]):
                            notas.append("%s: a linha não acompanha o equipamento em planta; ajuste o trecho." % onde)
                    L[t] = _inverter(r) if lado == "inicio" else r
                P = L[t]["pontos"]
                i, j = (0, 1) if lado == "inicio" else (-1, -2)
                if math.hypot(P[i][0] - b["pos"][0], P[i][1] - b["pos"][1]) < 5.0:
                    if (P[j][2] - b["pos"][2]) * b["dir"][2] > 100.0:
                        P[i] = [float(c) for c in b["pos"]]
                    else:
                        notas.append("%s: trecho vertical curto demais para a nova altura." % onde)
    return movidos, {t: l for t, l in L.items() if l["pontos"] != original[t]["pontos"]}, notas
