"""Moteur de calcul des dalots en béton armé selon la norme BAEL 91 (mod. 99)
et le Fascicule 61 Titre II (convois Bc, Bt, Br).

Méthodes implémentées :
- Dalot Simple (1 alvéole) : Formulaire des cadres simples de Kleinlogel
- Dalot Double (2 alvéoles) : Équation des trois moments (poutre continue à 2 travées)
- Dalot Triple (3 alvéoles) : Équation des trois moments (poutre continue à 3 travées)
- Dimensionnement BAEL 91 à l'ELS (FPP, FP, FTP) et vérification ELU.
"""

from dataclasses import dataclass, field
import math
from typing import Dict, List, Optional, Tuple


@dataclass
class Bael91Params:
    nb_alveoles: int = 1                # 1 = Simple, 2 = Double, 3 = Triple
    ouverture: float = 1.50             # L : ouverture libre d'une alvéole (m)
    hauteur: float = 1.50               # H : hauteur libre (gabarit) (m)
    ep_tablier: float = 0.20            # Epaisseur du tablier E1 (m)
    ep_radier: float = 0.20             # Epaisseur du radier E1 (m)
    ep_piedroit_ext: float = 0.20       # Epaisseur des piédroits extérieurs E2 (m)
    ep_piedroit_int: float = 0.20       # Epaisseur des piédroits centraux (m)

    # Remblai & sol
    hauteur_remblai: float = 1.00       # Hr (m)
    densite_remblai: float = 2.00       # gamma_r (t/m3)
    angle_frottement: float = 32.0      # phi (degrés) -> Ka = tan^2(pi/4 - phi/2)
    ka_manuel: Optional[float] = None   # Si renseigné, remplace Ka calculé par phi
    surcharge_remblai: float = 1.00     # q_remb (t/m2)

    # Chaussée & convois Fascicule 61-II
    largeur_roulante: float = 7.00      # Lr (m)
    classe_pont: int = 1                # 1ère ou 2ème classe
    coeff_bc: float = 1.10              # bc
    coeff_bt: float = 1.00              # bt

    # Matériaux BAEL 91
    fc28: float = 25.0                  # MPa
    fe: float = 400.0                   # MPa (FeE400 / FeE500)
    densite_beton: float = 2.50         # t/m3
    enrobage_cm: float = 3.0            # cm
    fissuration: str = "FTP"            # "FTP", "FP", "FPP" (défaut: FTP pour simple, FP pour double/triple)

    # Dalot biais
    est_biais: bool = False
    angle_biais_deg: float = 90.0           # Angle alpha entre axe dalot et axe route (30..90 deg)
    largeur_plateforme: float = 10.0        # Largeur totale de la route / plateforme (m)
    sens_ferraillage_biais: str = "ROUTE"   # "ROUTE" (parallèle route) ou "PIEDROIT" (perpendiculaire piédroits)


@dataclass
class SectionDesign:
    ensemble: str
    lieu: str
    moment_ser: float       # t.m/ml (valeur absolue)
    effort_normal: float    # t/ml
    as_calc: float          # cm2/ml
    as_min: float           # cm2/ml
    as_ret: float           # cm2/ml
    diam_mm: int
    espacement_cm: int
    choix_texte: str
    sigma_bc_calc: float    # MPa
    mrb_ser: float          # t.m/ml
    aciers_comprimes: bool


@dataclass
class LoadCaseRow:
    code: str
    label: str
    moments: Dict[str, float]
    efforts: Dict[str, float]


@dataclass
class Bael91Result:
    params: Bael91Params
    ka: float
    sigma1_terres: float = 0.0
    sigma2_terres: float = 0.0
    sigma_surch_terres: float = 0.0
    ft28: float = 0.0
    sigma_bc_adm: float = 0.0
    sigma_s_adm: float = 0.0
    fsu_elu: float = 0.0
    l_calc: float = 0.0
    h_calc: float = 0.0
    convoi_defavorable: str = "Bt"
    q_bc: float = 0.0
    q_bt: float = 0.0
    q_br: float = 0.0
    cas_charges: List[LoadCaseRow] = field(default_factory=list)
    combinaison_moments: Dict[str, float] = field(default_factory=dict)
    combinaison_efforts: Dict[str, float] = field(default_factory=dict)
    sections: List[SectionDesign] = field(default_factory=list)
    constantes: Dict[str, float] = field(default_factory=dict)
    tau_u_max: float = 0.0
    tau_u_lim: float = 0.0
    cisaillement_ok: bool = True
    note_calcul: str = ""

    # Résultats spécifiques Dalot Biais
    angle_biais_deg: float = 90.0
    ecart_normale_deg: float = 0.0
    ouverture_biaise: float = 0.0
    longueur_biaise: float = 0.0
    decalage_biseau: float = 0.0
    coeff_biais_moment: float = 1.0
    coeff_biais_coin_obtus: float = 1.0
    moment_torsion_max: float = 0.0


def _choisir_acier_ha(as_req: float) -> Tuple[int, int, str]:
    """Choisit un diamètre HA commercial et un espacement (en cm) pour as_req (cm2/ml)."""
    if as_req <= 0.01:
        return 10, 20, "HA 10, e = 20 cm"

    diams = [10, 12, 14, 16, 20, 25]
    for d in diams:
        aire = math.pi * (d / 10.0 / 2.0) ** 2  # cm2
        esp_exact = (aire * 100.0) / as_req
        if esp_exact >= 10.0:
            esp = int(min(25, math.floor(esp_exact)))
            return d, esp, f"HA {d}, e = {esp} cm"

    # Si espacement < 10 cm en 1 lit, accepter >= 8 cm avec gros diamètres
    for d in [14, 16, 20, 25]:
        aire = math.pi * (d / 10.0 / 2.0) ** 2
        esp_exact = (aire * 100.0) / as_req
        if esp_exact >= 8.0:
            esp = int(min(25, math.floor(esp_exact)))
            return d, esp, f"HA {d}, e = {esp} cm"

    # Si très forte section (> 61 cm2/ml), proposer 2 lits d'armatures
    for d in [16, 20, 25]:
        aire = math.pi * (d / 10.0 / 2.0) ** 2
        esp_exact = (2.0 * aire * 100.0) / as_req
        if esp_exact >= 8.0:
            esp = int(min(20, math.floor(esp_exact)))
            return d, esp, f"2x HA {d}, e = {esp} cm"

    return 25, 8, "2x HA 25, e = 8 cm"


def dimensionner_els_bael91(
    m_ser_tm: float,
    epaisseur_m: float,
    enrobage_cm: float,
    fc28: float,
    fe: float,
    sigma_bc_adm: float,
    sigma_s_adm: float,
    ft28: float,
    n_ser_t: float = 0.0,
) -> Tuple[float, float, float, float, float, bool]:
    """Dimensionnement d'une section rectangulaire (b = 1.00 m) à l'ELS selon BAEL 91.
    Prend en compte la flexion composée si n_ser_t > 0 (compression).

    Retourne: (as_calc_cm2, as_min_cm2, as_ret_cm2, mrb_ser_tm, sigma_bc_calc, aciers_comp)
    """
    b = 1.00
    c = enrobage_cm / 100.0
    d = max(0.05, epaisseur_m - c)
    d_prime = c

    # Moment en MN.m (1 t.m = 0.01 MN.m), Effort normal en MN (1 t = 0.01 MN)
    m_ser = abs(m_ser_tm) * 0.01
    n_ser = max(0.0, n_ser_t) * 0.01

    alpha = sigma_bc_adm / (sigma_bc_adm + sigma_s_adm / 15.0)
    y = alpha * d
    zb = d - y / 3.0
    mrb_ser = 0.5 * sigma_bc_adm * b * alpha * (1.0 - alpha / 3.0) * (d ** 2)  # MN.m

    # Condition de non-fragilité BAEL 91 : As_min = 0.23 * b * d * (ft28 / fe)
    as_min_cm2 = 0.23 * b * d * (ft28 / fe) * 10000.0

    # Flexion composée avec compression : si e0 <= h/6, section entièrement comprimée
    if n_ser > 0.0 and (m_ser / n_ser) <= (epaisseur_m / 6.0):
        sigma_bc_calc = (n_ser / (b * epaisseur_m)) + (6.0 * m_ser / (b * (epaisseur_m ** 2)))
        return 0.0, round(as_min_cm2, 2), round(as_min_cm2, 2), round(mrb_ser * 100.0, 3), round(sigma_bc_calc, 2), False

    # Moment ramené au centre de gravité des aciers tendus
    m_calc = m_ser + n_ser * (d - epaisseur_m / 2.0) if n_ser > 0.0 else m_ser
    aciers_comp = m_calc > mrb_ser
    if not aciers_comp:
        ast_m2 = m_calc / (sigma_s_adm * zb) if m_calc > 0 else 0.0
    else:
        ast_m2 = (mrb_ser / (sigma_s_adm * zb)) + ((m_calc - mrb_ser) / (sigma_s_adm * max(0.02, d - d_prime)))

    if n_ser > 0.0:
        ast_m2 = max(0.0, ast_m2 - n_ser / sigma_s_adm)

    ast_cm2 = ast_m2 * 10000.0
    as_ret = max(ast_cm2, as_min_cm2)

    # Contrainte béton estimée
    sigma_bc_calc = sigma_bc_adm * (m_calc / mrb_ser) if mrb_ser > 0 else 0.0
    return round(ast_cm2, 2), round(as_min_cm2, 2), round(as_ret, 2), round(mrb_ser * 100.0, 3), round(sigma_bc_calc, 2), aciers_comp


def dimensionner_elu_bael91(
    m_elu_tm: float,
    epaisseur_m: float,
    enrobage_cm: float,
    fc28: float,
    fsu_elu: float,
    n_elu_t: float = 0.0,
) -> float:
    """Dimensionnement d'une section rectangulaire (b = 1.00 m) à l'ELU selon BAEL 91.
    Retourne as_elu_cm2.
    """
    b = 1.00
    c = enrobage_cm / 100.0
    d = max(0.05, epaisseur_m - c)
    d_prime = c

    m_u = abs(m_elu_tm) * 0.01
    n_u = max(0.0, n_elu_t) * 0.01
    if m_u <= 0.0:
        return 0.0

    # Si entièrement comprimée (e0 <= h/6), pas d'acier tendu théorique
    if n_u > 0.0 and (m_u / n_u) <= (epaisseur_m / 6.0):
        return 0.0

    m_calc = m_u + n_u * (d - epaisseur_m / 2.0) if n_u > 0.0 else m_u
    fbu = 0.85 * fc28 / 1.50
    mu = m_calc / (b * (d ** 2) * fbu)
    mu_lim = 0.392  # Limite pivot A/B courante

    if mu <= mu_lim:
        alpha_u = 1.25 * (1.0 - math.sqrt(max(0.0, 1.0 - 2.0 * mu)))
        z_u = d * (1.0 - 0.4 * alpha_u)
        ast_m2 = m_calc / (fsu_elu * z_u) if z_u > 0 else 0.0
    else:
        m_lim = mu_lim * b * (d ** 2) * fbu
        alpha_lim = 1.25 * (1.0 - math.sqrt(1.0 - 2.0 * mu_lim))
        z_lim = d * (1.0 - 0.4 * alpha_lim)
        ast_m2 = (m_lim / (fsu_elu * z_lim)) + ((m_calc - m_lim) / (fsu_elu * max(0.02, d - d_prime)))

    if n_u > 0.0:
        ast_m2 = max(0.0, ast_m2 - n_u / fsu_elu)

    return round(ast_m2 * 10000.0, 2)


class Bael91Engine:
    """Moteur de calcul BAEL 91 complet pour dalots simples, doubles et triples."""

    @classmethod
    def calculer(cls, p: Bael91Params) -> Bael91Result:
        if p.ka_manuel is not None and p.ka_manuel > 0:
            ka = p.ka_manuel
        else:
            phi_rad = math.radians(p.angle_frottement)
            ka = math.tan(math.pi / 4.0 - phi_rad / 2.0) ** 2

        ft28 = 0.6 + 0.06 * p.fc28
        sigma_bc_adm = 0.60 * p.fc28
        fsu_elu = p.fe / 1.15

        # Contrainte limite acier à l'ELS selon fissuration (BAEL 91 art. A.4.5,3)
        sigma_fp = min((2.0 / 3.0) * p.fe, max(0.5 * p.fe, 110.0 * math.sqrt(1.6 * ft28)))
        if p.fissuration == "FTP":
            sigma_s_adm = min(0.50 * p.fe, 90.0 * math.sqrt(1.6 * ft28))
        elif p.fissuration == "FP":
            sigma_s_adm = sigma_fp
        else:
            sigma_s_adm = p.fe  # FPP : pas de limitation ELS

        # Diffusion routière sur tablier (Fascicule 61-II)
        hr = p.hauteur_remblai
        if hr >= 0.90:
            # Diffusion locale sous remblai >= 0.90 m (pas de majoration dynamique)
            q_bc = (12.0 / ((0.25 + 2.0 * hr) ** 2)) * p.coeff_bc
            q_bt = (16.0 / ((0.25 + 2.0 * hr) * (0.60 + 2.0 * hr))) * p.coeff_bt
        else:
            # Faible remblai (< 0.90 m) : diffusion sur l'emprise globale S_encomb (conforme note 2iE)
            # avec majoration dynamique delta
            l_ref = max(p.largeur_roulante, p.ouverture)
            g_ref = (p.densite_beton * p.ep_tablier + p.densite_remblai * hr) * p.largeur_roulante * p.ouverture
            delta_bc = 1.0 + 0.4 / (1.0 + 0.2 * l_ref) + 0.6 / (1.0 + 4.0 * g_ref / 48.0)
            # 1 file Bc = 24t -> 2 files = 48t ; 1 file Bt = 32t -> 2 files = 64t
            q_bc = (24.0 / ((1.50 + 2.0 * hr) * 5.50)) * p.coeff_bc * delta_bc
            q_bt = (32.0 / ((1.35 + 2.0 * hr) * 6.00)) * p.coeff_bt * delta_bc
        # Système Br : roue isolée de 10t sur (0.30 + 2*Hr)*(0.60 + 2*Hr)
        q_br = 10.0 / ((0.30 + 2.0 * hr) * (0.60 + 2.0 * hr))

        if p.nb_alveoles == 1:
            res = cls._calculer_simple(p, ka, ft28, sigma_bc_adm, sigma_s_adm, fsu_elu, q_bc, q_bt, q_br)
        else:
            res = cls._calculer_multiple(p, ka, ft28, sigma_bc_adm, sigma_s_adm, fsu_elu, q_bc, q_bt, q_br)

        if p.est_biais:
            cls._finaliser_biais(res, sigma_bc_adm, sigma_s_adm, ft28, fsu_elu)
        return res

    @classmethod
    def _calculer_simple(
        cls, p: Bael91Params, ka: float, ft28: float, sigma_bc_adm: float,
        sigma_s_adm: float, fsu_elu: float, q_bc: float, q_bt: float, q_br: float
    ) -> Bael91Result:
        l = p.ouverture + p.ep_piedroit_ext
        if p.est_biais and p.angle_biais_deg < 89.9 and p.sens_ferraillage_biais == "ROUTE":
            alpha_rad = math.radians(max(30.0, min(90.0, float(p.angle_biais_deg))))
            l = l / math.sin(alpha_rad)
        h = p.hauteur + (p.ep_tablier + p.ep_radier) / 2.0

        j1 = (1.0 * p.ep_radier ** 3) / 12.0
        j2 = (1.0 * p.ep_piedroit_ext ** 3) / 12.0
        j3 = (1.0 * p.ep_tablier ** 3) / 12.0

        k1 = j3 / j1
        k2 = (j3 / j2) * (h / l)
        K1 = 2.0 * k2 + 3.0
        K2 = 3.0 * k1 + 2.0 * k2
        K3 = 3.0 * k2 + 1.0 - k1 / 5.0
        K4 = 6.0 * k1 / 5.0 + 3.0 * k2
        F1 = 1.0 + K1 * K2 - (k2 ** 2)
        F2 = 1.0 + k1 + 6.0 * k2

        sigma1_t = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier / 2.0)
        sigma2_t = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier + p.hauteur + p.ep_radier / 2.0)
        sigma_st = ka * p.surcharge_remblai

        res = Bael91Result(
            params=p, ka=round(ka, 4),
            sigma1_terres=round(sigma1_t, 3),
            sigma2_terres=round(sigma2_t, 3),
            sigma_surch_terres=round(sigma_st, 3),
            ft28=round(ft28, 2),
            sigma_bc_adm=round(sigma_bc_adm, 2), sigma_s_adm=round(sigma_s_adm, 2),
            fsu_elu=round(fsu_elu, 2), l_calc=round(l, 3), h_calc=round(h, 3),
            convoi_defavorable="Bt" if q_bt >= q_bc else "Bc",
            q_bc=round(q_bc, 3), q_bt=round(q_bt, 3), q_br=round(q_br, 3),
            constantes={
                "k1": round(k1, 3), "k2": round(k2, 3),
                "K1": round(K1, 3), "K2": round(K2, 3),
                "K3": round(K3, 3), "K4": round(K4, 3),
                "F1": round(F1, 3), "F2": round(F2, 3),
            }
        )

        # 1. Charges permanentes au niveau du tablier (g1)
        g1 = p.densite_beton * p.ep_tablier + p.densite_remblai * p.hauteur_remblai
        ma1 = md1 = -g1 * (l ** 2) * (k1 * K1 - k2) / (4.0 * F1)
        mb1 = mc1 = -g1 * (l ** 2) * (K2 - k1 * k2) / (4.0 * F1)
        mbc1 = g1 * (l ** 2) / 8.0 + (mb1 + mc1) / 2.0
        mad1 = g1 * (l ** 2) / 8.0 + (ma1 + md1) / 2.0
        mab1 = (ma1 + mb1) / 2.0
        n1_1 = (mb1 - ma1) / h + (md1 - ma1) / l
        n3_1 = (mc1 - mb1) / l + (ma1 - mb1) / h
        n2_1 = g1 * l / 2.0 + (mc1 - mb1) / l + (ma1 - mb1) / h

        # 2. Poids mort des piédroits
        P = p.densite_beton * p.ep_piedroit_ext * h
        Rs = (2.0 * P) / l
        ma2 = md2 = -P * l * k1 * K1 / (2.0 * F1)
        mb2 = mc2 = P * l * k1 * k2 / (2.0 * F1)
        mbc2 = (mb2 + mc2) / 2.0
        mad2 = (ma2 + md2) / 2.0 + Rs * (l ** 2) / 8.0
        mab2 = (ma2 + mb2) / 2.0
        n1_2 = (3.0 * P * l * k1 * (1.0 + k2)) / (2.0 * h * F1)
        n3_2 = -n1_2
        n2_2 = P

        # 3. Poussée des terres
        sigma1 = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier / 2.0)
        sigma2 = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier + p.hauteur + p.ep_radier / 2.0)
        dsigma = sigma2 - sigma1
        ma3 = md3 = -(k2 * (k2 + 3.0) * sigma1 * h ** 2) / (4.0 * F1) - (k2 * (3.0 * k2 + 8.0) * dsigma * h ** 2) / (20.0 * F1)
        mb3 = mc3 = -(k2 * (3.0 * k1 + k2) * sigma1 * h ** 2) / (4.0 * F1) - (k2 * (7.0 * k1 + 2.0 * k2) * dsigma * h ** 2) / (20.0 * F1)
        mbc3 = (mb3 + mc3) / 2.0
        mad3 = (ma3 + md3) / 2.0
        mab3 = (ma3 + mb3) / 2.0 + dsigma * (h ** 2) / 12.0 + sigma1 * (h ** 2) / 8.0
        n1_3 = ((sigma1 + 2.0 * sigma2) * h) / 6.0 + (mb3 - ma3) / h + (md3 - ma3) / l
        n3_3 = ((2.0 * sigma1 + sigma2) * h) / 6.0 + (ma3 - mb3) / h + (mc3 - mb3) / l
        n2_3 = 0.0

        # 4. Convoi routier le plus défavorable (Bt vs Bc vs Br)
        q_rout = max(q_bc, q_bt)
        ma4 = md4 = -q_rout * (l ** 2) * (k1 * K1 - k2) / (4.0 * F1)
        mb4 = mc4 = -q_rout * (l ** 2) * (K2 - k1 * k2) / (4.0 * F1)
        mbc4 = q_rout * (l ** 2) / 8.0 + (mb4 + mc4) / 2.0
        mad4 = q_rout * (l ** 2) / 8.0 + (ma4 + md4) / 2.0
        mab4 = (ma4 + mb4) / 2.0
        n2_4 = q_rout * l / 2.0

        # Comparaison Br ponctuel
        mb_br = -q_br * l * (4.0 * k2 + 9.0) / (24.0 * (k2 ** 2 + 4.0 * k2 + 3.0))
        ma_br = -q_br * l * (k2 + 6.0) / (24.0 * (k2 ** 2 + 4.0 * k2 + 3.0))
        if abs(mb_br) > abs(mb4):
            res.convoi_defavorable = "Br"
            ma4 = md4 = ma_br
            mb4 = mc4 = mb_br
            mbc4 = q_br * l / 4.0 + mb_br
            mad4 = q_br * l / 8.0 + ma_br
            mab4 = (ma4 + mb4) / 2.0
            n2_4 = q_br / 2.0

        # 5. Surcharge routière sur remblai (q = surcharge_remblai)
        sigma_s = ka * p.surcharge_remblai
        ma7 = md7 = mb7 = mc7 = -sigma_s * (h ** 2) * (k2 * (k2 + 3.0)) / (4.0 * F1)
        mbc7 = (mb7 + mc7) / 2.0
        mad7 = (ma7 + md7) / 2.0
        mab7 = (ma7 + mb7) / 2.0 + sigma_s * (h ** 2) / 8.0
        n1_7 = n3_7 = sigma_s * h / 2.0

        def make_row(code, label, ma, mab, mb, mbc, mad, n1, n2, n3):
            return LoadCaseRow(
                code=code, label=label,
                moments={"MA": round(ma, 3), "M(A-B)": round(mab, 3), "MB": round(mb, 3),
                         "M(B-C)": round(mbc, 3), "MC": round(mb, 3), "M(A-D)": round(mad, 3), "MD": round(ma, 3)},
                efforts={"N1": round(n1, 3), "N2": round(n2, 3), "N2b": round(n2, 3), "N3": round(n3, 3)}
            )

        r1 = make_row("1", "Charges permanentes tablier", ma1, mab1, mb1, mbc1, mad1, n1_1, n2_1, n3_1)
        r2 = make_row("2", "Poids mort piédroits", ma2, mab2, mb2, mbc2, mad2, n1_2, n2_2, n3_2)
        r3 = make_row("3", "Poussée des terres", ma3, mab3, mb3, mbc3, mad3, n1_3, n2_3, n3_3)
        r4 = make_row("4", f"Convoi routier ({res.convoi_defavorable})", ma4, mab4, mb4, mbc4, mad4, 0.0, n2_4, 0.0)
        r7 = make_row("7", "Surcharge remblai", ma7, mab7, mb7, mbc7, mad7, n1_7, 0.0, n3_7)
        res.cas_charges = [r1, r2, r3, r4, r7]

        # Enveloppe ELS = max(|G + 1.2 r4|, |G + 1.2 (r4 + r7)|) et ELU = max(|1.35 G + 1.60 r4|, |1.35 G + 1.60 (r4 + r7)|)
        keys_m = ["MA", "M(A-B)", "MB", "M(B-C)", "MC", "M(A-D)", "MD"]
        elu_moments: Dict[str, float] = {}
        for k in keys_m:
            g_val = r1.moments[k] + r2.moments[k] + r3.moments[k]
            m_ser_sans = abs(g_val + 1.2 * r4.moments[k])
            m_ser_avec = abs(g_val + 1.2 * (r4.moments[k] + r7.moments[k]))
            res.combinaison_moments[k] = round(max(m_ser_sans, m_ser_avec), 3)

            m_elu_sans = abs(1.35 * g_val + 1.60 * r4.moments[k])
            m_elu_avec = abs(1.35 * g_val + 1.60 * (r4.moments[k] + r7.moments[k]))
            elu_moments[k] = round(max(m_elu_sans, m_elu_avec), 3)

        elu_efforts: Dict[str, float] = {}
        for k in ["N1", "N2", "N2b", "N3"]:
            g_val = r1.efforts[k] + r2.efforts[k] + r3.efforts[k]
            n_ser_sans = g_val + 1.2 * r4.efforts[k]
            n_ser_avec = g_val + 1.2 * (r4.efforts[k] + r7.efforts[k])
            res.combinaison_efforts[k] = round(max(n_ser_sans, n_ser_avec), 3)

            n_elu_sans = 1.35 * g_val + 1.60 * r4.efforts[k]
            n_elu_avec = 1.35 * g_val + 1.60 * (r4.efforts[k] + r7.efforts[k])
            elu_efforts[k] = round(max(n_elu_sans, n_elu_avec), 3)

        # Vérification de l'effort tranchant maximal (tablier vs piédroit)
        v_tab_g = g1 * l / 2.0
        v_tab_q = (q_br / 2.0) if res.convoi_defavorable == "Br" else (q_rout * l / 2.0)
        v_u_tab = 1.35 * v_tab_g + 1.60 * v_tab_q
        v_u_pied = 1.35 * ((sigma1 + sigma2) * h / 2.0) + 1.60 * (sigma_s * h / 2.0)
        d_tab = max(0.05, p.ep_tablier - p.enrobage_cm / 100.0)
        d_pied = max(0.05, p.ep_piedroit_ext - p.enrobage_cm / 100.0)
        tau_u_tab = (v_u_tab * 0.01) / (1.0 * d_tab)
        tau_u_pied = (v_u_pied * 0.01) / (1.0 * d_pied)
        res.tau_u_max = round(max(tau_u_tab, tau_u_pied), 3)
        res.tau_u_lim = round(min(0.07 * p.fc28 / 1.5, 1.5), 3)
        res.cisaillement_ok = res.tau_u_max <= res.tau_u_lim

        # Dimensionnement des sections (ELS + ELU, flexion composée sur piédroits)
        m_tab = max(res.combinaison_moments["M(B-C)"], res.combinaison_moments["MB"])
        m_rad = max(res.combinaison_moments["M(A-D)"], res.combinaison_moments["MA"])
        m_max_tr = max(m_tab, m_rad)
        m_elu_tr = max(elu_moments["M(B-C)"], elu_moments["MB"], elu_moments["M(A-D)"], elu_moments["MA"])

        m_pied = max(res.combinaison_moments["MA"], res.combinaison_moments["M(A-B)"])
        m_elu_pied = max(elu_moments["MA"], elu_moments["M(A-B)"])

        for ens, lieu, m_val, m_u_val, n_val, n_u_val, ep, flex_comp in [
            ("Tablier & Radier", "Travée & Appuis (lit sup./inf.)", m_max_tr, m_elu_tr, res.combinaison_efforts["N1"], elu_efforts["N1"], p.ep_tablier, False),
            ("Piédroits", "Voiles verticaux (lit ext./int.)", m_pied, m_elu_pied, res.combinaison_efforts["N2"], elu_efforts["N2"], p.ep_piedroit_ext, True),
        ]:
            ac, am, ar_els, mrb, sbc, comp = dimensionner_els_bael91(
                m_val, ep, p.enrobage_cm, p.fc28, p.fe, sigma_bc_adm, sigma_s_adm, ft28,
                n_ser_t=(n_val if flex_comp else 0.0),
            )
            as_elu = dimensionner_elu_bael91(
                m_u_val, ep, p.enrobage_cm, p.fc28, fsu_elu,
                n_elu_t=(n_u_val if flex_comp else 0.0),
            )
            ar = max(ar_els, as_elu)
            ac_ret = max(ac, as_elu)
            d_mm, esp, txt = _choisir_acier_ha(ar)
            res.sections.append(SectionDesign(
                ensemble=ens, lieu=lieu, moment_ser=m_val, effort_normal=n_val,
                as_calc=ac_ret, as_min=am, as_ret=ar, diam_mm=d_mm, espacement_cm=esp,
                choix_texte=txt, sigma_bc_calc=sbc, mrb_ser=mrb, aciers_comprimes=comp
            ))

        res.note_calcul = cls._generer_note(res)
        return res

    @classmethod
    def _calculer_multiple(
        cls, p: Bael91Params, ka: float, ft28: float, sigma_bc_adm: float,
        sigma_s_adm: float, fsu_elu: float, q_bc: float, q_bt: float, q_br: float
    ) -> Bael91Result:
        """Équation des trois moments pour Dalot Double (2 travées) et Dalot Triple (3 travées)."""
        n_alv = p.nb_alveoles
        l = p.ouverture + (p.ep_piedroit_ext + p.ep_piedroit_int) / 2.0
        if p.est_biais and p.angle_biais_deg < 89.9 and p.sens_ferraillage_biais == "ROUTE":
            alpha_rad = math.radians(max(30.0, min(90.0, float(p.angle_biais_deg))))
            l = l / math.sin(alpha_rad)
        h = p.hauteur + (p.ep_tablier + p.ep_radier) / 2.0
        larg_tot = n_alv * p.ouverture + 2 * p.ep_piedroit_ext + (n_alv - 1) * p.ep_piedroit_int

        sigma1_t = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier / 2.0)
        sigma2_t = ka * p.densite_remblai * (p.hauteur_remblai + p.ep_tablier + p.hauteur + p.ep_radier / 2.0)
        sigma_st = ka * p.surcharge_remblai

        res = Bael91Result(
            params=p, ka=round(ka, 4),
            sigma1_terres=round(sigma1_t, 3),
            sigma2_terres=round(sigma2_t, 3),
            sigma_surch_terres=round(sigma_st, 3),
            ft28=round(ft28, 2),
            sigma_bc_adm=round(sigma_bc_adm, 2), sigma_s_adm=round(sigma_s_adm, 2),
            fsu_elu=round(fsu_elu, 2), l_calc=round(l, 3), h_calc=round(h, 3),
            convoi_defavorable="Bt" if q_bt >= q_bc else "Bc",
            q_bc=round(q_bc, 3), q_bt=round(q_bt, 3), q_br=round(q_br, 3),
        )

        # Charges permanentes tablier & radier
        g_tab = p.densite_beton * p.ep_tablier + p.densite_remblai * p.hauteur_remblai
        p_pied_tot = ((2 * p.ep_piedroit_ext + (n_alv - 1) * p.ep_piedroit_int) * p.hauteur * p.densite_beton) / larg_tot
        g_rad = g_tab + p.densite_beton * p.ep_radier + p_pied_tot

        # Surcharges routières tablier & radier (2 tandems Bt ou 2 camions Bc côte à côte sur dalots multiples)
        q_bc_mult = 2.0 * q_bc
        q_bt_mult = 2.0 * q_bt
        res.q_bc = round(q_bc_mult, 3)
        res.q_bt = round(q_bt_mult, 3)
        res.convoi_defavorable = "Bt" if q_bt_mult >= q_bc_mult else "Bc"

        q_tab = max(q_bc_mult, q_bt_mult)
        if res.convoi_defavorable == "Bt":
            q_rad = (64.0 * p.coeff_bt) / (larg_tot * p.largeur_roulante)
        else:
            q_rad = (48.0 * p.coeff_bc) / (larg_tot * p.largeur_roulante)

        # Combinaison ELS rare BAEL 91 / Fascicule 61-II (G + 1.2 Q) pour travées & appuis
        if n_alv == 2:
            # 2 travées égales (A-B-C)
            m_tab_trav = 0.07 * g_tab * l ** 2 + 1.2 * 0.10 * q_tab * l ** 2
            m_tab_app_b = abs(-0.125 * g_tab * l ** 2 - 1.2 * 0.125 * q_tab * l ** 2)
            m_tab_about = m_tab_trav / 2.0

            m_rad_trav = 0.07 * g_rad * l ** 2 + 1.2 * 0.10 * q_rad * l ** 2
            m_rad_app_b = abs(-0.125 * g_rad * l ** 2 - 1.2 * 0.125 * q_rad * l ** 2)

            r_cent_g = 1.25 * g_rad * l
            r_cent_q = 0.625 * q_tab * l
            n_pied_cent = r_cent_g + 1.2 * r_cent_q
            n_pied_cent_elu = 1.35 * r_cent_g + 1.60 * r_cent_q

            r_ext_g = 0.375 * g_rad * l
            r_ext_q = 0.437 * q_tab * l
            n_pied_ext = r_ext_g + 1.2 * r_ext_q
        else:
            # 3 travées égales (A-B-C-D)
            m_tab_trav_rive = (g_tab * l ** 2) / 12.5 + 1.2 * 0.10 * q_tab * l ** 2
            m_tab_trav_cent = 0.025 * g_tab * l ** 2 + 1.2 * (q_tab * l ** 2 / 13.3)
            m_tab_app_bc = abs(-0.10 * g_tab * l ** 2 - 1.2 * (q_tab * l ** 2 / 8.6))
            m_tab_about = m_tab_trav_rive / 2.0

            m_rad_trav_rive = (g_rad * l ** 2) / 12.5 + 1.2 * 0.10 * q_rad * l ** 2
            m_rad_trav_cent = (g_rad * l ** 2) / 40.0 + 1.2 * (q_rad * l ** 2 / 13.3)
            m_rad_app_bc = abs(-0.10 * g_rad * l ** 2 - 1.2 * (q_rad * l ** 2 / 8.6))

            r_cent_g = 1.10 * g_rad * l
            r_cent_q = 1.20 * q_tab * l
            n_pied_cent = r_cent_g + 1.2 * r_cent_q
            n_pied_cent_elu = 1.35 * r_cent_g + 1.60 * r_cent_q

            r_ext_g = 0.40 * g_rad * l
            r_ext_q = 0.45 * q_tab * l
            n_pied_ext = r_ext_g + 1.2 * r_ext_q

        # Moment dans les piédroits extérieurs sous poussée des terres + surcharge
        m_pied_terres = (p.densite_remblai * (h ** 3) * ka) / 6.0
        m_pied_surch = (p.surcharge_remblai * (h ** 2) * ka) / 2.0
        m_pied_ext = m_pied_terres + 1.2 * m_pied_surch

        res.combinaison_moments = {
            "Tablier travée rive": round(m_tab_trav if n_alv == 2 else m_tab_trav_rive, 3),
            "Tablier appui int.": round(m_tab_app_b if n_alv == 2 else m_tab_app_bc, 3),
            "Tablier abouts": round(m_tab_about, 3),
            "Radier travée rive": round(m_rad_trav if n_alv == 2 else m_rad_trav_rive, 3),
            "Radier appui int.": round(m_rad_app_b if n_alv == 2 else m_rad_app_bc, 3),
            "Piédroit ext. (Poussée terres G)": round(m_pied_terres, 3),
            "Piédroit ext. (Surch. remblai Q)": round(m_pied_surch, 3),
            "Piédroit ext. (Total G + 1.2Q)": round(m_pied_ext, 3),
        }
        if n_alv == 3:
            res.combinaison_moments["Tablier travée cent."] = round(m_tab_trav_cent, 3)
            res.combinaison_moments["Radier travée cent."] = round(m_rad_trav_cent, 3)

        res.combinaison_efforts = {
            "N piédroit central": round(n_pied_cent, 3),
            "N piédroit ext.": round(n_pied_ext, 3),
        }

        # Vérification effort tranchant maximal (tablier sur appui intermédiaire)
        v_u_mult = 1.35 * (0.625 * g_rad * l) + 1.60 * (0.625 * q_tab * l)
        d_tab = max(0.05, p.ep_tablier - p.enrobage_cm / 100.0)
        res.tau_u_max = round((v_u_mult * 0.01) / (1.0 * d_tab), 3)
        res.tau_u_lim = round(min(0.07 * p.fc28 / 1.5, 1.5), 3)
        res.cisaillement_ok = res.tau_u_max <= res.tau_u_lim

        items = [
            ("Tablier", "Mi-travée rive (lit inf.)", res.combinaison_moments["Tablier travée rive"], 0.0, p.ep_tablier, False),
            ("Tablier", "Appui intermédiaire (lit sup.)", res.combinaison_moments["Tablier appui int."], 0.0, p.ep_tablier, False),
            ("Tablier", "Sur abouts A et extrémité (lit sup.)", res.combinaison_moments["Tablier abouts"], 0.0, p.ep_tablier, False),
            ("Radier", "Mi-travée rive (lit sup.)", res.combinaison_moments["Radier travée rive"], 0.0, p.ep_radier, False),
            ("Radier", "Appui intermédiaire (lit inf.)", res.combinaison_moments["Radier appui int."], 0.0, p.ep_radier, False),
            ("Piédroit central", "Compression simple", 0.0, n_pied_cent, p.ep_piedroit_int, False),
            ("Piédroits extérieurs", "Flexion composée", m_pied_ext, n_pied_ext, p.ep_piedroit_ext, True),
        ]
        if n_alv == 3:
            items.insert(1, ("Tablier", "Mi-travée centrale (lit inf.)", m_tab_trav_cent, 0.0, p.ep_tablier, False))
            items.insert(5, ("Radier", "Mi-travée centrale (lit sup.)", m_rad_trav_cent, 0.0, p.ep_radier, False))

        for ens, lieu, m_val, n_val, ep, flex_comp in items:
            ac, am, ar_els, mrb, sbc, comp = dimensionner_els_bael91(
                m_val, ep, p.enrobage_cm, p.fc28, p.fe, sigma_bc_adm, sigma_s_adm, ft28,
                n_ser_t=(n_val if flex_comp else 0.0),
            )
            # Enveloppe ELU conservative (1.45 * M_ser ou 1.35*G + 1.60*Q approximé par 1.42 * M_ser)
            m_u_est = 1.42 * m_val
            n_u_est = 1.42 * n_val if flex_comp else 0.0
            as_elu = dimensionner_elu_bael91(
                m_u_est, ep, p.enrobage_cm, p.fc28, fsu_elu, n_elu_t=n_u_est
            )
            ar = max(ar_els, as_elu)
            ac_ret = max(ac, as_elu)
            # Pour compression simple (piédroit central) : section minimale + vérification au flambement (BAEL 91 B.8.4,1)
            if ens == "Piédroit central":
                as_min_comp = round(max(8.0, 0.002 * 100.0 * ep * 100.0), 2)
                lf = 0.70 * h
                lam = (lf * math.sqrt(12.0)) / max(0.05, ep)
                if lam <= 50.0:
                    alpha_f = 0.85 / (1.0 + 0.2 * ((lam / 35.0) ** 2))
                else:
                    alpha_f = 0.60 * ((50.0 / lam) ** 2)
                br_m2 = 1.00 * max(0.04, ep - 0.02)
                nu_mn = n_pied_cent_elu * 0.01
                as_flamb_m2 = ((nu_mn / alpha_f) - (br_m2 * p.fc28) / (0.9 * 1.50)) / fsu_elu
                as_flamb_cm2 = round(max(0.0, as_flamb_m2 * 10000.0), 2)
                ar = max(ar, as_min_comp, as_flamb_cm2)
                ac_ret = max(ac_ret, as_flamb_cm2)
            d_mm, esp, txt = _choisir_acier_ha(ar)
            res.sections.append(SectionDesign(
                ensemble=ens, lieu=lieu, moment_ser=round(m_val, 3), effort_normal=round(n_val, 3),
                as_calc=ac_ret, as_min=am, as_ret=ar, diam_mm=d_mm, espacement_cm=esp,
                choix_texte=txt, sigma_bc_calc=sbc, mrb_ser=mrb, aciers_comprimes=comp
            ))

        res.note_calcul = cls._generer_note(res)
        return res

    @classmethod
    def _finaliser_biais(
        cls, res: Bael91Result, sigma_bc_adm: float, sigma_s_adm: float, ft28: float, fsu_elu: float
    ) -> None:
        p = res.params
        alpha = max(30.0, min(90.0, float(p.angle_biais_deg)))
        phi = 90.0 - alpha
        sin_a = math.sin(math.radians(alpha))
        tan_phi = math.tan(math.radians(phi))
        larg_tot = (
            p.nb_alveoles * p.ouverture
            + 2.0 * p.ep_piedroit_ext
            + max(0, p.nb_alveoles - 1) * p.ep_piedroit_int
        )

        res.angle_biais_deg = round(alpha, 2)
        res.ecart_normale_deg = round(phi, 2)
        res.ouverture_biaise = round(p.ouverture / sin_a, 3)
        res.longueur_biaise = round(p.largeur_plateforme / sin_a, 3)
        res.decalage_biseau = round(larg_tot * tan_phi, 3)

        if alpha < 89.9:
            if p.sens_ferraillage_biais == "PIEDROIT":
                coeff_m = 1.0 + 0.35 * (tan_phi ** 2)
                res.coeff_biais_moment = round(coeff_m, 3)
                # Majorer les sections de tablier et radier pour effet de biais
                for s in res.sections:
                    if s.ensemble in ("Tablier", "Radier", "Tablier & Radier"):
                        ep = p.ep_radier if s.ensemble == "Radier" else p.ep_tablier
                        m_maj = s.moment_ser * coeff_m
                        ac, am, ar_els, mrb, sbc, comp = dimensionner_els_bael91(
                            m_maj, ep, p.enrobage_cm, p.fc28, p.fe, sigma_bc_adm, sigma_s_adm, ft28
                        )
                        as_elu = dimensionner_elu_bael91(1.42 * m_maj, ep, p.enrobage_cm, p.fc28, fsu_elu)
                        ar = max(ar_els, as_elu)
                        d_mm, esp, txt = _choisir_acier_ha(ar)
                        s.moment_ser = round(m_maj, 3)
                        s.as_calc = max(ac, as_elu)
                        s.as_min = am
                        s.as_ret = ar
                        s.diam_mm = d_mm
                        s.espacement_cm = esp
                        s.choix_texte = txt
                        s.sigma_bc_calc = sbc
                        s.mrb_ser = mrb
                        s.aciers_comprimes = comp
                res.tau_u_max = round(res.tau_u_max * (1.0 + 0.50 * tan_phi), 3)
                res.cisaillement_ok = res.tau_u_max <= res.tau_u_lim
            else:
                res.coeff_biais_moment = round(1.0 / (sin_a ** 2), 3)

            coeff_obtus = 1.0 + (0.45 * tan_phi if phi > 15.0 else 0.15 * tan_phi)
            res.coeff_biais_coin_obtus = round(coeff_obtus, 3)
            m_max_tab = max((s.moment_ser for s in res.sections if "Tablier" in s.ensemble), default=0.0)
            res.moment_torsion_max = round(0.5 * m_max_tab * math.sin(math.radians(2.0 * phi)), 3)

            m_obtus = m_max_tab * coeff_obtus
            ac, am, ar_els, mrb, sbc, comp = dimensionner_els_bael91(
                m_obtus, p.ep_tablier, p.enrobage_cm, p.fc28, p.fe, sigma_bc_adm, sigma_s_adm, ft28
            )
            as_elu = dimensionner_elu_bael91(1.42 * m_obtus, p.ep_tablier, p.enrobage_cm, p.fc28, fsu_elu)
            ar = max(ar_els, as_elu)
            d_mm, esp, txt = _choisir_acier_ha(ar)
            res.sections.append(SectionDesign(
                ensemble="Angle obtus (biais)",
                lieu=f"Renfort coin obtus (φ={phi:.1f}°)",
                moment_ser=round(m_obtus, 3),
                effort_normal=0.0,
                as_calc=max(ac, as_elu),
                as_min=am,
                as_ret=ar,
                diam_mm=d_mm,
                espacement_cm=esp,
                choix_texte=txt,
                sigma_bc_calc=sbc,
                mrb_ser=mrb,
                aciers_comprimes=comp,
            ))
        res.note_calcul = cls._generer_note(res)

    @staticmethod
    def _generer_note(res: Bael91Result) -> str:
        p = res.params
        type_str = {1: "DALOT SIMPLE (1 alvéole)", 2: "DALOT DOUBLE (2 alvéoles)", 3: "DALOT TRIPLE (3 alvéoles)"}[p.nb_alveoles]
        if p.est_biais and res.angle_biais_deg < 89.9:
            type_str += f" — BIAIS (α={res.angle_biais_deg:.1f}° / φ={res.ecart_normale_deg:.1f}°)"
        methode = "Méthode de Kleinlogel (Cadre Simple)" if p.nb_alveoles == 1 else "Équation des trois moments (Ouvrage continu)"

        lines = [
            "=" * 78,
            f"  NOTE DE CALCUL BAEL 91 — {type_str}",
            f"  Dimensions : {p.nb_alveoles} x {p.ouverture:.2f} m x {p.hauteur:.2f} m  |  Méthode : {methode}",
            "=" * 78,
            "",
        ]
        if p.est_biais:
            sens_lbl = "Parallèle à l'axe de la route (portée biaise)" if p.sens_ferraillage_biais == "ROUTE" else "Perpendiculaire aux piédroits (+ majoration torsion)"
            phi_v = res.ecart_normale_deg
            if phi_v <= 15.0:
                classe_biais = "Biais faible (φ ≤ 15°) — Modèle analytique SETRA/BAEL directement valide"
            elif phi_v <= 25.0:
                classe_biais = "Biais modéré (15° < φ ≤ 25°) — Portée biaise + Torsion Wood + Renfort angles obtus"
            else:
                classe_biais = "Biais prononcé (φ > 25° / < 72 gr) — Pré-dimensionnement analytique ; vérif. EF 2D/3D (PIPO/MRB) recommandée"
            lines.extend([
                "0. PARAMÈTRES GÉOMÉTRIQUES & RÉGLEMENTAIRES DU DALOT BIAIS (SETRA / BAEL 91)",
                f"   • Classification : {classe_biais}",
                f"   • Angle / axe route (α) : {res.angle_biais_deg:.1f}° ({res.angle_biais_deg * 10.0 / 9.0:.1f} gr)  |  Écart / normale (φ) : {phi_v:.1f}°",
                f"   • Ouverture droite B0 = {p.ouverture:.2f} m  ->  Ouverture biaise = {res.ouverture_biaise:.3f} m",
                f"   • Largeur plateforme = {p.largeur_plateforme:.2f} m  ->  Longueur biaise dalot = {res.longueur_biaise:.3f} m",
                f"   • Décalage de biseau aux têtes = {res.decalage_biseau:.3f} m",
                f"   • Sens ferraillage : {sens_lbl}",
                f"   • Coeff. biais moment = {res.coeff_biais_moment:.3f}  |  Coeff. coin obtus = {res.coeff_biais_coin_obtus:.3f}  |  Torsion Wood Mxy ≈ {res.moment_torsion_max:.3f} t.m/ml",
                "",
            ])
        lines.extend([
            "1. HYPOTHÈSES DE CALCUL (BAEL 91 / FASCICULE 61 TITRE II)",
            f"   • Béton : fc28 = {p.fc28:.1f} MPa | ft28 = {res.ft28:.2f} MPa | σbc_adm = {res.sigma_bc_adm:.2f} MPa",
            f"   • Acier : Fe = {p.fe:.0f} MPa | Fissuration : {p.fissuration} | σs_adm = {res.sigma_s_adm:.2f} MPa",
            f"   • Remblai : Hr = {p.hauteur_remblai:.2f} m | γr = {p.densite_remblai:.2f} t/m³ | φ = {p.angle_frottement:.1f}° -> Ka = {res.ka:.3f}",
            f"   • Poussée des terres aux extrémités : σ1 = {res.sigma1_terres:.3f} t/m² (haut) | σ2 = {res.sigma2_terres:.3f} t/m² (bas) | σ_surch = {res.sigma_surch_terres:.3f} t/m²",
            f"   • Convois routiers : q_Bc = {res.q_bc:.3f} t/m² | q_Bt = {res.q_bt:.3f} t/m² | q_Br = {res.q_br:.3f} t/m²",
            f"   • Convoi le plus défavorable retenu : Système {res.convoi_defavorable}",
            "",
            "2. RÉSULTATS DES SOLLICITATIONS ELS (G + 1.2 Q)",
        ])
        for k, v in res.combinaison_moments.items():
            lines.append(f"   • {k:<30s} : M_ser = {v:8.3f} t.m/ml")
        for k, v in res.combinaison_efforts.items():
            lines.append(f"   • {k:<30s} : N_ser = {v:8.3f} t/ml")

        lines.extend(["", "3. FERRAILLAGE RETENU (PAR BANDE DE 1.00 m)"])
        lines.append("-" * 78)
        lines.append(f" {'Élément':<20s} | {'Zone':<30s} | {'Mser':>6s} | {'As (cm²)':>8s} | {'Choix HA'}")
        lines.append("-" * 78)
        for s in res.sections:
            lines.append(f" {s.ensemble:<20s} | {s.lieu:<30s} | {s.moment_ser:6.3f} | {s.as_ret:8.2f} | {s.choix_texte}")
        statut_tau = "OK (armatures d'âme non requises)" if res.cisaillement_ok else "NON VERIFIE (prévoir cadres / augmenter épaisseur)"
        lines.extend([
            "-" * 78,
            f"4. VÉRIFICATION EFFORT TRANCHANT (ELU) : τu,max = {res.tau_u_max:.3f} MPa <= τu,lim = {res.tau_u_lim:.3f} MPa -> {statut_tau}",
            "=" * 78,
        ])
        return "\n".join(lines)
