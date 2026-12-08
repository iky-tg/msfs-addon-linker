# Contexte du projet MSFS Addon Linker (Linux)

À lire en premier dans une nouvelle conversation avec Claude.

## 1. Objectif

Outil GTK pour MSFS 2020 sous Linux, inspiré du *MSFS Addons Linker 2020/2024* de bad2000 (flightsim.to). Les mods sont déplacés hors du dossier Community (disque NTFS) vers un stock rangé par catégories, et remplacés par des liens, activables et désactivables à la demande. Compatibilité visée avec le Linker de bad2000 sous Windows. MSFS 2024 : non possédé, donc non testable. L'outil doit aussi fonctionner pour les utilisateurs qui n'ont MSFS 2020 que sous Linux via Steam, quel que soit le système de fichiers de Community (NTFS, ext4...) : jonctions Windows sur NTFS, liens symboliques ailleurs.

Demandes initiales encore à traiter : carte du monde pour les scenery (voir §7).

## 2. Utilisateur et façon de travailler

- Francophone, débutant en code : expliquer simplement.
- Avancer étape par étape, UNE étape à la fois. Pour chaque outil à utiliser, dire où le télécharger et comment l'installer sous Linux (apt de préférence).
- Il édite avec `xed` (éditeur de Linux Mint) en collant le code, lance avec `python3 ~/Projets/addon-linker/gui.py` ou le lanceur du menu, et colle les sorties du terminal ou des captures d'écran.
- Son crédit d'utilisation est limité : réponses courtes ; ne pas redonner un fichier entier quand une modification ciblée suffit (indiquer le texte exact à chercher et son remplacement) ; ne pas résumer la conversation ; demander à voir un fichier du dépôt plutôt que de le deviner.
- Il aime avoir des tests concrets à faire après chaque étape.

## 3. Environnement

- Linux Mint 22.3 Cinnamon, Python 3.12.3, GTK 3 (PyGObject), PC portable Acer Nitro AN515-58.
- MSFS 2020 via Steam/Proton ; disque NTFS monté en `/mnt/GamesStor` (ntfs-3g, type `fuseblk`), vu comme `E:` sous Windows (double démarrage).
- Community : `/mnt/GamesStor/Microsoft Flight Simulator/Packages/Community`.
- Stock : `/mnt/GamesStor/MSFS_Addons_Stock` (même partition obligatoire).
- ~175 mods (livrées A320, PMDG, FlyByWire, scenery, outils).

## 4. Découvertes techniques (ne pas les réapprendre)

1. **Les liens symboliques créés par ntfs-3g sont de type Interix** : fichiers de 98 octets, attribut système, que Windows et le Linker ignorent (affichés rouges, absents du panneau Community). Ils fonctionnent pour MSFS sous Linux mais pas sous Windows.
2. **Solution : créer de vraies jonctions Windows depuis Linux.** On crée un dossier vide (`os.mkdir`) puis `os.setxattr(chemin, "system.ntfs_reparse_data", donnees, follow_symlinks=False)`. Format identique à `mklink /J` et au Linker (vérifié avec `fsutil reparsepoint query`) : tag `0xA0000003`, `struct.pack("<IHH", tag, len(corps), 0)` + `struct.pack("<HHHH", 0, len(substitut), len(substitut)+2, len(affiche))` + nom substitut UTF-16-LE `\??\E:\chemin\` (avec backslash final) + `00 00` + nom affiché `E:\chemin` + `00 00`. La lettre du disque est un réglage (`lettre_windows`, défaut `E:`).
3. Sous Linux, ces jonctions apparaissent comme des liens symboliques vers `/mnt/GamesStor/...` (chemin absolu avec `/` final), lisibles et supprimables avec `os.unlink` ou `rm` (le mod cible n'est pas touché). Lire `system.ntfs_reparse_data` avec `os.getxattr` donne une erreur E/S (sans importance).
4. **Cache FUSE d'environ 1 s** : juste après sa création, une jonction est vue comme un dossier vide ordinaire. `liens.py` attend la reconnaissance (`_attendre_lien`) et ne déplace jamais un dossier déjà présent dans le stock. Ne jamais utiliser `shutil.rmtree` sur un lien ou une jonction.
5. **Casse** : le dossier est `SimObjects/AirPlanes` (P majuscule) chez certains mods ; toujours chercher sans tenir compte de la casse.
6. **`content_type` du manifest est peu fiable** (livrées marquées AIRCRAFT, types fantaisistes, vides). La catégorie de départ combine le type, la présence de `flight_model.cfg` (avion) ou non (livrée), `html_ui`, etc.
7. **Miniatures** : `ContentInfo/<sous-dossier>/Thumbnail.jpg` (casse variable), ou pour les livrées `SimObjects/.../texture.xxx/thumbnail_small.JPG`. Recherche limitée à 6 niveaux et 400 dossiers par mod.
8. **PMDG** : les paquets `pmdg-aircraft-*-liveries` contiennent les livrées officielles (noms contenant `_or_`) et des livrées tierces (flightsim.to) dans `SimObjects/Airplanes`. Les livrées tierces peuvent être liées une par une (jonction dans le dossier PMDG, cible dans `STOCK/_<paquet>/<livrée>`) : MSFS les accepte. Leur clé interne est le chemin relatif (`pmdg-aircraft-77f-liveries/SimObjects/Airplanes/<livrée>`).
9. **Linker de bad2000** (Windows) : ses « dossiers personnalisés » sont de vrais sous-dossiers de la bibliothèque, d'où le stock rangé par catégories. Il reconnaît les jonctions (même créées depuis Linux) et ignore les liens Interix. Il affiche `_pmdg-...` comme un dossier. Un utilisateur a signalé que « Launch Simulator » peut nettoyer Community : ne pas le tester sur le vrai Community. Réglages du Linker : `C:\ProgramData\msfs addons linker`.
10. Les paquets gérés par des installateurs externes (PMDG Operations Center, FlyByWire) peuvent remplacer un lien par un vrai dossier à la mise à jour : protégés par défaut.
11. **Disques Linux (ext4, etc.)** : le type de disque est lu dans `/proc/mounts` (`liens.type_de_disque`, `liens.est_ntfs`). Hors NTFS (`fuseblk`, `ntfs`, `ntfs3`), `creer_jonction` crée un lien symbolique ordinaire vers le chemin réel du mod : pas de lettre de disque, pas d'obligation d'avoir le stock sur le même disque. Cycle ranger / désactiver / activer / remettre testé sur un faux Community en ext4 ; **non testé avec MSFS lui-même**.
12. **Community Steam/Proton** : Steam est installé dans `~/.local/share/Steam`, `~/.steam/steam`, `~/.steam/debian-installation` (Mint/Debian) ou `~/.var/app/com.valvesoftware.Steam/data/Steam` (Flatpak) (`config.BASES_STEAM`). Les autres bibliothèques (autres disques) sont listées dans `steamapps/libraryfolders.vdf` (lignes `"path"`), lues par `config.bibliotheques_steam()`. Le préfixe Proton de MSFS 2020 est `<bibliothèque>/steamapps/compatdata/1250410/pfx`. Le vrai emplacement des paquets est dans `pfx/drive_c/users/steamuser/AppData/Roaming/Microsoft Flight Simulator/UserCfg.opt`, ligne `InstalledPackagesPath "Z:\mnt\GamesStor\Microsoft Flight Simulator\Packages"` : chemin Windows traduit en chemin Linux grâce aux lettres de disque de Proton (`pfx/dosdevices/z:` -> `/`) par `config.community_selon_usercfg()`. À défaut, Community par défaut : `pfx/drive_c/users/steamuser/AppData/Roaming/Microsoft Flight Simulator/Packages/Community`. `config.chercher_community()` essaie tout cela ; s'il trouve, il remplace les chemins par défaut, et le stock par défaut est donné par `config.stock_par_defaut()` : à la racine du disque de Community si ce disque n'est pas celui du dossier personnel (obligatoire sur NTFS), sinon `~/MSFS_Addons_Stock`. Les réglages enregistrés restent prioritaires.

13. **Fichiers `.bgl`** (scenery compilées) : signature `01 02 92 19`, nombre de sections à `0x14`, tableau des sections à `0x38` (20 octets : type, ?, nb de sous-sections, début, taille), sous-sections de 16 octets (id, nb de fiches, début, taille). Section `0x03` = aéroports : fiche `0x56` (MSFS), longitude/latitude en `uint32` à `+0x0C`/`+0x10`, code ICAO compressé à `+0x28` (décalé de 5 bits, base 38 : chiffres 2-11, lettres 12-37). Section `0x25` = objets posés : fiches (id 2 octets, taille 2 octets, longitude, latitude à `+4`/`+8`). Conversion : `lon = x*360/(3*2^28) - 180`, `lat = 90 - y*180/(2*2^28)`. Une fiche aéroport peut en contenir plusieurs (taille de fiche en `uint32` à `+2`, fiches à la suite) ; un pack peut avoir un aéroport par fichier (Seychelles : 24 aéroports dans 21 fichiers). Sans aéroport, position = point médian des objets (résiste à quelques objets égarés, par exemple 2 objets aux Bahamas dans le mod chornobyl) ; si la moitié centrale s'étale sur plus de 1°, pas de position. Ne lire que l'en-tête et les fiches utiles (certains `.bgl` font des centaines de Mo) ; ignorer les dossiers `texture` et `model` ; 50 fichiers max par mod ; résultat gardé en mémoire.

## 5. Architecture (dossier du projet)

- `gui.py` : fenêtre GTK 3 (onglets Mods et Paramètres), filtres à choix multiples (`SelecteurMultiple`), zoom des images (double-clic ou survol), clic droit pour verrouiller/déverrouiller, bouton de déplacement vers le stock.
- `moteur.py` : lecture de Community et du stock, catégories automatiques, états (`actif (réel)`, `actif (lien)`, `inactif`), livrées internes PMDG, `chemins(nom)`.
- `liens.py` : `creer_jonction`, `activer`, `desactiver`, `ranger_en_stock(nom, categorie)`, `changer_categorie`, `recreer_lien`, `destination_stock`.
- (ajouts de `config.py`) `chercher_community()` : trouve le Community d'une installation Steam/Proton (Steam classique ou Flatpak) ; `charger()` l'utilise comme valeur par défaut, les réglages enregistrés restent prioritaires. `moteur.py` crée le stock au premier lancement si Community existe. `gui.py` : bouton « Remettre dans Community (sans lien) » (`on_remettre_selection`), qui ignore les mods déjà dans Community et les livrées internes PMDG.
- `carte.py` : logique de la carte (aéroports de `extras/aeroports.csv`, code ICAO repéré dans le nom du mod ou son titre, positions choisies à la main dans `~/.config/addon-linker/positions.json`, conversions coordonnées <-> pixels pour une carte plate). `onglet_carte.py` : onglet « Carte » (zone de dessin GTK : zoom à la molette autour de la souris, glisser pour déplacer, grille, aéroports affichés sous 30° de large, clic accroché à un aéroport à moins de 12 pixels, champ « code ICAO ou lat, lon »). Un seul point par scenery ; seuls les mods de catégorie Scenery y figurent. Ordre de recherche de la position (`carte.position_de(nom, titre, chemin)`) : choix manuel, code ICAO connu, puis lecture des `.bgl` du mod (`position_bgl`, voir §4.13). Noms des pays (`extras/pays.csv`, colonnes `nom_fr`/`nom_en`, choix par le réglage `langue`, `fr` par défaut) et des villes (`extras/villes.csv`, triées par importance) affichés selon le niveau de zoom « carte web » (`niveau_de_zoom`, champs `MIN_LABEL`/`MAX_LABEL` et `min_zoom` de Natural Earth). Anti-chevauchement des textes (`place_libre`, liste `occupes`), par priorité : scenery choisie, pays, codes d'aéroport, villes ; max 200 villes nommées.
- `config.py` : réglages dans `~/.config/addon-linker/config.json` (`community`, `stock`, `lettre_windows`, `zoom_mode`, `zoom_delai`, `ignorer_protection`) et `categories.json` (catégories choisies à la main pour les mods pas encore déplacés). `fenetre.json` (`largeur`, `hauteur`, `maximisee`) : taille et agrandissement de la fenêtre, lus par `charger_fenetre()` et écrits à la fermeture par `enregistrer_fenetre()` ; fichier séparé car le bouton Enregistrer des Paramètres réécrit `config.json` en entier.
- `protection.py` : `proteges.json` (`manuel`, `debloques`) et préfixes automatiques `pmdg-aircraft-`, `flybywire-aircraft-`, `flybywire-externaltools-`.
- `miniatures.py` : recherche des images.
- `textes.py` : traduction de l'interface. Les textes restent en français dans le code, entourés de `T("...")` ; `T()` renvoie la traduction du dictionnaire `ANGLAIS` (ou le texte français si elle manque). `langue()` : réglage `langue` (`auto` = langue de Linux via `LANGUAGE`/`LC_ALL`/`LC_MESSAGES`/`LANG`, `fr`, `en`), lu une fois au lancement (changement appliqué au prochain lancement). Pour un texte avec valeur : `T("... %s ...") % valeur` (même nombre de `%s`/`%d` dans la traduction). Valeurs enregistrées (ex. `zoom_mode`) : identifiants français, affichage traduit (`ComboBoxText.append(id, T(texte))`). Comparaisons de libellés traduits : comparer avec `T(...)` (ex. titre de colonne `T("Image")`).
- Catégories (`moteur.CATEGORIES_EN`, `moteur.nom_categorie(fr)`) : noms de base en français avec leur équivalent anglais ; si le dossier existe déjà dans le stock dans l'une des deux langues, il est réutilisé, sinon nom dans la langue de l'outil. Les dossiers existants ne sont jamais renommés (compatibles avec le Linker de bad2000, qui accepte n'importe quel nom de dossier).
- Les anciens scripts de diagnostic (`scan_mods.py`, `scan_etranges.py`, `test_jonction.py`) ont été supprimés du dépôt le 6 décembre 2026.
- `extras/` : lanceur `.desktop` (modèle) et icône SVG.

Organisation du stock : `STOCK/<Catégorie>/<mod>` ; livrées internes PMDG : `STOCK/_<paquet>/<livrée>`. Changer la catégorie d'un mod déplacé déplace son dossier et recrée sa jonction.

## 6. État (fonctionnel et testé dans MSFS 2020 sous Proton, Windows et avec le Linker)

Lecture et classement de tous les mods, miniatures et zoom, filtres, activation et désactivation, déplacement vers le stock, catégories modifiables, livrées PMDG internes, protection des mods non déplaçables avec dérogation, jonctions compatibles Windows et Linker, lanceur et icône.

Au 8 décembre 2026, une très grande partie des mods a été déplacée dans le stock ; quelques-uns restent de vrais dossiers dans Community. Ce n'est plus une tâche suivie : priorité au développement de l'outil.

Ajouts du 5 décembre 2026 : bouton « Remettre dans Community » (testé sur le disque NTFS) ; prise en charge des disques Linux avec liens symboliques et détection du Community Steam/Proton (cycle ranger / désactiver / activer / remettre testé sur un faux Community en ext4, pas encore dans MSFS).

Ajouts du 6 décembre 2026 : nettoyage des fichiers de test ; onglet Carte (6 scenery sur 9 placées automatiquement par code ICAO, les autres à la main ; `FBW-Field`, aéroport fictif de FlyByWire, reste à placer). Données dans `extras/` : fond de carte Natural Earth I (domaine public, réduit à 2048x1024) et liste OurAirports réduite. Piège rencontré : en cairo, `arc()` relie le point courant au début du cercle, d'où `new_path()` avant chaque rond.

Ajouts du 8 décembre 2026 : la fenêtre se rouvre à sa dernière taille, agrandie ou non (`on_taille_changee`, `on_fermeture` dans `gui.py`) ; recherche de MSFS dans toutes les bibliothèques Steam et lecture de `UserCfg.opt` (voir §4.12) ; bouton « Chercher » dans les Paramètres (`on_chercher_community`), qui remplit Community et stock sans enregistrer ; « Enregistrer » propose de créer le dossier de stockage s'il n'existe pas. Tout testé sur la machine de l'utilisateur (Community NTFS trouvé via `UserCfg.opt`). Carte : position lue dans les `.bgl` (FBW-Field = KFBW, Seychelles, chornobyl par ses objets, tous placés automatiquement) ; noms des pays et villes selon le zoom, sans chevauchement (testé). Données brutes Natural Earth téléchargées dans `brut/` (ignoré par git).

Version anglaise faite et testée le 8 décembre 2026 (onglets Mods, Carte, Paramètres, messages de `liens.py`, noms des catégories et des pays). `README.md` en anglais, `README.fr.md` en français. Reste pour la diffusion sur flightsim.to (reportée à plus tard) : page de présentation et archive à préparer.

## 7. Reste à faire
- **Tester MSFS 2020 réellement installé sur un disque Linux (ext4)** avec les liens symboliques : on ne sait pas encore si MSFS les accepte sous Proton. Chercher un testeur et noter le résultat dans le README.

1. Déplacer le reste des mods par lots : considéré comme fait le 8 décembre 2026 (la plupart déplacés).
2. **Carte du monde pour les scenery** : fait le 6 décembre 2026 (voir Architecture et État). Plusieurs points par scenery : fait le 8 décembre 2026 (`carte.aeroports_bgl` lit tous les aéroports des `.bgl`, principal = celui du plus gros fichier ; `carte.autres_points` ; colonne Position « FSIA +23 » ; points secondaires plus petits, en jaune avec leur code quand la scenery est choisie ; une position manuelle reste un seul point). Reste : peut-être une carte plus détaillée pour les gros zooms.
3. Nettoyage : fait le 6 décembre 2026.
4. MSFS 2024 : second dossier Community, profils.
5. Icône : refaite le 8 décembre 2026 (avion ajouté sur le dossier). Option « Titre seulement » pour la recherche : faite le 8 décembre 2026 (case non mémorisée, voulu). Reste : dossier `_pmdg-...` visible dans le Linker de bad2000.

## 8. Reprendre dans une nouvelle conversation

Joindre ou donner l'adresse de ce dépôt, demander de lire `CONTEXT.md`, puis indiquer la tâche (par exemple « on attaque la carte du monde, étape par étape »). Pour modifier un fichier, demander à Claude de lire d'abord la version du dépôt (lien « Raw » GitHub) plutôt que de la reconstruire de mémoire.
