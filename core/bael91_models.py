"""Modèles de données (dataclasses) pour BAEL 91, Dalots Biais et Têtes Amont/Aval.

Aucune logique de calcul n'est incluse ici (les calculs sont exécutés côté serveur).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Dict, List, Optional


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
    fissuration: str = "FTP"            # "FTP", "FP", "FPP"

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


@dataclass
class TetesParams:
    angle_evasement_deg: float = 30.0
    hauteur_bout_m: float = 0.40
    pente_talus: float = 1.50
    ep_mur_aile: float = 0.25
    larg_semelle: float = 1.60
    larg_patin: float = 0.45
    ep_semelle: float = 0.30
    ep_mur_front: float = 0.25
    rehausse_front: float = 0.25
    prof_parafouille: float = 1.00
    ep_parafouille: float = 0.30
    sigma_sol_adm_mpa: float = 0.20


@dataclass
class TetesResult:
    params_dalot: Bael91Params
    params_tetes: TetesParams
    h_mur_max: float = 0.0
    longueur_aile: float = 0.0
    h_front: float = 0.0
    ka: float = 0.0
    poussee_tot_t: float = 0.0
    poids_tot_t: float = 0.0
    coeff_renversement: float = 0.0
    coeff_glissement: float = 0.0
    sigma_sol_max_mpa: float = 0.0
    sigma_sol_min_mpa: float = 0.0
    stabilite_ok: bool = True
    sections: List[SectionDesign] = field(default_factory=list)
    note_calcul: str = ""
