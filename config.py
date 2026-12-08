#!/usr/bin/env python3
# Réglages de l'Addon Linker, enregistrés dans ~/.config/addon-linker/config.json
import json
import os

DOSSIER = os.path.expanduser("~/.config/addon-linker")
FICHIER = os.path.join(DOSSIER, "config.json")

PAR_DEFAUT = {
    "community": "/mnt/GamesStor/Microsoft Flight Simulator/Packages/Community",
    "stock": "/mnt/GamesStor/MSFS_Addons_Stock",
    "lettre_windows": "E:",
}


def charger():
    reglages = dict(PAR_DEFAUT)
    trouve = chercher_community()
    if trouve:
        reglages["community"] = trouve
        reglages["stock"] = os.path.join(
            os.path.expanduser("~"), "MSFS_Addons_Stock"
        )
    try:
        with open(FICHIER, encoding="utf-8") as f:
            reglages.update(json.load(f))
    except (OSError, ValueError):
        pass
    return reglages


def enregistrer(reglages):
    os.makedirs(DOSSIER, exist_ok=True)
    with open(FICHIER, "w", encoding="utf-8") as f:
        json.dump(reglages, f, indent=2, ensure_ascii=False)



FICHIER_CATEGORIES = os.path.join(DOSSIER, "categories.json")


def charger_categories():
    try:
        with open(FICHIER_CATEGORIES, encoding="utf-8") as f:
            donnees = json.load(f)
        if isinstance(donnees, dict):
            return donnees
    except (OSError, ValueError):
        pass
    return {}


def enregistrer_categories(categories):
    os.makedirs(DOSSIER, exist_ok=True)
    with open(FICHIER_CATEGORIES, "w", encoding="utf-8") as f:
        json.dump(categories, f, indent=2, ensure_ascii=False)


def chercher_community():
    # Cherche le dossier Community d'une installation Steam/Proton de MSFS 2020.
    fin = os.path.join(
        "steamapps", "compatdata", "1250410", "pfx", "drive_c", "users",
        "steamuser", "AppData", "Roaming", "Microsoft Flight Simulator",
        "Packages", "Community",
    )
    bases = (
        "~/.local/share/Steam",
        "~/.steam/steam",
        "~/.var/app/com.valvesoftware.Steam/data/Steam",
    )
    for base in bases:
        chemin = os.path.join(os.path.expanduser(base), fin)
        if os.path.isdir(chemin):
            return chemin
    return None



FICHIER_FENETRE = os.path.join(DOSSIER, "fenetre.json")


def charger_fenetre():
    # Taille et état (agrandie ou non) de la fenêtre à la dernière fermeture.
    etat = {"largeur": 1150, "hauteur": 700, "maximisee": False}
    try:
        with open(FICHIER_FENETRE, encoding="utf-8") as f:
            donnees = json.load(f)
        if isinstance(donnees, dict):
            etat.update(donnees)
    except (OSError, ValueError):
        pass
    return etat


def enregistrer_fenetre(etat):
    os.makedirs(DOSSIER, exist_ok=True)
    with open(FICHIER_FENETRE, "w", encoding="utf-8") as f:
        json.dump(etat, f, indent=2)
