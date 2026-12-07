"""API REST pour l'exécution sécurisée et isolée des moteurs de calcul CAD90 sous Render (Wine64)."""

from dataclasses import asdict, fields
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import tempfile
from typing import Any, Dict, Optional
import urllib.error
import urllib.request
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from core.auth import _API_KEY_ENC, _PROJ_ID_ENC, _dec
from core.models import StructureType
from core.generator import DataFileGenerator
from core.runner import EngineRunner
from core.bael91_engine import Bael91Engine, Bael91Params
from core.tetes_engine import TetesEngine, TetesParams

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


# ---------------------------------------------------------------------------
# Intégration Paiement Whop + Création automatique de compte Firebase Auth
# ---------------------------------------------------------------------------
_WHOP_API_KEY = os.environ.get(
    "WHOP_API_KEY",
    "apik_IOfgEHS4PM67F_C8379597_C_9d322c7cc50f746526dc69dbae9b74d429e719fb1199d12b26c7e4d22ef3a3",
)
_WHOP_VARIANT_ID = os.environ.get("WHOP_VARIANT_ID", "plan_9ME3VwaL8eeip")
_PENDING_WHOP_CHECKOUTS: Dict[str, Dict[str, str]] = {}
_ACTIVATED_PAYMENTS: set[str] = set()


class WhopCheckoutRequest(BaseModel):
    email: str
    password: str
    redirect_origin: Optional[str] = None


class WhopActivateRequest(BaseModel):
    email: Optional[str] = None
    password: Optional[str] = None
    checkout_id: Optional[str] = None
    payment_id: Optional[str] = None


def _whop_http(path: str, method: str = "GET", body: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    url = f"https://api.whop.com/api/v1{path}"
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {
        "Authorization": f"Bearer {_WHOP_API_KEY}",
        "Content-Type": "application/json",
        "User-Agent": "CAD90Pro/2.0",
    }
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        raise HTTPException(status_code=502, detail=f"Erreur Whop ({exc.code}): {err_body}")


def _firebase_http(url: str, method: str = "POST", body: Optional[Dict[str, Any]] = None, token: Optional[str] = None) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="replace")
        try:
            err_msg = json.loads(err_body).get("error", {}).get("message", err_body)
        except Exception:
            err_msg = err_body
        raise HTTPException(status_code=400, detail=f"Erreur Firebase : {err_msg}")


@app.post("/api/whop/create-checkout")
def whop_create_checkout(req: WhopCheckoutRequest):
    """Crée une session de paiement Whop pour activer ensuite le compte Firebase."""
    email = req.email.strip().lower()
    password = req.password
    if "@" not in email or "." not in email.split("@")[-1]:
        raise HTTPException(status_code=400, detail="Adresse email invalide.")
    if len(password) < 6:
        raise HTTPException(status_code=400, detail="Le mot de passe doit contenir au moins 6 caractères.")

    allowed_origins = ("https://cad90-4c1f6.web.app", "https://cad90pro.com", "https://www.cad90pro.com")
    origin = (req.redirect_origin or "").rstrip("/")
    if origin not in allowed_origins:
        origin = "https://cad90-4c1f6.web.app"

    whop_res = _whop_http(
        "/checkout_configurations",
        method="POST",
        body={
            "variant_id": _WHOP_VARIANT_ID,
            "redirect_url": f"{origin}/?whop_checkout=1",
            "metadata": {"cad90_email": email},
        },
    )
    checkout_id = whop_res.get("id", "")
    purchase_url = whop_res.get("purchase_url", "")
    if not checkout_id or not purchase_url:
        raise HTTPException(status_code=502, detail="Impossible de générer le lien de paiement Whop.")

    _PENDING_WHOP_CHECKOUTS[checkout_id] = {"email": email, "password": password}
    return {"checkout_id": checkout_id, "purchase_url": purchase_url}


@app.post("/api/whop/verify-and-activate")
def whop_verify_and_activate(req: WhopActivateRequest):
    """Vérifie le paiement Whop côté serveur puis crée le compte Email/Password dans Firebase."""
    checkout_id = (req.checkout_id or "").strip()
    payment_id = (req.payment_id or "").strip()
    pending = _PENDING_WHOP_CHECKOUTS.get(checkout_id, {})
    email = (req.email or pending.get("email") or "").strip().lower()
    password = req.password or pending.get("password") or ""

    if "@" not in email or len(password) < 6:
        raise HTTPException(
            status_code=400,
            detail="Email ou mot de passe manquant (minimum 6 caractères requis).",
        )

    matched_payment: Optional[Dict[str, Any]] = None
    if payment_id:
        try:
            p = _whop_http(f"/payments/{payment_id}")
            if p.get("status") == "paid" and p.get("substatus") == "succeeded":
                matched_payment = p
        except HTTPException:
            pass

    if matched_payment is None:
        recent = _whop_http("/payments?first=20")
        for p in recent.get("data", []):
            if p.get("status") != "paid" or p.get("substatus") != "succeeded":
                continue
            meta_email = str((p.get("metadata") or {}).get("cad90_email") or "").strip().lower()
            user_email = str((p.get("user") or {}).get("email") or "").strip().lower()
            p_checkout = str(p.get("checkout_configuration_id") or "")
            if (
                (payment_id and p.get("id") == payment_id)
                or (checkout_id and p_checkout == checkout_id)
                or (meta_email and meta_email == email)
                or (user_email and user_email == email)
            ):
                matched_payment = p
                break

    if matched_payment is None:
        raise HTTPException(
            status_code=402,
            detail="Paiement Whop non encore confirmé pour cet email. Finalisez le paiement puis réessayez.",
        )

    pid = str(matched_payment.get("id") or "")
    if pid in _ACTIVATED_PAYMENTS:
        return {
            "success": True,
            "email": email,
            "payment_id": pid,
            "message": "Ce paiement a déjà activé votre compte CAD90Pro.",
        }

    fb_key = _dec(_API_KEY_ENC)
    fb_proj = _dec(_PROJ_ID_ENC)
    signup_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signUp?key={fb_key}"
    auth_res = _firebase_http(
        signup_url,
        method="POST",
        body={"email": email, "password": password, "returnSecureToken": True},
    )
    uid = auth_res["localId"]
    id_token = auth_res["idToken"]
    now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

    doc_url = (
        f"https://firestore.googleapis.com/v1/projects/{fb_proj}"
        f"/databases/(default)/documents/licenses/{uid}"
    )
    _firebase_http(
        doc_url,
        method="PATCH",
        token=id_token,
        body={
            "fields": {
                "email": {"stringValue": email},
                "hwid": {"stringValue": ""},
                "pc_name": {"stringValue": ""},
                "active": {"booleanValue": True},
                "plan": {"stringValue": "unlimited_1pc"},
                "whop_payment_id": {"stringValue": pid},
                "activated_at": {"stringValue": now_iso},
            }
        },
    )

    if pid:
        _ACTIVATED_PAYMENTS.add(pid)
    _PENDING_WHOP_CHECKOUTS.pop(checkout_id, None)

    return {
        "success": True,
        "email": email,
        "payment_id": pid,
        "message": "Paiement confirmé ! Votre compte CAD90Pro est créé et activé dans Firebase.",
    }
