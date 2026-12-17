# SPDX-License-Identifier: GPL-3.0-or-later
"""Consistência de juntas (inspirada no «data consistency check» do AVEVA E3D): eixos e ângulos, declividade,
uniões entre linhas, bocais, derivações e TRANSIÇÕES de diâmetro, classe, série e material — com solução aplicável.
Python puro (sem Qt), mm. Cada achado: (nivel, tag, chave, texto, acao|None); ``aplicar(linha, acao)`` devolve a
linha corrigida. Limites numéricos são de REFERÊNCIA: confirme na NBR / norma Petrobras vigente.
"""
from __future__ import annotations

import copy
import math

from . import modelo as M
from . import tabelas as T

TOL_JUNTA = 5.0          # mm: pontas a menos disso estão unidas
TOL_DESAL = 60.0         # mm: até aqui é uma união mal alinhada
TOL_BOCAL = 140.0

# declividade mínima (m/m) no sentido do fluxo: (valor, nível, fonte)
DECLIVE = {"PLUVIAL": (0.005, "erro", "NBR 10844"), "CONDENSADO": (0.005, "aviso", "prática de projeto"),
           "VAPOR": (0.0025, "aviso", "prática de projeto"), "AR_COMPRIMIDO": (0.005, "aviso", "prática de projeto")}

KITS = {"isolante": "KIT DE JUNTA ISOLANTE (junta, buchas, arruelas e parafusos) — metais dissimilares",
        "adaptador": "ADAPTADOR / FLANGE DE TRANSIÇÃO metal x plástico (junta de face plana e parafusos)",
        "transicao": "JUNTA DE TRANSIÇÃO entre materiais (flange compatível e parafusos)"}


def grupo_mat(l):
    f = T.ESPECS[l["spec"]]["familia"]
    return {"aco": "aço carbono", "aco_rosca": "aço carbono", "inox": "inox", "cobre": "cobre", "fofo": "ferro fundido",
            "fd": "ferro dúctil"}.get(f, "plástico " + f.upper())


def transicao(a, b):
    """Solução para a união de dois grupos de material diferentes: (kit, explicação)."""
    par = {a, b}
    if any(x.startswith("plástico") for x in par):
        if all(x.startswith("plástico") for x in par):
            return "transicao", "plásticos diferentes não se soldam nem colam entre si: união flangeada ou adaptador"
        return "adaptador", "metal x plástico: adaptador flangeado (colar/stub-end + flange solto) ou adaptador roscado"
    if "inox" in par or "cobre" in par:
        return "isolante", "par galvânico: kit de junta isolante ou união dielétrica (ou solda dissimilar qualificada)"
    return "transicao", "ferrosos diferentes: flange de transição compatível (face e furação)"


def _classe(l):
    p = str(l.get("flange", "")).split()
    try:
        return p[0], int(p[1])
    except (IndexError, ValueError):
        return None


def _ang(a, b):
    return math.degrees(math.acos(max(-1.0, min(1.0, M.dot(a, b)))))


def _pontas(l):
    P = [tuple(p) for p in l["pontos"]]
    out = [("fim", P[-1], M.unit(M.sub(P[-1], P[-2])))]
    if not l.get("anexo_M"):                                  # o início de um ramal pertence ao tê
        out.append(("inicio", P[0], M.unit(M.sub(P[0], P[1]))))
    return out


def _horizontal(u):
    return abs(u[2]) < 0.5


def mesmo_diametro(od_a, od_b):
    """Mesmo diâmetro nominal entre normas diferentes (ex.: 170 de ferro fundido x 168,3 de aço)."""
    return abs(od_a - od_b) <= max(1.5, 0.02 * max(od_a, od_b))


def dim_ponta(l, lado):
    """Dimensão efetiva na ponta (as reduções mudam o diâmetro no sentido do fluxo)."""
    reds = [it for it in l.get("itens", []) if it["tipo"] == "REDUCER" and it.get("para")]
    if lado == "fim" and reds:
        return M.dim(l, max(reds, key=lambda it: (it["seg"], it["pos"]))["para"])
    if lado == "fim":
        return M.dim(l, None if reds else l.get("dn_ini"))
    return M.dim(l, l.get("dn_ini"))


def _linha_de(spec, od):
    return min(T.ESPECS[spec]["rows"], key=lambda r: abs(r["de"] - od))


def _reducao(l, lado, od_alvo, u, succao=False):
    """Ação de redução na ponta ``lado`` da linha ``l`` até o diâmetro externo ``od_alvo``."""
    r = _linha_de(l["spec"], od_alvo)
    exc = _horizontal(u)
    giro = 0.0 if succao else 180.0                           # 0 = face plana em cima (sucção); 180 = em baixo
    txt = "redução %s até %s%s" % ("excêntrica" if exc else "concêntrica", r["id"],
                                   (", face plana EM CIMA (sucção de bomba: evita bolsa de ar)" if succao else
                                    ", face plana EM BAIXO (mantém a geratriz de apoio)") if exc else "")
    return txt, ("reducao", dict(lado=lado, para=r["id"], exc=exc, giro=giro))


def _eixos(ch, l, out):
    tag = l["tag"]
    P = [tuple(p) for p in l["pontos"]]
    aco = T.ESPECS[l["spec"]]["familia"] in ("aco", "inox")
    gravidade = l.get("servico") in ("ESGOTO", "ESG_PVC", "PLUVIAL")
    for k in range(1, len(P) - 1):
        a, b = M.unit(M.sub(P[k], P[k - 1])), M.unit(M.sub(P[k + 1], P[k]))
        th = _ang(a, b)
        if th < 1.0:
            continue
        if th > 91.0:
            out.append(("erro", tag, ch, "Vértice %d: mudança de direção de %.0f° (> 90°): use duas curvas." % (k + 1, th),
                        None))
        elif gravidade and _horizontal(a) and _horizontal(b) and th > 46.0:
            out.append(("aviso", tag, ch, "Vértice %d: curva de %.0f° em trecho horizontal de gravidade — NBR 8160 admite "
                        "peças de até 45°. Solução: duas curvas de 45°." % (k + 1, th), ("dois45", dict(k=k))))
        elif abs(th - 90.0) > 1.0 and abs(th - 45.0) > 1.0:
            out.append(("aviso", tag, ch, "Vértice %d: ângulo de %.1f° não é conexão padrão (45°/90°)%s." % (
                k + 1, th, ": curva cortada de 90° (B16.9) ou em gomos" if aco else ": não há peça comercial"), None))


ENTERRADAS = ("GAS_PEAD", "ADUTORA", "SANEAMENTO_PEAD", "ESGOTO", "ESG_PVC", "PLUVIAL")


def _nivel_zero(ch, l, out):
    """Tubo com a geratriz inferior abaixo do nível 0 (aviso; só informação nos serviços normalmente enterrados)."""
    P = l["pontos"]
    r = M.dim(l)["od"] / 2.0
    ruins = [k + 1 for k in range(len(P) - 1) if min(P[k][2], P[k + 1][2]) - r < -1.0]
    if ruins:
        fundo = r - min(p[2] for p in P)
        out.append(("info" if l.get("servico") in ENTERRADAS else "aviso", l["tag"], ch, "Tubo abaixo do nível 0 em até "
                    "%.0f mm (geratriz inferior), trecho(s) %s: se não for linha enterrada, suba os pontos." % (
                        fundo, ", ".join(map(str, ruins))), None))


def _declive(ch, l, out):
    if l.get("servico") in ("ESGOTO", "ESG_PVC"):
        i_min, nivel, fonte = (0.02 if M.dim(l)["dn"] <= 75 else 0.01), "erro", "NBR 8160"
    elif l.get("servico") in DECLIVE:
        i_min, nivel, fonte = DECLIVE[l["servico"]]
    else:
        return
    ruins = []
    P = l["pontos"]
    for k in range(len(P) - 1):
        h = math.hypot(P[k + 1][0] - P[k][0], P[k + 1][1] - P[k][1])
        dz = (P[k + 1][2] - P[k][2]) * M.sentido(l)
        if h > 50 and abs(dz) < h and -dz / h < i_min - 1e-5:
            ruins.append("trecho %d: %.2f %%%s" % (k + 1, -dz / h * 100, " (CONTRA o fluxo)" if dz > 1 else ""))
    if ruins:
        out.append((nivel, l["tag"], ch, "Declividade abaixo de %.2f %% (%s) — %s. Solução: aplicar a declividade mínima "
                    "no sentido do fluxo (os pontos a jusante descem)." % (i_min * 100, fonte, "; ".join(ruins)),
                    ("declive", dict(i=i_min))))


def _unioes(pares, out):
    pts = [(ch, l, lado, p, u) for ch, l in pares for lado, p, u in _pontas(l)]
    for n, (c1, l1, s1, p1, u1) in enumerate(pts):
        for c2, l2, s2, p2, u2 in pts[n + 1:]:
            dist = M.vlen(M.sub(p1, p2))
            if c1 == c2 or dist > TOL_DESAL:
                continue
            par = "%s ↔ %s" % (l1["tag"], l2["tag"])
            if dist > TOL_JUNTA:
                out.append(("erro", l2["tag"], c2, "%s: pontas desalinhadas em %.0f mm. Solução: levar a ponta até a outra."
                            % (par, dist), ("alinhar", dict(lado=s2, p=list(p1)))))
            th = _ang(u1, M.mul(u2, -1.0))
            if th > 1.0:
                out.append(("aviso", l1["tag"], c1, "%s: os eixos se encontram a %.0f° sem curva: una as linhas ou insira "
                            "a curva." % (par, th), None))
            for ch, l, lado in ((c1, l1, s1), (c2, l2, s2)):
                if lado == "fim" and l.get("fim") == "TAMPAO":
                    out.append(("erro", l["tag"], ch, "%s: há um tampão na ponta unida. Solução: abrir a ponta." % par,
                                ("extremidade", dict(lado=lado, v="LIVRE"))))
            d1, d2 = dim_ponta(l1, s1), dim_ponta(l2, s2)
            g1, g2 = grupo_mat(l1), grupo_mat(l2)
            f1, f2 = M.flangeavel(l1), M.flangeavel(l2)
            # lado em que a solução é aplicada: o metálico flangeável
            alvo = (c1, l1, s1, u1, d1, d2) if (f1 and (not f2 or not g1.startswith("plástico"))) else (c2, l2, s2, u2, d2, d1)
            if g1 != g2 and not (l1.get("kit_" + s1) or l2.get("kit_" + s2)):
                kit, porque = transicao(g1, g2)
                pode = M.flangeavel(alvo[1])
                out.append(("erro", alvo[1]["tag"], alvo[0], "%s: transição de material %s → %s. %s%s." % (
                    par, g1, g2, "Solução: " if pode else "Solução manual: ", porque),
                    ("kit", dict(lado=alvo[2], kit=kit)) if pode else None))
            elif g1 == g2 and l1["spec"] != l2["spec"]:
                out.append(("aviso", l1["tag"], c1, "%s: mudança de especificação (%s → %s): confirme ligação e pressão." % (
                    par, T.ESPECS[l1["spec"]]["nome"], T.ESPECS[l2["spec"]]["nome"]), None))
            if not mesmo_diametro(d1["od"], d2["od"]):
                big = (c1, l1, s1, u1, d2) if d1["od"] > d2["od"] else (c2, l2, s2, u2, d1)
                txt, acao = _reducao(big[1], big[2], big[4]["od"], big[3])
                out.append(("erro", big[1]["tag"], big[0], "%s: diâmetros diferentes (%.1f x %.1f mm). Solução: %s." % (
                    par, d1["od"], d2["od"], txt), acao))
            elif g1 == g2 and g1 in ("aço carbono", "inox") and abs(d1["wt"] - d2["wt"]) > 1.5:
                out.append(("aviso", l1["tag"], c1, "%s: espessuras %.1f x %.1f mm: bisel interno de transição "
                            "(ASME B16.25 / B31.3)." % (par, d1["wt"], d2["wt"]), None))
            k1, k2 = _classe(l1), _classe(l2)
            if f1 and f2 and k1 and k2 and k1 != k2:
                if k1[0] == k2[0]:
                    low = (c1, l1, s1) if k1[1] < k2[1] else (c2, l2, s2)
                    alta = "%s %d" % (k1[0], max(k1[1], k2[1]))
                    out.append(("erro", low[1]["tag"], low[0], "%s: quebra de especificação — flanges %s %d x %s %d não "
                                "se acoplam. Solução: levar %s para %s (a classe maior governa)." % (
                                    par, k1[0], k1[1], k2[0], k2[1], low[1]["tag"], alta),
                                ("classe", dict(lado=low[2], v=alta))))
                else:
                    out.append(("erro", l1["tag"], c1, "%s: furação ASME x PN incompatível: padronize ou use peça de "
                                "transição ASME/PN." % par, None))


def _bocais(pares, equips, out):
    for ch, l in pares:
        for lado, p, u in _pontas(l):
            d = dim_ponta(l, lado)
            achados = [(M.vlen(M.sub(p, tuple(b["pos"]))), e, b) for _c, e in equips for b in e.get("bocais", [])]
            if not achados:
                continue
            dist, e, b = min(achados, key=lambda a: a[0])
            if dist > TOL_BOCAL:
                continue
            tag, onde = l["tag"], "%s bocal %s" % (e["tag"], b["nome"])
            if dist > TOL_JUNTA:
                out.append(("erro", tag, ch, "Ponta a %.0f mm do %s. Solução: encostar no bocal." % (dist, onde),
                            ("alinhar", dict(lado=lado, p=list(b["pos"])))))
            th = _ang(u, M.mul(tuple(b["dir"]), -1.0))
            if th > 3.0:
                out.append(("erro", tag, ch, "Eixo da linha a %.0f° do eixo do %s: acrescente trecho reto alinhado." % (
                    th, onde), None))
            if not mesmo_diametro(d["od"], b["de"]) and _linha_de(l["spec"], b["de"])["id"] == d["row"]:
                out.append(("info", tag, ch, "%s: %.0f x %.1f mm é o diâmetro mais próximo neste material: use junta de "
                            "transição do fabricante." % (onde, d["od"], b["de"]), None))
            elif not mesmo_diametro(d["od"], b["de"]):
                succao = str(e.get("tipo", "")).startswith("BOMBA") and b["nome"] == "N1"
                txt, acao = _reducao(l, lado, b["de"], u, succao)
                out.append(("erro", tag, ch, "%s: linha %.1f mm x bocal %.1f mm. Solução: %s." % (onde, d["od"], b["de"], txt),
                            acao))
            if M.flangeavel(l):
                if b.get("classe") in T.CLASSES_FLANGE and b["classe"] != l.get("flange"):
                    out.append(("erro", tag, ch, "%s: flange %s x bocal %s. Solução: adotar a classe do bocal." % (
                        onde, l.get("flange"), b["classe"]), ("classe", dict(lado=lado, v=b["classe"]))))
                elif l.get(lado) != "FLANGE":
                    out.append(("aviso", tag, ch, "%s: ponta sem flange. Solução: flangear." % onde,
                                ("extremidade", dict(lado=lado, v="FLANGE"))))


def _derivacoes(pares, out):
    por_tag = {l["tag"]: (ch, l) for ch, l in pares}
    for ch, l in pares:
        P = [tuple(p) for p in l["pontos"]]
        for r in l.get("ramais", []):
            if r["seg"] >= len(P) - 1:
                continue
            th = _ang(M.unit(M.sub(P[r["seg"] + 1], P[r["seg"]])), M.unit(tuple(r["dir"])))
            if abs(th - 90) > 2 and abs(th - 45) > 2 and abs(th - 135) > 2:
                out.append(("aviso", l["tag"], ch, "Derivação a %.0f°: fora de 90°/45° exige boca de lobo ou lateral "
                            "especial com reforço." % th, None))
            if r.get("tag") in por_tag:
                c2, f = por_tag[r["tag"]]
                if dim_ponta(f, "inicio")["od"] > M.dim(l)["od"] + 1.5:
                    out.append(("erro", f["tag"], c2, "Derivação maior que o tronco %s." % l["tag"], None))
                if grupo_mat(f) != grupo_mat(l):
                    out.append(("erro", f["tag"], c2, "Derivação de %s em tronco de %s (%s): %s — flange na derivação." % (
                        grupo_mat(f), grupo_mat(l), l["tag"], transicao(grupo_mat(f), grupo_mat(l))[1]), None))


def verificar(pares, equips=()):
    """pares = [(chave, linha)], equips = [(chave, equipamento com bocais)]."""
    pares = [(c, M.preencher(copy.deepcopy(l))) for c, l in pares if len(l.get("pontos", [])) >= 2]
    out = []
    for ch, l in pares:
        _eixos(ch, l, out)
        _nivel_zero(ch, l, out)
        _declive(ch, l, out)
    _unioes(pares, out)
    _bocais(pares, list(equips), out)
    _derivacoes(pares, out)
    return out


def _afastar_reducao(l, lado):
    """Flange maior ou junta nova na ponta: empurra a redução encostada para não sobrepor."""
    if l.get(lado) != "FLANGE" or not M.flangeavel(l):
        return
    fim = lado == "fim"
    P = [tuple(p) for p in l["pontos"]]
    seg = len(P) - 2 if fim else 0
    reds = [it for it in l["itens"] if it["tipo"] == "REDUCER" and it["seg"] == seg]
    if not reds:
        return
    r = (max if fim else min)(reds, key=lambda it: it["pos"])
    d = dim_ponta(l, lado)
    outro = M.dim(l, r.get("para")) if not fim else M.dim(l)
    preciso = M.red_h(l, outro, M.dim(l, r.get("para"))) / 2.0 + M.flange_info(l, d)["y"]
    preciso += M.GASKET if l.get("kit_" + lado) else 0.0
    L = M.vlen(M.sub(P[seg + 1], P[seg]))
    r["pos"] = min(r["pos"], L - preciso) if fim else max(r["pos"], preciso)


def aplicar(linha, acao):
    """Cópia da linha com a solução aplicada. ValueError se não couber."""
    l = M.preencher(copy.deepcopy(linha))
    nome, a = acao
    P = [list(map(float, p)) for p in l["pontos"]]
    l["pontos"] = P
    if nome == "alinhar":
        P[0 if a["lado"] == "inicio" else -1] = list(a["p"])
    elif nome == "extremidade":
        l[a["lado"]] = a["v"]
        _afastar_reducao(l, a["lado"])
    elif nome == "classe":
        l["flange"] = a["v"]        # shortcut: a classe vale para a linha toda; classe por ponta quando houver spec break interno
        l[a["lado"]] = "FLANGE"
        _afastar_reducao(l, a["lado"])
    elif nome == "kit":
        l[a["lado"]] = "FLANGE"
        l["kit_" + a["lado"]] = a["kit"]
        _afastar_reducao(l, a["lado"])
    elif nome == "declive":
        for k in range(len(P) - 1):
            h = math.hypot(P[k + 1][0] - P[k][0], P[k + 1][1] - P[k][1])
            s = M.sentido(l)                       # linha invertida: sobe o lado a montante (os pontos seguintes)
            dz = (P[k + 1][2] - P[k][2]) * s
            if h > 50 and abs(dz) < h and -dz / h < a["i"] - 1e-5:
                desce = (-a["i"] * h - dz) * s
                for q in P[k + 1:]:
                    q[2] += desce
    elif nome == "dois45":
        k = a["k"]
        u, v = M.unit(M.sub(tuple(P[k]), tuple(P[k - 1]))), M.unit(M.sub(tuple(P[k + 1]), tuple(P[k])))
        La, Lb = M.vlen(M.sub(tuple(P[k]), tuple(P[k - 1]))), M.vlen(M.sub(tuple(P[k + 1]), tuple(P[k])))
        e = min(max(3.0 * M.dim(l)["od"], 200.0), 0.4 * La, 0.4 * Lb)
        P[k:k + 1] = [list(M.sub(tuple(P[k]), M.mul(u, e))), list(M.add(tuple(P[k]), M.mul(v, e)))]
        for it in list(l.get("itens", [])) + list(l.get("ramais", [])):
            if it["seg"] == k - 1:
                it["pos"] = min(it["pos"], La - e)
            elif it["seg"] >= k:
                if it["seg"] == k:
                    it["pos"] = max(0.0, it["pos"] - e)
                it["seg"] += 1
    elif nome == "reducao":
        fim = a["lado"] == "fim"
        seg = len(P) - 2 if fim else 0
        d = dim_ponta(l, a["lado"])
        h = M.red_h(l, d, M.dim(l, a["para"]))
        folga = h / 2.0                       # redução soldada direto na flange: sem toco de tubo
        if M.flangeavel(l) and l.get(a["lado"]) == "FLANGE":
            folga += M.flange_info(l, d if not fim else M.dim(l, a["para"]))["y"]
            folga += M.GASKET if l.get("kit_" + a["lado"]) else 0.0
        lo, hi = M.limites_trecho(l, seg)
        pos = hi - folga if fim else lo + folga
        if not lo + h / 2.0 - 0.01 <= pos <= hi - h / 2.0 + 0.01:
            raise ValueError("O trecho da ponta é curto demais para a redução (%.0f mm)." % h)
        item = dict(tipo="REDUCER", seg=seg, pos=pos, para=a["para"], exc=a["exc"], giro=a["giro"], tag="")
        if not fim:
            if any(it["tipo"] == "REDUCER" for it in l["itens"]):
                raise ValueError("A linha já tem redução: ajuste o diâmetro inicial pelo editor.")
            item["para"], l["dn"] = l["dn"], a["para"]
        l["itens"].append(item)
    else:
        raise ValueError("Solução desconhecida: %s" % nome)
    return l
