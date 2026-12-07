"""Modèles de données (dataclasses) pour le module Buses Circulaires (Simple, Double, Triple)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class BuseParams:
    nb_buses: int = 1                   # 1 = Simple, 2 = Double, 3 = Triple
    diametre_int: float = 1.00          # Diamètre intérieur D (m)
    epaisseur: float = 0.12             # Épaisseur paroi e (m)
    longueur_ouvrage: float = 10.00     # Longueur totale sous plateforme (m)
    entraxe_buses: float = 1.60         # Entraxe entre buses si Double/Triple (m)

    # Hydraulique (Guide SETRA 2006)
    debit_projet: float = 2.00          # Débit de projet Qp (m3/s)
    pente: float = 0.010                # Pente longitudinale p (m/m)
    rugosite_k: float = 70.0            # Coefficient de Manning-Strickler K (70 béton)
    ke_entree: float = 0.50             # Coefficient d'entonnement Ke (0.5 tête+ailes, 0.7 sifflet)

    # Remblai & sol
    hauteur_remblai: float = 1.20       # Hr (m)
    densite_remblai: float = 2.00       # t/m3
    angle_frottement: float = 32.0      # degrés
    surcharge_remblai: float = 1.00     # t/m2

    # Trafic Fascicule 61-II
    largeur_roulante: float = 7.00      # m
    coeff_bc: float = 1.10
    coeff_bt: float = 1.00

    # Matériaux BAEL 91
    fc28: float = 30.0                  # MPa (béton préfabriqué)
    fe: float = 500.0                   # MPa (HA / treillis)
    densite_beton: float = 2.50         # t/m3
    enrobage_cm: float = 3.0            # cm
    fissuration: str = "FTP"            # FTP, FP, FPP


@dataclass
class BuseSectionDesign:
    zone: str
    moment_ser: float       # t.m/ml
    effort_normal: float    # t/ml
    as_calc: float          # cm2/ml
    as_min: float           # cm2/ml
    as_ret: float           # cm2/ml
    diam_mm: int
    espacement_cm: int
    choix_texte: str
    sigma_bc_calc: float    # MPa


@dataclass
class BuseResult:
    params: BuseParams
    ka: float = 0.307
    # Hydraulique SETRA
    q_capable_unitaire: float = 0.0
    q_capable_total: float = 0.0
    hauteur_normale: float = 0.0
    taux_remplissage: float = 0.0
    vitesse_ecoulement: float = 0.0
    hauteur_amont: float = 0.0
    tirant_air: float = 0.0
    hydraulique_ok: bool = True
    hydraulique_msg: str = ""

    # Sollicitations anneau circulaire & série Fascicule 70
    q_remblai_t_m2: float = 0.0
    q_convoi_t_m2: float = 0.0
    convoi_defavorable: str = "Bt"
    charge_lineaire_kn_m: float = 0.0
    classe_serie: str = "135A"
    sigma_bc_adm: float = 0.0
    sigma_s_adm: float = 0.0
    sections: List[BuseSectionDesign] = field(default_factory=list)
    note_calcul: str = ""
