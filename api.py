"""API REST pour l'exécution sécurisée et isolée des moteurs de calcul CAD90 sous Render (Wine64)."""

from dataclasses import asdict, fields
from pathlib import Path
import shutil
import tempfile
from typing import Any, Dict
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.models import StructureType
from core.generator import DataFileGenerator
from core.runner import EngineRunner
from core.bael91_engine import Bael91Engine, Bael91Params
from core.tetes_engine import TetesEngine, TetesParams
from core.buse_engine import BuseEngine, BuseParams

app = FastAPI(
    title="CAD90 Engine Server",
    description="Serveur cloud privé d'exécution des moteurs de calcul patrimoniaux CAD90",
    version="2.0.0",
)

# Autoriser les requêtes cross-origin
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

BASE_DIR = Path(__file__).resolve().parent
BINS_DIR = BASE_DIR / "legacy_bins"

generator = DataFileGenerator()
runner = EngineRunner(BINS_DIR)


class CalculationRequest(BaseModel):
    structure_type: str  # "simple", "double", "triple"
    params: Dict[str, Any]


class CalculationResponse(BaseModel):
    success: bool
    stdout: str
    exit_code: int = 0
    error_message: str = ""
    file_contents: Dict[str, str] = {}


class Bael91Request(BaseModel):
    params: Dict[str, Any]
    tetes_params: Dict[str, Any] = {}


class Bael91Response(BaseModel):
    success: bool
    bael_result: Dict[str, Any] = {}
    tetes_result: Dict[str, Any] = {}
    error_message: str = ""


class BuseRequest(BaseModel):
    params: Dict[str, Any]


class BuseResponse(BaseModel):
    success: bool
    buse_result: Dict[str, Any] = {}
    error_message: str = ""


@app.get("/")
def health_check():
    return {
        "status": "online",
        "service": "CAD90 Calculation Engine Server",
        "engines_available": [
            (BINS_DIR / "CASIMPLE_WIN64.EXE").is_file(),
            (BINS_DIR / "CADOUBLE_WIN64.EXE").is_file(),
            (BINS_DIR / "CATRIPLE_WIN64.EXE").is_file(),
        ],
        "bael91_engine": True,
        "buse_engine": True,
    }


@app.get("/api/debug")
def debug_wine():
    import subprocess
    cmds = [
        ["which", "wine"],
        ["wine", "--version"],
        ["apt-cache", "search", "wine-mono"],
        ["apt-cache", "search", "mono-runtime"],
        ["wine", str(BINS_DIR / "CASIMPLE_WIN64.EXE")],
    ]
    results = {}
    for cmd in cmds:
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
            results[" ".join(cmd)] = {"stdout": r.stdout[:500], "stderr": r.stderr[:500], "code": r.returncode}
        except Exception as e:
            results[" ".join(cmd)] = str(e)
    return results


@app.get("/api/test_run")
def test_wine_run():
    import subprocess
    import os
    from pathlib import Path
    dos_exe = BASE_DIR / "dos_bins" / "CASIMPLE.EXE"
    with tempfile.TemporaryDirectory() as td:
        wd = Path(td)
        shutil.copyfile(dos_exe, wd / "CASIMPLE.EXE")
        from core.models import StructureType, ParameterSchema
        schema = ParameterSchema(BASE_DIR / "config" / "parameters.json")
        p = {fld["id"]: fld.get("default") for sec in schema.sections_for(StructureType.SIMPLE) for fld in sec["fields"]}
        p.update({"nom_fichier": "DALOT01", "hauteurs_remblai": [1.0], "epaisseurs_cadre": [0.20]})
        generator.generate(StructureType.SIMPLE, p, wd)
        (wd / "IN.TXT").write_bytes((b"CDALOT01\r\n 1\r\n" + b"\r\n" * 80))
        (wd / "RUN.BAT").write_text("@echo off\r\nCASIMPLE.EXE < IN.TXT > STDOUT.TXT\r\nexit\r\n", encoding="ascii")
        (wd / "dosbox.conf").write_text("[cpu]\ncycles=max\n[mixer]\nnosound=true\n", encoding="ascii")
        env = dict(os.environ)
        env["SDL_VIDEODRIVER"] = "dummy"
        env["SDL_AUDIODRIVER"] = "dummy"
        timed_out = False
        try:
            subprocess.run(["dosbox", "-conf", str(wd / "dosbox.conf"), str(wd / "RUN.BAT")], cwd=str(wd), env=env, timeout=6, capture_output=True)
        except subprocess.TimeoutExpired:
            timed_out = True
        stdout_txt = (wd / "STDOUT.TXT").read_text(encoding="cp850", errors="replace") if (wd / "STDOUT.TXT").is_file() else ""
        return {
            "timed_out": timed_out,
            "files": [f.name for f in wd.iterdir()],
            "stdout_len": len(stdout_txt),
            "stdout_preview": stdout_txt[:2000],
        }


@app.post("/api/calculate", response_model=CalculationResponse)
def calculate(req: CalculationRequest):
    try:
        st_enum = StructureType(req.structure_type.lower())
    except ValueError:
        raise HTTPException(
            status_code=400,
            detail=f"Type d'ouvrage invalide: {req.structure_type}. Choix valides: simple, double, triple",
        )

    with tempfile.TemporaryDirectory() as tmp_dir:
        work_dir = Path(tmp_dir)
        try:
            # 1. Génération du fichier de données Fortran
            data_file = generator.generate(st_enum, req.params, work_dir)

            # 2. Exécution du moteur sous Wine64
            res = runner.run_engine(st_enum, data_file, work_dir)

            # 3. Récupération des fichiers texte générés
            file_contents: Dict[str, str] = {}
            for f in res.generated_files:
                if f.is_file() and f.suffix.lower() in (".txt", "", ".dat"):
                    try:
                        file_contents[f.name] = f.read_text(encoding="utf-8", errors="replace")
                    except Exception:
                        pass

            return CalculationResponse(
                success=res.success or bool(res.stdout),
                stdout=res.stdout or "",
                exit_code=res.exit_code or 0,
                error_message=res.error_message or "",
                file_contents=file_contents,
            )
        except Exception as exc:
            raise HTTPException(status_code=500, detail=f"Erreur interne de calcul: {exc}")


@app.post("/api/calculate_bael91", response_model=Bael91Response)
def calculate_bael91(req: Bael91Request):
    """Exécute les calculs BAEL 91 (Droit & Biais + Têtes Amont/Aval) côté serveur."""
    try:
        valid_b = {f.name for f in fields(Bael91Params)}
        b_kwargs = {k: v for k, v in req.params.items() if k in valid_b}
        p = Bael91Params(**b_kwargs)

        valid_t = {f.name for f in fields(TetesParams)}
        t_kwargs = {k: v for k, v in req.tetes_params.items() if k in valid_t}
        pt = TetesParams(**t_kwargs)

        res = Bael91Engine.calculer(p)
        tetes_res = TetesEngine.calculer(p, pt)
        return Bael91Response(
            success=True,
            bael_result=asdict(res),
            tetes_result=asdict(tetes_res),
        )
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur interne BAEL 91: {exc}")


@app.post("/api/calculate_buse", response_model=BuseResponse)
def calculate_buse(req: BuseRequest):
    """Exécute les calculs Buse Circulaire (SETRA + BAEL 91) côté serveur."""
    try:
        valid_f = {f.name for f in fields(BuseParams)}
        kwargs = {k: v for k, v in req.params.items() if k in valid_f}
        p = BuseParams(**kwargs)
        res = BuseEngine.calculer(p)
        return BuseResponse(success=True, buse_result=asdict(res))
    except Exception as exc:
        raise HTTPException(status_code=500, detail=f"Erreur interne Buse: {exc}")
