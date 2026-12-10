# Xbox Recorder — enregistrer sa Xbox avec son PC, sans Elgato

## ⚠️ À savoir d'abord
Le port HDMI de ta carte graphique est une **sortie**, pas une entrée : brancher la Xbox
dessus ne marche pas (aucun programme ne peut changer ça). Sans carte de capture, la seule
façon de récupérer l'image de la Xbox sur le PC, c'est **par le réseau**, avec le
« Jeu à distance » de l'appli Xbox. Ce programme enregistre ensuite cet affichage en
utilisant l'encodeur de ta carte graphique (NVENC / AMF / QuickSync), donc sans ralentir le PC.

Limites : qualité max ~1080p60 (celle du stream Microsoft), légère compression,
et une bonne connexion est nécessaire (idéalement Xbox **et** PC en câble Ethernet).

## Installation (Windows 10/11)
1. **Sur la Xbox** : Paramètres → Appareils et connexions → Fonctionnalités à distance →
   coche *Activer les fonctionnalités à distance*. Mode d'alimentation : *Veille*.
2. **Sur le PC** : installe l'appli **Xbox** (Microsoft Store), connecte-toi avec le même compte,
   puis ta console → *Jeu à distance sur cet appareil*. Mets la fenêtre en **plein écran**.
   (Une manette branchée au PC sert à jouer.)
3. Installe Python 3.10+ (python.org, coche « Add to PATH »), puis dans ce dossier :
   ```
   pip install -r requirements.txt
   winget install Gyan.FFmpeg
   ```
   (ou dépose simplement `ffmpeg.exe` dans ce dossier)

## Utilisation
Double-clic sur **Enregistrer.bat**, ou :
```
python xbox_recorder.py                       # 1080p60, GPU détecté automatiquement
python xbox_recorder.py --bitrate 25M         # meilleure qualité
python xbox_recorder.py --codec hevc          # fichiers plus légers
python xbox_recorder.py --monitor 1           # capturer le 2e écran
python xbox_recorder.py --crop 1920:1080:0:0  # ne garder qu'une zone
python xbox_recorder.py --list                # sorties audio + encodeurs dispo
```
**Entrée** ou **Ctrl+C** pour arrêter. Les vidéos vont dans `Vidéos\XboxRecords`
(format MKV, récupérable même si le PC plante).

Le son enregistré = le son qui sort du PC (donc le jeu). Coupe Discord/notifications
pendant l'enregistrement, ou choisis une autre sortie avec `--speaker`.

## Alternative sans rien installer
La Xbox enregistre elle-même : bouton **Xbox → Capturer** (jusqu'à 1 h sur disque externe),
puis récupère les clips via l'appli Xbox sur PC.
