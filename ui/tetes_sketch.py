"""Schéma paramétrique visuel des Têtes Amont & Aval (Vue en plan + Coupe longitudinale + Coupe mur en aile)."""

from __future__ import annotations

import math
import tkinter as tk
from typing import Optional

from core.bael91_engine import Bael91Params
from core.tetes_engine import TetesParams, TetesResult


class TetesSketchCanvas(tk.Canvas):
    """Dessine en temps réel les paramètres géométriques des têtes amont/aval avec cotations."""

    def __init__(self, master: tk.Widget, **kwargs):
        kwargs.setdefault("bg", "#FFFFFF")
        kwargs.setdefault("highlightthickness", 0)
        super().__init__(master, **kwargs)
        self._pd: Optional[Bael91Params] = None
        self._pt: Optional[TetesParams] = None
        self._tres: Optional[TetesResult] = None
        self.bind("<Configure>", lambda _e: self.redraw())

    def update_sketch(
        self,
        pd: Bael91Params,
        pt: TetesParams,
        tres: Optional[TetesResult] = None,
    ) -> None:
        self._pd = pd
        self._pt = pt
        self._tres = tres
        self.redraw()

    def _dim_h(self, x1: float, x2: float, y: float, text: str, color: str = "#1D4ED8") -> None:
        if abs(x2 - x1) < 2:
            return
        self.create_line(x1, y, x2, y, fill=color, width=1.2, arrow="both", arrowshape=(6, 7, 2.5))
        self.create_line(x1, y - 4, x1, y + 4, fill=color, width=1.0)
        self.create_line(x2, y - 4, x2, y + 4, fill=color, width=1.0)
        self.create_text((x1 + x2) / 2, y - 8, text=text, fill=color, font=("Segoe UI", 8, "bold"))

    def _dim_v(self, x: float, y1: float, y2: float, text: str, color: str = "#1D4ED8", side: str = "right") -> None:
        if abs(y2 - y1) < 2:
            return
        self.create_line(x, y1, x, y2, fill=color, width=1.2, arrow="both", arrowshape=(6, 7, 2.5))
        self.create_line(x - 4, y1, x + 4, y1, fill=color, width=1.0)
        self.create_line(x - 4, y2, x + 4, y2, fill=color, width=1.0)
        dx = 6 if side == "right" else -6
        anc = "w" if side == "right" else "e"
        self.create_text(x + dx, (y1 + y2) / 2, text=text, fill=color, font=("Segoe UI", 8, "bold"), anchor=anc)

    def redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 640)
        h = max(self.winfo_height(), 250)
        if not self._pd or not self._pt:
            self.create_text(w / 2, h / 2, text="Schéma des têtes en attente...", fill="#64748B", font=("Segoe UI", 10))
            return

        pd = self._pd
        pt = self._pt
        n_alv = pd.nb_alveoles
        w_tot = n_alv * pd.ouverture + 2.0 * pd.ep_piedroit_ext + max(0, n_alv - 1) * pd.ep_piedroit_int
        h_tot_dalot = pd.ep_radier + pd.hauteur + pd.ep_tablier
        h_max = self._tres.h_mur_max if self._tres else (h_tot_dalot + pd.hauteur_remblai)
        l_aile = self._tres.longueur_aile if self._tres else max(1.20, (h_max - pt.hauteur_bout_m) * pt.pente_talus)

        # Split canvas into 3 zones:
        # Zone 1 (0..38%): VUE EN PLAN
        # Zone 2 (38%..74%): COUPE LONGITUDINALE (Mur en aile + Front + Parafouille)
        # Zone 3 (74%..100%): COUPE TYPE SUR MUR EN AILE (Semelle + Patin + Voile)
        z1_x0, z1_x1 = 10, w * 0.37
        z2_x0, z2_x1 = w * 0.38, w * 0.73
        z3_x0, z3_x1 = w * 0.74, w - 10

        self.create_line(z2_x0 - 4, 8, z2_x0 - 4, h - 8, fill="#E2E8F0", dash=(4, 3))
        self.create_line(z3_x0 - 4, 8, z3_x0 - 4, h - 8, fill="#E2E8F0", dash=(4, 3))

        # ==================================================================
        # ZONE 1 : VUE EN PLAN (Tête évasée)
        # ==================================================================
        self.create_text((z1_x0 + z1_x1) / 2, 14, text="VUE EN PLAN — TÊTE ÉVASÉE", fill="#1E3A5F", font=("Segoe UI", 8, "bold"))

        alpha = math.radians(max(5.0, min(60.0, pt.angle_evasement_deg)))
        dx_aile = l_aile * math.sin(alpha)
        dz_aile = l_aile * math.cos(alpha)

        plan_w_m = w_tot + 2.0 * dx_aile + 1.2
        plan_l_m = dz_aile + 1.8
        sc1 = min((z1_x1 - z1_x0 - 36) / max(plan_w_m, 1.0), (h - 68) / max(plan_l_m, 1.0))

        cx1 = (z1_x0 + z1_x1) / 2
        y_front = h - 36 - dz_aile * sc1  # Y coordinate of front face of culvert

        def p1(xm: float, zm: float):
            # zm > 0 goes towards culvert body (up), zm < 0 goes outward (down)
            return cx1 + xm * sc1, y_front - zm * sc1

        # Culvert body stub (upwards)
        x_b0, y_b0 = p1(-w_tot / 2, 1.1)
        x_b1, y_b1 = p1(w_tot / 2, 0.0)
        self.create_rectangle(x_b0, y_b0, x_b1, y_b1, fill="#CBD5E1", outline="#334155", width=1.5)
        self.create_text(cx1, (y_b0 + y_b1) / 2, text=f"Dalot ({w_tot:.2f}m)", fill="#1E293B", font=("Segoe UI", 7, "bold"))

        # Parafouille (under front edge)
        xp0, yp0 = p1(-w_tot / 2, 0.0)
        xp1, yp1 = p1(w_tot / 2, -pt.ep_parafouille)
        self.create_rectangle(xp0, yp0, xp1, yp1, fill="#94A3B8", outline="#0F172A", width=1.2)
        self.create_text(cx1, yp1 + 9, text=f"Parafouille ep={pt.ep_parafouille:.2f}m", fill="#334155", font=("Segoe UI", 7))

        # Front wall (dashed on top of roof)
        xf0, yf0 = p1(-w_tot / 2, pt.ep_mur_front)
        xf1, yf1 = p1(w_tot / 2, 0.0)
        self.create_rectangle(xf0, yf0, xf1, yf1, fill="#64748B", outline="#0F172A", width=1.2)

        # Wingwalls (left and right)
        for sign in (-1.0, 1.0):
            x_in = sign * (w_tot / 2.0)
            # Wingwall centerline from (x_in, 0) to (x_in + sign*dx_aile, -dz_aile)
            ux = sign * math.sin(alpha)
            uz = -math.cos(alpha)
            nx = -uz * sign  # outward normal x
            nz = ux * sign   # outward normal z
            # Simple robust normal perpendicular to (ux, uz): (-uz, ux) * sign
            # Let's compute perp pointing away from center
            px, pz = sign * math.cos(alpha), math.sin(alpha)
            t2 = pt.ep_mur_aile / 2.0

            # Footing outline (dashed)
            s_out = pt.larg_patin + t2
            s_in = max(0.2, pt.larg_semelle - pt.larg_patin - t2)
            sf_pts = [
                p1(x_in - px * s_out, -pz * s_out),
                p1(x_in + ux * l_aile - px * s_out, uz * l_aile - pz * s_out),
                p1(x_in + ux * l_aile + px * s_in, uz * l_aile + pz * s_in),
                p1(x_in + px * s_in, pz * s_in),
            ]
            self.create_polygon([c for pt_xy in sf_pts for c in pt_xy], fill="#E2E8F0", outline="#64748B", dash=(3, 2), width=1.0)

            # Wall polygon
            w_pts = [
                p1(x_in - px * t2, -pz * t2),
                p1(x_in + ux * l_aile - px * t2, uz * l_aile - pz * t2),
                p1(x_in + ux * l_aile + px * t2, uz * l_aile + pz * t2),
                p1(x_in + px * t2, pz * t2),
            ]
            self.create_polygon([c for pt_xy in w_pts for c in pt_xy], fill="#475569", outline="#0F172A", width=1.5)

        # Angle alpha annotation on right wingwall
        ax0, ay0 = p1(w_tot / 2.0, 0.0)
        ax_ref, ay_ref = p1(w_tot / 2.0, -min(l_aile * 0.75, 1.5))
        self.create_line(ax0, ay0, ax_ref, ay_ref, fill="#DC2626", dash=(3, 2), width=1.2)
        self.create_text(ax_ref + 14, (ay0 + ay_ref) / 2, text=f"α={pt.angle_evasement_deg:.0f}°", fill="#DC2626", font=("Segoe UI", 8, "bold"))
        self.create_text(cx1, h - 12, text=f"L_aile = {l_aile:.2f} m  |  ep_aile = {pt.ep_mur_aile:.2f} m", fill="#1D4ED8", font=("Segoe UI", 8, "bold"))

        # ==================================================================
        # ZONE 2 : COUPE LONGITUDINALE (Talus + Mur en aile + Parafouille)
        # ==================================================================
        self.create_text((z2_x0 + z2_x1) / 2, 14, text="COUPE LONGITUDINALE (TÊTE)", fill="#1E3A5F", font=("Segoe UI", 8, "bold"))

        tot_h2 = h_max + pt.rehausse_front + pt.prof_parafouille + 0.5
        tot_l2 = l_aile + 1.8
        sc2 = min((z2_x1 - z2_x0 - 44) / max(tot_l2, 1.0), (h - 56) / max(tot_h2, 1.0))

        ox2 = z2_x0 + 26 + 1.1 * sc2  # X of front face of culvert
        oy2 = h - 30 - pt.prof_parafouille * sc2  # Y of bottom of radier (ground datum)

        def p2(zm: float, ym: float):
            # zm < 0 goes left (towards culvert body), zm > 0 goes right (outward wingwall)
            return ox2 + zm * sc2, oy2 - ym * sc2

        # Culvert body stub (left)
        xb0, yb0 = p2(-1.1, h_tot_dalot)
        xb1, yb1 = p2(0.0, 0.0)
        self.create_rectangle(xb0, yb0, xb1, yb1, fill="#E2E8F0", outline="#475569", width=1.3)
        # Opening inside culvert
        xo0, yo0 = p2(-1.1, pd.ep_radier + pd.hauteur)
        xo1, yo1 = p2(0.0, pd.ep_radier)
        self.create_rectangle(xo0, yo0, xo1, yo1, fill="#FFFFFF", outline="#64748B", width=1.0)

        # Remblai + pente talus
        xr0, yr0 = p2(-1.1, h_max)
        xr1, yr1 = p2(0.0, h_max)
        xr2, yr2 = p2(l_aile, pt.hauteur_bout_m)
        xr3, yr3 = p2(l_aile, 0.0)
        self.create_polygon(xr0, yr0, xr1, yr1, xr2, yr2, xr3, yr3, xr0, yr3, fill="#FEF3C7", outline="#D97706", width=1.0)
        self.create_text((xr1 + xr2) / 2 + 12, (yr1 + yr2) / 2 - 10, text=f"Talus {pt.pente_talus:.2f}:1", fill="#B45309", font=("Segoe UI", 7, "bold"))

        # Parafouille
        xp0, yp0 = p2(-pt.ep_parafouille, 0.0)
        xp1, yp1 = p2(0.0, -pt.prof_parafouille)
        self.create_rectangle(xp0, yp0, xp1, yp1, fill="#64748B", outline="#0F172A", width=1.5)
        self._dim_v(xp1 + 6, yp0, yp1, f"prof={pt.prof_parafouille:.2f}m", "#0F766E")

        # Mur de front (above tablier)
        xm0, ym0 = p2(-pt.ep_mur_front, h_max + pt.rehausse_front)
        xm1, ym1 = p2(0.0, h_tot_dalot)
        self.create_rectangle(xm0, ym0, xm1, ym1, fill="#475569", outline="#0F172A", width=1.5)
        self._dim_v(xm0 - 4, ym0, p2(0, h_max)[1], f"rehausse={pt.rehausse_front:.2f}m", "#DC2626", side="left")

        # Mur en aile trapezoidal elevation (right)
        ma_pts = [
            p2(0.0, 0.0),
            p2(0.0, h_max),
            p2(l_aile, pt.hauteur_bout_m),
            p2(l_aile, 0.0),
        ]
        self.create_polygon([c for pt_xy in ma_pts for c in pt_xy], fill="#94A3B8", outline="#0F172A", width=1.5)
        # Semelle under mur en aile
        xs0, ys0 = p2(0.0, pt.ep_semelle)
        xs1, ys1 = p2(l_aile, 0.0)
        self.create_rectangle(xs0, ys0, xs1, ys1, fill="#64748B", outline="#0F172A", width=1.2)

        # H_bout dimension at right tip
        xt, yt_top = p2(l_aile, pt.hauteur_bout_m)
        _, yt_bot = p2(l_aile, 0.0)
        self._dim_v(xt + 6, yt_top, yt_bot, f"h_bout={pt.hauteur_bout_m:.2f}m", "#1D4ED8")

        # ==================================================================
        # ZONE 3 : COUPE TYPE SUR MUR EN AILE (Semelle + Patin + Voile)
        # ==================================================================
        self.create_text((z3_x0 + z3_x1) / 2, 14, text="COUPE MUR EN AILE (L)", fill="#1E3A5F", font=("Segoe UI", 8, "bold"))

        b_sem = max(pt.larg_semelle, pt.larg_patin + pt.ep_mur_aile + 0.25)
        l_talon = max(0.15, b_sem - pt.larg_patin - pt.ep_mur_aile)
        sc3 = min((z3_x1 - z3_x0 - 42) / max(b_sem, 1.0), (h - 70) / max(h_max, 1.0))

        ox3 = z3_x0 + 20
        oy3 = h - 38

        def p3(xm: float, ym: float):
            return ox3 + xm * sc3, oy3 - ym * sc3

        # Soil fill behind wall (talon side)
        x_soil0, y_soil0 = p3(pt.larg_patin + pt.ep_mur_aile, h_max)
        x_soil1, y_soil1 = p3(b_sem, pt.ep_semelle)
        self.create_rectangle(x_soil0, y_soil0, x_soil1, y_soil1, fill="#FEF3C7", outline="#D97706", dash=(2, 2))

        # L-shaped retaining wall
        wall_pts = [
            p3(0.0, 0.0),
            p3(b_sem, 0.0),
            p3(b_sem, pt.ep_semelle),
            p3(pt.larg_patin + pt.ep_mur_aile, pt.ep_semelle),
            p3(pt.larg_patin + pt.ep_mur_aile, h_max),
            p3(pt.larg_patin, h_max),
            p3(pt.larg_patin, pt.ep_semelle),
            p3(0.0, pt.ep_semelle),
        ]
        self.create_polygon([c for pt_xy in wall_pts for c in pt_xy], fill="#64748B", outline="#0F172A", width=1.6)

        # Dimensions on Zone 3
        self._dim_h(p3(0, 0)[0], p3(b_sem, 0)[0], oy3 + 16, f"larg_sem={b_sem:.2f}m", "#1D4ED8")
        self._dim_h(p3(0, 0)[0], p3(pt.larg_patin, 0)[0], oy3 - pt.ep_semelle * sc3 - 10, f"patin={pt.larg_patin:.2f}m", "#0F766E")
        self._dim_v(p3(b_sem, 0)[0] + 6, p3(b_sem, pt.ep_semelle)[1], oy3, f"ep_sem={pt.ep_semelle:.2f}m", "#1D4ED8")
        self.create_text((z3_x0 + z3_x1) / 2, p3(0, h_max)[1] - 10, text=f"ep_voile={pt.ep_mur_aile:.2f}m  (talon={l_talon:.2f}m)", fill="#334155", font=("Segoe UI", 7, "bold"))
