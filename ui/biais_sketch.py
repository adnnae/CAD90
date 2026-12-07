"""Schéma paramétrique 2D en plan d'un Dalot Biais (angle α / écart φ, biseaux, angles obtus)."""

from __future__ import annotations

import math
import tkinter as tk
from typing import Optional

from core.bael91_engine import Bael91Result


class BiaisPlanCanvas(tk.Canvas):
    """Dessine la vue en plan paramétrique du dalot biais sous la chaussée."""

    def __init__(self, master: tk.Misc, **kwargs) -> None:
        super().__init__(master, bg="#FFFFFF", highlightthickness=0, **kwargs)
        self._last_res: Optional[Bael91Result] = None
        self.bind("<Configure>", lambda _e: self._redraw())

    def update_sketch(self, res: Optional[Bael91Result]) -> None:
        self._last_res = res
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        w = max(self.winfo_width(), 320)
        h = max(self.winfo_height(), 220)
        res = self._last_res
        if res is None:
            return

        p = res.params
        alpha = max(30.0, min(90.0, res.angle_biais_deg if p.est_biais else 90.0))
        phi = 90.0 - alpha
        rad_phi = math.radians(phi)

        n_alv = p.nb_alveoles
        larg_tot = n_alv * p.ouverture + 2.0 * p.ep_piedroit_ext + max(0, n_alv - 1) * p.ep_piedroit_int
        l_route = max(p.largeur_plateforme, 4.0)

        # Emprise totale monde (m)
        half_y = l_route * 0.5 + 2.2
        half_x = (larg_tot / math.sin(math.radians(alpha))) * 0.5 + half_y * math.tan(rad_phi) + 2.5
        scale = min((w - 40) / (2.0 * half_x), (h - 40) / (2.0 * half_y))
        cx, cy = w * 0.5, h * 0.5

        def to_px(wx: float, wy: float) -> tuple[float, float]:
            return cx + wx * scale, cy - wy * scale

        # 1. Chaussée (bande horizontale y = -l_route/2 .. +l_route/2)
        rx0, ry0 = to_px(-half_x + 0.5, l_route * 0.5)
        rx1, ry1 = to_px(half_x - 0.5, -l_route * 0.5)
        self.create_rectangle(rx0, ry0, rx1, ry1, fill="#F1F5F9", outline="#94A3B8", width=1.5)
        ax0, ay0 = to_px(-half_x + 0.5, 0.0)
        ax1, ay1 = to_px(half_x - 0.5, 0.0)
        self.create_line(ax0, ay0, ax1, ay1, fill="#64748B", dash=(6, 4), width=1.2)
        self.create_text(rx0 + 48, ay0 - 10, text="AXE ROUTE", fill="#475569", font=("Segoe UI", 8, "bold"))

        # 2. Dalot biais : à une ordonnée y, le centre du dalot est à x_c(y) = y * tan(phi)
        # Demi-largeur horizontale (parallèle à la route) = (larg_tot / 2) / sin(alpha)
        sin_a = math.sin(math.radians(alpha))
        half_b_h = (larg_tot * 0.5) / sin_a
        y_top = l_route * 0.5 + 0.8
        y_bot = -y_top

        # Contour extérieur du dalot (parallélogramme coupé en biseau parallèlement à la route)
        pts_ext = [
            to_px(y_top * math.tan(rad_phi) - half_b_h, y_top),
            to_px(y_top * math.tan(rad_phi) + half_b_h, y_top),
            to_px(y_bot * math.tan(rad_phi) + half_b_h, y_bot),
            to_px(y_bot * math.tan(rad_phi) - half_b_h, y_bot),
        ]
        flat_ext = [c for pt in pts_ext for c in pt]
        self.create_polygon(flat_ext, fill="#DBEAFE", outline="#1E3A5F", width=2.0)

        # Alvéoles intérieures
        cur_off = -larg_tot * 0.5 + p.ep_piedroit_ext
        for i in range(n_alv):
            x_l = cur_off / sin_a
            x_r = (cur_off + p.ouverture) / sin_a
            pts_cell = [
                to_px(y_top * math.tan(rad_phi) + x_l, y_top),
                to_px(y_top * math.tan(rad_phi) + x_r, y_top),
                to_px(y_bot * math.tan(rad_phi) + x_r, y_bot),
                to_px(y_bot * math.tan(rad_phi) + x_l, y_bot),
            ]
            self.create_polygon([c for pt in pts_cell for c in pt], fill="#FFFFFF", outline="#2563EB", width=1.2)
            cur_off += p.ouverture + p.ep_piedroit_int

        # Axe du dalot
        d0 = to_px(y_bot * math.tan(rad_phi), y_bot - 0.5)
        d1 = to_px(y_top * math.tan(rad_phi), y_top + 0.5)
        self.create_line(d0[0], d0[1], d1[0], d1[1], fill="#0D9488", dash=(5, 3), width=1.6)
        self.create_text(d1[0] + 10, d1[1] + 6, text="AXE DALOT", fill="#0F766E", font=("Segoe UI", 8, "bold"), anchor="w")

        # Mise en évidence des angles obtus (coin haut-gauche & coin bas-droit si phi > 0)
        if phi > 1.0:
            for pt in (pts_ext[0], pts_ext[2]):
                self.create_oval(pt[0] - 6, pt[1] - 6, pt[0] + 6, pt[1] + 6, outline="#DC2626", width=2.0)
            self.create_text(
                pts_ext[0][0] - 10, pts_ext[0][1] - 10,
                text="Angle obtus (Renfort)", fill="#DC2626", font=("Segoe UI", 8, "bold"), anchor="e"
            )

        # Cartouche d'informations biais
        info = (
            f"α (route) = {alpha:.1f}°   |   φ (normale) = {phi:.1f}°   |   "
            f"B_biais = {res.ouverture_biaise:.2f} m   |   L_biais = {res.longueur_biaise:.2f} m"
        )
        self.create_text(w * 0.5, h - 12, text=info, fill="#0F172A", font=("Segoe UI", 9, "bold"))
