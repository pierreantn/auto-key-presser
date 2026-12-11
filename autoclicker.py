import time
import pydirectinput

# Installation (une seule fois) : pip install pydirectinput
# Lance ce script en administrateur, puis clique dans la fenetre du jeu.
# Arret : Ctrl+C dans la fenetre du script.

pydirectinput.PAUSE = 0

DELAI = 120   # 2 minutes en secondes
ATTENTE_DEPART = 5  # temps pour cliquer dans le jeu

def appuyer(touche):
    pydirectinput.keyDown(touche)
    time.sleep(0.1)
    pydirectinput.keyUp(touche)
    print(f"Touche {touche} envoyee")

print(f"Clique dans le jeu, demarrage dans {ATTENTE_DEPART} secondes...")
time.sleep(ATTENTE_DEPART)

while True:
    appuyer("w")
    time.sleep(DELAI)
    appuyer("s")
    time.sleep(DELAI)