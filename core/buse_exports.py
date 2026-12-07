"""Exports Plan Ferraillage (.DXF) & Avant-Métré (.XLSX) pour Buses Circulaires (Simple, Double, Triple)."""

from __future__ import annotations

from datetime import datetime
import io
import math
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from openpyxl import Workbook
from openpyxl.drawing.image import Image as XLImage
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from PIL import Image, ImageDraw, ImageFont

from core.avant_metre import DIAMS_MM, POIDS_LIN_KG_M, _render_schema_png
from core.buse_models import BuseResult
from core.dxf_export import _DxfWriter


def _render_circle_schema_png() -> io.BytesIO:
    """Croquis d'une armature circulaire (cerce) avec diamètre moyen a."""
    w, h = 150, 44
    img = Image.new("RGB", (w, h), "white")
    dr = ImageDraw.Draw(img)
    font = ImageFont.load_default()
    blk = (15, 23, 42)
    dr.ellipse([(56, 4), (94, 40)], outline=blk, width=2)
    dr.text((71, 16), "Ø", fill=blk, font=font)
    dr.text((100, 16), "a", fill=blk, font=font)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    buf.seek(0)
    return buf


def export_buse_dxf(res: BuseResult, out_path: Path) -> Path:
    """Génère le plan d'exécution Béton Armé & Coffrage (.DXF en cm) pour Buse Simple/Double/Triple."""
    p = res.params
    dxf = _DxfWriter()
    dxf.add_layer("BETON", 7, "CONTINUOUS")
    dxf.add_layer("COFFRAGE_AXES", 9, "DASHED")
    dxf.add_layer("REMBLAI", 8, "CONTINUOUS")
    dxf.add_layer("ACIER_PRINC", 1, "CONTINUOUS")
    dxf.add_layer("ACIER_TRANS", 5, "CONTINUOUS")
    dxf.add_layer("COTATIONS", 3, "CONTINUOUS")
    dxf.add_layer("TEXTES", 2, "CONTINUOUS")
    dxf.add_layer("CARTOUCHE", 7, "CONTINUOUS")

    n_b = p.nb_buses
    D_cm = p.diametre_int * 100.0
    e_cm = p.epaisseur * 100.0
    R_int = D_cm * 0.5
    R_ext = R_int + e_cm
    c_cm = max(2.0, p.enrobage_cm)
    R_ac_int = R_int + c_cm
    R_ac_ext = R_ext - c_cm
    entraxe = max(D_cm + 2.0 * e_cm + 30.0, p.entraxe_buses * 100.0)
    L_cm = p.longueur_ouvrage * 100.0
    Hr_cm = p.hauteur_remblai * 100.0

    # 1. Coupe Transversale B-B (à gauche, y = 250)
    ox, oy = 180.0, 220.0
    dxf.text(ox, oy + R_ext + Hr_cm + 45.0, f"COUPE TRANSVERSALE B-B — BUSE {n_b}x Ø{p.diametre_int:.2f} m", 12.0, "TEXTES")

    # Berceau béton sous les buses
    x_left = ox - R_ext - 30.0
    x_right = ox + (n_b - 1) * entraxe + R_ext + 30.0
    dxf.rect(x_left, oy - R_ext - 20.0, x_right - x_left, 20.0 + R_ext * 0.35, "BETON")
    dxf.line(x_left - 40.0, oy + R_ext + Hr_cm, x_right + 40.0, oy + R_ext + Hr_cm, "REMBLAI")

    for i in range(n_b):
        cx = ox + i * entraxe
        dxf.circle(cx, oy, R_int, "BETON")
        dxf.circle(cx, oy, R_ext, "BETON")
        dxf.circle(cx, oy, R_ac_int, "ACIER_PRINC")
        dxf.circle(cx, oy, R_ac_ext, "ACIER_TRANS")
        # Axes
        dxf.line(cx - R_ext - 15.0, oy, cx + R_ext + 15.0, oy, "COFFRAGE_AXES")
        dxf.line(cx, oy - R_ext - 15.0, cx, oy + R_ext + 15.0, "COFFRAGE_AXES")
        # Niveau d'eau yn
        yn_cm = res.hauteur_normale * 100.0
        if yn_cm > 1.0:
            y_w = oy - R_int + min(D_cm - 2.0, yn_cm)
            dy_w = y_w - oy
            dx_w = math.sqrt(max(0.0, R_int ** 2 - dy_w ** 2))
            dxf.line(cx - dx_w, y_w, cx + dx_w, y_w, "COTATIONS")
            dxf.text(cx - 25.0, y_w + 5.0, f"yn={res.hauteur_normale:.2f}m", 6.5, "COTATIONS")

    # 2. Coupe Longitudinale A-A (à droite)
    lx = x_right + 120.0
    ly = oy - R_ext
    dxf.text(lx, oy + R_ext + Hr_cm + 45.0, f"COUPE LONGITUDINALE A-A (L = {p.longueur_ouvrage:.2f} m)", 12.0, "TEXTES")
    dxf.rect(lx, ly, L_cm, 2.0 * R_ext, "BETON")
    dxf.line(lx, ly + e_cm, lx + L_cm, ly + e_cm, "BETON")
    dxf.line(lx, ly + 2.0 * R_ext - e_cm, lx + L_cm, ly + 2.0 * R_ext - e_cm, "BETON")
    # Aciers longitudinaux & cerces
    dxf.line(lx + c_cm, ly + c_cm, lx + L_cm - c_cm, ly + c_cm, "ACIER_PRINC")
    dxf.line(lx + c_cm, ly + 2.0 * R_ext - c_cm, lx + L_cm - c_cm, ly + 2.0 * R_ext - c_cm, "ACIER_PRINC")
    step_cm = max(15.0, float(res.sections[0].espacement_cm if res.sections else 15))
    x_cur = lx + c_cm
    while x_cur <= lx + L_cm - c_cm:
        dxf.line(x_cur, ly + c_cm, x_cur, ly + e_cm - c_cm, "ACIER_TRANS")
        dxf.line(x_cur, ly + 2.0 * R_ext - e_cm + c_cm, x_cur, ly + 2.0 * R_ext - c_cm, "ACIER_TRANS")
        x_cur += step_cm

    # 3. Cartouche
    cy = 30.0
    dxf.rect(50.0, cy, 560.0, 120.0, "CARTOUCHE")
    t_str = {1: "BUSE SIMPLE", 2: "BUSE DOUBLE", 3: "BUSE TRIPLE"}[n_b]
    dxf.text(65.0, cy + 95.0, f"PLAN D'EXECUTION BA — {t_str} Ø{p.diametre_int:.2f}m (SETRA / BAEL 91)", 10.5, "TEXTES")
    dxf.text(65.0, cy + 72.0, f"Hydraulique : Qp={p.debit_projet:.2f} m3/s | Qc={res.q_capable_total:.2f} m3/s | V={res.vitesse_ecoulement:.2f} m/s | tau={res.taux_remplissage:.2f}", 8.0, "CARTOUCHE")
    dxf.text(65.0, cy + 50.0, f"Serie recommandee : {res.classe_serie} | fc28={p.fc28:.0f} MPa | Fe={p.fe:.0f} MPa | {p.fissuration}", 8.0, "CARTOUCHE")
    if res.sections:
        dxf.text(65.0, cy + 28.0, f"Armatures principales : {res.sections[1].choix_texte} | Repartition : {res.sections[-1].choix_texte}", 8.0, "TEXTES")
    dxf.text(65.0, cy + 10.0, f"Genere par CAD90Pro le {datetime.now().strftime('%d/%m/%Y')} | Echelle planche : cm", 7.5, "CARTOUCHE")

    out_path.write_text(dxf.build(), encoding="ascii", errors="replace")
    return out_path


def export_buse_avant_metre_xlsx(res: BuseResult, out_path: Path) -> Path:
    """Exporte l'Avant-Métré complet (Aciers avec schémas + Béton/Berceau/Coffrage) en .xlsx."""
    p = res.params
    n_b = p.nb_buses
    D = p.diametre_int
    e = p.epaisseur
    L_b = p.longueur_ouvrage
    c_m = max(0.02, p.enrobage_cm / 100.0)

    def _sec(idx: int, def_d: int, def_e: int) -> Tuple[int, int]:
        if idx < len(res.sections):
            s = res.sections[idx]
            d = s.diam_mm if s.diam_mm in DIAMS_MM else min(DIAMS_MM, key=lambda x: abs(x - s.diam_mm))
            return d, max(8, s.espacement_cm)
        return def_d, def_e

    d_int, e_int = _sec(0, 10, 15)
    d_ext, e_ext = _sec(1, 12, 15)
    d_rep, e_rep = _sec(3, 8, 20)

    def n_bars(esp_cm: int, span_m: float = L_b) -> int:
        return max(2, int(math.floor((span_m - 2.0 * c_m) / (esp_cm / 100.0))) + 1)

    d_c_int_cm = round((D + 2.0 * c_m) * 100.0, 1)
    d_c_ext_cm = round((D + 2.0 * e - 2.0 * c_m) * 100.0, 1)
    l_long_cm = round((L_b - 2.0 * c_m) * 100.0, 1)
    n_cerce_int = n_b * n_bars(e_int)
    n_cerce_ext = n_b * n_bars(e_ext)
    n_fil_int = n_b * max(6, int(round((math.pi * (D + 2.0 * c_m)) / (e_rep / 100.0))))
    n_fil_ext = n_b * max(6, int(round((math.pi * (D + 2.0 * e - 2.0 * c_m)) / (e_rep / 100.0))))

    # Berceau béton sous buses
    entraxe = max(D + 2.0 * e + 0.30, p.entraxe_buses)
    W_berc = (n_b - 1) * entraxe + D + 2.0 * e + 0.60 if n_b > 1 else D + 2.0 * e + 0.60
    w_berc_cm = round((W_berc - 2.0 * c_m) * 100.0, 1)

    rows_data = [
        ("1", d_int, "circle", (d_c_int_cm, None, None, None, None), str(e_int), n_cerce_int, "Cerces intérieures (clé & radier)"),
        ("2", d_ext, "circle", (d_c_ext_cm, None, None, None, None), str(e_ext), n_cerce_ext, "Cerces extérieures (reins & flancs)"),
        ("3", d_rep, "line", (l_long_cm, None, None, None, None), str(e_rep), n_fil_int + n_fil_ext, "Aciers longitudinaux de répartition (2 nappes)"),
        ("4", 8, "cadre", (round(max(8.0, (e - 2 * c_m) * 100.0), 1), 15.0, 6.0, None, None), "4/m²", max(6, int(round(4.0 * math.pi * D * L_b * n_b))), "Épingles de liaison entre nappes"),
        ("5", 10, "u_up", (w_berc_cm, 20.0, None, None, None), "20", n_bars(20), "Aciers transversaux berceau béton"),
        ("6", 10, "line", (l_long_cm, None, None, None, None), "20", max(4, int(round(W_berc / 0.20))), "Aciers longitudinaux berceau béton"),
    ]

    wb = Workbook()
    ws = wb.active
    ws.title = "Avant-Metre Buse"

    thin = Side(style="thin", color="334155")
    border_cell = Border(left=thin, right=thin, top=thin, bottom=thin)
    hdr_fill = PatternFill("solid", fgColor="1E3A8A")
    sub_fill = PatternFill("solid", fgColor="E2E8F0")
    tot_fill = PatternFill("solid", fgColor="DBEAFE")
    font_sub = Font(name="Calibri", size=9, bold=True, color="0F172A")
    font_val = Font(name="Calibri", size=10, color="0F172A")
    font_tot = Font(name="Calibri", size=10, bold=True, color="0F172A")
    align_c = Alignment(horizontal="center", vertical="center", wrap_text=True)

    ws.merge_cells("A1:T1")
    ws["A1"] = (
        f"AVANT-MÉTRÉ & NOMENCLATURE DES ACIERS (SETRA / BAEL 91) — BUSE {n_b} × Ø{D:.2f} m "
        f"| Longueur = {L_b:.2f} m | Série {res.classe_serie}"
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

        if shape == "circle":
            ws.cell(r, 11, f"=ROUND((PI()*D{r}+30)/100,2)")
        elif shape == "u_up":
            ws.cell(r, 11, f"=ROUND((D{r}+2*E{r})/100,2)")
        elif shape == "cadre":
            ws.cell(r, 11, f"=ROUND((2*D{r}+2*E{r}+2*F{r})/100,2)")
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

        png_buf = _render_circle_schema_png() if shape == "circle" else _render_schema_png(shape)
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

    # Béton & Berceau
    r_bet = r_tot + 2
    ws.merge_cells(start_row=r_bet, start_column=1, end_row=r_bet, end_column=10)
    ws.cell(r_bet, 1, f"AVANT-MÉTRÉ BÉTON & LIT DE POSE — BUSE {n_b} × Ø{D:.2f} m (L = {L_b:.2f} m)")
    ws.cell(r_bet, 1).font = Font(name="Calibri", size=11, bold=True, color="FFFFFF")
    ws.cell(r_bet, 1).fill = hdr_fill
    ws.cell(r_bet, 1).alignment = align_c
    ws.row_dimensions[r_bet].height = 24

    v_buse = round(n_b * (math.pi * ((D + 2.0 * e) ** 2 - D ** 2) / 4.0) * L_b, 2)
    v_berceau = round(W_berc * (0.20 + 0.15 * D) * L_b, 2)
    v_lit = round(W_berc * 0.15 * L_b, 2)
    for idx_b, (des, uni, qte, obs) in enumerate([
        ("Lit de pose sable / gravier (ép. 15 cm)", "m³", v_lit, "Sous berceau"),
        ("Béton de berceau (calage à 90°)", "m³", v_berceau, "Béton dosé à 250-300 kg/m³"),
        (f"Béton armé buses ({n_b}× Ø{D:.2f}m, ép. {e:.2f}m)", "m³", v_buse, f"Série {res.classe_serie}"),
        (f"Linéaire total de buses fournies", "ml", round(n_b * L_b, 2), f"{n_b} files × {L_b:.2f} m"),
    ]):
        rb = r_bet + 1 + idx_b
        ws.row_dimensions[rb].height = 20
        ws.merge_cells(start_row=rb, start_column=1, end_row=rb, end_column=5)
        ws.cell(rb, 1, des)
        ws.cell(rb, 6, uni)
        ws.cell(rb, 7, qte)
        ws.merge_cells(start_row=rb, start_column=8, end_row=rb, end_column=10)
        ws.cell(rb, 8, obs)
        for c in range(1, 11):
            ws.cell(rb, c).border = border_cell
            ws.cell(rb, c).font = font_val

    widths = {1: 9, 2: 11, 3: 18, 4: 8, 5: 8, 6: 8, 7: 8, 8: 8, 9: 12, 10: 10, 11: 13,
              12: 10, 13: 10, 14: 10, 15: 10, 16: 10, 17: 10, 18: 10, 19: 38, 20: 12}
    for c_idx, w_val in widths.items():
        ws.column_dimensions[get_column_letter(c_idx)].width = w_val

    wb.save(out_path)
    return out_path
