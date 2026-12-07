"""Exporteur d'Avant-Métré / Nomenclature des Aciers (.XLSX) pour dalots BAEL 91.

Génère un classeur Excel professionnel fidèle au bordereau de ferraillage :
- Repères 1..15 (Tablier, Radier, Chapeaux, Piédroits, Répartition, Épingles, Chaises, Équerres)
- Colonne SCHEMA avec croquis de façonnage (a, b, c) générés en PNG haute netteté
- Dimensions (a, b, c, d, e), Espacement, Nombre, Longueur unitaire (m)
- Ventilation des longueurs par diamètre (Ø 8 à Ø 25)
- Récapitulatif avec formules Excel dynamiques : Longueur/diamètre, Poids unitaire, Poids/diamètre, Poids total (Kg)
- Onglet complémentaire : Avant-métré Béton & Coffrage.
"""

from __future__ import annotations

import io
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont

from core.bael91_engine import Bael91Result, SectionDesign
from core.tetes_engine import TetesResult


DIAMS_MM = [8, 10, 12, 14, 16, 20, 25]
POIDS_LIN_KG_M: Dict[int, float] = {
    8: 0.395,
    10: 0.617,
    12: 0.888,
    14: 1.208,
    16: 1.578,
    20: 2.466,
    25: 3.853,
}


def _render_schema_png(shape: str) -> io.BytesIO:
    """Dessine un croquis de façonnage net (fond blanc, trait noir) pour la colonne SCHEMA."""
    w, h = 150, 44
    img = Image.new("RGB", (w, h), "white")
    dr = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    blk = (15, 23, 42)

    if shape == "u_up":
        # U ouvert vers le haut : b aux bouts, a en bas
        dr.line([(20, 10), (20, 30), (130, 30), (130, 10)], fill=blk, width=2)
        dr.text((10, 13), "b", fill=blk, font=font)
        dr.text((72, 31), "a", fill=blk, font=font)
    elif shape == "line":
        dr.line([(18, 24), (132, 24)], fill=blk, width=2)
        dr.text((72, 10), "a", fill=blk, font=font)
    elif shape == "L":
        dr.line([(45, 34), (95, 34), (95, 8)], fill=blk, width=2)
        dr.text((66, 34), "c", fill=blk, font=font)
        dr.text((100, 16), "b", fill=blk, font=font)
    elif shape == "vert":
        dr.line([(75, 6), (75, 38)], fill=blk, width=2)
        dr.text((64, 16), "a", fill=blk, font=font)
    elif shape == "epingle_rect":
        # Étrier / U fermé côté
        dr.line([(30, 14), (115, 14), (115, 32), (30, 32), (30, 14)], fill=blk, width=2)
        dr.text((70, 2), "a", fill=blk, font=font)
        dr.text((120, 18), "b", fill=blk, font=font)
    elif shape == "cadre":
        dr.rounded_rectangle([(58, 6), (92, 38)], radius=8, outline=blk, width=2)
        dr.line([(65, 10), (75, 16)], fill=blk, width=2)
        dr.line([(85, 10), (75, 16)], fill=blk, width=2)
        dr.text((48, 17), "a", fill=blk, font=font)
        dr.text((96, 17), "a", fill=blk, font=font)
        dr.text((72, 36), "b", fill=blk, font=font)
    elif shape == "chaise":
        dr.line([(20, 32), (48, 32), (48, 12), (102, 12), (102, 32), (130, 32)], fill=blk, width=2)
        dr.text((72, 1), "a", fill=blk, font=font)
        dr.text((38, 17), "b", fill=blk, font=font)
    elif shape == "u_side":
        # U horizontal fermé à gauche : a en haut/bas, b vertical
        dr.line([(125, 10), (30, 10), (30, 34), (125, 34)], fill=blk, width=2)
        dr.text((74, 1), "a", fill=blk, font=font)
        dr.text((16, 17), "b", fill=blk, font=font)
    elif shape == "var_u":
        # U à longueur variable (b à c) avec retours a / d pour biseau
        dr.line([(24, 12), (24, 30), (126, 30), (126, 12)], fill=blk, width=2)
        dr.text((12, 14), "a", fill=blk, font=font)
        dr.text((130, 14), "d", fill=blk, font=font)
        dr.text((62, 16), "b à c", fill=blk, font=font)
    elif shape == "var_line":
        # Barre droite à longueur variable (b à c) pour biseau
        dr.line([(20, 26), (130, 26)], fill=blk, width=2)
        dr.text((62, 10), "b à c", fill=blk, font=font)
    elif shape == "epingle_135":
        dr.line([(26, 26), (124, 26)], fill=blk, width=2)
        dr.arc([(18, 14), (36, 30)], start=90, end=270, fill=blk, width=2)
        dr.arc([(114, 14), (132, 30)], start=270, end=90, fill=blk, width=2)
        dr.text((72, 28), "a", fill=blk, font=font)
        dr.text((24, 5), "b", fill=blk, font=font)
        dr.text((120, 5), "b", fill=blk, font=font)
    else:
        dr.line([(18, 22), (132, 22)], fill=blk, width=2)

    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def _find_sec(res: Bael91Result, *keywords: str) -> Optional[SectionDesign]:
    for s in res.sections:
        txt = f"{s.ensemble} {s.lieu}".lower()
        if all(k.lower() in txt for k in keywords):
            return s
    return res.sections[0] if res.sections else None


def export_avant_metre_xlsx(
    res: Bael91Result,
    out_path: Path,
    longueur_dalot_m: Optional[float] = None,
    tetes_res: Optional[TetesResult] = None,
) -> None:
    """Exporte l'avant-métré complet (nomenclature aciers + béton/coffrage + têtes) au format .xlsx."""
    p = res.params
    n_alv = p.nb_alveoles
    L = p.ouverture
    H = p.hauteur
    e_tab = p.ep_tablier
    e_rad = p.ep_radier
    e_pext = p.ep_piedroit_ext
    e_pint = p.ep_piedroit_int if n_alv > 1 else 0.0
    c_m = max(0.02, p.enrobage_cm / 100.0)

    W_tot = n_alv * L + 2.0 * e_pext + max(0, n_alv - 1) * e_pint
    if p.est_biais and res.angle_biais_deg < 89.9 and p.sens_ferraillage_biais == "ROUTE":
        W_tot = W_tot / math.sin(math.radians(res.angle_biais_deg))
    H_tot = e_rad + H + e_tab
    if longueur_dalot_m and longueur_dalot_m > 0:
        L_dalot = longueur_dalot_m
    elif p.est_biais and res.longueur_biaise > 0:
        L_dalot = res.longueur_biaise
    else:
        L_dalot = max(4.0, p.largeur_plateforme)

    if n_alv == 1:
        sec_tab_t = _find_sec(res, "Tablier")
        sec_tab_a = sec_tab_t
        sec_rad_t = sec_tab_t
        sec_rad_a = sec_tab_t
        sec_pe = _find_sec(res, "Piédroit")
        sec_pc = None
    else:
        sec_tab_t = _find_sec(res, "Tablier", "travée")
        sec_tab_a = _find_sec(res, "Tablier", "Appui")
        sec_rad_t = _find_sec(res, "Radier", "travée")
        sec_rad_a = _find_sec(res, "Radier", "Appui")
        sec_pe = _find_sec(res, "Piédroits ext")
        sec_pc = _find_sec(res, "Piédroit central")

    def s_info(sec: Optional[SectionDesign], def_d: int, def_e: int) -> Tuple[int, int]:
        if not sec:
            return def_d, def_e
        d = sec.diam_mm if sec.diam_mm in DIAMS_MM else min(DIAMS_MM, key=lambda x: abs(x - sec.diam_mm))
        return d, max(8, sec.espacement_cm)

    d_tt, e_tt = s_info(sec_tab_t, 12, 15)
    d_ta, e_ta = s_info(sec_tab_a, 14, 15)
    d_rt, e_rt = s_info(sec_rad_t, 12, 15)
    d_ra, e_ra = s_info(sec_rad_a, 12, 15)
    d_pe, e_pe = s_info(sec_pe, 10, 18)
    d_pc, e_pc = s_info(sec_pc, 12, 14)

    def n_bars(esp_cm: int, span_m: float = L_dalot) -> int:
        return max(2, int(math.floor((span_m - 2.0 * c_m) / (esp_cm / 100.0))) + 1)

    a_tot_cm = round((W_tot - 2.0 * c_m) * 100.0, 1)
    h_tot_cm = round((H_tot - 2.0 * c_m) * 100.0, 1)
    hook_cm = round(min(25.0, max(12.0, e_tab * 75.0)), 1)
    l_chap_cm = round(min(a_tot_cm, (0.50 * L + e_pint) * 100.0), 1)
    l_eq_cm = round(min(45.0, max(25.0, L * 20.0)), 1)
    l_long_cm = round((L_dalot - 2.0 * c_m) * 100.0, 1)
    esp_rep_cm = 20

    # Construction des lignes de nomenclature (Repère, Diam, Shape, (a,b,c,d,e), Esp, Nombre, Désignation)
    ep_pied_cm = round((e_pext - 2.0 * c_m) * 100.0, 1)
    ep_tab_cm = round((e_tab - 2.0 * c_m) * 100.0, 1)
    b_u_ferm = round(max(12.0, ep_tab_cm), 1)
    a_u_ferm = round(max(40.0, 2.5 * e_tab * 100.0), 1)
    rows_data: List[Tuple[str, int, str, Tuple[Optional[float], ...], str, int, str]] = [
        ("1", d_rt, "u_up", (a_tot_cm, hook_cm, None, None, None), str(e_rt), n_bars(e_rt), "Radier lit inférieur (travée)"),
        ("2", d_rt, "line", (a_tot_cm, None, None, None, None), str(e_rt), n_bars(e_rt), "Radier lit supérieur filant"),
        ("3", d_pe, "L", (None, h_tot_cm, round(min(60.0, L * 30.0), 1), None, None), str(e_pe), 2 * n_bars(e_pe), "Piédroits ext. (nappe ext. + retour)"),
        ("4", d_tt, "line", (a_tot_cm, None, None, None, None), str(e_tt), n_bars(e_tt), "Tablier lit supérieur filant"),
        ("5", d_tt, "line", (a_tot_cm, None, None, None, None), str(e_tt), n_bars(e_tt), "Tablier lit inférieur (travée)"),
        ("6", d_pe, "vert", (h_tot_cm, None, None, None, None), str(e_pe), 2 * n_bars(e_pe), "Piédroits ext. (nappe intérieure)"),
        ("7", d_ta, "L", (None, l_eq_cm, l_eq_cm, None, None), str(e_ta), 2 * n_bars(e_ta), "Équerres de liaison / renfort d'angle"),
    ]
    if n_alv == 1:
        rows_data.extend([
            ("8", 10, "line", (l_long_cm, None, None, None, None), str(esp_rep_cm), 4 * n_bars(esp_rep_cm, H), "Répartition longit. Piédroits ext."),
            ("9", 10, "line", (l_long_cm, None, None, None, None), str(esp_rep_cm), 4 * n_bars(esp_rep_cm, W_tot), "Répartition longit. Tablier & Radier"),
            ("10", 12, "u_side", (a_u_ferm, b_u_ferm, None, None, None), str(esp_rep_cm), 2 * n_bars(esp_rep_cm, W_tot), "U de fermeture bords libres (têtes)"),
        ])
    else:
        n_int = n_alv - 1
        rows_data.extend([
            ("8", d_pc, "vert", (h_tot_cm, None, None, None, None), str(e_pc), 2 * n_int * n_bars(e_pc), "Piédroits centraux (2 nappes)"),
            ("9", 10, "u_side", (round(max(45.0, l_eq_cm), 1), round(max(14.0, e_pint * 100.0 - 2 * c_m * 100.0), 1), None, None, None), str(e_pc), 2 * n_int * n_bars(e_pc), "Cadres / U piédroits centraux"),
            ("10", 10, "line", (l_long_cm, None, None, None, None), str(esp_rep_cm), (4 + 2 * n_int) * n_bars(esp_rep_cm, H), "Répartition longit. Piédroits"),
            ("11", 10, "line", (l_long_cm, None, None, None, None), str(esp_rep_cm), 4 * n_bars(esp_rep_cm, W_tot), "Répartition longit. Tablier & Radier"),
            ("12", 10, "u_side", (a_u_ferm, b_u_ferm, None, None, None), str(esp_rep_cm), 2 * n_bars(esp_rep_cm, W_tot), "U de fermeture bords libres (têtes)"),
        ])
        if n_alv == 3:
            rows_data.extend([
                ("1Bis", d_ra, "u_up", (l_chap_cm, 5.0, None, None, None), str(e_ra), n_bars(e_ra), "Complément travée centrale (Radier)"),
                ("2Bis", d_ta, "u_up", (l_chap_cm, 5.0, None, None, None), str(e_ta), n_bars(e_ta), "Complément travée centrale (Tablier)"),
            ])

    # Aciers des zones en biseau (1a, 2a, 4a, 5a : b à c) pour dalot biais
    n_biseau = 0
    if p.est_biais and res.angle_biais_deg < 89.9 and res.decalage_biseau > 0:
        n_biseau = 2 * max(2, int(round(res.decalage_biseau / (e_tt / 100.0))))
    b_min_cm = 40.0
    rows_data.extend([
        ("1a", d_rt, "var_u", (hook_cm, b_min_cm, a_tot_cm, hook_cm, None), str(e_rt), n_biseau, "Radier lit inf. — biseau biais (b à c)"),
        ("2a", d_rt, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e_rt), n_biseau, "Radier lit sup. — biseau biais (b à c)"),
        ("4a", d_tt, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e_tt), n_biseau, "Tablier lit sup. — biseau biais (b à c)"),
        ("5a", d_tt, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e_tt), n_biseau, "Tablier lit inf. — biseau biais (b à c)"),
    ])

    # Chaises, Épingles & Chaînage (11..15 en Simple / 13..17 en Double-Triple)
    surf_tab = W_tot * L_dalot
    surf_pied = 2.0 * H * L_dalot + max(0, n_alv - 1) * H * L_dalot
    rep_base = 11 if n_alv == 1 else 13
    rows_data.extend([
        (str(rep_base), 8, "chaise", (20.0, ep_tab_cm, None, None, None), "2/m²", max(4, int(round(2.0 * surf_tab))), "Chaises de maintien entre nappes"),
        (str(rep_base + 1), 12, "cadre", (ep_tab_cm, 15.0, 7.0, None, None), "2/m²", max(4, int(round(2.0 * surf_tab))), "Étriers / Cadres de montage Tablier & Radier"),
        (str(rep_base + 2), 8, "epingle_135", (ep_pied_cm, 5.0, None, None, None), "2/m²", max(4, int(round(2.0 * surf_pied))), "Épingles 135° anti-flambement piédroits"),
        (str(rep_base + 3), 12, "line", (a_tot_cm, None, None, None, None), "-", 8, "Barres de chaînage / renfort bords libres"),
        (str(rep_base + 4), 8, "cadre", (ep_tab_cm, 19.0, 7.0, None, None), str(e_tt), max(4, n_bars(e_tt)), "Cadres de couture sur épaisseur"),
    ])

    wb = Workbook()
    ws = wb.active
    ws.title = "Avant-Metre Aciers"

    thin = Side(style="thin", color="334155")
    med = Side(style="medium", color="0F172A")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="1E3A8A")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    tot_fill = PatternFill("solid", fgColor="DBEAFE")
    font_hdr = Font(name="Calibri", size=10, bold=True, color="FFFFFF")
    font_sub = Font(name="Calibri", size=9, bold=True, color="0F172A")
    font_val = Font(name="Calibri", size=10, color="0F172A")
    font_tot = Font(name="Calibri", size=10, bold=True, color="0F172A")
    align_c = Alignment(horizontal="center", vertical="center", wrap_text=True)

    # Titre général
    ws.merge_cells("A1:T1")
    ws["A1"] = (
        f"AVANT-MÉTRÉ & NOMENCLATURE DES ACIERS (BAEL 91) — DALOT {n_alv} × {L:.2f} × {H:.2f} m "
        f"| Longueur ouvrage = {L_dalot:.2f} m | Enrobage = {p.enrobage_cm:.1f} cm"
    )
    ws["A1"].font = Font(name="Calibri", size=12, bold=True, color="FFFFFF")
    ws["A1"].fill = hdr_fill
    ws["A1"].alignment = align_c
    ws.row_dimensions[1].height = 28

    # En-têtes à 2 niveaux (Lignes 2 & 3)
    ws.merge_cells("A2:A3"); ws["A2"] = "REPERE"
    ws.merge_cells("B2:B3"); ws["B2"] = "DIAMETRE\nØ (mm)"
    ws.merge_cells("C2:C3"); ws["C2"] = "SCHEMA"
    ws.merge_cells("D2:H2"); ws["D2"] = "DIMENSIONS (cm)"
    for idx, ch in enumerate(["a", "b", "c", "d", "e"], start=4):
        ws.cell(3, idx, ch)
    ws.merge_cells("I2:I3"); ws["I2"] = "ESPACEMENT\n(cm)"
    ws.merge_cells("J2:J3"); ws["J2"] = "NOMBRE"
    ws.merge_cells("K2:K3"); ws["K2"] = "LONGUEUR\nUNITAIRE (m)"
    ws.merge_cells("L2:R2"); ws["L2"] = "LONGUEUR TOTALE (m)"
    for idx, d in enumerate(DIAMS_MM, start=12):
        ws.cell(3, idx, f"Ø {d}")
    ws.merge_cells("S2:S3"); ws["S2"] = "DESIGNATION / ELEMENT"
    ws.merge_cells("T2:T3"); ws["T2"] = "POIDS (Kg)"

    for r in (2, 3):
        ws.row_dimensions[r].height = 20
        for c in range(1, 21):
            cell = ws.cell(r, c)
            cell.font = font_sub
            cell.fill = sub_fill
            cell.alignment = align_c
            cell.border = border_cell

    # Remplissage des lignes de ferraillage
    start_row = 4
    for i, (rep, diam, shape, dims_tup, esp_str, nb, desig) in enumerate(rows_data):
        r = start_row + i
        ws.row_dimensions[r].height = 36

        ws.cell(r, 1, rep)
        ws.cell(r, 2, diam)
        for j, val in enumerate(dims_tup):
            if val is not None:
                ws.cell(r, 4 + j, val)
        ws.cell(r, 9, int(esp_str) if esp_str.isdigit() else esp_str)
        ws.cell(r, 10, nb)

        # Formule longueur unitaire (m) selon la forme
        if shape == "u_up":
            ws.cell(r, 11, f"=ROUND((D{r}+2*E{r})/100,2)")
        elif shape == "u_side":
            ws.cell(r, 11, f"=ROUND((2*D{r}+E{r})/100,2)")
        elif shape == "var_u":
            ws.cell(r, 11, f"=ROUND((D{r}+G{r}+(E{r}+F{r})/2)/100,2)")
        elif shape == "var_line":
            ws.cell(r, 11, f"=ROUND(((E{r}+F{r})/2)/100,2)")
        elif shape == "L":
            ws.cell(r, 11, f"=ROUND((E{r}+F{r})/100,2)")
        elif shape == "epingle_135":
            ws.cell(r, 11, f"=ROUND((D{r}+2*E{r})/100,2)")
        elif shape == "cadre":
            ws.cell(r, 11, f"=ROUND((2*D{r}+2*E{r}+2*F{r})/100,2)")
        elif shape == "chaise":
            ws.cell(r, 11, f"=ROUND((2*D{r}+2*E{r})/100,2)")
        else:
            ws.cell(r, 11, f"=ROUND(D{r}/100,2)")

        # Ventilation dans la colonne du diamètre correspondant
        d_col = 12 + DIAMS_MM.index(diam)
        ws.cell(r, d_col, f"=ROUND(J{r}*K{r},2)")
        ws.cell(r, 19, desig)
        ws.cell(r, 20, f"=ROUND({get_column_letter(d_col)}{r}*{POIDS_LIN_KG_M[diam]},2)")

        for c in range(1, 21):
            cell = ws.cell(r, c)
            cell.font = font_val
            cell.border = border_cell
            cell.alignment = Alignment(horizontal="left" if c == 19 else "center", vertical="center")

        # Insertion de l'image schéma
        png_buf = _render_schema_png(shape)
        xl_img = XLImage(png_buf)
        xl_img.width = 115
        xl_img.height = 34
        ws.add_image(xl_img, f"C{r}")

    end_row = start_row + len(rows_data) - 1

    # ------------------------------------------------------------------
    # PIED DE TABLEAU RÉCAPITULATIF (identique au modèle Excel)
    # ------------------------------------------------------------------
    r_len = end_row + 1
    r_pu = end_row + 2
    r_poids = end_row + 3
    r_tot = end_row + 4

    labels_footer = [
        (r_len, "LONGUEUR PAR DIAMETRE (m)"),
        (r_pu, "POIDS UNITAIRE (Kg/m)"),
        (r_poids, "POIDS PAR DIAMETRE (Kg)"),
        (r_tot, "POIDS TOTAL (Kg)"),
    ]
    for rf, lbl in labels_footer:
        ws.row_dimensions[rf].height = 22
        ws.merge_cells(start_row=rf, start_column=8, end_row=rf, end_column=11)
        ws.cell(rf, 8, lbl).font = font_tot
        ws.cell(rf, 8).alignment = Alignment(horizontal="right", vertical="center")
        for c in range(8, 19):
            ws.cell(rf, c).border = border_cell
            if rf == r_tot:
                ws.cell(rf, c).fill = tot_fill

    for idx, d in enumerate(DIAMS_MM):
        col = 12 + idx
        col_ltr = get_column_letter(col)
        ws.cell(r_len, col, f"=ROUND(SUM({col_ltr}{start_row}:{col_ltr}{end_row}),2)").font = font_tot
        ws.cell(r_pu, col, POIDS_LIN_KG_M[d]).font = font_val
        ws.cell(r_poids, col, f"=ROUND({col_ltr}{r_len}*{col_ltr}{r_pu},2)").font = font_tot
        for rf in (r_len, r_pu, r_poids):
            ws.cell(rf, col).alignment = align_c

    ws.merge_cells(start_row=r_tot, start_column=12, end_row=r_tot, end_column=18)
    ws.cell(r_tot, 12, f"=ROUND(SUM(L{r_poids}:R{r_poids}),1)")
    ws.cell(r_tot, 12).font = Font(name="Calibri", size=12, bold=True, color="1E3A8A")
    ws.cell(r_tot, 12).alignment = align_c

    # Largeurs de colonnes
    widths = {
        1: 9, 2: 11, 3: 18, 4: 8, 5: 8, 6: 8, 7: 7, 8: 7,
        9: 13, 10: 10, 11: 14,
        12: 10, 13: 10, 14: 10, 15: 10, 16: 10, 17: 10, 18: 10,
        19: 36, 20: 12,
    }
    for col, w in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = w

    # ------------------------------------------------------------------
    # ONGLET 2 : AVANT-MÉTRÉ BÉTON & COFFRAGE
    # ------------------------------------------------------------------
    ws2 = wb.create_sheet("Beton et Coffrage")
    ws2.merge_cells("A1:E1")
    ws2["A1"] = f"AVANT-MÉTRÉ BÉTON & COFFRAGE — DALOT {n_alv} × {L:.2f} × {H:.2f} m (Longueur = {L_dalot:.2f} m)"
    ws2["A1"].font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws2["A1"].fill = hdr_fill
    ws2["A1"].alignment = align_c
    ws2.row_dimensions[1].height = 26

    for c, h_txt in enumerate(["Désignation", "Unité", "Formule / Détail", "Quantité", "Observation"], start=1):
        cell = ws2.cell(2, c, h_txt)
        cell.font = font_sub
        cell.fill = sub_fill
        cell.alignment = align_c
        cell.border = border_cell

    vol_rad = round(W_tot * e_rad * L_dalot, 3)
    vol_tab = round(W_tot * e_tab * L_dalot, 3)
    vol_pied = round((2.0 * e_pext + max(0, n_alv - 1) * e_pint) * H * L_dalot, 3)
    vol_bp = round((W_tot + 0.20) * 0.10 * L_dalot, 3)
    cof_ext = round(2.0 * H_tot * L_dalot, 2)
    cof_int = round(n_alv * (2.0 * H + L) * L_dalot, 2)

    beton_rows = [
        ("Béton de propreté (ép. 10 cm)", "m³", f"({W_tot:.2f} + 0.20) × 0.10 × {L_dalot:.2f}", vol_bp, "Sous radier"),
        ("Béton armé — Radier", "m³", f"{W_tot:.2f} × {e_rad:.2f} × {L_dalot:.2f}", vol_rad, f"fc28 = {p.fc28:.0f} MPa"),
        ("Béton armé — Piédroits (ext. & cent.)", "m³", f"({2*e_pext + max(0,n_alv-1)*e_pint:.2f}) × {H:.2f} × {L_dalot:.2f}", vol_pied, f"fc28 = {p.fc28:.0f} MPa"),
        ("Béton armé — Tablier", "m³", f"{W_tot:.2f} × {e_tab:.2f} × {L_dalot:.2f}", vol_tab, f"fc28 = {p.fc28:.0f} MPa"),
        ("TOTAL BÉTON ARMÉ", "m³", "Somme Radier + Piédroits + Tablier", "=ROUND(SUM(D4:D6),3)", "Ouvrage complet"),
        ("Coffrage parements extérieurs", "m²", f"2 × {H_tot:.2f} × {L_dalot:.2f}", cof_ext, "Joues extérieures"),
        ("Coffrage intérieur alvéoles", "m²", f"{n_alv} × (2×{H:.2f} + {L:.2f}) × {L_dalot:.2f}", cof_int, "Piédroits + sous-face tablier"),
        ("TOTAL COFFRAGE", "m²", "Somme Extérieur + Intérieur", "=ROUND(SUM(D8:D9),2)", "Surface coffrée totale"),
    ]
    for idx, (des, unit, form, qty, obs) in enumerate(beton_rows, start=3):
        ws2.row_dimensions[idx].height = 20
        for c, v in enumerate([des, unit, form, qty, obs], start=1):
            cell = ws2.cell(idx, c, v)
            cell.border = border_cell
            is_tot = "TOTAL" in des
            cell.font = font_tot if is_tot else font_val
            if is_tot:
                cell.fill = tot_fill
            cell.alignment = Alignment(horizontal="center" if c in (2, 4) else "left", vertical="center")

    for c, w in {1: 36, 2: 10, 3: 32, 4: 14, 5: 26}.items():
        ws2.column_dimensions[get_column_letter(c)].width = w

    # ------------------------------------------------------------------
    # ONGLET 3 : FERRAILLAGE DES TÊTES AMONT & AVAL (si calculé)
    # ------------------------------------------------------------------
    if tetes_res is not None:
        ws3 = wb.create_sheet("Ferr. Tetes (Aciers)")
        pt = tetes_res.params_tetes
        L_aile = tetes_res.longueur_aile
        h_moy_aile = 0.5 * (tetes_res.h_mur_max + pt.hauteur_bout_m)
        h_front = tetes_res.h_front
        prof_pf = pt.prof_parafouille

        def _tsec(kw: str) -> Tuple[int, int]:
            for s in tetes_res.sections:
                if kw.lower() in f"{s.ensemble} {s.lieu}".lower():
                    d = s.diam_mm if s.diam_mm in DIAMS_MM else min(DIAMS_MM, key=lambda x: abs(x - s.diam_mm))
                    return d, max(8, s.espacement_cm)
            return 10, 15

        d_ma, e_ma = _tsec("Voile mur")
        d_sem, e_sem = _tsec("Semelle")
        d_fr, e_fr = _tsec("Mur de front")
        d_pf, e_pf = _tsec("parafouille")

        t_rows = [
            ("T1", d_ma, "L", (None, round((h_moy_aile - 2 * c_m) * 100, 1), round((pt.larg_semelle - 2 * c_m) * 100, 1), None, None),
             str(e_ma), 4 * n_bars(e_ma, L_aile), "Murs en aile (4x) — Aciers verticaux (face terre)"),
            ("T2", 10, "line", (round((L_aile - 2 * c_m) * 100, 1), None, None, None, None),
             "20", 4 * 2 * n_bars(20, h_moy_aile), "Murs en aile (4x) — Répartition horizontale (2 nappes)"),
            ("T3", d_sem, "u_up", (round((pt.larg_semelle - 2 * c_m) * 100, 1), round(max(10.0, (pt.ep_semelle - 2 * c_m) * 100), 1), None, None, None),
             str(e_sem), 4 * n_bars(e_sem, L_aile), "Semelles murs en aile (4x) — Aciers principaux"),
            ("T4", 10, "line", (round((L_aile - 2 * c_m) * 100, 1), None, None, None, None),
             "20", 4 * 2 * n_bars(20, pt.larg_semelle), "Semelles murs en aile (4x) — Répartition longitudinale"),
            ("T5", d_fr, "vert", (round((h_front - 2 * c_m) * 100, 1), None, None, None, None),
             str(e_fr), 2 * 2 * n_bars(e_fr, W_tot), "Murs de front (2x) — Aciers verticaux (2 nappes)"),
            ("T6", 10, "line", (a_tot_cm, None, None, None, None),
             "20", 2 * 2 * n_bars(20, h_front), "Murs de front (2x) — Répartition horizontale"),
            ("T7", d_pf, "u_up", (round((prof_pf + e_rad - 2 * c_m) * 100, 1), round(max(10.0, (pt.ep_parafouille - 2 * c_m) * 100), 1), None, None, None),
             str(e_pf), 2 * n_bars(e_pf, W_tot), "Bêches parafouille (2x) — Étriers verticaux"),
            ("T8", 10, "line", (a_tot_cm, None, None, None, None),
             "20", 2 * 2 * n_bars(20, prof_pf), "Bêches parafouille (2x) — Filants horizontaux"),
        ]

        ws3.merge_cells("A1:T1")
        ws3["A1"] = (
            f"NOMENCLATURE ACIERS — TÊTES AMONT & AVAL (4 Murs en aile α={pt.angle_evasement_deg:.0f}°, "
            f"2 Murs de front, 2 Parafouilles prof. {prof_pf:.2f} m)"
        )
        ws3["A1"].font = font_hdr
        ws3["A1"].fill = hdr_fill
        ws3["A1"].alignment = align_c
        ws3.row_dimensions[1].height = 28

        for c, h_txt in enumerate([
            "REPERE", "DIAMETRE\nØ (mm)", "SCHEMA", "DIMENSIONS (cm)", "", "", "", "",
            "ESPACEMENT\n(cm)", "NOMBRE", "LONGUEUR\nUNITAIRE (m)", "LONGUEUR TOTALE (m)",
            "", "", "", "", "", "", "DESIGNATION / ELEMENT", "POIDS\n(Kg)",
        ], start=1):
            ws3.cell(2, c, h_txt)
        for j, sub_txt in enumerate(["a", "b", "c", "d", "e"], start=4):
            ws3.cell(3, j, sub_txt)
        for j, d in enumerate(DIAMS_MM, start=12):
            ws3.cell(3, j, f"Ø {d}")

        for r_merge in [(2, 1, 3, 1), (2, 2, 3, 2), (2, 3, 3, 3), (2, 4, 2, 8),
                        (2, 9, 3, 9), (2, 10, 3, 10), (2, 11, 3, 11), (2, 12, 2, 18),
                        (2, 19, 3, 19), (2, 20, 3, 20)]:
            ws3.merge_cells(start_row=r_merge[0], start_column=r_merge[1], end_row=r_merge[2], end_column=r_merge[3])

        ws3.row_dimensions[2].height = 22
        ws3.row_dimensions[3].height = 20
        for rr in (2, 3):
            for cc in range(1, 21):
                cell = ws3.cell(rr, cc)
                cell.font = font_sub
                cell.fill = sub_fill
                cell.alignment = align_c
                cell.border = border_cell

        t_start = 4
        for i, (rep, diam, shape, dims_tup, esp_str, nb, desig) in enumerate(t_rows):
            r = t_start + i
            ws3.row_dimensions[r].height = 36
            ws3.cell(r, 1, rep)
            ws3.cell(r, 2, diam)
            for j, val in enumerate(dims_tup):
                if val is not None:
                    ws3.cell(r, 4 + j, val)
            ws3.cell(r, 9, int(esp_str) if esp_str.isdigit() else esp_str)
            ws3.cell(r, 10, nb)
            if shape == "u_up":
                ws3.cell(r, 11, f"=ROUND((D{r}+2*E{r})/100,2)")
            elif shape == "L":
                ws3.cell(r, 11, f"=ROUND((E{r}+F{r})/100,2)")
            else:
                ws3.cell(r, 11, f"=ROUND(D{r}/100,2)")

            d_col = 12 + DIAMS_MM.index(diam)
            ws3.cell(r, d_col, f"=ROUND(J{r}*K{r},2)")
            ws3.cell(r, 19, desig)
            ws3.cell(r, 20, f"=ROUND({get_column_letter(d_col)}{r}*{POIDS_LIN_KG_M[diam]},2)")

            for c in range(1, 21):
                cell = ws3.cell(r, c)
                cell.font = font_val
                cell.border = border_cell
                cell.alignment = Alignment(horizontal="left" if c == 19 else "center", vertical="center")

            png_buf = _render_schema_png(shape)
            xl_img = XLImage(png_buf)
            xl_img.width = 115
            xl_img.height = 34
            ws3.add_image(xl_img, f"C{r}")

        t_end = t_start + len(t_rows) - 1
        tr_len, tr_pu, tr_poids, tr_tot = t_end + 1, t_end + 2, t_end + 3, t_end + 4
        for rf, lbl in [
            (tr_len, "LONGUEUR PAR DIAMETRE (m)"),
            (tr_pu, "POIDS UNITAIRE (Kg/m)"),
            (tr_poids, "POIDS PAR DIAMETRE (Kg)"),
            (tr_tot, "POIDS TOTAL TETES (Kg)"),
        ]:
            ws3.row_dimensions[rf].height = 22
            ws3.merge_cells(start_row=rf, start_column=8, end_row=rf, end_column=11)
            ws3.cell(rf, 8, lbl).font = font_tot
            ws3.cell(rf, 8).alignment = Alignment(horizontal="right", vertical="center")
            for c in range(8, 19):
                ws3.cell(rf, c).border = border_cell
                if rf == tr_tot:
                    ws3.cell(rf, c).fill = tot_fill

        for idx, d in enumerate(DIAMS_MM):
            col = 12 + idx
            col_ltr = get_column_letter(col)
            ws3.cell(tr_len, col, f"=ROUND(SUM({col_ltr}{t_start}:{col_ltr}{t_end}),2)").font = font_tot
            ws3.cell(tr_pu, col, POIDS_LIN_KG_M[d]).font = font_val
            ws3.cell(tr_poids, col, f"=ROUND({col_ltr}{tr_len}*{col_ltr}{tr_pu},2)").font = font_tot
            for rf in (tr_len, tr_pu, tr_poids):
                ws3.cell(rf, col).alignment = align_c

        ws3.merge_cells(start_row=tr_tot, start_column=12, end_row=tr_tot, end_column=18)
        ws3.cell(tr_tot, 12, f"=ROUND(SUM(L{tr_poids}:R{tr_poids}),1)")
        ws3.cell(tr_tot, 12).font = Font(name="Calibri", size=12, bold=True, color="1E3A8A")
        ws3.cell(tr_tot, 12).alignment = align_c

        for col, w in widths.items():
            ws3.column_dimensions[get_column_letter(col)].width = w

    wb.save(out_path)
