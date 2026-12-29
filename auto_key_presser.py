"""Auto Key Presser : la fenêtre (CustomTkinter). Toute la logique est dans moteur.py."""
import math
import queue
import re
import threading
import time

import customtkinter as ctk
import keyboard
import pydirectinput
from PIL import Image, ImageDraw, ImageFont

from moteur import (TOUCHES_RESERVEES, Action, Planificateur, charger_config, chemin_config,
                    format_duree, parse_duree, pas_appuis, pas_duree, sauver_config, touche_pydirectinput)

pydirectinput.PAUSE = 0
pydirectinput.FAILSAFE = False  # souris dans un coin : ne doit pas lever d'exception dans la boucle
ctk.set_appearance_mode("dark")
ctk.ThemeManager.theme["CTkFont"]["family"] = "Segoe UI"  # Roboto (défaut) n'est pas installée sous Windows

FOND, CARTE, BORD, BARRE = "#1e1f24", "#2a2b31", "#3a3b42", "#16171b"
TEXTE, GRIS, BLEU = "#e8e8ec", "#8a8b93", "#4f7cff"
VERT, VERT_FONCE, ROUGE, ROUGE_FOND, ORANGE = "#2ecc71", "#0d2416", "#ff7a8a", "#3a2328", "#f0a030"
CLICS = {"Clic gauche": "left", "Clic droit": "right", "Clic milieu": "middle"}
LIGNES_VISIBLES, HAUTEUR_LIGNE, LARGEUR_TOUCHE = 5, 52, 96


def envoyer(action):
    """Appelée dans le thread de la boucle : ne touche jamais à l'interface."""
    if action.type == "clic":
        pydirectinput.click(button=action.valeur)
    else:
        try:
            pydirectinput.keyDown(action.valeur)
            time.sleep(0.1)
        finally:  # jamais de touche restée enfoncée dans le jeu
            pydirectinput.keyUp(action.valeur)


def icone(car, couleur, taille=16):
    """Icône de la police Segoe Fluent Icons (celle de la Calculatrice), dessinée dans la couleur du texte."""
    for fichier in ("SegoeIcons.ttf", "segmdl2.ttf"):  # Windows 11, puis Windows 10
        try:
            police = ImageFont.truetype(fichier, 96)
            break
        except OSError:
            continue
    else:  # aucune police d'icônes : bouton sans icône
        return None
    img = Image.new("RGBA", (130, 130))
    ImageDraw.Draw(img).text((10, 10), car, font=police, fill=couleur)
    img = img.crop(img.getbbox())
    return ctk.CTkImage(img, size=(round(taille * img.width / img.height), taille))


def libelle_touche(nom):
    if len(nom) == 1:
        return nom.upper()
    return {"space": "Espace", "enter": "Entrée"}.get(nom, nom.capitalize())


def lire_appuis(texte):
    t = texte.strip()
    return int(t) if t.isdecimal() and int(t) >= 1 else None


def lire_decalage(texte):
    """Comme parse_duree, mais accepte 0 (« 0 », « 0 s », « 0:00 »…)."""
    if texte.strip() and set(re.sub(r"[\s:.hmins]", "", texte.lower())) == {"0"}:
        return 0.0
    return parse_duree(texte)


def pas_decalage(v, sens):
    n = pas_duree(v, sens)
    return 0.0 if sens < 0 and n >= v else n  # pas_duree plafonne à DUREE_MIN ; le décalage, lui, descend à 0


def mmss(secondes):
    s = int(secondes)
    return f"{s // 3600}:{s // 60 % 60:02d}:{s % 60:02d}" if s >= 3600 else f"{s // 60}:{s % 60:02d}"


def poser_etat(widget, etat):
    """configure() redessine tout le widget CTk : ne le faire que si l'état change (sinon l'app saccade)."""
    if widget.cget("state") != etat:
        widget.configure(state=etat)


class Champ(ctk.CTkFrame):
    """Champ − valeur + ; `rappel(v)` renvoie True si la nouvelle valeur est acceptée."""

    def __init__(self, master, valeur, lire, ecrire, pas, rappel, largeur=50):
        super().__init__(master, fg_color=FOND, border_color=BORD, border_width=1, corner_radius=14)
        self.valeur, self.lire, self.ecrire, self.pas, self.rappel = valeur, lire, ecrire, pas, rappel
        bouton = dict(width=22, height=22, corner_radius=11, fg_color="transparent", hover_color=BORD, text_color=GRIS)
        self.moins = ctk.CTkButton(self, text="−", command=lambda: self._poser(self.pas(self.valeur, -1)), **bouton)
        self.entree = ctk.CTkEntry(self, width=largeur, height=24, border_width=0, fg_color=FOND, justify="center",
                                   font=ctk.CTkFont(size=13, weight="bold"))
        self.plus = ctk.CTkButton(self, text="+", command=lambda: self._poser(self.pas(self.valeur, 1)), **bouton)
        for col, (w, px) in enumerate(((self.moins, (4, 0)), (self.entree, 0), (self.plus, (0, 4)))):
            w.grid(row=0, column=col, padx=px, pady=3)  # marge : les coins arrondis du cadre restent visibles
        self.entree.bind("<Return>", self.valider)
        self.entree.bind("<FocusOut>", self.valider)
        self._afficher()

    def _afficher(self):
        etat = self.entree.cget("state")
        self.entree.configure(state="normal")
        self.entree.delete(0, "end")
        self.entree.insert(0, self.ecrire(self.valeur))
        self.entree.configure(state=etat)

    def valider(self, _=None):
        texte = self.entree.get()
        if texte == self.ecrire(self.valeur):
            return  # pas modifié : relire l'affichage arrondi changerait la valeur
        v = self.lire(texte)
        if v is None or v == self.valeur:
            self._afficher()  # saisie invalide : on revient à l'ancienne valeur
        else:
            self._poser(v)

    def _poser(self, v):
        if self.rappel(v):
            self.valeur = v
        self._afficher()

    def activer(self, oui):
        for w in (self.moins, self.entree, self.plus):
            poser_etat(w, "normal" if oui else "disabled")


class App(ctk.CTk):
    def __init__(self):
        super().__init__(fg_color=FOND)
        self.title("Auto Key Presser")
        self.resizable(False, True)
        self.chemin = chemin_config()
        self.actions, self.arret = charger_config(self.chemin)
        # un seul « premier appui après » pour toutes les actions (stocké dans chaque Action.decalage)
        self.decalage = self.actions[0].decalage if self.actions else 0.0
        for a in self.actions:
            a.decalage = self.decalage
        self.verrou = threading.Lock()
        self.envois = queue.Queue()  # envoyés par un thread à part : tick() ne garde pas le verrou 0,1 s par touche
        self.plan = Planificateur(self.actions, self.arret, self.envois.put)
        self.modifiees = set()  # indices édités pendant la pause
        self.lignes, self.capture, self.decompte = [], None, None
        self.message, self.message_fin = "", None
        self._etat_prec, self._mode = "pret", None
        self.compact, self.mini, self.mini_lignes = False, None, []
        self.images = {k: icone(c, coul, t) for k, c, coul, t in (
            ("play", "\uE768", VERT_FONCE, 15), ("pause", "\uE769", VERT_FONCE, 15), ("stop", "\uE71A", ROUGE, 15),
            ("pin", "\uE718", TEXTE, 16), ("unpin", "\uE77A", TEXTE, 16),
            ("clavier", "\uE765", GRIS, 14), ("souris", "\uE962", GRIS, 15))}

        self._construire()
        self.vivant = True
        threading.Thread(target=self._boucle, daemon=True).start()
        threading.Thread(target=self._expedier, daemon=True).start()
        self._raccourci("f6", self._f6)
        self._raccourci("f7", self._stop)
        self.protocol("WM_DELETE_WINDOW", self.fermer)
        self._rafraichir()

    def _raccourci(self, touche, action):
        """Pas add_hotkey : il ignore F6/F7 dès qu'une autre touche est enfoncée, même par l'app elle-même."""
        tenue = False

        def rappel(ev):
            nonlocal tenue
            appui = ev.event_type == keyboard.KEY_DOWN
            if appui and not tenue:  # garder la touche enfoncée répète KEY_DOWN : un seul déclenchement
                self._depuis_thread(action)
            tenue = appui

        keyboard.hook_key(touche, rappel)

    # ---------- construction ----------
    def _titre(self, master, texte):
        ctk.CTkLabel(master, text=texte.upper(), text_color=GRIS, font=ctk.CTkFont(size=11), anchor="w",
                     height=18).pack(fill="x", pady=(10, 4))

    def _construire(self):
        self.tete = ctk.CTkFrame(self, fg_color="transparent")
        self.tete.pack(fill="x", padx=14, pady=(10, 0))
        ctk.CTkLabel(self.tete, text="Auto Key Presser", text_color=TEXTE,
                     font=ctk.CTkFont(size=18, weight="bold")).pack(side="left")
        self.b_pin = ctk.CTkButton(self.tete, text="", image=self.images["pin"], width=34, height=34, corner_radius=10,
                                   fg_color="transparent", hover_color=CARTE, command=self._basculer_compact)
        self.b_pin.pack(side="right")
        self.pad = pad = ctk.CTkFrame(self, fg_color="transparent")
        pad.pack(fill="both", expand=True, padx=14, pady=(4, 14))
        self._titre(pad, "Actions")
        self.liste = ctk.CTkScrollableFrame(pad, fg_color="transparent", width=384,
                                            height=LIGNES_VISIBLES * HAUTEUR_LIGNE)  # hauteur fixe : redimensionner la fenêtre fait tout redessiner
        self.liste.pack(fill="both", expand=True)
        ajout = ctk.CTkFrame(pad, fg_color="transparent")
        ajout.pack(fill="x", pady=(6, 0))
        style = dict(fg_color="transparent", border_width=1, border_color=BORD, text_color=GRIS, hover_color=CARTE,
                     height=34, corner_radius=10)
        self.b_touche = ctk.CTkButton(ajout, text="  Touche clavier", image=self.images["clavier"],
                                      command=self._ajouter_touche, **style)
        self.b_clic = ctk.CTkButton(ajout, text="  Clic souris", image=self.images["souris"],
                                    command=self._ajouter_clic, **style)
        self.b_touche.pack(side="left", expand=True, fill="x", padx=(0, 3))
        self.b_clic.pack(side="left", expand=True, fill="x", padx=(3, 0))
        carte = ctk.CTkFrame(pad, fg_color=CARTE, corner_radius=10)
        carte.pack(fill="x", pady=(6, 0))
        ctk.CTkLabel(carte, text="Premier appui après", text_color=TEXTE,
                     font=ctk.CTkFont(size=12)).pack(side="left", padx=(12, 8), pady=8)
        self.champ_decalage = Champ(carte, self.decalage, lire_decalage, format_duree, pas_decalage,
                                    self._modifier_decalage, largeur=56)
        self.champ_decalage.pack(side="left")

        self._titre(pad, "Arrêt automatique")
        self.arret_widgets = [
            self._ligne_arret(pad, "duree_actif", "duree", format_duree, parse_duree, pas_duree, "de fonctionnement"),
            self._ligne_arret(pad, "appuis_actif", "appuis", str, lire_appuis, pas_appuis, "appuis au total"),
        ]
        ctk.CTkLabel(pad, text="Les deux coupés = sans fin. Les deux actifs = s'arrête au premier atteint.",
                     text_color=GRIS, font=ctk.CTkFont(size=11), wraplength=350, justify="left",
                     anchor="w").pack(fill="x", padx=4)

        boutons = ctk.CTkFrame(pad, fg_color="transparent")
        boutons.pack(fill="x", pady=(16, 0))
        gras = ctk.CTkFont(size=14, weight="bold")
        self.b_go = ctk.CTkButton(boutons, text="  Démarrer", image=self.images["play"], command=self._basculer, fg_color=VERT,
                                  hover_color="#27b463", text_color=VERT_FONCE, height=42, corner_radius=10, font=gras)
        self.b_stop = ctk.CTkButton(boutons, text="  Stop", image=self.images["stop"], command=self._stop, fg_color=ROUGE_FOND,
                                    hover_color="#4a2a31", text_color=ROUGE, text_color_disabled="#7a4a52",
                                    height=42, corner_radius=10, font=gras)
        self.b_go.pack(side="left", expand=True, fill="x", padx=(0, 3))
        self.b_stop.pack(side="left", expand=True, fill="x", padx=(3, 0))

        self.barre = barre = ctk.CTkFrame(self, fg_color=BARRE, corner_radius=0, height=30)
        barre.pack(fill="x", side="bottom")
        petit = ctk.CTkFont(size=11)
        self.point = ctk.CTkLabel(barre, text="●", text_color=GRIS, font=petit, width=10)
        self.point.pack(side="left", padx=(12, 4), pady=4)
        self.statut = ctk.CTkLabel(barre, text="", text_color=GRIS, font=petit, anchor="w")
        self.statut.pack(side="left", fill="x", expand=True)
        self.aide = ctk.CTkLabel(barre, text="", text_color=GRIS, font=petit)
        self.aide.pack(side="right", padx=12)
        barre.pack_configure(before=self.tete)  # la barre d'état reste en bas même si la fenêtre change de hauteur
        self._construire_lignes()

    def _ligne_arret(self, master, cle_actif, cle_val, ecrire, lire, pas, suite):
        carte = ctk.CTkFrame(master, fg_color=CARTE, corner_radius=10)
        carte.pack(fill="x", pady=(0, 6))
        sw = ctk.CTkSwitch(carte, text="", width=36, switch_width=28, switch_height=16, progress_color=BLEU,
                           command=lambda: self._modifier_arret(sw, **{cle_actif: bool(sw.get())}))
        sw.select() if getattr(self.arret, cle_actif) else sw.deselect()
        sw.pack(side="left", padx=(8, 0), pady=8)
        ctk.CTkLabel(carte, text="Après", text_color=TEXTE, font=ctk.CTkFont(size=12)).pack(side="left", padx=(0, 6))
        champ = Champ(carte, getattr(self.arret, cle_val), lire, ecrire, pas,
                      lambda v: self._modifier_arret(None, **{cle_val: v}), largeur=56)
        champ.pack(side="left")
        ctk.CTkLabel(carte, text=suite, text_color=GRIS, font=ctk.CTkFont(size=11)).pack(side="left", padx=6)
        return sw, champ

    # ---------- toujours visible (vue compacte) ----------
    def _basculer_compact(self):
        if self.capture is not None:  # la ligne en cours peut encore changer ou disparaître
            return
        self.compact = not self.compact
        if self.compact:
            self._valider_champs()
            self.pad.pack_forget()
            self.mini = self._construire_mini()
            self.mini.pack(fill="both", expand=True, padx=14, pady=(6, 12), after=self.tete)
        else:
            self.mini.destroy()
            self.mini, self.mini_lignes = None, []
            self.pad.pack(fill="both", expand=True, padx=14, pady=(4, 14), after=self.tete)
        self.wm_geometry("")  # reprend la taille du contenu, même si la fenêtre a été redimensionnée
        self.attributes("-topmost", self.compact)
        self.b_pin.configure(image=self.images["unpin" if self.compact else "pin"])
        self._appliquer_etat(force=True)

    def _construire_mini(self):
        """Vue compacte : seulement les touches actives, leur compte à rebours et les boutons."""
        f = ctk.CTkFrame(self, fg_color="transparent")
        self.mini_lignes = []
        for i, a in enumerate(self.actions):
            if not a.actif:
                continue
            carte = ctk.CTkFrame(f, fg_color=CARTE, corner_radius=10)
            ctk.CTkLabel(carte, text=a.libelle, text_color=TEXTE, anchor="w",
                         font=ctk.CTkFont(size=14, weight="bold")).pack(side="left", padx=12, pady=8)
            dans = ctk.CTkLabel(carte, text="—", text_color=GRIS, font=ctk.CTkFont(size=13))
            dans.pack(side="right", padx=12)
            carte.pack(fill="x", pady=(0, 6))
            self.mini_lignes.append((i, dans))
        if not self.mini_lignes:
            ctk.CTkLabel(f, text="Aucune action active", text_color=GRIS).pack(pady=8)
        boutons = ctk.CTkFrame(f, fg_color="transparent")
        style = dict(text="", height=38, corner_radius=10)
        self.m_go = ctk.CTkButton(boutons, image=self.images["play"], command=self._basculer, fg_color=VERT,
                                  hover_color="#27b463", **style)
        self.m_stop = ctk.CTkButton(boutons, image=self.images["stop"], command=self._stop, fg_color=ROUGE_FOND,
                                    hover_color="#4a2a31", **style)
        self.m_go.pack(side="left", expand=True, fill="x", padx=(0, 3))
        self.m_stop.pack(side="left", expand=True, fill="x", padx=(3, 0))
        boutons.pack(fill="x", pady=(4, 0))
        return f

    def _construire_lignes(self):
        self.lignes = [self._ligne(a) for a in self.actions]
        self._appliquer_etat(force=True)

    def _ligne(self, a):
        """Les rappels retrouvent leur indice au moment du clic : ajouter ou supprimer ne reconstruit rien."""
        ligne = {}
        i = lambda: next(k for k, l in enumerate(self.lignes) if l is ligne)  # noqa: E731
        petit = ctk.CTkFont(size=11)
        carte = ctk.CTkFrame(self.liste, fg_color=CARTE, corner_radius=10)
        carte.grid_columnconfigure(4, weight=1, minsize=46)  # même largeur de colonnes pour toutes les lignes
        sw = ctk.CTkSwitch(carte, text="", width=36, switch_width=28, switch_height=16, progress_color=BLEU,
                           command=lambda: self._basculer_ligne(i(), sw))
        sw.select() if a.actif else sw.deselect()
        sw.grid(row=0, column=0, padx=(8, 0), pady=8)
        if a.type == "clic":
            libelles = list(CLICS)
            touche = ctk.CTkOptionMenu(carte, values=libelles, width=LARGEUR_TOUCHE, height=28, dynamic_resizing=False,
                                       fg_color=FOND, button_color=FOND,
                                       button_hover_color=BORD, corner_radius=10,
                                       font=ctk.CTkFont(size=12, weight="bold"),
                                       command=lambda lib: self._choisir_clic(i(), lib))
            touche.set(a.libelle if a.libelle in CLICS else libelles[0])
        else:
            touche = ctk.CTkButton(carte, text=a.libelle, width=LARGEUR_TOUCHE, height=28, fg_color=FOND, border_width=1,
                                   border_color=BORD, hover_color=BORD, corner_radius=10,
                                   font=ctk.CTkFont(size=13, weight="bold"), command=lambda: self._capturer(i()))
        touche.grid(row=0, column=1, padx=4)
        ctk.CTkLabel(carte, text="toutes\nles", text_color=GRIS, font=petit, justify="right").grid(row=0, column=2)
        intervalle = Champ(carte, a.intervalle, parse_duree, format_duree, pas_duree,
                           lambda v: self._modifier(i(), intervalle=v))
        intervalle.grid(row=0, column=3, padx=4)
        dans = ctk.CTkLabel(carte, text="—", text_color=TEXTE, font=petit, width=46, justify="right")
        dans.grid(row=0, column=4, sticky="e")
        suppr = ctk.CTkButton(carte, text="✕", width=22, height=22, fg_color="transparent", hover_color=BORD,
                              text_color="#888", command=lambda: self._supprimer(i()))
        suppr.grid(row=0, column=5, padx=(2, 6))
        carte.pack(fill="x", pady=(0, 6))  # placée une fois remplie : un seul redessin au lieu d'un par widget
        ligne.update(switch=sw, touche=touche, champs=(intervalle,), dans=dans, suppr=suppr, cadres=(carte,))
        return ligne

    def _retirer_ligne(self, i):
        with self.verrou:
            del self.actions[i]
        for w in self.lignes.pop(i)["cadres"]:
            w.destroy()
        self._appliquer_etat(force=True)

    def _nouvelle_ligne(self, a):
        with self.verrou:
            self.actions.append(a)
        self.lignes.append(self._ligne(a))
        self._appliquer_etat(force=True)

    # ---------- édition ----------
    def _editable(self, structure=False):
        if self.capture is not None or self.decompte is not None:
            return False
        return self.plan.etat == "pret" if structure else self.plan.etat in ("pret", "pause")

    def _modifier(self, i, **champs):
        if not self._editable():
            return False
        with self.verrou:
            for k, v in champs.items():
                setattr(self.actions[i], k, v)
            if self.plan.etat == "pause":
                self.modifiees.add(i)
        self._sauver()
        return True

    def _modifier_decalage(self, v):
        if not self._editable():
            return False
        with self.verrou:
            self.decalage = v
            for a in self.actions:
                a.decalage = v
        self._sauver()
        return True

    def _modifier_arret(self, sw, **champs):
        if not self._editable():
            if sw is not None:  # remettre l'interrupteur comme avant
                sw.select() if not sw.get() else sw.deselect()
            return False
        with self.verrou:
            for k, v in champs.items():
                setattr(self.arret, k, v)
        self._sauver()
        return True

    def _basculer_ligne(self, i, sw):
        if not self._modifier(i, actif=bool(sw.get())):
            sw.select() if not sw.get() else sw.deselect()
        self._griser(i)

    def _griser(self, i):
        touche, couleur = self.lignes[i]["touche"], TEXTE if self.actions[i].actif else GRIS
        if isinstance(touche, ctk.CTkButton) and touche.cget("text_color") != couleur:
            touche.configure(text_color=couleur)

    def _choisir_clic(self, i, lib):
        if not self._modifier(i, valeur=CLICS[lib], libelle=lib):
            self.lignes[i]["touche"].set(self.actions[i].libelle)

    def _supprimer(self, i):
        if self._editable(structure=True):
            self._valider_champs()  # ne pas perdre une saisie sans Entrée
            self._retirer_ligne(i)
            self._sauver()

    def _ajouter_clic(self):
        if self._editable(structure=True):
            self._valider_champs()  # ne pas perdre une saisie sans Entrée
            self._nouvelle_ligne(Action("clic", "left", "Clic gauche", 5.0, self.decalage))
            self._sauver()

    def _ajouter_touche(self):
        if self._editable(structure=True):
            self._valider_champs()  # ne pas perdre une saisie sans Entrée
            self._nouvelle_ligne(Action("touche", "", "?", 60.0, self.decalage))
            self._capturer(len(self.actions) - 1)

    def _capturer(self, i):
        if not self._editable():
            return
        self.capture = i
        self.lignes[i]["touche"].configure(text="…")
        self._msg("Appuie sur une touche… (Échap annule)", None)
        self._appliquer_etat(force=True)
        threading.Thread(target=self._lire_touche, args=(i,), daemon=True).start()

    def _lire_touche(self, i):
        ev = keyboard.read_event()
        while ev.event_type != keyboard.KEY_DOWN:
            ev = keyboard.read_event()
        self._depuis_thread(lambda: self._touche_lue(i, ev))

    def _touche_lue(self, i, ev):
        self.capture = None
        self._msg("")
        a, nom = self.actions[i], (ev.name or "").lower()
        if nom in TOUCHES_RESERVEES:
            self._msg("F6 et F7 sont réservées au pilotage")
        elif nom not in ("esc", "escape"):
            valeur = touche_pydirectinput(ev.scan_code, nom, bool(ev.is_keypad))
            if valeur is None:
                self._msg("Touche non prise en charge")
            else:
                with self.verrou:
                    a.valeur, a.libelle = valeur, libelle_touche(nom)
                    if self.plan.etat == "pause":
                        self.modifiees.add(i)
                self._sauver()
        if not a.valeur:  # nouvelle ligne sans touche choisie : on la retire
            self._retirer_ligne(i)
        else:
            self.lignes[i]["touche"].configure(text=a.libelle)
            self._appliquer_etat(force=True)

    def _sauver(self):
        try:
            sauver_config(self.chemin, [a for a in self.actions if a.valeur], self.arret)
        except OSError:  # fichier verrouillé, disque plein... : ne doit pas bloquer l'app ni sa fermeture
            self._msg("Réglages non enregistrés")

    # ---------- démarrage / pause / stop ----------
    def _depuis_thread(self, f):
        try:
            self.after(0, f)
        except Exception:  # fenêtre déjà fermée (RuntimeError ou TclError)
            pass

    def _valider_champs(self):
        for ligne in self.lignes:
            for c in ligne["champs"]:
                c.valider()
        for _, c in self.arret_widgets:
            c.valider()
        self.champ_decalage.valider()

    def _f6(self):
        if self.capture is not None:
            return
        if self.decompte is not None:
            self.after_cancel(self.decompte)
            self.decompte = None
        self._basculer(immediat=True)

    def _basculer(self, immediat=False):
        if self.capture is not None or self.decompte is not None:
            return
        etat = self.plan.etat
        if etat == "pret":
            self._valider_champs()
            self._demarrer() if immediat else self._decompter(3)
        elif etat == "en_cours":
            with self.verrou:
                self.plan.pause()
            self._vider_envois()
        else:
            self._valider_champs()
            with self.verrou:
                self.plan.reprendre(frozenset(self.modifiees))
            self.modifiees.clear()
        self._afficher()

    def _decompter(self, n):
        if n == 0:
            self.decompte = None
            self._demarrer()
        else:
            self._msg(f"Démarrage dans {n}…", None)
            self.decompte = self.after(1000, self._decompter, n - 1)
        self._afficher()

    def _demarrer(self):
        self._msg("")
        with self.verrou:
            self.plan.demarrer()
        self.modifiees.clear()
        self._etat_prec = self.plan.etat

    def _stop(self):
        if self.decompte is not None:
            self.after_cancel(self.decompte)
            self.decompte = None
            self._msg("")
        with self.verrou:
            self.plan.arreter()
        self._vider_envois()  # Stop : rien ne part après
        self._etat_prec = "pret"  # arrêt manuel : pas de message « Arrêt automatique »
        self._afficher()

    # ---------- boucle et affichage ----------
    def _boucle(self):
        while self.vivant:
            try:
                if self.envois.empty():  # intervalles trop courts pour tout envoyer : ralentir, pas accumuler
                    with self.verrou:
                        self.plan.tick()
            except Exception:  # la boucle doit survivre à un envoi raté (pas d'interface depuis ce thread)
                pass
            time.sleep(0.02)

    def _expedier(self):
        while (a := self.envois.get()) is not None:
            try:
                envoyer(a)
            except Exception:  # un envoi raté ne doit pas arrêter les suivants
                pass

    def _vider_envois(self):
        while not self.envois.empty():
            try:
                self.envois.get_nowait()
            except queue.Empty:
                break

    def _msg(self, texte, duree=3.0):
        self.message = texte
        self.message_fin = None if duree is None else time.monotonic() + duree

    def _rafraichir(self):
        self._afficher()
        self._minuteur = self.after(200, self._rafraichir)

    def _afficher(self):
        with self.verrou:
            etat, nb, ecoule = self.plan.etat, self.plan.nb_appuis, self.plan.ecoule()
            restants = [self.plan.restant(i) for i in range(len(self.actions))]
        if self._etat_prec == "en_cours" and etat == "pret":
            self._msg("Arrêt automatique", None)
        self._etat_prec = etat
        for ligne, a, r in zip(self.lignes, self.actions, restants):
            texte = "off" if not a.actif else "—" if r is None else f"dans\n{mmss(math.ceil(r))}"
            if ligne["dans"].cget("text") != texte:
                ligne["dans"].configure(text=texte)
        for i, dans in self.mini_lignes:
            r = restants[i] if i < len(restants) else None
            texte = "—" if r is None else f"dans {mmss(math.ceil(r))}"
            if dans.cget("text") != texte:
                dans.configure(text=texte)
        if self.message and self.message_fin is not None and time.monotonic() > self.message_fin:
            self.message = ""
        nom = {"pret": "Prêt", "en_cours": "En cours", "pause": "En pause"}[etat]
        self.statut.configure(text=self.message or f"{nom} · {nb} appuis · {mmss(ecoule)}")
        self.point.configure(text_color={"pret": GRIS, "en_cours": VERT, "pause": ORANGE}[etat])
        f6 = {"pret": "F6 démarrer", "en_cours": "F6 pause", "pause": "F6 reprendre"}[etat]
        self.aide.configure(text=f"{f6} · F7 stop")
        self._appliquer_etat()

    def _appliquer_etat(self, force=False):
        mode = (self.plan.etat, self.capture, self.decompte is not None)
        if mode == self._mode and not force:
            return
        self._mode = mode
        # pendant une capture ou le décompte, on ne grise pas tout (sinon toute la fenêtre clignote) :
        # les rappels vérifient déjà _editable() et ignorent les clics
        champs = self.plan.etat in ("pret", "pause")
        structure = self.plan.etat == "pret"
        etat = "normal" if champs else "disabled"
        for i, ligne in enumerate(self.lignes):
            poser_etat(ligne["switch"], etat)
            poser_etat(ligne["touche"], etat)
            for c in ligne["champs"]:
                c.activer(champs)
            poser_etat(ligne["suppr"], "normal" if structure else "disabled")
            self._griser(i)
        for b in (self.b_touche, self.b_clic):
            poser_etat(b, "normal" if structure else "disabled")
        for sw, c in self.arret_widgets:
            poser_etat(sw, etat)
            c.activer(champs)
        self.champ_decalage.activer(champs)
        texte, img = {"pret": ("  Démarrer", "play"), "en_cours": ("  Pause", "pause"),
                      "pause": ("  Reprendre", "play")}[self.plan.etat]
        occupe = self.capture is not None or self.decompte is not None
        if self.b_go.cget("text") != texte:
            self.b_go.configure(text=texte, image=self.images[img])
        poser_etat(self.b_go, "disabled" if occupe else "normal")
        if self.mini is not None:
            self.m_go.configure(image=self.images[img])
            poser_etat(self.m_go, "disabled" if occupe else "normal")
        stop = "normal" if self.plan.etat != "pret" or self.decompte is not None else "disabled"
        poser_etat(self.b_stop, stop)
        if self.mini is not None:
            poser_etat(self.m_stop, stop)

    def fermer(self):
        self._valider_champs()  # saisie en cours sans Entrée : la garder
        self.after_cancel(self._minuteur)
        if self.decompte is not None:
            self.after_cancel(self.decompte)
        with self.verrou:
            self.plan.arreter()
        self.vivant = False
        self._vider_envois()
        self.envois.put(None)
        keyboard.unhook_all()
        self._sauver()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
