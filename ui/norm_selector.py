"""Écran de sélection de la norme de calcul après authentification."""

from pathlib import Path
import tkinter as tk
from typing import Optional


class NormSelectorWindow(tk.Tk):
    """Fenêtre de choix entre l'interface classique CCBA 68 / Fascicule 61 et le module BAEL 91."""

    def __init__(self, app_dir: Path, email: str = ""):
        super().__init__()
        self.selected_norm: Optional[str] = None  # "CCBA68" or "BAEL91"

        self.title("CAD90Pro — Choix de la norme de calcul")
        self.geometry("1160x410")
        self.resizable(False, False)
        self.configure(bg="#F8FAFC")

        try:
            ico = app_dir / "config" / "cad90.ico"
            if ico.is_file():
                self.iconbitmap(str(ico))
        except Exception:
            pass

        # Center on screen
        self.update_idletasks()
        x = (self.winfo_screenwidth() - 1160) // 2
        y = (self.winfo_screenheight() - 410) // 2
        self.geometry(f"1160x410+{x}+{y}")

        # Top stripe & header
        tk.Frame(self, bg="#2563EB", height=3).pack(fill="x")
        hdr = tk.Frame(self, bg="#1E3A5F", height=74)
        hdr.pack(fill="x")
        hdr.pack_propagate(False)

        tk.Label(
            hdr, text="CAD90Pro — Sélection du Règlement de Calcul",
            bg="#1E3A5F", fg="#FFFFFF", font=("Segoe UI", 14, "bold"),
        ).pack(anchor="w", padx=20, pady=(12, 2))
        tk.Label(
            hdr, text=f"Connecté : {email}" if email else "Session active",
            bg="#1E3A5F", fg="#93C5FD", font=("Segoe UI", 9),
        ).pack(anchor="w", padx=20)

        # Body
        body = tk.Frame(self, bg="#F8FAFC", padx=24, pady=22)
        body.pack(fill="both", expand=True)

        tk.Label(
            body, text="Choisissez la norme souhaitée pour votre étude :",
            bg="#F8FAFC", fg="#0F172A", font=("Segoe UI", 10, "bold"),
        ).pack(anchor="w", pady=(0, 14))

        cards = tk.Frame(body, bg="#F8FAFC")
        cards.pack(fill="both", expand=True)

        # Card 1: CCBA 68 / Fascicule 61 (Ancienne interface)
        c1 = tk.Frame(cards, bg="#FFFFFF", highlightbackground="#CBD5E1", highlightthickness=1, padx=16, pady=16)
        c1.pack(side="left", fill="both", expand=True, padx=(0, 10))
        tk.Label(c1, text="🏛️  Norme CCBA 68 / Fasc. 61", bg="#FFFFFF", fg="#1E3A5F", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(
            c1,
            text="Interface classique CAD90Pro.\nMoteurs Fortran officiels :\nCASIMPLE • CADOUBLE • CATRIPLE\n(Export PDF & Bordereau Excel)",
            bg="#FFFFFF", fg="#475569", font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w", pady=(8, 16), fill="x")
        tk.Button(
            c1, text="Ouvrir CCBA 68 / Fasc. 61 →",
            command=lambda: self._choose("CCBA68"),
            bg="#1E3A5F", fg="#FFFFFF", activebackground="#162D4C", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 10, "bold"), pady=9, cursor="hand2",
        ).pack(side="bottom", fill="x")

        # Card 2: BAEL 91
        c2 = tk.Frame(cards, bg="#FFFFFF", highlightbackground="#2563EB", highlightthickness=2, padx=16, pady=16)
        c2.pack(side="left", fill="both", expand=True, padx=8)
        tk.Label(c2, text="📐  Norme BAEL 91 (mod. 99)", bg="#FFFFFF", fg="#2563EB", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(
            c2,
            text="Module analytique Dalots Droits.\nDalot Simple (Kleinlogel) &\nDouble / Triple (3 Moments)\nFissuration FTP / FP • Convois Bc, Bt, Br",
            bg="#FFFFFF", fg="#475569", font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w", pady=(8, 16), fill="x")
        tk.Button(
            c2, text="Ouvrir Module BAEL 91 →",
            command=lambda: self._choose("BAEL91"),
            bg="#2563EB", fg="#FFFFFF", activebackground="#1D4ED8", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 10, "bold"), pady=9, cursor="hand2",
        ).pack(side="bottom", fill="x")

        # Card 3: Dalots Biais (BAEL 91)
        c3 = tk.Frame(cards, bg="#FFFFFF", highlightbackground="#0D9488", highlightthickness=2, padx=16, pady=16)
        c3.pack(side="left", fill="both", expand=True, padx=8)
        tk.Label(c3, text="🧭  Dalots Biais (BAEL 91)", bg="#FFFFFF", fg="#0F766E", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(
            c3,
            text="Module Dalots Biais (Simple/Double/Triple).\nAngle / route (α) & écart / normale (φ)\nTorsion, renfort angles obtus & biseaux\nExport Plan DXF Biais, Excel & PDF",
            bg="#FFFFFF", fg="#475569", font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w", pady=(8, 16), fill="x")
        tk.Button(
            c3, text="Ouvrir Dalots Biais →",
            command=lambda: self._choose("BAEL91_BIAIS"),
            bg="#0D9488", fg="#FFFFFF", activebackground="#0F766E", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 10, "bold"), pady=9, cursor="hand2",
        ).pack(side="bottom", fill="x")

        # Card 4: Ouvrages Buses (BAEL 91 / SETRA)
        c4 = tk.Frame(cards, bg="#FFFFFF", highlightbackground="#7C3AED", highlightthickness=2, padx=16, pady=16)
        c4.pack(side="right", fill="both", expand=True, padx=(10, 0))
        tk.Label(c4, text="⭕  Ouvrages Buses (BAEL 91)", bg="#FFFFFF", fg="#6D28D9", font=("Segoe UI", 11, "bold")).pack(anchor="w")
        tk.Label(
            c4,
            text="Buses Circulaires Simple, Double & Triple.\nHydraulique SÉTRA (Q, V≤4m/s, τ≤0.75)\nFerraillage BAEL 91, Vue 3D, DXF & Excel",
            bg="#FFFFFF", fg="#475569", font=("Segoe UI", 9), justify="left",
        ).pack(anchor="w", pady=(8, 16), fill="x")
        tk.Button(
            c4, text="Ouvrir Module Buses →",
            command=lambda: self._choose("BUSE"),
            bg="#7C3AED", fg="#FFFFFF", activebackground="#5B21B6", activeforeground="#FFFFFF",
            relief="flat", font=("Segoe UI", 10, "bold"), pady=9, cursor="hand2",
        ).pack(side="bottom", fill="x")

    def _choose(self, norm: str) -> None:
        self.selected_norm = norm
        self.destroy()
