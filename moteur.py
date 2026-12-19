"""Logique pure de l'app : durées, (plus tard) planification et config."""
import re

DUREE_MIN = 0.1

_NB = r"(\d+(?:\.\d+)?)"
_FORMATS = [  # (regex, secondes par groupe)
    (r"(\d+):([0-5]?\d):([0-5]?\d)", (3600, 60, 1)),
    (r"(\d+):([0-5]?\d)", (60, 1)),
    (rf"{_NB}h(?:(\d+))?", (3600, 60)),
    (rf"{_NB}(?:m|min)", (60,)),
    (rf"{_NB}s?", (1,)),
]


def parse_duree(texte):
    """Texte -> secondes, ou None si invalide ou < DUREE_MIN."""
    t = re.sub(r"\s+", "", texte.lower())
    for motif, poids in _FORMATS:
        m = re.fullmatch(motif, t)
        if m:
            s = sum(float(g) * p for g, p in zip(m.groups(), poids) if g)
            return s if s >= DUREE_MIN else None
    return None


def format_duree(secondes):
    if secondes < 60:
        return f"{secondes:g} s"
    s = round(secondes)
    if s < 3600:
        m, r = divmod(s, 60)
        return f"{m} min" + (f" {r:02d}" if r else "")
    h, r = divmod(s // 60, 60)
    return f"{h} h" + (f" {r:02d}" if r else "")


def _pas(ref):
    return 1 if ref < 10 else 5 if ref < 60 else 30 if ref < 600 else 60


def pas_duree(secondes, sens):
    """Valeur après un clic sur +/- ; le pas dépend de la valeur avant (+) ou juste en dessous (-)."""
    ref = secondes if sens > 0 else secondes - 1e-9
    return max(DUREE_MIN, round(secondes + sens * _pas(ref), 1))


def pas_appuis(n, sens):
    if sens > 0:
        return n + (1 if n < 100 else 10)
    return max(1, n - 1 if n <= 100 else max(100, n - 10))
