# Raccourcis de l'outil : lanceur dans le menu des applications et icône
# sur le bureau (fichiers .desktop).

import os
import subprocess
import sys

from textes import T

NOM_FICHIER = "msfs-addon-linker.desktop"
DOSSIER_OUTIL = os.path.dirname(os.path.abspath(__file__))


def dossier_menu():
    base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, "applications")


def dossier_bureau():
    # Dossier du bureau (« Bureau » en français, « Desktop » en anglais...).
    try:
        sortie = subprocess.run(
            ["xdg-user-dir", "DESKTOP"], capture_output=True, text=True, timeout=5
        ).stdout.strip()
    except (OSError, subprocess.SubprocessError):
        sortie = ""
    if sortie and os.path.realpath(sortie) != os.path.realpath(os.path.expanduser("~")):
        return sortie
    return os.path.expanduser("~/Desktop")


def _chemin(ou):
    return os.path.join(dossier_menu() if ou == "menu" else dossier_bureau(), NOM_FICHIER)


def est_installe(ou):
    # ou = "menu" ou "bureau"
    return os.path.isfile(_chemin(ou))


def _contenu():
    script = os.path.join(DOSSIER_OUTIL, "gui.py")
    icone = os.path.join(DOSSIER_OUTIL, "extras", "msfs-addon-linker.svg")
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=MSFS Addon Linker\n"
        "Comment=" + T("Gérer les mods de MSFS 2020 et 2024 avec des liens") + "\n"
        'Exec="' + sys.executable + '" "' + script + '"\n'
        "Path=" + DOSSIER_OUTIL + "\n"
        "Icon=" + icone + "\n"
        "Terminal=false\n"
        "Categories=Game;Utility;\n"
        "StartupWMClass=msfs-addon-linker\n"
    )


def installer(ou):
    chemin = _chemin(ou)
    os.makedirs(os.path.dirname(chemin), exist_ok=True)
    with open(chemin, "w", encoding="utf-8") as fichier:
        fichier.write(_contenu())
    os.chmod(chemin, 0o755)
    if ou == "bureau":
        # Sur le bureau, Cinnamon et GNOME demandent que le lanceur soit
        # marqué « de confiance » pour pouvoir le lancer.
        try:
            subprocess.run(
                ["gio", "set", chemin, "metadata::trusted", "true"],
                capture_output=True, timeout=5,
            )
        except (OSError, subprocess.SubprocessError):
            pass
    return chemin


def desinstaller(ou):
    chemin = _chemin(ou)
    if os.path.isfile(chemin):
        os.remove(chemin)


def mettre_a_jour():
    # Au lancement : si l'outil a été déplacé (l'ancien dossier n'existe plus),
    # les raccourcis déjà installés sont réécrits avec le nouveau chemin.
    # Une autre copie de l'outil qui existe encore n'est pas remplacée.
    for ou in ("menu", "bureau"):
        chemin = _chemin(ou)
        if not os.path.isfile(chemin):
            continue
        try:
            with open(chemin, encoding="utf-8") as fichier:
                actuel = fichier.read()
        except OSError:
            continue
        ancien = ""
        for ligne in actuel.splitlines():
            if ligne.startswith("Path="):
                ancien = ligne[5:].strip()
        if ancien and os.path.isfile(os.path.join(ancien, "gui.py")):
            continue  # l'outil est toujours là-bas : on n'y touche pas
        if actuel != _contenu():
            try:
                installer(ou)
            except OSError:
                pass
