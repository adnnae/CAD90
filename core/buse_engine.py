"""Moteur de calcul des Buses Circulaires (Simple, Double, Triple) selon :
- Guide technique Sétra Assainissement Routier (Manning-Strickler, Bernoulli, HAM, tirant d'air, V <= 4 m/s)
- BAEL 91 (mod. 99) + Fascicule 61 Titre II + Fascicule 70 (anneau circulaire sur berceau).
"""

from __future__ import annotations

import math
from typing import List, Tuple

from core.buse_models import BuseParams, BuseResult, BuseSectionDesign
from core.bael91_engine import _choisir_acier_ha, dimensionner_els_bael91, dimensionner_elu_bael91


def _circ_hydraulics(D: float, theta: float, K: float, p: float) -> Tuple[float, float, float, float]:
    """Retourne (y, Sm, V, Q) pour un angle au centre theta (0..2*pi)."""
    if theta <= 1e-6:
        return 0.0, 0.0, 0.0, 0.0
    y = 0.5 * D * (1.0 - math.cos(0.5 * theta))
    Sm = (D ** 2 / 8.0) * (theta - math.sin(theta))
    Pm = 0.5 * D * theta
    Rh = Sm / Pm if Pm > 1e-9 else 0.0
    V = K * (Rh ** (2.0 / 3.0)) * (p ** 0.5)
    Q = V * Sm
    return y, Sm, V, Q


class BuseEngine:
    """Dimensionnement hydraulique SETRA et béton armé BAEL 91 pour buses circulaires."""

    @classmethod
    def calculer(cls, p: BuseParams) -> BuseResult:
        n_b = max(1, min(3, int(p.nb_buses)))
        D = max(0.30, float(p.diametre_int))
        e = max(0.06, float(p.epaisseur))
        pente = max(0.0005, float(p.pente))
        K = max(20.0, float(p.rugosite_k))

        # 1. HYDRAULIQUE SETRA (Manning-Strickler + Bernoulli)
        _, _, _, q_pleine = _circ_hydraulics(D, 2.0 * math.pi, K, pente)
        q_tot_cap = n_b * q_pleine
        q_par_buse = max(0.001, float(p.debit_projet)) / n_b

        # Dichotomie pour hauteur normale yn (0..2*pi)
        lo, hi = 0.0, 2.0 * math.pi
        if q_par_buse >= q_pleine:
            theta_n = 2.0 * math.pi
            yn, _, V, _ = _circ_hydraulics(D, theta_n, K, pente)
            if q_par_buse > q_pleine:
                Sm_full = math.pi * (D ** 2) / 4.0
                V = q_par_buse / Sm_full
        else:
            for _ in range(45):
                mid = 0.5 * (lo + hi)
                _, _, _, q_mid = _circ_hydraulics(D, mid, K, pente)
                if q_mid < q_par_buse:
                    lo = mid
                else:
                    hi = mid
            theta_n = 0.5 * (lo + hi)
            yn, _, V, _ = _circ_hydraulics(D, theta_n, K, pente)

        tau = yn / D
        ham = yn + (1.0 + p.ke_entree) * (V ** 2) / (2.0 * 9.81)
        ta = max(0.0, D - yn)

        ok_q = q_par_buse <= q_pleine
        ok_tau = tau <= 0.75
        ok_v = V <= 4.0
        ok_ham = ham <= 1.20 * D
        hyd_ok = ok_q and ok_tau and ok_v and ok_ham
        msgs = []
        if not ok_q:
            msgs.append("Q_projet > Q_capable (mise en charge)")
        if not ok_tau:
            msgs.append(f"Remplissage τ={tau:.2f} > 0.75 (SETRA)")
        if not ok_v:
            msgs.append(f"Vitesse V={V:.2f} > 4.00 m/s (béton)")
        if not ok_ham:
            msgs.append(f"H_AM={ham:.2f} > 1.2×D={1.2*D:.2f} m")
        hyd_msg = "Conforme SETRA (écoulement libre, V ≤ 4 m/s, τ ≤ 0.75)" if hyd_ok else " | ".join(msgs)

        # 2. SOLLICITATIONS ANNEAU CIRCULAIRE & BAEL 91
        ka = math.tan(math.pi / 4.0 - math.radians(p.angle_frottement) / 2.0) ** 2
        ft28 = 0.6 + 0.06 * p.fc28
        sigma_bc_adm = 0.60 * p.fc28
        fsu_elu = p.fe / 1.15
        sigma_fp = min((2.0 / 3.0) * p.fe, max(0.5 * p.fe, 110.0 * math.sqrt(1.6 * ft28)))
        if p.fissuration == "FTP":
            sigma_s_adm = min(0.50 * p.fe, 90.0 * math.sqrt(1.6 * ft28))
        elif p.fissuration == "FP":
            sigma_s_adm = sigma_fp
        else:
            sigma_s_adm = p.fe

        hr = p.hauteur_remblai
        if hr >= 0.90:
            q_bc = (12.0 / ((0.25 + 2.0 * hr) ** 2)) * p.coeff_bc
            q_bt = (16.0 / ((0.25 + 2.0 * hr) * (0.60 + 2.0 * hr))) * p.coeff_bt
        else:
            l_ref = max(p.largeur_roulante, D)
            g_ref = (p.densite_beton * e + p.densite_remblai * hr) * p.largeur_roulante * D
            delta = 1.0 + 0.4 / (1.0 + 0.2 * l_ref) + 0.6 / (1.0 + 4.0 * g_ref / 48.0)
            q_bc = (24.0 / ((1.50 + 2.0 * hr) * 5.50)) * p.coeff_bc * delta
            q_bt = (32.0 / ((1.35 + 2.0 * hr) * 6.00)) * p.coeff_bt * delta

        convoi = "Bt" if q_bt >= q_bc else "Bc"
        q_rout = max(q_bc, q_bt)
        q_remb = p.densite_remblai * hr + p.surcharge_remblai + p.densite_beton * e
        q_v = q_remb + 1.2 * q_rout
        q_h = ka * p.densite_remblai * (hr + D / 2.0)

        rm = 0.5 * (D + e)
        dq = max(0.2, q_v - q_h)
        m_cle = 0.23 * dq * (rm ** 2)
        m_rein = 0.25 * dq * (rm ** 2)
        m_radier = 0.28 * dq * (rm ** 2)
        n_rein = q_v * rm

        # Charge linéaire équivalente (kN/m) & série Fascicule 70
        d_ext = D + 2.0 * e
        q_lin_kn = q_v * d_ext * 9.81
        if q_lin_kn <= 60.0 * D:
            serie = "60A"
        elif q_lin_kn <= 90.0 * D:
            serie = "90A"
        elif q_lin_kn <= 135.0 * D:
            serie = "135A"
        else:
            serie = "135A Renforcée (ou Spéciale)"

        sections: List[BuseSectionDesign] = []
        for zone, m_val, n_val in [
            ("Clé / Voûte (nappe int.)", m_cle, 0.3 * n_rein),
            ("Reins / Flancs (nappe ext.)", m_rein, n_rein),
            ("Radier / Base (nappe int.)", m_radier, 0.5 * n_rein),
        ]:
            ac, am, ar_els, _, sbc, _ = dimensionner_els_bael91(
                m_val, e, p.enrobage_cm, p.fc28, p.fe, sigma_bc_adm, sigma_s_adm, ft28, n_ser_t=n_val
            )
            as_elu = dimensionner_elu_bael91(1.42 * m_val, e, p.enrobage_cm, p.fc28, fsu_elu, n_elu_t=1.42 * n_val)
            ar = max(ar_els, as_elu)
            d_mm, esp, txt = _choisir_acier_ha(ar)
            sections.append(BuseSectionDesign(
                zone=zone, moment_ser=round(m_val, 3), effort_normal=round(n_val, 2),
                as_calc=max(ac, as_elu), as_min=am, as_ret=ar,
                diam_mm=d_mm, espacement_cm=esp, choix_texte=txt, sigma_bc_calc=sbc,
            ))

        # Répartition longitudinale (20% de As_max, min 2.5 cm2/ml)
        as_rep = round(max(2.50, 0.25 * max(s.as_ret for s in sections)), 2)
        dr, er, txtr = _choisir_acier_ha(as_rep)
        sections.append(BuseSectionDesign(
            zone="Répartition longitudinale", moment_ser=0.0, effort_normal=0.0,
            as_calc=as_rep, as_min=as_rep, as_ret=as_rep,
            diam_mm=dr, espacement_cm=er, choix_texte=txtr, sigma_bc_calc=0.0,
        ))

        res = BuseResult(
            params=p, ka=round(ka, 3),
            q_capable_unitaire=round(q_pleine, 3),
            q_capable_total=round(q_tot_cap, 3),
            hauteur_normale=round(yn, 3),
            taux_remplissage=round(tau, 3),
            vitesse_ecoulement=round(V, 2),
            hauteur_amont=round(ham, 3),
            tirant_air=round(ta, 3),
            hydraulique_ok=hyd_ok,
            hydraulique_msg=hyd_msg,
            q_remblai_t_m2=round(q_remb, 2),
            q_convoi_t_m2=round(q_rout, 2),
            convoi_defavorable=convoi,
            charge_lineaire_kn_m=round(q_lin_kn, 1),
            classe_serie=serie,
            sigma_bc_adm=round(sigma_bc_adm, 2),
            sigma_s_adm=round(sigma_s_adm, 2),
            sections=sections,
        )
        res.note_calcul = cls._generer_note(res)
        return res

    @staticmethod
    def _generer_note(res: BuseResult) -> str:
        p = res.params
        t_str = {1: "BUSE SIMPLE (1 file)", 2: "BUSE DOUBLE (2 files)", 3: "BUSE TRIPLE (3 files)"}[p.nb_buses]
        lines = [
            "=" * 78,
            f"  NOTE DE CALCUL SETRA & BAEL 91 — {t_str}",
            f"  Diamètre Ø = {p.diametre_int:.2f} m | Épaisseur = {p.epaisseur:.2f} m | L = {p.longueur_ouvrage:.2f} m",
            "=" * 78,
            "",
            "1. VÉRIFICATION HYDRAULIQUE (GUIDE SÉTRA ASSAINISSEMENT ROUTIER)",
            f"   • Débit projet Qp = {p.debit_projet:.3f} m³/s  |  Pente = {p.pente*100:.2f} %  |  K = {p.rugosite_k:.0f}",
            f"   • Débit capable pleine section : {res.q_capable_unitaire:.3f} m³/s par buse  |  Total ({p.nb_buses}×) = {res.q_capable_total:.3f} m³/s",
            f"   • Hauteur normale yn = {res.hauteur_normale:.3f} m  |  Taux remplissage τ = yn/D = {res.taux_remplissage:.2f} (limite 0.75)",
            f"   • Vitesse d'écoulement V = {res.vitesse_ecoulement:.2f} m/s (limite béton 4.00 m/s)",
            f"   • Hauteur d'eau amont HAM = {res.hauteur_amont:.3f} m  |  Tirant d'air TA = {res.tirant_air:.3f} m",
            f"   • Statut hydraulique : {res.hydraulique_msg}",
            "",
            "2. SOLLICITATIONS ANNEAU CIRCULAIRE (FASCICULE 61-II & FASCICULE 70)",
            f"   • Remblai Hr = {p.hauteur_remblai:.2f} m (qv_remb = {res.q_remblai_t_m2:.2f} t/m²) | Convoi {res.convoi_defavorable} (q = {res.q_convoi_t_m2:.2f} t/m²)",
            f"   • Charge linéaire totale ≈ {res.charge_lineaire_kn_m:.1f} kN/ml  ->  Série recommandée : {res.classe_serie}",
            "",
            "3. FERRAILLAGE BAEL 91 ({} | fc28={:.0f} MPa | Fe={:.0f} MPa)".format(p.fissuration, p.fc28, p.fe),
            "-" * 78,
            f" {'Zone':<30s} | {'Mser':>6s} | {'Nser':>6s} | {'As (cm²)':>8s} | {'Choix HA'}",
            "-" * 78,
        ]
        for s in res.sections:
            lines.append(f" {s.zone:<30s} | {s.moment_ser:6.3f} | {s.effort_normal:6.2f} | {s.as_ret:8.2f} | {s.choix_texte}")
        lines.append("=" * 78)
        return "\n".join(lines)
