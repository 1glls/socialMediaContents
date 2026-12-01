"""État de la machine et des outils : mémoire, disque, processeur, Ollama, Claude, YouTube, verrou de veille."""
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

import requests

OLLAMA = "http://localhost:11434"
SECRETS = Path.home() / ".config" / "socialMediaContents"
_cache = {}


def memoire():
    """Mo : total, disponible, utilisé ; swap total et utilisé (depuis /proc/meminfo)."""
    m = {}
    try:
        for ligne in Path("/proc/meminfo").read_text().splitlines():
            k, v = ligne.split(":", 1)
            m[k] = int(v.split()[0]) // 1024
    except (OSError, ValueError):
        return {}
    total, dispo = m.get("MemTotal", 0), m.get("MemAvailable", 0)
    return {"total_mo": total, "disponible_mo": dispo, "utilise_mo": total - dispo,
            "swap_total_mo": m.get("SwapTotal", 0), "swap_utilise_mo": m.get("SwapTotal", 0) - m.get("SwapFree", 0)}


def disque(chemin="."):
    u = shutil.disk_usage(chemin)
    return {"total_go": round(u.total / 1e9, 1), "libre_go": round(u.free / 1e9, 1), "utilise_go": round(u.used / 1e9, 1)}


def processeur():
    try:
        charge = [float(x) for x in Path("/proc/loadavg").read_text().split()[:3]]
    except (OSError, ValueError):
        charge = []
    return {"coeurs": os.cpu_count(), "charge": charge}


def _memo(cle, duree, fn):
    """Résultat gardé `duree` secondes (évite d'interroger Ollama ou systemd à chaque requête)."""
    t, v = _cache.get(cle, (0, None))
    if time.time() - t > duree:
        try:
            v = fn()
        except Exception as e:                       # outil absent ou arrêté : l'interface l'affiche
            v = {"erreur": str(e)[:200]}
        _cache[cle] = (time.time(), v)
    return v


def ollama():
    def lire():
        try:
            tags = requests.get(f"{OLLAMA}/api/tags", timeout=3).json().get("models", [])
            ps = requests.get(f"{OLLAMA}/api/ps", timeout=3).json().get("models", [])
            version = requests.get(f"{OLLAMA}/api/version", timeout=3).json().get("version")
        except requests.RequestException:
            return {"actif": False, "installes": [], "charges": []}
        return {"actif": True, "version": version,
                "installes": [{"nom": m["name"].removesuffix(":latest"), "taille_go": round(m.get("size", 0) / 1e9, 1),
                               "famille": (m.get("details") or {}).get("family"),
                               "parametres": (m.get("details") or {}).get("parameter_size"),
                               "quantification": (m.get("details") or {}).get("quantization_level")} for m in tags],
                "charges": [{"nom": m["name"].removesuffix(":latest"), "memoire_go": round(m.get("size", 0) / 1e9, 1),
                             "contexte": m.get("context_length"), "jusqua": m.get("expires_at")} for m in ps]}
    return _memo("ollama", 5, lire)


def claude():
    def lire():
        from montage.redaction_claude import trouver_claude
        exe = trouver_claude()
        return {"disponible": bool(exe), "chemin": exe or ""}
    return _memo("claude", 300, lire)


def youtube():
    def lire():
        jeton = SECRETS / "token_youtube.json"
        if not jeton.exists():
            return {"connecte": False, "secret": (SECRETS / "client_secret.json").exists()}
        try:
            d = json.loads(jeton.read_text())
        except (OSError, ValueError):
            d = {}
        chaine = {}
        if (SECRETS / "chaine_youtube.json").exists():
            try:
                chaine = json.loads((SECRETS / "chaine_youtube.json").read_text())
            except (OSError, ValueError):
                pass
        return {"connecte": True, "secret": True, "expiration": d.get("expiry"), "renouvelable": bool(d.get("refresh_token")),
                "chaine": chaine.get("titre", ""), "chaine_id": chaine.get("id", "")}
    return _memo("youtube", 60, lire)


def verrou_veille():
    def lire():
        if not shutil.which("systemd-inhibit"):
            return {"disponible": False, "actif": False}
        r = subprocess.run(["systemd-inhibit", "--list", "--no-pager"], capture_output=True, text=True, timeout=5)
        lignes = [l for l in r.stdout.splitlines() if "socialMediaContents" in l]
        return {"disponible": True, "actif": bool(lignes)}
    return _memo("veille", 10, lire)


def stockage():
    def lire():
        from montage import archive
        return archive.etat()
    return _memo("stockage", 15, lire)


def reseau():
    """Adresses pour ouvrir l'interface depuis le GSM : Wi-Fi local et Tailscale (si installé et connecté)."""
    def lire():
        from interface.__main__ import ip_locale
        out = {"wifi": ip_locale(), "tailscale": None, "tailscale_installe": bool(shutil.which("tailscale")), "nom": os.uname().nodename}
        if out["tailscale_installe"]:
            r = subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5)
            out["tailscale"] = r.stdout.strip().splitlines()[0] if r.returncode == 0 and r.stdout.strip() else None
        return out
    return _memo("reseau", 60, lire)


def etat():
    return {"memoire": memoire(), "disque": disque(), "processeur": processeur(), "ollama": ollama(),
            "claude": claude(), "youtube": youtube(), "veille": verrou_veille(), "stockage": stockage(),
            "reseau": reseau(), "t": time.time()}
