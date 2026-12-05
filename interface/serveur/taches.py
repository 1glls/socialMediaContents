"""File des traitements lancés depuis l'interface : un seul calcul lourd à la fois (RAM), chaque traitement dans son
propre groupe de processus (il continue si l'interface s'arrête), état gardé dans outputs/_interface/taches.json."""
import json
import os
import signal
import subprocess
import threading
import time
import uuid
from pathlib import Path

from . import progres

CODE_ATTENTE = 3          # python -m montage : arrêt volontaire en attente de validation (montage/validation.py)
LOURDS = ("-m montage", "-m decoupage", "essai_pipeline1.py", "banc_agents.py", "essai_themes.py")


def _vivant(pid):
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def _debut_processus(pid):
    """Horodatage du lancement d'un processus (/proc/<pid>/stat, champ 22, en tops d'horloge depuis le démarrage)."""
    try:
        btime = next(int(l.split()[1]) for l in Path("/proc/stat").read_text().splitlines() if l.startswith("btime"))
        champs = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()
        return btime + int(champs[19]) / os.sysconf("SC_CLK_TCK")
    except (OSError, ValueError, StopIteration, IndexError):
        return None


def externes(exclure=()):
    """Calculs lourds hors interface, pour l'affichage : [{pid, commande, debut, video}]."""
    out = []
    for pid, cmd in autres_calculs(exclure):
        mots = cmd.split()
        video = next((Path(m).name for m in mots if m.startswith("outputs/") or m.startswith("data/")), "")
        out.append({"pid": pid, "commande": cmd, "debut": _debut_processus(pid), "video": video})
    return out


def autres_calculs(exclure=()):
    """Calculs lourds lancés hors de l'interface (ligne de commande, notebook...) : [(pid, commande)]."""
    out = []
    for d in Path("/proc").iterdir():
        if not d.name.isdigit() or int(d.name) in exclure:
            continue
        try:
            cmd = (d / "cmdline").read_bytes().replace(b"\0", b" ").decode(errors="replace").strip()
        except OSError:
            continue
        if "python" in cmd and any(x in cmd for x in LOURDS) and "-m interface" not in cmd:
            out.append((int(d.name), cmd[:200]))
    return out


class Gestionnaire:
    def __init__(self, racine="."):
        self.racine = Path(racine).resolve()
        self.dossier = self.racine / "outputs" / "_interface"
        (self.dossier / "taches").mkdir(parents=True, exist_ok=True)
        self.fichier = self.dossier / "taches.json"
        self.verrou = threading.RLock()
        self.procs = {}                                   # id → Popen (traitements lancés par ce serveur)
        self.taches = self._charger()
        self._fil = threading.Thread(target=self._boucle, daemon=True)

    # ------------------------------------------------------------------ état
    def _charger(self):
        try:
            return json.loads(self.fichier.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _sauver(self):
        tmp = self.fichier.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.taches, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(self.fichier)

    def demarrer(self):
        self._fil.start()

    def chemins(self, tid):
        b = self.dossier / "taches" / tid
        return {"journal": str(b) + ".log", "progression": str(b) + ".jsonl", "projets": str(b) + "_projets.json"}

    # ------------------------------------------------------------------ actions
    def creer(self, titre, demande, plan_, estimation):
        tid = time.strftime("%Y%m%d-%H%M%S-") + uuid.uuid4().hex[:4]
        t = {"id": tid, "titre": titre, "demande": demande, "commandes": plan_["commandes"], "sorties": plan_["sorties"],
             "projet": plan_.get("projet"), "estimation": estimation, "etat": "en_attente", "cree": time.time(),
             "debut": None, "fin": None, "index": 0, "pid": None, "code": None, "message": "", **self.chemins(tid)}
        with self.verrou:
            self.taches.append(t)
            self._sauver()
        return t

    def annuler(self, tid):
        with self.verrou:
            t = self.trouver(tid)
            if not t or t["etat"] not in ("en_attente", "en_cours", "a_valider"):
                return t
            if t["etat"] == "en_cours" and t.get("pid"):
                try:
                    os.killpg(t["pid"], signal.SIGTERM)
                except OSError:
                    pass
            t.update(etat="annule", fin=time.time(), message="Annulé depuis l'interface.")
            self._sauver()
            return t

    def reessayer(self, tid):
        """Remet en file un traitement en échec ou arrêté ; il reprend à la commande qui a échoué (index gardé)."""
        with self.verrou:
            t = self.trouver(tid)
            if not t or t["etat"] not in ("echec", "annule"):
                return None
            n = t.get("tentatives", 1) + 1
            t.update(etat="en_attente", debut=None, fin=None, code=None, pid=None, message="", tentatives=n)
            self.taches.remove(t)
            self.taches.append(t)
            try:
                with open(t["journal"], "a", encoding="utf-8") as log:
                    log.write(f"\n--- nouvelle tentative ({n}) ---\n")
            except OSError:
                pass
            self._sauver()
            return t

    def reprendre_validation(self, projet):
        """Remet en file les traitements « à valider » dont la commande en cours porte sur `projet` (outputs/<id>) ;
        renvoie leur nombre. La commande est relancée : les étapes déjà faites sont reprises de leur cache."""
        n = 0
        with self.verrou:
            for t in self.taches:
                if t["etat"] != "a_valider":
                    continue
                argv = t["commandes"][min(t["index"], len(t["commandes"]) - 1)]["argv"]
                if any(str(a).rstrip("/") == projet.rstrip("/") for a in argv):
                    t.update(etat="en_attente", message="Validé : reprise du montage.")
                    n += 1
            if n:
                self._sauver()
        return n

    def en_file(self, projet):
        """Un traitement pas encore fini (en attente, en cours, à valider) porte-t-il sur `projet` (outputs/<id>) ?"""
        return any(t["etat"] in ("en_attente", "en_cours", "a_valider") and any(
            str(a).rstrip("/") == projet.rstrip("/") for c in t["commandes"] for a in c["argv"]) for t in self.taches)

    def en_attente_de_validation(self, projet):
        return any(t["etat"] == "a_valider" and any(str(a).rstrip("/") == projet.rstrip("/")
                   for a in t["commandes"][min(t["index"], len(t["commandes"]) - 1)]["argv"]) for t in self.taches)

    def supprimer(self, tid):
        with self.verrou:
            t = self.trouver(tid)
            if t and t["etat"] not in ("en_cours",):
                self.taches.remove(t)
                self._sauver()
                return True
        return False

    def trouver(self, tid):
        return next((t for t in self.taches if t["id"] == tid), None)

    def liste(self):
        """Traitements, avec l'avancement lu dans leur journal de progression."""
        out = []
        with self.verrou:
            debut = len(self.taches) - 50                 # les 50 dernières, plus toute tâche pas finie (file d'attente)
            for t in (t for i, t in enumerate(self.taches)
                      if i >= debut or t["etat"] in ("en_attente", "en_cours", "a_valider")):
                runs = progres.executions(progres.lire(t["progression"])) if Path(t["progression"]).exists() else []
                out.append({**{k: v for k, v in t.items() if k != "demande"}, "options": (t["demande"] or {}).get("options"),
                            "source": (t["demande"] or {}).get("source"), "executions": runs,
                            "pourcentage": self._pourcentage(t, runs)})
        return out

    def _pourcentage(self, t, runs):
        """Avancement global : commandes finies + fraction de la commande en cours."""
        n = max(1, len(t["commandes"]))
        if t["etat"] == "fini":
            return 100.0
        cour = runs[-1]["pourcentage"] if runs and not runs[-1]["termine"] else 0.0
        faites = min(t["index"], n)
        return round(100.0 * (faites + cour / 100.0) / n, 1)

    def journal(self, tid, lignes=300):
        t = self.trouver(tid)
        if not t:
            return ""
        try:
            with open(t["journal"], "rb") as f:
                f.seek(0, 2)
                taille = f.tell()
                f.seek(max(0, taille - 200_000))
                texte = f.read().decode(errors="replace")
        except OSError:
            return ""
        texte = texte.replace("\r", "\n")                   # barres de progression tqdm
        return "\n".join([l for l in texte.splitlines() if l.strip()][-lignes:])

    # ------------------------------------------------------------------ boucle
    def _boucle(self):
        while True:
            try:
                self._tour()
            except Exception as e:                          # la boucle ne doit jamais s'arrêter
                print("taches :", e)
            time.sleep(2)

    def _tour(self):
        with self.verrou:
            for tid, p in list(self.procs.items()):             # annulés : récupérer le processus terminé
                t = self.trouver(tid)
                if (not t or t["etat"] != "en_cours") and p.poll() is not None:
                    self.procs.pop(tid, None)
            for t in self.taches:
                if t["etat"] == "en_cours":
                    avant = (t["etat"], t["index"])
                    self._suivre(t)
                    if (t["etat"], t["index"]) != avant:        # fin ou commande suivante : à écrire tout de suite
                        self._sauver()
            if any(t["etat"] == "en_cours" for t in self.taches):
                return
            suivante = next((t for t in self.taches if t["etat"] == "en_attente"), None)
            if not suivante:
                return
            autres = autres_calculs()
            if autres:
                suivante["message"] = f"En attente : un autre calcul tourne (pid {autres[0][0]})."
                self._sauver()
                return
            suivante.update(etat="en_cours", debut=time.time(), message="")
            self._lancer(suivante)
            self._sauver()

    def _commande(self, t):
        """Commande d'index t["index"] ; développe « pour chaque projet » avec la liste écrite par le découpage."""
        c = t["commandes"][t["index"]]
        if c.get("pour_chaque_projet"):
            try:
                projets = json.loads(Path(t["projets"]).read_text(encoding="utf-8"))
            except (OSError, ValueError):
                projets = []
            if not projets:
                raise RuntimeError("le découpage n'a produit aucune vidéo à monter")
            nouvelles = [{**c, "argv": [projets_i if a == "{projet}" else a for a in c["argv"]],
                          "pour_chaque_projet": False, "libelle": f"{c['libelle']} · {Path(projets_i).name}"}
                         for projets_i in projets]
            t["commandes"][t["index"]:t["index"] + 1] = nouvelles
            c = nouvelles[0]
        return c["argv"]

    def _lancer(self, t):
        try:
            argv = self._commande(t)
        except RuntimeError as e:
            t.update(etat="echec", fin=time.time(), message=str(e))
            return
        env = {**os.environ, "SMC_PROGRESSION": t["progression"], "SMC_PROJETS": t["projets"], "PYTHONUNBUFFERED": "1"}
        with open(t["journal"], "a", encoding="utf-8") as log:
            log.write(f"\n$ {' '.join(argv)}\n")
            log.flush()
            p = subprocess.Popen(argv, cwd=self.racine, env=env, stdout=log, stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, start_new_session=True)
        self.procs[t["id"]] = p
        t["pid"] = p.pid

    def _suivre(self, t):
        p = self.procs.get(t["id"])
        if p is not None:
            code = p.poll()
            if code is None:
                return
        else:                                               # serveur redémarré : on ne suit plus que le pid
            if _vivant(t.get("pid")):
                return
            runs = progres.executions(progres.lire(t["progression"]))
            code = 0 if runs and runs[-1]["termine"] else 1
        self.procs.pop(t["id"], None)
        if t["etat"] != "en_cours":
            return
        if code == CODE_ATTENTE:                            # le montage attend ta validation : la file continue
            t.update(etat="a_valider", code=code, pid=None,
                     message="En attente de ta validation (thèmes et corrections) : le montage reprendra ensuite.")
            return
        if code != 0:
            t.update(etat="echec", fin=time.time(), code=code,
                     message=f"{t['commandes'][t['index']]['libelle']} : arrêt (code {code}), voir le journal.")
            return
        t["index"] += 1
        if t["index"] >= len(t["commandes"]):
            t.update(etat="fini", fin=time.time(), code=0, pid=None)
        else:
            self._lancer(t)
