"""Interface graphique dédiée au dimensionnement des Buses Circulaires (Simple, Double, Triple) — SETRA & BAEL 91."""

from __future__ import annotations

import math
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, Optional

from core.buse_exports import export_buse_avant_metre_xlsx, export_buse_dxf
from core.buse_models import BuseParams, BuseResult
from core.runner import run_buse_remote
from ui.buse_3d import Buse3DViewerWindow


C = {
    "bg": "#F8FAFC",
    "header_bg": "#1E3A5F",
    "header_fg": "#FFFFFF",
    "header_sub": "#93C5FD",
    "panel": "#FFFFFF",
    "panel_hdr": "#1E3A5F",
    "panel_hdr_fg": "#FFFFFF",
    "section_bg": "#F1F5F9",
    "section_fg": "#1E3A5F",
    "border": "#CBD5E1",
    "accent": "#2563EB",
    "teal": "#0D9488",
    "success": "#16A34A",
    "text": "#0F172A",
    "text2": "#334155",
    "text3": "#64748B",
}


class BuseSketchCanvas(tk.Canvas):
    """Schéma paramétrique 2D : coupe transversale des 1/2/3 buses, berceau, remblai et niveau d'eau."""

    def __init__(self, master: tk.Misc, **kwargs) -> None:
        super().__init__(master, bg="#FFFFFF", highlightthickness=0, **kwargs)
        self._res: Optional[BuseResult] = None
        self.bind("<Configure>", lambda _e: self._redraw())

    def update_sketch(self, res: Optional[BuseResult]) -> None:
        self._res = res
        self._redraw()

    def _redraw(self) -> None:
        self.delete("all")
        res = self._res
        if not res:
            return
        w = max(self.winfo_width(), 360)
        h = max(self.winfo_height(), 220)
        p = res.params
        n_b = p.nb_buses
        R_int = p.diametre_int * 0.5
        R_ext = R_int + p.epaisseur
        entraxe = max(2.0 * R_ext + 0.30, p.entraxe_buses)

        total_w = (n_b - 1) * entraxe + 2.0 * R_ext + 1.6
        total_h = 2.0 * R_ext + p.hauteur_remblai + 0.9
        sc = min((w - 60) / total_w, (h - 55) / total_h)
        cx = w * 0.5
        y_base = h - 35
        y_center = y_base - (R_ext + 0.20) * sc
        y_top_remb = y_center - (R_ext + p.hauteur_remblai) * sc

        # Remblai
        x0_r = cx - total_w * 0.5 * sc
        x1_r = cx + total_w * 0.5 * sc
        self.create_rectangle(x0_r, y_top_remb, x1_r, y_base, fill="#FEF3C7", outline="#D97706", width=1.2)
        self.create_line(x0_r, y_top_remb, x1_r, y_top_remb, fill="#334155", width=2.5)
        self.create_text(cx, y_top_remb - 10, text=f"Chaussée | Remblai Hr = {p.hauteur_remblai:.2f} m", fill="#1E293B", font=("Segoe UI", 8, "bold"))

        # Berceau béton
        x_start = cx - 0.5 * (n_b - 1) * entraxe * sc
        bx0 = x_start - (R_ext + 0.25) * sc
        bx1 = x_start + ((n_b - 1) * entraxe + R_ext + 0.25) * sc
        self.create_rectangle(bx0, y_center + R_ext * 0.4 * sc, bx1, y_base, fill="#CBD5E1", outline="#475569", width=1.5)

        # Buses circulaires
        for i in range(n_b):
            bx = x_start + i * entraxe * sc
            self.create_oval(bx - R_ext * sc, y_center - R_ext * sc, bx + R_ext * sc, y_center + R_ext * sc, fill="#E2E8F0", outline="#1E3A5F", width=2.0)
            self.create_oval(bx - R_int * sc, y_center - R_int * sc, bx + R_int * sc, y_center + R_int * sc, fill="#FFFFFF", outline="#2563EB", width=1.5)
            # Eau yn
            if res.hauteur_normale > 0.01:
                fill_frac = min(0.95, res.taux_remplissage)
                y_wat = y_center + R_int * sc - 2.0 * R_int * sc * fill_frac
                self.create_arc(
                    bx - R_int * sc + 1, y_center - R_int * sc + 1,
                    bx + R_int * sc - 1, y_center + R_int * sc - 1,
                    start=180, extent=180, fill="#BAE6FD", outline="",
                )
                self.create_line(bx - R_int * sc * 0.85, y_wat, bx + R_int * sc * 0.85, y_wat, fill="#0284C7", width=2.0)
            self.create_text(bx, y_center, text=f"Ø{p.diametre_int:.2f}m", fill="#0F172A", font=("Segoe UI", 8, "bold"))

        self.create_text(
            cx, h - 14,
            text=f"Buse {n_b}× Ø{p.diametre_int:.2f} m | τ={res.taux_remplissage:.2f} | V={res.vitesse_ecoulement:.2f} m/s | Série {res.classe_serie}",
            fill="#0F172A", font=("Segoe UI", 9, "bold"),
        )


class BuseApp(tk.Tk):
    """Fenêtre principale du module Buses Circulaires (Simple, Double, Triple) — SETRA & BAEL 91."""

    def __init__(
        self,
        app_dir: Path,
        user_email: str = "",
        on_switch_norm: Optional[Callable[[], None]] = None,
    ) -> None:
        super().__init__()
        self.app_dir = app_dir
        self.user_email = user_email
        self.on_switch_norm = on_switch_norm
        self.last_result: Optional[BuseResult] = None

        self.title(f"CAD90Pro — Dimensionnement Buses (Simple, Double, Triple) BAEL 91 / SETRA  [{user_email}]")
        self.geometry("1320x800")
        self.minsize(1100, 660)
        self.configure(bg=C["bg"])
        try:
            ico = app_dir / "config" / "cad90.ico"
            if ico.is_file():
                self.iconbitmap(str(ico))
        except Exception:
            pass

        self.vars: Dict[str, tk.StringVar] = {}
        self.nb_buses_var = tk.IntVar(value=1)
        self.fissuration_var = tk.StringVar(value="FTP")
        self._build_ui()
        self._run_calculation()

    def _build_ui(self) -> None:
        tk.Frame(self, bg=C["teal"], height=3).pack(fill="x")
        hdr = tk.Frame(self, bg=C["header_bg"], height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        left_hdr = tk.Frame(hdr, bg=C["header_bg"])
        left_hdr.pack(side="left", padx=16, pady=8)
        tk.Label(
            left_hdr, text="CAD90Pro  •  OUVRAGES BUSES (BAEL 91 / SÉTRA)",
            bg=C["header_bg"], fg=C["header_fg"], font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left_hdr, text="Dimensionnement Hydraulique Sétra & Béton Armé BAEL 91 — Simple, Double, Triple",
            bg=C["header_bg"], fg=C["header_sub"], font=("Segoe UI", 9),
        ).pack(anchor="w")

        right_hdr = tk.Frame(hdr, bg=C["header_bg"])
        right_hdr.pack(side="right", padx=16)
        self.lbl_cloud_src = tk.Label(right_hdr, text="☁️ Serveur Cloud Render", bg=C["header_bg"], fg="#4ADE80", font=("Segoe UI", 8, "bold"))
        self.lbl_cloud_src.pack(side="left", padx=(0, 12))
        if self.on_switch_norm:
            tk.Button(
                right_hdr, text="⇄ Changer de norme", command=self._handle_switch_norm,
                bg="#334155", fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=6, cursor="hand2",
            ).pack(side="left", padx=(0, 10))
        tk.Button(
            right_hdr, text="▶ Calculer Buse (Cloud)", command=self._run_calculation,
            bg=C["teal"], fg="#FFFFFF", relief="flat", font=("Segoe UI", 10, "bold"), padx=16, pady=6, cursor="hand2",
        ).pack(side="left")

        body = tk.Frame(self, bg=C["bg"], padx=10, pady=10)
        body.pack(fill="both", expand=True)

        # Panneau gauche
        left_card = tk.Frame(body, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1, width=370)
        left_card.pack(side="left", fill="y", padx=(0, 10))
        left_card.pack_propagate(False)
        tk.Label(left_card, text="  PARAMÈTRES DE LA BUSE", bg=C["panel_hdr"], fg=C["panel_hdr_fg"], font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")

        type_bar = tk.Frame(left_card, bg=C["panel"], pady=8, padx=10)
        type_bar.pack(fill="x")
        self._type_btns: Dict[int, tk.Button] = {}
        for n, lbl in [(1, "Buse Simple"), (2, "Buse Double"), (3, "Buse Triple")]:
            b = tk.Button(type_bar, text=lbl, command=lambda k=n: self._select_type(k), relief="flat", font=("Segoe UI", 9, "bold"), pady=5, cursor="hand2")
            b.pack(side="left", fill="x", expand=True, padx=2)
            self._type_btns[n] = b

        canvas = tk.Canvas(left_card, bg=C["panel"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(left_card, orient="vertical", command=canvas.yview)
        form_frame = tk.Frame(canvas, bg=C["panel"], padx=10, pady=6)
        form_frame.bind("<Configure>", lambda _e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=form_frame, anchor="nw", width=348)
        canvas.configure(yscrollcommand=scrollbar.set)
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        sections = [
            ("1. Géométrie des buses", [
                ("diametre_int", "Diamètre intérieur Ø (m)", "1.00"),
                ("epaisseur", "Épaisseur paroi e (m)", "0.12"),
                ("longueur_ouvrage", "Longueur ouvrage L (m)", "10.00"),
                ("entraxe_buses", "Entraxe buses (m)", "1.60"),
            ]),
            ("2. Hydraulique (Guide SÉTRA 2006)", [
                ("debit_projet", "Débit projet Qp (m³/s)", "2.00"),
                ("pente", "Pente ouvrage p (m/m)", "0.010"),
                ("rugosite_k", "Rugosité Strickler K", "70"),
                ("ke_entree", "Coeff. entonnement Ke", "0.50"),
            ]),
            ("3. Remblai, Sol & Trafic", [
                ("hauteur_remblai", "Hauteur remblai Hr (m)", "1.20"),
                ("densite_remblai", "Densité remblai γr (t/m³)", "2.00"),
                ("angle_frottement", "Angle frottement φ (°)", "32.0"),
                ("surcharge_remblai", "Surcharge remblai (t/m²)", "1.00"),
                ("largeur_roulante", "Largeur roulante Lr (m)", "7.00"),
                ("coeff_bc", "Coefficient bc", "1.10"),
                ("coeff_bt", "Coefficient bt", "1.00"),
            ]),
            ("4. Matériaux BAEL 91", [
                ("fc28", "Béton fc28 (MPa)", "30.0"),
                ("fe", "Acier Fe (MPa)", "500"),
                ("densite_beton", "Densité béton (t/m³)", "2.50"),
                ("enrobage_cm", "Enrobage c (cm)", "3.0"),
            ]),
        ]
        for sec_title, fields in sections:
            tk.Label(form_frame, text=sec_title, bg=C["section_bg"], fg=C["section_fg"], font=("Segoe UI", 9, "bold"), anchor="w", padx=6, pady=4).pack(fill="x", pady=(6, 4))
            for key, label, default in fields:
                row = tk.Frame(form_frame, bg=C["panel"])
                row.pack(fill="x", pady=2)
                tk.Label(row, text=label, bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
                var = tk.StringVar(value=default)
                self.vars[key] = var
                ent = tk.Entry(row, textvariable=var, font=("Segoe UI", 9), width=11, justify="right", relief="solid", bd=1)
                ent.bind("<Return>", lambda _e: self._run_calculation())
                ent.pack(side="right")

        row_f = tk.Frame(form_frame, bg=C["panel"])
        row_f.pack(fill="x", pady=4)
        tk.Label(row_f, text="Fissuration BAEL 91", bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
        ttk.Combobox(row_f, textvariable=self.fissuration_var, values=["FTP", "FP", "FPP"], state="readonly", width=9).pack(side="right")

        # Zone droite
        right_area = tk.Frame(body, bg=C["bg"])
        right_area.pack(side="left", fill="both", expand=True)

        top_row = tk.Frame(right_area, bg=C["bg"], height=285)
        top_row.pack(fill="x", pady=(0, 8))
        top_row.pack_propagate(False)

        sketch_card = tk.Frame(top_row, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1)
        sketch_card.pack(side="left", fill="both", expand=True, padx=(0, 8))
        tk.Label(sketch_card, text="  COUPE TRANSVERSALE & ÉCOULEMENT SÉTRA", bg=C["panel_hdr"], fg=C["panel_hdr_fg"], font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.sketch = BuseSketchCanvas(sketch_card)
        self.sketch.pack(fill="both", expand=True)

        kpi_card = tk.Frame(top_row, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1, width=340)
        kpi_card.pack(side="right", fill="y")
        kpi_card.pack_propagate(False)
        tk.Label(kpi_card, text="  SYNTHÈSE SÉTRA & BAEL 91", bg=C["panel_hdr"], fg=C["panel_hdr_fg"], font=("Segoe UI", 9, "bold"), anchor="w").pack(fill="x")
        self.kpi_labels: Dict[str, tk.Label] = {}
        kpi_box = tk.Frame(kpi_card, bg=C["panel"], padx=12, pady=8)
        kpi_box.pack(fill="both", expand=True)
        for key, title in [
            ("hyd", "Statut Hydraulique Sétra"),
            ("qcap", "Débit capable total (pleine section)"),
            ("v_tau", "Vitesse & Remplissage (yn/D)"),
            ("serie", "Série recommandée (Fasc. 70)"),
            ("as_max", "Section d'acier principale max"),
        ]:
            r = tk.Frame(kpi_box, bg=C["panel"])
            r.pack(fill="x", pady=3)
            tk.Label(r, text=title + " :", bg=C["panel"], fg=C["text3"], font=("Segoe UI", 8)).pack(anchor="w")
            lbl = tk.Label(r, text="—", bg=C["panel"], fg=C["text"], font=("Segoe UI", 9, "bold"), wraplength=310, justify="left")
            lbl.pack(anchor="w")
            self.kpi_labels[key] = lbl

        res_card = tk.Frame(right_area, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1)
        res_card.pack(fill="both", expand=True)
        self.notebook = ttk.Notebook(res_card)
        self.notebook.pack(fill="both", expand=True, padx=4, pady=4)

        tab_ferr = tk.Frame(self.notebook, bg=C["panel"])
        tab_note = tk.Frame(self.notebook, bg=C["panel"])
        self.notebook.add(tab_ferr, text="  🔩 Ferraillage Buse (BAEL 91)  ")
        self.notebook.add(tab_note, text="  📑 Note de Calcul & Exports  ")

        cols = ("zone", "mser", "nser", "as_calc", "as_min", "as_ret", "choix", "sbc")
        self.tree_ferr = ttk.Treeview(tab_ferr, columns=cols, show="headings", height=10)
        for c_id, h_txt, w_c in [
            ("zone", "Zone / Nappe", 230), ("mser", "Mser (t.m/ml)", 100), ("nser", "Nser (t/ml)", 95),
            ("as_calc", "As calc", 85), ("as_min", "As min", 85), ("as_ret", "As retenu (cm²)", 110),
            ("choix", "Choix Commercial HA", 170), ("sbc", "σbc (MPa)", 90),
        ]:
            self.tree_ferr.heading(c_id, text=h_txt)
            self.tree_ferr.column(c_id, width=w_c, anchor="w" if c_id in ("zone", "choix") else "center")
        self.tree_ferr.pack(fill="both", expand=True, padx=8, pady=8)

        bar = tk.Frame(tab_note, bg=C["panel"], pady=6, padx=8)
        bar.pack(fill="x")
        tk.Button(bar, text="💾 Exporter Note (.TXT)", command=self._export_note_txt, bg=C["accent"], fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2").pack(side="left")
        tk.Button(bar, text="📐 Exporter Plan Ferraillage (.DXF)", command=self._export_dxf, bg=C["success"], fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
        tk.Button(bar, text="🧊 Vue 3D (Buse & Acier)", command=self._open_3d, bg="#0284C7", fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))
        tk.Button(bar, text="📊 Avant-Métré (.XLSX)", command=self._export_xlsx, bg="#7C3AED", fg="#FFFFFF", relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2").pack(side="left", padx=(8, 0))

        self.txt_note = tk.Text(tab_note, font=("Consolas", 10), bg="#FFFFFF", fg="#0F172A", wrap="none", relief="flat", padx=10, pady=10)
        self.txt_note.pack(fill="both", expand=True)
        self._update_type_buttons()

    def _select_type(self, n: int) -> None:
        self.nb_buses_var.set(n)
        self._update_type_buttons()
        self._run_calculation()

    def _update_type_buttons(self) -> None:
        cur = self.nb_buses_var.get()
        for n, btn in self._type_btns.items():
            btn.configure(bg=C["teal"] if n == cur else "#E2E8F0", fg="#FFFFFF" if n == cur else "#334155")

    def _collect_params(self) -> BuseParams:
        def f(k: str) -> float:
            return float(self.vars[k].get().replace(",", "."))

        return BuseParams(
            nb_buses=self.nb_buses_var.get(),
            diametre_int=f("diametre_int"),
            epaisseur=f("epaisseur"),
            longueur_ouvrage=f("longueur_ouvrage"),
            entraxe_buses=f("entraxe_buses"),
            debit_projet=f("debit_projet"),
            pente=f("pente"),
            rugosite_k=f("rugosite_k"),
            ke_entree=f("ke_entree"),
            hauteur_remblai=f("hauteur_remblai"),
            densite_remblai=f("densite_remblai"),
            angle_frottement=f("angle_frottement"),
            surcharge_remblai=f("surcharge_remblai"),
            largeur_roulante=f("largeur_roulante"),
            coeff_bc=f("coeff_bc"),
            coeff_bt=f("coeff_bt"),
            fc28=f("fc28"),
            fe=f("fe"),
            densite_beton=f("densite_beton"),
            enrobage_cm=f("enrobage_cm"),
            fissuration=self.fissuration_var.get(),
        )

    def _run_calculation(self) -> None:
        try:
            p = self._collect_params()
            res = run_buse_remote(p)
            self.last_result = res
            self.lbl_cloud_src.configure(text="☁️ Serveur Cloud Render", fg="#4ADE80")
        except Exception as exc:
            self.lbl_cloud_src.configure(text="⚠️ Serveur hors ligne", fg="#F87171")
            messagebox.showerror("Calcul Serveur Buse", str(exc))
            return

        self.sketch.update_sketch(res)
        self.kpi_labels["hyd"].configure(
            text=res.hydraulique_msg,
            fg="#16A34A" if res.hydraulique_ok else "#DC2626",
        )
        self.kpi_labels["qcap"].configure(text=f"{res.q_capable_total:.3f} m³/s ({p.nb_buses}× {res.q_capable_unitaire:.3f} m³/s)")
        self.kpi_labels["v_tau"].configure(text=f"V = {res.vitesse_ecoulement:.2f} m/s  |  τ = {res.taux_remplissage:.2f}  |  HAM = {res.hauteur_amont:.2f} m")
        self.kpi_labels["serie"].configure(text=f"Série {res.classe_serie} ({res.charge_lineaire_kn_m:.1f} kN/ml)")
        as_max = max((s.as_ret for s in res.sections), default=0.0)
        self.kpi_labels["as_max"].configure(text=f"{as_max:.2f} cm²/ml")

        for item in self.tree_ferr.get_children():
            self.tree_ferr.delete(item)
        for s in res.sections:
            self.tree_ferr.insert("", "end", values=(
                s.zone, f"{s.moment_ser:.3f}", f"{s.effort_normal:.2f}",
                f"{s.as_calc:.2f}", f"{s.as_min:.2f}", f"{s.as_ret:.2f}",
                s.choix_texte, f"{s.sigma_bc_calc:.2f}",
            ))

        self.txt_note.delete("1.0", "end")
        self.txt_note.insert("1.0", res.note_calcul)

    def _open_3d(self) -> None:
        if self.last_result:
            Buse3DViewerWindow(self, self.last_result)

    def _export_dxf(self) -> None:
        if not self.last_result:
            return
        p = self.last_result.params
        path = filedialog.asksaveasfilename(
            defaultextension=".dxf", filetypes=[("Plan AutoCAD DXF", "*.dxf")],
            initialfile=f"PLAN_BUSE_{p.nb_buses}x_D{p.diametre_int:.2f}.dxf",
        )
        if path:
            export_buse_dxf(self.last_result, Path(path))
            messagebox.showinfo("Plan DXF généré", f"Plan de ferraillage enregistré :\n{path}")

    def _export_xlsx(self) -> None:
        if not self.last_result:
            return
        p = self.last_result.params
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx", filetypes=[("Classeur Excel", "*.xlsx")],
            initialfile=f"AVANT_METRE_BUSE_{p.nb_buses}x_D{p.diametre_int:.2f}.xlsx",
        )
        if path:
            export_buse_avant_metre_xlsx(self.last_result, Path(path))
            messagebox.showinfo("Avant-Métré généré", f"Avant-métré Excel enregistré :\n{path}")

    def _export_note_txt(self) -> None:
        if not self.last_result:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".txt", filetypes=[("Fichier texte", "*.txt")],
            initialfile="NOTE_CALCUL_BUSE_BAEL91.txt",
        )
        if path:
            Path(path).write_text(self.last_result.note_calcul, encoding="utf-8")
            messagebox.showinfo("Export réussi", "Note de calcul enregistrée.")

    def _handle_switch_norm(self) -> None:
        self.destroy()
        if self.on_switch_norm:
            self.on_switch_norm()
