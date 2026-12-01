"""Lance l'interface :  python -m interface            (ce PC et le Wi-Fi, avec code d'accès)
                       python -m interface --local    (ce PC seulement)

Ouvre ensuite http://localhost:8765 ; depuis le téléphone, l'adresse affichée et le code d'accès.
"""
import argparse
import socket


def ip_locale():
    """Adresse de ce PC sur le réseau local (pour l'ouvrir depuis le téléphone)."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))                 # aucun paquet envoyé : choisit juste l'interface réseau
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


def main():
    ap = argparse.ArgumentParser(prog="python -m interface", description="Interface graphique de socialMediaContents.")
    ap.add_argument("--local", action="store_true", help="accessible depuis ce PC seulement")
    ap.add_argument("--port", type=int, default=8765)
    a = ap.parse_args()
    import uvicorn
    from .serveur.app import acces, creer_app
    hote = "127.0.0.1" if a.local else "0.0.0.0"
    print(f"\nInterface : http://localhost:{a.port}")
    if not a.local:
        print(f"Depuis le téléphone (même Wi-Fi) : http://{ip_locale()}:{a.port} · code d'accès : {acces()['code']}")
    print("Arrêt : Ctrl+C (les traitements en cours continuent).\n")
    uvicorn.run(creer_app(), host=hote, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
