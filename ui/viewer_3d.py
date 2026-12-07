"""Visualiseur 3D panoramique interactif (béton + ferraillage complet réel) pour dalots BAEL 91.

Modélise à l'échelle et aux espacements réels calculés :
- Béton (radier, tablier, piédroits extérieurs & centraux, remblai optionnel)
- Aciers principaux (tablier travée/chapeaux, radier travée/appuis) avec crosses
- Aciers des piédroits (extérieurs & centraux, 2 nappes + retours d'ancrage)
- Aciers de répartition longitudinaux (toutes nappes)
- Épingles à crochets 135° (tablier, radier, piédroits)
- Équerres de renfort aux angles (nœuds rigides)
"""

from __future__ import annotations

import math
import tkinter as tk
from typing import Dict, List, Optional, Tuple

from core.bael91_engine import Bael91Result, SectionDesign
from core.tetes_engine import TetesResult


# Segments 3D : ((x1, y1, z1), (x2, y2, z2), color, width, layer_key)
Segment3D = Tuple[Tuple[float, float, float], Tuple[float, float, float], str, float, str]
# Faces 3D : ([(x, y, z), ...], fill_color, outline_color, layer_key)
Face3D = Tuple[List[Tuple[float, float, float]], str, str, str]
# Cotations 3D : (p1, p2, label, color, offset_dir, layer_key)
Dim3D = Tuple[Tuple[float, float, float], Tuple[float, float, float], str, str, str]
# Annotations 3D : (pt, label, color, layer_key)
Label3D = Tuple[Tuple[float, float, float], str, str, str]


def _box_faces(
    x0: float, x1: float, y0: float, y1: float, z0: float, z1: float,
    fill: str, outline: str, layer: str,
) -> List[Face3D]:
    """Génère les 6 faces d'un parallélépipède rectangle."""
    p000 = (x0, y0, z0)
    p100 = (x1, y0, z0)
    p110 = (x1, y1, z0)
    p010 = (x0, y1, z0)
    p001 = (x0, y0, z1)
    p101 = (x1, y0, z1)
    p111 = (x1, y1, z1)
    p011 = (x0, y1, z1)
    return [
        ([p000, p100, p110, p010], fill, outline, layer),
        ([p001, p101, p111, p011], fill, outline, layer),
        ([p000, p100, p101, p001], fill, outline, layer),
        ([p010, p110, p111, p011], fill, outline, layer),
        ([p000, p010, p011, p001], fill, outline, layer),
        ([p100, p110, p111, p101], fill, outline, layer),
    ]


def _find_sec(res: Bael91Result, *keywords: str) -> Optional[SectionDesign]:
    for s in res.sections:
        txt = f"{s.ensemble} {s.lieu}".lower()
        if all(k.lower() in txt for k in keywords):
            return s
    return res.sections[0] if res.sections else None


def _z_positions(z_min: float, z_max: float, c: float, esp_m: float) -> List[float]:
    """Calcule les positions exactes le long de Z selon l'espacement réel esp_m."""
    usable = max(0.20, (z_max - z_min) - 2.0 * c)
    n = max(2, int(math.floor(usable / max(0.06, esp_m))) + 1)
    step = usable / max(1, n - 1)
    return [(z_min + c) + i * step for i in range(n)]


def build_dalot_3d_geometry(
    res: Bael91Result,
    troncon_z: float = 2.50,
    tetes_res: Optional[TetesResult] = None,
) -> Tuple[List[Face3D], List[Segment3D], Dict[str, object]]:
    """Construit la géométrie 3D complète (béton + tout le ferraillage réel)."""
    p = res.params
    n_alv = p.nb_alveoles
    L = p.ouverture
    H = p.hauteur
    e_tab = p.ep_tablier
    e_rad = p.ep_radier
    e_pext = p.ep_piedroit_ext
    e_pint = p.ep_piedroit_int if n_alv > 1 else 0.0
    c = max(0.02, p.enrobage_cm / 100.0)

    W_tot = n_alv * L + 2.0 * e_pext + max(0, n_alv - 1) * e_pint
    H_tot = e_rad + H + e_tab
    Z_len = max(1.80, min(troncon_z, p.largeur_roulante if p.largeur_roulante > 0 else 2.50))

    x_min, x_max = -W_tot / 2.0, W_tot / 2.0
    y_min, y_max = -H_tot / 2.0, H_tot / 2.0
    z_min, z_max = -Z_len / 2.0, Z_len / 2.0

    faces: List[Face3D] = []
    segs: List[Segment3D] = []

    # ------------------------------------------------------------------
    # 1. BÉTON (Radier, Tablier, Piédroits extérieurs & intermédiaires)
    # ------------------------------------------------------------------
    faces.extend(_box_faces(x_min, x_max, y_min, y_min + e_rad, z_min, z_max, "#475569", "#94A3B8", "beton"))
    faces.extend(_box_faces(x_min, x_max, y_max - e_tab, y_max, z_min, z_max, "#475569", "#94A3B8", "beton"))

    y_bot_in = y_min + e_rad
    y_top_in = y_max - e_tab
    faces.extend(_box_faces(x_min, x_min + e_pext, y_bot_in, y_top_in, z_min, z_max, "#334155", "#94A3B8", "beton"))
    faces.extend(_box_faces(x_max - e_pext, x_max, y_bot_in, y_top_in, z_min, z_max, "#334155", "#94A3B8", "beton"))

    int_wall_centers: List[float] = []
    cur_x = x_min + e_pext
    for _ in range(n_alv - 1):
        wx0 = cur_x + L
        wx1 = wx0 + e_pint
        faces.extend(_box_faces(wx0, wx1, y_bot_in, y_top_in, z_min, z_max, "#334155", "#94A3B8", "beton"))
        int_wall_centers.append((wx0 + wx1) / 2.0)
        cur_x = wx1

    if p.hauteur_remblai > 0.02:
        faces.extend(_box_faces(x_min, x_max, y_max, y_max + p.hauteur_remblai, z_min, z_max, "#78350F", "#D97706", "remblai"))

    # ------------------------------------------------------------------
    # Extraction des sections & espacements réels calculés
    # ------------------------------------------------------------------
    if n_alv == 1:
        sec_tab_trav = _find_sec(res, "Tablier")
        sec_tab_app = sec_tab_trav
        sec_rad_trav = sec_tab_trav
        sec_rad_app = sec_tab_trav
        sec_pied_ext = _find_sec(res, "Piédroit")
        sec_pied_cent = None
    else:
        sec_tab_trav = _find_sec(res, "Tablier", "travée")
        sec_tab_app = _find_sec(res, "Tablier", "Appui")
        sec_rad_trav = _find_sec(res, "Radier", "travée")
        sec_rad_app = _find_sec(res, "Radier", "Appui")
        sec_pied_ext = _find_sec(res, "Piédroits ext")
        sec_pied_cent = _find_sec(res, "Piédroit central")

    esp_tab_trav = max(0.08, (sec_tab_trav.espacement_cm / 100.0) if sec_tab_trav else 0.15)
    esp_tab_app = max(0.08, (sec_tab_app.espacement_cm / 100.0) if sec_tab_app else esp_tab_trav)
    esp_rad_trav = max(0.08, (sec_rad_trav.espacement_cm / 100.0) if sec_rad_trav else esp_tab_trav)
    esp_rad_app = max(0.08, (sec_rad_app.espacement_cm / 100.0) if sec_rad_app else esp_rad_trav)
    esp_pied_ext = max(0.08, (sec_pied_ext.espacement_cm / 100.0) if sec_pied_ext else 0.15)
    esp_pied_cent = max(0.08, (sec_pied_cent.espacement_cm / 100.0) if sec_pied_cent else 0.14)

    x_bar0 = x_min + c
    x_bar1 = x_max - c
    y_tab_sup = y_max - c
    y_tab_inf = y_max - e_tab + c
    y_rad_sup = y_min + e_rad - c
    y_rad_inf = y_min + c
    hook_v = min(0.14, max(0.06, e_tab * 0.65))

    # ------------------------------------------------------------------
    # 2. ACIERS PRINCIPAUX TABLIER & RADIER (Lits filants + crosses)
    # ------------------------------------------------------------------
    for z in _z_positions(z_min, z_max, c, esp_tab_trav):
        # Tablier lit inférieur (tendu en travée) + crosses
        segs.append(((x_bar0, y_tab_inf, z), (x_bar1, y_tab_inf, z), "#F97316", 2.2, "aciers_princ"))
        segs.append(((x_bar0, y_tab_inf, z), (x_bar0, y_tab_inf + hook_v * 0.7, z), "#F97316", 1.8, "aciers_princ"))
        segs.append(((x_bar1, y_tab_inf, z), (x_bar1, y_tab_inf + hook_v * 0.7, z), "#F97316", 1.8, "aciers_princ"))
        # Tablier lit supérieur filant + crosses d'extrémité
        segs.append(((x_bar0, y_tab_sup, z), (x_bar1, y_tab_sup, z), "#EF4444", 2.0, "aciers_princ"))
        segs.append(((x_bar0, y_tab_sup, z), (x_bar0, y_tab_sup - hook_v, z), "#EF4444", 1.8, "aciers_princ"))
        segs.append(((x_bar1, y_tab_sup, z), (x_bar1, y_tab_sup - hook_v, z), "#EF4444", 1.8, "aciers_princ"))

    for z in _z_positions(z_min, z_max, c, esp_rad_trav):
        # Radier lit supérieur (tendu en travée sous réaction sol)
        segs.append(((x_bar0, y_rad_sup, z), (x_bar1, y_rad_sup, z), "#FB923C", 2.2, "aciers_princ"))
        # Radier lit inférieur + crosses d'extrémité
        segs.append(((x_bar0, y_rad_inf, z), (x_bar1, y_rad_inf, z), "#EF4444", 2.0, "aciers_princ"))
        segs.append(((x_bar0, y_rad_inf, z), (x_bar0, y_rad_inf + hook_v, z), "#EF4444", 1.8, "aciers_princ"))
        segs.append(((x_bar1, y_rad_inf, z), (x_bar1, y_rad_inf + hook_v, z), "#EF4444", 1.8, "aciers_princ"))

    # ------------------------------------------------------------------
    # 3. CHAPEAUX SUR APPUIS INTERMÉDIAIRES & RIVES (espacement réel appui)
    # ------------------------------------------------------------------
    l_chap = max(0.35, 0.25 * L)
    # Chapeaux sur appuis intermédiaires (tablier lit sup + radier lit inf)
    for xc in int_wall_centers:
        for z in _z_positions(z_min, z_max, c, esp_tab_app):
            segs.append(((xc - l_chap, y_tab_sup + 0.008, z), (xc + l_chap, y_tab_sup + 0.008, z), "#EC4899", 2.6, "chapeaux"))
            segs.append(((xc - l_chap, y_tab_sup + 0.008, z), (xc - l_chap, y_tab_sup - hook_v * 0.5, z), "#EC4899", 2.0, "chapeaux"))
            segs.append(((xc + l_chap, y_tab_sup + 0.008, z), (xc + l_chap, y_tab_sup - hook_v * 0.5, z), "#EC4899", 2.0, "chapeaux"))
        for z in _z_positions(z_min, z_max, c, esp_rad_app):
            segs.append(((xc - l_chap, y_rad_inf - 0.008, z), (xc + l_chap, y_rad_inf - 0.008, z), "#EC4899", 2.6, "chapeaux"))
            segs.append(((xc - l_chap, y_rad_inf - 0.008, z), (xc - l_chap, y_rad_inf + hook_v * 0.5, z), "#EC4899", 2.0, "chapeaux"))
            segs.append(((xc + l_chap, y_rad_inf - 0.008, z), (xc + l_chap, y_rad_inf + hook_v * 0.5, z), "#EC4899", 2.0, "chapeaux"))

    # Chapeaux de rive (abouts) sur tablier & radier
    l_about = max(0.25, 0.20 * L)
    for z in _z_positions(z_min, z_max, c, esp_tab_app):
        segs.append(((x_bar0, y_tab_sup + 0.008, z), (x_bar0 + l_about, y_tab_sup + 0.008, z), "#EC4899", 2.4, "chapeaux"))
        segs.append(((x_bar1, y_tab_sup + 0.008, z), (x_bar1 - l_about, y_tab_sup + 0.008, z), "#EC4899", 2.4, "chapeaux"))

    # ------------------------------------------------------------------
    # 4. ACIERS DES PIÉDROITS (Extérieurs & Centraux, 2 nappes + retours)
    # ------------------------------------------------------------------
    y_v0 = y_min + c
    y_v1 = y_max - c
    ret_h = min(0.30, max(0.15, L * 0.20))

    for z in _z_positions(z_min, z_max, c, esp_pied_ext):
        # Piédroit gauche (nappe ext + nappe int + retours en U dans tablier/radier)
        for xv in (x_min + c, x_min + e_pext - c):
            segs.append(((xv, y_v0, z), (xv, y_v1, z), "#38BDF8", 2.1, "aciers_pied"))
            segs.append(((xv, y_v1, z), (xv + ret_h, y_v1, z), "#38BDF8", 1.8, "aciers_pied"))
            segs.append(((xv, y_v0, z), (xv + ret_h, y_v0, z), "#38BDF8", 1.8, "aciers_pied"))
        # Piédroit droit (nappe ext + nappe int + retours en U)
        for xv in (x_max - c, x_max - e_pext + c):
            segs.append(((xv, y_v0, z), (xv, y_v1, z), "#38BDF8", 2.1, "aciers_pied"))
            segs.append(((xv, y_v1, z), (xv - ret_h, y_v1, z), "#38BDF8", 1.8, "aciers_pied"))
            segs.append(((xv, y_v0, z), (xv - ret_h, y_v0, z), "#38BDF8", 1.8, "aciers_pied"))

    # Piédroits intermédiaires (2 nappes + crosses d'ancrage en T dans tablier/radier)
    for xc in int_wall_centers:
        xv_l = xc - e_pint / 2.0 + c
        xv_r = xc + e_pint / 2.0 - c
        for z in _z_positions(z_min, z_max, c, esp_pied_cent):
            segs.append(((xv_l, y_v0, z), (xv_l, y_v1, z), "#0EA5E9", 2.2, "aciers_pied"))
            segs.append(((xv_r, y_v0, z), (xv_r, y_v1, z), "#0EA5E9", 2.2, "aciers_pied"))
            segs.append(((xv_l, y_v1, z), (xv_l - ret_h * 0.7, y_v1, z), "#0EA5E9", 1.8, "aciers_pied"))
            segs.append(((xv_r, y_v1, z), (xv_r + ret_h * 0.7, y_v1, z), "#0EA5E9", 1.8, "aciers_pied"))
            segs.append(((xv_l, y_v0, z), (xv_l - ret_h * 0.7, y_v0, z), "#0EA5E9", 1.8, "aciers_pied"))
            segs.append(((xv_r, y_v0, z), (xv_r + ret_h * 0.7, y_v0, z), "#0EA5E9", 1.8, "aciers_pied"))

    # ------------------------------------------------------------------
    # 5. ACIERS DE RÉPARTITION LONGITUDINAUX (Toutes nappes, esp. 20 cm)
    # ------------------------------------------------------------------
    z_r0, z_r1 = z_min + c, z_max - c
    esp_rep = 0.20
    n_x_rep = max(5, int(math.floor((x_bar1 - x_bar0) / esp_rep)) + 1)
    for ix in range(n_x_rep):
        x = x_bar0 + ix * ((x_bar1 - x_bar0) / max(1, n_x_rep - 1))
        segs.append(((x, y_tab_sup - 0.012, z_r0), (x, y_tab_sup - 0.012, z_r1), "#22C55E", 1.5, "aciers_rep"))
        segs.append(((x, y_tab_inf + 0.012, z_r0), (x, y_tab_inf + 0.012, z_r1), "#22C55E", 1.5, "aciers_rep"))
        segs.append(((x, y_rad_sup - 0.012, z_r0), (x, y_rad_sup - 0.012, z_r1), "#22C55E", 1.5, "aciers_rep"))
        segs.append(((x, y_rad_inf + 0.012, z_r0), (x, y_rad_inf + 0.012, z_r1), "#22C55E", 1.5, "aciers_rep"))

    n_y_rep = max(4, int(math.floor((y_v1 - y_v0) / esp_rep)) + 1)
    for iy in range(1, n_y_rep - 1):
        y = y_v0 + iy * ((y_v1 - y_v0) / max(1, n_y_rep - 1))
        for xv in (x_min + c + 0.010, x_min + e_pext - c - 0.010, x_max - e_pext + c + 0.010, x_max - c - 0.010):
            segs.append(((xv, y, z_r0), (xv, y, z_r1), "#4ADE80", 1.4, "aciers_rep"))
        for xc in int_wall_centers:
            segs.append(((xc - e_pint / 2.0 + c + 0.010, y, z_r0), (xc - e_pint / 2.0 + c + 0.010, y, z_r1), "#4ADE80", 1.4, "aciers_rep"))
            segs.append(((xc + e_pint / 2.0 - c - 0.010, y, z_r0), (xc + e_pint / 2.0 - c - 0.010, y, z_r1), "#4ADE80", 1.4, "aciers_rep"))

    # ------------------------------------------------------------------
    # 6. ÉPINGLES & ÉTRIERS À CROCHETS 135° (Piédroits + Tablier/Radier)
    # ------------------------------------------------------------------
    esp_ep_y = 0.25
    n_ep_y = max(3, int(math.floor(H / esp_ep_y)))
    z_ep_pied = _z_positions(z_min, z_max, c, max(0.20, esp_pied_ext))
    croc = 0.045
    # Épingles horizontales sur piédroits extérieurs (relient nappe ext et nappe int)
    for iz, z in enumerate(z_ep_pied):
        for iy in range(n_ep_y):
            if (iz + iy) % 2 != 0:
                continue  # disposition en quinconce réglementaire
            ye = y_bot_in + (iy + 0.5) * (H / n_ep_y)
            # Piédroit gauche
            xl, xr = x_min + c, x_min + e_pext - c
            segs.append(((xl, ye, z), (xr, ye, z), "#EAB308", 1.7, "epingles"))
            segs.append(((xl, ye, z), (xl + croc, ye - croc, z), "#EAB308", 1.5, "epingles"))
            segs.append(((xr, ye, z), (xr - croc, ye + croc, z), "#EAB308", 1.5, "epingles"))
            # Piédroit droit
            xl, xr = x_max - e_pext + c, x_max - c
            segs.append(((xl, ye, z), (xr, ye, z), "#EAB308", 1.7, "epingles"))
            segs.append(((xl, ye, z), (xl + croc, ye - croc, z), "#EAB308", 1.5, "epingles"))
            segs.append(((xr, ye, z), (xr - croc, ye + croc, z), "#EAB308", 1.5, "epingles"))

    # Épingles horizontales sur piédroits centraux
    for xc in int_wall_centers:
        xl, xr = xc - e_pint / 2.0 + c, xc + e_pint / 2.0 - c
        for iz, z in enumerate(_z_positions(z_min, z_max, c, max(0.20, esp_pied_cent))):
            for iy in range(n_ep_y):
                if (iz + iy) % 2 != 0:
                    continue
                ye = y_bot_in + (iy + 0.5) * (H / n_ep_y)
                segs.append(((xl, ye, z), (xr, ye, z), "#EAB308", 1.8, "epingles"))
                segs.append(((xl, ye, z), (xl + croc, ye - croc, z), "#EAB308", 1.5, "epingles"))
                segs.append(((xr, ye, z), (xr - croc, ye + croc, z), "#EAB308", 1.5, "epingles"))

    # Épingles verticales dans le tablier & le radier (liaison des 2 lits)
    esp_ep_x = 0.35
    n_ep_x = max(4, int(math.floor((x_bar1 - x_bar0) / esp_ep_x)))
    for iz, z in enumerate(_z_positions(z_min, z_max, c, max(0.25, esp_tab_trav * 1.5))):
        for ix in range(1, n_ep_x):
            if (iz + ix) % 2 != 0:
                continue
            xe = x_bar0 + ix * ((x_bar1 - x_bar0) / n_ep_x)
            # Épingle verticale tablier
            segs.append(((xe, y_tab_inf, z), (xe, y_tab_sup, z), "#FACC15", 1.6, "epingles"))
            segs.append(((xe, y_tab_sup, z), (xe + croc * 0.8, y_tab_sup - croc * 0.8, z), "#FACC15", 1.4, "epingles"))
            segs.append(((xe, y_tab_inf, z), (xe - croc * 0.8, y_tab_inf + croc * 0.8, z), "#FACC15", 1.4, "epingles"))
            # Épingle verticale radier
            segs.append(((xe, y_rad_inf, z), (xe, y_rad_sup, z), "#FACC15", 1.6, "epingles"))
            segs.append(((xe, y_rad_sup, z), (xe + croc * 0.8, y_rad_sup - croc * 0.8, z), "#FACC15", 1.4, "epingles"))
            segs.append(((xe, y_rad_inf, z), (xe - croc * 0.8, y_rad_inf + croc * 0.8, z), "#FACC15", 1.4, "epingles"))

    # Chaises de maintien entre nappes (Repère 16) dans tablier et radier
    w_ch = 0.16
    p_ch = 0.08
    for iz, z in enumerate(_z_positions(z_min, z_max, c + 0.15, 0.70)):
        for ix in range(1, max(2, n_alv * 2)):
            xc_ch = x_min + e_pext + ix * ((W_tot - 2.0 * e_pext) / max(2, n_alv * 2))
            # Chaise tablier
            segs.append(((xc_ch - w_ch / 2.0 - p_ch, y_tab_inf, z), (xc_ch - w_ch / 2.0, y_tab_inf, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch - w_ch / 2.0, y_tab_inf, z), (xc_ch - w_ch / 2.0, y_tab_sup, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch - w_ch / 2.0, y_tab_sup, z), (xc_ch + w_ch / 2.0, y_tab_sup, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch + w_ch / 2.0, y_tab_sup, z), (xc_ch + w_ch / 2.0, y_tab_inf, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch + w_ch / 2.0, y_tab_inf, z), (xc_ch + w_ch / 2.0 + p_ch, y_tab_inf, z), "#FB7185", 1.9, "epingles"))
            # Chaise radier
            segs.append(((xc_ch - w_ch / 2.0 - p_ch, y_rad_inf, z), (xc_ch - w_ch / 2.0, y_rad_inf, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch - w_ch / 2.0, y_rad_inf, z), (xc_ch - w_ch / 2.0, y_rad_sup, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch - w_ch / 2.0, y_rad_sup, z), (xc_ch + w_ch / 2.0, y_rad_sup, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch + w_ch / 2.0, y_rad_sup, z), (xc_ch + w_ch / 2.0, y_rad_inf, z), "#FB7185", 1.9, "epingles"))
            segs.append(((xc_ch + w_ch / 2.0, y_rad_inf, z), (xc_ch + w_ch / 2.0 + p_ch, y_rad_inf, z), "#FB7185", 1.9, "epingles"))

    # ------------------------------------------------------------------
    # 7. ÉQUERRES DE RENFORT AUX ANGLES (Nœuds rigides tablier/radier-piédroit)
    # ------------------------------------------------------------------
    l_eq = min(0.35, max(0.18, min(L, H) * 0.22))
    for z in _z_positions(z_min, z_max, c, max(0.18, esp_tab_app)):
        # Angle haut gauche
        segs.append(((x_min + e_pext - c, y_top_in - l_eq, z), (x_min + e_pext - c + l_eq, y_top_in + c, z), "#A855F7", 2.1, "equerres"))
        # Angle haut droit
        segs.append(((x_max - e_pext + c, y_top_in - l_eq, z), (x_max - e_pext + c - l_eq, y_top_in + c, z), "#A855F7", 2.1, "equerres"))
        # Angle bas gauche
        segs.append(((x_min + e_pext - c, y_bot_in + l_eq, z), (x_min + e_pext - c + l_eq, y_bot_in - c, z), "#A855F7", 2.1, "equerres"))
        # Angle bas droit
        segs.append(((x_max - e_pext + c, y_bot_in + l_eq, z), (x_max - e_pext + c - l_eq, y_bot_in - c, z), "#A855F7", 2.1, "equerres"))

    # ------------------------------------------------------------------
    # 8. COTATIONS 3D, NIVEAUX & PLAN DE COUPE A-A (STYLE ROBOT)
    # ------------------------------------------------------------------
    dims: List[Dim3D] = []
    labels: List[Label3D] = []

    zf = z_max + 0.02
    # Largeur totale en bas
    dims.append(((x_min, y_min - 0.34, zf), (x_max, y_min - 0.34, zf), f"L_tot = {W_tot:.2f} m", "#F8FAFC", "cotation"))
    # Détail largeurs (piédroits + alvéoles)
    cx_dim = x_min
    dims.append(((cx_dim, y_min - 0.16, zf), (cx_dim + e_pext, y_min - 0.16, zf), f"{e_pext:.2f}", "#CBD5E1", "cotation"))
    cx_dim += e_pext
    for idx in range(n_alv):
        dims.append(((cx_dim, y_min - 0.16, zf), (cx_dim + L, y_min - 0.16, zf), f"L={L:.2f}m", "#38BDF8", "cotation"))
        cx_dim += L
        if idx < n_alv - 1:
            dims.append(((cx_dim, y_min - 0.16, zf), (cx_dim + e_pint, y_min - 0.16, zf), f"{e_pint:.2f}", "#CBD5E1", "cotation"))
            cx_dim += e_pint
    dims.append(((cx_dim, y_min - 0.16, zf), (x_max, y_min - 0.16, zf), f"{e_pext:.2f}", "#CBD5E1", "cotation"))

    # Hauteurs détaillées à droite (e_rad, H, e_tab, H_tot, Hr)
    xr1 = x_max + 0.22
    xr2 = x_max + 0.48
    dims.append(((xr1, y_min, zf), (xr1, y_bot_in, zf), f"e_r={e_rad:.2f}", "#CBD5E1", "cotation"))
    dims.append(((xr1, y_bot_in, zf), (xr1, y_top_in, zf), f"H={H:.2f}m", "#38BDF8", "cotation"))
    dims.append(((xr1, y_top_in, zf), (xr1, y_max, zf), f"e_t={e_tab:.2f}", "#CBD5E1", "cotation"))
    dims.append(((xr2, y_min, zf), (xr2, y_max, zf), f"H_tot={H_tot:.2f}m", "#F8FAFC", "cotation"))
    if p.hauteur_remblai > 0.02:
        dims.append(((xr1, y_max, zf), (xr1, y_max + p.hauteur_remblai, zf), f"Hr={p.hauteur_remblai:.2f}m", "#F59E0B", "cotation"))

    # Longueur tronçon selon Z
    dims.append(((x_max + 0.22, y_min, z_min), (x_max + 0.22, y_min, z_max), f"Z = {Z_len:.2f} m", "#94A3B8", "cotation"))

    # Niveaux d'élévation à gauche (+0.00 m ... +H_tot)
    xl_niv = x_min - 0.28
    labels.append(((xl_niv, y_min, zf), "+0.00 m", "#94A3B8", "cotation"))
    labels.append(((xl_niv, y_bot_in, zf), f"+{e_rad:.2f} m", "#CBD5E1", "cotation"))
    labels.append(((xl_niv, y_top_in, zf), f"+{e_rad + H:.2f} m", "#CBD5E1", "cotation"))
    labels.append(((xl_niv, y_max, zf), f"+{H_tot:.2f} m", "#F8FAFC", "cotation"))

    # Plan de coupe A-A au centre (Z = 0) + annotations ferraillage Robot
    pad_s = 0.08
    segs.append(((x_min - pad_s, y_min - pad_s, 0.0), (x_max + pad_s, y_min - pad_s, 0.0), "#22D3EE", 1.8, "section"))
    segs.append(((x_max + pad_s, y_min - pad_s, 0.0), (x_max + pad_s, y_max + pad_s, 0.0), "#22D3EE", 1.8, "section"))
    segs.append(((x_max + pad_s, y_max + pad_s, 0.0), (x_min - pad_s, y_max + pad_s, 0.0), "#22D3EE", 1.8, "section"))
    segs.append(((x_min - pad_s, y_max + pad_s, 0.0), (x_min - pad_s, y_min - pad_s, 0.0), "#22D3EE", 1.8, "section"))

    d_tt = sec_tab_trav.diam_mm if sec_tab_trav else 12
    e_tt = int(round(esp_tab_trav * 100))
    d_ta = sec_tab_app.diam_mm if sec_tab_app else 12
    e_ta = int(round(esp_tab_app * 100))
    d_rt = sec_rad_trav.diam_mm if sec_rad_trav else 12
    e_rt = int(round(esp_rad_trav * 100))
    d_pe = sec_pied_ext.diam_mm if sec_pied_ext else 10
    e_pe = int(round(esp_pied_ext * 100))
    d_pc = sec_pied_cent.diam_mm if sec_pied_cent else 0
    e_pc = int(round(esp_pied_cent * 100)) if sec_pied_cent else 0

    # Cotation & annotation explicite de l'enrobage c (en haut à gauche + bas à droite)
    dims.append(((x_min, y_max, zf), (x_min, y_tab_sup, zf), f"c={p.enrobage_cm:.1f}cm", "#FDE047", "cotation"))
    labels.append(((x_min - 0.16, y_max + 0.08, 0.0), f"Enrobage c = {p.enrobage_cm:.1f} cm", "#FDE047", "section"))

    labels.append(((0.0, y_max + pad_s + 0.14, 0.0), "SECTION / COUPE A-A", "#22D3EE", "section"))
    labels.append(((x_min + e_pext + L * 0.5, y_tab_inf - 0.10, 0.0), f"[R2] Tablier inf: HA {d_tt} e={e_tt}cm", "#F97316", "section"))
    labels.append(((x_min + e_pext + L * 0.5, y_tab_sup + 0.12, 0.0), f"[R5] Tablier sup: HA {d_tt} e={e_tt}cm", "#EF4444", "section"))
    if int_wall_centers:
        labels.append(((int_wall_centers[0], y_max + 0.22, 0.0), f"[R10] Chapeau appui: HA {d_ta} e={e_ta}cm", "#EC4899", "section"))
        labels.append(((int_wall_centers[0], (y_bot_in + y_top_in) * 0.5, 0.0), f"[R12] Piéd. cent: HA {d_pc} e={e_pc}cm", "#0EA5E9", "section"))
    labels.append(((x_min + e_pext + L * 0.5, y_rad_sup + 0.10, 0.0), f"[R4] Radier sup: HA {d_rt} e={e_rt}cm", "#FB923C", "section"))
    labels.append(((x_min + e_pext + L * 0.5, y_rad_inf - 0.12, 0.0), f"[R1] Radier inf (U): HA {d_rt} e={e_rt}cm", "#EF4444", "section"))
    labels.append(((x_min - 0.12, (y_bot_in + y_top_in) * 0.5, 0.0), f"[R3/R6] Piéd. ext: HA {d_pe} e={e_pe}cm", "#38BDF8", "section"))
    labels.append(((x_max + 0.14, y_bot_in + 0.35, 0.0), "[R14] Épingle 135° HA 8", "#EAB308", "section"))
    labels.append(((x_min + e_pext + L * 0.25, y_tab_inf + 0.04, 0.25), "[R16] Chaise HA 12", "#FB7185", "section"))

    # ------------------------------------------------------------------
    # 9. TÊTES AMONT & AVAL (Murs en aile, Mur de front, Parafouille + Acier)
    # ------------------------------------------------------------------
    if tetes_res is not None:
        pt = tetes_res.params_tetes
        ang = math.radians(max(5.0, min(75.0, pt.angle_evasement_deg)))
        l_aile = min(3.20, tetes_res.longueur_aile)
        h_bout = pt.hauteur_bout_m
        h_fr = tetes_res.h_front
        e_fr = pt.ep_mur_front
        p_para = pt.prof_parafouille
        e_para = pt.ep_parafouille
        e_sem = pt.ep_semelle
        b_sem = pt.larg_semelle

        for z_dir, z_face in ((-1.0, z_min), (1.0, z_max)):
            # A. Mur de front (bandeau au-dessus du tablier)
            zf0 = z_face if z_dir > 0 else (z_face - e_fr)
            zf1 = (z_face + e_fr) if z_dir > 0 else z_face
            faces.extend(_box_faces(x_min, x_max, y_max, y_max + h_fr, zf0, zf1, "#475569", "#94A3B8", "tetes_beton"))
            # Ferraillage mur de front
            z_fm = (zf0 + zf1) * 0.5
            for xf in _z_positions(x_min, x_max, c, 0.20):
                segs.append(((xf, y_max - 0.15, z_fm), (xf, y_max + h_fr - c, z_fm), "#38BDF8", 1.8, "tetes_acier"))
            for yf in _z_positions(y_max, y_max + h_fr, c, 0.18):
                segs.append(((x_min + c, yf, z_fm), (x_max - c, yf, z_fm), "#22C55E", 1.5, "tetes_acier"))

            # B. Bêche parafouille (sous le radier)
            zp0 = z_face if z_dir > 0 else (z_face - e_para)
            zp1 = (z_face + e_para) if z_dir > 0 else z_face
            faces.extend(_box_faces(x_min, x_max, y_min - p_para, y_min, zp0, zp1, "#334155", "#94A3B8", "tetes_beton"))
            # Ferraillage parafouille (cadres U + filants)
            for xp in _z_positions(x_min, x_max, c, 0.20):
                segs.append(((xp, y_min + 0.10, zp0 + c), (xp, y_min - p_para + c, zp0 + c), "#F97316", 1.8, "tetes_acier"))
                segs.append(((xp, y_min - p_para + c, zp0 + c), (xp, y_min - p_para + c, zp1 - c), "#F97316", 1.8, "tetes_acier"))
                segs.append(((xp, y_min - p_para + c, zp1 - c), (xp, y_min + 0.10, zp1 - c), "#F97316", 1.8, "tetes_acier"))
            for yp in _z_positions(y_min - p_para, y_min, c, 0.20):
                segs.append(((x_min + c, yp, zp0 + c), (x_max - c, yp, zp0 + c), "#22C55E", 1.4, "tetes_acier"))
                segs.append(((x_min + c, yp, zp1 - c), (x_max - c, yp, zp1 - c), "#22C55E", 1.4, "tetes_acier"))

            # C. Murs en aile gauche et droit (voile incliné + semelle)
            for x_side, x_root in ((-1.0, x_min), (1.0, x_max)):
                dx = x_side * l_aile * math.sin(ang)
                dz = z_dir * l_aile * math.cos(ang)
                nx = x_side * math.cos(ang) * pt.ep_mur_aile * 0.5
                nz = -z_dir * math.sin(ang) * pt.ep_mur_aile * 0.5

                x_tip = x_root + dx
                z_tip = z_face + dz
                y_r_top = y_max + h_fr
                y_t_top = y_min + h_bout

                # Voile du mur en aile (trapèze 3D : 2 faces principales + dessus incliné)
                p_rb_i = (x_root - nx, y_min, z_face - nz)
                p_rb_o = (x_root + nx, y_min, z_face + nz)
                p_rt_i = (x_root - nx, y_r_top, z_face - nz)
                p_rt_o = (x_root + nx, y_r_top, z_face + nz)
                p_tb_i = (x_tip - nx, y_min, z_tip - nz)
                p_tb_o = (x_tip + nx, y_min, z_tip + nz)
                p_tt_i = (x_tip - nx, y_t_top, z_tip - nz)
                p_tt_o = (x_tip + nx, y_t_top, z_tip + nz)
                faces.extend([
                    ([p_rb_i, p_tb_i, p_tt_i, p_rt_i], "#334155", "#94A3B8", "tetes_beton"),
                    ([p_rb_o, p_tb_o, p_tt_o, p_rt_o], "#334155", "#94A3B8", "tetes_beton"),
                    ([p_rt_i, p_tt_i, p_tt_o, p_rt_o], "#475569", "#CBD5E1", "tetes_beton"),
                    ([p_tb_i, p_tb_o, p_tt_o, p_tt_i], "#475569", "#CBD5E1", "tetes_beton"),
                ])

                # Semelle sous mur en aile
                sx = x_side * math.cos(ang) * b_sem * 0.45
                sz = -z_dir * math.sin(ang) * b_sem * 0.45
                s_r0 = (x_root - sx, y_min - e_sem, z_face - sz)
                s_r1 = (x_root + sx, y_min - e_sem, z_face + sz)
                s_t0 = (x_tip - sx, y_min - e_sem, z_tip - sz)
                s_t1 = (x_tip + sx, y_min - e_sem, z_tip + sz)
                s_r0u = (x_root - sx, y_min, z_face - sz)
                s_r1u = (x_root + sx, y_min, z_face + sz)
                s_t0u = (x_tip - sx, y_min, z_tip - sz)
                s_t1u = (x_tip + sx, y_min, z_tip + sz)
                faces.extend([
                    ([s_r0u, s_t0u, s_t1u, s_r1u], "#475569", "#94A3B8", "tetes_beton"),
                    ([s_r0, s_t0, s_t1, s_r1], "#475569", "#94A3B8", "tetes_beton"),
                ])

                # Aciers verticaux & horizontaux du mur en aile + semelle
                n_aile_bars = max(4, int(round(l_aile / 0.20)))
                for ib in range(n_aile_bars + 1):
                    t = ib / n_aile_bars
                    bx = x_root + t * dx
                    bz = z_face + t * dz
                    y_top_b = y_r_top + t * (y_t_top - y_r_top) - c
                    segs.append(((bx, y_min - e_sem + c, bz), (bx, y_top_b, bz), "#38BDF8", 1.9, "tetes_acier"))
                    # Barre transversale semelle
                    segs.append(((bx - sx * 0.85, y_min - e_sem + c, bz - sz * 0.85),
                                 (bx + sx * 0.85, y_min - e_sem + c, bz + sz * 0.85), "#F97316", 1.7, "tetes_acier"))
                for frac_y in (0.15, 0.40, 0.65, 0.88):
                    yr_i = y_min + frac_y * (y_r_top - y_min)
                    yt_i = y_min + frac_y * (y_t_top - y_min)
                    segs.append(((x_root, yr_i, z_face), (x_tip, yt_i, z_tip), "#22C55E", 1.5, "tetes_acier"))

        labels.append(((x_min - 0.35, y_max + h_fr, z_max + 0.30), f"Murs en aile ({pt.angle_evasement_deg:.0f}°, L={l_aile:.2f}m)", "#22D3EE", "tetes_label"))
        labels.append(((0.0, y_min - p_para - 0.14, z_max), f"Parafouille H={p_para:.2f}m", "#F97316", "tetes_label"))

    info: Dict[str, object] = {
        "W_tot": W_tot,
        "H_tot": H_tot,
        "Z_len": Z_len,
        "diam_tab_trav": d_tt,
        "esp_tab_trav": e_tt,
        "diam_tab_app": d_ta,
        "esp_tab_app": e_ta,
        "diam_rad_trav": d_rt,
        "esp_rad_trav": e_rt,
        "diam_pied_ext": d_pe,
        "esp_pied_ext": e_pe,
        "diam_pied_cent": d_pc,
        "esp_pied_cent": e_pc,
        "dims": dims,
        "labels": labels,
    }
    return faces, segs, info


class Dalot3DViewerWindow(tk.Toplevel):
    """Fenêtre de visualisation 3D panoramique interactive (béton + ferraillage complet)."""

    def __init__(
        self,
        master: tk.Misc,
        res: Bael91Result,
        tetes_res: Optional[TetesResult] = None,
        show_tetes_default: bool = True,
    ) -> None:
        super().__init__(master)
        self.res = res
        self.tetes_res = tetes_res
        p = res.params
        self.title(
            f"Vue 3D Panoramique — Dalot {p.nb_alveoles} × {p.ouverture:.2f} × {p.hauteur:.2f} m (Corps + Têtes & Ferraillage)"
        )
        self.geometry("1280x820")
        self.minsize(1000, 650)
        self.configure(bg="#0F172A")

        self.faces, self.segs, self.geom_info = build_dalot_3d_geometry(res, tetes_res=tetes_res)

        # Paramètres caméra 3D
        self.yaw = 0.62
        self.pitch = 0.34
        self.zoom = 1.0
        self.pan_x = 0.0
        self.pan_y = 0.0
        self.auto_rotate = False
        self._drag_mode: Optional[str] = None
        self._last_xy = (0, 0)

        # Calques visibles
        self.beton_mode = tk.StringVar(value="plein")  # "plein" (transparent), "filaire", "masque"
        self.show_princ = tk.BooleanVar(value=True)
        self.show_chapeaux = tk.BooleanVar(value=True)
        self.show_pied = tk.BooleanVar(value=True)
        self.show_rep = tk.BooleanVar(value=True)
        self.show_epingles = tk.BooleanVar(value=True)
        self.show_equerres = tk.BooleanVar(value=True)
        self.show_cotation = tk.BooleanVar(value=True)
        self.show_section = tk.BooleanVar(value=True)
        self.show_tetes = tk.BooleanVar(value=(tetes_res is not None and show_tetes_default))
        self.show_remblai = tk.BooleanVar(value=False)

        self._build_ui()
        self.after(60, self._redraw)

    def _build_ui(self) -> None:
        top = tk.Frame(self, bg="#1E293B", pady=8, padx=12)
        top.pack(fill="x")

        p = self.res.params
        tk.Label(
            top,
            text=f"  MODÈLE 3D RÉEL — Dalot {p.nb_alveoles}×{p.ouverture:.2f}×{p.hauteur:.2f} m",
            bg="#1E293B", fg="#F8FAFC", font=("Segoe UI", 11, "bold"),
        ).pack(side="left")

        btn_style = dict(
            bg="#334155", fg="#F8FAFC", activebackground="#2563EB", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=10, pady=4, cursor="hand2",
        )
        for label, cb in [
            ("🔄 Persp. 3D", lambda: self._set_view(0.62, 0.34)),
            ("✂ Coupe A-A", lambda: self._set_view(0.0, 0.0)),
            ("⬇ Dessus", lambda: self._set_view(0.0, 1.52)),
            ("➡ Côté", lambda: self._set_view(1.57, 0.08)),
        ]:
            tk.Button(top, text=label, command=cb, **btn_style).pack(side="right", padx=4)

        self.btn_auto = tk.Button(
            top, text="▶ Panoramique 360°", command=self._toggle_auto_rotate,
            bg="#0284C7", fg="#FFFFFF", activebackground="#0369A1", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2",
        )
        self.btn_auto.pack(side="right", padx=(4, 10))

        main = tk.Frame(self, bg="#0F172A")
        main.pack(fill="both", expand=True)

        self.canvas = tk.Canvas(main, bg="#0B1220", highlightthickness=0, cursor="fleur")
        self.canvas.pack(side="left", fill="both", expand=True)

        side = tk.Frame(main, bg="#1E293B", width=310, padx=14, pady=12)
        side.pack(side="right", fill="y")
        side.pack_propagate(False)

        tk.Label(side, text="AFFICHAGE BÉTON", bg="#1E293B", fg="#93C5FD", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))
        for val, txt in [("plein", "Béton transparent + arêtes"), ("filaire", "Filaire (Aciers seuls)"), ("masque", "Masquer le béton")]:
            tk.Radiobutton(
                side, text=txt, variable=self.beton_mode, value=val, command=self._redraw,
                bg="#1E293B", fg="#E2E8F0", selectcolor="#0F172A", activebackground="#1E293B",
                activeforeground="#FFFFFF", font=("Segoe UI", 9),
            ).pack(anchor="w", pady=1)

        tk.Frame(side, bg="#334155", height=1).pack(fill="x", pady=8)
        tk.Label(side, text="DÉTAILS FERRAILLAGE RÉEL 3D", bg="#1E293B", fg="#93C5FD", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))

        gi = self.geom_info
        layers = [
            (self.show_princ, f"■ Tablier/Radier travée (HA {gi['diam_tab_trav']}, e={gi['esp_tab_trav']} cm)", "#F97316"),
            (self.show_chapeaux, f"■ Chapeaux appuis/rives (HA {gi['diam_tab_app']}, e={gi['esp_tab_app']} cm)", "#EC4899"),
            (self.show_pied, f"■ Piédroits ext. (HA {gi['diam_pied_ext']}, e={gi['esp_pied_ext']} cm)", "#38BDF8"),
            (self.show_rep, "■ Répartition longitudinale (HA 8/10, e=20 cm)", "#22C55E"),
            (self.show_epingles, "■ Épingles & étriers 135° (quinconce)", "#EAB308"),
            (self.show_equerres, "■ Équerres de renfort aux angles", "#A855F7"),
            (self.show_cotation, "■ Cotations 3D, hauteurs & niveaux", "#F8FAFC"),
            (self.show_section, "■ Plan de Coupe A-A & détails Robot", "#22D3EE"),
            (self.show_tetes, "■ Têtes Amont/Aval (Murs en aile + Parafouille)", "#38BDF8"),
            (self.show_remblai, f"■ Remblai (Hr = {p.hauteur_remblai:.2f} m)", "#D97706"),
        ]
        for var, txt, col in layers:
            tk.Checkbutton(
                side, text=txt, variable=var, command=self._redraw,
                bg="#1E293B", fg=col, selectcolor="#0F172A", activebackground="#1E293B",
                activeforeground=col, font=("Segoe UI", 9, "bold"), wraplength=275, justify="left",
            ).pack(anchor="w", pady=2)

        tk.Frame(side, bg="#334155", height=1).pack(fill="x", pady=8)
        tk.Label(side, text="CONTRÔLES SOURIS", bg="#1E293B", fg="#93C5FD", font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 3))
        tk.Label(
            side,
            text="• Clic gauche + glisser : Rotation 3D\n"
                 "• Molette : Zoom avant / arrière\n"
                 "• Clic droit + glisser : Déplacer (Pan)\n"
                 "• Panoramique 360° : Rotation auto",
            bg="#1E293B", fg="#CBD5E1", font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w")

        cent_txt = (
            f"\nPiédroit cent. : HA {gi['diam_pied_cent']}, e={gi['esp_pied_cent']} cm"
            if gi["diam_pied_cent"] else ""
        )
        tk.Label(
            side,
            text=f"Tronçon 3D : {gi['Z_len']:.2f} m | L_tot : {gi['W_tot']:.2f} m\n"
                 f"H_tot : {gi['H_tot']:.2f} m | Enrobage : {p.enrobage_cm:.1f} cm\n"
                 f"Radier travée : HA {gi['diam_rad_trav']}, e={gi['esp_rad_trav']} cm"
                 f"{cent_txt}",
            bg="#0F172A", fg="#E2E8F0", font=("Consolas", 8), justify="left", padx=10, pady=8,
        ).pack(fill="x", pady=(8, 0))

        self.canvas.bind("<ButtonPress-1>", self._on_left_down)
        self.canvas.bind("<B1-Motion>", self._on_mouse_move)
        self.canvas.bind("<ButtonPress-3>", self._on_right_down)
        self.canvas.bind("<B3-Motion>", self._on_mouse_move)
        self.canvas.bind("<ButtonRelease-1>", self._on_mouse_up)
        self.canvas.bind("<ButtonRelease-3>", self._on_mouse_up)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Configure>", lambda _e: self._redraw())

    def _set_view(self, yaw: float, pitch: float) -> None:
        self.auto_rotate = False
        self.btn_auto.configure(text="▶ Panoramique 360°", bg="#0284C7")
        self.yaw = yaw
        self.pitch = pitch
        self.pan_x = 0.0
        self.pan_y = 0.0
        self._redraw()

    def _toggle_auto_rotate(self) -> None:
        self.auto_rotate = not self.auto_rotate
        if self.auto_rotate:
            self.btn_auto.configure(text="⏸ Pause 360°", bg="#DC2626")
            self._tick_auto()
        else:
            self.btn_auto.configure(text="▶ Panoramique 360°", bg="#0284C7")

    def _tick_auto(self) -> None:
        if not self.auto_rotate or not self.winfo_exists():
            return
        self.yaw += 0.03
        self._redraw()
        self.after(30, self._tick_auto)

    def _on_left_down(self, event: tk.Event) -> None:
        self._drag_mode = "pan" if (event.state & 0x0001) else "orbit"
        self._last_xy = (event.x, event.y)

    def _on_right_down(self, event: tk.Event) -> None:
        self._drag_mode = "pan"
        self._last_xy = (event.x, event.y)

    def _on_mouse_up(self, _event: tk.Event) -> None:
        self._drag_mode = None

    def _on_mouse_move(self, event: tk.Event) -> None:
        dx = event.x - self._last_xy[0]
        dy = event.y - self._last_xy[1]
        self._last_xy = (event.x, event.y)
        if self._drag_mode == "orbit":
            self.yaw += dx * 0.01
            self.pitch = max(-1.55, min(1.55, self.pitch + dy * 0.01))
        elif self._drag_mode == "pan":
            self.pan_x += dx
            self.pan_y += dy
        self._redraw()

    def _on_wheel(self, event: tk.Event) -> None:
        factor = 1.12 if event.delta > 0 else 0.89
        self.zoom = max(0.25, min(5.0, self.zoom * factor))
        self._redraw()

    def _project(self, pt: Tuple[float, float, float], cx: float, cy: float, scale: float) -> Tuple[float, float, float]:
        x, y, z = pt
        cyaw, syaw = math.cos(self.yaw), math.sin(self.yaw)
        cpitch, spitch = math.cos(self.pitch), math.sin(self.pitch)

        x1 = x * cyaw + z * syaw
        z1 = -x * syaw + z * cyaw
        y2 = y * cpitch - z1 * spitch
        z2 = y * spitch + z1 * cpitch

        dist = 14.0
        persp = dist / max(1.5, dist - z2)
        sx = cx + x1 * scale * persp
        sy = cy - y2 * scale * persp
        return sx, sy, z2

    def _redraw(self) -> None:
        c = self.canvas
        w = max(200, c.winfo_width())
        h = max(200, c.winfo_height())
        c.delete("all")

        cx = w / 2.0 + self.pan_x
        cy = h / 2.0 + self.pan_y
        ref_dim = max(float(self.geom_info["W_tot"]), float(self.geom_info["H_tot"]), float(self.geom_info["Z_len"]))
        scale = (min(w, h) * 0.68 / max(1.0, ref_dim)) * self.zoom

        b_mode = self.beton_mode.get()
        draw_items: List[Tuple[float, str, object]] = []

        for pts, fill, outline, layer in self.faces:
            if layer == "beton" and b_mode == "masque":
                continue
            if layer == "tetes_beton" and (not self.show_tetes.get() or b_mode == "masque"):
                continue
            if layer == "remblai" and not self.show_remblai.get():
                continue
            proj = [self._project(pt, cx, cy, scale) for pt in pts]
            z_avg = sum(p[2] for p in proj) / len(proj)
            coords = [coord for p in proj for coord in (p[0], p[1])]
            if layer in ("beton", "tetes_beton") and b_mode == "filaire":
                draw_items.append((z_avg - 50.0, "poly_wire", (coords, outline)))
            elif layer == "remblai":
                draw_items.append((z_avg - 40.0, "poly_wire", (coords, outline)))
            else:
                draw_items.append((z_avg - 10.0, "poly_fill", (coords, fill, outline)))

        vis_layers = {
            "aciers_princ": self.show_princ.get(),
            "chapeaux": self.show_chapeaux.get(),
            "aciers_pied": self.show_pied.get(),
            "aciers_rep": self.show_rep.get(),
            "epingles": self.show_epingles.get(),
            "equerres": self.show_equerres.get(),
            "section": self.show_section.get(),
            "tetes_acier": self.show_tetes.get(),
        }
        for p1, p2, color, width, layer in self.segs:
            if not vis_layers.get(layer, True):
                continue
            sp1 = self._project(p1, cx, cy, scale)
            sp2 = self._project(p2, cx, cy, scale)
            z_avg = (sp1[2] + sp2[2]) * 0.5
            draw_items.append((z_avg + 0.05, "line", (sp1[0], sp1[1], sp2[0], sp2[1], color, width)))

        draw_items.sort(key=lambda item: item[0])

        for _, kind, payload in draw_items:
            if kind == "poly_wire":
                coords, outline = payload  # type: ignore[misc]
                c.create_polygon(*coords, fill="", outline=outline, width=1.1)
            elif kind == "poly_fill":
                coords, fill, outline = payload  # type: ignore[misc]
                c.create_polygon(*coords, fill=fill, outline=outline, width=1.2, stipple="gray25")
            elif kind == "line":
                x1, y1, x2, y2, color, width = payload  # type: ignore[misc]
                c.create_line(x1, y1, x2, y2, fill=color, width=width, capstyle="round")

        # Cotations 3D (lignes de cote, amorces, texte lisible)
        if self.show_cotation.get():
            dims: List[Dim3D] = self.geom_info.get("dims", [])  # type: ignore[assignment]
            for p1, p2, txt, col, _ in dims:
                s1 = self._project(p1, cx, cy, scale)
                s2 = self._project(p2, cx, cy, scale)
                c.create_line(s1[0], s1[1], s2[0], s2[1], fill=col, width=1.3, arrow=tk.BOTH, arrowshape=(7, 9, 3))
                mx, my = (s1[0] + s2[0]) * 0.5, (s1[1] + s2[1]) * 0.5
                tid = c.create_text(mx, my, text=f" {txt} ", fill=col, font=("Segoe UI", 8, "bold"))
                bb = c.bbox(tid)
                if bb:
                    bg = c.create_rectangle(bb[0] - 2, bb[1] - 1, bb[2] + 2, bb[3] + 1, fill="#0B1220", outline=col, width=0.8)
                    c.tag_raise(tid, bg)

        # Annotations niveaux & Coupe A-A (style Robot)
        labels: List[Label3D] = self.geom_info.get("labels", [])  # type: ignore[assignment]
        for pt, txt, col, layer in labels:
            if layer == "cotation" and not self.show_cotation.get():
                continue
            if layer == "section" and not self.show_section.get():
                continue
            if layer == "tetes_label" and not self.show_tetes.get():
                continue
            sp = self._project(pt, cx, cy, scale)
            tid = c.create_text(sp[0], sp[1], text=f" {txt} ", fill=col, font=("Segoe UI", 8, "bold"))
            bb = c.bbox(tid)
            if bb:
                bg = c.create_rectangle(bb[0] - 2, bb[1] - 1, bb[2] + 2, bb[3] + 1, fill="#0F172A", outline=col, width=0.8)
                c.tag_raise(tid, bg)

        # Trièdre d'axes 3D Robot (X, Y, Z) en bas à gauche
        ox, oy = 52.0, h - 48.0
        for vec, ax_lbl, ax_col in [((1.0, 0.0, 0.0), "X", "#EF4444"), ((0.0, 1.0, 0.0), "Y", "#22C55E"), ((0.0, 0.0, 1.0), "Z", "#38BDF8")]:
            px, py, _ = self._project(vec, 0.0, 0.0, 34.0)
            c.create_line(ox, oy, ox + px, oy + py, fill=ax_col, width=2.2, arrow=tk.LAST, arrowshape=(7, 9, 3))
            c.create_text(ox + px * 1.25, oy + py * 1.25, text=ax_lbl, fill=ax_col, font=("Segoe UI", 9, "bold"))
