"""Moteur de calcul BAEL 91 / SETRA des Têtes Amont & Aval de dalot :
- Murs en aile évasés (stabilité externe : renversement, glissement, poinçonnement + ferraillage BAEL 91)
- Mur de front / bandeau (poussée des terres + surcharge sur remblai)
- Bêche parafouille amont & aval (protection contre l'affouillement).
"""

from __future__ import annotations

from dataclasses import dataclass, field
import math
from typing import List

from core.bael91_engine import (
    Bael91Params,
    SectionDesign,
    _choisir_acier_ha,
    dimensionner_els_bael91,
    dimensionner_elu_bael91,
)


@dataclass
class TetesParams:
    angle_evasement_deg: float = 30.0   # Angle d'évasement des murs en aile (°)
    hauteur_bout_m: float = 0.40        # Hauteur en extrémité libre du mur en aile (m)
    pente_talus: float = 1.50           # Pente du talus (H/V = 3/2 -> 1.5)
    ep_mur_aile: float = 0.25           # Épaisseur du voile des murs en aile (m)
    larg_semelle: float = 1.60          # Largeur totale de la semelle du mur en aile (m)
    larg_patin: float = 0.45            # Largeur du patin avant (m)
    ep_semelle: float = 0.30            # Épaisseur de la semelle (m)
    ep_mur_front: float = 0.25          # Épaisseur du mur de front / bandeau (m)
    rehausse_front: float = 0.25        # Hauteur hors-remblai du mur de front / garde-corps (m)
    prof_parafouille: float = 1.00      # Profondeur de la bêche parafouille sous radier (m)
    ep_parafouille: float = 0.30        # Épaisseur de la bêche parafouille (m)
    sigma_sol_adm_mpa: float = 0.20     # Contrainte admissible du sol (MPa = 20 t/m2)


@dataclass
class TetesResult:
    params_dalot: Bael91Params
    params_tetes: TetesParams
    h_mur_max: float = 0.0
    longueur_aile: float = 0.0
    h_front: float = 0.0
    ka: float = 0.0
    # Stabilité externe mur en aile
    poussee_tot_t: float = 0.0
    poids_tot_t: float = 0.0
    coeff_renversement: float = 0.0
    coeff_glissement: float = 0.0
    sigma_sol_max_mpa: float = 0.0
    sigma_sol_min_mpa: float = 0.0
    stabilite_ok: bool = True
    sections: List[SectionDesign] = field(default_factory=list)
    note_calcul: str = ""


class TetesEngine:
    """Moteur de dimensionnement géotechnique et béton armé (BAEL 91) des têtes amont et aval."""

    @classmethod
    def calculer(cls, pd: Bael91Params, pt: TetesParams) -> TetesResult:
        if pd.ka_manuel is not None and pd.ka_manuel > 0:
            ka = pd.ka_manuel
        else:
            ka = math.tan(math.pi / 4.0 - math.radians(pd.angle_frottement) / 2.0) ** 2

        ft28 = 0.6 + 0.06 * pd.fc28
        sigma_bc_adm = 0.60 * pd.fc28
        fsu_elu = pd.fe / 1.15
        sigma_fp = min((2.0 / 3.0) * pd.fe, max(0.5 * pd.fe, 110.0 * math.sqrt(1.6 * ft28)))
        if pd.fissuration == "FTP":
            sigma_s_adm = min(0.50 * pd.fe, 90.0 * math.sqrt(1.6 * ft28))
        elif pd.fissuration == "FP":
            sigma_s_adm = sigma_fp
        else:
            sigma_s_adm = pd.fe

        h_tot_dalot = pd.ep_radier + pd.hauteur + pd.ep_tablier
        h_front = max(0.30, pd.hauteur_remblai + pt.rehausse_front)
        h_mur_max = h_tot_dalot + pd.hauteur_remblai
        long_aile = max(1.20, (h_mur_max - pt.hauteur_bout_m) * pt.pente_talus)

        # ------------------------------------------------------------------
        # 1. STABILITÉ EXTERNE DU MUR EN AILE (Section la plus haute H = h_mur_max)
        # ------------------------------------------------------------------
        H_stab = h_mur_max
        B = max(pt.larg_semelle, pt.larg_patin + pt.ep_mur_aile + 0.30)
        l_talon = max(0.20, B - pt.larg_patin - pt.ep_mur_aile)
        h_voile = max(0.50, H_stab - pt.ep_semelle)

        # Forces verticales stabilisantes (t/ml) et bras de levier / arête avant A
        w_sem = B * pt.ep_semelle * pd.densite_beton
        x_sem = B / 2.0

        w_voile = pt.ep_mur_aile * h_voile * pd.densite_beton
        x_voile = pt.larg_patin + pt.ep_mur_aile / 2.0

        w_terres = l_talon * h_voile * pd.densite_remblai
        x_terres = pt.larg_patin + pt.ep_mur_aile + l_talon / 2.0

        w_surch = l_talon * pd.surcharge_remblai
        x_surch = x_terres

        w_tot = w_sem + w_voile + w_terres
        w_tot_surch = w_tot + 1.2 * w_surch
        m_stab = w_sem * x_sem + w_voile * x_voile + w_terres * x_terres
        m_stab_surch = m_stab + 1.2 * w_surch * x_surch

        # Poussée horizontale (terres + surcharge)
        p_terres = 0.5 * ka * pd.densite_remblai * (H_stab ** 2)
        p_surch = ka * pd.surcharge_remblai * H_stab
        p_tot = p_terres + 1.2 * p_surch
        m_renv_g = p_terres * (H_stab / 3.0)
        m_renv = m_renv_g + 1.2 * p_surch * (H_stab / 2.0)

        f_renv = m_stab / max(1e-4, m_renv)
        tan_delta = math.tan(math.radians(pd.angle_frottement * (2.0 / 3.0)))
        f_gliss = (w_tot * tan_delta) / max(1e-4, p_tot)

        # Contrainte au sol sous la semelle (enveloppe sans surcharge et avec surcharge)
        def _calc_sol(v_tot: float, m_st: float, m_rv: float):
            m_net = m_st - m_rv
            x_r = m_net / max(1e-4, v_tot)
            exc = (B / 2.0) - x_r
            if abs(exc) <= B / 6.0:
                s_mx = (v_tot / B) * (1.0 + 6.0 * abs(exc) / B)
                s_mn = (v_tot / B) * (1.0 - 6.0 * abs(exc) / B)
                l_c = B
            elif x_r > 0.0:
                l_c = max(0.15, 3.0 * x_r)
                s_mx = (2.0 * v_tot) / l_c
                s_mn = 0.0
            else:
                l_c = 0.15
                s_mx = (2.0 * v_tot) / l_c
                s_mn = 0.0
            return s_mx, s_mn, l_c

        s1_max, s1_min, lc1 = _calc_sol(w_tot, m_stab, m_renv_g)
        s2_max, s2_min, lc2 = _calc_sol(w_tot_surch, m_stab_surch, m_renv)
        if s2_max >= s1_max:
            sig_max_tm2, sig_min_tm2, lc_gov = s2_max, s2_min, lc2
        else:
            sig_max_tm2, sig_min_tm2, lc_gov = s1_max, s1_min, lc1

        def _sigma_sol_at(x: float) -> float:
            if lc_gov >= B - 1e-6:
                return sig_max_tm2 - (sig_max_tm2 - sig_min_tm2) * (x / B)
            return sig_max_tm2 * max(0.0, 1.0 - x / lc_gov)

        sig_max_mpa = sig_max_tm2 * 0.01
        sig_min_mpa = sig_min_tm2 * 0.01
        stab_ok = (f_renv >= 1.50) and (f_gliss >= 1.50) and (sig_max_mpa <= pt.sigma_sol_adm_mpa)

        # ------------------------------------------------------------------
        # 2. SOLLICITATIONS & FERRAILLAGE BAEL 91 (ELS + ELU)
        # ------------------------------------------------------------------
        # A. Voile mur en aile (console encastrée sur semelle)
        m_voile_g = (ka * pd.densite_remblai * (h_voile ** 3)) / 6.0
        m_voile_q = (ka * pd.surcharge_remblai * (h_voile ** 2)) / 2.0
        m_voile_ser = m_voile_g + 1.2 * m_voile_q
        m_voile_elu = 1.35 * m_voile_g + 1.60 * m_voile_q

        # B. Semelle mur en aile (intégration nette charges descendantes - réaction sol)
        w_sem_u = pt.ep_semelle * pd.densite_beton
        q_talon_tot = h_voile * pd.densite_remblai + w_sem_u + 1.2 * pd.surcharge_remblai
        sr_talon = _sigma_sol_at(B - l_talon)
        st_talon = _sigma_sol_at(B)
        m_talon_ser = abs((l_talon ** 2) * (2.0 * (q_talon_tot - st_talon) + (q_talon_tot - sr_talon)) / 6.0)

        sp_tip = _sigma_sol_at(0.0)
        sp_root = _sigma_sol_at(pt.larg_patin)
        m_patin_ser = abs((pt.larg_patin ** 2) * (2.0 * (sp_tip - w_sem_u) + (sp_root - w_sem_u)) / 6.0)
        m_sem_ser = max(m_talon_ser, m_patin_ser)
        m_sem_elu = 1.42 * m_sem_ser

        # C. Mur de front / bandeau (poussée sur h_front)
        m_front_g = (ka * pd.densite_remblai * (h_front ** 3)) / 6.0
        m_front_q = (ka * pd.surcharge_remblai * (h_front ** 2)) / 2.0
        m_front_ser = m_front_g + 1.2 * m_front_q
        m_front_elu = 1.35 * m_front_g + 1.60 * m_front_q

        # D. Bêche parafouille (poussée résiduelle sous radier)
        sig_para = ka * pd.densite_remblai * (h_tot_dalot + pd.hauteur_remblai + pt.prof_parafouille / 2.0)
        m_para_ser = (sig_para * (pt.prof_parafouille ** 2)) / 2.0
        m_para_elu = 1.35 * m_para_ser

        res = TetesResult(
            params_dalot=pd,
            params_tetes=pt,
            h_mur_max=round(h_mur_max, 2),
            longueur_aile=round(long_aile, 2),
            h_front=round(h_front, 2),
            ka=round(ka, 4),
            poussee_tot_t=round(p_tot, 2),
            poids_tot_t=round(w_tot_surch, 2),
            coeff_renversement=round(f_renv, 2),
            coeff_glissement=round(f_gliss, 2),
            sigma_sol_max_mpa=round(sig_max_mpa, 3),
            sigma_sol_min_mpa=round(sig_min_mpa, 3),
            stabilite_ok=stab_ok,
        )

        items = [
            ("Mur en aile (Voile)", "Face terre (aciers verticaux)", m_voile_ser, m_voile_elu, pt.ep_mur_aile),
            ("Mur en aile (Semelle)", "Patin / Talon (aciers inf. & sup.)", m_sem_ser, m_sem_elu, pt.ep_semelle),
            ("Mur de front", "Bandeau supérieur (face remblai)", m_front_ser, m_front_elu, pt.ep_mur_front),
            ("Bêche parafouille", "Amont & Aval (cadres en U)", m_para_ser, m_para_elu, pt.ep_parafouille),
        ]
        for ens, lieu, ms, mu, ep in items:
            ac, am, ar_els, mrb, sbc, comp = dimensionner_els_bael91(
                ms, ep, pd.enrobage_cm, pd.fc28, pd.fe, sigma_bc_adm, sigma_s_adm, ft28
            )
            as_elu = dimensionner_elu_bael91(mu, ep, pd.enrobage_cm, pd.fc28, fsu_elu)
            ar = max(ar_els, as_elu)
            ac_ret = max(ac, as_elu)
            d_mm, esp, txt = _choisir_acier_ha(ar)
            res.sections.append(SectionDesign(
                ensemble=ens, lieu=lieu, moment_ser=round(ms, 3), effort_normal=0.0,
                as_calc=ac_ret, as_min=am, as_ret=ar, diam_mm=d_mm, espacement_cm=esp,
                choix_texte=txt, sigma_bc_calc=sbc, mrb_ser=mrb, aciers_comprimes=comp,
            ))

        res.note_calcul = cls._generer_note(res)
        return res

    @staticmethod
    def _generer_note(res: TetesResult) -> str:
        pd = res.params_dalot
        pt = res.params_tetes
        lines = [
            "=" * 78,
            "  NOTE DE CALCUL BAEL 91 / SETRA — TÊTES AMONT & AVAL DE DALOT",
            f"  Dalot support : {pd.nb_alveoles} x {pd.ouverture:.2f} x {pd.hauteur:.2f} m | Évasement = {pt.angle_evasement_deg:.0f}°",
            "=" * 78,
            "",
            "1. GÉOMÉTRIE DES TÊTES",
            f"   • Murs en aile : H_max = {res.h_mur_max:.2f} m -> h_bout = {pt.hauteur_bout_m:.2f} m | Longueur aile = {res.longueur_aile:.2f} m",
            f"   • Semelle : B = {pt.larg_semelle:.2f} m (patin = {pt.larg_patin:.2f} m, ép. = {pt.ep_semelle:.2f} m) | Voile = {pt.ep_mur_aile:.2f} m",
            f"   • Mur de front : H_front = {res.h_front:.2f} m | ép. = {pt.ep_mur_front:.2f} m",
            f"   • Bêche parafouille (Amont & Aval) : Prof. = {pt.prof_parafouille:.2f} m | ép. = {pt.ep_parafouille:.2f} m",
            "",
            "2. STABILITÉ EXTERNE DES MURS EN AILE (Section critique H_max)",
            f"   • Poussée totale Pa = {res.poussee_tot_t:.2f} t/ml | Poids stabilisant = {res.poids_tot_t:.2f} t/ml",
            f"   • Sécurité au renversement : Fr = {res.coeff_renversement:.2f} >= 1.50 -> {'OK' if res.coeff_renversement >= 1.50 else 'INSUFFISANT'}",
            f"   • Sécurité au glissement   : Fg = {res.coeff_glissement:.2f} >= 1.50 -> {'OK' if res.coeff_glissement >= 1.50 else 'INSUFFISANT'}",
            f"   • Contrainte au sol        : σ_max = {res.sigma_sol_max_mpa:.3f} MPa <= σ_adm = {pt.sigma_sol_adm_mpa:.3f} MPa -> {'OK' if res.sigma_sol_max_mpa <= pt.sigma_sol_adm_mpa else 'DEPASSEMENT'}",
            "",
            "3. FERRAILLAGE RETENU BAEL 91 (PAR BANDE DE 1.00 m)",
            "-" * 78,
            f" {'Élément':<22s} | {'Zone':<30s} | {'Mser':>6s} | {'As (cm²)':>8s} | {'Choix HA'}",
            "-" * 78,
        ]
        for s in res.sections:
            lines.append(f" {s.ensemble:<22s} | {s.lieu:<30s} | {s.moment_ser:6.3f} | {s.as_ret:8.2f} | {s.choix_texte}")
        lines.append("=" * 78)
        return "\n".join(lines)
