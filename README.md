# Auto Key Presser

Une petite app Windows qui appuie toute seule sur des touches du clavier ou clique avec la souris, à intervalle régulier, même dans un jeu. Chaque action a son propre intervalle.

**[⬇ Télécharger AutoKeyPresser.exe](https://github.com/pierreantn/auto-key-presser/releases/latest/download/AutoKeyPresser.exe)** (Windows 10 et 11, rien à installer)

## Premier lancement

- Windows demande les droits administrateur : c'est normal. Sans eux, un jeu lancé en administrateur ignorerait les touches envoyées.
- L'exe n'est pas signé : si Windows SmartScreen affiche un avertissement, clique sur « Informations complémentaires » puis « Exécuter quand même ». Windows Defender peut aussi le signaler, car il écoute le clavier pour les raccourcis F6 / F7.

## Utilisation

1. Ajoute tes actions avec **Touche clavier** (clique sur la case de la touche, puis appuie sur la touche voulue) ou **Clic souris** (gauche, droit ou milieu).
2. Pour chaque action, règle **toutes les** : le temps entre deux appuis, par exemple `4 min`, `30 s` ou `1:30`. Minimum 0,1 s.
3. **Premier appui après**, sous la liste : le délai avant le tout premier appui, le même pour toutes les actions.
4. Clique sur **Démarrer** : un compte à rebours de 3 s te laisse le temps de cliquer dans ton jeu.

Autres réglages :

- L'interrupteur d'une ligne la désactive sans la supprimer ; **✕** la supprime.
- **Arrêt automatique** : après une durée, après un nombre total d'appuis, ou les deux (le premier atteint arrête). Les deux coupés = sans fin.
- La **punaise** en haut à droite passe en vue compacte, toujours au-dessus des autres fenêtres : seulement les actions actives et le temps avant leur prochain appui.
- Les intervalles se modifient à l'arrêt ou en pause. Les actions s'ajoutent et se suppriment à l'arrêt.
- Les réglages sont gardés d'une fois sur l'autre dans `%APPDATA%\AutoKeyPresser\config.json`.

## Raccourcis

Ils marchent même quand le jeu est au premier plan.

| Touche | Action |
|---|---|
| **F6** | Démarrer / pause / reprendre |
| **F7** | Stop |

## Limites

- Touches non prises en charge (l'app les refuse) : Suppr, Inser, Début, Fin, Page ↑ / ↓, Alt Gr, Ctrl droit, Impr. écran, chiffres, Entrée et « / » du pavé numérique.
- F6 et F7 sont réservées aux raccourcis.
- La touche choisie est la touche physique : sur un clavier AZERTY, Z envoie bien Z.

## Pour les développeurs

Il faut Python 3 (testé avec 3.13) :

```
pip install -r requirements.txt
python auto_key_presser.py
```

Lance le terminal en administrateur pour que les touches arrivent dans un jeu lancé en administrateur.

- **Construire l'exe** : double-clique sur `build.bat`. Résultat : `dist\AutoKeyPresser.exe`. Place le projet dans un chemin court (ex. `C:\akp`) : un chemin très long fait échouer PyInstaller.
- **Tests** : `python -m unittest test_moteur -v`
- `moteur.py` contient la logique (durées, minuterie, sauvegarde, touches) et `auto_key_presser.py` la fenêtre.
- **Publier une version** : change la version dans `version_info.txt`, puis pousse un tag `vX.Y.Z` du même numéro. GitHub Actions construit l'exe depuis le code, le fait signer, et crée un brouillon de Release à relire et publier.

## Code signing policy

Free code signing provided by [SignPath.io](https://about.signpath.io), certificate by [SignPath Foundation](https://signpath.org)

- Auteur et relecteur (committers and reviewers) : [pierreantn](https://github.com/pierreantn)
- Approbateur des signatures (approvers) : [pierreantn](https://github.com/pierreantn)

Chaque exe publié est construit par GitHub Actions à partir du code de ce dépôt, et chaque signature est approuvée à la main.

## Confidentialité

Ce programme n'envoie aucune information vers d'autres systèmes en réseau, sauf si l'utilisateur ou la personne qui l'installe ou l'utilise le demande expressément.

This program will not transfer any information to other networked systems unless specifically requested by the user or the person installing or operating it.

## Licence

[MIT](LICENSE)
