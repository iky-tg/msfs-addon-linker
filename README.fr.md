# MSFS Addon Linker (Linux)

*[English version](README.md)*

Outil graphique (Python + GTK 3) pour gérer les mods de **Microsoft Flight Simulator 2020 et 2024** sous Linux, sur le modèle du *MSFS Addons Linker* de bad2000 (Windows).

## Principe

L'outil déplace les mods hors du dossier `Community` de MSFS, vers un **dossier de stockage** rangé en sous-dossiers par catégorie, et les remplace par des **liens**. Activer un mod recrée son lien, le désactiver le supprime : les mods inutilisés ne chargent plus le simulateur, sans être effacés.

Le type de lien dépend du disque qui contient `Community` (détecté automatiquement) :

- **Disque NTFS** (par exemple un disque partagé avec Windows, monté avec ntfs-3g) : l'outil crée de vraies **jonctions Windows** depuis Linux. MSFS (via Proton) les lit normalement, et elles sont aussi reconnues par Windows et par le Linker de bad2000.
- **Disque Linux** (ext4, btrfs, etc.), par exemple MSFS installé uniquement sous Linux via Steam : l'outil crée des **liens symboliques** ordinaires.

## Fonctionnalités

- **MSFS 2020 et MSFS 2024** : un seul stock pour les deux simulateurs. Chaque mod a une case « 2020 » et une case « 2024 » : un mod peut être actif dans l'un, l'autre ou les deux, sans être copié. Cocher « 2024 » sur un mod resté dans le Community de la 2020 propose de le ranger dans le stock pour le partager. Les mods déjà présents dans `Community` ou `Community2024` de la 2024 sont listés et gérés. Option **« Un simulateur à la fois »** dans les Paramètres : un menu MSFS 2020 / MSFS 2024 en haut de l'onglet Mods n'affiche qu'une seule colonne de cases.
- Liste de tous les mods avec miniature (agrandie au double-clic ou au survol, délai réglable).
- Activer / désactiver un mod d'une case à cocher.
- Déplacer des mods vers le stock en laissant un lien dans Community.
- Remettre des mods du stock dans Community, sous forme de vrais dossiers, sans lien.
- Catégories déduites des `manifest.json` et du contenu des dossiers, modifiables à la main (le dossier du stock suit).
- Filtres : mot-clé multi-mots, catégories et états à choix multiples.
- Mods non déplaçables (PMDG, FlyByWire… et choix de l'utilisateur), avec dérogation à ses risques dans les paramètres.
- Livrées PMDG rangées à l'intérieur des dossiers `pmdg-aircraft-*-liveries` : gérées une par une, dans MSFS 2020 et MSFS 2024, et peuvent aussi être remises dans leur paquet.
- Détection automatique du dossier Community de MSFS 2020 et de MSFS 2024 installés avec Steam/Proton (Steam classique, Debian/Mint ou Flatpak), dans toutes les bibliothèques Steam, y compris quand l'emplacement des paquets a été changé dans MSFS. Bouton « Chercher » dans les Paramètres pour chaque simulateur.
- Boutons **Lancer MSFS 2020 / MSFS 2024** (via Steam).
- La fenêtre se rouvre à sa dernière taille (agrandie ou non).
- Avertissement quand MSFS 2020 ou MSFS 2024 est en route (MSFS ne lit Community qu'au démarrage) : affiché au lancement, et confirmation demandée avant le premier changement.
- Bouton **Réparer les liens** : après un déplacement ou un renommage du dossier de stockage, recrée les liens cassés de Community.
- Interface en français ou en anglais, et dans d'autres langues grâce à des fichiers de traduction (voir **Traduire** plus bas) : suit la langue de Linux, modifiable dans les Paramètres. Les noms des catégories (dossiers du stock) suivent la langue, mais un dossier existant n'est jamais renommé.
- Onglet **Carte** : les scenery sont placées sur une carte du monde, automatiquement quand leur nom contient un code d'aéroport (ICAO), sinon à la main (clic, code ICAO ou coordonnées). Zoom à la molette, déplacement à la souris, grille de latitude/longitude, aéroports affichés quand on zoome. Position lue aussi dans les fichiers `.bgl` des scenery (aéroports fictifs ou sans code reconnu, scenery sans aéroport). Noms des pays et des villes affichés selon le zoom. Fond en relief ombré (plus détaillé quand on zoome), terrains colorés selon leur altitude (altitude affichée sous la souris), tes scenery dessinées avec un symbole selon leur type (grand aéroport, aéroport, aérodrome, militaire, hydrobase, héliport) et une colonne **Type** dans la liste (clic droit sur une scenery pour choisir son type à la main), scenery placées d'après leurs objets (sans aérodrome) en bleu, noms des îles et des territoires d'outre-mer. Déplacer une scenery déjà placée demande une confirmation.
- Onglet **Aide** : explications courtes (premier réglage, renommage des dossiers des catégories, disques NTFS, carte…).

## Prérequis

- Linux (testé sur Linux Mint 22.3 Cinnamon), Python 3.12 et GTK 3 :
  `sudo apt install python3-gi gir1.2-gtk-3.0`
- MSFS 2020 et/ou MSFS 2024 installés via Steam avec Proton.
- Sur un disque NTFS : le `Community` de MSFS 2020 **et** le stock doivent être sur le même disque, monté avec ntfs-3g (type `fuseblk`). Le `Community` de MSFS 2024 peut être sur un autre disque NTFS : l'outil crée alors le petit lien `.NTFS-3G/<lettre>:` dont ntfs-3g a besoin pour suivre la jonction sous Linux.
- Sur un disque Linux (btrfs, ext4…), sans Windows à côté, par exemple sous Bazzite : le stock peut être n'importe où, mais le déplacement d'un mod vers un autre disque est une copie, donc plus lent.

## Lancement

```
git clone https://github.com/iky-tg/msfs-addon-linker.git
cd msfs-addon-linker
python3 gui.py
```

Après ce premier lancement, ouvre l'onglet **Paramètres** : **Raccourcis de l'outil** ajoute l'outil au menu des applications et/ou sur le bureau (décocher supprime le raccourci). Si tu déplaces le dossier de l'outil, les raccourcis suivent au lancement suivant.

## Premier réglage

Au premier lancement, l'outil cherche le `Community` de MSFS 2020 et celui de MSFS 2024 dans toutes les bibliothèques Steam (fichier `libraryfolders.vdf`), à l'emplacement choisi dans MSFS (`InstalledPackagesPath` du fichier `UserCfg.opt`) ou à défaut à l'emplacement par défaut. Il crée un stock sur le même disque que `Community` (à la racine de ce disque), ou dans `~/MSFS_Addons_Stock` si `Community` est sur le disque du dossier personnel.

Si aucun dossier `Community` n'est trouvé, l'outil ouvre l'onglet **Paramètres** : choisis celui de MSFS 2020 ou de MSFS 2024 avec **Parcourir…** (un seul suffit), puis clique sur **Enregistrer**.

Pour relancer la recherche ou changer les chemins, ouvre l'onglet **Paramètres** : boutons **Chercher**, dossiers Community de MSFS 2020 et de MSFS 2024, dossier de stockage, affichage des deux simulateurs, et (disque NTFS seulement) lettre du disque vue par Windows, par exemple `E:`. Les réglages sont enregistrés dans `~/.config/addon-linker/`.

### Renommer les dossiers des catégories

L'outil ne renomme jamais un dossier existant du stock : si tes dossiers de catégories ont été créés dans une autre langue (par exemple `Aircraft` alors que l'outil est maintenant en français), ils gardent leur nom. Pour les renommer :

1. Ferme l'outil.
2. Renomme les dossiers dans le stock (par exemple `Aircraft` → `Avions`).
3. Ouvre l'outil et clique sur **Réparer les liens** dans l'onglet **Paramètres**, pour que les mods actifs soient de nouveau reliés. Ne saute pas cette étape, sinon le simulateur ne trouvera plus ces mods.

## État des tests

- Disque NTFS partagé avec Windows : testé dans MSFS 2020 sous Proton, sous Windows et avec le Linker de bad2000.
- MSFS 2024 sous Proton : testé (Community de la 2024 sur un autre disque NTFS que le stock).
- MSFS 2024 sous Windows (double démarrage, mêmes disques) : les jonctions créées depuis Linux sont lues par le simulateur et par le *MSFS Addons Linker 2024* de bad2000. Compatible dans les deux sens : un mod activé par le Linker sous Windows apparaît actif dans l'outil sous Linux.
- Disque Linux : confirmé avec MSFS 2024 installé sur un disque btrfs sous Bazzite (merci à Cmdr_Flight / Wackelblume) : dossier Community trouvé tout seul, mods rangés dans le stock, activés par des liens et chargés par le simulateur, bouton **Lancer MSFS 2024** fonctionnel. MSFS 2020 sur un disque Linux n'est pas encore testé, mais il utilise le même genre de lien. Si tu essaies, ton retour est bienvenu.
- Livrées PMDG dans MSFS 2024 : testées seulement sur un faux arbre de dossiers (je n'ai pas d'avion PMDG pour MSFS 2024). Si tu en as un, ton retour est bienvenu.

## Crédits des données

- Fond de carte : relief ombré de [Natural Earth](https://www.naturalearthdata.com) (domaine public), dans `extras/carte_monde.jpg` (monde entier) et `extras/relief/` (tuiles détaillées).
- Aéroports (avec altitude et type) : [OurAirports](https://ourairports.com/data/) (domaine public), version réduite dans `extras/aeroports.csv`.
- Pays, îles et villes : [Natural Earth](https://www.naturalearthdata.com) (domaine public), versions réduites dans `extras/pays.csv`, `extras/iles.csv` et `extras/villes.csv`.

## Auteur

Conçu et testé par moi sur ma propre installation (Linux, double démarrage NTFS, MSFS 2020 et 2024) ; code écrit avec l'aide de Claude, l'assistant IA d'Anthropic.

## Contributeurs

- **Wackelblume** (Cmdr_Flight sur flightsim.to) : traduction allemande (relecture et correction d'une pré-traduction par IA), premier test sur une installation 100 % Linux (Bazzite, disque btrfs, MSFS 2024), signalements de bugs.

## Licence

Licence MIT : voir le fichier `LICENSE`. Version 1.0.0.

## Avertissement

Cet outil déplace des dossiers de mods. Utilisation à vos risques et périls : faites une sauvegarde avant de déplacer beaucoup de mods.

## Pour contribuer ou reprendre le projet

Voir `CONTEXT.md` (architecture, découvertes techniques, état et liste de tâches).

## Traduire

Chaque langue supplémentaire est un simple tableau dans le dossier `langues`, par exemple `langues/de.csv` pour l'allemand. Aucune connaissance en code n'est nécessaire :

1. Ouvre le fichier avec LibreOffice Calc (jeu de caractères **UTF-8**, séparé par des **virgules**).
2. La colonne **Translation (AI)** peut être pré-remplie par une IA. Pour chaque ligne, écris `yes` ou `no` dans **OK?** (ou dans ta langue, par exemple `ja` / `nein`), et ta version dans **Correction** si besoin. Pour une nouvelle langue, écris les traductions dans **Correction**. Ne modifie pas la colonne **Key**.
3. Garde les marques `%s`, `%d` et `%.4f` : l'outil y met un nom ou un nombre. Une traduction où elles manquent ou sont en trop est ignorée.
4. Enregistre au même format CSV (UTF-8, virgules). Retour à la ligne dans une case : Ctrl+Entrée.

L'outil utilise la **Correction** quand il y en a une, sinon la **Translation (AI)**. Un texte laissé vide s'affiche en anglais : une traduction partielle fonctionne donc déjà. L'outil utilise la langue tout seul quand Linux est réglé dans cette langue, ou on la choisit dans **Paramètres → Langue**.

Pour commencer une nouvelle langue (ici l'espagnol), ou ajouter à un fichier existant les nouveaux textes d'une version suivante : `python3 textes.py es`. Les traductions déjà faites sont gardées. Les noms des pays de la carte sont dans `extras/pays.csv` (une colonne `nom_<code>` par langue).
