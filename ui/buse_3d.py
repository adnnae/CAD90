"""Visionneuse 3D interactive (rotation/zoom souris) pour Buses Circulaires (Simple, Double, Triple) + Acier."""

from __future__ import annotations

import math
import tkinter as tk
from typing import List, Tuple

from core.buse_models import BuseResult


class Buse3DViewerWindow(tk.Toplevel):
    """Fenêtre 3D temps réel : buses béton, berceau, cerces circulaires et filants."""

    def __init__(self, master: tk.Misc, res: BuseResult) -> None:
        super().__init__(master)
        self.res = res
        p = res.params
        self.title(f"CAD90Pro — Vue 3D Buse {p.nb_buses}× Ø{p.diametre_int:.2f} m (Béton & Ferraillage)")
        self.geometry("1040x700")
        self.configure(bg="#0F172A")

        self._yaw = math.radians(35.0)
        self._pitch = math.radians(24.0)
        self._zoom = 1.0
        self._drag_last = None
        self._show_beton = tk.BooleanVar(value=True)
        self._show_acier = tk.BooleanVar(value=True)

        bar = tk.Frame(self, bg="#1E293B", pady=6, padx=12)
        bar.pack(fill="x")
        tk.Label(
            bar, text="🧊 VUE 3D INTERACTIVE — BUSE & FERRAILLAGE",
            bg="#1E293B", fg="#FFFFFF", font=("Segoe UI", 10, "bold"),
        ).pack(side="left")
        tk.Checkbutton(
            bar, text="Béton & Berceau", variable=self._show_beton, command=self._redraw,
            bg="#1E293B", fg="#E2E8F0", selectcolor="#0F172A", activebackground="#1E293B",
        ).pack(side="left", padx=14)
        tk.Checkbutton(
            bar, text="Aciers (Cerces + Filants)", variable=self._show_acier, command=self._redraw,
            bg="#1E293B", fg="#FCA5A5", selectcolor="#0F172A", activebackground="#1E293B",
        ).pack(side="left", padx=6)
        tk.Label(
            bar, text="Clic gauche glisser = Rotation | Molette = Zoom",
            bg="#1E293B", fg="#94A3B8", font=("Segoe UI", 8),
        ).pack(side="right")

        self.canvas = tk.Canvas(self, bg="#0B1120", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<ButtonPress-1>", self._on_press)
        self.canvas.bind("<B1-Motion>", self._on_drag)
        self.canvas.bind("<MouseWheel>", self._on_wheel)
        self.canvas.bind("<Configure>", lambda _e: self._redraw())
        self._redraw()

    def _on_press(self, e) -> None:
        self._drag_last = (e.x, e.y)

    def _on_drag(self, e) -> None:
        if self._drag_last:
            dx = e.x - self._drag_last[0]
            dy = e.y - self._drag_last[1]
            self._yaw += dx * 0.01
            self._pitch = max(-1.2, min(1.2, self._pitch + dy * 0.01))
            self._drag_last = (e.x, e.y)
            self._redraw()

    def _on_wheel(self, e) -> None:
        self._zoom = max(0.3, min(3.5, self._zoom * (1.12 if e.delta > 0 else 0.89)))
        self._redraw()

    def _proj(self, x: float, y: float, z: float, cx: float, cy: float, sc: float) -> Tuple[float, float]:
        # Rotation Y (yaw) puis X (pitch)
        x1 = x * math.cos(self._yaw) + z * math.sin(self._yaw)
        z1 = -x * math.sin(self._yaw) + z * math.cos(self._yaw)
        y2 = y * math.cos(self._pitch) - z1 * math.sin(self._pitch)
        return cx + x1 * sc, cy - y2 * sc

    def _redraw(self) -> None:
        self.canvas.delete("all")
        w = max(self.canvas.winfo_width(), 600)
        h = max(self.canvas.winfo_height(), 400)
        p = self.res.params
        n_b = p.nb_buses
        R_ext = p.diametre_int * 0.5 + p.epaisseur
        R_ac = p.diametre_int * 0.5 + p.epaisseur * 0.5
        entraxe = max(2.0 * R_ext + 0.30, p.entraxe_buses)
        L = min(p.longueur_ouvrage, 8.0)  # longueur visuelle centrée
        x_off_0 = -0.5 * (n_b - 1) * entraxe

        span = max(L, (n_b - 1) * entraxe + 2.0 * R_ext + 1.0)
        sc = (min(w, h) * 0.62 / span) * self._zoom
        cx, cy = w * 0.5, h * 0.52

        n_seg = 24
        z_vals = [-0.5 * L, 0.5 * L]

        # Berceau béton
        if self._show_beton.get():
            bx0 = x_off_0 - R_ext - 0.25
            bx1 = -x_off_0 + R_ext + 0.25
            by0, by1 = -R_ext - 0.18, -R_ext * 0.45
            corners = [
                (bx0, by0, -0.5 * L), (bx1, by0, -0.5 * L), (bx1, by1, -0.5 * L), (bx0, by1, -0.5 * L),
                (bx0, by0, 0.5 * L), (bx1, by0, 0.5 * L), (bx1, by1, 0.5 * L), (bx0, by1, 0.5 * L),
            ]
            pc = [self._proj(*pt, cx, cy, sc) for pt in corners]
            for a, b in [(0,1),(1,2),(2,3),(3,0),(4,5),(5,6),(6,7),(7,4),(0,4),(1,5),(2,6),(3,7)]:
                self.canvas.create_line(*pc[a], *pc[b], fill="#64748B", width=1.4)

        for ib in range(n_b):
            bx = x_off_0 + ib * entraxe
            if self._show_beton.get():
                rings = []
                for zv in z_vals:
                    ring = []
                    for k in range(n_seg):
                        ang = 2.0 * math.pi * k / n_seg
                        ring.append(self._proj(bx + R_ext * math.cos(ang), R_ext * math.sin(ang), zv, cx, cy, sc))
                    rings.append(ring)
                    for k in range(n_seg):
                        p1, p2 = ring[k], ring[(k + 1) % n_seg]
                        self.canvas.create_line(*p1, *p2, fill="#93C5FD", width=1.5)
                for k in range(0, n_seg, 2):
                    self.canvas.create_line(*rings[0][k], *rings[1][k], fill="#475569", width=1.0)

            if self._show_acier.get():
                # Cerces le long de la buse
                n_rings = max(5, int(L / 0.6))
                for ir in range(n_rings):
                    zv = -0.5 * L + 0.15 + ir * (L - 0.30) / max(1, n_rings - 1)
                    pts = [
                        self._proj(bx + R_ac * math.cos(2 * math.pi * k / n_seg), R_ac * math.sin(2 * math.pi * k / n_seg), zv, cx, cy, sc)
                        for k in range(n_seg)
                    ]
                    for k in range(n_seg):
                        self.canvas.create_line(*pts[k], *pts[(k + 1) % n_seg], fill="#EF4444", width=1.5)
                # Filants longitudinaux
                for k in range(0, n_seg, 3):
                    ang = 2.0 * math.pi * k / n_seg
                    p0 = self._proj(bx + R_ac * math.cos(ang), R_ac * math.sin(ang), -0.5 * L + 0.1, cx, cy, sc)
                    p1 = self._proj(bx + R_ac * math.cos(ang), R_ac * math.sin(ang), 0.5 * L - 0.1, cx, cy, sc)
                    self.canvas.create_line(*p0, *p1, fill="#F59E0B", width=1.2)
