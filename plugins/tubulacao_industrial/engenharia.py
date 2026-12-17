"""Engenharia de tubulação (Python puro, sem bpy e sem Qt) — arquivo COMPARTILHADO.

Esta mesma cópia vive no add-on do Blender (piping_tools/engenharia.py) e no plugin do
IngeTrazo (tubulacao_industrial/engenharia.py). Não importe nada específico de um programa aqui.

Unidades: comprimentos em mm (salvo indicação), pressão em bar (manométrica), temperatura em °C,
tensão em MPa, vazão em m³/h, massa em kg.

AVISO: tabelas de material e de classe de pressão são valores de REFERÊNCIA para pré-projeto
(ASME B31.3 Tab. A-1, ASME B16.5 Tab. 2-1.1, Crane TP-410, API 520). Confirme na norma vigente
antes de emitir para construção. Podem ser substituídas por um JSON do usuário (ver
``carregar_tabelas_usuario``).
"""
from __future__ import annotations

import json
import math

G = 9.80665

# ----------------------------------------------------------------------------- materiais
# Tensão admissível S (MPa) a (°C, MPa). Referência B31.3 Tab. A-1 (tubo sem costura).
# E = fator de qualidade da junta (Tab. A-1B); fam = ferrítico ("fer") ou austenítico ("aus").
MATERIAIS = {
    "A106-B": dict(nome="ASTM A106 Gr.B (aço-carbono, sem costura)", fam="fer", E=1.0, tmin=-29,
                   tmax=427, alfa="carbono", Eang=203000.0, ST=138.0,
                   S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 138.0), (260, 138.0),
                      (316, 138.0), (343, 138.0), (371, 138.0), (399, 130.0), (427, 119.0)]),
    "A53-B": dict(nome="ASTM A53 Gr.B (aço-carbono, sem costura)", fam="fer", E=1.0, tmin=-29,
                  tmax=427, alfa="carbono", Eang=203000.0, ST=138.0,
                  S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 138.0), (260, 138.0),
                     (316, 138.0), (343, 138.0), (371, 138.0), (399, 130.0), (427, 119.0)]),
    "A53-B-ERW": dict(nome="ASTM A53 Gr.B ERW (com costura)", fam="fer", E=0.85, tmin=-29,
                      tmax=427, alfa="carbono", Eang=203000.0, ST=138.0,
                      S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 138.0), (260, 138.0),
                         (316, 138.0), (343, 138.0), (371, 138.0), (399, 130.0), (427, 119.0)]),
    "A333-6": dict(nome="ASTM A333 Gr.6 (aço-carbono p/ baixa temperatura)", fam="fer", E=1.0,
                   tmin=-46, tmax=371, alfa="carbono", Eang=203000.0, ST=138.0,
                   S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 138.0), (260, 138.0),
                      (316, 138.0), (343, 138.0), (371, 138.0)]),
    "A312-TP304": dict(nome="ASTM A312 TP304 (inox austenítico)", fam="aus", E=1.0, tmin=-198,
                       tmax=538, alfa="inox", Eang=195000.0, ST=138.0,
                       S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 130.0), (260, 121.0),
                          (316, 113.0), (371, 109.0), (427, 105.0), (482, 102.0), (538, 98.0)]),
    "A312-TP316": dict(nome="ASTM A312 TP316 (inox austenítico)", fam="aus", E=1.0, tmin=-198,
                       tmax=538, alfa="inox", Eang=195000.0, ST=138.0,
                       S=[(38, 138.0), (93, 138.0), (149, 138.0), (204, 133.0), (260, 124.0),
                          (316, 117.0), (371, 114.0), (427, 111.0), (482, 109.0), (538, 107.0)]),
}

# Materiais por componente conforme a família do tubo (aço-carbono / inox austenítico)
MAT_COMP = {
    "fer": dict(tubo="A106 Gr.B", conexao="A234 WPB", flange="A105", valvula="A216 WCB",
                parafuso="A193 B7 / A194 2H", junta="ESPIRALADA 304+GRAFITE"),
    "aus": dict(tubo="A312 TP304", conexao="A403 WP304", flange="A182 F304", valvula="A351 CF8",
                parafuso="A193 B8 / A194 8", junta="ESPIRALADA 304+GRAFITE"),
}
TUBO_MAT = {"A106-B": "A106 Gr.B", "A53-B": "A53 Gr.B", "A53-B-ERW": "A53 Gr.B ERW",
            "A333-6": "A333 Gr.6", "A312-TP304": "A312 TP304", "A312-TP316": "A312 TP316"}

# coeficiente médio de dilatação térmica (µm/m/°C) entre 20 °C e T
ALFA = {"carbono": [(20, 11.5), (100, 12.0), (200, 12.6), (300, 13.1), (400, 13.6), (500, 14.0)],
        "inox": [(20, 16.0), (100, 16.6), (200, 17.1), (300, 17.5), (400, 17.9), (500, 18.2)],
        "pvc": [(20, 70.0), (60, 70.0)], "pead": [(20, 200.0), (60, 200.0)]}

# Classes de pressão ASME B16.5, grupo de material 1.1 (A105 / A216 WCB), bar a (°C, bar)
_TC = [38, 50, 100, 150, 200, 250, 300, 325, 350, 375, 400, 425, 450, 475, 500]
_PT = {
    "150": [19.6, 19.2, 17.7, 15.8, 13.8, 12.1, 10.2, 9.3, 8.4, 7.4, 6.5, 5.5, 4.6, 3.7, 2.8],
    "300": [51.1, 50.1, 46.6, 45.1, 43.8, 41.9, 39.8, 38.7, 37.6, 36.4, 34.7, 28.8, 23.0, 17.4, 11.8],
    "600": [102.1, 100.2, 93.2, 90.2, 87.6, 83.9, 79.6, 77.4, 75.1, 72.7, 69.4, 57.7, 46.0, 34.9, 23.5],
    "900": [153.2, 150.4, 139.8, 135.2, 131.4, 125.8, 119.5, 116.1, 112.7, 109.1, 104.2, 86.5, 69.0, 52.3, 35.3],
    "1500": [255.3, 250.6, 233.0, 225.4, 219.0, 209.7, 199.1, 193.6, 187.8, 181.8, 173.6, 144.2, 115.0, 87.2, 58.8],
}
PT_RATING = {k: list(zip(_TC, v)) for k, v in _PT.items()}

# Leq/D (Crane TP-410) para acessórios e fT (turbulência plena) por NPS
LEQ_D = {"ELBOW90": 14, "ELBOW90_SR": 30, "ELBOW45": 16, "TEE_RUN": 20, "TEE_BRANCH": 60,
         "GATE": 8, "GLOBE": 340, "BALL": 3, "CHECK": 100, "BUTTERFLY": 45, "STRAINER": 250,
         "REDUCER": 8}
K_DIRETO = {"ENTRADA": 0.5, "SAIDA": 1.0}
FT = {"1/2": 0.027, "3/4": 0.025, "1": 0.023, "1-1/4": 0.022, "1-1/2": 0.021, "2": 0.019,
      "2-1/2": 0.018, "3": 0.018, "4": 0.017, "5": 0.016, "6": 0.015, "8": 0.014, "10": 0.014,
      "12": 0.013, "14": 0.013, "16": 0.013, "18": 0.012, "20": 0.012, "24": 0.012}

# faixas usuais de velocidade (m/s) — referência de projeto
VELOCIDADE = {"liquido_recalque": (1.5, 3.0), "liquido_succao": (0.6, 1.5),
              "agua_geral": (1.0, 3.0), "gas": (10.0, 30.0), "vapor_saturado": (15.0, 40.0),
              "vapor_superaquecido": (30.0, 60.0), "bifasico": (3.0, 15.0)}

FLUIDOS = {  # rho kg/m³, mu cP (20 °C)
    "agua": (998.0, 1.0), "oleo_diesel": (840.0, 3.0), "oleo_lubrificante": (880.0, 60.0),
    "gasolina": (740.0, 0.6), "etanol": (789.0, 1.2), "agua_do_mar": (1025.0, 1.1),
    "glicol_50": (1070.0, 4.5)}

RUGOSIDADE = {"aco_carbono_novo": 0.046, "aco_carbono_usado": 0.15, "inox": 0.015,
              "pvc": 0.0015, "ferro_fundido": 0.26, "concreto": 1.0}


def carregar_tabelas_usuario(caminho: str):
    """Mescla um JSON do usuário: {"materiais": {...}, "pt_rating": {"150": [[t, bar]...]}}."""
    with open(caminho, encoding="utf-8") as f:
        d = json.load(f)
    for k, v in (d.get("materiais") or {}).items():
        base = dict(MATERIAIS.get(k, {}))
        base.update(v)
        MATERIAIS[k] = base
    for k, v in (d.get("pt_rating") or {}).items():
        PT_RATING[k] = [(float(a), float(b)) for a, b in v]


def interp(tabela, x, extrapolar=False):
    """Interpolação linear em [(x, y)...] crescente. Fora da faixa: None (ou extremo)."""
    if not tabela:
        return None
    if x < tabela[0][0]:
        return tabela[0][1]  # abaixo do primeiro ponto vale o patamar inicial
    if x > tabela[-1][0]:
        return tabela[-1][1] if extrapolar else None
    for (x0, y0), (x1, y1) in zip(tabela, tabela[1:]):
        if x0 <= x <= x1:
            return y0 if x1 == x0 else y0 + (y1 - y0) * (x - x0) / (x1 - x0)
    return tabela[-1][1]


def tensao_admissivel(mat: str, T: float):
    """S(T) em MPa, ou None se T fora da faixa do material."""
    return interp(MATERIAIS[mat]["S"], T)


# ----------------------------------------------------------------------------- espessura B31.3
def coef_Y(fam: str, T: float) -> float:
    """Coeficiente Y de B31.3 Tab. 304.1.1 (aços)."""
    if fam == "aus":
        return 0.4 if T <= 566 else (0.5 if T <= 593 else 0.7)
    return 0.4 if T <= 482 else (0.5 if T <= 510 else 0.7)


def espessura_b31_3(P_bar, D, S, E=1.0, W=1.0, Y=0.4, c=0.0, tol_fab=0.125):
    """ASME B31.3 §304.1.2 eq. (3a): t = P·D / (2·(S·E·W + P·Y)).

    P_bar manométrica de projeto; D diâmetro EXTERNO (mm); S em MPa; c = sobreespessura
    (corrosão + rosca + erosão); tol_fab = tolerância de fabricação (0,125 = 12,5 %).
    Devolve dict: t (pressão), tm (t + c), t_nom_min (tm / (1 − tol)) e avisos.
    """
    P = P_bar / 10.0
    t = P * D / (2.0 * (S * E * W + P * Y))
    tm = t + c
    av = []
    if t >= D / 6.0:
        av.append("t ≥ D/6: a equação 3a não vale; use §304.1.2(b) ou análise específica.")
    return dict(t=t, tm=tm, t_nom_min=tm / (1.0 - tol_fab), avisos=av)


def pressao_maxima(t_nom, D, S, E=1.0, W=1.0, Y=0.4, c=0.0, tol_fab=0.125):
    """Pressão máxima admissível (bar) de um tubo de espessura nominal t_nom (mm)."""
    te = t_nom * (1.0 - tol_fab) - c
    if te <= 0:
        return 0.0
    return 10.0 * 2.0 * S * E * W * te / (D - 2.0 * Y * te)


def escolher_espessura(t_nom_min, opcoes):
    """Menor espessura >= t_nom_min. ``opcoes`` = {schedule: espessura_mm}. -> (sched, esp) | None."""
    ok = sorted(((v, k != "STD", k) for k, v in opcoes.items() if v >= t_nom_min - 1e-9))
    return (ok[0][2], ok[0][0]) if ok else None


def pressao_teste(P_bar, S_T, S_amb):
    """Teste hidrostático B31.3 §345.4.2: PT = 1,5·P·(S_teste/S_projeto), razão limitada a 6,5."""
    r = min(S_amb / S_T, 6.5) if S_T else 1.0
    return 1.5 * P_bar * r


def pt_rating(classe: str, T: float):
    """Pressão admissível do flange (bar) na classe e temperatura (grupo 1.1), ou None."""
    return interp(PT_RATING[classe], T)


def classe_minima(P_bar, T):
    """Menor classe 150…1500 que atende P a T; None se nenhuma."""
    for c in ("150", "300", "600", "900", "1500"):
        p = pt_rating(c, T)
        if p is not None and p >= P_bar:
            return c
    return None


# ----------------------------------------------------------------------------- pesos / áreas
def kg_m_aco(od, t):
    return 0.02466 * (od - t) * t


def kg_m_agua(id_mm, rho=998.0):
    return rho * math.pi / 4.0 * (id_mm / 1000.0) ** 2


def isolamento(od, esp, rho=130.0):
    """Isolamento cilíndrico: (m³ por m de tubo, kg/m, área externa m²/m)."""
    D1 = (od + 2 * esp) / 1000.0
    v = math.pi / 4.0 * (D1 ** 2 - (od / 1000.0) ** 2)
    return v, v * rho, math.pi * D1


def area_pintura(od):
    """Área externa m² por metro de tubo."""
    return math.pi * od / 1000.0


# ----------------------------------------------------------------------------- hidráulica
def fator_atrito(Re, D_mm, rug_mm=0.046):
    """Fator de Darcy: 64/Re (laminar), Swamee-Jain (turbulento), interpolado em 2300–4000."""
    if Re <= 0:
        return 0.0
    eps = rug_mm / D_mm

    def turb(re):
        return 0.25 / math.log10(eps / 3.7 + 5.74 / re ** 0.9) ** 2
    if Re < 2300:
        return 64.0 / Re
    if Re > 4000:
        return turb(Re)
    w = (Re - 2300.0) / 1700.0
    return (1 - w) * (64.0 / 2300.0) + w * turb(4000.0)


def K_acessorio(tipo, nps, n=1):
    """Coeficiente K de um acessório (Crane): K = fT·Leq/D, ou K direto (entrada/saída)."""
    if tipo in K_DIRETO:
        return K_DIRETO[tipo] * n
    return FT.get(nps, 0.018) * LEQ_D[tipo] * n


def hidraulica(Q_m3h, D_int, L_m, rho=998.0, mu_cP=1.0, rug_mm=0.046, K_total=0.0, dz_m=0.0):
    """Darcy-Weisbach. Devolve v (m/s), Re, f, regime e quedas de pressão (bar).

    dz_m = elevação do ponto final menos o inicial (positivo sobe → perde pressão estática).
    """
    d = D_int / 1000.0
    A = math.pi / 4.0 * d * d
    Q = Q_m3h / 3600.0
    v = Q / A
    mu = mu_cP / 1000.0
    Re = rho * v * d / mu if mu > 0 else 0.0
    f = fator_atrito(Re, D_int, rug_mm)
    dp_f = f * (L_m / d) * rho * v * v / 2.0 / 1e5
    dp_k = K_total * rho * v * v / 2.0 / 1e5
    dp_z = rho * G * dz_m / 1e5
    regime = "laminar" if Re < 2300 else ("transição" if Re < 4000 else "turbulento")
    return dict(v=v, Re=Re, f=f, regime=regime, dp_atrito=dp_f, dp_acessorios=dp_k, dp_estatica=dp_z,
                dp_total=dp_f + dp_k + dp_z, dp_100m=(dp_f / L_m * 100.0 if L_m else 0.0),
                carga_m=(dp_f + dp_k) * 1e5 / (rho * G))


def hazen_williams(Q_m3h, D_int, L_m, C=120.0):
    """Perda de carga (m.c.a.) por Hazen-Williams, só para água."""
    Q = Q_m3h / 3600.0
    d = D_int / 1000.0
    return 10.67 * L_m * Q ** 1.852 / (C ** 1.852 * d ** 4.87)


def diametro_para_velocidade(Q_m3h, v_alvo):
    """Diâmetro interno (mm) para a vazão e velocidade alvo."""
    return 1000.0 * math.sqrt(4.0 * (Q_m3h / 3600.0) / (math.pi * v_alvo))


def escolher_dn(D_int_min, opcoes):
    """Menor opção com diâmetro interno >= D_int_min. ``opcoes`` = [(rotulo, id_mm)]."""
    ok = sorted((d, r) for r, d in opcoes if d >= D_int_min)
    return (ok[0][1], ok[0][0]) if ok else None


def npsha(P_abs_bar, Pv_bar, rho, z_m, hf_m):
    """NPSH disponível (m): (Pabs − Pv)/(ρ·g) + z (nível acima do bocal) − perdas na sucção."""
    return (P_abs_bar - Pv_bar) * 1e5 / (rho * G) + z_m - hf_m


def avaliar_velocidade(v, servico="agua_geral"):
    lo, hi = VELOCIDADE[servico]
    if v < lo:
        return "baixa (< %.1f m/s): risco de sedimentação / sobredimensionado" % lo
    if v > hi:
        return "alta (> %.1f m/s): ruído, erosão e perda de carga elevados" % hi
    return "dentro da faixa usual (%.1f–%.1f m/s)" % (lo, hi)


# ----------------------------------------------------------------------------- dilatação / flexibilidade
def alfa_medio(tipo, T):
    return interp(ALFA[tipo], T, extrapolar=True) * 1e-6


def dilatacao_livre(L_mm, T_proj, T_inst=20.0, tipo="carbono"):
    """Dilatação livre (mm) de um trecho de comprimento L (mm)."""
    return alfa_medio(tipo, T_proj) * L_mm * (T_proj - T_inst)


def kellogg(D, y, L_m, U_m, SA, Ea):
    """Critério ASME B31.3 §319.4.1 (eq. 16), SI: D·y/(L−U)² ≤ 208000·SA/Ea.

    D e y em mm, L e U em m, SA e Ea em MPa. Devolve (índice, limite, ok)."""
    den = max((L_m - U_m) ** 2, 1e-9)
    ind = D * y / den
    lim = 208000.0 * SA / Ea
    return ind, lim, ind <= lim


def flexibilidade_linha(pontos_mm, T_proj, D, mat="A106-B", T_inst=20.0):
    """Verificação simplificada de flexibilidade de uma linha entre dois ancoramentos.

    Válida só para sistema de 2 ancoramentos, mesmo DN e sem restrições intermediárias.
    Devolve dict com y, U, L, índice, limite e veredito. Caso reprovado ou duvidoso: usar
    CAESAR II / AutoPIPE."""
    m = MATERIAIS[mat]
    tipo = m["alfa"]
    P0, P1 = pontos_mm[0], pontos_mm[-1]
    d = [abs(P1[i] - P0[i]) for i in range(3)]
    a = alfa_medio(tipo, T_proj) * (T_proj - T_inst)
    dx = [a * c for c in d]
    y = math.sqrt(sum(c * c for c in dx))
    U = math.sqrt(sum(c * c for c in d)) / 1000.0
    L = sum(math.dist(pontos_mm[i], pontos_mm[i + 1]) for i in range(len(pontos_mm) - 1)) / 1000.0
    Sc = interp(m["S"], 20.0)
    Sh = tensao_admissivel(mat, T_proj) or Sc
    SA = 1.25 * Sc + 0.25 * Sh
    ind, lim, ok = kellogg(D, y, L, U, SA, m["Eang"])
    reto = (L - U) < 0.01 * max(U, 1.0)       # sem mudança de direção: o critério de Kellogg não se aplica
    if reto:
        ind, ok = float("inf"), y < 3.0       # dilatação desprezível (< 3 mm) dispensa lira ou junta
    return dict(y=y, U=U, L=L, SA=SA, indice=ind, limite=lim, ok=ok, reto=reto,
                dilatacao_axial=dx, forca_ancoragem_n=None)


# ----------------------------------------------------------------------------- spools / soldas
def dividir_spools(pecas, comp_max=6000.0, peso_max=None, cortar_tubos=True, no_inicial=1):
    """Divide a sequência de peças de UMA linha em spools.

    pecas = [dict(id, kind, length, peso, a, b)]; devolve (spools, soldas_campo) em que
    spools = [dict(no, ids, comprimento, peso)] e soldas_campo = índices (posição na sequência
    resultante) entre spools vizinhos. Tubos maiores que o limite são cortados (copiados com
    ``id`` sufixado). Flanges e juntas ficam no mesmo spool do tubo a que pertencem."""
    saida, spools = [], []
    atual = dict(no=no_inicial, ids=[], comprimento=0.0, peso=0.0)
    for p in pecas:
        p = dict(p)
        while True:
            estoura = atual["ids"] and (atual["comprimento"] + p["length"] > comp_max + 1e-6 or
                                        (peso_max and atual["peso"] + p["peso"] > peso_max + 1e-6))
            if not estoura:
                break
            if p["kind"] == "PIPE" and cortar_tubos:
                livre = comp_max - atual["comprimento"]
                if peso_max and p["length"] > 0:
                    livre = min(livre, p["length"] * max(peso_max - atual["peso"], 0.0) / p["peso"]
                                if p["peso"] > 0 else livre)
                if livre >= 50.0 and livre < p["length"]:
                    fr = livre / p["length"]
                    p1, p2 = dict(p), dict(p)
                    p1["id"], p2["id"] = "%s.a" % p["id"], "%s.b" % p["id"]
                    p1["length"], p2["length"] = livre, p["length"] - livre
                    p1["peso"], p2["peso"] = p["peso"] * fr, p["peso"] * (1 - fr)
                    if p.get("a") is not None and p.get("b") is not None:
                        m = tuple(p["a"][i] + (p["b"][i] - p["a"][i]) * fr for i in range(3))
                        p1["b"], p2["a"] = m, m
                    atual["ids"].append(p1["id"])
                    atual["comprimento"] += p1["length"]
                    atual["peso"] += p1["peso"]
                    saida.append(p1)
                    p = p2
            spools.append(atual)
            atual = dict(no=no_inicial + len(spools), ids=[], comprimento=0.0, peso=0.0)
        atual["ids"].append(p["id"])
        atual["comprimento"] += p["length"]
        atual["peso"] += p["peso"]
        saida.append(p)
    if atual["ids"]:
        spools.append(atual)
    soldas, pos, ids_por_spool = [], 0, []
    for sp in spools:
        pos += len(sp["ids"])
        ids_por_spool.append(pos)
    soldas = ids_por_spool[:-1]
    return spools, soldas, saida


def verificar_soldas(pecas, esp_nom, dist_min=None):
    """Regras de boa prática: tubo entre soldas ≥ max(3·t, 50 mm). ``pecas`` = [dict(id, kind, length)]."""
    lim = dist_min or max(50.0, 3.0 * esp_nom)
    avisos = []
    for p in pecas:
        if p["kind"] == "PIPE" and p["length"] < lim - 1e-6:
            avisos.append("tubo %s com %.0f mm entre soldas (mínimo recomendado %.0f mm)"
                          % (p["id"], p["length"], lim))
    return avisos


# ----------------------------------------------------------------------------- relatório
def calcular_linha(par: dict) -> dict:
    """Memória de cálculo de uma linha.

    par: P (bar g), T (°C), D (mm ext.), mat (chave de MATERIAIS), c (mm), t_nom (mm, espessura
    escolhida) ou opcoes_esp {sched: mm}, classe ("150"...), Q (m³/h), rho, mu, L (m),
    K (soma), dz (m), rug, pontos (mm) p/ flexibilidade, isolamento esp (mm)."""
    m = MATERIAIS[par["mat"]]
    T = par["T"]
    out = dict(avisos=[], entrada=dict(par))
    S = tensao_admissivel(par["mat"], T)
    if S is None:
        out["avisos"].append("Temperatura %.0f °C fora da faixa do material %s (%d a %d °C)."
                             % (T, par["mat"], m["tmin"], m["tmax"]))
        return out
    if T < m["tmin"]:
        out["avisos"].append("Temperatura abaixo do mínimo do material.")
    Y = coef_Y(m["fam"], T)
    E = par.get("E", m["E"])
    esp = espessura_b31_3(par["P"], par["D"], S, E=E, Y=Y, c=par.get("c", 0.0),
                          tol_fab=par.get("tol", 0.125))
    out.update(S=S, E=E, Y=Y, espessura=esp)
    out["avisos"] += esp["avisos"]
    t_nom = par.get("t_nom")
    if "opcoes_esp" in par:
        esc = escolher_espessura(esp["t_nom_min"], par["opcoes_esp"])
        out["escolhida"] = esc
        if esc is None:
            out["avisos"].append("Nenhum schedule disponível atende (t mín. nominal %.2f mm)."
                                 % esp["t_nom_min"])
        elif t_nom is None:
            t_nom = esc[1]
    if t_nom:
        pmax = pressao_maxima(t_nom, par["D"], S, E=E, Y=Y, c=par.get("c", 0.0),
                              tol_fab=par.get("tol", 0.125))
        out["P_max_tubo"] = pmax
        if pmax < par["P"]:
            out["avisos"].append("Espessura %.2f mm NÃO atende: P máx. %.1f bar < P projeto %.1f bar."
                                 % (t_nom, pmax, par["P"]))
    S_amb = tensao_admissivel(par["mat"], 38.0) or S
    out["P_teste"] = pressao_teste(par["P"], S, S_amb)
    cl = par.get("classe")
    if cl:
        pr = pt_rating(cl, T)
        out["P_flange"] = pr
        if pr is None:
            out["avisos"].append("Classe %s sem valor tabelado a %.0f °C." % (cl, T))
        elif pr < par["P"]:
            out["avisos"].append("Classe %s (%.1f bar a %.0f °C) NÃO atende P = %.1f bar. Mínima: %s."
                                 % (cl, pr, T, par["P"], classe_minima(par["P"], T) or "acima de 1500"))
        elif out["P_teste"] > 1.5 * pr:
            out["avisos"].append("Pressão de teste %.1f bar excede 1,5× a do flange — limite o teste."
                                 % out["P_teste"])
    if par.get("Q"):
        idm = par["D"] - 2 * (t_nom or 0)
        h = hidraulica(par["Q"], idm, par.get("L", 100.0), par.get("rho", 998.0), par.get("mu", 1.0),
                       par.get("rug", 0.046), par.get("K", 0.0), par.get("dz", 0.0))
        out["hidraulica"] = h
        out["velocidade"] = avaliar_velocidade(h["v"], par.get("servico_v", "agua_geral"))
    if t_nom:
        kg = kg_m_aco(par["D"], t_nom)
        idm = par["D"] - 2 * t_nom
        out["kg_m"] = dict(tubo=kg, agua=kg_m_agua(idm, par.get("rho", 998.0)))
        if par.get("isol"):
            v, kgi, a = isolamento(par["D"], par["isol"], par.get("rho_isol", 130.0))
            out["kg_m"]["isolamento"] = kgi
            out["area_isol_m2_m"] = a
        out["area_pintura_m2_m"] = area_pintura(par["D"])
    if par.get("pontos") and len(par["pontos"]) >= 2:
        out["flex"] = flexibilidade_linha(par["pontos"], T, par["D"], par["mat"],
                                          par.get("T_inst", 20.0))
        fx = out["flex"]
        if not fx["ok"] and fx["reto"]:
            out["avisos"].append("Flexibilidade: trecho reto entre ancoragens com dilatação de %.1f mm — "
                                 "prever lira, junta de expansão ou mudança de direção." % fx["y"])
        elif not fx["ok"]:
            out["avisos"].append("Flexibilidade: índice %.1f > limite %.1f — analisar no CAESAR II "
                                 "ou acrescentar liras/mudanças de direção." % (fx["indice"], fx["limite"]))
    return out


def formatar_relatorio(r: dict, titulo="") -> str:
    """Texto da memória de cálculo (pt-BR)."""
    e = r["entrada"]
    L = []
    if titulo:
        L += [titulo, "=" * len(titulo)]
    L.append("Projeto: P = %.2f bar(g), T = %.0f °C, D ext. = %.1f mm, material %s"
             % (e["P"], e["T"], e["D"], e["mat"]))
    if "S" in r:
        esp = r["espessura"]
        L += ["", "1) Espessura de parede — ASME B31.3 §304.1.2",
              "   S = %.1f MPa   E = %.2f   Y = %.2f   c = %.2f mm" % (r["S"], r["E"], r["Y"], e.get("c", 0)),
              "   t (pressão)  = %.2f mm" % esp["t"],
              "   tm = t + c   = %.2f mm" % esp["tm"],
              "   t nominal mín. (tol. %.1f %%) = %.2f mm" % (100 * e.get("tol", 0.125), esp["t_nom_min"])]
        if r.get("escolhida"):
            L.append("   Schedule adotado: %s (%.2f mm)" % r["escolhida"])
        if "P_max_tubo" in r:
            L.append("   Pressão máxima do tubo adotado = %.1f bar" % r["P_max_tubo"])
        L += ["", "2) Teste hidrostático — §345.4.2", "   PT = %.1f bar" % r["P_teste"]]
        if r.get("P_flange") is not None:
            L += ["", "3) Classe de flange — ASME B16.5 (grupo 1.1)",
                  "   Classe %s admite %.1f bar a %.0f °C" % (e["classe"], r["P_flange"], e["T"])]
    if "hidraulica" in r:
        h = r["hidraulica"]
        L += ["", "4) Hidráulica (Darcy-Weisbach, Swamee-Jain)",
              "   v = %.2f m/s — %s" % (h["v"], r["velocidade"]),
              "   Re = %.0f (%s)   f = %.4f" % (h["Re"], h["regime"], h["f"]),
              "   ΔP atrito = %.3f bar (%.3f bar/100 m)   ΔP acessórios = %.3f bar"
              % (h["dp_atrito"], h["dp_100m"], h["dp_acessorios"]),
              "   ΔP estática = %.3f bar   ΔP TOTAL = %.3f bar (%.1f m.c.l.)"
              % (h["dp_estatica"], h["dp_total"], h["carga_m"])]
    if "kg_m" in r:
        k = r["kg_m"]
        L += ["", "5) Pesos e áreas (por metro)",
              "   tubo vazio %.2f kg/m · água %.2f kg/m%s · pintura %.3f m²/m"
              % (k["tubo"], k["agua"], (" · isolamento %.2f kg/m" % k["isolamento"]) if "isolamento" in k else "",
                 r["area_pintura_m2_m"])]
    if "flex" in r:
        f = r["flex"]
        L += ["", "6) Flexibilidade simplificada — B31.3 §319.4.1 (Kellogg)",
              "   y = %.1f mm  U = %.2f m  L = %.2f m  SA = %.0f MPa" % (f["y"], f["U"], f["L"], f["SA"]),
              ("   Trecho reto entre ancoragens: dilatação %.1f mm  →  %s" % (f["y"], "DESPREZÍVEL" if f["ok"] else "NÃO ATENDE")
               if f.get("reto") else
               "   D·y/(L−U)² = %.1f  ≤ limite %.1f  →  %s" % (f["indice"], f["limite"],
                                                               "ATENDE" if f["ok"] else "NÃO ATENDE"))]
    if r["avisos"]:
        L += ["", "AVISOS:"] + ["  ! " + a for a in r["avisos"]]
    L += ["", "Valores de referência para pré-projeto; confirme tensões e classes na norma vigente."]
    return "\n".join(L)


# ----------------------------------------------------------------------------- PCF (Isogen)
_CODIGOS_PCF = {"PIPE": "PIPE", "ELBOW": "ELBOW", "TEE": "TEE", "FLANGE": "FLANGE",
                "VALVE": "VALVE", "REDUCER": "REDUCER-CONCENTRIC", "REDUCER_ECC": "REDUCER-ECCENTRIC",
                "CAP": "CAP", "GASKET": "GASKET", "SUPPORT": "SUPPORT", "INSTR": "INSTRUMENT"}


def _pt(p, bore=None):
    s = "%.2f %.2f %.2f" % (p[0], p[1], p[2])
    return s + ((" %.2f" % bore) if bore is not None else "")


def escrever_pcf(itens, ref="L-101", spec="", extra=None, cabecalho=True) -> str:
    """Gera texto PCF (Piping Component File) para o Isogen / Smart Isometrics.

    itens = [dict(tipo, p1, p2, bore1, bore2, centro, ramal, bore_ramal, angulo, skey, desc, tag,
                  ecc, p)]; coordenadas e furos em mm. tipo em PIPE/ELBOW/TEE/FLANGE/VALVE/
    REDUCER/CAP/GASKET/SUPPORT. Formato conforme o manual do Isogen (campos mínimos)."""
    L = ["ISOGEN-FILES ISOGEN.FLS", "UNITS-BORE MM", "UNITS-CO-ORDS MM", "UNITS-WEIGHT KGS",
         "UNITS-BOLT-DIA MM", "UNITS-BOLT-LENGTH MM"] if cabecalho else []
    L.append("PIPELINE-REFERENCE %s" % ref)
    if spec:
        L.append("    PIPING-SPEC %s" % spec)
    for k, v in (extra or {}).items():
        L.append("    %s %s" % (k, v))
    for it in itens:
        t = it["tipo"]
        if t == "REDUCER" and it.get("ecc"):
            t = "REDUCER_ECC"
        L.append(_CODIGOS_PCF.get(t, t))
        if t == "SUPPORT":
            L.append("    CO-ORDS %s" % _pt(it["p1"]))
            L.append("    SKEY %s" % it.get("skey", "SU01"))
        else:
            L.append("    END-POINT %s" % _pt(it["p1"], it.get("bore1")))
            if it.get("p2") is not None:
                L.append("    END-POINT %s" % _pt(it["p2"], it.get("bore2", it.get("bore1"))))
            if t == "ELBOW":
                L.append("    CENTRE-POINT %s" % _pt(it["centro"]))
                L.append("    ANGLE %d" % int(round(it.get("angulo", 9000))))
            if t == "TEE":
                L.append("    CENTRE-POINT %s" % _pt(it["centro"]))
                L.append("    BRANCH1-POINT %s" % _pt(it["ramal"], it.get("bore_ramal")))
            if t == "VALVE":
                L.append("    SKEY %s" % it.get("skey", "VVFL"))
            if t == "FLANGE":
                L.append("    SKEY FLWN")
        if it.get("tag"):
            L.append("    COMPONENT-ATTRIBUTE97 %s" % it["tag"])
        if it.get("desc"):
            L.append("    ITEM-DESCRIPTION %s" % it["desc"])
    return "\n".join(L) + "\n"
