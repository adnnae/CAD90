"""Interface graphique dédiée à la norme BAEL 91 (mod. 99) — Dalot Simple, Double, Triple."""

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Callable, Dict, Optional

from core.bael91_engine import Bael91Engine, Bael91Params, Bael91Result
from core.tetes_engine import TetesEngine, TetesParams, TetesResult
from core.runner import run_bael91_remote
from core.dxf_export import export_bael91_dxf
from core.avant_metre import export_avant_metre_xlsx
from ui.viewer_3d import Dalot3DViewerWindow
from core.models import StructureType
from ui.sketch import DalotSketchCanvas
from ui.tetes_sketch import TetesSketchCanvas
from ui.biais_sketch import BiaisPlanCanvas


C = {
    "bg":           "#F8FAFC",
    "header_bg":    "#1E3A5F",
    "header_fg":    "#FFFFFF",
    "header_sub":   "#93C5FD",
    "panel":        "#FFFFFF",
    "panel_hdr":    "#1E3A5F",
    "panel_hdr_fg": "#FFFFFF",
    "section_bg":   "#F1F5F9",
    "section_fg":   "#1E3A5F",
    "border":       "#CBD5E1",
    "accent":       "#2563EB",
    "accent_hover": "#1D4ED8",
    "success":      "#16A34A",
    "text":         "#0F172A",
    "text2":        "#334155",
    "text3":        "#64748B",
}


class Bael91App(tk.Tk):
    """Fenêtre principale du module de calcul BAEL 91 (Dalot Simple, Double, Triple)."""

    def __init__(
        self,
        app_dir: Path,
        user_email: str = "",
        on_switch_norm: Optional[Callable[[], None]] = None,
        biais_mode: bool = False,
    ):
        super().__init__()
        self.app_dir = app_dir
        self.user_email = user_email
        self.on_switch_norm = on_switch_norm
        self.biais_mode = biais_mode
        self.last_result: Optional[Bael91Result] = None
        self.last_tetes_result: Optional[TetesResult] = None

        self.title("CAD90Pro — Module BAEL 91 (Dalot Biais)" if biais_mode else "CAD90Pro — Module BAEL 91 (Dalot Simple, Double & Triple)")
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
        self.nb_alveoles_var = tk.IntVar(value=1)
        self.fissuration_var = tk.StringVar(value="FTP")
        self.est_biais_var = tk.BooleanVar(value=biais_mode)
        self.sens_biais_var = tk.StringVar(value="ROUTE")

        self._build_ui()
        if biais_mode:
            self._set_sketch_mode("biais")
        self._run_calculation()

    def _build_ui(self) -> None:
        # Accent stripe
        tk.Frame(self, bg=C["accent"], height=3).pack(fill="x")

        # Header
        hdr = tk.Frame(self, bg=C["header_bg"], height=60)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        left_hdr = tk.Frame(hdr, bg=C["header_bg"])
        left_hdr.pack(side="left", padx=16, pady=8)
        tk.Label(
            left_hdr,
            text="CAD90Pro  •  NORME BAEL 91 (mod. 99)",
            bg=C["header_bg"], fg=C["header_fg"],
            font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w")
        tk.Label(
            left_hdr,
            text="Calcul des dalots simples (Kleinlogel) et multiples (Équation des 3 moments) — Fascicule 61 Titre II",
            bg=C["header_bg"], fg=C["header_sub"],
            font=("Segoe UI", 9),
        ).pack(anchor="w")

        right_hdr = tk.Frame(hdr, bg=C["header_bg"])
        right_hdr.pack(side="right", padx=16)

        self.lbl_cloud_src = tk.Label(
            right_hdr, text="☁️ Cloud Render",
            bg=C["header_bg"], fg="#93C5FD", font=("Segoe UI", 8, "bold"),
        )
        self.lbl_cloud_src.pack(side="left", padx=(0, 12))

        if self.on_switch_norm:
            tk.Button(
                right_hdr,
                text="← Changer de norme",
                command=self._handle_switch_norm,
                bg="#334155", fg="#FFFFFF", relief="flat",
                font=("Segoe UI", 9, "bold"), padx=12, pady=6, cursor="hand2",
            ).pack(side="right", padx=(8, 0))

        tk.Button(
            right_hdr,
            text="📐 Exporter Plan AutoCAD (.DXF)",
            command=self._export_plan_dxf,
            bg=C["success"], fg="#FFFFFF", activebackground="#15803D", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=6, cursor="hand2",
        ).pack(side="right", padx=(8, 0))

        tk.Button(
            right_hdr,
            text="🧊 Vue 3D (Dalot & Acier)",
            command=self._open_vue_3d,
            bg="#0284C7", fg="#FFFFFF", activebackground="#0369A1", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=6, cursor="hand2",
        ).pack(side="right", padx=(8, 0))

        tk.Button(
            right_hdr,
            text="📊 Avant-Métré (.XLSX)",
            command=self._export_avant_metre,
            bg="#7C3AED", fg="#FFFFFF", activebackground="#6D28D9", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 9, "bold"), padx=12, pady=6, cursor="hand2",
        ).pack(side="right", padx=(8, 0))

        # Main Paned Layout (Left: Inputs, Center: Sketch, Right: Results)
        body = tk.Frame(self, bg=C["bg"])
        body.pack(fill="both", expand=True, padx=10, pady=10)

        # Left Panel: Parameters
        left_card = tk.Frame(body, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1, width=370)
        left_card.pack(side="left", fill="y", padx=(0, 8))
        left_card.pack_propagate(False)

        tk.Label(
            left_card, text="  PARAMÈTRES BAEL 91",
            bg=C["panel_hdr"], fg=C["panel_hdr_fg"],
            font=("Segoe UI", 10, "bold"), anchor="w", height=2,
        ).pack(fill="x")

        # Type selector pills
        type_bar = tk.Frame(left_card, bg=C["section_bg"], pady=8, padx=10)
        type_bar.pack(fill="x")
        tk.Label(type_bar, text="Type d'ouvrage :", bg=C["section_bg"], fg=C["section_fg"], font=("Segoe UI", 9, "bold")).pack(anchor="w", pady=(0, 4))

        pills = tk.Frame(type_bar, bg=C["section_bg"])
        pills.pack(fill="x")
        self._type_btns: Dict[int, tk.Button] = {}
        for n, lbl in [(1, "Dalot Simple (1)"), (2, "Dalot Double (2)"), (3, "Dalot Triple (3)")]:
            btn = tk.Button(
                pills, text=lbl,
                command=lambda val=n: self._select_type(val),
                relief="flat", font=("Segoe UI", 8, "bold"), padx=6, pady=5, cursor="hand2",
            )
            btn.pack(side="left", expand=True, fill="x", padx=2)
            self._type_btns[n] = btn

        # Calculate button pinned at bottom (MUST be packed before expanding canvas!)
        btn_bar = tk.Frame(left_card, bg=C["panel"], pady=8, padx=10)
        btn_bar.pack(side="bottom", fill="x")
        tk.Button(
            btn_bar,
            text="⚡  Calculer selon BAEL 91",
            command=self._run_calculation,
            bg=C["accent"], fg="#FFFFFF", activebackground=C["accent_hover"],
            activeforeground="#FFFFFF", relief="flat",
            font=("Segoe UI", 10, "bold"), pady=8, cursor="hand2",
        ).pack(fill="x")

        # Scrollable form area
        canvas = tk.Canvas(left_card, bg=C["panel"], highlightthickness=0)
        scrollbar = ttk.Scrollbar(left_card, orient="vertical", command=canvas.yview)
        form_frame = tk.Frame(canvas, bg=C["panel"], padx=10, pady=6)
        form_frame.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=form_frame, anchor="nw", width=348)
        canvas.configure(yscrollcommand=scrollbar.set)

        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

        # Mouse wheel scrolling on left panel
        def _on_mousewheel(event):
            canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

        canvas.bind("<MouseWheel>", _on_mousewheel)
        form_frame.bind("<MouseWheel>", _on_mousewheel)
        self._left_mousewheel_cb = _on_mousewheel

        self._build_form_fields(form_frame)

        # Right area: Top (Sketch + KPIs), Bottom (Results Tabs)
        right_area = tk.Frame(body, bg=C["bg"])
        right_area.pack(side="left", fill="both", expand=True)

        # Top row: Sketch + Summary KPIs
        top_row = tk.Frame(right_area, bg=C["bg"], height=305)
        top_row.pack(fill="x", pady=(0, 8))
        top_row.pack_propagate(False)

        sketch_card = tk.Frame(top_row, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1)
        sketch_card.pack(side="left", fill="both", expand=True, padx=(0, 8))
        sketch_hdr = tk.Frame(sketch_card, bg=C["panel_hdr"])
        sketch_hdr.pack(fill="x")
        self.lbl_sketch_title = tk.Label(
            sketch_hdr, text="  SCHÉMA TRANSVERSAL & COTATION",
            bg=C["panel_hdr"], fg=C["panel_hdr_fg"],
            font=("Segoe UI", 9, "bold"), anchor="w",
        )
        self.lbl_sketch_title.pack(side="left", pady=2)

        self._sketch_mode = "dalot"
        self.btn_mode_tetes = tk.Button(
            sketch_hdr, text="🏛 Schéma Têtes",
            command=lambda: self._set_sketch_mode("tetes"),
            bg="#334155", fg="#E2E8F0", relief="flat",
            font=("Segoe UI", 8, "bold"), padx=8, pady=1, cursor="hand2",
        )
        self.btn_mode_tetes.pack(side="right", padx=4, pady=2)
        self.btn_mode_biais = tk.Button(
            sketch_hdr, text="🧭 Plan Biais",
            command=lambda: self._set_sketch_mode("biais"),
            bg="#334155", fg="#E2E8F0", relief="flat",
            font=("Segoe UI", 8, "bold"), padx=8, pady=1, cursor="hand2",
        )
        self.btn_mode_biais.pack(side="right", padx=2, pady=2)
        self.btn_mode_dalot = tk.Button(
            sketch_hdr, text="📐 Coupe Dalot",
            command=lambda: self._set_sketch_mode("dalot"),
            bg="#2563EB", fg="#FFFFFF", relief="flat",
            font=("Segoe UI", 8, "bold"), padx=8, pady=1, cursor="hand2",
        )
        self.btn_mode_dalot.pack(side="right", padx=2, pady=2)

        self.sketch_body = tk.Frame(sketch_card, bg="#FFFFFF")
        self.sketch_body.pack(fill="both", expand=True)
        self.sketch = DalotSketchCanvas(self.sketch_body)
        self.tetes_sketch = TetesSketchCanvas(self.sketch_body)
        self.biais_sketch = BiaisPlanCanvas(self.sketch_body)
        self.sketch.pack(fill="both", expand=True)

        kpi_card = tk.Frame(top_row, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1, width=320)
        kpi_card.pack(side="right", fill="y")
        kpi_card.pack_propagate(False)
        tk.Label(
            kpi_card, text="  SYNTHÈSE RÉGLEMENTAIRE BAEL 91",
            bg=C["panel_hdr"], fg=C["panel_hdr_fg"],
            font=("Segoe UI", 9, "bold"), anchor="w",
        ).pack(fill="x")
        self.kpi_container = tk.Frame(kpi_card, bg=C["panel"], padx=12, pady=10)
        self.kpi_container.pack(fill="both", expand=True)
        self.kpi_labels: Dict[str, tk.Label] = {}
        for key, title in [
            ("norme", "Fissuration / Acier ELS"),
            ("convoi", "Convoi le plus défavorable"),
            ("ka", "Poussée des terres Ka"),
            ("m_max", "Moment max tablier/radier"),
            ("as_max", "Section d'acier max"),
        ]:
            row = tk.Frame(self.kpi_container, bg=C["panel"])
            row.pack(fill="x", pady=3)
            tk.Label(row, text=title + " :", bg=C["panel"], fg=C["text3"], font=("Segoe UI", 8)).pack(anchor="w")
            lbl = tk.Label(row, text="—", bg=C["panel"], fg=C["text"], font=("Segoe UI", 9, "bold"))
            lbl.pack(anchor="w")
            self.kpi_labels[key] = lbl

        # Bottom: Notebook with results
        res_card = tk.Frame(right_area, bg=C["panel"], highlightbackground=C["border"], highlightthickness=1)
        res_card.pack(fill="both", expand=True)

        self.notebook = ttk.Notebook(res_card)
        self.notebook.pack(fill="both", expand=True, padx=4, pady=4)

        self.tab_ferraillage = tk.Frame(self.notebook, bg=C["panel"])
        self.tab_tetes = tk.Frame(self.notebook, bg=C["panel"])
        self.tab_efforts = tk.Frame(self.notebook, bg=C["panel"])
        self.tab_note = tk.Frame(self.notebook, bg=C["panel"])

        self.notebook.add(self.tab_ferraillage, text="  🔩 Ferraillage BAEL 91 (ELS)  ")
        self.notebook.add(self.tab_tetes, text="  🏛 Têtes Amont & Aval  ")
        self.notebook.add(self.tab_efforts, text="  📊 Sollicitations & Moments  ")
        self.notebook.add(self.tab_note, text="  📑 Note de Calcul Complète  ")

        self._build_ferraillage_tab()
        self._build_tetes_tab()
        self._build_efforts_tab()
        self._build_note_tab()
        self.notebook.bind("<<NotebookTabChanged>>", self._on_tab_changed)

        self._update_type_buttons()

    def _build_form_fields(self, parent: tk.Frame) -> None:
        # Section 0 : Dalot Biais (optionnel ou actif par défaut en mode Dalots Biais)
        lbl_b = tk.Label(
            parent, text="0. Géométrie du Biais (Dalot Biais)",
            bg="#CCFBF1" if self.biais_mode else C["section_bg"],
            fg="#0F766E" if self.biais_mode else C["section_fg"],
            font=("Segoe UI", 9, "bold"), anchor="w", padx=6, pady=4,
        )
        lbl_b.pack(fill="x", pady=(4, 4))

        row_chk = tk.Frame(parent, bg=C["panel"])
        row_chk.pack(fill="x", pady=2)
        tk.Checkbutton(
            row_chk, text="Activer le calcul Dalot Biais",
            variable=self.est_biais_var,
            command=self._run_calculation,
            bg=C["panel"], fg="#0F766E", font=("Segoe UI", 9, "bold"),
            activebackground=C["panel"], cursor="hand2",
        ).pack(anchor="w")

        def _sync_from_alpha(_e=None):
            try:
                a = max(30.0, min(90.0, float(self.vars["angle_biais_deg"].get().replace(",", "."))))
                self.vars["ecart_normale_deg"].set(f"{90.0 - a:.1f}")
            except Exception:
                pass

        def _sync_from_phi(_e=None):
            try:
                phi = max(0.0, min(60.0, float(self.vars["ecart_normale_deg"].get().replace(",", "."))))
                self.vars["angle_biais_deg"].set(f"{90.0 - phi:.1f}")
            except Exception:
                pass

        biais_fields = [
            ("angle_biais_deg", "Angle / route α (°)", "60.0" if self.biais_mode else "90.0"),
            ("ecart_normale_deg", "Écart / normale φ (°)", "30.0" if self.biais_mode else "0.0"),
        ]
        for key, label, default in biais_fields:
            row = tk.Frame(parent, bg=C["panel"])
            row.pack(fill="x", pady=2)
            tk.Label(row, text=label, bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
            var = tk.StringVar(value=default)
            self.vars[key] = var
            ent = tk.Entry(row, textvariable=var, font=("Segoe UI", 9), width=11, justify="right", relief="solid", bd=1)
            ent.bind("<FocusIn>", lambda _e: self._set_sketch_mode("biais"))
            if key == "angle_biais_deg":
                ent.bind("<KeyRelease>", _sync_from_alpha)
                ent.bind("<Return>", lambda _e: (_sync_from_alpha(), self._run_calculation()))
            elif key == "ecart_normale_deg":
                ent.bind("<KeyRelease>", _sync_from_phi)
                ent.bind("<Return>", lambda _e: (_sync_from_phi(), self._run_calculation()))
            else:
                ent.bind("<Return>", lambda _e: self._run_calculation())
            ent.pack(side="right")

        row_sb = tk.Frame(parent, bg=C["panel"])
        row_sb.pack(fill="x", pady=2)
        tk.Label(row_sb, text="Sens ferraillage biais", bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
        cb_sb = ttk.Combobox(row_sb, textvariable=self.sens_biais_var, values=["ROUTE", "PIEDROIT"], state="readonly", width=9)
        cb_sb.bind("<<ComboboxSelected>>", lambda _e: self._run_calculation())
        cb_sb.pack(side="right")

        sections = [
            ("1. Géométrie du dalot", [
                ("ouverture", "Ouverture libre L (m)", "1.50"),
                ("hauteur", "Hauteur libre H (m)", "1.50"),
                ("largeur_plateforme", "Largeur plateforme L_plat (m)", "10.00"),
                ("ep_tablier", "Épaisseur tablier E1 (m)", "0.20"),
                ("ep_radier", "Épaisseur radier E1 (m)", "0.20"),
                ("ep_piedroit_ext", "Ép. piédroits ext. E2 (m)", "0.20"),
                ("ep_piedroit_int", "Ép. piédroits cent. (m)", "0.20"),
            ]),
            ("2. Remblai & Poussée des terres", [
                ("hauteur_remblai", "Hauteur remblai Hr (m)", "1.00"),
                ("densite_remblai", "Densité remblai γr (t/m³)", "2.00"),
                ("angle_frottement", "Angle frottement φ (°)", "32.0"),
                ("ka_manuel", "Coeff. poussée Ka (auto)", "0.307"),
                ("surcharge_remblai", "Surcharge remblai q (t/m²)", "1.00"),
            ]),
            ("3. Trafic (Fascicule 61 Titre II)", [
                ("largeur_roulante", "Largeur roulante Lr (m)", "7.00"),
                ("coeff_bc", "Coefficient bc", "1.10"),
                ("coeff_bt", "Coefficient bt", "1.00"),
            ]),
            ("4. Matériaux BAEL 91", [
                ("fc28", "Béton fc28 (MPa)", "25.0"),
                ("fe", "Acier Fe (MPa)", "400"),
                ("densite_beton", "Densité béton (t/m³)", "2.50"),
                ("enrobage_cm", "Enrobage c (cm)", "3.0"),
            ]),
            ("5. Têtes Amont & Aval (Murs en aile & Parafouille)", [
                ("angle_evasement_deg", "Angle évasement α (°)", "30.0"),
                ("hauteur_bout_m", "Hauteur bout mur en aile (m)", "0.40"),
                ("pente_talus", "Pente talus (H/V)", "1.50"),
                ("ep_mur_aile", "Ép. voile mur en aile (m)", "0.25"),
                ("larg_semelle", "Largeur semelle mur aile (m)", "1.60"),
                ("larg_patin", "Largeur patin avant (m)", "0.45"),
                ("ep_semelle", "Épaisseur semelle (m)", "0.30"),
                ("ep_mur_front", "Épaisseur mur de front (m)", "0.25"),
                ("rehausse_front", "Rehausse mur de front (m)", "0.25"),
                ("prof_parafouille", "Profondeur parafouille (m)", "1.00"),
                ("ep_parafouille", "Épaisseur parafouille (m)", "0.30"),
                ("sigma_sol_adm_mpa", "σ_sol admissible (MPa)", "0.20"),
            ]),
        ]

        for sec_title, fields in sections:
            lbl = tk.Label(
                parent, text=sec_title,
                bg=C["section_bg"], fg=C["section_fg"],
                font=("Segoe UI", 9, "bold"), anchor="w", padx=6, pady=4,
            )
            lbl.pack(fill="x", pady=(8, 4))
            for key, label, default in fields:
                row = tk.Frame(parent, bg=C["panel"])
                row.pack(fill="x", pady=2)
                tk.Label(row, text=label, bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
                var = tk.StringVar(value=default)
                self.vars[key] = var
                ent = tk.Entry(row, textvariable=var, font=("Segoe UI", 9), width=11, justify="right", relief="solid", bd=1)
                ent.bind("<Return>", lambda _e: self._run_calculation())
                ent.bind("<MouseWheel>", self._left_mousewheel_cb)
                row.bind("<MouseWheel>", self._left_mousewheel_cb)
                if key == "angle_frottement":
                    ent.bind("<FocusOut>", lambda _e: self._sync_ka_from_phi())
                if sec_title.startswith("5."):
                    ent.bind("<FocusIn>", lambda _e: self._set_sketch_mode("tetes"))
                    ent.bind("<KeyRelease>", lambda _e: self._refresh_tetes_sketch_live())
                else:
                    ent.bind("<FocusIn>", lambda _e: self._set_sketch_mode("dalot"))
                ent.pack(side="right")

        # Fissuration dropdown
        row_f = tk.Frame(parent, bg=C["panel"])
        row_f.pack(fill="x", pady=4)
        tk.Label(row_f, text="Fissuration BAEL 91", bg=C["panel"], fg=C["text2"], font=("Segoe UI", 9), width=23, anchor="w").pack(side="left")
        cb = ttk.Combobox(row_f, textvariable=self.fissuration_var, values=["FTP", "FP", "FPP"], state="readonly", width=9)
        cb.pack(side="right")

    def _build_ferraillage_tab(self) -> None:
        cols = ("ensemble", "lieu", "mser", "nser", "as_calc", "as_min", "as_ret", "choix", "sbc")
        self.tree_ferr = ttk.Treeview(self.tab_ferraillage, columns=cols, show="headings", height=12)
        headers = [
            ("ensemble", "Élément", 140),
            ("lieu", "Zone / Lit", 210),
            ("mser", "M_ser (t.m)", 85),
            ("nser", "N_ser (t)", 80),
            ("as_calc", "As calc (cm²)", 90),
            ("as_min", "As min (cm²)", 90),
            ("as_ret", "As retenu (cm²)", 100),
            ("choix", "Choix commercial HA", 150),
            ("sbc", "σ_bc (MPa)", 85),
        ]
        for cid, title, w in headers:
            self.tree_ferr.heading(cid, text=title)
            self.tree_ferr.column(cid, width=w, anchor="center" if cid not in ("ensemble", "lieu") else "w")
        self.tree_ferr.pack(fill="both", expand=True, padx=8, pady=8)

    def _build_tetes_tab(self) -> None:
        self.lbl_tetes_stab = tk.Label(
            self.tab_tetes,
            text="Stabilité externe murs en aile : en attente de calcul...",
            bg="#EFF6FF", fg="#1E3A5F",
            font=("Segoe UI", 9, "bold"), anchor="w", padx=10, pady=6,
        )
        self.lbl_tetes_stab.pack(fill="x", padx=8, pady=(8, 4))

        cols = ("ensemble", "lieu", "mser", "nser", "as_calc", "as_min", "as_ret", "choix", "sbc")
        self.tree_tetes = ttk.Treeview(self.tab_tetes, columns=cols, show="headings", height=6)
        headers = [
            ("ensemble", "Élément", 155),
            ("lieu", "Zone / Lit", 215),
            ("mser", "M_ser (t.m)", 80),
            ("nser", "N_ser (t)", 75),
            ("as_calc", "As calc (cm²)", 85),
            ("as_min", "As min (cm²)", 85),
            ("as_ret", "As retenu (cm²)", 95),
            ("choix", "Choix commercial HA", 150),
            ("sbc", "σ_bc (MPa)", 80),
        ]
        for cid, title, w in headers:
            self.tree_tetes.heading(cid, text=title)
            self.tree_tetes.column(cid, width=w, anchor="center" if cid not in ("ensemble", "lieu") else "w")
        self.tree_tetes.pack(fill="x", padx=8, pady=4)

        self.txt_tetes_note = tk.Text(
            self.tab_tetes, font=("Consolas", 9),
            bg="#F8FAFC", fg="#0F172A", wrap="none", relief="flat", padx=10, pady=8,
        )
        self.txt_tetes_note.pack(fill="both", expand=True, padx=8, pady=(4, 8))

    def _build_efforts_tab(self) -> None:
        cols = ("cas", "val1", "val2")
        self.tree_eff = ttk.Treeview(self.tab_efforts, columns=cols, show="headings", height=14)
        self.tree_eff.heading("cas", text="Sollicitation / Section")
        self.tree_eff.heading("val1", text="Valeur ELS (G + 1.2 Q)")
        self.tree_eff.heading("val2", text="Unité")
        self.tree_eff.column("cas", width=350, anchor="w")
        self.tree_eff.column("val1", width=160, anchor="center")
        self.tree_eff.column("val2", width=100, anchor="center")
        self.tree_eff.pack(fill="both", expand=True, padx=8, pady=8)

    def _build_note_tab(self) -> None:
        bar = tk.Frame(self.tab_note, bg=C["panel"], pady=6, padx=8)
        bar.pack(fill="x")
        tk.Button(
            bar, text="💾 Exporter Note (.TXT)",
            command=self._export_note_txt,
            bg=C["accent"], fg="#FFFFFF", relief="flat",
            font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2",
        ).pack(side="left")

        tk.Button(
            bar, text="📐 Exporter Plan Béton Armé (.DXF)",
            command=self._export_plan_dxf,
            bg=C["success"], fg="#FFFFFF", relief="flat",
            font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        tk.Button(
            bar, text="🧊 Vue 3D (Dalot & Acier)",
            command=self._open_vue_3d,
            bg="#0284C7", fg="#FFFFFF", relief="flat",
            font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        tk.Button(
            bar, text="📊 Avant-Métré (.XLSX)",
            command=self._export_avant_metre,
            bg="#7C3AED", fg="#FFFFFF", relief="flat",
            font=("Segoe UI", 9, "bold"), padx=12, pady=4, cursor="hand2",
        ).pack(side="left", padx=(8, 0))

        self.txt_note = tk.Text(self.tab_note, font=("Consolas", 10), bg="#FFFFFF", fg="#0F172A", wrap="none", relief="flat", padx=10, pady=10)
        self.txt_note.pack(fill="both", expand=True)

    def _select_type(self, n: int) -> None:
        self.nb_alveoles_var.set(n)
        # Recommandation PDF : FTP pour Dalot Simple, FP pour Double/Triple
        self.fissuration_var.set("FTP" if n == 1 else "FP")
        if n == 2 and float(self.vars["ouverture"].get() or 1.5) < 1.8:
            self.vars["ouverture"].set("2.00")
            self.vars["ep_tablier"].set("0.25")
            self.vars["ep_radier"].set("0.25")
            self.vars["ep_piedroit_ext"].set("0.25")
            self.vars["ep_piedroit_int"].set("0.25")
        elif n == 3 and float(self.vars["ouverture"].get() or 1.5) < 1.8:
            self.vars["ouverture"].set("2.00")
            self.vars["hauteur"].set("2.00")
            self.vars["ep_tablier"].set("0.30")
            self.vars["ep_radier"].set("0.30")
            self.vars["ep_piedroit_ext"].set("0.30")
            self.vars["ep_piedroit_int"].set("0.30")
        self._update_type_buttons()
        self._run_calculation()

    def _update_type_buttons(self) -> None:
        cur = self.nb_alveoles_var.get()
        for n, btn in self._type_btns.items():
            if n == cur:
                btn.configure(bg=C["accent"], fg="#FFFFFF")
            else:
                btn.configure(bg="#E2E8F0", fg="#334155")

    def _sync_ka_from_phi(self) -> None:
        try:
            import math
            phi = float(self.vars["angle_frottement"].get().replace(",", "."))
            ka = math.tan(math.pi / 4.0 - math.radians(phi) / 2.0) ** 2
            self.vars["ka_manuel"].set(f"{ka:.3f}")
        except Exception:
            pass

    def _collect_params(self) -> Bael91Params:
        def f(k: str) -> float:
            return float(self.vars[k].get().replace(",", "."))

        ka_txt = self.vars["ka_manuel"].get().strip().replace(",", ".")
        ka_val = float(ka_txt) if ka_txt else None

        return Bael91Params(
            nb_alveoles=self.nb_alveoles_var.get(),
            ouverture=f("ouverture"),
            hauteur=f("hauteur"),
            ep_tablier=f("ep_tablier"),
            ep_radier=f("ep_radier"),
            ep_piedroit_ext=f("ep_piedroit_ext"),
            ep_piedroit_int=f("ep_piedroit_int"),
            hauteur_remblai=f("hauteur_remblai"),
            densite_remblai=f("densite_remblai"),
            angle_frottement=f("angle_frottement"),
            ka_manuel=ka_val,
            surcharge_remblai=f("surcharge_remblai"),
            largeur_roulante=f("largeur_roulante"),
            coeff_bc=f("coeff_bc"),
            coeff_bt=f("coeff_bt"),
            fc28=f("fc28"),
            fe=f("fe"),
            densite_beton=f("densite_beton"),
            enrobage_cm=f("enrobage_cm"),
            fissuration=self.fissuration_var.get(),
            est_biais=bool(self.est_biais_var.get()),
            angle_biais_deg=f("angle_biais_deg"),
            largeur_plateforme=f("largeur_plateforme"),
            sens_ferraillage_biais=self.sens_biais_var.get(),
        )

    def _collect_tetes_params(self) -> TetesParams:
        def f(k: str) -> float:
            return float(self.vars[k].get().replace(",", "."))

        return TetesParams(
            angle_evasement_deg=f("angle_evasement_deg"),
            hauteur_bout_m=f("hauteur_bout_m"),
            pente_talus=f("pente_talus"),
            ep_mur_aile=f("ep_mur_aile"),
            larg_semelle=f("larg_semelle"),
            larg_patin=f("larg_patin"),
            ep_semelle=f("ep_semelle"),
            ep_mur_front=f("ep_mur_front"),
            rehausse_front=f("rehausse_front"),
            prof_parafouille=f("prof_parafouille"),
            ep_parafouille=f("ep_parafouille"),
            sigma_sol_adm_mpa=f("sigma_sol_adm_mpa"),
        )

    def _run_calculation(self) -> None:
        try:
            p = self._collect_params()
            pt = self._collect_tetes_params()
            res, tetes_res, src = run_bael91_remote(p, pt)
            self.last_result = res
            self.last_tetes_result = tetes_res
            if hasattr(self, "lbl_cloud_src"):
                self.lbl_cloud_src.configure(
                    text="☁️ Serveur Cloud Render" if src == "cloud" else "💻 Calcul Local (Repli)",
                    fg="#4ADE80" if src == "cloud" else "#FBBF24",
                )
        except Exception as exc:
            messagebox.showerror("Erreur de saisie", f"Vérifiez les valeurs saisies :\n{exc}")
            return

        # Update sketch
        stype = {1: StructureType.SIMPLE, 2: StructureType.DOUBLE, 3: StructureType.TRIPLE}[p.nb_alveoles]
        self.sketch.update_sketch(
            stype,
            {
                "ouverture": p.ouverture,
                "gabarit": p.hauteur,
                "epaisseurs_cadre": [p.ep_tablier],
                "hauteurs_remblai": [p.hauteur_remblai],
                "plate_forme": p.largeur_roulante,
            },
            earth_pressure={
                "sigma1": res.sigma1_terres,
                "sigma2": res.sigma2_terres,
                "ka": res.ka,
            },
        )

        # Update KPIs
        self.kpi_labels["norme"].configure(text=f"{p.fissuration}  |  σs_adm = {res.sigma_s_adm:.1f} MPa")
        self.kpi_labels["convoi"].configure(text=f"Système {res.convoi_defavorable} (q = {max(res.q_bc, res.q_bt):.2f} t/m²)")
        self.kpi_labels["ka"].configure(text=f"Ka = {res.ka:.3f} | σ1={res.sigma1_terres:.2f} → σ2={res.sigma2_terres:.2f} t/m²")
        m_max = max((s.moment_ser for s in res.sections), default=0.0)
        as_max = max((s.as_ret for s in res.sections), default=0.0)
        self.kpi_labels["m_max"].configure(text=f"{m_max:.3f} t.m/ml")
        self.kpi_labels["as_max"].configure(text=f"{as_max:.2f} cm²/ml")

        # Update Ferraillage table
        for item in self.tree_ferr.get_children():
            self.tree_ferr.delete(item)
        for s in res.sections:
            self.tree_ferr.insert("", "end", values=(
                s.ensemble, s.lieu, f"{s.moment_ser:.3f}", f"{s.effort_normal:.3f}",
                f"{s.as_calc:.2f}", f"{s.as_min:.2f}", f"{s.as_ret:.2f}",
                s.choix_texte, f"{s.sigma_bc_calc:.2f}"
            ))

        # Update Efforts table
        for item in self.tree_eff.get_children():
            self.tree_eff.delete(item)
        self.tree_eff.insert("", "end", values=("Poussée des terres extrémités — σ1 (haut piédroit)", f"{res.sigma1_terres:.3f}", "t/m²"))
        self.tree_eff.insert("", "end", values=("Poussée des terres extrémités — σ2 (bas piédroit)", f"{res.sigma2_terres:.3f}", "t/m²"))
        self.tree_eff.insert("", "end", values=("Poussée surcharge remblai — σ_surch", f"{res.sigma_surch_terres:.3f}", "t/m²"))
        for k, v in res.combinaison_moments.items():
            self.tree_eff.insert("", "end", values=(f"Moment fléchissant — {k}", f"{v:.3f}", "t.m/ml"))
        for k, v in res.combinaison_efforts.items():
            self.tree_eff.insert("", "end", values=(f"Effort normal — {k}", f"{v:.3f}", "t/ml"))

        # Update Note de calcul
        self.txt_note.delete("1.0", "end")
        self.txt_note.insert("1.0", res.note_calcul)

        # Update Têtes Amont & Aval tab
        stat_txt = "VÉRIFIÉ ✅" if tetes_res.stabilite_ok else "NON VÉRIFIÉ ⚠️ (augmenter larg_semelle)"
        self.lbl_tetes_stab.configure(
            text=(
                f"Murs en aile (H_max = {tetes_res.h_mur_max:.2f} m, L_aile = {tetes_res.longueur_aile:.2f} m)  |  "
                f"Fr = {tetes_res.coeff_renversement:.2f} (≥1.50)  |  "
                f"Fg = {tetes_res.coeff_glissement:.2f} (≥1.50)  |  "
                f"σ_max = {tetes_res.sigma_sol_max_mpa:.3f} MPa (≤ {pt.sigma_sol_adm_mpa:.2f})  →  {stat_txt}"
            ),
            bg="#ECFDF5" if tetes_res.stabilite_ok else "#FEF2F2",
            fg="#166534" if tetes_res.stabilite_ok else "#991B1B",
        )
        for item in self.tree_tetes.get_children():
            self.tree_tetes.delete(item)
        for s in tetes_res.sections:
            self.tree_tetes.insert("", "end", values=(
                s.ensemble,
                s.lieu,
                f"{s.moment_ser:.3f}",
                f"{s.effort_normal:.3f}",
                f"{s.as_calc:.2f}",
                f"{s.as_min:.2f}",
                f"{s.as_ret:.2f}",
                s.choix_texte,
                f"{s.sigma_bc_calc:.2f}",
            ))
        self.txt_tetes_note.delete("1.0", "end")
        self.txt_tetes_note.insert("1.0", tetes_res.note_calcul)
        self.tetes_sketch.update_sketch(p, pt, tetes_res)
        self.biais_sketch.update_sketch(res)

    def _set_sketch_mode(self, mode: str) -> None:
        if mode == self._sketch_mode:
            return
        self._sketch_mode = mode
        self.sketch.pack_forget()
        self.tetes_sketch.pack_forget()
        self.biais_sketch.pack_forget()
        self.btn_mode_dalot.configure(bg="#334155", fg="#E2E8F0")
        self.btn_mode_tetes.configure(bg="#334155", fg="#E2E8F0")
        self.btn_mode_biais.configure(bg="#334155", fg="#E2E8F0")

        if mode == "tetes":
            self.tetes_sketch.pack(fill="both", expand=True)
            self.lbl_sketch_title.configure(text="  SCHÉMA PARAMÉTRIQUE — TÊTES AMONT & AVAL (PLAN + COUPES)")
            self.btn_mode_tetes.configure(bg="#2563EB", fg="#FFFFFF")
            self._refresh_tetes_sketch_live()
        elif mode == "biais":
            self.biais_sketch.pack(fill="both", expand=True)
            self.lbl_sketch_title.configure(text="  VUE EN PLAN PARAMÉTRIQUE — DALOT BIAIS (α / φ, BISEAUX, ANGLES OBTUS)")
            self.btn_mode_biais.configure(bg="#0D9488", fg="#FFFFFF")
            self.biais_sketch.update_sketch(self.last_result)
        else:
            self.sketch.pack(fill="both", expand=True)
            self.lbl_sketch_title.configure(text="  SCHÉMA TRANSVERSAL & COTATION")
            self.btn_mode_dalot.configure(bg="#2563EB", fg="#FFFFFF")

    def _on_tab_changed(self, _event=None) -> None:
        tab_id = self.notebook.select()
        if tab_id == str(self.tab_tetes):
            self._set_sketch_mode("tetes")
        elif tab_id == str(self.tab_ferraillage):
            self._set_sketch_mode("dalot")

    def _refresh_tetes_sketch_live(self) -> None:
        try:
            pd = self._collect_params()
            pt = self._collect_tetes_params()
            self.tetes_sketch.update_sketch(pd, pt, self.last_tetes_result)
        except Exception:
            pass

    def _open_vue_3d(self) -> None:
        if not self.last_result:
            return
        Dalot3DViewerWindow(self, self.last_result, tetes_res=self.last_tetes_result)

    def _export_avant_metre(self) -> None:
        if not self.last_result:
            return
        p = self.last_result.params
        default_name = f"AVANT_METRE_DALOT_{p.nb_alveoles}x{p.ouverture:.2f}x{p.hauteur:.2f}.xlsx"
        path = filedialog.asksaveasfilename(
            defaultextension=".xlsx",
            filetypes=[("Classeur Excel", "*.xlsx"), ("Tous les fichiers", "*.*")],
            initialfile=default_name,
        )
        if path:
            export_avant_metre_xlsx(self.last_result, Path(path), tetes_res=self.last_tetes_result)
            messagebox.showinfo(
                "Avant-Métré généré",
                f"Le bordereau d'avant-métré (Aciers avec schémas + Béton/Coffrage) a été enregistré :\n{path}",
            )

    def _export_plan_dxf(self) -> None:
        if not self.last_result:
            return
        p = self.last_result.params
        default_name = f"PLAN_BA_DALOT_{p.nb_alveoles}x{p.ouverture:.2f}x{p.hauteur:.2f}.dxf"
        path = filedialog.asksaveasfilename(
            defaultextension=".dxf",
            filetypes=[("Plan AutoCAD DXF", "*.dxf"), ("Tous les fichiers", "*.*")],
            initialfile=default_name,
        )
        if path:
            export_bael91_dxf(self.last_result, Path(path), tetes_res=self.last_tetes_result)
            messagebox.showinfo(
                "Plan DXF généré",
                f"Le plan d'exécution Béton Armé a été enregistré :\n{path}\n\n"
                "Vous pouvez l'ouvrir directement dans AutoCAD, ZWCAD, BricsCAD ou LibreCAD\n"
                "(et l'enregistrer en .DWG si souhaité).",
            )

    def _export_note_txt(self) -> None:
        if not self.last_result:
            return
        path = filedialog.asksaveasfilename(
            defaultextension=".txt",
            filetypes=[("Fichier texte", "*.txt")],
            initialfile="NOTE_CALCUL_BAEL91.txt",
        )
        if path:
            Path(path).write_text(self.last_result.note_calcul, encoding="utf-8")
            messagebox.showinfo("Export réussi", "La note de calcul BAEL 91 a été enregistrée.")

    def _handle_switch_norm(self) -> None:
        self.destroy()
        if self.on_switch_norm:
            self.on_switch_norm()
