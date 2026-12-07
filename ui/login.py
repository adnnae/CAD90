"""Fenêtre de connexion Firebase & vérification d'empreinte matérielle (HWID) pour CAD90Pro."""

import json
import os
from pathlib import Path
import threading
import tkinter as tk
from typing import Optional

from core.auth import AuthError, FirebaseLicenseClient, LicenseSession, get_machine_hwid

_C = {
    "bg":         "#F8FAFC",
    "header_bg":  "#1E3A5F",
    "accent":     "#2563EB",
    "accent_hov": "#1D4ED8",
    "panel":      "#FFFFFF",
    "border":     "#CBD5E1",
    "text":       "#0F172A",
    "text2":      "#475569",
    "text3":      "#64748B",
    "danger":     "#DC2626",
    "success":    "#16A34A",
}


def _prefs_path() -> Path:
    base = Path(os.environ.get("APPDATA", Path.home())) / "CAD90Pro"
    return base / "client_prefs.json"


class LoginWindow(tk.Tk):
    """Écran de connexion obligatoire avant d'accéder à l'interface de calcul."""

    def __init__(self) -> None:
        super().__init__()
        self.title("CAD90Pro — Connexion & Licence")
        self.geometry("460x470")
        self.resizable(False, False)
        self.configure(bg=_C["bg"])
        try:
            import sys
            base_dir = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent.parent))
            ico = base_dir / "config" / "cad90.ico"
            if ico.is_file():
                self.iconbitmap(str(ico))
        except Exception:
            pass

        self.session: Optional[LicenseSession] = None
        self._client = FirebaseLicenseClient()
        self._hwid = get_machine_hwid()
        self._busy = False

        self._center_window(460, 470)
        self._build_ui()
        self._load_saved_email()

    def _center_window(self, w: int, h: int) -> None:
        self.update_idletasks()
        sw = self.winfo_screenwidth()
        sh = self.winfo_screenheight()
        x = (sw - w) // 2
        y = (sh - h) // 2
        self.geometry(f"{w}x{h}+{x}+{y}")

    def _build_ui(self) -> None:
        # Bandeau supérieur bleu marine
        tk.Frame(self, bg=_C["accent"], height=3).pack(fill=tk.X)
        hdr = tk.Frame(self, bg=_C["header_bg"], height=76)
        hdr.pack(fill=tk.X)
        hdr.pack_propagate(False)

        title_row = tk.Frame(hdr, bg=_C["header_bg"])
        title_row.pack(anchor=tk.W, padx=24, pady=(16, 2))
        tk.Label(title_row, text="CAD90", bg=_C["header_bg"], fg="#FFFFFF", font=("Segoe UI", 18, "bold")).pack(side=tk.LEFT)
        tk.Label(title_row, text="Pro", bg=_C["header_bg"], fg="#93C5FD", font=("Segoe UI", 18, "bold")).pack(side=tk.LEFT)
        tk.Label(title_row, text=" v2 ", bg=_C["accent"], fg="#FFFFFF", font=("Segoe UI", 8, "bold")).pack(side=tk.LEFT, padx=(8, 0), pady=(4, 0))

        tk.Label(
            hdr,
            text="Authentification client & activation de licence unique",
            bg=_C["header_bg"],
            fg="#93C5FD",
            font=("Segoe UI", 9),
        ).pack(anchor=tk.W, padx=24)

        # Carte centrale
        card = tk.Frame(self, bg=_C["panel"], highlightbackground=_C["border"], highlightthickness=1)
        card.pack(fill=tk.BOTH, expand=True, padx=24, pady=20)

        # Email
        tk.Label(card, text="Adresse email", bg=_C["panel"], fg=_C["text"], font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, padx=22, pady=(20, 4))
        self.var_email = tk.StringVar()
        self.ent_email = tk.Entry(
            card, textvariable=self.var_email, font=("Segoe UI", 10),
            bg="#FFFFFF", fg=_C["text"], relief=tk.SOLID, bd=1,
        )
        self.ent_email.pack(fill=tk.X, padx=22, ipady=6)

        # Mot de passe
        tk.Label(card, text="Mot de passe", bg=_C["panel"], fg=_C["text"], font=("Segoe UI", 9, "bold")).pack(anchor=tk.W, padx=22, pady=(14, 4))
        self.var_pwd = tk.StringVar()
        self.ent_pwd = tk.Entry(
            card, textvariable=self.var_pwd, show="•", font=("Segoe UI", 10),
            bg="#FFFFFF", fg=_C["text"], relief=tk.SOLID, bd=1,
        )
        self.ent_pwd.pack(fill=tk.X, padx=22, ipady=6)
        self.ent_pwd.bind("<Return>", lambda _e: self._on_login())

        # Option afficher mot de passe
        self.var_show = tk.BooleanVar(value=False)
        tk.Checkbutton(
            card, text="Afficher le mot de passe", variable=self.var_show,
            command=self._toggle_pwd, bg=_C["panel"], fg=_C["text2"],
            activebackground=_C["panel"], font=("Segoe UI", 8),
        ).pack(anchor=tk.W, padx=20, pady=(6, 0))

        # Zone de message d'erreur / statut
        self.lbl_msg = tk.Label(
            card, text="", bg=_C["panel"], fg=_C["danger"],
            font=("Segoe UI", 8, "bold"), wraplength=365, justify=tk.LEFT,
        )
        self.lbl_msg.pack(fill=tk.X, padx=22, pady=(10, 6))

        # Bouton connexion
        self.btn_login = tk.Button(
            card, text="Se connecter et vérifier la licence",
            bg=_C["accent"], fg="#FFFFFF", activebackground=_C["accent_hov"],
            activeforeground="#FFFFFF", font=("Segoe UI", 10, "bold"),
            relief=tk.FLAT, cursor="hand2", command=self._on_login,
        )
        self.btn_login.pack(fill=tk.X, padx=22, ipady=8, pady=(4, 14))

        # Pied de carte : Empreinte matérielle PC
        tk.Label(
            card,
            text=f"Empreinte matérielle (HWID) : {self._hwid}",
            bg=_C["panel"],
            fg=_C["text3"],
            font=("Consolas", 8),
        ).pack(side=tk.BOTTOM, pady=(0, 12))

    def _toggle_pwd(self) -> None:
        self.ent_pwd.configure(show="" if self.var_show.get() else "•")

    def _load_saved_email(self) -> None:
        try:
            p = _prefs_path()
            if p.is_file():
                data = json.loads(p.read_text(encoding="utf-8"))
                email = data.get("last_email", "")
                if email:
                    self.var_email.set(email)
                    self.ent_pwd.focus_set()
                    return
        except Exception:
            pass
        self.ent_email.focus_set()

    def _save_email(self, email: str) -> None:
        try:
            p = _prefs_path()
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(json.dumps({"last_email": email}), encoding="utf-8")
        except Exception:
            pass

    def _on_login(self) -> None:
        if self._busy:
            return
        email = self.var_email.get().strip()
        pwd = self.var_pwd.get()

        self._busy = True
        self.btn_login.configure(state=tk.DISABLED, text="Vérification en cours…")
        self.lbl_msg.configure(text="Connexion au serveur de licences…", fg=_C["text2"])

        def _worker() -> None:
            try:
                sess = self._client.authenticate_and_verify(email, pwd)
                self.after(0, lambda: self._on_success(sess))
            except AuthError as exc:
                msg = str(exc)
                self.after(0, lambda: self._on_failure(msg))
            except Exception as exc:
                msg = f"Erreur inattendue : {exc}"
                self.after(0, lambda: self._on_failure(msg))

        threading.Thread(target=_worker, daemon=True).start()

    def _on_success(self, sess: LicenseSession) -> None:
        self._busy = False
        self._save_email(sess.email)
        self.session = sess
        self.destroy()

    def _on_failure(self, message: str) -> None:
        self._busy = False
        self.btn_login.configure(state=tk.NORMAL, text="Se connecter et vérifier la licence")
        self.lbl_msg.configure(text=message, fg=_C["danger"])
