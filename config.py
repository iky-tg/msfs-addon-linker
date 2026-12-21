#!/usr/bin/env python3
# Réglages de l'Addon Linker, enregistrés dans ~/.config/addon-linker/config.json
import json
import os
import re

DOSSIER = os.path.expanduser("~/.config/addon-linker")
FICHIER = os.path.join(DOSSIER, "config.json")

# Chemins vides = pas encore trouvés : l'outil s'ouvre quand même et demande
# de les choisir dans l'onglet Paramètres.
PAR_DEFAUT = {
    "community": "",
    "stock": "",
    "lettre_windows": "E:",
}


def charger():
    reglages = dict(PAR_DEFAUT)
    trouve = chercher_community()
    trouve_2024 = chercher_community_2024()
    reglages["community"] = trouve or ""
    reglages["community_2024"] = trouve_2024 or ""
    if trouve or trouve_2024:
        reglages["stock"] = stock_par_defaut(trouve or trouve_2024)
    try:
        with open(FICHIER, encoding="utf-8") as f:
            reglages.update(json.load(f))
    except (OSError, ValueError):
        pass
    return reglages


def modifier(cle, valeur):
    # Change un seul réglage dans config.json, sans toucher aux autres.
    try:
        with open(FICHIER, encoding="utf-8") as f:
            reglages = json.load(f)
        if not isinstance(reglages, dict):
            reglages = {}
    except (OSError, ValueError):
        reglages = {}
    if valeur is None:
        reglages.pop(cle, None)
    else:
        reglages[cle] = valeur
    enregistrer(reglages)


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


# Numéro Steam et dossier de réglages de chaque simulateur.
MSFS_2020 = ("1250410", "Microsoft Flight Simulator")
MSFS_2024 = ("2537590", "Microsoft Flight Simulator 2024")


def chercher_community_2024():
    return chercher_community(MSFS_2024)


def chercher_community(simulateur=MSFS_2020):
    # Cherche le dossier Community d'une installation Steam/Proton de MSFS.
    numero, dossier_msfs = simulateur
    fin = os.path.join(
        "steamapps", "compatdata", numero, "pfx", "drive_c", "users",
        "steamuser", "AppData", "Roaming", dossier_msfs,
        "Packages", "Community",
    )
    for bibliotheque in bibliotheques_steam():
        prefixe = os.path.join(
            bibliotheque, "steamapps", "compatdata", numero, "pfx"
        )
        if not os.path.isdir(prefixe):
            continue
        # D'abord l'emplacement choisi dans MSFS (UserCfg.opt)...
        chemin = community_selon_usercfg(prefixe, dossier_msfs)
        if chemin:
            return chemin
        # ... sinon l'emplacement par défaut.
        chemin = os.path.join(bibliotheque, fin)
        if os.path.isdir(chemin):
            return chemin
    return None


def community_selon_usercfg(prefixe, dossier_msfs="Microsoft Flight Simulator"):
    # Lit InstalledPackagesPath dans UserCfg.opt (chemin Windows, par exemple
    # "Z:\\mnt\\GamesStor\\...\\Packages") et le traduit en chemin Linux
    # grâce aux lettres de disque de Proton (pfx/dosdevices).
    fichier = os.path.join(
        prefixe, "drive_c", "users", "steamuser", "AppData", "Roaming",
        dossier_msfs, "UserCfg.opt",
    )
    try:
        with open(fichier, encoding="utf-8", errors="replace") as f:
            trouve = re.search(r'InstalledPackagesPath\s+"([^"]+)"', f.read())
    except OSError:
        return None
    if not trouve:
        return None
    chemin_windows = trouve.group(1)
    if len(chemin_windows) < 2 or chemin_windows[1] != ":":
        return None
    lettre = chemin_windows[0].lower() + ":"
    morceaux = [m for m in chemin_windows[2:].split("\\") if m]
    paquets = os.path.realpath(
        os.path.join(prefixe, "dosdevices", lettre, *morceaux)
    )
    community = os.path.join(paquets, "Community")
    if os.path.isdir(community):
        return community
    return None


# Emplacements habituels de Steam (classique, Debian/Mint, Flatpak).
BASES_STEAM = (
    "~/.local/share/Steam",
    "~/.steam/steam",
    "~/.steam/debian-installation",
    "~/.var/app/com.valvesoftware.Steam/data/Steam",
)


def bibliotheques_steam():
    # Liste toutes les bibliothèques Steam (y compris sur d'autres disques),
    # en lisant steamapps/libraryfolders.vdf de chaque installation de Steam.
    trouvees = []
    for base in BASES_STEAM:
        base = os.path.expanduser(base)
        dossiers = [base]
        fichier = os.path.join(base, "steamapps", "libraryfolders.vdf")
        try:
            with open(fichier, encoding="utf-8") as f:
                dossiers += re.findall(r'"path"\s+"([^"]+)"', f.read())
        except OSError:
            pass
        for dossier in dossiers:
            if os.path.isdir(dossier):
                reel = os.path.realpath(dossier)
                if reel not in trouvees:
                    trouvees.append(reel)
    return trouvees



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


def point_de_montage(chemin):
    # Dossier où est « branché » le disque qui contient ce chemin (/, /home, /mnt/...).
    chemin = os.path.realpath(chemin)
    while not os.path.ismount(chemin):
        chemin = os.path.dirname(chemin)
    return chemin


def stock_par_defaut(community):
    # Le stock doit être sur le même disque que Community (obligatoire sur NTFS
    # pour les jonctions). Si Community est sur un autre disque que le dossier
    # personnel, on met le stock à la racine de ce disque, sinon dans ~.
    maison = os.path.expanduser("~")
    disque = point_de_montage(community)
    if disque in ("/", point_de_montage(maison)):
        return os.path.join(maison, "MSFS_Addons_Stock")
    return os.path.join(disque, "MSFS_Addons_Stock")
