"""Générateur de plan d'exécution Béton Armé & Coffrage complet au format AutoCAD DXF (AC1009 / R12-2000).

Inspiré des plans types d'assainissement SETRA / Direction de l'Équipement :
- Cadre de planche double & Cartouche Bureau d'Études complet
- Calques normalisés : BETON, COFFRAGE_AXES, C-INDIC_COUPES, REMBLAI, ACIER_PRINC, ACIER_TRANS, COTATIONS, TEXTES, CARTOUCHE
- 1. Coupe Transversale B-B (Dalot) : coffrage, béton de propreté 10 cm, corps de chaussée, remblai,
     armatures réelles (nappes, chapeaux, équerres, épingles, répartition), repères HA et cotations
- 2. Coupe Longitudinale A-A : corps du dalot + têtes amont & aval (murs de front, murs en aile,
     bêches parafouille, talus, joints) avec cotations et ferraillage
- 3. Vue en Plan Générale : coffrage dalot, têtes évasées (angle α), traits de coupe A-A / B-B / C-C
- 4. Coupes Types Têtes (C-C Mur en aile en L, D-D Mur de front, E-E Parafouille) + DETAIL A (Noeud d'angle)
- 5. Nomenclature des Aciers (Dalot + Têtes) avec colonne SCHEMA vectorielle de façonnage et poids (Kg)
- 6. Tableau Justification BAEL 91 (ELS) & Prescriptions Techniques d'Exécution.
"""

from __future__ import annotations

from datetime import datetime
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from core.bael91_engine import Bael91Result, SectionDesign
from core.tetes_engine import TetesParams, TetesResult

POIDS_LIN_KG_M: Dict[int, float] = {
    8: 0.395, 10: 0.617, 12: 0.888, 14: 1.210, 16: 1.580, 20: 2.470, 25: 3.850,
}


class _DxfWriter:
    """Écrivain DXF AC1009 compatible AutoCAD / LibreCAD / ZWCAD / DraftSight."""

    def __init__(self) -> None:
        self._entities: List[str] = []
        self._layers: List[Tuple[str, int, str]] = []

    def add_layer(self, name: str, color: int, ltype: str = "CONTINUOUS") -> None:
        self._layers.append((name, color, ltype))

    def line(self, x1: float, y1: float, x2: float, y2: float, layer: str) -> None:
        self._entities.append(
            f"0\nLINE\n8\n{layer}\n10\n{x1:.3f}\n20\n{y1:.3f}\n30\n0.0\n11\n{x2:.3f}\n21\n{y2:.3f}\n31\n0.0"
        )

    def polyline(self, pts: List[Tuple[float, float]], layer: str, closed: bool = False) -> None:
        if len(pts) < 2:
            return
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], layer)
        if closed and len(pts) > 2:
            self.line(pts[-1][0], pts[-1][1], pts[0][0], pts[0][1], layer)

    def rect(self, x: float, y: float, w: float, h: float, layer: str) -> None:
        self.polyline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer=layer, closed=True)

    def circle(self, cx: float, cy: float, r: float, layer: str) -> None:
        self._entities.append(
            f"0\nCIRCLE\n8\n{layer}\n10\n{cx:.3f}\n20\n{cy:.3f}\n30\n0.0\n40\n{r:.3f}"
        )

    def text(
        self,
        x: float,
        y: float,
        txt: str,
        height: float,
        layer: str,
        halign: int = 0,
        valign: int = 0,
        rot: float = 0.0,
    ) -> None:
        clean = txt.replace("\n", " ")
        parts = [
            f"0\nTEXT\n8\n{layer}",
            f"10\n{x:.3f}\n20\n{y:.3f}\n30\n0.0",
            f"40\n{height:.3f}\n1\n{clean}",
        ]
        if rot != 0.0:
            parts.append(f"50\n{rot:.2f}")
        if halign != 0 or valign != 0:
            parts.append(f"72\n{halign}\n73\n{valign}\n11\n{x:.3f}\n21\n{y:.3f}\n31\n0.0")
        self._entities.append("\n".join(parts))

    def dim_h(self, x1: float, x2: float, y: float, label: str, layer: str = "COTATIONS", txt_h: float = 9.0) -> None:
        if abs(x2 - x1) < 1.0:
            return
        self.line(x1, y, x2, y, layer)
        t = 4.5
        self.line(x1 - t, y - t, x1 + t, y + t, layer)
        self.line(x2 - t, y - t, x2 + t, y + t, layer)
        self.line(x1, y - 7, x1, y + 7, layer)
        self.line(x2, y - 7, x2, y + 7, layer)
        self.text((x1 + x2) / 2.0, y + 5.0, label, txt_h, layer, halign=1, valign=1)

    def dim_v(self, x: float, y1: float, y2: float, label: str, layer: str = "COTATIONS", txt_h: float = 9.0) -> None:
        if abs(y2 - y1) < 1.0:
            return
        self.line(x, y1, x, y2, layer)
        t = 4.5
        self.line(x - t, y1 - t, x + t, y1 + t, layer)
        self.line(x - t, y2 - t, x + t, y2 + t, layer)
        self.line(x - 7, y1, x + 7, y1, layer)
        self.line(x - 7, y2, x + 7, y2, layer)
        self.text(x - 6.0, (y1 + y2) / 2.0, label, txt_h, layer, halign=1, valign=1, rot=90.0)

    def hatch_ground(self, x1: float, x2: float, y: float, step: float = 20.0, size: float = 10.0, layer: str = "REMBLAI") -> None:
        """Hachures conventionnelles de sol d'assise (traits obliques 45 deg)."""
        self.line(x1, y, x2, y, layer)
        xh = min(x1, x2) + 8.0
        xmax = max(x1, x2) - 4.0
        while xh <= xmax:
            self.line(xh, y, xh - size, y - size, layer)
            xh += step

    def hatch_concrete(self, x: float, y: float, w: float, h: float, step: float = 24.0, layer: str = "REMBLAI") -> None:
        """Hachures légères de béton coupé (traits à 45 deg espacés)."""
        d = min(w, h, 14.0)
        xh = x + 10.0
        while xh < x + w - 4.0:
            self.line(xh, y, xh - d * 0.7, y + d * 0.7, layer)
            xh += step

    def cut_line(self, x1: float, y1: float, x2: float, y2: float, label: str, layer: str = "C-INDIC_COUPES") -> None:
        """Dessine un trait de coupe normalisé avec lettres et flèches."""
        self.line(x1, y1, x2, y2, layer)
        dx, dy = x2 - x1, y2 - y1
        ln = max(1e-3, math.hypot(dx, dy))
        ux, uy = dx / ln, dy / ln
        # Perpendiculaire pour flèches
        nx, ny = -uy * 16.0, ux * 16.0
        for px, py in ((x1, y1), (x2, y2)):
            self.line(px, py, px + nx, py + ny, layer)
            self.line(px + nx, py + ny, px + nx - ux * 5 - nx * 0.25, py + ny - uy * 5 - ny * 0.25, layer)
            self.line(px + nx, py + ny, px + nx + ux * 5 - nx * 0.25, py + ny + uy * 5 - ny * 0.25, layer)
            self.text(px + nx * 1.4, py + ny * 1.4, label, 10.0, layer, halign=1, valign=1)

    def leader(
        self,
        x_target: float,
        y_target: float,
        x_elbow: float,
        y_elbow: float,
        x_end: float,
        label: str,
        layer: str = "TEXTES",
        txt_h: float = 8.5,
    ) -> None:
        self.polyline([(x_target, y_target), (x_elbow, y_elbow), (x_end, y_elbow)], layer=layer, closed=False)
        self.circle(x_target, y_target, 2.2, layer)
        ha = 0 if x_end >= x_elbow else 2
        offset = 4.0 if ha == 0 else -4.0
        self.text(x_end + offset, y_elbow + 2.0, label, txt_h, layer, halign=ha, valign=1)

    def draw_mini_schema(self, cx: float, cy: float, shape: str, layer: str = "ACIER_PRINC") -> None:
        """Dessine un mini-croquis de façonnage vectoriel dans la colonne SCHEMA de la nomenclature."""
        if shape == "u_up":
            self.polyline([(cx - 18, cy + 5), (cx - 18, cy - 4), (cx + 18, cy - 4), (cx + 18, cy + 5)], layer)
        elif shape == "L":
            self.polyline([(cx - 14, cy + 6), (cx - 14, cy - 5), (cx + 16, cy - 5)], layer)
        elif shape == "vert":
            self.line(cx, cy - 6, cx, cy + 6, layer)
        elif shape == "epingle":
            self.polyline([(cx - 14, cy + 3), (cx - 14, cy - 3), (cx + 14, cy - 3), (cx + 14, cy + 3)], layer)
        else:
            self.line(cx - 18, cy, cx + 18, cy, layer)

    def build(self) -> str:
        layer_defs = [
            f"0\nLAYER\n2\n{name}\n70\n0\n62\n{color}\n6\n{ltype}"
            for name, color, ltype in self._layers
        ]
        ltype_table = (
            "0\nTABLE\n2\nLTYPE\n70\n2\n"
            "0\nLTYPE\n2\nCONTINUOUS\n70\n0\n3\nSolid line\n72\n65\n73\n0\n40\n0.0\n"
            "0\nLTYPE\n2\nDASHED\n70\n0\n3\nDashed __ __ __\n72\n65\n73\n2\n40\n15.0\n49\n10.0\n49\n-5.0\n"
            "0\nENDTAB"
        )
        return (
            "0\nSECTION\n2\nHEADER\n"
            "9\n$ACADVER\n1\nAC1009\n"
            "0\nENDSEC\n"
            "0\nSECTION\n2\nTABLES\n"
            f"{ltype_table}\n"
            f"0\nTABLE\n2\nLAYER\n70\n{len(self._layers)}\n"
            + "\n".join(layer_defs)
            + "\n0\nENDTAB\n0\nENDSEC\n"
            "0\nSECTION\n2\nENTITIES\n"
            + "\n".join(self._entities)
            + "\n0\nENDSEC\n0\nEOF\n"
        )


def _find_sec(res: Bael91Result, *keywords: str) -> Optional[SectionDesign]:
    for s in res.sections:
        txt = f"{s.ensemble} {s.lieu}".lower()
        if all(k.lower() in txt for k in keywords):
            return s
    return res.sections[0] if res.sections else None


def export_bael91_dxf(
    res: Bael91Result,
    out_path: Path,
    tetes_res: Optional[TetesResult] = None,
) -> Path:
    """Génère la planche complète Béton Armé & Coffrage (Dalot + Têtes + Détail A + Nomenclature) en DXF (cm)."""
    p = res.params
    pt = tetes_res.params_tetes if tetes_res else TetesParams()
    dxf = _DxfWriter()

    # Calques normalisés inspirés des plans types SETRA / Bureau d'Études
    dxf.add_layer("BETON", 7, "CONTINUOUS")
    dxf.add_layer("COFFRAGE_AXES", 9, "DASHED")
    dxf.add_layer("C-INDIC_COUPES", 6, "DASHED")
    dxf.add_layer("REMBLAI", 8, "CONTINUOUS")
    dxf.add_layer("ACIER_PRINC", 1, "CONTINUOUS")
    dxf.add_layer("ACIER_TRANS", 5, "CONTINUOUS")
    dxf.add_layer("COTATIONS", 3, "CONTINUOUS")
    dxf.add_layer("TEXTES", 2, "CONTINUOUS")
    dxf.add_layer("CARTOUCHE", 7, "CONTINUOUS")

    # Dimensions en centimètres (1 m = 100 cm)
    n_alv = p.nb_alveoles
    L0 = p.ouverture * 100.0
    H0 = p.hauteur * 100.0
    e_tab = p.ep_tablier * 100.0
    e_rad = p.ep_radier * 100.0
    e_ext = p.ep_piedroit_ext * 100.0
    e_int = p.ep_piedroit_int * 100.0 if n_alv > 1 else 0.0
    Hr = p.hauteur_remblai * 100.0
    c = max(2.0, p.enrobage_cm)

    larg_tot = n_alv * L0 + 2.0 * e_ext + max(0, n_alv - 1) * e_int
    haut_tot = H0 + e_tab + e_rad
    L_dalot_m = res.longueur_biaise if (p.est_biais and res.longueur_biaise > 0) else max(4.0, p.largeur_plateforme)
    L_dalot = L_dalot_m * 100.0

    h_max_cm = (tetes_res.h_mur_max if tetes_res else (p.ep_radier + p.hauteur + p.ep_tablier + p.hauteur_remblai)) * 100.0
    l_aile_cm = (tetes_res.longueur_aile if tetes_res else max(1.20, (h_max_cm / 100.0 - pt.hauteur_bout_m) * pt.pente_talus)) * 100.0
    h_front_cm = (tetes_res.h_front if tetes_res else max(0.30, p.hauteur_remblai + pt.rehausse_front)) * 100.0
    h_bout_cm = pt.hauteur_bout_m * 100.0
    ep_ma = pt.ep_mur_aile * 100.0
    b_sem = max(pt.larg_semelle, pt.larg_patin + pt.ep_mur_aile + 0.25) * 100.0
    l_pat = pt.larg_patin * 100.0
    l_tal = max(15.0, b_sem - l_pat - ep_ma)
    ep_sem = pt.ep_semelle * 100.0
    ep_fr = pt.ep_mur_front * 100.0
    prof_pf = pt.prof_parafouille * 100.0
    ep_pf = pt.ep_parafouille * 100.0
    alpha_rad = math.radians(max(5.0, min(60.0, pt.angle_evasement_deg)))

    dx_wing = l_aile_cm * math.cos(alpha_rad)
    dy_wing = l_aile_cm * math.sin(alpha_rad)

    # Calcul dynamique de la mise en page PAYSAGE (style SETRA / plan type) :
    # - Bande 1 (bas)   : Nomenclature | Justification BAEL 91 | Prescriptions | Cartouche
    # - Bande 2 (milieu): Coupes Têtes (C-C, D-D, E-E) | Détail A (Noeud d'angle 1/10)
    # - Bande 3 (haut)  : Vue en Plan | Coupe Transversale B-B | Coupe Longitudinale A-A
    nrow_h = 20.0
    n_nom_rows = 8 + (4 if tetes_res else 0)
    n_sec_rows = len(res.sections) + (len(tetes_res.sections) if tetes_res else 0)
    band1_h = max(240.0, (n_sec_rows + 1) * nrow_h, (n_nom_rows + 2) * nrow_h)
    band1_top = 30.0 + band1_h

    ty_c = band1_top + 140.0
    band2_h = max(h_max_cm + prof_pf + 20.0, h_front_cm, 65.0 * 2.5)
    band2_top = ty_c + band2_h + 110.0

    # Bande 3 (Haut) : Vue en Plan | Coupe Transversale B-B | Coupe Longitudinale A-A
    px0 = 140.0 + dx_wing
    py0 = band2_top + dy_wing + 120.0
    ox = px0 + L_dalot + dx_wing + 260.0
    oy = band2_top + max(140.0, prof_pf + 95.0)
    lx = ox + larg_tot + l_aile_cm + 240.0
    ly = oy

    # --- 1. COUPE TRANSVERSALE B-B (DALOT) ---
    dxf.rect(ox - 10.0, oy - 10.0, larg_tot + 20.0, 10.0, "REMBLAI")
    dxf.hatch_ground(ox - 20.0, ox + larg_tot + 20.0, oy - 10.0)
    dxf.hatch_concrete(ox, oy, larg_tot, e_rad)
    dxf.hatch_concrete(ox, oy + e_rad + H0, larg_tot, e_tab)
    dxf.text(ox + larg_tot / 2.0, oy - 7.5, "BETON DE PROPRETE ep.10cm (150 kg/m3)", 7.0, "REMBLAI", halign=1)

    if Hr > 0:
        dxf.line(ox - 65.0, oy + haut_tot + Hr, ox + larg_tot + 65.0, oy + haut_tot + Hr, "REMBLAI")
        # Corps de chaussée (asphalte 6 cm + couche de forme)
        dxf.line(ox - 65.0, oy + haut_tot + Hr - 10.0, ox + larg_tot + 65.0, oy + haut_tot + Hr - 10.0, "REMBLAI")
        dxf.line(ox - 65.0, oy + haut_tot, ox, oy + haut_tot, "REMBLAI")
        dxf.line(ox + larg_tot, oy + haut_tot, ox + larg_tot + 65.0, oy + haut_tot, "REMBLAI")
        x_h = ox - 45.0
        while x_h < ox + larg_tot + 45.0:
            dxf.line(x_h, oy + haut_tot + Hr, x_h - 10.0, oy + haut_tot + Hr - 10.0, "REMBLAI")
            x_h += 24.0
        dxf.text(ox + larg_tot / 2.0, oy + haut_tot + Hr + 10.0, f"CORPS DE CHAUSSEE / REMBLAI (Hr = {p.hauteur_remblai:.2f} m)", 10.0, "TEXTES", halign=1)

    dxf.rect(ox, oy, larg_tot, haut_tot, "BETON")
    cell_xs: List[float] = []
    cur_x = ox + e_ext
    for i in range(n_alv):
        dxf.rect(cur_x, oy + e_rad, L0, H0, "BETON")
        cell_xs.append(cur_x)
        dxf.text(cur_x + L0 / 2.0, oy + e_rad + H0 / 2.0, f"ALVEOLE {i+1} ({p.ouverture:.2f}x{p.hauteur:.2f}m)", 9.5, "TEXTES", halign=1)
        cur_x += L0 + e_int

    y_tab_inf = oy + e_rad + H0 + c
    y_tab_sup = oy + haut_tot - c
    dxf.polyline([(ox + c, y_tab_sup - 12.0), (ox + c, y_tab_sup), (ox + larg_tot - c, y_tab_sup), (ox + larg_tot - c, y_tab_sup - 12.0)], "ACIER_PRINC")
    dxf.polyline([(ox + c, y_tab_inf + 10.0), (ox + c, y_tab_inf), (ox + larg_tot - c, y_tab_inf), (ox + larg_tot - c, y_tab_inf + 10.0)], "ACIER_PRINC")

    y_rad_inf = oy + c
    y_rad_sup = oy + e_rad - c
    dxf.polyline([(ox + c, y_rad_sup - 10.0), (ox + c, y_rad_sup), (ox + larg_tot - c, y_rad_sup), (ox + larg_tot - c, y_rad_sup - 10.0)], "ACIER_PRINC")
    dxf.polyline([(ox + c, y_rad_inf + 12.0), (ox + c, y_rad_inf), (ox + larg_tot - c, y_rad_inf), (ox + larg_tot - c, y_rad_inf + 12.0)], "ACIER_PRINC")

    pied_centers = [ox + e_ext / 2.0]
    for i in range(n_alv - 1):
        pied_centers.append(cell_xs[i] + L0 + e_int / 2.0)
    pied_centers.append(ox + larg_tot - e_ext / 2.0)

    for idx, px in enumerate(pied_centers):
        half_e = (e_ext / 2.0) if (idx == 0 or idx == len(pied_centers) - 1) else (e_int / 2.0)
        x_l = px - half_e + c
        x_r = px + half_e - c
        dxf.polyline([(x_l + 15.0, oy + c), (x_l, oy + c), (x_l, oy + haut_tot - c), (x_l + 15.0, oy + haut_tot - c)], "ACIER_PRINC")
        dxf.polyline([(x_r - 15.0, oy + c), (x_r, oy + c), (x_r, oy + haut_tot - c), (x_r - 15.0, oy + haut_tot - c)], "ACIER_PRINC")

    # Équerres d'angle (Rep.7) aux 4 coins extérieurs
    l_eq = min(45.0, max(25.0, p.ouverture * 20.0))
    dxf.polyline([(ox + c, oy + haut_tot - c - l_eq), (ox + c, oy + haut_tot - c), (ox + c + l_eq, oy + haut_tot - c)], "ACIER_PRINC")
    dxf.polyline([(ox + larg_tot - c - l_eq, oy + haut_tot - c), (ox + larg_tot - c, oy + haut_tot - c), (ox + larg_tot - c, oy + haut_tot - c - l_eq)], "ACIER_PRINC")

    # Épingles anti-flambement (Rep.14) dans les piédroits & Chaises (Rep.16) dans tablier/radier
    for idx, px in enumerate(pied_centers):
        half_e = (e_ext / 2.0) if (idx == 0 or idx == len(pied_centers) - 1) else (e_int / 2.0)
        for frac_y in (0.30, 0.55, 0.80):
            ye = oy + e_rad + H0 * frac_y
            dxf.line(px - half_e + c, ye, px + half_e - c, ye, "ACIER_TRANS")
    for xc_ch in (ox + e_ext + L0 * 0.28, ox + e_ext + L0 * 0.72):
        dxf.polyline([(xc_ch - 8, y_tab_inf), (xc_ch - 8, y_tab_sup), (xc_ch + 8, y_tab_sup), (xc_ch + 8, y_tab_inf)], "ACIER_TRANS")
        dxf.polyline([(xc_ch - 8, y_rad_inf), (xc_ch - 8, y_rad_sup), (xc_ch + 8, y_rad_sup), (xc_ch + 8, y_rad_inf)], "ACIER_TRANS")

    x_rep = ox + 15.0
    while x_rep < ox + larg_tot - 12.0:
        dxf.circle(x_rep, y_tab_sup - 2.5, 1.8, "ACIER_TRANS")
        dxf.circle(x_rep, y_tab_inf + 2.5, 1.8, "ACIER_TRANS")
        dxf.circle(x_rep, y_rad_sup - 2.5, 1.8, "ACIER_TRANS")
        dxf.circle(x_rep, y_rad_inf + 2.5, 1.8, "ACIER_TRANS")
        x_rep += 22.0

    sec_tab_trav = (_find_sec(res, "Tablier", "travée") or _find_sec(res, "Tablier")).choix_texte
    sec_tab_app = (_find_sec(res, "Tablier", "Appui") or _find_sec(res, "Tablier")).choix_texte
    sec_rad = (_find_sec(res, "Radier") or _find_sec(res, "Tablier")).choix_texte
    sec_pied = (_find_sec(res, "Piédroit") or res.sections[-1]).choix_texte

    dxf.leader(ox + e_ext + L0 * 0.45, y_tab_inf, ox + e_ext + L0 * 0.45, oy + haut_tot + 38.0, ox + e_ext + L0 * 0.45 + 65.0, f"Rep.2 Tablier inf.: {sec_tab_trav}", "TEXTES")
    dxf.leader(ox + e_ext + L0 * 0.15, y_tab_sup, ox + e_ext + L0 * 0.15, oy + haut_tot + 62.0, ox + e_ext + L0 * 0.15 - 80.0, f"Rep.5/10 Tablier sup.: {sec_tab_app}", "TEXTES")
    dxf.leader(ox + e_ext + L0 * 0.50, y_rad_sup, ox + e_ext + L0 * 0.50, oy - 38.0, ox + e_ext + L0 * 0.50 + 60.0, f"Rep.1/4 Radier: {sec_rad}", "TEXTES")
    dxf.leader(ox + c, oy + e_rad + H0 * 0.55, ox - 35.0, oy + e_rad + H0 * 0.55, ox - 115.0, f"Rep.3/6 Piedroit: {sec_pied}", "TEXTES")
    dxf.leader(ox + e_ext / 2.0, oy + e_rad + H0 * 0.30, ox - 35.0, oy + e_rad + H0 * 0.30, ox - 115.0, "Rep.14 Epingles HA8 (2/m2)", "TEXTES")

    dxf.dim_h(ox, ox + larg_tot, oy - 80.0, f"Largeur totale = {larg_tot:.0f} cm ({larg_tot/100:.2f} m)")
    cx = ox
    dxf.dim_h(cx, cx + e_ext, oy - 24.0, f"{e_ext:.0f}", txt_h=8.0)
    cx += e_ext
    for i in range(n_alv):
        dxf.dim_h(cx, cx + L0, oy - 24.0, f"{L0:.0f}", txt_h=8.0)
        cx += L0
        e_next = e_ext if i == n_alv - 1 else e_int
        dxf.dim_h(cx, cx + e_next, oy - 24.0, f"{e_next:.0f}", txt_h=8.0)
        cx += e_next

    dxf.dim_v(ox + larg_tot + 35.0, oy, oy + e_rad, f"{e_rad:.0f}", txt_h=8.0)
    dxf.dim_v(ox + larg_tot + 35.0, oy + e_rad, oy + e_rad + H0, f"{H0:.0f}", txt_h=8.0)
    dxf.dim_v(ox + larg_tot + 35.0, oy + e_rad + H0, oy + haut_tot, f"{e_tab:.0f}", txt_h=8.0)
    dxf.dim_v(ox + larg_tot + 75.0, oy, oy + haut_tot, f"H tot = {haut_tot:.0f} cm")
    if Hr > 0:
        dxf.dim_v(ox + larg_tot + 75.0, oy + haut_tot, oy + haut_tot + Hr, f"Hr = {Hr:.0f} cm")

    dxf.text(ox + larg_tot / 2.0, oy - 120.0, f"1. COUPE TRANSVERSALE B-B (ECHELLE 1/25 | c = {c:.1f} cm)", 12.0, "TEXTES", halign=1)

    # --- 2. COUPE LONGITUDINALE A-A (DALOT + TETES AMONT & AVAL) ---
    dxf.rect(lx - 10.0, ly - 10.0, L_dalot + 20.0, 10.0, "REMBLAI")
    dxf.hatch_ground(lx - l_aile_cm - 10.0, lx + L_dalot + l_aile_cm + 10.0, ly - 10.0)
    dxf.hatch_concrete(lx, ly, L_dalot, e_rad)
    dxf.hatch_concrete(lx, ly + e_rad + H0, L_dalot, e_tab)
    dxf.rect(lx, ly, L_dalot, haut_tot, "BETON")
    dxf.line(lx, ly + e_rad, lx + L_dalot, ly + e_rad, "BETON")
    dxf.line(lx, ly + e_rad + H0, lx + L_dalot, ly + e_rad + H0, "BETON")

    dxf.line(lx, ly + h_max_cm, lx + L_dalot, ly + h_max_cm, "REMBLAI")
    dxf.line(lx, ly + h_max_cm, lx - l_aile_cm, ly + h_bout_cm, "REMBLAI")
    dxf.line(lx + L_dalot, ly + h_max_cm, lx + L_dalot + l_aile_cm, ly + h_bout_cm, "REMBLAI")
    # Barbules de talus (style plan type SETRA)
    for k_t in range(1, 10):
        t_frac = k_t / 10.0
        tick_l = 12.0 if k_t % 2 == 1 else 6.0
        xt1 = lx - t_frac * l_aile_cm
        yt1 = ly + h_max_cm - t_frac * (h_max_cm - h_bout_cm)
        dxf.line(xt1, yt1, xt1, yt1 - tick_l, "REMBLAI")
        xt2 = lx + L_dalot + t_frac * l_aile_cm
        dxf.line(xt2, yt2 := yt1, xt2, yt2 - tick_l, "REMBLAI")

    dxf.line(lx + c, ly + c, lx + L_dalot - c, ly + c, "ACIER_PRINC")
    dxf.line(lx + c, ly + e_rad - c, lx + L_dalot - c, ly + e_rad - c, "ACIER_PRINC")
    dxf.line(lx + c, ly + e_rad + H0 + c, lx + L_dalot - c, ly + e_rad + H0 + c, "ACIER_PRINC")
    dxf.line(lx + c, ly + haut_tot - c, lx + L_dalot - c, ly + haut_tot - c, "ACIER_PRINC")
    # Chaises de montage (Rep.16) dans tablier et radier
    for xc in (lx + L_dalot * 0.25, lx + L_dalot * 0.50, lx + L_dalot * 0.75):
        dxf.polyline([(xc - 10, ly + e_rad + H0 + c), (xc - 10, ly + haut_tot - c), (xc + 10, ly + haut_tot - c), (xc + 10, ly + e_rad + H0 + c)], "ACIER_TRANS")
        dxf.polyline([(xc - 10, ly + c), (xc - 10, ly + e_rad - c), (xc + 10, ly + e_rad - c), (xc + 10, ly + c)], "ACIER_TRANS")
    esp_vis = max(18.0, float(res.sections[0].espacement_cm if res.sections else 15.0))
    xr = lx + 14.0
    while xr < lx + L_dalot - 12.0:
        dxf.line(xr, ly + c, xr, ly + haut_tot - c, "ACIER_TRANS")
        xr += esp_vis

    for side in (-1, 1):
        x_f = lx if side == -1 else lx + L_dalot
        xf0 = x_f if side == -1 else x_f - ep_fr
        dxf.rect(xf0, ly + haut_tot, ep_fr, h_front_cm, "BETON")
        dxf.line(xf0 + c, ly + haut_tot, xf0 + c, ly + haut_tot + h_front_cm - c, "ACIER_PRINC")
        dxf.line(xf0 + ep_fr - c, ly + haut_tot, xf0 + ep_fr - c, ly + haut_tot + h_front_cm - c, "ACIER_PRINC")

        xp0 = x_f if side == -1 else x_f - ep_pf
        dxf.rect(xp0, ly - prof_pf, ep_pf, prof_pf, "BETON")
        dxf.polyline([(xp0 + c, ly), (xp0 + c, ly - prof_pf + c), (xp0 + ep_pf - c, ly - prof_pf + c), (xp0 + ep_pf - c, ly)], "ACIER_PRINC")

        x_tip = x_f + side * l_aile_cm
        dxf.polyline([(x_f, ly), (x_f, ly + h_max_cm), (x_tip, ly + h_bout_cm), (x_tip, ly)], "BETON", closed=True)
        xs0 = min(x_f, x_tip)
        dxf.rect(xs0, ly, l_aile_cm, ep_sem, "BETON")
        # Ferraillage en élévation du mur en aile (T1 verticaux dégressifs + T3 semelle + T2 filants)
        dxf.line(xs0 + c, ly + c, xs0 + l_aile_cm - c, ly + c, "ACIER_PRINC")
        dxf.line(xs0 + c, ly + ep_sem - c, xs0 + l_aile_cm - c, ly + ep_sem - c, "ACIER_PRINC")
        for kw in range(1, 8):
            frac = kw / 8.0
            xw_b = x_f + side * frac * l_aile_cm
            hw_b = h_max_cm - frac * (h_max_cm - h_bout_cm) - c
            if hw_b > ly + ep_sem + 5.0 - ly:
                dxf.line(xw_b, ly + c, xw_b, ly + hw_b, "ACIER_PRINC")
        dxf.line(x_f + side * c, ly + h_max_cm - c, x_tip - side * c, ly + h_bout_cm - c, "ACIER_TRANS")

    dxf.text(lx - l_aile_cm / 2.0, ly + h_max_cm + 15.0, "TETE AMONT", 10.0, "TEXTES", halign=1)
    dxf.text(lx + L_dalot + l_aile_cm / 2.0, ly + h_max_cm + 15.0, "TETE AVAL", 10.0, "TEXTES", halign=1)
    dxf.dim_h(lx - l_aile_cm, lx, ly - prof_pf - 30.0, f"L_aile = {l_aile_cm:.0f} cm", txt_h=8.5)
    dxf.dim_h(lx, lx + L_dalot, ly - prof_pf - 30.0, f"L_dalot = {L_dalot:.0f} cm ({L_dalot_m:.2f} m)")
    dxf.dim_h(lx + L_dalot, lx + L_dalot + l_aile_cm, ly - prof_pf - 30.0, f"L_aile = {l_aile_cm:.0f} cm", txt_h=8.5)
    dxf.dim_v(lx + L_dalot + l_aile_cm + 28.0, ly, ly + h_bout_cm, f"h_bout={h_bout_cm:.0f}", txt_h=8.0)
    dxf.dim_v(lx - l_aile_cm - 28.0, ly - prof_pf, ly, f"prof={prof_pf:.0f}", txt_h=8.0)
    dxf.dim_v(lx - l_aile_cm - 58.0, ly, ly + h_max_cm, f"H_max={h_max_cm:.0f}", txt_h=8.5)
    dxf.text(lx + L_dalot / 2.0, ly - prof_pf - 65.0, "2. COUPE LONGITUDINALE A-A (DALOT + TETES AMONT & AVAL | ECH. 1/50)", 12.0, "TEXTES", halign=1)

    # ==========================================================================
    # BANDE 3 GAUCHE : VUE EN PLAN GENERALE (alignée en haut avec B-B et A-A)
    # ==========================================================================

    # --- 3. VUE EN PLAN GENERALE ---
    dxf.rect(px0, py0, L_dalot, larg_tot, "BETON")
    cy_p = py0 + e_ext
    for i in range(n_alv):
        dxf.line(px0, cy_p, px0 + L_dalot, cy_p, "COFFRAGE_AXES")
        dxf.line(px0, cy_p + L0, px0 + L_dalot, cy_p + L0, "COFFRAGE_AXES")
        cy_p += L0 + e_int

    dxf.rect(px0, py0, ep_fr, larg_tot, "BETON")
    dxf.rect(px0 + L_dalot - ep_fr, py0, ep_fr, larg_tot, "BETON")
    dxf.rect(px0 - ep_pf, py0, ep_pf, larg_tot, "COFFRAGE_AXES")
    dxf.rect(px0 + L_dalot, py0, ep_pf, larg_tot, "COFFRAGE_AXES")

    for side_x in (-1.0, 1.0):
        x_end = px0 if side_x < 0 else px0 + L_dalot
        for side_y in (-1.0, 1.0):
            y_end = py0 if side_y < 0 else py0 + larg_tot
            ux = side_x * math.cos(alpha_rad)
            uy = side_y * math.sin(alpha_rad)
            nx = -side_x * math.sin(alpha_rad)
            ny = side_y * math.cos(alpha_rad)

            s_in = l_pat + ep_ma / 2.0
            s_out = l_tal + ep_ma / 2.0
            sem_pts = [
                (x_end - nx * s_in, y_end - ny * s_in),
                (x_end + ux * l_aile_cm - nx * s_in, y_end + uy * l_aile_cm - ny * s_in),
                (x_end + ux * l_aile_cm + nx * s_out, y_end + uy * l_aile_cm + ny * s_out),
                (x_end + nx * s_out, y_end + ny * s_out),
            ]
            dxf.polyline(sem_pts, "COFFRAGE_AXES", closed=True)

            t2 = ep_ma / 2.0
            w_pts = [
                (x_end - nx * t2, y_end - ny * t2),
                (x_end + ux * l_aile_cm - nx * t2, y_end + uy * l_aile_cm - ny * t2),
                (x_end + ux * l_aile_cm + nx * t2, y_end + uy * l_aile_cm + ny * t2),
                (x_end + nx * t2, y_end + ny * t2),
            ]
            dxf.polyline(w_pts, "BETON", closed=True)

    # Grille de ferraillage en plan (Tablier / Radier : barres longitudinales + transversales)
    for kb in range(1, 6):
        yb_p = py0 + (kb / 6.0) * larg_tot
        dxf.line(px0 + c, yb_p, px0 + L_dalot - c, yb_p, "ACIER_TRANS")
    xp_b = px0 + 25.0
    while xp_b < px0 + L_dalot - 20.0:
        dxf.line(xp_b, py0 + c, xp_b, py0 + larg_tot - c, "ACIER_PRINC")
        xp_b += 35.0
    dxf.text(px0 + L_dalot * 0.5, py0 + larg_tot * 0.5 + 14.0, "NAPPE TABLIER / RADIER (HA)", 8.5, "TEXTES", halign=1)

    dx_wing = l_aile_cm * math.cos(alpha_rad)
    dy_wing = l_aile_cm * math.sin(alpha_rad)
    # Traits de coupe normalisés A-A (longitudinal) & B-B (transversal) sur la Vue en Plan
    dxf.cut_line(px0 - dx_wing - 20.0, py0 + larg_tot / 2.0, px0 + L_dalot + dx_wing + 20.0, py0 + larg_tot / 2.0, "A")
    dxf.cut_line(px0 + L_dalot / 2.0, py0 - 25.0, px0 + L_dalot / 2.0, py0 + larg_tot + 25.0, "B")

    dxf.dim_h(px0, px0 + L_dalot, py0 - dy_wing - 45.0, f"L_dalot = {L_dalot:.0f} cm")
    dxf.dim_v(px0 - dx_wing - 45.0, py0, py0 + larg_tot, f"W_tot = {larg_tot:.0f} cm")
    dxf.text(px0 + L_dalot / 2.0, py0 - dy_wing - 85.0, f"3. VUE EN PLAN GENERALE (EVASEMENT alpha={pt.angle_evasement_deg:.0f} deg | ECH. 1/50)", 12.0, "TEXTES", halign=1)

    # --- 4. BANDE 2 (MILIEU) : COUPES TYPES DES TETES (C-C, D-D, E-E) + DETAIL A ---
    sec_ma = tetes_res.sections[0].choix_texte if (tetes_res and len(tetes_res.sections) > 0) else "HA 12, e = 10 cm"
    sec_sem = tetes_res.sections[1].choix_texte if (tetes_res and len(tetes_res.sections) > 1) else "HA 10, e = 13 cm"
    sec_fr = tetes_res.sections[2].choix_texte if (tetes_res and len(tetes_res.sections) > 2) else "HA 10, e = 25 cm"
    sec_pf = tetes_res.sections[3].choix_texte if (tetes_res and len(tetes_res.sections) > 3) else "HA 10, e = 24 cm"

    wing_proj = l_aile_cm * math.sin(alpha_rad)
    ef_x = px0 + (L_dalot - larg_tot) / 2.0
    ef_y = ty_c + prof_pf + 20.0
    tx_c = max(px0 + L_dalot + dx_wing + 180.0, ef_x + larg_tot + wing_proj + 180.0)
    wall_L = [
        (tx_c, ty_c), (tx_c + b_sem, ty_c), (tx_c + b_sem, ty_c + ep_sem),
        (tx_c + l_pat + ep_ma, ty_c + ep_sem), (tx_c + l_pat + ep_ma, ty_c + h_max_cm),
        (tx_c + l_pat, ty_c + h_max_cm), (tx_c + l_pat, ty_c + ep_sem), (tx_c, ty_c + ep_sem),
    ]
    dxf.polyline(wall_L, "BETON", closed=True)
    dxf.polyline([(tx_c + l_pat + ep_ma - c, ty_c + h_max_cm - c), (tx_c + l_pat + ep_ma - c, ty_c + c), (tx_c + c, ty_c + c)], "ACIER_PRINC")
    dxf.line(tx_c + l_pat + c, ty_c + ep_sem, tx_c + l_pat + c, ty_c + h_max_cm - c, "ACIER_PRINC")
    dxf.polyline([(tx_c + c, ty_c + c), (tx_c + b_sem - c, ty_c + c), (tx_c + b_sem - c, ty_c + ep_sem - c), (tx_c + c, ty_c + ep_sem - c)], "ACIER_PRINC")
    yr_ma = ty_c + ep_sem + 15.0
    while yr_ma < ty_c + h_max_cm - 10.0:
        dxf.circle(tx_c + l_pat + ep_ma - c - 2.5, yr_ma, 1.8, "ACIER_TRANS")
        dxf.circle(tx_c + l_pat + c + 2.5, yr_ma, 1.8, "ACIER_TRANS")
        yr_ma += 22.0
    dxf.dim_h(tx_c, tx_c + b_sem, ty_c - 28.0, f"B={b_sem:.0f}", txt_h=8.0)
    dxf.dim_h(tx_c, tx_c + l_pat, ty_c + ep_sem + 16.0, f"patin={l_pat:.0f}", txt_h=7.5)
    dxf.dim_v(tx_c + b_sem + 25.0, ty_c, ty_c + ep_sem, f"{ep_sem:.0f}", txt_h=7.5)
    dxf.dim_v(tx_c + b_sem + 55.0, ty_c, ty_c + h_max_cm, f"H={h_max_cm:.0f}", txt_h=8.0)
    dxf.leader(tx_c + l_pat + ep_ma - c, ty_c + h_max_cm * 0.55, tx_c + l_pat + ep_ma + 40.0, ty_c + h_max_cm * 0.55, tx_c + l_pat + ep_ma + 95.0, f"T1 Voile: {sec_ma}", "TEXTES")
    dxf.leader(tx_c + b_sem * 0.7, ty_c + ep_sem - c, tx_c + b_sem * 0.7, ty_c - 55.0, tx_c + b_sem + 30.0, f"T3 Semelle: {sec_sem}", "TEXTES")
    dxf.text(tx_c + b_sem / 2.0, ty_c - 85.0, "COUPE C-C : MUR EN AILE", 10.0, "TEXTES", halign=1)

    tx_d = tx_c + b_sem + 240.0
    dxf.rect(tx_d, ty_c, ep_fr, h_front_cm, "BETON")
    dxf.line(tx_d + c, ty_c + c, tx_d + c, ty_c + h_front_cm - c, "ACIER_PRINC")
    dxf.line(tx_d + ep_fr - c, ty_c + c, tx_d + ep_fr - c, ty_c + h_front_cm - c, "ACIER_PRINC")
    for yf_d in range(int(ty_c + 15), int(ty_c + h_front_cm - 8), 20):
        dxf.circle(tx_d + c + 2.5, float(yf_d), 1.6, "ACIER_TRANS")
        dxf.circle(tx_d + ep_fr - c - 2.5, float(yf_d), 1.6, "ACIER_TRANS")
    dxf.dim_h(tx_d, tx_d + ep_fr, ty_c - 28.0, f"{ep_fr:.0f}", txt_h=7.5)
    dxf.dim_v(tx_d + ep_fr + 24.0, ty_c, ty_c + h_front_cm, f"Hf={h_front_cm:.0f}", txt_h=8.0)
    dxf.leader(tx_d + ep_fr - c, ty_c + h_front_cm * 0.5, tx_d + ep_fr + 30.0, ty_c + h_front_cm * 0.5, tx_d + ep_fr + 80.0, f"T5 Front: {sec_fr}", "TEXTES")
    dxf.text(tx_d + ep_fr / 2.0, ty_c - 85.0, "COUPE D-D : FRONT", 10.0, "TEXTES", halign=1)

    tx_e = tx_d + ep_fr + 220.0
    dxf.rect(tx_e, ty_c, ep_pf, prof_pf, "BETON")
    dxf.polyline([(tx_e + c, ty_c + prof_pf), (tx_e + c, ty_c + c), (tx_e + ep_pf - c, ty_c + c), (tx_e + ep_pf - c, ty_c + prof_pf)], "ACIER_PRINC")
    for yp_d in range(int(ty_c + 15), int(ty_c + prof_pf - 8), 20):
        dxf.circle(tx_e + c + 2.5, float(yp_d), 1.6, "ACIER_TRANS")
        dxf.circle(tx_e + ep_pf - c - 2.5, float(yp_d), 1.6, "ACIER_TRANS")
    dxf.dim_h(tx_e, tx_e + ep_pf, ty_c - 28.0, f"{ep_pf:.0f}", txt_h=7.5)
    dxf.dim_v(tx_e + ep_pf + 24.0, ty_c, ty_c + prof_pf, f"prof={prof_pf:.0f}", txt_h=8.0)
    dxf.leader(tx_e + ep_pf - c, ty_c + prof_pf * 0.5, tx_e + ep_pf + 30.0, ty_c + prof_pf * 0.5, tx_e + ep_pf + 80.0, f"T7 Parafouille: {sec_pf}", "TEXTES")
    dxf.text(tx_e + ep_pf / 2.0, ty_c - 85.0, "COUPE E-E : PARAFOUILLE", 10.0, "TEXTES", halign=1)

    # DETAIL A : ZOOM NOEUD D'ANGLE (TABLIER / PIEDROIT) - ECHELLE 1/10
    da_x, da_y = tx_e + ep_pf + 230.0, ty_c
    sc_d = 2.5
    w_da, h_da = 65.0 * sc_d, 65.0 * sc_d
    et_d, ep_d, c_d = e_tab * sc_d, e_ext * sc_d, c * sc_d
    dxf.polyline([
        (da_x, da_y), (da_x, da_y + h_da), (da_x + w_da, da_y + h_da),
        (da_x + w_da, da_y + h_da - et_d), (da_x + ep_d, da_y + h_da - et_d), (da_x + ep_d, da_y),
    ], "BETON", closed=True)
    # Aciers détaillés dans le noeud
    dxf.polyline([(da_x + c_d, da_y + 15.0), (da_x + c_d, da_y + h_da - c_d), (da_x + w_da - 15.0, da_y + h_da - c_d)], "ACIER_PRINC")
    dxf.polyline([(da_x + ep_d - c_d, da_y + 15.0), (da_x + ep_d - c_d, da_y + h_da - et_d + c_d), (da_x + w_da - 15.0, da_y + h_da - et_d + c_d)], "ACIER_PRINC")
    # Équerre de renfort Rep.7
    dxf.polyline([(da_x + c_d + 4.0, da_y + h_da - c_d - 75.0), (da_x + c_d + 4.0, da_y + h_da - c_d - 4.0), (da_x + c_d + 75.0, da_y + h_da - c_d - 4.0)], "ACIER_PRINC")
    dxf.circle(da_x + c_d + 8.0, da_y + h_da - c_d - 8.0, 3.0, "ACIER_TRANS")
    dxf.circle(da_x + ep_d - c_d - 8.0, da_y + h_da - et_d + c_d + 8.0, 3.0, "ACIER_TRANS")
    dxf.leader(da_x + c_d + 4.0, da_y + h_da - c_d - 4.0, da_x + w_da + 20.0, da_y + h_da - 20.0, da_x + w_da + 65.0, f"Equerre Rep.7 (ancrage 50d)", "TEXTES")
    dxf.leader(da_x + c_d, da_y + h_da * 0.45, da_x - 30.0, da_y + h_da * 0.45, da_x - 75.0, f"Enrobage c={c:.1f}cm", "TEXTES")
    dxf.text(da_x + w_da / 2.0, da_y - 85.0, "DETAIL A : NOEUD D'ANGLE (ECH. 1/10)", 10.0, "TEXTES", halign=1)

    # VUE DE FACE (ELEVATION TETE AMONT / AVAL) alignée verticalement sous la Vue en Plan (style SETRA)
    # Corps du dalot en élévation + alvéoles
    dxf.rect(ef_x, ef_y, larg_tot, haut_tot, "BETON")
    cur_ef = ef_x + e_ext
    for i in range(n_alv):
        dxf.rect(cur_ef, ef_y + e_rad, L0, H0, "BETON")
        cur_ef += L0 + e_int
    dxf.rect(ef_x, ef_y + haut_tot, larg_tot, h_front_cm, "BETON")
    dxf.rect(ef_x, ef_y - prof_pf, larg_tot, prof_pf, "COFFRAGE_AXES")
    dxf.hatch_ground(ef_x - wing_proj - 15.0, ef_x + larg_tot + wing_proj + 15.0, ef_y - prof_pf)
    for side in (-1.0, 1.0):
        x_in = ef_x if side < 0 else ef_x + larg_tot
        x_out = x_in + side * wing_proj
        dxf.polyline([(x_in, ef_y), (x_in, ef_y + h_max_cm), (x_out, ef_y + h_bout_cm), (x_out, ef_y)], "BETON", closed=True)
        dxf.rect(min(x_in, x_out), ef_y, wing_proj, ep_sem, "BETON")
        dxf.line(x_in, ef_y + h_max_cm, x_out, ef_y + h_bout_cm, "REMBLAI")
        for kt in range(1, 7):
            ft = kt / 7.0
            xt = x_in + side * ft * wing_proj
            yt = ef_y + h_max_cm - ft * (h_max_cm - h_bout_cm)
            dxf.line(xt, yt, xt, yt - (10.0 if kt % 2 == 1 else 5.0), "REMBLAI")
    dxf.dim_h(ef_x - wing_proj, ef_x + larg_tot + wing_proj, ef_y - prof_pf - 28.0, f"Emprise totale tete = {larg_tot + 2*wing_proj:.0f} cm", txt_h=8.0)
    dxf.dim_v(ef_x + larg_tot + wing_proj + 24.0, ef_y, ef_y + h_bout_cm, f"{h_bout_cm:.0f}", txt_h=7.5)
    dxf.dim_v(ef_x + larg_tot + wing_proj + 52.0, ef_y, ef_y + h_max_cm, f"H_max={h_max_cm:.0f}", txt_h=8.0)
    dxf.dim_v(ef_x - wing_proj - 24.0, ef_y - prof_pf, ef_y, f"prof={prof_pf:.0f}", txt_h=7.5)
    dxf.text(ef_x + larg_tot / 2.0, ef_y + haut_tot + h_front_cm * 0.5, "MUR DE FRONT (T5)", 7.5, "TEXTES", halign=1)
    dxf.text(ef_x + larg_tot / 2.0, ef_y - prof_pf * 0.5, "BECHE PARAFOUILLE (T7)", 7.5, "TEXTES", halign=1)
    dxf.text(ef_x + larg_tot / 2.0, ef_y - prof_pf - 65.0, "ELEVATION : TETE AMONT / AVAL", 10.0, "TEXTES", halign=1)

    # ==========================================================================
    # BANDE 1 (BAS, y = 20) : NOMENCLATURE AVEC SCHEMA + JUSTIFICATION + PRESCRIPTIONS + CARTOUCHE
    # ==========================================================================
    def _n_bars(esp_cm: int, span_m: float) -> int:
        return max(2, int(math.floor((span_m - 2.0 * (c / 100.0)) / (max(8, esp_cm) / 100.0))) + 1)

    def _d_e(sec: Optional[SectionDesign], def_d: int, def_e: int) -> Tuple[int, int]:
        if not sec:
            return def_d, def_e
        return sec.diam_mm, max(8, sec.espacement_cm)

    d_tt, e_tt = _d_e(_find_sec(res, "Tablier", "travée") or _find_sec(res, "Tablier"), 12, 15)
    d_rt, e_rt = _d_e(_find_sec(res, "Radier") or _find_sec(res, "Tablier"), 12, 15)
    d_pe, e_pe = _d_e(_find_sec(res, "Piédroit") or res.sections[-1], 10, 18)

    nom_rows: List[Tuple[str, str, str, int, int, float, int]] = [
        ("1", "u_up", "Radier lit inf. (trav.)", d_rt, e_rt, round((larg_tot - 2 * c + 30.0) / 100.0, 2), _n_bars(e_rt, L_dalot_m)),
        ("2", "line", "Tablier lit inf. (trav.)", d_tt, e_tt, round((larg_tot - 2 * c) / 100.0, 2), _n_bars(e_tt, L_dalot_m)),
        ("3", "L", "Piedroits ext. (nappe ext.)", d_pe, e_pe, round((haut_tot - 2 * c + 30.0) / 100.0, 2), 2 * _n_bars(e_pe, L_dalot_m)),
        ("4", "line", "Radier lit sup. filant", d_rt, e_rt, round((larg_tot - 2 * c) / 100.0, 2), _n_bars(e_rt, L_dalot_m)),
        ("5", "line", "Tablier lit sup. filant", d_tt, e_tt, round((larg_tot - 2 * c) / 100.0, 2), _n_bars(e_tt, L_dalot_m)),
        ("6", "vert", "Piedroits ext. (nappe int.)", d_pe, e_pe, round((haut_tot - 2 * c) / 100.0, 2), 2 * _n_bars(e_pe, L_dalot_m)),
        ("7", "L", "Equerres renfort (4 coins)", d_tt, e_tt, round(2 * l_eq / 100.0, 2), 4 * _n_bars(e_tt, L_dalot_m)),
        ("8", "line", "Repart. longit. Tab/Rad", 10, 20, round((L_dalot - 2 * c) / 100.0, 2), 4 * _n_bars(20, larg_tot / 100.0)),
    ]
    if tetes_res:
        d_ma, e_ma = _d_e(tetes_res.sections[0], 12, 10)
        d_sm, e_sm = _d_e(tetes_res.sections[1], 10, 13)
        d_fr_i, e_fr_i = _d_e(tetes_res.sections[2], 10, 25)
        d_pf_i, e_pf_i = _d_e(tetes_res.sections[3], 10, 24)
        l_a_m = tetes_res.longueur_aile
        w_m = larg_tot / 100.0
        nom_rows.extend([
            ("T1", "L", "Murs aile (4x) voile vert.", d_ma, e_ma, round(0.5 * (tetes_res.h_mur_max + pt.hauteur_bout_m) + b_sem / 100.0 - 0.10, 2), 4 * _n_bars(e_ma, l_a_m)),
            ("T3", "u_up", "Semelles aile (4x) princ.", d_sm, e_sm, round((b_sem + 2 * ep_sem - 4 * c) / 100.0, 2), 4 * _n_bars(e_sm, l_a_m)),
            ("T5", "vert", "Murs front (2x) vert.", d_fr_i, e_fr_i, round(tetes_res.h_front - 0.06, 2), 4 * _n_bars(e_fr_i, w_m)),
            ("T7", "u_up", "Parafouilles (2x) cadres U", d_pf_i, e_pf_i, round(2 * pt.prof_parafouille + pt.ep_parafouille, 2), 2 * _n_bars(e_pf_i, w_m)),
        ])

    nx, ny = 40.0, 20.0
    nrow_h = 20.0
    ncol_ws = [42.0, 58.0, 168.0, 50.0, 50.0, 60.0, 50.0, 70.0, 72.0]
    ntot_w = sum(ncol_ws)
    nb_nrows = len(nom_rows) + 2
    dxf.rect(nx, ny, ntot_w, nb_nrows * nrow_h, "CARTOUCHE")
    hy_nom = ny + (nb_nrows - 1) * nrow_h
    dxf.line(nx, hy_nom, nx + ntot_w, hy_nom, "CARTOUCHE")
    hx = nx
    for wc, ht in zip(ncol_ws, ["REP", "SCHEMA", "ELEMENT / ZONE", "HA", "ESP", "L.UNIT", "NB", "L.TOT", "POIDS"]):
        dxf.text(hx + 4.0, hy_nom + 5.0, ht, 8.0, "TEXTES")
        hx += wc
        dxf.line(hx, ny, hx, ny + nb_nrows * nrow_h, "CARTOUCHE")

    tot_kg = 0.0
    for idx_n, (rep, shp, des, dm, es, lu, nb) in enumerate(nom_rows):
        ry = hy_nom - (idx_n + 1) * nrow_h
        dxf.line(nx, ry, nx + ntot_w, ry, "CARTOUCHE")
        lt = round(lu * nb, 1)
        kg = round(lt * POIDS_LIN_KG_M.get(dm, 0.888), 1)
        tot_kg += kg
        dxf.draw_mini_schema(nx + ncol_ws[0] + ncol_ws[1] / 2.0, ry + nrow_h / 2.0, shp)
        vx = nx
        for col_i, (wc, val) in enumerate(zip(ncol_ws, [rep, "", des, f"HA{dm}", f"{es}cm", f"{lu:.2f}", str(nb), f"{lt:.1f}", f"{kg:.1f}"])):
            if col_i != 1:
                dxf.text(vx + 4.0, ry + 5.0, val, 8.0, "CARTOUCHE")
            vx += wc
    dxf.text(nx + 10.0, ny + 5.0, f"TOTAL ACIERS NOMENCLATURE (DALOT + TETES) : {tot_kg:.1f} Kg", 9.0, "TEXTES")
    dxf.text(nx + ntot_w / 2.0, ny + nb_nrows * nrow_h + 10.0, "5. NOMENCLATURE DES ACIERS (DALOT + TETES)", 11.0, "TEXTES", halign=1)

    # 6. Tableau Justification BAEL 91 (ELS)
    tx = nx + ntot_w + 35.0
    ty = 20.0
    col_ws = [135.0, 175.0, 75.0, 80.0, 145.0]
    tot_tw = sum(col_ws)
    all_secs = list(res.sections) + (list(tetes_res.sections) if tetes_res else [])
    nb_rows = len(all_secs) + 1
    dxf.rect(tx, ty, tot_tw, nb_rows * nrow_h, "CARTOUCHE")
    hy_top = ty + (nb_rows - 1) * nrow_h
    dxf.line(tx, hy_top, tx + tot_tw, hy_top, "CARTOUCHE")
    hx = tx
    for w_c, h_txt in zip(col_ws, ["ELEMENT", "ZONE / LIT", "M_ser", "As(cm2)", "ARMATURE HA"]):
        dxf.text(hx + 5.0, hy_top + 5.0, h_txt, 8.0, "TEXTES")
        hx += w_c
        dxf.line(hx, ty, hx, ty + nb_rows * nrow_h, "CARTOUCHE")
    for r_idx, s in enumerate(all_secs):
        ry = hy_top - (r_idx + 1) * nrow_h
        dxf.line(tx, ry, tx + tot_tw, ry, "CARTOUCHE")
        vx = tx
        for w_c, val in zip(col_ws, [s.ensemble[:20], s.lieu[:26], f"{s.moment_ser:.3f}", f"{s.as_ret:.2f}", s.choix_texte]):
            dxf.text(vx + 5.0, ry + 5.0, val, 8.0, "CARTOUCHE")
            vx += w_c
    dxf.text(tx + tot_tw / 2.0, ty + nb_rows * nrow_h + 10.0, "6. JUSTIFICATION BAEL 91 (DALOT + TETES)", 11.0, "TEXTES", halign=1)

    # 7. Prescriptions Techniques d'Exécution & Cartouche Bureau d'Études
    px_note = tx + tot_tw + 35.0
    pw_note = 400.0
    ch_box = max(240.0, nb_rows * nrow_h, nb_nrows * nrow_h)
    dxf.rect(px_note, ty, pw_note, ch_box, "CARTOUCHE")
    dxf.text(px_note + 12.0, ty + ch_box - 22.0, "PRESCRIPTIONS TECHNIQUES D'EXECUTION", 10.0, "TEXTES")
    notes_exec = [
        f"- Beton arme B25 (fc28={p.fc28:.0f}MPa) dose a 350 kg/m3 CEM I/II",
        "- Beton de proprote ep. 10 cm dose a 150 kg/m3",
        f"- Aciers HA FeE{p.fe:.0f} | Enrobage minimal c = {p.enrobage_cm:.1f} cm",
        "- Recouvrements alternes dans piedroits : 50 diametres",
        "- Chaises de montage HA12 (1/m2) & epingles HA8 (2/m2)",
        "- Joints Waterstop tous les 10-15 m (ou si Hr > 5.00 m)",
        "- Remblaiement par couches compactees de 20 cm (95% OPM)",
    ]
    for ni, nt in enumerate(notes_exec):
        dxf.text(px_note + 12.0, ty + ch_box - 44.0 - ni * 18.0, nt, 8.0, "CARTOUCHE")

    cx_box = px_note + pw_note + 25.0
    cw_box = 410.0
    dxf.rect(cx_box, ty, cw_box, ch_box, "CARTOUCHE")
    type_nom = {1: "DALOT SIMPLE", 2: "DALOT DOUBLE", 3: "DALOT TRIPLE"}[p.nb_alveoles]
    w_m = larg_tot / 100.0
    vol_dalot = round((w_m * (p.ep_radier + p.ep_tablier) + (2 * p.ep_piedroit_ext + max(0, n_alv - 1) * p.ep_piedroit_int) * p.hauteur) * L_dalot_m, 2)
    cof_dalot = round((2 * (p.ep_radier + p.hauteur + p.ep_tablier) + n_alv * (2 * p.hauteur + p.ouverture)) * L_dalot_m, 1)

    dxf.text(cx_box + 12.0, ty + ch_box - 22.0, f"PLAN D'EXECUTION BA & COFFRAGE - {type_nom}", 11.0, "TEXTES")
    dxf.text(cx_box + 12.0, ty + ch_box - 44.0, f"Ouvrage : {p.nb_alveoles}x{p.ouverture:.2f}x{p.hauteur:.2f}m | L = {L_dalot_m:.2f}m | Hr = {p.hauteur_remblai:.2f}m", 8.5, "CARTOUCHE")
    dxf.text(cx_box + 12.0, ty + ch_box - 62.0, f"Norme : BAEL 91 (mod.99) / SETRA | Fissuration : {p.fissuration}", 8.5, "CARTOUCHE")
    if p.est_biais and res.angle_biais_deg < 89.9:
        dxf.text(cx_box + 12.0, ty + ch_box - 178.0, f"Biais : alpha={res.angle_biais_deg:.1f} deg (phi={res.ecart_normale_deg:.1f} deg) | B_biais={res.ouverture_biaise:.2f}m", 8.5, "TEXTES")

    # Vue en plan biaise dédiée (si dalot biais)
    bx_plan = cx_box + cw_box + 40.0
    if p.est_biais and res.angle_biais_deg < 89.9:
        phi_r = math.radians(res.ecart_normale_deg)
        sin_a = math.sin(math.radians(res.angle_biais_deg))
        l_route_cm = p.largeur_plateforme * 100.0
        half_bh = (larg_tot * 0.5) / sin_a
        yc_p = ty + ch_box * 0.5
        xc_p = bx_plan + half_bh + l_route_cm * 0.5 * math.tan(phi_r) + 60.0
        yt_p = yc_p + l_route_cm * 0.5 + 40.0
        yb_p = yc_p - l_route_cm * 0.5 - 40.0
        dx_sh = (l_route_cm * 0.5 + 40.0) * math.tan(phi_r)

        dxf.text(bx_plan + 20.0, ty + ch_box + 25.0, f"VUE EN PLAN BIAISE (alpha={res.angle_biais_deg:.1f} deg / phi={res.ecart_normale_deg:.1f} deg)", 11.0, "TEXTES")
        # Bords chaussée
        w_road_vis = 2.0 * half_bh + 2.0 * dx_sh + 160.0
        dxf.line(xc_p - w_road_vis * 0.5, yc_p + l_route_cm * 0.5, xc_p + w_road_vis * 0.5, yc_p + l_route_cm * 0.5, "REMBLAI")
        dxf.line(xc_p - w_road_vis * 0.5, yc_p - l_route_cm * 0.5, xc_p + w_road_vis * 0.5, yc_p - l_route_cm * 0.5, "REMBLAI")
        dxf.line(xc_p - w_road_vis * 0.5, yc_p, xc_p + w_road_vis * 0.5, yc_p, "COFFRAGE_AXES")
        # Parallélogramme extérieur du dalot biais
        pts_b = [
            (xc_p + dx_sh - half_bh, yt_p),
            (xc_p + dx_sh + half_bh, yt_p),
            (xc_p - dx_sh + half_bh, yb_p),
            (xc_p - dx_sh - half_bh, yb_p),
        ]
        for k in range(4):
            a_pt, b_pt = pts_b[k], pts_b[(k + 1) % 4]
            dxf.line(a_pt[0], a_pt[1], b_pt[0], b_pt[1], "BETON")
        # Alvéoles
        off_cm = -larg_tot * 0.5 + e_ext
        for _ia in range(n_alv):
            xl = off_cm / sin_a
            xr = (off_cm + L0) / sin_a
            dxf.line(xc_p + dx_sh + xl, yt_p, xc_p - dx_sh + xl, yb_p, "COFFRAGE_AXES")
            dxf.line(xc_p + dx_sh + xr, yt_p, xc_p - dx_sh + xr, yb_p, "COFFRAGE_AXES")
            off_cm += L0 + e_int
        bx_plan = xc_p + w_road_vis * 0.5 + 40.0
    dxf.text(cx_box + 12.0, ty + ch_box - 80.0, f"Echelles : Coupe B-B 1/25 | Coupe A-A & Plan 1/50 | Detail A 1/10", 8.5, "CARTOUCHE")
    if tetes_res:
        st = "OK" if tetes_res.stabilite_ok else "A VERIFIER"
        dxf.text(cx_box + 12.0, ty + ch_box - 98.0, f"Tetes : Fr={tetes_res.coeff_renversement:.2f} | Fg={tetes_res.coeff_glissement:.2f} | s_max={tetes_res.sigma_sol_max_mpa:.3f}MPa ({st})", 8.5, "CARTOUCHE")
    dxf.text(cx_box + 12.0, ty + ch_box - 120.0, f"Avant-Metre Dalot : Beton = {vol_dalot:.2f} m3 | Coffrage = {cof_dalot:.1f} m2", 8.5, "TEXTES")
    dxf.text(cx_box + 12.0, ty + ch_box - 138.0, f"Total Aciers (Dalot + Tetes) = {tot_kg:.1f} Kg", 8.5, "TEXTES")
    dxf.text(cx_box + 12.0, ty + ch_box - 160.0, f"Genere par CAD90Pro le {datetime.now().strftime('%d/%m/%Y')} | Echelle planche : cm", 8.5, "CARTOUCHE")

    # Cadre extérieur double de la planche
    max_x_board = max(cx_box + cw_box + 40.0, bx_plan, da_x + w_da + 180.0, lx + L_dalot + l_aile_cm + 100.0)
    max_y_board = max(oy + haut_tot + Hr + 140.0, py0 + larg_tot + dy_wing + 160.0)
    dxf.rect(10.0, 5.0, max_x_board, max_y_board, "CARTOUCHE")
    dxf.rect(18.0, 13.0, max_x_board - 16.0, max_y_board - 16.0, "CARTOUCHE")

    out_path.write_text(dxf.build(), encoding="ascii", errors="replace")
    return out_path
