# Auto Key Presser

Une petite app Windows qui appuie toute seule sur des touches du clavier (ou clique avec la souris) à intervalle régulier, même dans un jeu. Chaque touche a sa propre durée.

**[⬇ Télécharger AutoKeyPresser.exe](https://github.com/pierreantn/auto-key-presser/releases/latest/download/AutoKeyPresser.exe)** (Windows, rien à installer)

## Installation

1. Télécharge `AutoKeyPresser.exe` depuis la [dernière Release](https://github.com/pierreantn/auto-key-presser/releases/latest) et lance-le. Rien d'autre à installer.
2. Windows demande les droits administrateur : c'est normal. Un jeu lancé en administrateur ignore les touches envoyées par une app qui ne l'est pas.
3. Si Windows affiche un avertissement SmartScreen (l'exe n'est pas signé), clique sur « Informations complémentaires » puis « Exécuter quand même ». Windows Defender peut aussi signaler cet exe non signé (il écoute le clavier et demande les droits administrateur) : à autoriser si tu l'as téléchargé depuis la page Releases de ce dépôt.

## Utilisation

- Chaque ligne est une action avec son interrupteur (actif / inactif).
- **toutes les** : l'intervalle entre deux appuis (ex. 4 min). Minimum 0,1 s.
- **Premier appui après** (sous la liste) : le délai avant le premier appui, le même pour toutes les actions.
- **+ Touche clavier** : ajoute une ligne, clique sur le bouton de la touche puis appuie sur la touche voulue (F6 et F7 sont réservées).
- **+ Clic souris** : ajoute un clic de souris.
- **Arrêt automatique** : au bout d'une durée de fonctionnement, d'un nombre total d'appuis, ou les deux (le premier atteint arrête). Les deux coupés = sans fin.
- **Démarrer** : un compte à rebours de 3 s te laisse le temps de cliquer dans ton jeu.
- **F6** : démarrer / pause / reprendre. **F7** : stop. Ça marche même quand le jeu est au premier plan.
- Les durées se modifient seulement à l'arrêt ou en pause.
- Les réglages sont sauvegardés dans `%APPDATA%\AutoKeyPresser\config.json`.

## Depuis les sources

```
pip install -r requirements.txt
python auto_key_presser.py
```

Lance le terminal en administrateur pour que les touches arrivent dans un jeu admin.

## Construire le .exe

Double-clique sur `build.bat`. Résultat : `dist\AutoKeyPresser.exe`. Clone le projet dans un chemin court (ex. `C:\akp`) : un chemin très long fait échouer PyInstaller.

## Tests

```
python -m unittest test_moteur -v
```
