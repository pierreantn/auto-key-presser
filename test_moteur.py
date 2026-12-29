import _winapi
import json
import os
import tempfile
import unittest
from dataclasses import asdict
from pathlib import Path

from moteur import (Action, ArretAuto, Planificateur, DUREE_MAX, DUREE_MIN, charger_config, config_defaut, format_duree,
                    parse_duree, pas_appuis, pas_duree, sauver_config, touche_pydirectinput)


class TestDurees(unittest.TestCase):
    def test_parse(self):
        for txt, s in [("30", 30), ("30s", 30), ("2m", 120), ("2 min", 120), ("1:30", 90),
                       ("1h30", 5400), ("1:00:00", 3600), ("0.5", 0.5), ("0,5", 0.5), ("1,5m", 90), (" 2 MIN ", 120)]:
            self.assertEqual(parse_duree(txt), s, txt)

    def test_affichage_relisible(self):  # ce que l'app affiche doit pouvoir être modifié puis relu
        for s in (0.5, 30, 60, 90, 100, 3600, 5400, 5445, 7205, DUREE_MAX):
            self.assertEqual(parse_duree(format_duree(s)), s)
        self.assertEqual(parse_duree("1 min 40"), 100)
        self.assertEqual(pas_duree(DUREE_MAX, 1), DUREE_MAX)

    def test_parse_invalide(self):
        for txt in ["", "abc", "-5", "0", "0.05", "1:75"]:
            self.assertIsNone(parse_duree(txt), txt)

    def test_parse_trop_grand(self):
        self.assertIsNone(parse_duree("9" * 400))  # float -> inf
        self.assertIsNone(parse_duree("200h"))
        self.assertEqual(parse_duree("168h"), 604800)

    def test_format(self):
        for s, txt in [(0.5, "0.5 s"), (30, "30 s"), (120, "2 min"), (150, "2 min 30"),
                       (3600, "1 h"), (5400, "1 h 30")]:
            self.assertEqual(format_duree(s), txt)

    def test_pas(self):
        self.assertEqual(pas_duree(5, +1), 6)
        self.assertEqual(pas_duree(30, +1), 35)
        self.assertEqual(pas_duree(120, +1), 150)
        self.assertEqual(pas_duree(600, +1), 660)
        self.assertEqual(pas_duree(1, -1), DUREE_MIN)
        self.assertEqual(pas_appuis(5, +1), 6)
        self.assertEqual(pas_appuis(100, +1), 110)
        self.assertEqual(pas_appuis(1, -1), 1)

    def test_pas_descendant(self):
        self.assertEqual(pas_duree(10, -1), 9)
        self.assertEqual(pas_duree(60, -1), 55)
        self.assertEqual(pas_duree(600, -1), 570)
        self.assertEqual(pas_appuis(101, -1), 100)
        self.assertEqual(pas_appuis(100, -1), 99)


def A(lib, interv, dec=0.0, actif=True):
    return Action("touche", lib.lower(), lib, interv, dec, actif)


class TestPlanificateur(unittest.TestCase):
    def mk(self, actions, arret=None):
        self.t, self.sent = [0.0], []
        self.p = Planificateur(actions, arret or ArretAuto(), lambda a: self.sent.append(a.libelle),
                               lambda: self.t[0])
        return self.p

    def tick_a(self, *instants):
        for i in instants:
            self.t[0] = i
            self.p.tick()

    def test_intervalles_et_decalage(self):
        p = self.mk([A("Z", 240), A("S", 240, 120)])
        p.demarrer()
        self.tick_a(0, 120, 240, 360)
        self.assertEqual(self.sent, ["Z", "S", "Z", "S"])

    def test_simultanes_dans_l_ordre(self):
        p = self.mk([A("A", 10), A("B", 10)])
        p.demarrer()
        self.tick_a(0)
        self.assertEqual(self.sent, ["A", "B"])

    def test_pause_ne_rattrape_pas(self):
        p = self.mk([A("Z", 10)])
        p.demarrer()
        p.tick()
        self.t[0] = 5
        p.pause()
        self.t[0] = 1000
        p.reprendre()
        p.tick()
        self.assertEqual(self.sent, ["Z"])
        self.assertEqual(p.restant(0), 5)
        self.tick_a(1005)
        self.assertEqual(self.sent, ["Z", "Z"])
        self.assertEqual(p.ecoule(), 10)

    def test_reprendre_modifiee(self):
        acts = [A("Z", 10)]
        p = self.mk(acts)
        p.demarrer()
        p.tick()
        self.t[0] = 5
        p.pause()
        acts[0].intervalle = 60
        self.t[0] = 7
        p.reprendre({0})
        self.assertEqual(p.restant(0), 60)

    def test_active_pendant_pause(self):
        acts = [A("Z", 10), A("S", 10, 3, actif=False)]
        p = self.mk(acts)
        p.demarrer()
        self.assertIsNone(p.restant(1))
        p.pause()
        acts[1].actif = True
        p.reprendre({1})
        self.assertEqual(p.restant(1), 3)

    def test_aucune_action_active(self):
        for acts in ([], [A("Z", 1, actif=False)]):
            p = self.mk(acts)
            p.demarrer()
            self.tick_a(*range(0, 101, 10))
            self.assertEqual(self.sent, [])
            self.assertEqual(p.etat, "en_cours")

    def test_arret_appuis(self):
        p = self.mk([A("A", 1)], ArretAuto(appuis_actif=True, appuis=3))
        p.demarrer()
        self.tick_a(*range(11))
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(p.etat, "pret")

    def test_arret_duree(self):
        p = self.mk([A("A", 1)], ArretAuto(duree_actif=True, duree=2.5))
        p.demarrer()
        self.tick_a(0, 1, 2)
        self.assertEqual(p.etat, "en_cours")
        self.tick_a(3)
        self.assertEqual(len(self.sent), 3)
        self.assertEqual(p.etat, "pret")

    def test_restant_inactive(self):
        p = self.mk([A("A", 1, actif=False)])
        self.assertIsNone(p.restant(0))
        p.demarrer()
        self.assertIsNone(p.restant(0))

    def test_ecoule_apres_stop(self):
        p = self.mk([A("A", 1)])
        self.assertEqual(p.ecoule(), 0)
        p.demarrer()
        self.t[0] = 4
        p.arreter()
        self.t[0] = 9
        self.assertEqual((p.etat, p.ecoule()), ("pret", 4))
        self.assertIsNone(p.restant(0))


class TestTouches(unittest.TestCase):
    def test_scan_azerty(self):  # Z physique sur AZERTY = scan 17 = 'w' de pydirectinput
        self.assertEqual(touche_pydirectinput(17, "z"), "w")

    def test_scan_qwerty(self):
        self.assertEqual(touche_pydirectinput(31, "s"), "s")

    def test_espace(self):
        self.assertEqual(touche_pydirectinput(57, "space"), "space")

    def test_fleche(self):
        for code, noms, attendu in ((72, ("up", "haut"), "up"), (75, ("left", "gauche"), "left"),
                                    (77, ("right", "droite"), "right"), (80, ("down", "bas"), "down")):
            for nom in noms:  # nom donné par Windows anglais, puis français
                self.assertEqual(touche_pydirectinput(code, nom), attendu)

    def test_etendue_non_prise_en_charge(self):  # Suppr/Fin/Impr. écran : faux scan code avec pydirectinput
        for code, nom in ((83, "delete"), (83, "suppr"), (55, "print screen"), (55, "impr.ecran"), (79, "fin"),
                          (29, "right ctrl"), (29, "ctrl droite"), (56, "alt gr"), (56, "alt droite")):
            self.assertIsNone(touche_pydirectinput(code, nom), nom)
        self.assertEqual(touche_pydirectinput(29, "ctrl"), "ctrl")
        self.assertEqual(touche_pydirectinput(56, "alt"), "alt")

    def test_pave_numerique(self):  # numpad 8 (Verr. num) n'est pas la flèche haut
        self.assertIsNone(touche_pydirectinput(72, "8", True))
        self.assertIsNone(touche_pydirectinput(72, "up", True))
        self.assertIsNone(touche_pydirectinput(53, "/", True))
        self.assertIsNone(touche_pydirectinput(28, "enter", True))
        self.assertEqual(touche_pydirectinput(28, "enter"), "enter")

    def test_inconnue(self):
        self.assertIsNone(touche_pydirectinput(999, "truc"))


class TestConfig(unittest.TestCase):
    def test_aller_retour(self):
        actions = [A("Z", 60, 5), Action("clic", "left", "Clic G", 2.5, 5.0, False)]
        arret = ArretAuto(duree_actif=True, duree=90.0, appuis_actif=True, appuis=7)
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "sous" / "config.json"  # dossier parent inexistant
            sauver_config(chemin, actions, arret)
            self.assertEqual(charger_config(chemin), (actions, arret))

    def test_config_absente(self):
        with tempfile.TemporaryDirectory() as dossier:
            self.assertEqual(charger_config(Path(dossier) / "config.json"), config_defaut())

    def test_config_corrompue(self):
        cas = ["{pas du json", json.dumps({"arret": {}}), json.dumps({"actions": [{"type": "touche"}], "arret": {}}),
               json.dumps({"actions": [], "arret": {"inconnu": 1}})]
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "config.json"
            for contenu in cas:
                chemin.write_text(contenu, encoding="utf-8")
                self.assertEqual(charger_config(chemin), config_defaut(), contenu)

    def test_config_valeurs_invalides(self):
        def modif(sect, cle, val):
            d = {"actions": [asdict(a) for a in config_defaut()[0]], "arret": asdict(ArretAuto())}
            if sect == "action":
                d["actions"][0][cle] = val
            elif sect == "arret":
                d["arret"][cle] = val
            else:  # racine
                d[cle] = val
            return json.dumps(d)

        cas = [
            ("racine", "actions", {}), ("racine", "actions", "texte"),
            ("action", "type", "autre"), ("action", "valeur", 5), ("action", "libelle", None),
            ("action", "intervalle", "abc"), ("action", "intervalle", 0), ("action", "intervalle", -5),
            ("action", "intervalle", None), ("action", "intervalle", True), ("action", "intervalle", float("nan")),
            ("action", "decalage", "x"), ("action", "decalage", -1), ("action", "decalage", None),
            ("action", "actif", "oui"), ("action", "valeur", "inconnue"), ("action", "valeur", "f6"),
            ("arret", "duree", "x"), ("arret", "duree", 0), ("arret", "duree", True),
            ("arret", "duree_actif", "oui"), ("arret", "appuis", 0), ("arret", "appuis", 2.5),
            ("arret", "appuis", True), ("arret", "appuis", "x"), ("arret", "appuis_actif", 1),
        ]
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "config.json"
            for sect, cle, val in cas:
                with self.subTest(sect=sect, cle=cle, val=val):
                    chemin.write_text(modif(sect, cle, val), encoding="utf-8")
                    self.assertEqual(charger_config(chemin), config_defaut())

    def test_config_piegee(self):  # chargée par une app admin : rien d'autre que ce que l'interface sait produire
        cas = [
            [Action("clic", "x", "Clic", 1.0)],
            [Action("touche", "rm -rf", "X", 1.0)],
            [A("Z", 1, 0.0), A("S", 1, 0.5)],  # délais de départ différents : suite de touches programmée
        ]
        with tempfile.TemporaryDirectory() as dossier:
            chemin = Path(dossier) / "config.json"
            for actions in cas:
                with self.subTest(actions=actions):
                    chemin.write_text(json.dumps({"actions": [asdict(a) for a in actions],
                                                  "arret": asdict(ArretAuto())}), encoding="utf-8")
                    self.assertEqual(charger_config(chemin), config_defaut())

    @unittest.skipUnless(hasattr(_winapi, "CreateJunction"), "Windows seulement")
    def test_dossier_jonction(self):  # dossier remplacé par une jonction vers un autre dossier : ni lu ni écrit
        with tempfile.TemporaryDirectory() as dossier:
            cible, lien = Path(dossier) / "cible", Path(dossier) / "AutoKeyPresser"
            cible.mkdir()
            _winapi.CreateJunction(str(cible), str(lien))
            sauver_config(cible / "config.json", [A("S", 9)], ArretAuto())
            self.assertEqual(charger_config(lien / "config.json"), config_defaut())
            sauver_config(lien / "config.json", [A("Q", 3)], ArretAuto())
            self.assertEqual(charger_config(cible / "config.json")[0], [A("S", 9)])  # pas écrasé

    def test_tmp_preexistant(self):  # un .tmp déjà là (ex. lien vers un autre fichier) n'est pas écrit à travers
        with tempfile.TemporaryDirectory() as dossier:
            chemin, autre = Path(dossier) / "config.json", Path(dossier) / "autre.txt"
            autre.write_text("intact", encoding="utf-8")
            try:
                os.link(autre, chemin.with_name("config.json.tmp"))
            except OSError:
                self.skipTest("liens physiques indisponibles")
            sauver_config(chemin, [A("S", 9)], ArretAuto())
            self.assertEqual(autre.read_text(encoding="utf-8"), "intact")
            self.assertEqual(charger_config(chemin)[0], [A("S", 9)])

    def test_defaut(self):
        actions, arret = config_defaut()
        self.assertEqual(actions, [Action("touche", "w", "Z", 120.0, 0.0)])
        self.assertEqual(arret, ArretAuto())
        self.assertFalse(arret.duree_actif)
        self.assertFalse(arret.appuis_actif)


if __name__ == "__main__":
    unittest.main()
