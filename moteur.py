#!/usr/bin/env python3
# Moteur de l'Addon Linker : scan des mods et catégories (lecture seule).
import json
import os
import re
import subprocess
from collections import Counter

import config
import textes

_reglages = config.charger()
COMMUNITY = _reglages["community"]
STOCK = _reglages["stock"]
# Dossier Community de MSFS 2024 ("" si MSFS 2024 n'est pas installé).
COMMUNITY_2024 = _reglages.get("community_2024") or ""
# Dossier des livrées PMDG tierces, s'il a été mémorisé (sinon déduit du stock).
DOSSIER_PMDG = _reglages.get("dossier_pmdg")

# Crée le stock au premier lancement (seulement si Community existe, pour ne
# pas créer de dossier au mauvais endroit quand un disque n'est pas monté).
# Sans MSFS 2020, c'est le Community de la 2024 qui compte.
if STOCK and os.path.isdir(COMMUNITY or COMMUNITY_2024):
    try:
        os.makedirs(STOCK, exist_ok=True)
    except OSError:
        pass  # disque protégé en écriture : à choisir dans les Paramètres

# Livrées officielles PMDG : gérées par PMDG, on ne les touche pas.
OFFICIELLE = re.compile(r"_or_")


def lire_manifest(dossier):
    chemin = os.path.join(dossier, "manifest.json")
    try:
        with open(chemin, encoding="utf-8-sig") as f:
            return json.load(f)
    except Exception:
        return None


def trouver_sous_dossier(parent, nom):
    # Cherche un sous-dossier sans tenir compte des majuscules (AirPlanes, Airplanes...).
    try:
        for entree in os.scandir(parent):
            if entree.is_dir() and entree.name.lower() == nom.lower():
                return entree.path
    except OSError:
        pass
    return None


def dossier_airplanes(chemin_paquet):
    simobjects = trouver_sous_dossier(chemin_paquet, "SimObjects")
    if simobjects:
        return trouver_sous_dossier(simobjects, "Airplanes")
    return None


# Ligne « base_container = "..\Asobo_A320_NEO" » des aircraft.cfg de livrées.
BASE_CONTAINER = re.compile(r'^\s*base_container\s*=\s*"?([^"\r\n;]+)', re.I | re.M)
# Préfixes retirés du nom de l'avion (Asobo_, inibuilds-aircraft-...).
PREFIXES_AVION = re.compile(r"^(asobo_|microsoft_|[a-z0-9]+-aircraft-)", re.I)


def nom_avion(base):
    # "..\inibuilds-aircraft-a306f-pw" -> "A306F PW"
    nom = base.strip().replace("/", "\\").rstrip("\\").split("\\")[-1]
    nom = PREFIXES_AVION.sub("", nom)
    mots = []
    for mot in re.split(r"[_\-\s]+", nom):
        if not mot:
            continue
        if mot.islower() and mot[0].isalpha() and (any(c.isdigit() for c in mot) or len(mot) <= 3):
            mot = mot.upper()
        else:
            mot = mot[0].upper() + mot[1:]
        mots.append(mot)
    return " ".join(mots)


def _base_dans(dossier):
    # Lit base_container dans dossier/aircraft.cfg ("" si absent).
    try:
        for entree in os.scandir(dossier):
            if entree.is_file() and entree.name.lower() == "aircraft.cfg":
                with open(entree.path, encoding="utf-8", errors="ignore") as f:
                    trouve = BASE_CONTAINER.search(f.read())
                return nom_avion(trouve.group(1)) if trouve else ""
    except OSError:
        pass
    return ""


def avion_de_livree(chemin):
    # Avion de base d'une livrée ("" si ce n'est pas une livrée).
    avion = _base_dans(chemin)  # livrée interne PMDG : dossier de la livrée
    if avion:
        return avion
    airplanes = dossier_airplanes(chemin)
    if not airplanes:
        return ""
    try:
        for entree in os.scandir(airplanes):
            if entree.is_dir():
                avion = _base_dans(entree.path)
                if avion:
                    return avion
    except OSError:
        pass
    return ""


def est_conteneur(nom):
    # Paquets PMDG de livrées, dans lesquels on peut ranger des livrées une par une.
    n = nom.lower()
    return n.startswith("pmdg-aircraft-") and n.endswith("-liveries")


def trouver_dans_stock(nom):
    # Cherche un mod dans le stock : à la racine, ou dans un dossier de catégorie.
    if not STOCK:
        return None
    direct = os.path.join(STOCK, nom)
    if os.path.isdir(direct):
        return direct
    try:
        for entree in os.scandir(STOCK):
            if entree.is_dir() and not entree.name.startswith("_"):
                candidat = os.path.join(entree.path, nom)
                if os.path.isdir(candidat):
                    return candidat
    except OSError:
        pass
    return None


def categorie_du_stock(chemin_stock):
    # Nom du dossier de catégorie qui contient le mod, ou None s'il est à la racine.
    parent = os.path.dirname(os.path.abspath(chemin_stock))
    if parent == os.path.abspath(STOCK):
        return None
    return os.path.basename(parent)


def lister_stock():
    # Renvoie (nom, chemin, catégorie du dossier ou None) pour chaque mod du stock.
    resultats = []
    if not os.path.isdir(STOCK):
        return resultats
    for entree in sorted(os.scandir(STOCK), key=lambda e: e.name.lower()):
        if not entree.is_dir() or entree.name.startswith("_"):
            continue
        if os.path.isfile(os.path.join(entree.path, "manifest.json")):
            resultats.append((entree.name, entree.path, None))
        else:
            for sous in sorted(os.scandir(entree.path), key=lambda e: e.name.lower()):
                if sous.is_dir():
                    resultats.append((sous.name, sous.path, entree.name))
    return resultats


def dossier_pmdg():
    # Dossier des livrées tierces rangées hors des paquets PMDG. Une fois
    # mémorisé dans les réglages, il ne dépend plus de l'emplacement du stock.
    if DOSSIER_PMDG:
        return DOSSIER_PMDG
    return dossier_pmdg_par_defaut()


def dossier_pmdg_par_defaut():
    # À côté du stock (et pas dedans, pour que le Linker de bad2000 ne le
    # prenne pas pour une catégorie). None s'il ne serait pas sur le même disque.
    if not STOCK:
        return None
    stock = os.path.abspath(STOCK)
    parent = os.path.dirname(stock)
    if config.point_de_montage(parent) != config.point_de_montage(stock):
        return None
    return os.path.join(parent, "MSFS_Addons_PMDG")


def memoriser_dossier_pmdg():
    # Enregistre l'emplacement du dossier PMDG dès qu'il existe, pour qu'il
    # ne change plus si le stock est déplacé ou renommé.
    global DOSSIER_PMDG
    if DOSSIER_PMDG:
        return
    base = dossier_pmdg_par_defaut()
    if base and os.path.isdir(base):
        DOSSIER_PMDG = base
        config.modifier("dossier_pmdg", base)


def dossier_paquet_pmdg(paquet):
    # Où ranger les livrées d'un paquet PMDG (ancien emplacement en secours).
    base = dossier_pmdg()
    if base is None:
        return os.path.join(STOCK, "_" + paquet)
    return os.path.join(base, paquet)


def dossiers_livrees_rangees():
    # (paquet, dossier) de toutes les livrées internes rangées, au nouvel
    # emplacement et à l'ancien (STOCK/_paquet) tant qu'il en reste.
    resultat = []
    base = dossier_pmdg()
    if base and os.path.isdir(base):
        for paquet in sorted(os.listdir(base), key=str.lower):
            if os.path.isdir(os.path.join(base, paquet)):
                resultat.append((paquet, os.path.join(base, paquet)))
    if os.path.isdir(STOCK):
        for dossier in sorted(os.listdir(STOCK), key=str.lower):
            chemin = os.path.join(STOCK, dossier)
            if dossier.startswith("_") and os.path.isdir(chemin):
                resultat.append((dossier[1:], chemin))
    return resultat


def chemins(nom):
    # Renvoie (chemin dans Community, chemin dans le stock) pour un mod.
    parties = nom.split("/")
    actif = os.path.join(COMMUNITY, nom)
    if len(parties) == 1:
        return actif, trouver_dans_stock(nom) or os.path.join(STOCK, nom)
    return actif, os.path.join(dossier_paquet_pmdg(parties[0]), parties[-1])


def contient_modele_de_vol(dossier_airplanes_):
    # Un vrai avion contient un flight_model.cfg, une simple livrée non.
    try:
        for sous in os.scandir(dossier_airplanes_):
            if not sous.is_dir():
                continue
            for fichier in os.scandir(sous.path):
                if fichier.name.lower() == "flight_model.cfg":
                    return True
    except OSError:
        pass
    return False


CATEGORIES_EN = textes.CATEGORIES_EN
CATEGORIES_DE_BASE = tuple(CATEGORIES_EN)


def noms_categorie(francais):
    # Noms possibles d'une catégorie de base : français, anglais, et dans la
    # langue de l'outil (un stock peut avoir été créé dans une autre langue).
    anglais = CATEGORIES_EN.get(francais, francais)
    noms = [francais, anglais, textes.traduire(francais, anglais)]
    return list(dict.fromkeys(noms))


def nom_categorie(francais):
    # Nom à utiliser pour une catégorie de base : si son dossier existe déjà
    # dans le stock (en français, en anglais ou dans la langue de l'outil),
    # on le réutilise ; sinon on prend le nom dans la langue de l'outil.
    noms = noms_categorie(francais)
    for nom in noms:
        if STOCK and os.path.isdir(os.path.join(STOCK, nom)):
            return nom
    return textes.traduire(francais, CATEGORIES_EN.get(francais, francais))


def categorie_auto(chemin, manifest):
    return nom_categorie(_categorie_auto_fr(chemin, manifest))


def _categorie_auto_fr(chemin, manifest):
    type_contenu = (manifest.get("content_type") or "").upper()
    if type_contenu == "SCENERY":
        return "Scenery"
    if type_contenu == "LIVERY":
        return "Livrées"
    if type_contenu == "INSTRUMENTS":
        return "Instruments"
    if type_contenu in ("TOOL", "MISC", "MOD"):
        return "Outils et divers"
    if type_contenu == "SOUND SET":
        return "Sons"
    # AIRCRAFT et types inconnus : on regarde l'intérieur du dossier.
    airplanes = dossier_airplanes(chemin)
    if airplanes:
        if contient_modele_de_vol(airplanes):
            return "Avions"
        return "Livrées"
    if trouver_sous_dossier(chemin, "html_ui"):
        return "Instruments"
    if trouver_sous_dossier(chemin, "scenery"):
        return "Scenery"
    return "À classer"


def _ajouter_interne(mods, choix, paquet, airplanes, nom, etat, etat_2024):
    # Livrée rangée à l'intérieur d'un paquet PMDG de livrées (2020 et/ou 2024).
    # Clé : paquet/SimObjects/Airplanes/livrée (même clé pour les deux simulateurs).
    paquet_chemin = os.path.dirname(os.path.dirname(airplanes))
    cle = os.path.join(paquet, os.path.relpath(airplanes, paquet_chemin), nom)
    dans_stock = os.path.join(dossier_paquet_pmdg(paquet), nom)
    if os.path.isdir(dans_stock):
        chemin = dans_stock
    else:
        chemin = os.path.join(airplanes, nom)
    mods.append({
        "nom": cle,
        "chemin": chemin,
        "titre": nom + "  [" + paquet + "]",
        "createur": "",
        "type": "LIVERY",
        "categorie": choix.get(cle) or nom_categorie("Livrées"),
        "etat": etat,
        "etat_2024": etat_2024,
    })


def airplanes_2024(paquet):
    # Dossier Airplanes d'un paquet PMDG de livrées dans MSFS 2024
    # (Community2024 d'abord), ou None s'il n'y est pas installé.
    for dossier in reversed(dossiers_community_2024()):
        chemin = os.path.join(dossier, paquet)
        if os.path.isdir(chemin) and not os.path.islink(chemin):
            airplanes = dossier_airplanes(chemin)
            if airplanes:
                return airplanes
    return None


def _airplanes_2020(paquet):
    chemin = os.path.join(COMMUNITY, paquet)
    if os.path.isdir(chemin) and not os.path.islink(chemin):
        return dossier_airplanes(chemin)
    return None


def _livrees_tierces(airplanes):
    # Livrées non officielles (vrais dossiers ou liens) d'un dossier Airplanes.
    noms = []
    try:
        for entree in os.scandir(airplanes):
            if OFFICIELLE.search(entree.name):
                continue
            if entree.is_dir() or entree.is_symlink():
                noms.append(entree.name)
    except OSError:
        pass
    return noms


# Programmes du simulateur (lancés par Proton : on les trouve dans /proc).
EXE_SIMULATEURS = {
    "flightsimulator.exe": "MSFS 2020",
    "flightsimulator2024.exe": "MSFS 2024",
}


def simulateurs_en_route():
    # Liste des simulateurs en cours d'exécution, par ex. ["MSFS 2024"].
    trouves = set()
    try:
        processus = os.listdir("/proc")
    except OSError:
        return []
    for pid in processus:
        if not pid.isdigit():
            continue
        try:
            with open(os.path.join("/proc", pid, "cmdline"), "rb") as fichier:
                ligne = fichier.read().decode("utf-8", "replace")
        except OSError:
            continue
        for morceau in ligne.split("\0"):
            # Chemin Windows (Z:\...\FlightSimulator.exe) ou Linux.
            nom = re.split(r"[\\/]", morceau)[-1].lower()
            if nom in EXE_SIMULATEURS:
                trouves.add(EXE_SIMULATEURS[nom])
    return sorted(trouves)


# Numéros des jeux sur Steam.
NUMEROS_STEAM = {"2020": "1250410", "2024": "2537590"}


def lancer_simulateur(simulateur):
    # Demande à Steam de lancer MSFS 2020 ou 2024.
    adresse = "steam://rungameid/" + NUMEROS_STEAM[simulateur]
    try:
        subprocess.Popen(["xdg-open", adresse])
    except OSError:
        return False
    return True


def dossiers_community_2024():
    # Dossiers lus par MSFS 2024 : son Community, et Community2024 à côté
    # s'il existe (lu seulement par la 2024). Liste vide sans MSFS 2024.
    if not COMMUNITY_2024 or not os.path.isdir(COMMUNITY_2024):
        return []
    dossiers = [COMMUNITY_2024]
    autre = os.path.join(os.path.dirname(COMMUNITY_2024), "Community2024")
    if os.path.isdir(autre):
        dossiers.append(autre)
    return dossiers


def _etat_dossier(chemin):
    # État d'un mod à cet endroit : lien, vrai dossier, ou None s'il n'y est pas.
    if os.path.islink(chemin):
        return "actif (lien)"
    if os.path.isdir(chemin):
        return "actif (réel)"
    return None


def etat_2024(nom, dans_stock):
    # État d'un mod dans MSFS 2024 : "actif (lien)", "actif (réel)",
    # "inactif" (dans le stock), "absent", ou "" si MSFS 2024 n'est pas là.
    dossiers = dossiers_community_2024()
    if not dossiers:
        return ""
    # Community2024 d'abord : s'il y est, c'est lui que la 2024 utilise.
    for dossier in reversed(dossiers):
        etat = _etat_dossier(os.path.join(dossier, nom))
        if etat:
            return etat
    return "inactif" if dans_stock else "absent"


def lister_mods():
    # Chaque mod a deux états : "etat" pour MSFS 2020 et "etat_2024" pour
    # MSFS 2024 ("absent" = ni dans ce simulateur, ni dans le stock).
    mods = []
    deja_vus = set()
    choix = config.charger_categories()

    # 1) Mods présents dans Community (vrais dossiers ou liens).
    # Community peut manquer : pas de MSFS 2020, ou disque pas monté.
    noms_2020 = os.listdir(COMMUNITY) if os.path.isdir(COMMUNITY) else []
    for nom in sorted(noms_2020, key=str.lower):
        chemin = os.path.join(COMMUNITY, nom)
        if not os.path.isdir(chemin):
            continue
        manifest = lire_manifest(chemin) or {}
        dossier_categorie = None
        dans_stock = trouver_dans_stock(nom)
        if os.path.islink(chemin):
            etat = "actif (lien)"
            if dans_stock:
                dossier_categorie = categorie_du_stock(dans_stock)
        else:
            etat = "actif (réel)"
        categorie = (
            dossier_categorie or choix.get(nom) or categorie_auto(chemin, manifest)
        )
        deja_vus.add(nom)
        mods.append({
            "nom": nom,
            "chemin": chemin,
            "titre": manifest.get("title", nom),
            "createur": manifest.get("creator", ""),
            "type": manifest.get("content_type", ""),
            "categorie": categorie,
            "etat": etat,
            "etat_2024": etat_2024(nom, bool(dans_stock)),
        })

    # 2) Mods rangés dans le stock et désactivés.
    for nom, chemin, dossier_categorie in lister_stock():
        if nom in deja_vus:
            continue
        deja_vus.add(nom)
        manifest = lire_manifest(chemin) or {}
        categorie = (
            dossier_categorie or choix.get(nom) or categorie_auto(chemin, manifest)
        )
        mods.append({
            "nom": nom,
            "chemin": chemin,
            "titre": manifest.get("title", nom),
            "createur": manifest.get("creator", ""),
            "type": manifest.get("content_type", ""),
            "categorie": categorie,
            "etat": "inactif",
            "etat_2024": etat_2024(nom, True),
        })

    # 2 bis) Mods présents seulement dans MSFS 2024 (vrais dossiers ou liens
    # dans son Community ou dans Community2024), absents de la 2020.
    for dossier in dossiers_community_2024():
        for nom in sorted(os.listdir(dossier), key=str.lower):
            chemin = os.path.join(dossier, nom)
            if nom in deja_vus or not os.path.isdir(chemin):
                continue
            deja_vus.add(nom)
            manifest = lire_manifest(chemin) or {}
            categorie = choix.get(nom) or categorie_auto(chemin, manifest)
            mods.append({
                "nom": nom,
                "chemin": chemin,
                "titre": manifest.get("title", nom),
                "createur": manifest.get("creator", ""),
                "type": manifest.get("content_type", ""),
                "categorie": categorie,
                "etat": "absent",
                "etat_2024": etat_2024(nom, False),
            })

    # 3) Livrées non officielles des paquets PMDG de livrées : présentes dans
    # MSFS 2020, dans MSFS 2024, ou rangées (désactivées). Une même livrée
    # peut être active dans un simulateur et pas dans l'autre.
    paquets = set()
    for dossier in [COMMUNITY] + dossiers_community_2024():
        try:
            for paquet in os.listdir(dossier):
                if est_conteneur(paquet):
                    paquets.add(paquet)
        except OSError:
            pass
    rangees = {}
    for paquet, chemin_dossier in dossiers_livrees_rangees():
        try:
            for nom in os.listdir(chemin_dossier):
                if os.path.isdir(os.path.join(chemin_dossier, nom)):
                    rangees.setdefault(paquet, set()).add(nom)
        except OSError:
            pass
    for paquet in sorted(paquets, key=str.lower):
        a2020 = _airplanes_2020(paquet)
        a2024 = airplanes_2024(paquet)
        if not a2020 and not a2024:
            continue
        noms = set(rangees.get(paquet, ()))
        for airplanes in (a2020, a2024):
            if airplanes:
                noms.update(_livrees_tierces(airplanes))
        for nom in sorted(noms, key=str.lower):
            dans_stock = nom in rangees.get(paquet, ())
            def etat_dans(airplanes):
                if not airplanes:
                    return ""
                return (_etat_dossier(os.path.join(airplanes, nom))
                        or ("inactif" if dans_stock else "absent"))
            etat = etat_dans(a2020) or "absent"
            etat_24 = etat_dans(a2024) if dossiers_community_2024() else ""
            _ajouter_interne(mods, choix, paquet, a2020 or a2024, nom, etat, etat_24)

    for m in mods:
        m["avion"] = avion_de_livree(m["chemin"])
    return mods


if __name__ == "__main__":
    mods = lister_mods()
    compte = Counter((m["categorie"], m["etat"]) for m in mods)
    for (categorie, etat), n in sorted(compte.items()):
        print(f"{categorie:18} {etat:14} {n}")
    print()
    print("À classer :")
    for m in mods:
        if m["categorie"] == "À classer":
            print("  " + m["nom"])
    print()
    print("MSFS 2024 :", COMMUNITY_2024 or "(non trouvé)")
    compte = Counter(
        (m["etat"], m["etat_2024"]) for m in mods if m["etat_2024"]
    )
    for (e2020, e2024), n in sorted(compte.items()):
        print(f"  2020 : {e2020:14} 2024 : {e2024:14} {n}")
    print("Mods présents dans la 2024 :")
    for m in mods:
        if m["etat_2024"].startswith("actif"):
            print("  " + m["etat_2024"] + " | " + m["nom"])
    print()
    print("Livrées internes aux paquets PMDG :")
    for m in mods:
        if "/" in m["nom"]:
            print("  " + m["etat"] + " | " + m["titre"])
