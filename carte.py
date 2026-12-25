#!/usr/bin/env python3
# Carte du monde de l'Addon Linker : position des scenery.
# Position automatique (code ICAO dans le nom) ou choisie à la main.
import csv
import json
import os
import re
import struct

import config

DOSSIER_EXTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "extras")
FICHIER_AEROPORTS = os.path.join(DOSSIER_EXTRAS, "aeroports.csv")
IMAGE_CARTE = os.path.join(DOSSIER_EXTRAS, "carte_monde.jpg")
# Version détaillée du relief, en tuiles : extras/relief/<colonne>_<ligne>.jpg,
# TUILES_X × TUILES_Y tuiles de TAILLE_TUILE pixels (image de 10800 × 5400).
DOSSIER_RELIEF = os.path.join(DOSSIER_EXTRAS, "relief")
TUILES_X, TUILES_Y, TAILLE_TUILE = 8, 4, 1350
FICHIER_POSITIONS = os.path.join(config.DOSSIER, "positions.json")
FICHIER_PAYS = os.path.join(DOSSIER_EXTRAS, "pays.csv")
FICHIER_VILLES = os.path.join(DOSSIER_EXTRAS, "villes.csv")
FICHIER_ILES = os.path.join(DOSSIER_EXTRAS, "iles.csv")
FICHIER_TYPES = os.path.join(config.DOSSIER, "types.json")

_aeroports = None
_pays = None
_villes = None
_iles = None


def langue():
    # Langue des noms de pays : celle de l'interface ("fr", "en", "de"...).
    import textes
    return textes.langue()


def pays():
    # Liste de (nom, latitude, longitude, zoom mini, zoom maxi) pour écrire
    # le nom des pays. Données Natural Earth (domaine public).
    global _pays
    if _pays is None:
        _pays = []
        colonne = "nom_" + langue()
        try:
            with open(FICHIER_PAYS, encoding="utf-8", newline="") as f:
                for ligne in csv.DictReader(f):
                    # Pas de colonne pour cette langue : noms en anglais.
                    _pays.append((
                        ligne.get(colonne) or ligne["nom_en"], float(ligne["lat"]), float(ligne["lon"]),
                        float(ligne["zoom_min"]), float(ligne["zoom_max"]),
                    ))
        except (OSError, ValueError, KeyError):
            pass
        # Les pays les plus importants d'abord (zoom mini le plus petit) :
        # leur nom passe avant celui des petits territoires voisins quand
        # deux noms se chevauchent (Royaume-Uni avant l'île de Man).
        _pays.sort(key=lambda p: p[3])
    return _pays


def iles():
    # Îles, archipels et territoires rattachés à un pays (La Réunion, Corse,
    # Andaman...) : même format que pays(). Données Natural Earth.
    global _iles
    if _iles is None:
        _iles = []
        colonne = "nom_" + langue()
        try:
            with open(FICHIER_ILES, encoding="utf-8", newline="") as f:
                for ligne in csv.DictReader(f):
                    _iles.append((
                        ligne.get(colonne) or ligne["nom_en"], float(ligne["lat"]),
                        float(ligne["lon"]), float(ligne["zoom_min"]),
                        float(ligne["zoom_max"]),
                    ))
        except (OSError, ValueError, KeyError):
            pass
        _iles.sort(key=lambda p: p[3])
    return _iles


def charger_types():
    # Types choisis à la main pour les sceneries : {nom du mod: type}.
    try:
        with open(FICHIER_TYPES, encoding="utf-8") as f:
            donnees = json.load(f)
        if isinstance(donnees, dict):
            return donnees
    except (OSError, ValueError):
        pass
    return {}


def enregistrer_types(types):
    os.makedirs(config.DOSSIER, exist_ok=True)
    with open(FICHIER_TYPES, "w", encoding="utf-8") as f:
        json.dump(types, f, indent=2, ensure_ascii=False)


def villes():
    # Liste de (nom, latitude, longitude, zoom mini), les plus importantes
    # d'abord. Données Natural Earth (domaine public).
    global _villes
    if _villes is None:
        _villes = []
        try:
            with open(FICHIER_VILLES, encoding="utf-8", newline="") as f:
                for ligne in csv.DictReader(f):
                    _villes.append((
                        ligne["nom"], float(ligne["lat"]), float(ligne["lon"]),
                        float(ligne["zoom_min"]),
                    ))
        except (OSError, ValueError, KeyError):
            pass
    return _villes


# Types de terrain (colonne « type » de aeroports.csv, d'après OurAirports ;
# militaire : deviné d'après le nom).
GRAND, MOYEN, PETIT, MILITAIRE, HELIPORT, HYDRO, BALLON = "GMPXHEB"
NOMS_TYPES = {
    GRAND: "Grand aéroport", MOYEN: "Aéroport", PETIT: "Aérodrome",
    MILITAIRE: "Militaire", HELIPORT: "Héliport", HYDRO: "Hydrobase",
    BALLON: "Ballons",
}


def aeroports():
    # Dictionnaire {code ICAO: (latitude, longitude, nom, altitude en pieds
    # ou None, type)}, chargé une seule fois.
    global _aeroports
    if _aeroports is None:
        _aeroports = {}
        try:
            with open(FICHIER_AEROPORTS, encoding="utf-8", newline="") as f:
                for ligne in csv.DictReader(f):
                    altitude = ligne.get("alt") or ""
                    _aeroports[ligne["icao"].upper()] = (
                        float(ligne["lat"]), float(ligne["lon"]), ligne["nom"],
                        int(altitude) if altitude.lstrip("-").isdigit() else None,
                        ligne.get("type") or PETIT,
                    )
        except (OSError, ValueError, KeyError):
            pass
    return _aeroports


def terrain_de(position):
    # Le terrain d'une position de scenery : (code, nom, altitude, type), ou
    # None. Code ICAO connu, sinon le terrain le plus proche (à moins de
    # 2 km environ), par exemple pour une position choisie à la main.
    if not position:
        return None
    base = aeroports()
    trouve = base.get(str(position[2]).upper())
    if trouve:
        return position[2], trouve[2], trouve[3], trouve[4]
    lat, lon = position[0], position[1]
    meilleur, choisi = 0.02 ** 2, None
    for code, (alat, alon, nom, altitude, sorte) in base.items():
        if abs(alat - lat) < 0.02 and abs(alon - lon) < 0.02:
            distance = (alat - lat) ** 2 + (alon - lon) ** 2
            if distance < meilleur:
                meilleur, choisi = distance, (code, nom, altitude, sorte)
    return choisi


def couleur_altitude(altitude):
    # Couleur d'un terrain selon son altitude (pieds) : vert en plaine, puis
    # jaune, orange, rouge, violet, et blanc au-dessus de 9 000 ft.
    if altitude is None:
        return (0.55, 0.55, 0.55)
    paliers = (
        (0, (0.15, 0.65, 0.25)), (1500, (0.75, 0.80, 0.15)),
        (3000, (0.95, 0.60, 0.10)), (5000, (0.80, 0.25, 0.10)),
        (7000, (0.55, 0.10, 0.45)), (9000, (1.0, 1.0, 1.0)),
    )
    for (a, ca), (b, cb) in zip(paliers, paliers[1:]):
        if altitude <= b:
            t = max(0.0, (altitude - a) / (b - a))
            return tuple(x + (y - x) * t for x, y in zip(ca, cb))
    return paliers[-1][1]


def position_auto(nom, titre=""):
    # Cherche un code de 4 lettres connu dans le nom du dossier, puis dans le titre.
    base = aeroports()
    for texte in (nom, titre):
        for mot in re.split(r"[^A-Za-z]+", texte):
            if len(mot) == 4 and mot.upper() in base:
                lat, lon = base[mot.upper()][:2]
                return lat, lon, mot.upper()
    return None


def charger_positions():
    # Positions choisies à la main : {nom du mod: [latitude, longitude]}.
    try:
        with open(FICHIER_POSITIONS, encoding="utf-8") as f:
            donnees = json.load(f)
        if isinstance(donnees, dict):
            return donnees
    except (OSError, ValueError):
        pass
    return {}


def enregistrer_positions(positions):
    os.makedirs(config.DOSSIER, exist_ok=True)
    with open(FICHIER_POSITIONS, "w", encoding="utf-8") as f:
        json.dump(positions, f, indent=2, ensure_ascii=False)


def position_de(nom, titre="", chemin=""):
    # Renvoie (latitude, longitude, origine) : le choix manuel d'abord, sinon
    # le code ICAO trouvé, sinon l'aéroport décrit dans les fichiers .bgl du mod.
    # Renvoie None si le mod n'a pas de position.
    manuel = charger_positions().get(nom)
    if manuel:
        return manuel[0], manuel[1], "manuel"
    return position_auto(nom, titre) or (chemin and position_bgl(chemin)) or None


# ----- Lecture des fichiers .bgl (scenery compilées de MSFS) -----
_cache_bgl = {}


def aeroports_bgl(dossier):
    # Tous les aéroports décrits dans les .bgl d'un mod : liste de
    # (latitude, longitude, code), l'aéroport du plus gros fichier d'abord
    # (en général l'aéroport principal). Sans aéroport : la position déduite
    # des objets posés (origine "objets"), ou liste vide.
    if dossier in _cache_bgl:
        return _cache_bgl[dossier]
    trouves = []  # (taille du fichier, latitude, longitude, code)
    objets = []
    vus = 0
    for racine, sous_dossiers, fichiers in os.walk(dossier):
        # Les textures et modèles ne contiennent pas de positions.
        sous_dossiers[:] = [
            d for d in sous_dossiers if d.lower() not in ("texture", "model")
        ]
        for fichier in fichiers:
            if not fichier.lower().endswith(".bgl") or vus >= 50:
                continue
            vus += 1
            chemin = os.path.join(racine, fichier)
            aeroports = []
            _lire_bgl(chemin, objets, aeroports)
            try:
                taille = os.path.getsize(chemin)
            except OSError:
                taille = 0
            for aeroport in aeroports:
                trouves.append((taille,) + aeroport)
    trouves.sort(key=lambda a: -a[0])
    resultat = []
    codes = set()
    for _, lat, lon, code in trouves[:200]:
        if code != "BGL" and code in codes:
            continue
        codes.add(code)
        resultat.append((lat, lon, code))
    if not resultat:
        milieu = _milieu_des_objets(objets)
        if milieu:
            resultat = [milieu]
    _cache_bgl[dossier] = resultat
    return resultat


def position_bgl(dossier):
    # Position principale d'un mod lue dans ses .bgl, ou None.
    aeroports = aeroports_bgl(dossier)
    return aeroports[0] if aeroports else None


def autres_points(position, chemin):
    # Les autres aéroports d'un mod (packs de plusieurs aéroports), sans
    # répéter la position principale. Rien pour une position choisie à la main.
    if not position or position[2] == "manuel" or not chemin:
        return []
    autres = []
    for lat, lon, code in aeroports_bgl(chemin):
        if code == position[2] or (
            abs(lat - position[0]) < 0.01 and abs(lon - position[1]) < 0.01
        ):
            continue
        if code != "objets":
            autres.append((lat, lon, code))
    return autres


def _milieu_des_objets(objets):
    # Point « médian » des objets : quelques objets égarés loin du groupe
    # principal ne le déplacent pas. Si les objets sont trop dispersés
    # (pack de plusieurs régions), on ne devine pas : renvoie None.
    if not objets:
        return None
    lats = sorted(o[0] for o in objets)
    lons = sorted(o[1] for o in objets)
    n = len(objets)
    quart, trois_quarts = n // 4, (3 * n) // 4
    if n >= 4 and (
        lats[trois_quarts] - lats[quart] > 1.0
        or lons[trois_quarts] - lons[quart] > 1.0
    ):
        return None
    return round(lats[n // 2], 4), round(lons[n // 2], 4), "objets"


def _coordonnees(x, y):
    # Format des .bgl -> (latitude, longitude).
    return 90.0 - y * 180.0 / (2 * 0x10000000), x * 360.0 / (3 * 0x10000000) - 180.0


def _decoder_icao(valeur):
    # Code ICAO « compressé » des .bgl : chiffres 2-11, lettres 12-37, base 38.
    valeur >>= 5
    texte = ""
    while valeur:
        code = valeur % 38
        valeur //= 38
        if 2 <= code <= 11:
            texte = chr(ord("0") + code - 2) + texte
        elif code >= 12:
            texte = chr(ord("A") + code - 12) + texte
        else:
            return ""
    return texte


def _lire_bgl(fichier, objets, aeroports):
    # Lit un .bgl sans le charger en entier (il peut être énorme).
    # Ajoute à « aeroports » les (latitude, longitude, code) des aéroports,
    # et à « objets » la position des objets posés (max 5000).
    try:
        with open(fichier, "rb") as f:
            entete = f.read(0x38)
            if len(entete) < 0x38 or entete[:4] != b"\x01\x02\x92\x19":
                return None
            nb_sections = struct.unpack_from("<I", entete, 0x14)[0]
            if nb_sections > 500:
                return None
            sections = f.read(nb_sections * 20)
            for i in range(len(sections) // 20):
                genre, _, nb_sous, debut, _ = struct.unpack_from(
                    "<IIIII", sections, i * 20
                )
                if genre == 0x03 and nb_sous:  # 0x03 = aéroports
                    f.seek(debut)
                    sous = f.read(nb_sous * 16)
                    for j in range(len(sous) // 16):
                        _, nb_fiches, debut_fiche, _ = struct.unpack_from(
                            "<IIII", sous, j * 16
                        )
                        for _ in range(min(nb_fiches, 100)):
                            f.seek(debut_fiche)
                            fiche = f.read(0x2C)
                            if len(fiche) < 0x2C:
                                break
                            taille_fiche = struct.unpack_from("<I", fiche, 2)[0]
                            lat, lon = _coordonnees(
                                *struct.unpack_from("<II", fiche, 0x0C)
                            )
                            if -90 <= lat <= 90 and -180 <= lon <= 180:
                                code = _decoder_icao(
                                    struct.unpack_from("<I", fiche, 0x28)[0]
                                )
                                if not (3 <= len(code) <= 4):
                                    code = "BGL"
                                aeroports.append((round(lat, 4), round(lon, 4), code))
                            if taille_fiche < 0x2C:
                                break
                            debut_fiche += taille_fiche
                if genre == 0x25 and nb_sous and len(objets) < 5000:  # objets
                    f.seek(debut)
                    sous = f.read(nb_sous * 16)
                    for j in range(len(sous) // 16):
                        _, _, debut_sous, taille = struct.unpack_from(
                            "<IIII", sous, j * 16
                        )
                        f.seek(debut_sous)
                        donnees = f.read(min(taille, 1000000))
                        o = 0
                        while o + 12 <= len(donnees) and len(objets) < 5000:
                            taille_fiche = struct.unpack_from("<H", donnees, o + 2)[0]
                            if taille_fiche < 12:
                                break
                            lat, lon = _coordonnees(
                                *struct.unpack_from("<II", donnees, o + 4)
                            )
                            if -90 <= lat <= 90 and -180 <= lon <= 180:
                                objets.append((lat, lon))
                            o += taille_fiche
    except (OSError, struct.error):
        pass
    return None


def vers_pixels(lat, lon, largeur, hauteur):
    # Coordonnées géographiques -> point sur l'image (projection plate).
    return (lon + 180.0) / 360.0 * largeur, (90.0 - lat) / 180.0 * hauteur


def vers_coordonnees(x, y, largeur, hauteur):
    # Point de l'image -> (latitude, longitude).
    return 90.0 - y / hauteur * 180.0, x / largeur * 360.0 - 180.0
