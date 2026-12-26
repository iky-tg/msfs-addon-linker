#!/usr/bin/env python3
# Traduction de l'interface de l'Addon Linker.
# Les textes sont écrits en français dans le code, entourés de T("...").
# Anglais : dictionnaire ANGLAIS ci-dessous. Autres langues : un fichier
# langues/<code>.csv par langue (par ex. langues/de.csv pour l'allemand),
# à remplir dans un tableur. Un texte non traduit s'affiche en anglais.
# Créer ou compléter le fichier d'une langue : python3 textes.py de
import csv
import glob
import os
import re
import sys

import config

DOSSIER_LANGUES = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "langues"
)
# Nom de chaque langue dans sa propre langue (menu des Paramètres).
NOMS_LANGUES = {
    "fr": "Français", "en": "English", "de": "Deutsch", "es": "Español",
    "it": "Italiano", "nl": "Nederlands", "pt": "Português", "pl": "Polski",
    "cs": "Čeština", "sv": "Svenska", "da": "Dansk", "fi": "Suomi",
    "nb": "Norsk", "hu": "Magyar", "tr": "Türkçe", "ru": "Русский",
    "uk": "Українська", "ja": "日本語", "zh": "中文", "ko": "한국어",
}
# Nom anglais des catégories de base (les dossiers du stock portent ces noms).
CATEGORIES_EN = {
    "Avions": "Aircraft",
    "Livrées": "Liveries",
    "Scenery": "Scenery",
    "Instruments": "Instruments",
    "Sons": "Sounds",
    "Outils et divers": "Tools and misc",
    "À classer": "Unsorted",
}
# Contributeurs (affichés en bas de l'onglet Paramètres) : nom, et ce qu'ils
# ont fait, en français (traduit comme les autres textes).
CONTRIBUTEURS = [
    ("Wackelblume", "traduction allemande, tests"),
]


def ligne_contributeurs():
    # « Wackelblume (traduction allemande, tests) · ... », ou "" s'il n'y en a pas.
    return " · ".join(
        "%s (%s)" % (nom, T(role)) for nom, role in CONTRIBUTEURS
    )


# Colonnes des fichiers de langue (lues par leur position) : texte anglais,
# traduction proposée par l'IA, relue ? (yes/no, ja/nein...), correction du
# relecteur, et le texte français, qui sert de clé.
ENTETE = (
    "English", "Translation (AI)", "OK? (yes/no)", "Correction",
    "Key (do not change)",
)
ANGLAIS_, IA, OK, CORRECTION, CLE = range(5)

_langue = None
_traductions = None


def langues_disponibles():
    # {code: nom} : français, anglais, puis chaque fichier langues/<code>.csv.
    langues = {"fr": NOMS_LANGUES["fr"], "en": NOMS_LANGUES["en"]}
    for chemin in sorted(glob.glob(os.path.join(DOSSIER_LANGUES, "*.csv"))):
        code = os.path.basename(chemin)[:-4].lower()
        if re.fullmatch(r"[a-z]{2,3}", code) and code not in langues:
            langues[code] = NOMS_LANGUES.get(code, code.upper())
    return langues


def langue():
    # Code de la langue de l'interface ("fr", "en", "de"...). Réglage
    # "langue" : "auto" (langue de Linux) ou un code. Langue inconnue : anglais.
    global _langue
    if _langue is None:
        disponibles = langues_disponibles()
        choix = config.charger().get("langue", "auto")
        if choix == "auto":
            systeme = ""
            for variable in ("LANGUAGE", "LC_ALL", "LC_MESSAGES", "LANG"):
                systeme = os.environ.get(variable, "")
                if systeme:
                    break
            choix = systeme.split(":")[0][:2].lower()
        _langue = choix if choix in disponibles else "en"
    return _langue


def _marques(texte):
    # Marques comme %s ou %d, qui doivent rester les mêmes dans la traduction.
    return sorted(re.findall(r"%(?:\.\d+)?[sdf]", texte))


def lire_fichier(code):
    # {texte français: traduction} d'un fichier langues/<code>.csv : la
    # correction du relecteur, sinon la traduction de l'IA. Une traduction
    # dont les %s / %d ne correspondent pas à l'anglais est ignorée.
    # Les espaces et retours à la ligne du début et de la fin sont ceux de
    # l'anglais : ils séparent le texte de ce qui l'entoure à l'écran.
    traductions = {}
    for ligne in _lignes(code):
        anglais = ligne[ANGLAIS_]
        debut = anglais[:len(anglais) - len(anglais.lstrip())]
        fin = anglais[len(anglais.rstrip()):]
        for traduction in (ligne[CORRECTION], ligne[IA]):
            traduction = traduction.strip().replace("\r\n", "\n")
            if traduction and _marques(traduction) == _marques(anglais):
                traductions[ligne[CLE]] = debut + traduction + fin
                break
    return traductions


def _lignes(code):
    # Lignes du fichier langues/<code>.csv (sans l'en-tête), à 5 colonnes.
    chemin = os.path.join(DOSSIER_LANGUES, code + ".csv")
    try:
        with open(chemin, encoding="utf-8-sig", newline="") as f:
            lignes = list(csv.reader(f))[1:]
    except OSError:
        return []
    return [l[:5] for l in lignes if len(l) >= 5 and l[CLE]]


def traduire(francais, anglais):
    # Texte dans la langue de l'outil (anglais quand la traduction manque).
    global _traductions
    code = langue()
    if code == "fr":
        return francais
    if code == "en":
        return anglais
    if _traductions is None:
        _traductions = lire_fichier(code)
    return _traductions.get(francais) or anglais


def T(texte):
    return traduire(texte, ANGLAIS.get(texte, texte))


def creer_modele(code):
    # Crée ou complète langues/<code>.csv : tous les textes, en gardant ce qui
    # est déjà rempli (traduction, relecture, correction). Les textes qui
    # n'existent plus sont retirés. Renvoie (chemin, nombre de textes, traduits).
    chemin = os.path.join(DOSSIER_LANGUES, code + ".csv")
    existantes = {l[CLE]: l for l in _lignes(code)}
    textes = dict(ANGLAIS)
    for francais, anglais in CATEGORIES_EN.items():
        textes.setdefault(francais, anglais)
    os.makedirs(DOSSIER_LANGUES, exist_ok=True)
    with open(chemin, "w", encoding="utf-8", newline="") as f:
        ecriture = csv.writer(f, lineterminator="\n")
        ecriture.writerow(ENTETE)
        for francais, anglais in textes.items():
            ancienne = existantes.get(francais, ("",) * 5)
            ecriture.writerow((
                anglais, ancienne[IA], ancienne[OK], ancienne[CORRECTION], francais,
            ))
    traduites = sum(
        1 for cle in textes
        if cle in existantes and (existantes[cle][IA] or existantes[cle][CORRECTION])
    )
    return chemin, len(textes), traduites


ANGLAIS = {
    # MSFS 2024
    "Dossier Community de MSFS 2024 introuvable.": "MSFS 2024 Community folder not found.",
    "Dossier Community de MSFS 2020 introuvable.": "MSFS 2020 Community folder not found.",
    "Dossier Community introuvable :\n%s\n\n"
    "Si ce dossier est sur un autre disque, vérifie que ce disque "
    "est bien monté, puis relance l'outil. Sinon, choisis le bon "
    "dossier ici et clique sur « Enregistrer ».":
        "Community folder not found:\n%s\n\n"
        "If this folder is on another drive, check that the drive is mounted, "
        "then restart the tool. Otherwise, choose the right folder here and "
        "click “Save”.",
    "Aucun dossier Community trouvé automatiquement.\n\n"
    "Choisis avec « Parcourir… » le dossier Community de MSFS 2020 "
    "ou de MSFS 2024 (un seul des deux suffit), puis clique sur "
    "« Enregistrer ».":
        "No Community folder was found automatically.\n\n"
        "Use “Browse…” to choose the Community folder of MSFS 2020 or "
        "MSFS 2024 (one of them is enough), then click “Save”.",
    "Indique au moins un dossier Community (MSFS 2020 ou MSFS 2024).":
        "Enter at least one Community folder (MSFS 2020 or MSFS 2024).",
    "Livrée interne PMDG : MSFS 2020 seulement pour l'instant : %s":
        "Internal PMDG livery: MSFS 2020 only for now: %s",
    "Déjà présent dans MSFS 2024 : %s": "Already present in MSFS 2024: %s",
    "Dans Community 2024": "In Community 2024",
    " et ": " and ",
    "%s est en route.\n"
    "MSFS ne lit le dossier Community qu'à son démarrage : les mods "
    "activés ou désactivés maintenant ne changeront qu'au prochain "
    "lancement. Déplacer un mod pendant qu'il est utilisé peut aussi "
    "poser problème.\n\nLe mieux est de quitter le simulateur avant "
    "de faire des changements.":
        "%s is running.\n"
        "MSFS only reads the Community folder when it starts: mods "
        "activated or deactivated now will only change at the next launch. "
        "Moving a mod while it is in use can also cause problems.\n\n"
        "It is best to quit the simulator before making changes.",
    "%s est en route : ce changement ne sera pris en compte qu'au "
    "prochain lancement du simulateur, et déplacer un mod utilisé "
    "peut poser problème.\n\nContinuer quand même ?":
        "%s is running: this change will only take effect at the next "
        "launch of the simulator, and moving a mod in use can cause "
        "problems.\n\nContinue anyway?",
    "Lettre Windows du disque du stock :": "Windows letter of the storage drive:",
    "Sous Windows, chaque lien pointe vers le stock avec une adresse "
    "comme E:\\MSFS_Addons_Stock\\...\n"
    "Indique ici la lettre que Windows donne au disque qui contient "
    "le stock (regarde dans « Ce PC » sous Windows).\n"
    "La lettre du disque de MSFS 2024 n'a pas d'importance, même si "
    "c'est un autre disque.\n"
    "Inutile si le stock n'est pas sur un disque NTFS.":
        "On Windows, each link points to the storage folder with an address "
        "like E:\\MSFS_Addons_Stock\\...\n"
        "Enter the letter Windows gives to the drive that holds the storage "
        "folder (look in \u201cThis PC\u201d on Windows).\n"
        "The letter of the MSFS 2024 drive does not matter, even if it is "
        "another drive.\n"
        "Not needed if the storage folder is not on an NTFS drive.",
    "← disque %s": "← drive %s",
    "(inutile : stock hors NTFS)": "(not needed: storage not on NTFS)",
    "Deux cases par mod (2020 et 2024)": "Two checkboxes per mod (2020 and 2024)",
    "Un simulateur à la fois": "One simulator at a time",
    "Affichage MSFS 2020 / 2024 :": "MSFS 2020 / 2024 display:",
    "Un simulateur à la fois : un choix MSFS 2020 / MSFS 2024 "
    "apparaît en haut de l'onglet Mods (seulement si MSFS 2024 est trouvé).":
        "One simulator at a time: an MSFS 2020 / MSFS 2024 choice appears "
        "at the top of the Mods tab (only if MSFS 2024 is found).",
    "Actif dans MSFS 2024 : désactive-le d'abord dans la 2024 : %s":
        "Active in MSFS 2024: deactivate it in 2024 first: %s",
    "« %s » est un vrai dossier dans le Community de MSFS 2024.\n"
    "Le déplacer vers le stock et le désactiver dans MSFS 2024 ?":
        "\u201c%s\u201d is a real folder in the MSFS 2024 Community.\n"
        "Move it to the storage and deactivate it in MSFS 2024?",
    "« %s » est un vrai dossier dans le Community de MSFS 2020.\n"
    "Le déplacer vers le stock pour l'activer aussi dans MSFS 2024 ?\n"
    "Il reste actif dans MSFS 2020 grâce à un lien.":
        "\u201c%s\u201d is a real folder in the MSFS 2020 Community.\n"
        "Move it to the storage to also activate it in MSFS 2024?\n"
        "It stays active in MSFS 2020 through a link.",
    # Onglets
    "Mods": "Mods",
    "Carte": "Map",
    "Paramètres": "Settings",

    # Onglet Paramètres
    "Dossier Community :": "Community folder:",
    "Dossier de stockage :": "Storage folder:",
    "Lettre du disque sous Windows :": "Drive letter under Windows:",
    "Zoom des images :": "Image zoom:",
    "Délai du survol (secondes) :": "Hover delay (seconds):",
    "Langue :": "Language:",
    "Automatique (langue de Linux)": "Automatic (Linux language)",
    "Double-clic": "Double-click",
    "Survol": "Hover",
    "Les deux": "Both",
    "Désactivé": "Disabled",
    "Ignorer l'interdiction de déplacer les mods non déplaçables "
    "(DANGEREUX : à tes risques et périls)":
        "Ignore the ban on moving non-movable mods (DANGEROUS: at your own risk)",
    "Enregistrer": "Save",
    "Parcourir…": "Browse…",
    "Chercher": "Search",
    "Cherche le dossier Community de MSFS 2020 installé avec Steam":
        "Looks for the Community folder of MSFS 2020 installed with Steam",
    "Choisir un dossier": "Choose a folder",
    "Annuler": "Cancel",
    "Choisir": "Choose",
    "Aucun dossier Community trouvé dans les bibliothèques Steam.\n"
    "Choisis-le avec « Parcourir… ».":
        "No Community folder found in the Steam libraries.\n"
        "Choose it with “Browse…”.",
    "Dossier Community trouvé :\n%s\n\nDossier de stockage proposé :\n%s\n\n"
    "Vérifie, puis clique sur « Enregistrer ».":
        "Community folder found:\n%s\n\nSuggested storage folder:\n%s\n\n"
        "Check, then click “Save”.",
    "Le dossier de stockage n'existe pas encore :\n%s\n\nLe créer ?":
        "The storage folder does not exist yet:\n%s\n\nCreate it?",
    "Impossible de créer le dossier : %s": "Cannot create the folder: %s",
    "Dossier introuvable : %s": "Folder not found: %s",
    "La lettre du disque doit ressembler à E: (une lettre suivie de deux-points).":
        "The drive letter must look like E: (a letter followed by a colon).",
    "ATTENTION : en ignorant la protection, tu pourras déplacer des mods "
    "gérés par des installateurs externes (PMDG Operations Center, FlyByWire…).\n"
    "Cela peut les casser ou leur faire perdre leurs mises à jour.\n\n"
    "Continuer, à tes risques et périls ?":
        "WARNING: by ignoring the protection, you will be able to move mods "
        "managed by external installers (PMDG Operations Center, FlyByWire…).\n"
        "This may break them or make them lose their updates.\n\n"
        "Continue at your own risk?",
    "Réglages enregistrés, liste rechargée.": "Settings saved, list reloaded.",
    "La nouvelle langue sera utilisée au prochain lancement de l'outil.":
        "The new language will be used the next time the tool starts.",
    "Erreur": "Error",

    # Onglet Mods
    'Dans Community': 'In Community',
    'Déplacé – actif': 'Moved – active',
    'Déplacé – inactif': 'Moved – inactive',
    'Non déplaçables': 'Non-movable',
    ' [non déplaçable]': ' [non-movable]',
    'Tout afficher': 'Show all',
    'Actif': 'Active',
    'Image': 'Image',
    'Mod': 'Mod',
    'Catégorie': 'Category',
    'État': 'Status',
    'Créateur': 'Creator',
    'Dossier': 'Folder',
    'Mot-clé (titre, créateur, catégorie, dossier…)': 'Keyword (title, creator, category, folder…)',
    'Toutes les catégories': 'All categories',
    'catégories': 'categories',
    'Tous les états': 'All statuses',
    'Tous les avions': 'All aircraft',
    'Paquet PMDG absent de MSFS 2024 : %s': 'PMDG package not installed in MSFS 2024: %s',
    "Actif dans MSFS 2020 : désactive-le d'abord dans la 2020 : %s": 'Active in MSFS 2020: deactivate it in 2020 first: %s',
    'Un dossier du même nom existe déjà : %s': 'A folder with the same name already exists: %s',
    'Remettre dans le Community de quel simulateur ?': 'Put back into the Community folder of which simulator?',
    'avions': 'aircraft',
    "N'afficher que les livrées de ces avions": 'Show only liveries for these aircraft',
    'états': 'statuses',
    'Déplacer vers le stock (un lien reste dans Community)': 'Move to storage (a link stays in Community)',
    'Remettre dans Community (sans lien)': 'Put back into Community (no link)',
    "Ce mod n'a pas d'image.": 'This mod has no image.',
    'Rendre déplaçable': 'Make movable',
    'Rendre non déplaçable': 'Make non-movable',
    '%d / %d mods': '%d / %d mods',
    '« %s » est non déplaçable : il reste dans Community.\nClic droit pour le rendre déplaçable, ou active la dérogation dans Paramètres (à tes risques et périls).': '“%s” is non-movable: it stays in Community.\nRight-click to make it movable, or enable the override in Settings (at your own risk).',
    '« %s » est un vrai dossier dans Community.\nLe déplacer vers le stock et le désactiver ?': '“%s” is a real folder in Community.\nMove it to storage and deactivate it?',
    '\n\nATTENTION : ce mod est non déplaçable (installateur externe ?). Dérogation active : à tes risques et périls.': '\n\nWARNING: this mod is non-movable (external installer?). Override enabled: at your own risk.',
    '\n(%d mod(s) non déplaçable(s) sont ignoré(s).)': '\n(%d non-movable mod(s) ignored.)',
    '\n\nATTENTION : %d mod(s) non déplaçable(s) seront déplacés (dérogation active), à tes risques et périls.': '\n\nWARNING: %d non-movable mod(s) will be moved (override enabled), at your own risk.',
    'Aucun mod à déplacer dans la sélection : choisis des mods « Dans Community » (Ctrl+clic ou Maj+clic pour en choisir plusieurs).': 'No mod to move in the selection: choose “In Community” mods (Ctrl+click or Shift+click to choose several).',
    'Déplacer %d mod(s) vers le stock, dans le dossier de leur catégorie ?\nUn lien reste dans Community : ils restent actifs.': 'Move %d mod(s) to storage, into their category folder?\nA link stays in Community: they remain active.',
    '%d mod(s) déplacé(s) vers le stock.': '%d mod(s) moved to storage.',
    '\n(%d mod(s) ignoré(s) : déjà dans Community.)': '\n(%d mod(s) ignored: already in Community.)',
    'Aucun mod à remettre : choisis des mods « Déplacé – actif » ou « Déplacé – inactif ».': 'No mod to put back: choose “Moved – active” or “Moved – inactive” mods.',
    'Remettre %d mod(s) dans Community, sans lien ?\nLeur dossier sort du stock et ils deviennent actifs.': 'Put %d mod(s) back into Community, without a link?\nTheir folder leaves storage and they become active.',
    '%d mod(s) remis dans Community.': '%d mod(s) put back into Community.',

    # Messages de liens.py
    'Le stock et Community doivent être sur le même disque NTFS.': 'Storage and Community must be on the same NTFS drive.',
    "Le lien n'est pas encore reconnu par le système, réessaie dans quelques secondes : %s": 'The link is not recognised by the system yet, try again in a few seconds: %s',
    'Absent du stock : %s': 'Not in storage: %s',
    'Déjà présent dans Community : %s': 'Already in Community: %s',
    'Absent de Community : %s': 'Not in Community: %s',
    "Ce n'est pas un vrai dossier de Community : %s": 'Not a real Community folder: %s',
    'Déjà présent dans le stock : %s': 'Already in storage: %s',
    "Ce n'est pas un lien : %s": 'Not a link: %s',
    'Catégorie non modifiable pour une livrée interne : %s': 'Category cannot be changed for an internal livery: %s',
    "Ce mod n'est pas dans le stock : %s": 'This mod is not in storage: %s',
    'Déjà présent dans cette catégorie : %s': 'Already in this category: %s',
    "Livrée interne : non géré pour l'instant : %s": 'Internal livery: not supported yet: %s',

    # Onglet Carte
    'Scenery': 'Scenery',
    'Position': 'Position',
    "Choisis une scenery dans la liste, puis clique sur la carte pour la placer (le clic s'accroche à un aéroport proche). Molette : zoom. Glisser : déplacer la carte. Point jaune : la scenery choisie ; points rouges : les autres.": 'Choose a scenery in the list, then click on the map to place it (the click snaps to a nearby airport). Wheel: zoom. Drag: move the map. Yellow dot: the chosen scenery; red dots: the others.',
    'Code ICAO ou lat, lon': 'ICAO code or lat, lon',
    'Placer': 'Place',
    'Retirer la position choisie à la main': 'Remove the manually chosen position',
    'Actualiser la liste': 'Refresh the list',
    'Tout voir': 'Show all',
    "Choisis d'abord une scenery dans la liste.": 'First choose a scenery in the list.',
    'à placer': 'to place',
    'à la main': 'manual',
    'objets': 'objects',
    'Coordonnées hors limites : %s': 'Coordinates out of range: %s',
    'Placée en %.4f°, %.4f°': 'Placed at %.4f°, %.4f°',
    'Code inconnu : %s': 'Unknown code: %s',
    '(vide)': '(empty)',
    'Placée sur %s : %s': 'Placed on %s: %s',
    '   —   %s : %s (clic = placer ici)': '   —   %s: %s (click = place here)',
    "Titre seulement": "Title only",
    "Ne chercher le mot-clé que dans le titre des mods":
        "Search the keyword in the mod titles only",
    "%d livrée(s) PMDG déplacée(s) vers :\n%s\n\nCe dossier est à côté du stock : le Linker de bad2000 ne le prend plus pour une catégorie.":
        "%d PMDG livery(ies) moved to:\n%s\n\nThis folder is next to the storage folder: bad2000's Linker no longer takes it for a category.",
    'Dossier des livrées PMDG tierces :': 'Third-party PMDG liveries folder:',
    'Réparer les liens': 'Repair links',
    'Après avoir déplacé ou renommé le stock ou le dossier PMDG : indique les nouveaux chemins, clique sur « Enregistrer », puis sur ce bouton pour recréer les liens cassés de Community.': 'After moving or renaming the storage or PMDG folder: enter the new paths, click “Save”, then this button to recreate the broken links in Community.',
    "Recréer les liens cassés de Community vers le stock et le dossier PMDG actuels ?\n(Pense à enregistrer d'abord les nouveaux chemins.)": 'Recreate the broken links in Community towards the current storage and PMDG folders?\n(Remember to save the new paths first.)',
    '%d lien(s) réparé(s).': '%d link(s) repaired.',
    '\n\nIntrouvables (ni dans le stock, ni dans le dossier PMDG) :\n%s': '\n\nNot found (neither in storage nor in the PMDG folder):\n%s',
    # MSFS 2024
    '%s existe déjà mais ne pointe pas vers %s : vérifie la lettre du disque dans les Paramètres.': '%s already exists but does not point to %s: check the drive letter in the Settings.',
    'Dossier Community MSFS 2020 :': 'MSFS 2020 Community folder:',
    'Dossier Community MSFS 2024 :': 'MSFS 2024 Community folder:',
    'Cherche le dossier Community de MSFS 2024 installé avec Steam': 'Looks for the Community folder of MSFS 2024 installed with Steam',
    'Lettre du disque du stock sous Windows :': 'Drive letter of the storage folder under Windows:',
    'Aucun dossier Community de MSFS 2024 trouvé dans les bibliothèques Steam.\nChoisis-le avec « Parcourir… ».': 'No MSFS 2024 Community folder found in the Steam libraries.\nChoose it with “Browse…”.',
    'Dossier Community de MSFS 2024 trouvé :\n%s\n\nVérifie, puis clique sur « Enregistrer ».': 'MSFS 2024 Community folder found:\n%s\n\nCheck, then click “Save”.',
    # Lancement des simulateurs
    'Lancer MSFS %s': 'Launch MSFS %s',
    'Lance le simulateur avec Steam': 'Launches the simulator with Steam',
    '%s est déjà en route.': '%s is already running.',
    'Impossible de lancer %s : la commande xdg-open est introuvable.':
        'Cannot launch %s: the xdg-open command was not found.',
    # Raccourcis
    'Gérer les mods de MSFS 2020 et 2024 avec des liens': 'Manage MSFS 2020 and 2024 mods with links',
    'Dans le menu des applications': 'In the applications menu',
    'Sur le bureau': 'On the desktop',
    "Cocher crée le raccourci, décocher le supprime (sans avoir à cliquer sur « Enregistrer »).":
        'Ticking creates the shortcut, unticking removes it (no need to click “Save”).',
    "Raccourcis de l'outil :": 'Tool shortcuts:',
    # Auteur
    'Créé par iky_tg — licence MIT': 'Created by iky_tg — MIT licence',
    'Langue * :': 'Language *:',
    "* Pris en compte au prochain lancement de l'outil.": '* Applied the next time the tool starts.',
    'Aide': 'Help',
    "Les dossiers de catégories déjà créés dans le stock gardent leur nom. Pour les renommer dans la nouvelle langue, regarde l'onglet Aide.": 'Category folders already created in the storage folder keep their name. To rename them in the new language, see the Help tab.',
    'Type de la scenery :': 'Scenery type:',
    "Automatique (d'après la base des aéroports)": 'Automatic (from the airport database)',
    'Objets, sans aérodrome': 'Objects, no airfield',
    'Principe': 'How it works',
    "Tes mods sont rangés dans un dossier de stockage, classés par catégorie. Dans le dossier Community, l'outil les remplace par des liens : cocher la case d'un mod crée son lien (le mod est actif), la décocher enlève le lien (le mod n'est plus chargé). Rien n'est supprimé : le mod reste dans le stock.": "Your mods are kept in a storage folder, sorted by category. In the Community folder, the tool replaces them with links: ticking a mod's box creates its link (the mod is active), unticking it removes the link (the mod is no longer loaded). Nothing is deleted: the mod stays in the storage folder.",
    'Premier réglage': 'First setup',
    "Au premier lancement, l'outil cherche les dossiers Community de MSFS 2020 et de MSFS 2024 dans les bibliothèques Steam. S'il ne les trouve pas, choisis-les dans l'onglet Paramètres avec « Parcourir… » (un seul suffit), puis clique sur « Enregistrer ». Ensuite, sélectionne des mods « Dans Community » dans l'onglet Mods et clique sur « Déplacer vers le stock ».": "On first launch, the tool looks for the MSFS 2020 and MSFS 2024 Community folders in the Steam libraries. If it can't find them, choose them in the Settings tab with “Browse…” (one is enough), then click “Save”. Then select “In Community” mods in the Mods tab and click “Move to storage”.",
    'Renommer les dossiers des catégories': 'Renaming the category folders',
    "L'outil ne renomme jamais un dossier existant du stock : si tes dossiers de catégories ont été créés dans une autre langue (par exemple « Aircraft » alors que l'outil est maintenant en français), ils gardent leur nom. Pour les renommer : 1. ferme l'outil ; 2. renomme les dossiers dans le stock avec ton gestionnaire de fichiers (par exemple « Aircraft » en « Avions ») ; 3. rouvre l'outil et clique sur « Réparer les liens » dans l'onglet Paramètres. Ne saute pas l'étape 3 : sans elle, le simulateur ne trouve plus les mods actifs de ces dossiers.": "The tool never renames an existing folder of the storage folder: if your category folders were created in another language (for example “Avions” while the tool is now in English), they keep their name. To rename them: 1. close the tool; 2. rename the folders in the storage folder with your file manager (for example “Avions” to “Aircraft”); 3. open the tool again and click “Repair links” in the Settings tab. Don't skip step 3: without it, the simulator no longer finds the active mods of these folders.",
    'Déplacer ou renommer le stock': 'Moving or renaming the storage folder',
    "Après avoir déplacé ou renommé le dossier de stockage (ou celui des livrées PMDG), indique les nouveaux chemins dans l'onglet Paramètres, clique sur « Enregistrer », puis sur « Réparer les liens ».": 'After moving or renaming the storage folder (or the PMDG liveries folder), enter the new paths in the Settings tab, click “Save”, then “Repair links”.',
    'Disques NTFS (double démarrage avec Windows)': 'NTFS drives (dual boot with Windows)',
    "Sur un disque NTFS, l'outil crée de vraies jonctions Windows : tes mods restent actifs sous Windows et dans le Linker de bad2000. Indique dans l'onglet Paramètres la lettre que Windows donne au disque du stock (par exemple E:). Le stock et le dossier Community doivent être sur le même disque NTFS.": "On an NTFS drive, the tool creates real Windows junctions: your mods stay active under Windows and in bad2000's Linker. In the Settings tab, enter the letter Windows gives to the storage drive (for example E:). The storage folder and the Community folder must be on the same NTFS drive.",
    'Carte': 'Map',
    "L'onglet Carte place tes scenery sur une carte du monde. Choisis une scenery dans la liste, puis clique sur la carte pour la placer (le clic s'accroche à l'aérodrome le plus proche), ou tape un code ICAO. Les terrains sont colorés selon leur altitude. Clic droit sur une scenery de la liste : choisir son type à la main. Clic dans la zone vide sous la liste, ou Échap : plus rien de choisi.": 'The Map tab places your sceneries on a world map. Choose a scenery in the list, then click on the map to place it (the click snaps to the nearest airfield), or type an ICAO code. Airfields are colored by elevation. Right-click a scenery in the list: choose its type by hand. Click in the empty area below the list, or press Esc: nothing is selected any more.',
    'Pendant que le simulateur tourne': 'While the simulator is running',
    "MSFS ne lit le dossier Community qu'à son démarrage : un mod activé ou désactivé pendant que le simulateur tourne ne change qu'au lancement suivant. Il vaut mieux quitter le simulateur avant de faire des changements.": 'MSFS only reads the Community folder when it starts: a mod activated or deactivated while the simulator is running only changes at the next launch. It is best to quit the simulator before making changes.',
    'Signaler un problème ou proposer une idée': 'Reporting a problem or suggesting an idea',
    "Ouvre une « issue » sur la page GitHub de l'outil (lien en bas de l'onglet Paramètres), ou laisse un commentaire sur flightsim.to.": "Open an “issue” on the tool's GitHub page (link at the bottom of the Settings tab), or leave a comment on flightsim.to.",
    "Contributeurs : %s": "Contributors: %s",
    "Type": "Type",
    "Légende": "Legend",
    "Déplacer « %s » ici ?": "Move “%s” here?",
    "Altitude du terrain": "Field elevation",
    "altitude inconnue": "unknown elevation",
    "Tes sceneries": "Your sceneries",
    "(d'après le nom)": "(from the name)",
    "Grand aéroport": "Major airport",
    "Aéroport": "Airport",
    "Aérodrome": "Airfield",
    "Militaire": "Military",
    "Héliport": "Heliport",
    "Hydrobase": "Seaplane base",
    "Ballons": "Balloonport",
    "traduction allemande, tests": "German translation, testing",
    "Code écrit avec l'aide de Claude (Anthropic)": 'Code written with the help of Claude (Anthropic)',
}


if __name__ == "__main__":
    if len(sys.argv) != 2 or not re.fullmatch(r"[a-z]{2,3}", sys.argv[1]):
        print("Usage : python3 textes.py <code de langue>   (par ex. de, es, it)")
        sys.exit(1)
    fichier, total, faites = creer_modele(sys.argv[1])
    print("%s : %d textes, dont %d déjà traduits." % (fichier, total, faites))
