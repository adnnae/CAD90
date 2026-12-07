"""Entry point for the Dalot GUI application (supports both source and PyInstaller EXE)."""

from pathlib import Path
import sys

from ui.app import DalotApp
from ui.bael91_app import Bael91App
from ui.buse_app import BuseApp
from ui.login import LoginWindow
from ui.norm_selector import NormSelectorWindow


def _resolve_paths() -> tuple[Path, Path, Path]:
    if getattr(sys, "frozen", False):
        resource_dir = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent))
        exe_dir = Path(sys.executable).resolve().parent
        # Priority: bundled engines inside _MEIPASS first (--onefile), then beside the EXE (--onedir)
        if (resource_dir / "legacy_bins").is_dir():
            bins_dir = resource_dir / "legacy_bins"
        elif (exe_dir / "legacy_bins").is_dir():
            bins_dir = exe_dir / "legacy_bins"
        elif (exe_dir.parent / "legacy_bins").is_dir():
            bins_dir = exe_dir.parent / "legacy_bins"
        else:
            bins_dir = exe_dir
        return resource_dir, bins_dir, exe_dir

    app_dir = Path(__file__).resolve().parent
    # In source mode, also check for a local legacy_bins beside main.py
    local_bins = app_dir / "legacy_bins"
    default_bins = local_bins if local_bins.is_dir() else app_dir.parent / "legacy_bins"
    return app_dir, default_bins, app_dir


def main() -> None:
    login = LoginWindow()
    login.mainloop()
    if not login.session:
        return

    resource_dir, default_bins_dir, work_base_dir = _resolve_paths()
    email = login.session.email

    while True:
        selector = NormSelectorWindow(app_dir=resource_dir, email=email)
        selector.mainloop()
        choice = selector.selected_norm
        if not choice:
            break

        if choice == "CCBA68":
            app = DalotApp(
                app_dir=resource_dir,
                default_bins_dir=default_bins_dir,
                work_base_dir=work_base_dir,
            )
            app.title(f"CAD90Pro — Ponts Cadres en Béton Armé  [{email}]")
            app.mainloop()
            break
        elif choice in ("BAEL91", "BAEL91_BIAIS"):
            switch_requested = {"flag": False}

            def on_switch() -> None:
                switch_requested["flag"] = True

            is_biais = choice == "BAEL91_BIAIS"
            app = Bael91App(
                app_dir=resource_dir,
                user_email=email,
                on_switch_norm=on_switch,
                biais_mode=is_biais,
            )
            tag = "Dalots Biais BAEL 91" if is_biais else "Module BAEL 91"
            app.title(f"CAD90Pro — {tag} (Simple, Double, Triple)  [{email}]")
            app.mainloop()
            if not switch_requested["flag"]:
                break
        elif choice == "BUSE":
            switch_requested = {"flag": False}

            def on_switch_b() -> None:
                switch_requested["flag"] = True

            app = BuseApp(
                app_dir=resource_dir,
                user_email=email,
                on_switch_norm=on_switch_b,
            )
            app.mainloop()
            if not switch_requested["flag"]:
                break


if __name__ == "__main__":
    main()
