#!/usr/bin/env python3
# Actions de l'Addon Linker : activer, désactiver, déplacer, changer de catégorie.
# Les liens créés sont des jonctions Windows (compatibles avec Windows et le Linker de bad2000).
import os
import re
import shutil
import struct
import time

import config
import moteur
from textes import T

CARACTERES_INTERDITS = re.compile(r'[\\/:*?"<>|]')


def nom_de_dossier(categorie):
    # Nom de catégorie utilisable comme nom de dossier NTFS.
    propre = CARACTERES_INTERDITS.sub("_", categorie).strip().rstrip(".")
    return propre or moteur.nom_categorie("À classer")


def _racine_montage(chemin):
    chemin = os.path.realpath(chemin)
    while not os.path.ismount(chemin):
        chemin = os.path.dirname(chemin)
    return chemin


def type_de_disque(chemin):
    # Type de système de fichiers du disque qui contient ce chemin (ext4, fuseblk...).
    racine = _racine_montage(chemin)
    try:
        with open("/proc/mounts", encoding="utf-8") as f:
            for ligne in f:
                parties = ligne.split()
                if len(parties) < 3:
                    continue
                point = parties[1].replace("\\040", " ")
                if point == racine:
                    return parties[2]
    except OSError:
        pass
    return ""


def est_ntfs(chemin):
    return type_de_disque(chemin) in ("fuseblk", "ntfs", "ntfs3", "ntfs-3g")


def _donnees_jonction(cible_windows):
    substitut = ("\\??\\" + cible_windows + "\\").encode("utf-16-le")
    affiche = cible_windows.encode("utf-16-le")
    chemins = substitut + b"\x00\x00" + affiche + b"\x00\x00"
    corps = struct.pack(
        "<HHHH", 0, len(substitut), len(substitut) + 2, len(affiche)
    ) + chemins
    return struct.pack("<IHH", 0xA0000003, len(corps), 0) + corps


def _attendre_lien(chemin, delai=2.5):
    # Le système met environ 1 seconde à reconnaître une jonction toute neuve.
    fin = time.time() + delai
    while time.time() < fin:
        if os.path.islink(chemin):
            return True
        time.sleep(0.1)
    return os.path.islink(chemin)


def creer_jonction(lien, cible):
    if not est_ntfs(os.path.dirname(lien)):
        # Disque Linux (ext4...) : un lien symbolique ordinaire suffit.
        os.symlink(os.path.realpath(cible), lien)
        return
    racine = _racine_montage(cible)
    lettre = config.charger().get("lettre_windows", "E:")
    racine_lien = _racine_montage(os.path.dirname(lien))
    if racine_lien != racine:
        # Jonction vers un autre disque NTFS (ex. Community de MSFS 2024 sur D:,
        # stock sur E:) : Windows la suit directement, mais sous Linux ntfs-3g
        # la traduit en <disque du lien>/.NTFS-3G/E:/..., d'où ce petit lien.
        if not est_ntfs(cible):
            raise OSError(T("Le stock et Community doivent être sur le même disque NTFS."))
        _preparer_autre_disque(racine_lien, racine, lettre)
    relatif = os.path.relpath(os.path.realpath(cible), racine).replace("/", "\\")
    cible_windows = lettre + "\\" + relatif
    os.mkdir(lien)
    try:
        os.setxattr(
            lien, "system.ntfs_reparse_data",
            _donnees_jonction(cible_windows), follow_symlinks=False,
        )
    except OSError:
        os.rmdir(lien)
        raise
    _attendre_lien(lien)


def _preparer_autre_disque(racine_lien, racine_cible, lettre):
    # Crée <racine_lien>/.NTFS-3G/<lettre> -> <racine_cible> s'il manque.
    dossier = os.path.join(racine_lien, ".NTFS-3G")
    raccourci = os.path.join(dossier, lettre.upper())
    if os.path.lexists(raccourci):
        if os.path.realpath(raccourci) != os.path.realpath(racine_cible):
            raise OSError(T(
                "%s existe déjà mais ne pointe pas vers %s : "
                "vérifie la lettre du disque dans les Paramètres."
            ) % (raccourci, racine_cible))
        return
    os.makedirs(dossier, exist_ok=True)
    os.symlink(racine_cible, raccourci)


def _supprimer_lien(chemin):
    # Supprime un lien, en attendant qu'il soit reconnu s'il vient d'être créé.
    if _attendre_lien(chemin):
        os.unlink(chemin)
    else:
        raise OSError(T(
            "Le lien n'est pas encore reconnu par le système, réessaie dans "
            "quelques secondes : %s"
        ) % os.path.basename(chemin))


SIMULATEURS = ("2020", "2024")


def community_de(simulateur):
    # Dossier Community où créer les liens pour ce simulateur.
    if simulateur == "2024":
        if not moteur.COMMUNITY_2024 or not os.path.isdir(moteur.COMMUNITY_2024):
            raise FileNotFoundError(T("Dossier Community de MSFS 2024 introuvable."))
        return moteur.COMMUNITY_2024
    if not os.path.isdir(moteur.COMMUNITY):
        raise FileNotFoundError(T("Dossier Community de MSFS 2020 introuvable."))
    return moteur.COMMUNITY


def emplacement(nom, simulateur):
    # Où se trouve le mod pour ce simulateur. Pour la 2024, Community2024
    # passe d'abord (c'est lui que MSFS 2024 utilise s'il y est).
    if simulateur == "2024":
        if "/" in nom:
            # Livrée interne PMDG : dans le paquet de livrées de la 2024.
            parties = nom.split("/")
            airplanes = moteur.airplanes_2024(parties[0])
            if not airplanes:
                raise FileNotFoundError(T("Paquet PMDG absent de MSFS 2024 : %s") % parties[0])
            return os.path.join(airplanes, parties[-1])
        for dossier in reversed(moteur.dossiers_community_2024()):
            chemin = os.path.join(dossier, nom)
            if os.path.lexists(chemin):
                return chemin
    return os.path.join(community_de(simulateur), nom)


def communities():
    # Dossiers Community des deux simulateurs (une seule fois s'ils sont partagés).
    resultat = []
    for dossier in (moteur.COMMUNITY, moteur.COMMUNITY_2024):
        if dossier and os.path.isdir(dossier):
            if os.path.realpath(dossier) not in [os.path.realpath(d) for d in resultat]:
                resultat.append(dossier)
    return resultat


def _dans_stock(nom):
    if "/" in nom:
        return os.path.lexists(destination_stock(nom))
    return bool(moteur.trouver_dans_stock(nom))


def categorie_par_defaut(nom, chemin=None):
    # Catégorie d'un vrai dossier de Community : choix de l'utilisateur, sinon automatique.
    chemin = chemin or os.path.join(moteur.COMMUNITY, nom)
    manifest = moteur.lire_manifest(chemin) or {}
    return config.charger_categories().get(nom) or moteur.categorie_auto(chemin, manifest)


def destination_stock(nom, categorie=None, chemin=None):
    # Où ranger un mod dans le stock.
    parties = nom.split("/")
    if len(parties) > 1:
        return os.path.join(moteur.dossier_paquet_pmdg(parties[0]), parties[-1])
    categorie = categorie or categorie_par_defaut(nom, chemin)
    return os.path.join(moteur.STOCK, nom_de_dossier(categorie), nom)


def activer(nom, simulateur="2020"):
    # Mod du stock : crée dans le Community du simulateur une jonction vers lui.
    lien, source = moteur.chemins(nom)
    if simulateur == "2024":
        deja = emplacement(nom, "2024")
        if os.path.lexists(deja):
            raise FileExistsError(T("Déjà présent dans MSFS 2024 : %s") % nom)
        if "/" in nom:
            lien = deja  # dans le paquet PMDG de livrées de la 2024
        else:
            lien = os.path.join(community_de("2024"), nom)
    else:
        community_de("2020")  # erreur claire si MSFS 2020 n'est pas là
    if not os.path.isdir(source):
        raise FileNotFoundError(T("Absent du stock : %s") % nom)
    if os.path.lexists(lien):
        raise FileExistsError(T("Déjà présent dans Community : %s") % nom)
    creer_jonction(lien, source)


def desactiver(nom, simulateur="2020"):
    # Lien : on le supprime (le mod reste dans le stock).
    # Vrai dossier : on le range dans le stock, sans lien.
    chemin = emplacement(nom, simulateur)
    if os.path.islink(chemin):
        os.unlink(chemin)
    elif os.path.lexists(chemin) and _dans_stock(nom):
        # Le mod est déjà dans le stock : c'est forcément un lien pas encore reconnu.
        _supprimer_lien(chemin)
    elif os.path.isdir(chemin):
        destination = destination_stock(nom, chemin=chemin)
        os.makedirs(os.path.dirname(destination), exist_ok=True)
        shutil.move(chemin, destination)
    else:
        raise FileNotFoundError(T("Absent de Community : %s") % nom)


def ranger_en_stock(nom, categorie=None, simulateur="2020"):
    # Vrai dossier de Community : déplacé dans le stock, remplacé par une jonction.
    chemin = emplacement(nom, simulateur)
    if os.path.islink(chemin) or not os.path.isdir(chemin):
        raise ValueError(T("Ce n'est pas un vrai dossier de Community : %s") % nom)
    if _dans_stock(nom):
        raise FileExistsError(T("Déjà présent dans le stock : %s") % nom)
    destination = destination_stock(nom, categorie, chemin)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    shutil.move(chemin, destination)
    if os.path.basename(os.path.dirname(chemin)) == "Community2024":
        # Le lien va dans le Community de la 2024, pas dans Community2024.
        activer(nom, "2024")
    else:
        activer(nom, simulateur)


def recreer_lien(nom):
    # Remplace un ancien lien par une jonction Windows vers le même mod du stock.
    lien, source = moteur.chemins(nom)
    if not os.path.lexists(lien):
        raise ValueError(T("Ce n'est pas un lien : %s") % nom)
    if not os.path.isdir(source):
        raise FileNotFoundError(T("Absent du stock : %s") % nom)
    _supprimer_lien(lien)
    creer_jonction(lien, source)


def changer_categorie(nom, nouvelle):
    # Déplace un mod rangé dans le dossier de la nouvelle catégorie.
    if "/" in nom:
        raise ValueError(T("Catégorie non modifiable pour une livrée interne : %s") % nom)
    source = moteur.trouver_dans_stock(nom)
    if not source:
        raise ValueError(T("Ce mod n'est pas dans le stock : %s") % nom)
    destination = os.path.join(moteur.STOCK, nom_de_dossier(nouvelle), nom)
    if os.path.abspath(source) == os.path.abspath(destination):
        return
    if os.path.lexists(destination):
        raise FileExistsError(T("Déjà présent dans cette catégorie : %s") % nom)
    # Liens vers ce mod dans les deux simulateurs (à recréer après le déplacement).
    liens_actifs = []
    for dossier in communities():
        lien = os.path.join(dossier, nom)
        # Dans la 2020 on garde l'ancienne règle (un lien tout neuf peut ne pas
        # encore être reconnu) ; dans la 2024, seulement les vrais liens.
        if os.path.islink(lien) or (dossier == moteur.COMMUNITY and os.path.lexists(lien)):
            liens_actifs.append(lien)
    for lien in liens_actifs:
        _supprimer_lien(lien)
    os.makedirs(os.path.dirname(destination), exist_ok=True)
    shutil.move(source, destination)
    ancien_dossier = os.path.dirname(source)
    if os.path.abspath(ancien_dossier) != os.path.abspath(moteur.STOCK):
        try:
            os.rmdir(ancien_dossier)  # supprimé seulement s'il est vide
        except OSError:
            pass
    for lien in liens_actifs:
        creer_jonction(lien, destination)


def remettre_dans_community(nom, simulateur="2020"):
    # Mod du stock : supprime son lien dans le Community de ce simulateur
    # (s'il existe), puis remet le vrai dossier à la place.
    # Renvoie le nouveau chemin du mod.
    if "/" in nom:
        return _remettre_livree_interne(nom, simulateur)
    source = moteur.trouver_dans_stock(nom)
    if not source:
        raise FileNotFoundError(T("Absent du stock : %s") % nom)
    # Le lien de l'autre simulateur serait cassé : on demande d'abord de le
    # désactiver.
    if simulateur == "2024":
        if os.path.islink(os.path.join(moteur.COMMUNITY, nom)):
            raise ValueError(T("Actif dans MSFS 2020 : désactive-le d'abord dans la 2020 : %s") % nom)
        dossiers = moteur.dossiers_community_2024()
    else:
        if moteur.etat_2024(nom, True) == "actif (lien)":
            raise ValueError(T("Actif dans MSFS 2024 : désactive-le d'abord dans la 2024 : %s") % nom)
        dossiers = [moteur.COMMUNITY]
    for dossier in dossiers:
        lien = os.path.join(dossier, nom)
        if os.path.islink(lien):
            _supprimer_lien(lien)
    destination = os.path.join(community_de(simulateur), nom)
    if os.path.lexists(destination):
        raise FileExistsError(T("Un dossier du même nom existe déjà : %s") % destination)
    shutil.move(source, destination)
    ancien_dossier = os.path.dirname(source)
    if os.path.abspath(ancien_dossier) != os.path.abspath(moteur.STOCK):
        try:
            os.rmdir(ancien_dossier)  # supprimé seulement s'il est vide
        except OSError:
            pass
    return destination


def _remettre_livree_interne(nom, simulateur):
    # Livrée tierce PMDG rangée : supprime son lien dans le paquet de livrées
    # de ce simulateur et remet le vrai dossier à sa place.
    source = destination_stock(nom)
    if not os.path.isdir(source):
        raise FileNotFoundError(T("Absent du stock : %s") % nom)
    # Le lien de l'autre simulateur serait cassé : on demande d'abord de le
    # désactiver.
    if simulateur == "2024":
        if os.path.islink(os.path.join(moteur.COMMUNITY, nom)):
            raise ValueError(T("Actif dans MSFS 2020 : désactive-le d'abord dans la 2020 : %s") % nom)
    else:
        try:
            lien_2024 = emplacement(nom, "2024")
        except FileNotFoundError:
            lien_2024 = None  # paquet absent de la 2024
        if lien_2024 and os.path.islink(lien_2024):
            raise ValueError(T("Actif dans MSFS 2024 : désactive-le d'abord dans la 2024 : %s") % nom)
    destination = emplacement(nom, simulateur)
    if os.path.islink(destination):
        _supprimer_lien(destination)
    if os.path.lexists(destination):
        raise FileExistsError(T("Un dossier du même nom existe déjà : %s") % destination)
    shutil.move(source, destination)
    try:
        os.rmdir(os.path.dirname(source))  # dossier du paquet, s'il est vide
    except OSError:
        pass
    return destination


def migrer_livrees_pmdg():
    # Déplace les livrées internes PMDG de l'ancien emplacement (STOCK/_paquet,
    # vu comme une catégorie par le Linker de bad2000) vers le dossier voisin
    # du stock, et recrée leur jonction si elles étaient actives.
    # Renvoie (nombre de livrées déplacées, liste d'erreurs).
    base = moteur.dossier_pmdg()
    if base is None or not os.path.isdir(moteur.STOCK):
        return 0, []
    deplacees = 0
    erreurs = []
    for dossier in sorted(os.listdir(moteur.STOCK), key=str.lower):
        ancien = os.path.join(moteur.STOCK, dossier)
        if not dossier.startswith("_") or not os.path.isdir(ancien):
            continue
        paquet = dossier[1:]
        nouveau = os.path.join(base, paquet)
        airplanes = moteur.dossier_airplanes(os.path.join(moteur.COMMUNITY, paquet))
        for nom in sorted(os.listdir(ancien), key=str.lower):
            source = os.path.join(ancien, nom)
            if os.path.islink(source) or not os.path.isdir(source):
                continue
            destination = os.path.join(nouveau, nom)
            if os.path.lexists(destination):
                erreurs.append(T("Déjà présent dans le stock : %s") % nom)
                continue
            lien = os.path.join(airplanes, nom) if airplanes else None
            actif = bool(lien) and os.path.islink(lien)
            try:
                os.makedirs(nouveau, exist_ok=True)
                if actif:
                    _supprimer_lien(lien)
                os.rename(source, destination)
                if actif:
                    creer_jonction(lien, destination)
                deplacees += 1
            except OSError as erreur:
                erreurs.append(nom + " : " + str(erreur))
        try:
            os.rmdir(ancien)  # supprimé seulement s'il est vide
        except OSError:
            pass
    return deplacees, erreurs


def _lien_casse(chemin):
    # Vrai pour un lien (ou une jonction) dont la cible n'existe plus.
    return os.path.islink(chemin) and not os.path.exists(chemin)


def reparer_liens():
    # Après un déplacement ou un renommage du stock (ou du dossier PMDG) :
    # retrouve la cible de chaque lien cassé de Community et recrée le lien.
    # Renvoie (nombre de liens réparés, liste des mods introuvables).
    repares = 0
    introuvables = []
    # Liens de MSFS 2024 (mods, puis livrées internes PMDG).
    if moteur.COMMUNITY_2024 and os.path.isdir(moteur.COMMUNITY_2024) and (
        os.path.realpath(moteur.COMMUNITY_2024) != os.path.realpath(moteur.COMMUNITY)
    ):
        for nom in sorted(os.listdir(moteur.COMMUNITY_2024), key=str.lower):
            lien = os.path.join(moteur.COMMUNITY_2024, nom)
            if not _lien_casse(lien):
                continue
            cible = moteur.trouver_dans_stock(nom)
            if not cible:
                introuvables.append("2024 : " + nom)
                continue
            try:
                _supprimer_lien(lien)
                creer_jonction(lien, cible)
                repares += 1
            except OSError as erreur:
                introuvables.append("2024 : " + nom + " : " + str(erreur))
        # Livrées tierces PMDG dans les paquets de livrées de la 2024.
        for paquet in sorted(os.listdir(moteur.COMMUNITY_2024), key=str.lower):
            if not moteur.est_conteneur(paquet):
                continue
            airplanes = moteur.airplanes_2024(paquet)
            if not airplanes:
                continue
            for livree in sorted(os.listdir(airplanes), key=str.lower):
                lien_livree = os.path.join(airplanes, livree)
                if not _lien_casse(lien_livree):
                    continue
                cible = os.path.join(moteur.dossier_paquet_pmdg(paquet), livree)
                if not os.path.isdir(cible):
                    introuvables.append("2024 : " + paquet + "/" + livree)
                    continue
                try:
                    _supprimer_lien(lien_livree)
                    creer_jonction(lien_livree, cible)
                    repares += 1
                except OSError as erreur:
                    introuvables.append("2024 : " + livree + " : " + str(erreur))
    if not os.path.isdir(moteur.COMMUNITY):
        return repares, introuvables
    for nom in sorted(os.listdir(moteur.COMMUNITY), key=str.lower):
        lien = os.path.join(moteur.COMMUNITY, nom)
        if _lien_casse(lien):
            cible = moteur.trouver_dans_stock(nom)
            if not cible:
                introuvables.append(nom)
                continue
            try:
                _supprimer_lien(lien)
                creer_jonction(lien, cible)
                repares += 1
            except OSError as erreur:
                introuvables.append(nom + " : " + str(erreur))
            continue
        # Livrées tierces à l'intérieur d'un paquet PMDG.
        if not moteur.est_conteneur(nom) or not os.path.isdir(lien):
            continue
        airplanes = moteur.dossier_airplanes(lien)
        if not airplanes:
            continue
        for livree in sorted(os.listdir(airplanes), key=str.lower):
            lien_livree = os.path.join(airplanes, livree)
            if not _lien_casse(lien_livree):
                continue
            cible = None
            for paquet, dossier in moteur.dossiers_livrees_rangees():
                candidat = os.path.join(dossier, livree)
                if paquet == nom and os.path.isdir(candidat):
                    cible = candidat
                    break
            if not cible:
                introuvables.append(nom + "/" + livree)
                continue
            try:
                _supprimer_lien(lien_livree)
                creer_jonction(lien_livree, cible)
                repares += 1
            except OSError as erreur:
                introuvables.append(livree + " : " + str(erreur))
    return repares, introuvables
