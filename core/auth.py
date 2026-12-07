"""Authentification Firebase (Email/Password) et gestion de licence unique liée à l'empreinte PC (HWID) via Firestore REST API."""

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import platform
import socket
import subprocess
from typing import Any, Dict, Optional
import urllib.error
import urllib.request


# Configuration Firebase encodée (projet cad90-4c1f6)
_K = 0x5A
_API_KEY_ENC = [27, 19, 32, 59, 9, 35, 25, 50, 21, 61, 19, 28, 3, 52, 119, 50, 16, 3, 47, 10, 47, 109, 16, 22, 98, 46, 98, 63, 119, 3, 61, 17, 8, 99, 13, 5, 22, 46, 41]
_PROJ_ID_ENC = [57, 59, 62, 99, 106, 119, 110, 57, 107, 60, 108]


def _dec(arr: list[int]) -> str:
    return bytes(b ^ _K for b in arr).decode("ascii")


def get_machine_hwid() -> str:
    """Calcule une empreinte matérielle unique et stable pour ce PC Windows."""
    parts = []

    # 1. MachineGuid du registre Windows (stable même après redémarrage)
    try:
        import winreg
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\Microsoft\Cryptography",
            0,
            winreg.KEY_READ | winreg.KEY_WOW64_64KEY,
        ) as key:
            guid, _ = winreg.QueryValueEx(key, "MachineGuid")
            if guid:
                parts.append(str(guid).strip())
    except Exception:
        pass

    # 2. UUID carte mère (WMIC / PowerShell)
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        out = subprocess.check_output(
            ["powershell", "-NoProfile", "-Command", "(Get-CimInstance Win32_ComputerSystemProduct).UUID"],
            startupinfo=si,
            timeout=4,
            text=True,
        ).strip()
        if out and "FFFFFF" not in out:
            parts.append(out)
    except Exception:
        pass

    if not parts:
        parts.append(platform.node() or "UNKNOWN-PC")

    raw = "|".join(parts).encode("utf-8")
    digest = hashlib.sha256(raw).hexdigest().upper()
    # Format lisible : XXXX-XXXX-XXXX-XXXX-XXXX
    return "-".join(digest[i:i + 4] for i in range(0, 20, 4))


@dataclass
class LicenseSession:
    uid: str
    email: str
    id_token: str
    hwid: str
    pc_name: str
    activated_at: str


class AuthError(Exception):
    """Erreur d'authentification ou de vérification de licence."""


def _http_json(url: str, method: str = "GET", body: Optional[Dict[str, Any]] = None, token: Optional[str] = None) -> Dict[str, Any]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        raw_err = exc.read().decode("utf-8", errors="replace")
        try:
            err_json = json.loads(raw_err)
            msg = err_json.get("error", {}).get("message", raw_err)
        except Exception:
            msg = raw_err
        raise AuthError(f"HTTP {exc.code}: {msg}") from exc
    except Exception as exc:
        raise AuthError(f"Erreur réseau : {exc}") from exc


def _translate_firebase_error(raw: str) -> str:
    up = raw.upper()
    if "INVALID_LOGIN_CREDENTIALS" in up or "INVALID_PASSWORD" in up or "EMAIL_NOT_FOUND" in up:
        return "Email ou mot de passe incorrect."
    if "INVALID_EMAIL" in up:
        return "Adresse email invalide."
    if "USER_DISABLED" in up:
        return "Ce compte client a été désactivé par l'administrateur."
    if "TOO_MANY_ATTEMPTS_TRY_LATER" in up:
        return "Trop de tentatives. Veuillez réessayer dans quelques minutes."
    if "PERMISSION_DENIED" in up:
        return "Accès Firestore refusé. Vérifiez les règles de sécurité Firebase."
    return raw


class FirebaseLicenseClient:
    """Gère la connexion Email/Mot de passe et le verrouillage HWID dans Firestore."""

    def __init__(self) -> None:
        self.api_key = _dec(_API_KEY_ENC)
        self.project_id = _dec(_PROJ_ID_ENC)

    def authenticate_and_verify(self, email: str, password: str) -> LicenseSession:
        email = email.strip()
        if not email or not password:
            raise AuthError("Veuillez saisir votre email et votre mot de passe.")

        # 1. Authentification Firebase Email / Password
        auth_url = f"https://identitytoolkit.googleapis.com/v1/accounts:signInWithPassword?key={self.api_key}"
        try:
            auth_res = _http_json(
                auth_url,
                method="POST",
                body={"email": email, "password": password, "returnSecureToken": True},
            )
        except AuthError as exc:
            raise AuthError(_translate_firebase_error(str(exc))) from exc

        uid = auth_res["localId"]
        id_token = auth_res["idToken"]
        user_email = auth_res.get("email", email)

        # 2. Empreinte matérielle de ce PC
        current_hwid = get_machine_hwid()
        pc_name = socket.gethostname() or platform.node()
        now_iso = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

        # 3. Lecture du document de licence dans Firestore : licenses/{uid}
        doc_url = (
            f"https://firestore.googleapis.com/v1/projects/{self.project_id}"
            f"/databases/(default)/documents/licenses/{uid}"
        )

        doc_exists = True
        try:
            doc = _http_json(doc_url, method="GET", token=id_token)
        except AuthError as exc:
            if "HTTP 404" in str(exc):
                doc_exists = False
                doc = {}
            else:
                raise AuthError(_translate_firebase_error(str(exc))) from exc

        if not doc_exists:
            # Première connexion : création automatique de la licence liée à ce PC
            payload = {
                "fields": {
                    "email": {"stringValue": user_email},
                    "hwid": {"stringValue": current_hwid},
                    "pc_name": {"stringValue": pc_name},
                    "active": {"booleanValue": True},
                    "activated_at": {"stringValue": now_iso},
                }
            }
            try:
                _http_json(doc_url, method="PATCH", body=payload, token=id_token)
            except AuthError as exc:
                raise AuthError(_translate_firebase_error(str(exc))) from exc

            return LicenseSession(
                uid=uid,
                email=user_email,
                id_token=id_token,
                hwid=current_hwid,
                pc_name=pc_name,
                activated_at=now_iso,
            )

        # Connexions suivantes : vérification stricte
        fields = doc.get("fields", {})
        is_active = fields.get("active", {}).get("booleanValue", True)
        if not is_active:
            raise AuthError("Votre licence a été suspendue. Contactez l'administrateur.")

        stored_hwid = fields.get("hwid", {}).get("stringValue", "").strip()
        activated_at = fields.get("activated_at", {}).get("stringValue", now_iso)

        if not stored_hwid:
            # L'admin a réinitialisé le HWID dans Firebase pour autoriser un changement de PC
            patch_url = f"{doc_url}?updateMask.fieldPaths=hwid&updateMask.fieldPaths=pc_name&updateMask.fieldPaths=activated_at"
            payload = {
                "fields": {
                    "hwid": {"stringValue": current_hwid},
                    "pc_name": {"stringValue": pc_name},
                    "activated_at": {"stringValue": now_iso},
                }
            }
            _http_json(patch_url, method="PATCH", body=payload, token=id_token)
            stored_hwid = current_hwid

        if stored_hwid != current_hwid:
            raise AuthError(
                "Licence refusée : ce compte est déjà activé sur un autre ordinateur.\n"
                f"Empreinte de ce poste : {current_hwid}"
            )

        return LicenseSession(
            uid=uid,
            email=user_email,
            id_token=id_token,
            hwid=current_hwid,
            pc_name=pc_name,
            activated_at=activated_at,
        )
