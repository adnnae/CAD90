"""
bq_export.py – Export Avant-Métré Excel (CCBA 68 / CAD90) avec le même design
moderne, schémas graphiques PNG, biseaux biais (1a, 2a, 4a, 5a), béton/coffrage
et nomenclature des têtes que le module BAEL 91.
"""

from __future__ import annotations

from datetime import datetime
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

try:
    from openpyxl import Workbook
    from openpyxl.drawing.image import Image as XLImage
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

from core.avant_metre import DIAMS_MM, POIDS_LIN_KG_M, _render_schema_png


def _safe_float(val, default: float = 0.0) -> float:
    try:
        return float(str(val).strip())
    except Exception:
        return default


def _safe_int(val, default: int = 0) -> int:
    try:
        return int(float(str(val).strip()))
    except Exception:
        return default


def _norm_diam(d: float) -> int:
    di = int(round(d))
    if di in DIAMS_MM:
        return di
    return min(DIAMS_MM, key=lambda x: abs(x - di))


def export_bq_excel(
    output_path: str,
    structure_type_name: str,
    params: dict,
    armatures: list,
    etriers: list,
    template_path: Optional[str] = None,
) -> str:
    """Génère le classeur Excel CCBA 68 (Droit & Biais) avec schémas PNG et design unifié."""
    if not HAS_OPENPYXL:
        raise ImportError("openpyxl non installé. Lancez : pip install openpyxl")

    stype = structure_type_name.lower()
    n_alv = {"simple": 1, "double": 2, "triple": 3}.get(stype)
    if n_alv is None:
        raise ValueError(f"Type inconnu : '{stype}'. Attendu : simple, double ou triple.")

    L = _safe_float(params.get("ouverture", 2.0), 2.0)
    H = _safe_float(params.get("gabarit", 2.0), 2.0)
    ep = _safe_float(params.get("epaisseur", 0.20), 0.20)
    L_plat = _safe_float(params.get("longueur_ouvrage", 10.0), 10.0)
    angle_biais = max(30.0, min(90.0, _safe_float(params.get("angle_biais", 90.0), 90.0)))
    h_paraf = _safe_float(params.get("hauteur_parafouille", 1.0), 1.0)
    nom_proj = str(params.get("nom_fichier", "DALOT01"))

    est_biais = angle_biais < 89.9
    sin_a = math.sin(math.radians(angle_biais))
    tan_phi = math.tan(math.radians(90.0 - angle_biais))
    L_dalot = (L_plat / sin_a) if est_biais else L_plat

    c_m = 0.03
    W_tot_droit = n_alv * L + (n_alv + 1) * ep
    W_tot = (W_tot_droit / sin_a) if est_biais else W_tot_droit
    H_tot = H + 2.0 * ep

    a_tot_cm = round((W_tot - 2.0 * c_m) * 100.0, 1)
    h_tot_cm = round((H_tot - 2.0 * c_m) * 100.0, 1)
    l_long_cm = round((L_dalot - 2.0 * c_m) * 100.0, 1)
    hook_cm = 60.0
    l_chap_cm = round(min(a_tot_cm, (0.50 * L + ep) * 100.0), 1)
    l_eq_cm = round(min(50.0, max(30.0, L * 25.0)), 1)

    # Indexer les aciers retournés par le moteur CAD90
    arm_map: Dict[int, dict] = {}
    for a in armatures:
        num = _safe_int(a.get("acier_num", 0))
        if num > 0:
            arm_map[num] = a

    def arm_info(num: int, def_d: int, def_e: int, def_nb: int) -> Tuple[int, int, int, float]:
        a = arm_map.get(num)
        if not a:
            return def_d, def_e, def_nb, 0.0
        d = _norm_diam(_safe_float(a.get("diametre", def_d), def_d))
        esp_raw = _safe_float(a.get("espacement", def_e / 100.0), def_e / 100.0)
        esp_cm = max(5, int(round(esp_raw * 100.0 if esp_raw < 1.0 else esp_raw)))
        nb = max(1, _safe_int(a.get("nombre", def_nb), def_nb))
        if est_biais:
            nb = max(nb, int(round(nb / sin_a)))
        lu = _safe_float(a.get("longueur", 0.0), 0.0)
        return d, esp_cm, nb, lu

    def n_bars(esp_cm: int, span_m: float = L_dalot) -> int:
        return max(2, int(math.floor((span_m - 2.0 * c_m) / (esp_cm / 100.0))) + 1)

    d1, e1, n1, _ = arm_info(1, 12, 20, n_bars(20))
    d2, e2, n2, _ = arm_info(2, 12, 20, n_bars(20))
    d3, e3, n3, _ = arm_info(3, 12, 20, 2 * n_bars(20))
    d4, e4, n4, _ = arm_info(4, 12, 20, n_bars(20))
    d5, e5, n5, _ = arm_info(5, 14, 20, n_bars(20))
    d6, e6, n6, _ = arm_info(6, 12, 20, 2 * n_bars(20))
    d7, e7, n7, _ = arm_info(7, 12, 20, 2 * n_bars(20))

    ep_cm = round((ep - 2.0 * c_m) * 100.0, 1)
    a_u_ferm = round(max(40.0, 2.5 * ep * 100.0), 1)
    esp_rep = 20

    rows_data: List[Tuple[str, int, str, Tuple[Optional[float], ...], str, int, str]] = [
        ("1", d1, "u_up", (a_tot_cm, hook_cm, None, None, None), str(e1), n1, "Radier lit inférieur (travée)"),
        ("2", d2, "line", (a_tot_cm, None, None, None, None), str(e2), n2, "Radier lit supérieur filant"),
        ("3", d3, "L", (None, h_tot_cm, round(min(60.0, L * 30.0), 1), None, None), str(e3), n3, "Piédroits ext. (nappe ext. + retour)"),
        ("4", d4, "line", (a_tot_cm, None, None, None, None), str(e4), n4, "Tablier lit supérieur filant"),
        ("5", d5, "line", (a_tot_cm, None, None, None, None), str(e5), n5, "Tablier lit inférieur (travée)"),
        ("6", d6, "vert", (h_tot_cm, None, None, None, None), str(e6), n6, "Piédroits ext. (nappe intérieure)"),
        ("7", d7, "L", (None, l_eq_cm, l_eq_cm, None, None), str(e7), n7, "Équerres de liaison / renfort d'angle"),
    ]

    if n_alv == 1:
        d8, e8, n8, _ = arm_info(8, 12, 22, 4 * n_bars(22, H))
        d9, e9, n9, _ = arm_info(9, 12, 22, 4 * n_bars(22, W_tot))
        d10, e10, n10, _ = arm_info(10, 12, 22, 2 * n_bars(22, W_tot))
        rows_data.extend([
            ("8", d8, "line", (l_long_cm, None, None, None, None), str(e8), n8, "Répartition longit. Piédroits ext."),
            ("9", d9, "line", (l_long_cm, None, None, None, None), str(e9), n9, "Répartition longit. Tablier & Radier"),
            ("10", d10, "u_side", (a_u_ferm, ep_cm, None, None, None), str(e10), n10, "U de fermeture bords libres (têtes)"),
        ])
    else:
        n_int = n_alv - 1
        d8, e8, n8, _ = arm_info(8, 10, 20, 2 * n_int * n_bars(20))
        d9, e9, n9, _ = arm_info(9, 10, 20, 2 * n_int * n_bars(20))
        d10, e10, n10, _ = arm_info(10, 10, 20, (4 + 2 * n_int) * n_bars(20, H))
        d11, e11, n11, _ = arm_info(11, 10, 20, 4 * n_bars(20, W_tot))
        d12, e12, n12, _ = arm_info(12, 10, 20, 2 * n_bars(20, W_tot))
        rows_data.extend([
            ("8", d8, "vert", (h_tot_cm, None, None, None, None), str(e8), n8, "Piédroits centraux (2 nappes)"),
            ("9", d9, "u_side", (round(max(45.0, l_eq_cm), 1), ep_cm, None, None, None), str(e9), n9, "Cadres / U piédroits centraux"),
            ("10", d10, "line", (l_long_cm, None, None, None, None), str(e10), n10, "Répartition longit. Piédroits"),
            ("11", d11, "line", (l_long_cm, None, None, None, None), str(e11), n11, "Répartition longit. Tablier & Radier"),
            ("12", d12, "u_side", (a_u_ferm, ep_cm, None, None, None), str(e12), n12, "U de fermeture bords libres (têtes)"),
        ])
        if n_alv == 3:
            rows_data.extend([
                ("1Bis", d1, "u_up", (l_chap_cm, 5.0, None, None, None), str(e1), n_bars(e1), "Complément travée centrale (Radier)"),
                ("2Bis", d4, "u_up", (l_chap_cm, 5.0, None, None, None), str(e4), n_bars(e4), "Complément travée centrale (Tablier)"),
            ])

    # Barres variables de biseau (1a, 2a, 4a, 5a) : N=0 si droit 90°, N>0 automatique si biais
    decalage_biseau = W_tot_droit * tan_phi
    n_biseau = (2 * max(2, int(round(decalage_biseau / (e5 / 100.0))))) if est_biais else 0
    b_min_cm = 40.0
    rows_data.extend([
        ("1a", d1, "var_u", (hook_cm, b_min_cm, a_tot_cm, hook_cm, None), str(e1), n_biseau, "Radier lit inf. — biseau biais (b à c)"),
        ("2a", d2, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e2), n_biseau, "Radier lit sup. — biseau biais (b à c)"),
        ("4a", d4, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e4), n_biseau, "Tablier lit sup. — biseau biais (b à c)"),
        ("5a", d5, "var_line", (None, b_min_cm, a_tot_cm, None, None), str(e5), n_biseau, "Tablier lit inf. — biseau biais (b à c)"),
    ])

    surf_tab = W_tot * L_dalot
    surf_pied = (n_alv + 1) * H * L_dalot
    rep_base = 11 if n_alv == 1 else 13
    rows_data.extend([
        (str(rep_base), 8, "chaise", (20.0, ep_cm, None, None, None), "2/m²", max(4, int(round(2.0 * surf_tab))), "Chaises de maintien entre nappes"),
        (str(rep_base + 1), 12, "cadre", (ep_cm, 15.0, 7.0, None, None), "2/m²", max(4, int(round(2.0 * surf_tab))), "Étriers / Cadres de montage Tablier & Radier"),
        (str(rep_base + 2), 8, "epingle_135", (ep_cm, 5.0, None, None, None), "2/m²", max(4, int(round(2.0 * surf_pied))), "Épingles 135° anti-flambement piédroits"),
        (str(rep_base + 3), 12, "line", (a_tot_cm, None, None, None, None), "-", 8, "Barres de chaînage / renfort bords libres"),
        (str(rep_base + 4), 8, "cadre", (ep_cm, 19.0, 7.0, None, None), str(e5), max(4, n_bars(e5)), "Cadres de couture sur épaisseur"),
    ])

    # ── Création du classeur Excel (Design identique BAEL 91) ─────────────────
    wb = Workbook()
    ws = wb.active
    ws.title = "Avant-Metre CCBA68"

    thin = Side(style="thin", color="334155")
    med = Side(style="medium", color="0F172A")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="1E3A8A")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    tot_fill = PatternFill("solid", fgColor="DBEAFE")
    font_sub = Font(name="Calibri", size=9, bold=True, color="0F172A")
    font_val = Font(name="Calibri", size=10, color="0F172A")
    font_tot = Font(name="Calibri", size=10, bold=True, color="0F172A")
    align_c = Alignment(horizontal="center", vertical="center", wrap_text=True)

    now = datetime.now().strftime("%d/%m/%Y %H:%M")
    biais_tag = f" | Biais α={angle_biais:.1f}° (φ={90.0 - angle_biais:.1f}°)" if est_biais else " | Angle biais = 90.0°"
    ws.merge_cells("A1:T1")
    ws["A1"] = (
        f"AVANT-MÉTRÉ & NOMENCLATURE DES ACIERS (CCBA 68 / FASC. 61) — {nom_proj} — "
        f"DALOT {n_alv} × {L:.2f} × {H:.2f} m | L_ouvrage = {L_dalot:.2f} m{biais_tag} | {now}"
    )
    ws["A1"].font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws["A1"].fill = hdr_fill
    ws["A1"].alignment = align_c
    ws.row_dimensions[1].height = 28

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

        d_col = 12 + DIAMS_MM.index(diam)
        ws.cell(r, d_col, f"=ROUND(J{r}*K{r},2)")
        ws.cell(r, 19, desig)
        ws.cell(r, 20, f"=ROUND({get_column_letter(d_col)}{r}*{POIDS_LIN_KG_M[diam]},2)")

        for c in range(1, 21):
            cell = ws.cell(r, c)
            cell.font = font_val
            cell.border = border_cell
            cell.alignment = Alignment(horizontal="left" if c == 19 else "center", vertical="center")

        png_buf = _render_schema_png(shape)
        xl_img = XLImage(png_buf)
        xl_img.width = 115
        xl_img.height = 34
        ws.add_image(xl_img, f"C{r}")

    end_row = start_row + len(rows_data) - 1
    r_len, r_pu, r_poids, r_tot = end_row + 1, end_row + 2, end_row + 3, end_row + 4
    for rf, lbl in [
        (r_len, "LONGUEUR PAR DIAMETRE (m)"),
        (r_pu, "POIDS UNITAIRE (Kg/m)"),
        (r_poids, "POIDS PAR DIAMETRE (Kg)"),
        (r_tot, "POIDS TOTAL (Kg)"),
    ]:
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
        ws.cell(r_len, col, f"=SUM({col_ltr}{start_row}:{col_ltr}{end_row})").number_format = "0.00"
        ws.cell(r_pu, col, POIDS_LIN_KG_M[d]).number_format = "0.000"
        ws.cell(r_poids, col, f"=ROUND({col_ltr}{r_len}*{col_ltr}{r_pu},2)").number_format = "0.00"
        for rf in (r_len, r_pu, r_poids):
            ws.cell(rf, col).font = font_tot if rf == r_poids else font_val
            ws.cell(rf, col).alignment = align_c

    ws.merge_cells(start_row=r_tot, start_column=12, end_row=r_tot, end_column=18)
    ws.cell(r_tot, 12, f"=ROUND(SUM(L{r_poids}:R{r_poids}),2)")
    ws.cell(r_tot, 12).font = Font(name="Calibri", size=12, bold=True, color="1E3A8A")
    ws.cell(r_tot, 12).alignment = align_c
    ws.cell(r_tot, 12).number_format = '#,##0.00 "Kg"'

    # ── Tableau 2 : Béton & Coffrage ──────────────────────────────────────────
    r_bet = r_tot + 2
    ws.merge_cells(start_row=r_bet, start_column=1, end_row=r_bet, end_column=10)
    ws.cell(r_bet, 1, f"AVANT-MÉTRÉ BÉTON & COFFRAGE — DALOT {n_alv} × {L:.2f} × {H:.2f} m (L = {L_dalot:.2f} m)")
    ws.cell(r_bet, 1).font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws.cell(r_bet, 1).fill = hdr_fill
    ws.cell(r_bet, 1).alignment = align_c
    ws.row_dimensions[r_bet].height = 24

    r_bh = r_bet + 1
    for c_s, c_e, htxt in [(1, 4, "Désignation"), (5, 5, "Unité"), (6, 8, "Formule / Détail"), (9, 9, "Quantité"), (10, 10, "Observation")]:
        if c_e > c_s:
            ws.merge_cells(start_row=r_bh, start_column=c_s, end_row=r_bh, end_column=c_e)
        for cc in range(c_s, c_e + 1):
            ws.cell(r_bh, cc).fill = sub_fill
            ws.cell(r_bh, cc).border = border_cell
            ws.cell(r_bh, cc).font = font_sub
            ws.cell(r_bh, cc).alignment = align_c
        ws.cell(r_bh, c_s, htxt)

    v_prop = round((W_tot + 0.20) * 0.10 * L_dalot, 2)
    v_rad = round(W_tot * ep * L_dalot, 2)
    v_pied = round((n_alv + 1) * ep * H * L_dalot, 2)
    v_tab = round(W_tot * ep * L_dalot, 2)
    s_ext = round(2.0 * H_tot * L_dalot, 2)
    s_int = round(n_alv * (2.0 * H + L) * L_dalot, 2)

    bet_rows = [
        ("Béton de propreté (ép. 10 cm)", "m³", f"({W_tot:.2f}+0.20)×0.10×{L_dalot:.2f}", v_prop, "Sous radier"),
        ("Béton armé — Radier", "m³", f"{W_tot:.2f}×{ep:.2f}×{L_dalot:.2f}", v_rad, "CCBA 68"),
        ("Béton armé — Piédroits", "m³", f"{(n_alv+1)*ep:.2f}×{H:.2f}×{L_dalot:.2f}", v_pied, "Ext. & cent."),
        ("Béton armé — Tablier", "m³", f"{W_tot:.2f}×{ep:.2f}×{L_dalot:.2f}", v_tab, "CCBA 68"),
        ("TOTAL BÉTON ARMÉ", "m³", "Somme Radier+Piédroits+Tablier", f"=SUM(I{r_bh+2}:I{r_bh+4})", "Ouvrage complet"),
        ("Coffrage parements extérieurs", "m²", f"2×{H_tot:.2f}×{L_dalot:.2f}", s_ext, "Joues extérieures"),
        ("Coffrage intérieur alvéoles", "m²", f"{n_alv}×(2×{H:.2f}+{L:.2f})×{L_dalot:.2f}", s_int, "Piédroits+sous-face"),
        ("TOTAL COFFRAGE", "m²", "Extérieur + Intérieur", f"=SUM(I{r_bh+6}:I{r_bh+7})", "Surface coffrée"),
    ]
    for idx_b, (des, uni, frm, qte, obs) in enumerate(bet_rows):
        rb = r_bh + 1 + idx_b
        ws.row_dimensions[rb].height = 20
        is_tot = des.startswith("TOTAL")
        for c_s, c_e, val in [(1, 4, des), (5, 5, uni), (6, 8, frm), (9, 9, qte), (10, 10, obs)]:
            if c_e > c_s:
                ws.merge_cells(start_row=rb, start_column=c_s, end_row=rb, end_column=c_e)
            ws.cell(rb, c_s, val)
            for cc in range(c_s, c_e + 1):
                cell = ws.cell(rb, cc)
                cell.border = border_cell
                cell.font = font_tot if is_tot else font_val
                cell.alignment = Alignment(horizontal="left" if c_s in (1, 10) else "center", vertical="center")
                if is_tot:
                    cell.fill = tot_fill

    # ── Tableau 3 : Têtes Amont & Aval ────────────────────────────────────────
    r_tet = r_bh + len(bet_rows) + 2
    ws.merge_cells(start_row=r_tet, start_column=1, end_row=r_tet, end_column=20)
    ws.cell(r_tet, 1, f"NOMENCLATURE ACIERS — TÊTES AMONT & AVAL (4 Murs en aile, 2 Murs de front, 2 Parafouilles H={h_paraf:.2f}m)")
    ws.cell(r_tet, 1).font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws.cell(r_tet, 1).fill = hdr_fill
    ws.cell(r_tet, 1).alignment = align_c
    ws.row_dimensions[r_tet].height = 24

    l_aile = max(1.2, (H_tot + 0.8 - 0.40) * 1.5)
    l_aile_cm = round(l_aile * 100.0, 1)
    h_mur_cm = round((H_tot + 0.6 - c_m) * 100.0, 1)
    pf_cm = round((h_paraf - c_m) * 100.0, 1)
    tetes_rows = [
        ("T1", 10, "L", (None, h_mur_cm, 120.0, None, None), "15", max(16, 4 * n_bars(15, l_aile)), "Murs en aile (4x) — Aciers verticaux"),
        ("T2", 10, "line", (l_aile_cm, None, None, None, None), "20", max(16, 8 * n_bars(20, H_tot)), "Murs en aile (4x) — Répartition horizontale"),
        ("T3", 10, "u_up", (140.0, 22.0, None, None, None), "15", max(16, 4 * n_bars(15, l_aile)), "Semelles murs en aile (4x)"),
        ("T4", 10, "line", (l_aile_cm, None, None, None, None), "20", max(16, 8 * 4), "Semelles murs en aile — Répartition longit."),
        ("T5", 10, "line", (100.0, None, None, None, None), "20", max(8, 2 * n_bars(20, W_tot)), "Murs de front (2x) — Aciers verticaux"),
        ("T6", 10, "line", (a_tot_cm, None, None, None, None), "20", 12, "Murs de front (2x) — Répartition horizontale"),
        ("T7", 10, "u_up", (pf_cm, 22.0, None, None, None), "20", max(8, 2 * n_bars(20, W_tot)), "Bêches parafouille (2x) — Étriers verticaux"),
        ("T8", 10, "line", (a_tot_cm, None, None, None, None), "20", 10, "Bêches parafouille (2x) — Filants horizontaux"),
    ]
    rt_s = r_tet + 1
    for idx_t, (rep, diam, shape, dims_tup, esp_str, nb, desig) in enumerate(tetes_rows):
        rt = rt_s + idx_t
        ws.row_dimensions[rt].height = 36
        ws.cell(rt, 1, rep)
        ws.cell(rt, 2, diam)
        for j, val in enumerate(dims_tup):
            if val is not None:
                ws.cell(rt, 4 + j, val)
        ws.cell(rt, 9, int(esp_str))
        ws.cell(rt, 10, nb)
        if shape == "u_up":
            ws.cell(rt, 11, f"=ROUND((D{rt}+2*E{rt})/100,2)")
        elif shape == "L":
            ws.cell(rt, 11, f"=ROUND((E{rt}+F{rt})/100,2)")
        else:
            ws.cell(rt, 11, f"=ROUND(D{rt}/100,2)")
        d_col = 12 + DIAMS_MM.index(diam)
        ws.cell(rt, d_col, f"=ROUND(J{rt}*K{rt},2)")
        ws.cell(rt, 19, desig)
        ws.cell(rt, 20, f"=ROUND({get_column_letter(d_col)}{rt}*{POIDS_LIN_KG_M[diam]},2)")
        for c in range(1, 21):
            cell = ws.cell(rt, c)
            cell.font = font_val
            cell.border = border_cell
            cell.alignment = Alignment(horizontal="left" if c == 19 else "center", vertical="center")
        xl_img = XLImage(_render_schema_png(shape))
        xl_img.width = 115
        xl_img.height = 34
        ws.add_image(xl_img, f"C{rt}")

    # Largeurs de colonnes propres
    widths = {
        1: 9, 2: 11, 3: 18, 4: 8, 5: 8, 6: 8, 7: 8, 8: 8,
        9: 12, 10: 10, 11: 13, 12: 10, 13: 10, 14: 10, 15: 10,
        16: 10, 17: 10, 18: 10, 19: 38, 20: 12,
    }
    for c_idx, w_val in widths.items():
        ws.column_dimensions[get_column_letter(c_idx)].width = w_val

    out = Path(output_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    wb.save(out)
    return str(out)


def build_bq_params(app_params: dict, parsed_metrics: Optional[dict] = None) -> dict:
    """Transforme les paramètres GUI vers le dict attendu par export_bq_excel."""
    metrics = parsed_metrics or {}
    epaisseurs_cadre = app_params.get("epaisseurs_cadre", None)
    if isinstance(epaisseurs_cadre, (list, tuple)) and len(epaisseurs_cadre) > 0:
        epaisseur = _safe_float(epaisseurs_cadre[0], 0.20)
    else:
        epaisseur = _safe_float(app_params.get("epaisseur", 0.20), 0.20)

    longueur_ouvrage = _safe_float(
        metrics.get("Longueur de l'ouvrage (m)")
        or app_params.get("longueur_ouvrage")
        or app_params.get("plate_forme")
        or 10.0
    )

    return {
        "nom_fichier": app_params.get("nom_fichier", "DALOT01"),
        "ouverture": _safe_float(app_params.get("ouverture", 2.0)),
        "gabarit": _safe_float(app_params.get("gabarit", 2.0)),
        "epaisseur": epaisseur,
        "longueur_ouvrage": longueur_ouvrage,
        "hauteur_parafouille": _safe_float(app_params.get("hauteur_parafouille", 1.0)),
        "angle_biais": _safe_float(app_params.get("angle_biais", 90.0)),
    }
