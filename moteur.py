"""Logique pure de l'app : durées, planification, touches et config."""
import json
import math
import os
import re
import stat
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import pydirectinput

DUREE_MIN = 0.1
DUREE_MAX = 7 * 24 * 3600  # au-delà (ou inf), format_duree et la config JSON cassent
BOUTONS = ("left", "right", "middle")
TOUCHES_RESERVEES = {"f6", "f7"}  # pilotage global (démarrer/pause, stop) : refusées comme touche d'action

_NB = r"(\d+(?:\.\d+)?)"
_FORMATS = [  # (regex, secondes par groupe)
    (r"(\d+):([0-5]?\d):([0-5]?\d)", (3600, 60, 1)),
    (r"(\d+):([0-5]?\d)", (60, 1)),
    (rf"{_NB}h(?:(\d+))?", (3600, 60)),
    (rf"{_NB}(?:min|m)(?:(\d+)s?)?", (60, 1)),
    (rf"{_NB}s?", (1,)),
]


def parse_duree(texte):
    """Texte -> secondes, ou None si invalide, < DUREE_MIN ou > DUREE_MAX (inf compris)."""
    t = re.sub(r"\s+", "", texte.lower()).replace(",", ".")
    for motif, poids in _FORMATS:
        m = re.fullmatch(motif, t)
        if m:
            s = sum(float(g) * p for g, p in zip(m.groups(), poids) if g)
            return s if DUREE_MIN <= s <= DUREE_MAX else None
    return None


def format_duree(secondes):
    if secondes < 60:
        return f"{secondes:g} s"
    s = round(secondes)
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{m} min" + (f" {r:02d}" if r else "")
    if s % 60:
        return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}"
    h, r = divmod(s // 60, 60)
    return f"{h} h" + (f" {r:02d}" if r else "")


def _pas(ref):
    return 1 if ref < 10 else 5 if ref < 60 else 30 if ref < 600 else 60


def pas_duree(secondes, sens):
    """Valeur après un clic sur +/- ; le pas dépend de la valeur avant (+) ou juste en dessous (-)."""
    ref = secondes if sens > 0 else secondes - 1e-9
    return min(DUREE_MAX, max(DUREE_MIN, round(secondes + sens * _pas(ref), 1)))


def pas_appuis(n, sens):
    if sens > 0:
        return n + (1 if n < 100 else 10)
    return max(1, n - 1 if n <= 100 else max(100, n - 10))


# Reconnues par leur scan code : leur nom dépend de la langue de Windows (« haut », « suppr »…).
FLECHES = {72: "up", 75: "left", 77: "right", 80: "down"}  # seules étendues que pydirectinput 1.0.4 envoie correctement
_AUTRES_ETENDUES = (55, 71, 73, 79, 81, 82, 83)  # hors pavé numérique : Impr. écran, Début, Page, Fin, Inser, Suppr
_INVERSE = {}  # scan code -> premier nom de KEYBOARD_MAPPING (les noms partagent parfois un code)
for _nom, _code in pydirectinput.KEYBOARD_MAPPING.items():
    if _nom not in FLECHES.values():  # code 72 etc. : sans flèche, le pavé numérique ne devient pas une flèche
        _INVERSE.setdefault(_code, _nom)


def touche_pydirectinput(scan_code, nom, pave=False):
    """Touche capturée (lib keyboard) -> nom pydirectinput envoyant la même touche physique, ou None."""
    if not pave:
        if scan_code in FLECHES:
            return FLECHES[scan_code]
        # pydirectinput enverrait une autre touche (« . » du pavé pour Suppr, Ctrl gauche pour Ctrl droit...)
        if scan_code in _AUTRES_ETENDUES or (scan_code in (29, 56) and re.search(r"right|droit|alt gr", nom)):
            return None
    if pave and scan_code in (28, 53):  # Entrée / « / » du pavé : pydirectinput enverrait la touche principale
        return None
    if nom not in FLECHES.values() and pydirectinput.KEYBOARD_MAPPING.get(nom) == scan_code:  # 'space' plutôt que ' '
        return nom
    return _INVERSE.get(scan_code)  # sinon (ex. AZERTY : 'z' capturé, code physique de 'w')


@dataclass
class Action:
    type: str  # "touche" | "clic"
    valeur: str  # nom pydirectinput, ou "left"/"right"/"middle"
    libelle: str
    intervalle: float
    decalage: float = 0.0
    actif: bool = True


@dataclass
class ArretAuto:
    duree_actif: bool = False
    duree: float = 3600.0
    appuis_actif: bool = False
    appuis: int = 100


class Planificateur:
    """Moteur sans thread : l'appelant appelle tick() régulièrement (sous verrou)."""

    def __init__(self, actions, arret, envoyer, horloge=time.monotonic):
        self.actions, self.arret, self.envoyer, self.horloge = actions, arret, envoyer, horloge
        self.etat, self.nb_appuis = "pret", 0
        self._prochain = {}  # indice -> instant du prochain envoi (actions actives seulement)
        self._debut = self._t_pause = self._fin = 0.0
        self._cumul_pause = 0.0

    def demarrer(self):
        if self.etat != "pret":
            return
        self._debut = t0 = self.horloge()
        self._cumul_pause, self._fin, self.nb_appuis = 0.0, 0.0, 0
        self._prochain = {i: t0 + a.decalage for i, a in enumerate(self.actions) if a.actif}
        self.etat = "en_cours"

    def pause(self):
        if self.etat == "en_cours":
            self._t_pause, self.etat = self.horloge(), "pause"

    def reprendre(self, modifiees=frozenset()):
        if self.etat != "pause":
            return
        now = self.horloge()
        d = now - self._t_pause
        self._cumul_pause += d
        suivant = {}
        for i, a in enumerate(self.actions):
            if not a.actif:
                continue
            if i in modifiees:
                suivant[i] = now + (a.intervalle if i in self._prochain else a.decalage)
            elif i in self._prochain:
                suivant[i] = self._prochain[i] + d
        self._prochain, self.etat = suivant, "en_cours"

    def arreter(self):
        if self.etat != "pret":
            self._fin = self.ecoule()
            self.etat = "pret"

    def ecoule(self):
        if self.etat == "pret":
            return self._fin
        ref = self._t_pause if self.etat == "pause" else self.horloge()
        return ref - self._debut - self._cumul_pause

    def restant(self, i):
        if self.etat == "pret" or i not in self._prochain or not self.actions[i].actif:
            return None
        ref = self._t_pause if self.etat == "pause" else self.horloge()
        return max(0.0, self._prochain[i] - ref)

    def tick(self):
        if self.etat != "en_cours":
            return
        if self.arret.duree_actif and self.ecoule() >= self.arret.duree:
            return self.arreter()
        now = self.horloge()
        for i, a in enumerate(self.actions):
            if not a.actif or i not in self._prochain or now < self._prochain[i]:
                continue
            self.envoyer(a)
            self.nb_appuis += 1
            suivant = self._prochain[i] + a.intervalle
            self._prochain[i] = suivant if suivant > now else now + a.intervalle
            if self.arret.appuis_actif and self.nb_appuis >= self.arret.appuis:
                return self.arreter()


def chemin_config():
    base = os.environ.get("APPDATA") or Path.home()
    return Path(base) / "AutoKeyPresser" / "config.json"


def config_defaut():
    return ([Action("touche", "w", "Z", 120.0, 0.0)], ArretAuto())


def _nombre(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def _valider(actions, arret):
    """Lève ValueError si un type ou une plage est invalide (sinon l'app plante plus tard dans la boucle)."""
    for a in actions:
        if a.type not in ("touche", "clic") or not isinstance(a.valeur, str) or not isinstance(a.libelle, str):
            raise ValueError("action invalide")
        # l'app tourne en admin et le fichier est modifiable sans droits : seulement ce que l'interface produit
        if a.type == "clic" and a.valeur not in BOUTONS:
            raise ValueError("bouton invalide")
        if a.type == "touche" and (a.valeur not in pydirectinput.KEYBOARD_MAPPING or a.valeur in TOUCHES_RESERVEES):
            raise ValueError("touche invalide")
        if not _nombre(a.intervalle) or a.intervalle < DUREE_MIN:
            raise ValueError("intervalle invalide")
        if not _nombre(a.decalage) or a.decalage < 0:
            raise ValueError("décalage invalide")
        if not isinstance(a.actif, bool):
            raise ValueError("actif invalide")
    if len({a.decalage for a in actions}) > 1:  # délai commun : sinon une suite de touches programmée serait possible
        raise ValueError("délais de départ différents")
    if not isinstance(arret.duree_actif, bool) or not isinstance(arret.appuis_actif, bool):
        raise ValueError("arrêt invalide")
    if not _nombre(arret.duree) or arret.duree < DUREE_MIN:
        raise ValueError("durée d'arrêt invalide")
    if not isinstance(arret.appuis, int) or isinstance(arret.appuis, bool) or arret.appuis < 1:
        raise ValueError("nombre d'appuis invalide")


def _raccourci(chemin):
    """Vrai si le chemin est un lien ou une jonction (un programme sans droits pourrait rediriger l'app admin)."""
    try:
        st = os.lstat(chemin)
    except FileNotFoundError:
        return False
    return stat.S_ISLNK(st.st_mode) or bool(getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT)


def charger_config(chemin):
    try:
        chemin = Path(chemin)
        if _raccourci(chemin.parent) or _raccourci(chemin):
            raise ValueError("dossier ou fichier redirigé")
        data = json.loads(Path(chemin).read_text(encoding="utf-8"))
        if not isinstance(data["actions"], list):
            raise ValueError("actions doit être une liste")
        actions = [Action(**d) for d in data["actions"]]
        arret = ArretAuto(**data["arret"])
        _valider(actions, arret)
        return actions, arret
    except Exception:  # absente, corrompue, champ manquant/inconnu ou valeur invalide : réglages par défaut
        return config_defaut()


def sauver_config(chemin, actions, arret):
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    if _raccourci(chemin.parent):  # dossier redirigé ailleurs : on n'écrit pas (les réglages ne sont pas gardés)
        return
    data = {"actions": [asdict(a) for a in actions], "arret": asdict(arret)}
    tmp = chemin.with_name(chemin.name + ".tmp")  # écriture atomique : pas de config à moitié écrite
    tmp.unlink(missing_ok=True)  # un .tmp déjà là peut être un lien vers un autre fichier : on en crée un neuf
    with open(tmp, "x", encoding="utf-8") as f:
        f.write(json.dumps(data, ensure_ascii=False, indent=2))
    os.replace(tmp, chemin)
