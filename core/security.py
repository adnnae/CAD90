"""Module de protection anti-crack, anti-debug et anti-interception pour CAD90Pro."""

import ctypes
import os
import subprocess
import sys
import threading
import time

# Noms de processus d'analyse / reverse-engineering / interception réseau à bloquer
_BLOCKED_TOOLS = frozenset({
    "x64dbg.exe",
    "x32dbg.exe",
    "ollydbg.exe",
    "ida.exe",
    "ida64.exe",
    "idaq.exe",
    "idaq64.exe",
    "cheatengine-x86_64.exe",
    "cheatengine-i386.exe",
    "cheat engine.exe",
    "fiddler.exe",
    "fiddler everywhere.exe",
    "charles.exe",
    "httpdebuggerui.exe",
    "httpdebuggerpro.exe",
    "mitmproxy.exe",
    "mitmdump.exe",
    "mitmweb.exe",
    "wireshark.exe",
    "processhacker.exe",
    "systeminformer.exe",
    "dnspy.exe",
    "ilspy.exe",
    "scylla_x64.exe",
    "scylla_x86.exe",
    "pestudio.exe",
    "die.exe",
})

_WATCHDOG_STARTED = False
_WATCHDOG_LOCK = threading.Lock()


def _is_debugger_attached() -> bool:
    """Détecte un débogueur Python ou natif Windows."""
    if sys.gettrace() is not None:
        return True
    if os.name == "nt":
        try:
            k32 = ctypes.windll.kernel32
            if k32.IsDebuggerPresent():
                return True
            remote_dbg = ctypes.c_int(0)
            proc = k32.GetCurrentProcess()
            if k32.CheckRemoteDebuggerPresent(proc, ctypes.byref(remote_dbg)):
                if remote_dbg.value != 0:
                    return True
        except Exception:
            pass
    return False


def _has_tampered_env() -> bool:
    """Détecte les variables d'environnement d'injection ou d'interception MitM."""
    suspicious_vars = (
        "PYTHONINSPECT",
        "PYTHONBREAKPOINT",
        "SSLKEYLOGFILE",
        "HTTP_PROXY",
        "HTTPS_PROXY",
        "ALL_PROXY",
        "http_proxy",
        "https_proxy",
        "all_proxy",
    )
    for var in suspicious_vars:
        if os.environ.get(var, "").strip():
            return True
    return False


def _has_analysis_process() -> bool:
    """Vérifie si un outil connu de cracking/interception est actif."""
    if os.name != "nt":
        return False
    try:
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0
        out = subprocess.check_output(
            ["tasklist", "/FO", "CSV", "/NH"],
            startupinfo=si,
            timeout=3,
            text=True,
            errors="ignore",
        )
        low = out.lower()
        for tool in _BLOCKED_TOOLS:
            if f'"{tool}"' in low:
                return True
    except Exception:
        pass
    return False


def enforce_runtime_security(check_processes: bool = True) -> None:
    """Vérifie l'intégrité d'exécution et quitte immédiatement en cas de tentative de crack."""
    # En mode source non compilé, on ne bloque pas l'environnement de développement
    if not getattr(sys, "frozen", False):
        return

    if _is_debugger_attached() or _has_tampered_env():
        os._exit(1)

    if check_processes and _has_analysis_process():
        os._exit(1)


def start_security_watchdog() -> None:
    """Lance une surveillance périodique en arrière-plan (anti-attachement tardif)."""
    if not getattr(sys, "frozen", False):
        return

    with _WATCHDOG_LOCK:
        global _WATCHDOG_STARTED
        if _WATCHDOG_STARTED:
            return
        _WATCHDOG_STARTED = True

    def _loop() -> None:
        tick = 0
        while True:
            time.sleep(8)
            tick += 1
            enforce_runtime_security(check_processes=(tick % 2 == 0))

    t = threading.Thread(target=_loop, daemon=True)
    t.start()
