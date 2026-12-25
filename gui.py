#!/usr/bin/env python3
# Fenêtre de l'Addon Linker : mods (images, zoom, filtres, protection, déplacement) et paramètres.
import os
import re

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk

import config
import lanceur
import liens
import miniatures
import moteur
import onglet_carte
import protection
import textes
from textes import T

# COL_ETAT / COL_ACTIF : MSFS 2020 ; COL_ETAT_2024 / COL_ACTIF_2024 : MSFS 2024.
(COL_ACTIF, COL_TITRE, COL_CAT, COL_ETAT, COL_CREATEUR, COL_NOM,
 COL_IMAGE, COL_CHEMIN, COL_ETAT_AFF, COL_PROTEGE,
 COL_ETAT_2024, COL_ACTIF_2024, COL_AVION) = range(13)
LIBELLES_ETAT = {
    "actif (réel)": T("Dans Community"),
    "réel 2024": T("Dans Community 2024"),
    "actif (lien)": T("Déplacé – actif"),
    "inactif": T("Déplacé – inactif"),
}
OPTIONS_ETATS = (
    T("Dans Community"), T("Dans Community 2024"), T("Déplacé – actif"),
    T("Déplacé – inactif"), T("Non déplaçables"),
)
ZOOM_MODES = ("Double-clic", "Survol", "Les deux", "Désactivé")
LARGEUR_IMAGE = 96
HAUTEUR_IMAGE = 54
ZOOM_MAX_LARGEUR = 800
ZOOM_MAX_HAUTEUR = 450


# En mode « Un simulateur à la fois », simulateur affiché ("2020" ou "2024").
SIMULATEUR_SEUL = None

# État 2024 -> texte de la colonne « État » quand seule la 2024 est affichée
# (« absent » = vrai dossier dans le Community de la 2020).
CLES_2024 = {
    "actif (réel)": "réel 2024",
    "actif (lien)": "actif (lien)",
    "inactif": "inactif",
    "absent": "actif (réel)",
}


def cle_etat(etat, etat_2024=""):
    # État pour la colonne « État ». Un simulateur à la fois : son état à lui.
    # Deux cases : où est le vrai dossier du mod, et s'il est actif dans au
    # moins un des deux simulateurs.
    if SIMULATEUR_SEUL == "2020":
        return etat if etat in LIBELLES_ETAT else "inactif"
    if SIMULATEUR_SEUL == "2024":
        return CLES_2024.get(etat_2024, "inactif")
    if etat == "actif (réel)":
        return "actif (réel)"
    if etat_2024 == "actif (réel)" and etat == "absent":
        return "réel 2024"
    if "actif (lien)" in (etat, etat_2024):
        return "actif (lien)"
    return "inactif"


def etat_affiche(etat, protege, etat_2024=""):
    texte = LIBELLES_ETAT[cle_etat(etat, etat_2024)]
    if protege:
        texte += T(" [non déplaçable]")
    return texte


class SelecteurMultiple(Gtk.MenuButton):
    # Bouton qui ouvre une liste de cases à cocher (choix multiples).
    def __init__(self, texte_tout, pluriel, rappel):
        super().__init__()
        self.texte_tout = texte_tout
        self.pluriel = pluriel
        self.rappel = rappel
        self.cases = {}
        self.choisis = set()
        self.maj_en_cours = False

        self.boite_cases = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        defilement = Gtk.ScrolledWindow()
        defilement.set_min_content_height(160)
        defilement.set_max_content_height(340)
        defilement.set_propagate_natural_height(True)
        defilement.set_propagate_natural_width(True)
        defilement.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        defilement.add(self.boite_cases)
        bouton = Gtk.Button(label=T("Tout afficher"))
        bouton.connect("clicked", self.on_effacer)
        conteneur = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6, margin=8)
        conteneur.pack_start(defilement, True, True, 0)
        conteneur.pack_start(bouton, False, False, 0)
        conteneur.show_all()
        popover = Gtk.Popover()
        popover.add(conteneur)
        self.set_popover(popover)
        self.maj_libelle()

    def definir_options(self, options):
        for enfant in self.boite_cases.get_children():
            self.boite_cases.remove(enfant)
        self.cases = {}
        self.choisis &= set(options)
        for option in options:
            case = Gtk.CheckButton(label=option)
            case.set_active(option in self.choisis)
            case.connect("toggled", self.on_case, option)
            self.boite_cases.pack_start(case, False, False, 0)
            self.cases[option] = case
        self.boite_cases.show_all()
        self.maj_libelle()

    def on_case(self, case, option):
        if self.maj_en_cours:
            return
        if case.get_active():
            self.choisis.add(option)
        else:
            self.choisis.discard(option)
        self.maj_libelle()
        self.rappel()

    def on_effacer(self, bouton):
        self.maj_en_cours = True
        for case in self.cases.values():
            case.set_active(False)
        self.choisis.clear()
        self.maj_en_cours = False
        self.maj_libelle()
        self.rappel()

    def maj_libelle(self):
        n = len(self.choisis)
        if n == 0:
            self.set_label(self.texte_tout)
        elif n == 1:
            self.set_label(next(iter(self.choisis)))
        else:
            self.set_label(str(n) + " " + self.pluriel)


class Fenetre(Gtk.Window):
    def __init__(self):
        super().__init__(title="MSFS Addon Linker")
        etat = config.charger_fenetre()
        self.set_default_size(etat["largeur"], etat["hauteur"])
        if etat["maximisee"]:
            self.maximize()
        self.taille_normale = (etat["largeur"], etat["hauteur"])
        self.connect("configure-event", self.on_taille_changee)
        self.connect("delete-event", self.on_fermeture)
        self.reglages = config.charger()
        self.magasin = Gtk.ListStore(
            bool, str, str, str, str, str, GdkPixbuf.Pixbuf, str, str, bool,
            str, bool, str,
        )
        self.categories = Gtk.ListStore(str)
        self.cache_images = {}
        self.cache_grandes = {}
        self.texte_filtre = ""
        self.colonnes_recherche = (COL_TITRE, COL_CAT, COL_CREATEUR, COL_NOM, COL_AVION)
        self.cat_sel = set()
        self.avion_sel = set()
        self.etat_sel = set()
        self.seul_affiche = None
        self.maj_en_cours = False
        self.minuteur_survol = None
        self.cible_survol = None
        self.position_survol = (0, 0)
        self.popup_zoom = None

        # magasin -> filtre -> tri : c'est le tri qui est affiché dans le tableau.
        self.filtre = self.magasin.filter_new()
        self.filtre.set_visible_func(self.est_visible)
        self.tri = Gtk.TreeModelSort(model=self.filtre)
        self.tri.set_sort_column_id(COL_TITRE, Gtk.SortType.ASCENDING)

        onglets = Gtk.Notebook()
        self.onglets = onglets
        onglets.append_page(self.creer_onglet_mods(), Gtk.Label(label=T("Mods")))
        self.carte = onglet_carte.OngletCarte()
        onglets.append_page(self.carte, Gtk.Label(label=T("Carte")))
        onglets.append_page(
            self.creer_onglet_parametres(), Gtk.Label(label=T("Paramètres"))
        )
        onglets.append_page(self.creer_onglet_aide(), Gtk.Label(label=T("Aide")))
        # En changeant d'onglet, GTK donne le focus au premier élément de
        # l'onglet (et sélectionne tout le texte d'un champ) : une frappe au
        # clavier pourrait effacer un chemin. On laisse le focus sur l'onglet.
        Gtk.Settings.get_default().set_property("gtk-entry-select-on-focus", False)
        onglets.connect("switch-page", self.on_change_onglet)
        self.add(onglets)
        migrees, erreurs = liens.migrer_livrees_pmdg()
        moteur.memoriser_dossier_pmdg()
        self.recharger()
        if migrees or erreurs:
            GLib.idle_add(self.annoncer_migration, migrees, erreurs)
        # Simulateurs déjà acceptés en route (on ne redemande pas à chaque clic).
        self.simus_acceptes = set()
        GLib.idle_add(self.annoncer_simulateur)
        GLib.idle_add(self.annoncer_community_absent)

    def annoncer_community_absent(self):
        # Au lancement : aucun dossier Community, ou dossier réglé introuvable
        # (disque pas monté...). On ouvre les Paramètres avec une explication.
        regles = [d for d in (moteur.COMMUNITY, moteur.COMMUNITY_2024) if d]
        manquants = [d for d in regles if not os.path.isdir(d)]
        if regles and not manquants:
            return False
        self.onglets.set_current_page(2)
        if manquants:
            self.afficher_info(T(
                "Dossier Community introuvable :\n%s\n\n"
                "Si ce dossier est sur un autre disque, vérifie que ce disque "
                "est bien monté, puis relance l'outil. Sinon, choisis le bon "
                "dossier ici et clique sur « Enregistrer »."
            ) % "\n".join(manquants))
        else:
            self.afficher_info(T(
                "Aucun dossier Community trouvé automatiquement.\n\n"
                "Choisis avec « Parcourir… » le dossier Community de MSFS 2020 "
                "ou de MSFS 2024 (un seul des deux suffit), puis clique sur "
                "« Enregistrer »."
            ))
        return False

    def annoncer_simulateur(self):
        # Au lancement : prévient si un simulateur tourne déjà.
        en_route = moteur.simulateurs_en_route()
        if en_route:
            self.afficher_info(T(
                "%s est en route.\n"
                "MSFS ne lit le dossier Community qu'à son démarrage : les mods "
                "activés ou désactivés maintenant ne changeront qu'au prochain "
                "lancement. Déplacer un mod pendant qu'il est utilisé peut aussi "
                "poser problème.\n\nLe mieux est de quitter le simulateur avant "
                "de faire des changements."
            ) % T(" et ").join(en_route))
            self.simus_acceptes = set(en_route)
        return False

    def on_lancer_simulateur(self, bouton, simulateur):
        nom = "MSFS " + simulateur
        if nom in moteur.simulateurs_en_route():
            self.afficher_info(T("%s est déjà en route.") % nom)
            return
        if not moteur.lancer_simulateur(simulateur):
            self.afficher_erreur(T(
                "Impossible de lancer %s : la commande xdg-open est introuvable."
            ) % nom)

    def simulateur_ok(self):
        # Avant une action : si un simulateur tourne (et qu'on n'a pas encore
        # demandé pour lui), demande confirmation. Vrai = on peut continuer.
        en_route = set(moteur.simulateurs_en_route())
        self.simus_acceptes &= en_route  # simulateur fermé : on redemandera
        nouveaux = en_route - self.simus_acceptes
        if not nouveaux:
            return True
        if not self.confirmer(T(
            "%s est en route : ce changement ne sera pris en compte qu'au "
            "prochain lancement du simulateur, et déplacer un mod utilisé "
            "peut poser problème.\n\nContinuer quand même ?"
        ) % T(" et ").join(sorted(en_route))):
            return False
        self.simus_acceptes |= en_route
        return True

    def annoncer_migration(self, migrees, erreurs):
        if migrees:
            self.afficher_info(T(
                "%d livrée(s) PMDG déplacée(s) vers :\n%s\n\n"
                "Ce dossier est à côté du stock : le Linker de bad2000 "
                "ne le prend plus pour une catégorie."
            ) % (migrees, moteur.dossier_pmdg()))
        if erreurs:
            self.afficher_erreur("\n".join(erreurs))
        return False

    # ----- Réglages -----
    def mode_zoom(self):
        return self.reglages.get("zoom_mode", "Les deux")

    def delai_zoom(self):
        try:
            return float(self.reglages.get("zoom_delai", 5.0))
        except (TypeError, ValueError):
            return 5.0

    def ignorer_protection(self):
        return bool(self.reglages.get("ignorer_protection", False))

    # ----- Onglet Mods -----
    def creer_onglet_mods(self):
        self.vue = Gtk.TreeView(model=self.tri)
        self.vue.get_selection().set_mode(Gtk.SelectionMode.MULTIPLE)
        self.vue.add_events(
            Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.LEAVE_NOTIFY_MASK
        )
        self.vue.connect("motion-notify-event", self.on_souris_bouge)
        self.vue.connect("leave-notify-event", self.on_souris_sort)
        self.vue.connect("button-press-event", self.on_clic_vue)
        self.vue.connect("row-activated", self.on_ligne_activee)
        self.vue.connect("key-press-event", self.on_touche_vue)

        # Une case par simulateur. La colonne 2024 est cachée sans MSFS 2024.
        case = Gtk.CellRendererToggle()
        case.connect("toggled", self.on_case_cochee)
        self.colonne_2020 = Gtk.TreeViewColumn(T("Actif"), case, active=COL_ACTIF)
        self.colonne_2020.set_cell_data_func(case, self.afficher_case, COL_ETAT)
        self.colonne_2020.set_sort_column_id(COL_ACTIF)
        self.vue.append_column(self.colonne_2020)

        case = Gtk.CellRendererToggle()
        case.connect("toggled", self.on_case_2024)
        self.colonne_2024 = Gtk.TreeViewColumn("2024", case, active=COL_ACTIF_2024)
        self.colonne_2024.set_cell_data_func(case, self.afficher_case, COL_ETAT_2024)
        self.colonne_2024.set_sort_column_id(COL_ACTIF_2024)
        self.vue.append_column(self.colonne_2024)

        colonne = Gtk.TreeViewColumn(
            T("Image"), Gtk.CellRendererPixbuf(), pixbuf=COL_IMAGE
        )
        self.vue.append_column(colonne)

        colonne = Gtk.TreeViewColumn(T("Mod"), Gtk.CellRendererText(), text=COL_TITRE)
        colonne.set_resizable(True)
        colonne.set_sort_column_id(COL_TITRE)
        self.vue.append_column(colonne)

        rendu_categorie = Gtk.CellRendererCombo()
        rendu_categorie.set_property("model", self.categories)
        rendu_categorie.set_property("text-column", 0)
        rendu_categorie.set_property("editable", True)
        rendu_categorie.set_property("has-entry", True)
        rendu_categorie.connect("edited", self.on_categorie_modifiee)
        colonne = Gtk.TreeViewColumn(T("Catégorie"), rendu_categorie, text=COL_CAT)
        colonne.set_resizable(True)
        colonne.set_sort_column_id(COL_CAT)
        self.vue.append_column(colonne)

        colonne = Gtk.TreeViewColumn(T("État"), Gtk.CellRendererText(), text=COL_ETAT_AFF)
        colonne.set_resizable(True)
        colonne.set_sort_column_id(COL_ETAT_AFF)
        self.vue.append_column(colonne)

        colonne = Gtk.TreeViewColumn(T("Créateur"), Gtk.CellRendererText(), text=COL_CREATEUR)
        colonne.set_resizable(True)
        colonne.set_sort_column_id(COL_CREATEUR)
        self.vue.append_column(colonne)
        rendu_dossier = Gtk.CellRendererText()

        colonne = Gtk.TreeViewColumn(T("Dossier"), rendu_dossier)
        colonne.set_cell_data_func(rendu_dossier, self.afficher_dossier)
        colonne.set_resizable(True)
        colonne.set_sort_column_id(COL_NOM)
        self.vue.append_column(colonne)

        defilement = Gtk.ScrolledWindow()
        defilement.add(self.vue)

        # Barre de filtre
        barre_filtre = Gtk.Box(spacing=6, margin=6)
        self.champ_recherche = Gtk.SearchEntry()
        self.champ_recherche.set_placeholder_text(
            T("Mot-clé (titre, créateur, catégorie, dossier…)")
        )
        self.champ_recherche.set_hexpand(True)
        self.champ_recherche.connect("search-changed", self.on_filtre_change)
        self.case_titre_seul = Gtk.CheckButton(label=T("Titre seulement"))
        self.case_titre_seul.set_tooltip_text(
            T("Ne chercher le mot-clé que dans le titre des mods")
        )
        self.case_titre_seul.connect("toggled", self.on_filtre_change)
        self.selecteur_categories = SelecteurMultiple(
            T("Toutes les catégories"), T("catégories"), self.on_filtre_change
        )
        self.selecteur_etats = SelecteurMultiple(
            T("Tous les états"), T("états"), self.on_filtre_change
        )
        self.selecteur_etats.definir_options(OPTIONS_ETATS)
        self.selecteur_avions = SelecteurMultiple(
            T("Tous les avions"), T("avions"), self.on_filtre_change
        )
        self.selecteur_avions.set_tooltip_text(
            T("N'afficher que les livrées de ces avions")
        )
        self.label_compteur = Gtk.Label(label="")
        # Choix du simulateur affiché (option « Un simulateur à la fois »).
        self.combo_simulateur = Gtk.ComboBoxText()
        self.combo_simulateur.append("2020", "MSFS 2020")
        self.combo_simulateur.append("2024", "MSFS 2024")
        self.combo_simulateur.set_active_id(
            self.reglages.get("simulateur_affiche", "2020")
        )
        if self.combo_simulateur.get_active_id() is None:
            self.combo_simulateur.set_active_id("2020")
        self.combo_simulateur.set_no_show_all(True)
        self.combo_simulateur.connect("changed", self.on_simulateur_change)
        barre_filtre.pack_start(self.combo_simulateur, False, False, 0)
        barre_filtre.pack_start(self.champ_recherche, True, True, 0)
        barre_filtre.pack_start(self.case_titre_seul, False, False, 0)
        barre_filtre.pack_start(self.selecteur_categories, False, False, 0)
        barre_filtre.pack_start(self.selecteur_etats, False, False, 0)
        barre_filtre.pack_start(self.selecteur_avions, False, False, 0)
        barre_filtre.pack_start(self.label_compteur, False, False, 6)

        # Barre d'actions
        barre = Gtk.Box(spacing=6, margin=6)
        bouton = Gtk.Button(label=T("Déplacer vers le stock (un lien reste dans Community)"))
        bouton.connect("clicked", self.on_deplacer_selection)
        barre.pack_start(bouton, False, False, 0)
        bouton2 = Gtk.Button(label=T("Remettre dans Community (sans lien)"))
        bouton2.connect("clicked", self.on_remettre_selection)
        barre.pack_start(bouton2, False, False, 0)
        # Boutons de lancement des simulateurs (à droite).
        simulateurs = ["2020"]
        if moteur.COMMUNITY_2024:
            simulateurs.append("2024")
        for simulateur in reversed(simulateurs):
            bouton_lancer = Gtk.Button(label=T("Lancer MSFS %s") % simulateur)
            bouton_lancer.set_tooltip_text(T("Lance le simulateur avec Steam"))
            bouton_lancer.connect("clicked", self.on_lancer_simulateur, simulateur)
            barre.pack_end(bouton_lancer, False, False, 0)
        boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        boite.pack_start(barre_filtre, False, False, 0)
        boite.pack_start(barre, False, False, 0)
        boite.pack_start(defilement, True, True, 0)
        return boite

    def afficher_case(self, colonne, rendu, modele, repere, col_etat):
        # Pas de case quand le mod n'existe pas pour ce simulateur
        # (livrée interne PMDG pour la 2024, mod de la 2024 seule pour la 2020).
        # Dans la 2024, « absent » garde sa case : la cocher propose de ranger
        # le mod de la 2020 dans le stock pour le partager avec la 2024.
        etat = modele.get_value(repere, col_etat) or ""
        if col_etat == COL_ETAT_2024:
            rendu.set_visible(etat != "")
        else:
            rendu.set_visible(etat not in ("", "absent"))

    def afficher_dossier(self, colonne, rendu, modele, repere, donnees=None):
        nom = modele.get_value(repere, COL_NOM) or ""
        rendu.set_property("text", nom.split("/")[-1])

    # ----- Zoom des images -----
    def charger_grande_image(self, chemin_mod):
        image = miniatures.trouver_miniature(chemin_mod, grande=True)
        if not image:
            return None
        if image not in self.cache_grandes:
            pixbuf = None
            try:
                infos = GdkPixbuf.Pixbuf.get_file_info(image)
                if infos and infos[1] > 0 and infos[2] > 0:
                    largeur, hauteur = infos[1], infos[2]
                    facteur = min(
                        2.0, ZOOM_MAX_LARGEUR / largeur, ZOOM_MAX_HAUTEUR / hauteur
                    )
                    pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                        image, max(1, int(largeur * facteur)),
                        max(1, int(hauteur * facteur)), True,
                    )
            except Exception:
                pixbuf = None
            self.cache_grandes[image] = pixbuf
        return self.cache_grandes[image]

    def on_souris_bouge(self, vue, evenement):
        if self.mode_zoom() not in ("Survol", "Les deux"):
            return False
        resultat = vue.get_path_at_pos(int(evenement.x), int(evenement.y))
        cible = None
        if resultat is not None and resultat[1].get_title() == T("Image"):
            cible = resultat[0].to_string()
        self.position_survol = (evenement.x_root, evenement.y_root)
        self.position_survol_vue = (evenement.x, evenement.y)
        if cible == self.cible_survol:
            return False
        self.annuler_survol()
        self.cible_survol = cible
        if cible is not None:
            self.minuteur_survol = GLib.timeout_add(
                int(self.delai_zoom() * 1000), self.afficher_survol, cible
            )
        return False

    def on_souris_sort(self, vue, evenement):
        # Une sortie « vers l'intérieur » (vers une fenêtre posée au-dessus de
        # la liste, comme l'aperçu) ne compte pas : la souris est toujours là.
        if evenement.detail == Gdk.NotifyType.INFERIOR:
            return False
        # L'aperçu vient de s'ouvrir sous la souris : la liste reçoit une
        # « sortie » alors que la souris n'a pas bougé. On la garde ouverte
        # tant que la souris est encore au-dessus de la liste.
        if self.popup_zoom is not None and self.souris_sur_la_liste():
            return False
        self.annuler_survol()
        self.cible_survol = None
        return False

    def souris_sur_la_liste(self):
        fenetre = self.vue.get_window()
        siege = Gdk.Display.get_default().get_default_seat()
        if fenetre is None or siege is None or siege.get_pointer() is None:
            return False
        _, x, y, _ = fenetre.get_device_position(siege.get_pointer())
        zone = self.vue.get_allocation()
        return 0 <= x < zone.width and 0 <= y < zone.height

    def on_survol_apercu(self, popup, evenement):
        # La souris passe sur l'aperçu (qui ne la laisse pas passer) : on le
        # ferme ; il reviendra si la souris s'arrête de nouveau sur une image.
        self.annuler_survol()
        self.cible_survol = None
        return False

    def annuler_survol(self):
        if self.minuteur_survol is not None:
            GLib.source_remove(self.minuteur_survol)
            self.minuteur_survol = None
        self.cacher_popup()

    def cacher_popup(self):
        if self.popup_zoom is not None:
            self.popup_zoom.destroy()
            self.popup_zoom = None

    def afficher_survol(self, cible):
        self.minuteur_survol = None
        self.cacher_popup()
        try:
            repere = self.repere_depuis_chemin(Gtk.TreePath.new_from_string(cible))
        except Exception:
            return False
        pixbuf = self.charger_grande_image(
            self.magasin.get_value(repere, COL_CHEMIN)
        )
        if pixbuf is None:
            return False
        popup = Gtk.Window(type=Gtk.WindowType.POPUP)
        popup.set_transient_for(self)
        popup.set_type_hint(Gdk.WindowTypeHint.TOOLTIP)
        popup.add(Gtk.Image.new_from_pixbuf(pixbuf))
        popup.add_events(Gdk.EventMask.POINTER_MOTION_MASK)
        popup.connect("motion-notify-event", self.on_survol_apercu)
        popup.realize()
        # L'aperçu laisse passer la souris : même s'il s'affiche sous le
        # pointeur, la liste ne croit pas que la souris l'a quittée (sinon,
        # sous Wayland notamment, l'aperçu se refermait aussitôt).
        popup.input_shape_combine_region(cairo.Region())
        if not self.placer_popup(popup, pixbuf):
            x, y = int(self.position_survol[0]), int(self.position_survol[1])
            largeur, hauteur = pixbuf.get_width(), pixbuf.get_height()
            ecran = Gdk.Display.get_default().get_monitor_at_point(
                x, y
            ).get_geometry()
            pos_x = x + 20
            if pos_x + largeur > ecran.x + ecran.width:
                pos_x = max(ecran.x, x - largeur - 20)
            pos_y = y + 20
            if pos_y + hauteur > ecran.y + ecran.height:
                pos_y = max(ecran.y, y - hauteur - 20)
            popup.move(pos_x, pos_y)
        popup.show_all()
        # Après l'affichage aussi : GTK peut remettre la zone d'origine.
        popup.get_window().input_shape_combine_region(cairo.Region(), 0, 0)
        self.popup_zoom = popup
        return False

    def placer_popup(self, popup, pixbuf):
        # Place l'aperçu près de la souris, par rapport à la fenêtre de
        # l'outil (seule méthode fiable sous Wayland, qui ne donne pas la
        # position absolue des fenêtres). Faux si c'est impossible.
        fenetre = popup.get_window()
        if fenetre is None or not hasattr(fenetre, "move_to_rect"):
            return False
        vx, vy = getattr(self, "position_survol_vue", (0, 0))
        position = self.vue.translate_coordinates(self, int(vx), int(vy))
        if position is None:
            return False
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = position[0], position[1], 1, 1
        popup.set_size_request(pixbuf.get_width(), pixbuf.get_height())
        fenetre.move_to_rect(
            rect, Gdk.Gravity.SOUTH_EAST, Gdk.Gravity.NORTH_WEST,
            Gdk.AnchorHints.FLIP | Gdk.AnchorHints.SLIDE, 20, 20,
        )
        return True

    def on_ligne_activee(self, vue, chemin, colonne):
        if colonne.get_title() != T("Image"):
            return
        if self.mode_zoom() not in ("Double-clic", "Les deux"):
            return
        repere = self.repere_depuis_chemin(chemin)
        titre = self.magasin.get_value(repere, COL_TITRE)
        pixbuf = self.charger_grande_image(
            self.magasin.get_value(repere, COL_CHEMIN)
        )
        if pixbuf is None:
            self.afficher_info(T("Ce mod n'a pas d'image."))
            return
        fenetre = Gtk.Window(title=titre, transient_for=self)
        fenetre.set_resizable(False)
        fenetre.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        zone = Gtk.EventBox()
        zone.add(Gtk.Image.new_from_pixbuf(pixbuf))
        zone.connect("button-press-event", lambda *arguments: fenetre.destroy())
        fenetre.connect(
            "key-press-event",
            lambda fen, evt: fen.destroy() if evt.keyval == Gdk.KEY_Escape else False,
        )
        fenetre.add(zone)
        fenetre.show_all()

    # ----- Clic droit : mods non déplaçables -----
    def on_clic_vue(self, vue, evenement):
        self.annuler_survol()
        self.cible_survol = None
        if evenement.button == 1 and vue.get_path_at_pos(
            int(evenement.x), int(evenement.y)
        ) is None:
            # Clic dans la zone vide sous la liste : plus aucun mod choisi.
            vue.get_selection().unselect_all()
            return True
        if evenement.button != 3:
            return False
        resultat = vue.get_path_at_pos(int(evenement.x), int(evenement.y))
        if resultat is None:
            return True
        selection = vue.get_selection()
        if not selection.path_is_selected(resultat[0]):
            selection.unselect_all()
            selection.select_path(resultat[0])
        modele, chemins = selection.get_selected_rows()
        reperes = [self.repere_depuis_chemin(chemin) for chemin in chemins]
        if not reperes:
            return True
        premier_protege = self.magasin.get_value(reperes[0], COL_PROTEGE)
        menu = Gtk.Menu()
        if premier_protege:
            element = Gtk.MenuItem(label=T("Rendre déplaçable"))
            element.connect("activate", lambda *a: self.definir_protection(reperes, False))
        else:
            element = Gtk.MenuItem(label=T("Rendre non déplaçable"))
            element.connect("activate", lambda *a: self.definir_protection(reperes, True))
        menu.append(element)
        menu.show_all()
        menu.popup_at_pointer(evenement)
        return True

    def definir_protection(self, reperes, protege):
        noms = [self.magasin.get_value(r, COL_NOM) for r in reperes]
        protection.definir(noms, protege)
        for repere in reperes:
            etat = self.magasin.get_value(repere, COL_ETAT)
            etat_2024 = self.magasin.get_value(repere, COL_ETAT_2024)
            self.magasin.set_value(repere, COL_PROTEGE, protege)
            self.magasin.set_value(
                repere, COL_ETAT_AFF, etat_affiche(etat, protege, etat_2024)
            )
        self.maj_compteur()

    # ----- Affichage des simulateurs -----
    def simulateur_seul(self):
        # "2020" ou "2024" en mode « Un simulateur à la fois », sinon None
        # (deux cases par mod, ou MSFS 2024 absent).
        if not moteur.dossiers_community_2024():
            return None
        if self.reglages.get("affichage_simulateurs", "deux") != "un":
            return None
        return self.combo_simulateur.get_active_id() or "2020"

    def appliquer_affichage(self, filtrer=True):
        global SIMULATEUR_SEUL
        avec_2024 = bool(moteur.dossiers_community_2024())
        seul = self.simulateur_seul()
        if seul != SIMULATEUR_SEUL:
            # La colonne « État » change : on recalcule son texte.
            SIMULATEUR_SEUL = seul
            for ligne in self.magasin:
                ligne[COL_ETAT_AFF] = etat_affiche(
                    ligne[COL_ETAT], ligne[COL_PROTEGE], ligne[COL_ETAT_2024]
                )
        self.combo_simulateur.set_visible(seul is not None)
        if seul:
            self.colonne_2020.set_visible(seul == "2020")
            self.colonne_2024.set_visible(seul == "2024")
            self.colonne_2020.set_title(T("Actif"))
            self.colonne_2024.set_title(T("Actif"))
        else:
            self.colonne_2020.set_visible(True)
            self.colonne_2024.set_visible(avec_2024)
            self.colonne_2020.set_title("2020" if avec_2024 else T("Actif"))
            self.colonne_2024.set_title("2024")
        if filtrer:
            self.on_filtre_change()

    def on_simulateur_change(self, combo):
        choix = combo.get_active_id() or "2020"
        if choix != self.reglages.get("simulateur_affiche"):
            self.reglages["simulateur_affiche"] = choix
            config.modifier("simulateur_affiche", choix)
        self.appliquer_affichage()

    # ----- Filtre -----
    def est_visible(self, modele, repere, donnees=None):
        # Un simulateur à la fois : on cache les mods qui n'ont pas de case
        # pour ce simulateur.
        seul = self.seul_affiche
        if seul == "2020" and modele.get_value(repere, COL_ETAT) == "absent":
            return False
        if seul == "2024" and not modele.get_value(repere, COL_ETAT_2024):
            return False
        if self.cat_sel:
            if modele.get_value(repere, COL_CAT) not in self.cat_sel:
                return False
        if self.avion_sel:
            if modele.get_value(repere, COL_AVION) not in self.avion_sel:
                return False
        if self.etat_sel:
            etat = cle_etat(
                modele.get_value(repere, COL_ETAT) or "",
                modele.get_value(repere, COL_ETAT_2024) or "",
            )
            correspond = False
            for option in self.etat_sel:
                if option == T("Non déplaçables"):
                    correspond = correspond or bool(modele.get_value(repere, COL_PROTEGE))
                else:
                    correspond = correspond or LIBELLES_ETAT.get(etat) == option
            if not correspond:
                return False
        mots = self.texte_filtre.split()
        if mots:
            texte = " ".join(
                (modele.get_value(repere, colonne) or "")
                for colonne in self.colonnes_recherche
            ).casefold()
            for mot in mots:
                if mot not in texte:
                    return False
        return True

    def on_filtre_change(self, *arguments):
        if self.maj_en_cours:
            return
        self.annuler_survol()
        self.texte_filtre = self.champ_recherche.get_text().strip().casefold()
        if self.case_titre_seul.get_active():
            self.colonnes_recherche = (COL_TITRE,)
        else:
            self.colonnes_recherche = (COL_TITRE, COL_CAT, COL_CREATEUR, COL_NOM, COL_AVION)
        self.cat_sel = set(self.selecteur_categories.choisis)
        self.etat_sel = set(self.selecteur_etats.choisis)
        self.avion_sel = set(self.selecteur_avions.choisis)
        self.seul_affiche = self.simulateur_seul()
        self.filtre.refilter()
        self.maj_compteur()

    def maj_compteur(self):
        self.label_compteur.set_text(
            T("%d / %d mods") % (len(self.tri), len(self.magasin))
        )

    def maj_options_categories(self):
        # Retire les catégories qui ne servent plus à aucun mod (sauf celles de base).
        utilisees = {ligne[COL_CAT] for ligne in self.magasin}
        utilisees |= {moteur.nom_categorie(n) for n in moteur.CATEGORIES_DE_BASE}
        for i in reversed(range(len(self.categories))):
            if self.categories[i][0] not in utilisees:
                del self.categories[i]
        noms = sorted((ligne[0] for ligne in self.categories), key=str.casefold)
        self.selecteur_categories.definir_options(noms)
        self.on_filtre_change()

    def repere_depuis_chemin(self, chemin):
        # Chemin affiché (tri) -> repère dans le magasin d'origine.
        repere = self.tri.get_iter(chemin)
        repere = self.tri.convert_iter_to_child_iter(repere)
        return self.filtre.convert_iter_to_child_iter(repere)

    # ----- Chargement des données -----
    def charger_image(self, chemin_mod):
        image = miniatures.trouver_miniature(chemin_mod)
        if not image:
            return None
        if image not in self.cache_images:
            try:
                self.cache_images[image] = GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    image, LARGEUR_IMAGE, HAUTEUR_IMAGE, True
                )
            except Exception:
                self.cache_images[image] = None
        return self.cache_images[image]

    def ajouter_categorie(self, nom):
        existantes = [ligne[0] for ligne in self.categories]
        if nom not in existantes:
            self.categories.append([nom])

    def recharger(self):
        self.annuler_survol()
        self.magasin.clear()
        self.categories.clear()
        for nom in moteur.CATEGORIES_DE_BASE:
            self.categories.append([moteur.nom_categorie(nom)])
        self.appliquer_affichage(filtrer=False)
        donnees_protection = protection.charger()
        for m in moteur.lister_mods():
            protege = protection.est_protege(m["nom"], donnees_protection)
            self.magasin.append([
                m["etat"].startswith("actif"),
                m["titre"], m["categorie"], m["etat"], m["createur"], m["nom"],
                self.charger_image(m["chemin"]), m["chemin"],
                etat_affiche(m["etat"], protege, m["etat_2024"]), protege,
                m["etat_2024"], m["etat_2024"].startswith("actif"),
                m["avion"],
            ])
            self.ajouter_categorie(m["categorie"])
        avions = {ligne[COL_AVION] for ligne in self.magasin if ligne[COL_AVION]}
        self.selecteur_avions.definir_options(sorted(avions, key=str.casefold))
        self.maj_options_categories()
        self.maj_aide_lettre()
        self.sans_selection()

    def sans_selection(self):
        # Rien de choisi après un chargement. GTK choisit tout seul la première
        # ligne quand la liste reçoit le focus, sauf si un « curseur » existe
        # déjà : on en pose un sur la première ligne, puis on enlève la sélection.
        if len(self.tri):
            self.vue.set_cursor(Gtk.TreePath.new_first(), None, False)
        self.vue.get_selection().unselect_all()

    def on_touche_vue(self, vue, evenement):
        # Échap : plus aucun mod choisi.
        if evenement.keyval == Gdk.KEY_Escape:
            vue.get_selection().unselect_all()
            return True
        return False

    def maj_aide_lettre(self):
        # Affiche à côté de la lettre quel disque Linux elle désigne.
        stock = moteur.STOCK
        if not os.path.isdir(stock):
            texte = ""
        elif liens.est_ntfs(stock):
            texte = T("← disque %s") % config.point_de_montage(stock)
        else:
            texte = T("(inutile : stock hors NTFS)")
        self.label_disque_stock.set_text(texte)

    # ----- Actions -----
    def definir_etat(self, repere, etat=None, actif=None, etat_2024=None):
        # Change l'état 2020 (etat) et/ou 2024 (etat_2024) d'une ligne.
        # Un mod qui vient d'entrer dans le stock devient « inactif » dans
        # le simulateur où il était absent.
        etat = etat or self.magasin.get_value(repere, COL_ETAT)
        etat_2024 = etat_2024 or self.magasin.get_value(repere, COL_ETAT_2024)
        nom = self.magasin.get_value(repere, COL_NOM)
        if "/" not in nom and moteur.trouver_dans_stock(nom):
            if etat == "absent":
                etat = "inactif"
            if etat_2024 == "absent":
                etat_2024 = "inactif"
            self.magasin.set_value(repere, COL_CHEMIN, moteur.trouver_dans_stock(nom))
        protege = self.magasin.get_value(repere, COL_PROTEGE)
        self.magasin.set_value(repere, COL_ETAT, etat)
        self.magasin.set_value(repere, COL_ACTIF, etat.startswith("actif"))
        self.magasin.set_value(repere, COL_ETAT_2024, etat_2024)
        self.magasin.set_value(repere, COL_ACTIF_2024, etat_2024.startswith("actif"))
        self.magasin.set_value(
            repere, COL_ETAT_AFF, etat_affiche(etat, protege, etat_2024)
        )

    def on_categorie_modifiee(self, rendu, chemin, nouveau_texte):
        nouvelle = nouveau_texte.strip()
        if not nouvelle or not self.simulateur_ok():
            return
        repere = self.repere_depuis_chemin(chemin)
        nom = self.magasin.get_value(repere, COL_NOM)
        etat = self.magasin.get_value(repere, COL_ETAT)
        if nouvelle == self.magasin.get_value(repere, COL_CAT):
            return
        try:
            if "/" not in nom and etat in ("actif (lien)", "inactif"):
                # Mod déplacé dans le stock : on déplace vraiment son dossier.
                liens.changer_categorie(nom, nouvelle)
                nouvelle = liens.nom_de_dossier(nouvelle)
            else:
                # Mod pas encore déplacé (ou livrée interne) : on mémorise le choix.
                choix = config.charger_categories()
                choix[nom] = nouvelle
                config.enregistrer_categories(choix)
        except Exception as erreur:
            self.afficher_erreur(str(erreur))
            return
        self.ajouter_categorie(nouvelle)
        self.magasin.set_value(repere, COL_CAT, nouvelle)
        self.maj_options_categories()

    def on_case_cochee(self, rendu, chemin):
        repere = self.repere_depuis_chemin(chemin)
        nom = self.magasin.get_value(repere, COL_NOM)
        titre = self.magasin.get_value(repere, COL_TITRE)
        etat = self.magasin.get_value(repere, COL_ETAT)
        protege = self.magasin.get_value(repere, COL_PROTEGE)
        if etat == "absent":
            return  # mod de la 2024 seule : pas de case 2020
        if not self.simulateur_ok():
            return
        try:
            if etat == "inactif":
                liens.activer(nom)
                self.definir_etat(repere, "actif (lien)", True)
            elif etat == "actif (lien)":
                liens.desactiver(nom)
                self.definir_etat(repere, "inactif", False)
            else:
                if protege and not self.ignorer_protection():
                    self.afficher_info(T(
                        "« %s » est non déplaçable : il reste dans Community.\n"
                        "Clic droit pour le rendre déplaçable, ou active la dérogation "
                        "dans Paramètres (à tes risques et périls)."
                    ) % titre)
                    return
                question = T(
                    "« %s » est un vrai dossier dans Community.\n"
                    "Le déplacer vers le stock et le désactiver ?"
                ) % titre
                if protege:
                    question += T(
                        "\n\nATTENTION : ce mod est non déplaçable (installateur externe ?). "
                        "Dérogation active : à tes risques et périls."
                    )
                if not self.confirmer(question):
                    return
                liens.desactiver(nom)
                self.definir_etat(repere, "inactif", False)
        except Exception as erreur:
            self.afficher_erreur(str(erreur))
        self.maj_compteur()

    def proteger(self, titre, protege):
        # Vrai si on peut déplacer ce mod (sinon un message l'explique).
        if protege and not self.ignorer_protection():
            self.afficher_info(T(
                "« %s » est non déplaçable : il reste dans Community.\n"
                "Clic droit pour le rendre déplaçable, ou active la dérogation "
                "dans Paramètres (à tes risques et périls)."
            ) % titre)
            return False
        return True

    def on_case_2024(self, rendu, chemin):
        if not self.simulateur_ok():
            return
        repere = self.repere_depuis_chemin(chemin)
        nom = self.magasin.get_value(repere, COL_NOM)
        titre = self.magasin.get_value(repere, COL_TITRE)
        etat_2024 = self.magasin.get_value(repere, COL_ETAT_2024)
        protege = self.magasin.get_value(repere, COL_PROTEGE)
        attention = T(
            "\n\nATTENTION : ce mod est non déplaçable (installateur externe ?). "
            "Dérogation active : à tes risques et périls."
        ) if protege else ""
        try:
            if etat_2024 == "inactif":
                liens.activer(nom, "2024")
                self.definir_etat(repere, etat_2024="actif (lien)")
            elif etat_2024 == "actif (lien)":
                liens.desactiver(nom, "2024")
                self.definir_etat(repere, etat_2024="inactif")
            elif etat_2024 == "actif (réel)":
                if not self.proteger(titre, protege):
                    return
                if not self.confirmer(T(
                    "« %s » est un vrai dossier dans le Community de MSFS 2024.\n"
                    "Le déplacer vers le stock et le désactiver dans MSFS 2024 ?"
                ) % titre + attention):
                    return
                liens.desactiver(nom, "2024")
                self.definir_etat(repere, etat_2024="inactif")
            elif etat_2024 == "absent":
                # Vrai dossier de la 2020 : on le range dans le stock (un lien
                # le garde actif dans la 2020), puis on l'active dans la 2024.
                if not self.proteger(titre, protege):
                    return
                if not self.confirmer(T(
                    "« %s » est un vrai dossier dans le Community de MSFS 2020.\n"
                    "Le déplacer vers le stock pour l'activer aussi dans MSFS 2024 ?\n"
                    "Il reste actif dans MSFS 2020 grâce à un lien."
                ) % titre + attention):
                    return
                categorie = self.magasin.get_value(repere, COL_CAT)
                liens.ranger_en_stock(nom, categorie)
                self.definir_etat(repere, "actif (lien)")
                liens.activer(nom, "2024")
                self.definir_etat(repere, etat_2024="actif (lien)")
        except Exception as erreur:
            self.afficher_erreur(str(erreur))
        self.maj_compteur()

    def on_deplacer_selection(self, bouton):
        if not self.simulateur_ok():
            return
        selection = self.vue.get_selection()
        modele, chemins = selection.get_selected_rows()
        reperes = [self.repere_depuis_chemin(chemin) for chemin in chemins]
        a_deplacer = []
        ignores = 0
        proteges_inclus = 0
        for r in reperes:
            etat = self.magasin.get_value(r, COL_ETAT)
            etat_2024 = self.magasin.get_value(r, COL_ETAT_2024)
            if etat != "actif (réel)" and not (
                etat == "absent" and etat_2024 == "actif (réel)"
            ):
                continue
            if self.magasin.get_value(r, COL_PROTEGE):
                if not self.ignorer_protection():
                    ignores += 1
                    continue
                proteges_inclus += 1
            a_deplacer.append(r)
        note = ""
        if ignores:
            note += T("\n(%d mod(s) non déplaçable(s) sont ignoré(s).)") % ignores
        if proteges_inclus:
            note += T(
                "\n\nATTENTION : %d mod(s) non déplaçable(s) "
                "seront déplacés (dérogation active), à tes risques et périls."
            ) % proteges_inclus
        if not a_deplacer:
            self.afficher_info(T(
                "Aucun mod à déplacer dans la sélection : choisis des mods "
                "« Dans Community » (Ctrl+clic ou Maj+clic pour en choisir plusieurs)."
            ) + note)
            return
        question = T(
            "Déplacer %d mod(s) vers le stock, "
            "dans le dossier de leur catégorie ?\n"
            "Un lien reste dans Community : ils restent actifs."
        ) % len(a_deplacer) + note
        if not self.confirmer(question):
            return
        erreurs = []
        for repere in a_deplacer:
            nom = self.magasin.get_value(repere, COL_NOM)
            categorie = self.magasin.get_value(repere, COL_CAT)
            try:
                if self.magasin.get_value(repere, COL_ETAT) == "absent":
                    liens.ranger_en_stock(nom, categorie, "2024")
                    self.definir_etat(repere, etat_2024="actif (lien)")
                else:
                    liens.ranger_en_stock(nom, categorie)
                    self.definir_etat(repere, "actif (lien)", True)
            except Exception as erreur:
                erreurs.append(nom + " : " + str(erreur))
        if erreurs:
            self.afficher_erreur("\n".join(erreurs))
        else:
            self.afficher_info(T("%d mod(s) déplacé(s) vers le stock.") % len(a_deplacer))
        self.maj_compteur()
    def on_remettre_selection(self, bouton):
        if not self.simulateur_ok():
            return
        selection = self.vue.get_selection()
        modele, chemins = selection.get_selected_rows()
        reperes = [self.repere_depuis_chemin(chemin) for chemin in chemins]
        simulateur = self.choisir_simulateur()
        if simulateur is None:
            return
        col = COL_ETAT_2024 if simulateur == "2024" else COL_ETAT
        a_remettre = []
        ignores = 0
        for r in reperes:
            etat = self.magasin.get_value(r, col)
            nom = self.magasin.get_value(r, COL_NOM)
            if etat in ("actif (réel)", "absent", ""):
                ignores += 1
                continue
            a_remettre.append(r)
        note = ""
        if ignores:
            note = T(
                "\n(%d mod(s) ignoré(s) : déjà dans Community.)"
            ) % ignores
        if not a_remettre:
            self.afficher_info(T(
                "Aucun mod à remettre : choisis des mods « Déplacé – actif » "
                "ou « Déplacé – inactif »."
            ) + note)
            return
        question = T(
            "Remettre %d mod(s) dans Community, "
            "sans lien ?\nLeur dossier sort du stock et ils deviennent actifs."
        ) % len(a_remettre) + note
        if moteur.dossiers_community_2024():
            question = "MSFS " + simulateur + " : " + question
        if not self.confirmer(question):
            return
        erreurs = []
        for repere in a_remettre:
            nom = self.magasin.get_value(repere, COL_NOM)
            try:
                nouveau = liens.remettre_dans_community(nom, simulateur)
                # Hors du stock, le mod n'existe plus pour l'autre simulateur.
                autre = self.magasin.get_value(
                    repere, COL_ETAT if simulateur == "2024" else COL_ETAT_2024
                )
                if autre == "inactif":
                    autre = "absent"
                if simulateur == "2024":
                    self.definir_etat(repere, etat=autre, etat_2024="actif (réel)")
                else:
                    self.definir_etat(repere, etat="actif (réel)", etat_2024=autre)
                self.magasin.set_value(repere, COL_CHEMIN, nouveau)
            except Exception as erreur:
                erreurs.append(nom + " : " + str(erreur))
        if erreurs:
            self.afficher_erreur("\n".join(erreurs))
        else:
            self.afficher_info(T("%d mod(s) remis dans Community.") % len(a_remettre))
        self.maj_compteur()

    # ----- Onglet Paramètres -----
    def creer_onglet_parametres(self):
        grille = Gtk.Grid(column_spacing=10, row_spacing=10, margin=20)
        self.champ_community = self.ajouter_ligne(
            grille, 0, T("Dossier Community MSFS 2020 :"), moteur.COMMUNITY, True
        )
        self.champ_community_2024 = self.ajouter_ligne(
            grille, 1, T("Dossier Community MSFS 2024 :"), moteur.COMMUNITY_2024, True
        )
        bouton_chercher_2024 = Gtk.Button(label=T("Chercher"))
        bouton_chercher_2024.set_tooltip_text(
            T("Cherche le dossier Community de MSFS 2024 installé avec Steam")
        )
        bouton_chercher_2024.connect("clicked", self.on_chercher_community_2024)
        grille.attach(bouton_chercher_2024, 3, 1, 1, 1)
        bouton_chercher = Gtk.Button(label=T("Chercher"))
        bouton_chercher.set_tooltip_text(
            T("Cherche le dossier Community de MSFS 2020 installé avec Steam")
        )
        bouton_chercher.connect("clicked", self.on_chercher_community)
        grille.attach(bouton_chercher, 3, 0, 1, 1)
        self.champ_stock = self.ajouter_ligne(
            grille, 2, T("Dossier de stockage :"), moteur.STOCK, True
        )
        self.champ_pmdg = self.ajouter_ligne(
            grille, 3, T("Dossier des livrées PMDG tierces :"),
            moteur.dossier_pmdg() or "", True
        )
        lettre = self.reglages.get("lettre_windows", "E:")
        self.champ_lettre = self.ajouter_ligne(
            grille, 4, T("Lettre Windows du disque du stock :"), lettre, False
        )
        aide_lettre = T(
            "Sous Windows, chaque lien pointe vers le stock avec une adresse "
            "comme E:\\MSFS_Addons_Stock\\...\n"
            "Indique ici la lettre que Windows donne au disque qui contient "
            "le stock (regarde dans « Ce PC » sous Windows).\n"
            "La lettre du disque de MSFS 2024 n'a pas d'importance, même si "
            "c'est un autre disque.\n"
            "Inutile si le stock n'est pas sur un disque NTFS."
        )
        self.champ_lettre.set_tooltip_text(aide_lettre)
        # Rappel du disque concerné, à droite du champ (mis à jour par recharger).
        self.label_disque_stock = Gtk.Label(label="", xalign=0)
        self.label_disque_stock.set_tooltip_text(aide_lettre)
        grille.attach(self.label_disque_stock, 2, 4, 2, 1)

        self.combo_zoom = Gtk.ComboBoxText()
        for mode in ZOOM_MODES:
            self.combo_zoom.append(mode, T(mode))
        mode = self.mode_zoom()
        self.combo_zoom.set_active(ZOOM_MODES.index(mode) if mode in ZOOM_MODES else 2)
        self.ajouter_widget(grille, 5, T("Zoom des images :"), self.combo_zoom)

        ajustement = Gtk.Adjustment(
            value=self.delai_zoom(), lower=0.5, upper=30.0,
            step_increment=0.5, page_increment=1.0,
        )
        self.champ_delai = Gtk.SpinButton(adjustment=ajustement, digits=1)
        self.ajouter_widget(
            grille, 6, T("Délai du survol (secondes) :"), self.champ_delai
        )

        self.combo_langue = Gtk.ComboBoxText()
        self.combo_langue.append("auto", T("Automatique (langue de Linux)"))
        for code, nom in textes.langues_disponibles().items():
            self.combo_langue.append(code, nom)
        self.combo_langue.set_active_id(self.reglages.get("langue", "auto"))
        if self.combo_langue.get_active_id() is None:
            self.combo_langue.set_active_id("auto")
        # « * » : réglage pris en compte au prochain lancement (légende plus bas).
        self.ajouter_widget(grille, 7, T("Langue * :"), self.combo_langue)

        self.combo_affichage = Gtk.ComboBoxText()
        self.combo_affichage.append("deux", T("Deux cases par mod (2020 et 2024)"))
        self.combo_affichage.append("un", T("Un simulateur à la fois"))
        self.combo_affichage.set_active_id(
            self.reglages.get("affichage_simulateurs", "deux")
        )
        if self.combo_affichage.get_active_id() is None:
            self.combo_affichage.set_active_id("deux")
        self.combo_affichage.set_tooltip_text(T(
            "Un simulateur à la fois : un choix MSFS 2020 / MSFS 2024 "
            "apparaît en haut de l'onglet Mods (seulement si MSFS 2024 est trouvé)."
        ))
        self.ajouter_widget(
            grille, 8, T("Affichage MSFS 2020 / 2024 :"), self.combo_affichage
        )

        self.case_derogation = Gtk.CheckButton(
            label=T("Ignorer l'interdiction de déplacer les mods non déplaçables "
                    "(DANGEREUX : à tes risques et périls)")
        )
        self.case_derogation.set_active(self.ignorer_protection())
        grille.attach(self.case_derogation, 0, 9, 3, 1)

        bouton = Gtk.Button(label=T("Enregistrer"))
        bouton.connect("clicked", self.on_enregistrer)
        bouton_reparer = Gtk.Button(label=T("Réparer les liens"))
        bouton_reparer.set_tooltip_text(T(
            "Après avoir déplacé ou renommé le stock ou le dossier PMDG : "
            "indique les nouveaux chemins, clique sur « Enregistrer », "
            "puis sur ce bouton pour recréer les liens cassés de Community."
        ))
        bouton_reparer.connect("clicked", self.on_reparer_liens)
        # Les deux boutons côte à côte, à leur taille naturelle.
        boite_boutons = Gtk.Box(spacing=10)
        boite_boutons.pack_start(bouton, False, False, 0)
        boite_boutons.pack_start(bouton_reparer, False, False, 0)
        grille.attach(boite_boutons, 1, 10, 2, 1)
        legende = Gtk.Label(xalign=0)
        legende.set_markup(
            "<small><i>" + GLib.markup_escape_text(
                T("* Pris en compte au prochain lancement de l'outil.")
            ) + "</i></small>"
        )
        grille.attach(legende, 1, 11, 2, 1)

        # Raccourcis : cocher installe, décocher supprime (tout de suite).
        boite_raccourcis = Gtk.Box(spacing=12)
        for ou, texte in (
            ("menu", T("Dans le menu des applications")),
            ("bureau", T("Sur le bureau")),
        ):
            case = Gtk.CheckButton(label=texte)
            case.set_active(lanceur.est_installe(ou))
            case.set_tooltip_text(T(
                "Cocher crée le raccourci, décocher le supprime "
                "(sans avoir à cliquer sur « Enregistrer »)."
            ))
            case.connect("toggled", self.on_raccourci, ou)
            boite_raccourcis.pack_start(case, False, False, 0)
        self.ajouter_widget(grille, 12, T("Raccourcis de l'outil :"), boite_raccourcis)

        # Mention de l'auteur, en bas de l'onglet.
        grille.attach(Gtk.Separator(), 0, 13, 4, 1)
        # Icône de l'outil à gauche ; à droite, de haut en bas : l'auteur,
        # son avatar, les traducteurs, puis le lien GitHub.
        dossier_outil = os.path.dirname(os.path.abspath(__file__))
        icone = self.image_carree(
            os.path.join(dossier_outil, "extras", "msfs-addon-linker.svg")
        )
        if icone:
            icone.set_valign(Gtk.Align.START)
            grille.attach(icone, 0, 14, 1, 1)
        auteur = Gtk.Label(xalign=0)
        auteur.set_markup(
            "<b>MSFS Addon Linker 1.1.0 beta</b>\n"
            + T("Créé par iky_tg — licence MIT")
            + "\n<small>" + T("Code écrit avec l'aide de Claude (Anthropic)")
            + "</small>"
        )
        # L'avatar de l'auteur à droite de ses trois lignes.
        boite_auteur = Gtk.Box(spacing=16)
        boite_auteur.pack_start(auteur, False, False, 0)
        avatar = self.image_carree(os.path.join(dossier_outil, "avatar.png"), 56)
        if avatar:
            avatar.set_valign(Gtk.Align.CENTER)
            boite_auteur.pack_start(avatar, False, False, 0)
        grille.attach(boite_auteur, 1, 14, 2, 1)
        if textes.ligne_contributeurs():
            contributeurs = Gtk.Label(xalign=0)
            contributeurs.set_markup(
                "<small>" + GLib.markup_escape_text(
                    T("Contributeurs : %s") % textes.ligne_contributeurs()
                ) + "</small>"
            )
            grille.attach(contributeurs, 1, 15, 2, 1)
        lien = Gtk.LinkButton(
            uri="https://github.com/iky-tg/msfs-addon-linker",
            label="github.com/iky-tg/msfs-addon-linker",
        )
        lien.set_halign(Gtk.Align.START)
        grille.attach(lien, 1, 16, 2, 1)
        return grille

    def on_change_onglet(self, onglets, page, numero):
        if numero >= 2:  # Paramètres, Aide
            GLib.idle_add(onglets.grab_focus)

    # ----- Onglet Aide -----
    SECTIONS_AIDE = (
        ("Principe",
         "Tes mods sont rangés dans un dossier de stockage, classés par "
         "catégorie. Dans le dossier Community, l'outil les remplace par des "
         "liens : cocher la case d'un mod crée son lien (le mod est actif), la "
         "décocher enlève le lien (le mod n'est plus chargé). Rien n'est "
         "supprimé : le mod reste dans le stock."),
        ("Premier réglage",
         "Au premier lancement, l'outil cherche les dossiers Community de "
         "MSFS 2020 et de MSFS 2024 dans les bibliothèques Steam. S'il ne les "
         "trouve pas, choisis-les dans l'onglet Paramètres avec « Parcourir… » "
         "(un seul suffit), puis clique sur « Enregistrer ». Ensuite, "
         "sélectionne des mods « Dans Community » dans l'onglet Mods et "
         "clique sur « Déplacer vers le stock »."),
        ("Renommer les dossiers des catégories",
         "L'outil ne renomme jamais un dossier existant du stock : si tes "
         "dossiers de catégories ont été créés dans une autre langue (par "
         "exemple « Aircraft » alors que l'outil est maintenant en français), "
         "ils gardent leur nom. Pour les renommer : 1. ferme l'outil ; "
         "2. renomme les dossiers dans le stock avec ton gestionnaire de "
         "fichiers (par exemple « Aircraft » en « Avions ») ; 3. rouvre l'outil "
         "et clique sur « Réparer les liens » dans l'onglet Paramètres. Ne "
         "saute pas l'étape 3 : sans elle, le simulateur ne trouve plus les "
         "mods actifs de ces dossiers."),
        ("Déplacer ou renommer le stock",
         "Après avoir déplacé ou renommé le dossier de stockage (ou celui des "
         "livrées PMDG), indique les nouveaux chemins dans l'onglet "
         "Paramètres, clique sur « Enregistrer », puis sur « Réparer les "
         "liens »."),
        ("Disques NTFS (double démarrage avec Windows)",
         "Sur un disque NTFS, l'outil crée de vraies jonctions Windows : tes "
         "mods restent actifs sous Windows et dans le Linker de bad2000. "
         "Indique dans l'onglet Paramètres la lettre que Windows donne au "
         "disque du stock (par exemple E:). Le stock et le dossier Community "
         "doivent être sur le même disque NTFS."),
        ("Carte",
         "L'onglet Carte place tes scenery sur une carte du monde. Choisis une "
         "scenery dans la liste, puis clique sur la carte pour la placer (le "
         "clic s'accroche à l'aérodrome le plus proche), ou tape un code ICAO. "
         "Les terrains sont colorés selon leur altitude. Clic droit sur une "
         "scenery de la liste : choisir son type à la main. Clic dans la zone "
         "vide sous la liste, ou Échap : plus rien de choisi."),
        ("Pendant que le simulateur tourne",
         "MSFS ne lit le dossier Community qu'à son démarrage : un mod activé "
         "ou désactivé pendant que le simulateur tourne ne change qu'au "
         "lancement suivant. Il vaut mieux quitter le simulateur avant de "
         "faire des changements."),
        ("Signaler un problème ou proposer une idée",
         "Ouvre une « issue » sur la page GitHub de l'outil (lien en bas de "
         "l'onglet Paramètres), ou laisse un commentaire sur flightsim.to."),
    )

    def creer_onglet_aide(self):
        boite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        boite.set_border_width(20)
        for titre, texte in self.SECTIONS_AIDE:
            etiquette = Gtk.Label(xalign=0)
            etiquette.set_line_wrap(True)
            etiquette.set_max_width_chars(110)
            etiquette.set_markup(
                "<b>" + GLib.markup_escape_text(T(titre)) + "</b>\n"
                + GLib.markup_escape_text(T(texte))
            )
            boite.pack_start(etiquette, False, False, 0)
        defilement = Gtk.ScrolledWindow()
        defilement.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        defilement.add(boite)
        return defilement

    def image_carree(self, chemin, taille=64):
        # Image réduite à cette taille, ou None si elle est absente ou illisible.
        try:
            return Gtk.Image.new_from_pixbuf(
                GdkPixbuf.Pixbuf.new_from_file_at_scale(chemin, taille, taille, True)
            )
        except GLib.Error:
            return None

    def on_raccourci(self, case, ou):
        try:
            if case.get_active():
                lanceur.installer(ou)
            else:
                lanceur.desinstaller(ou)
        except OSError as erreur:
            self.afficher_erreur(str(erreur))
            case.handler_block_by_func(self.on_raccourci)
            case.set_active(lanceur.est_installe(ou))
            case.handler_unblock_by_func(self.on_raccourci)

    def ajouter_widget(self, grille, rang, texte, widget):
        etiquette = Gtk.Label(label=texte, xalign=0)
        widget.set_halign(Gtk.Align.START)
        grille.attach(etiquette, 0, rang, 1, 1)
        grille.attach(widget, 1, rang, 1, 1)

    def ajouter_ligne(self, grille, rang, texte, valeur, parcourir):
        etiquette = Gtk.Label(label=texte, xalign=0)
        champ = Gtk.Entry(text=valeur)
        champ.set_hexpand(True)
        grille.attach(etiquette, 0, rang, 1, 1)
        grille.attach(champ, 1, rang, 1, 1)
        if parcourir:
            bouton = Gtk.Button(label=T("Parcourir…"))
            bouton.connect("clicked", self.on_parcourir, champ)
            grille.attach(bouton, 2, rang, 1, 1)
        return champ

    def on_parcourir(self, bouton, champ):
        boite = Gtk.FileChooserDialog(
            title=T("Choisir un dossier"), transient_for=self,
            action=Gtk.FileChooserAction.SELECT_FOLDER,
        )
        boite.add_buttons(
            T("Annuler"), Gtk.ResponseType.CANCEL, T("Choisir"), Gtk.ResponseType.OK
        )
        boite.set_filename(champ.get_text())
        if boite.run() == Gtk.ResponseType.OK:
            champ.set_text(boite.get_filename())
        boite.destroy()

    def on_chercher_community(self, bouton):
        trouve = config.chercher_community()
        if not trouve:
            self.afficher_erreur(T(
                "Aucun dossier Community trouvé dans les bibliothèques Steam.\n"
                "Choisis-le avec « Parcourir… »."
            ))
            return
        stock = config.stock_par_defaut(trouve)
        self.champ_community.set_text(trouve)
        self.champ_stock.set_text(stock)
        self.afficher_info(T(
            "Dossier Community trouvé :\n%s\n\nDossier de stockage proposé :\n%s\n\n"
            "Vérifie, puis clique sur « Enregistrer »."
        ) % (trouve, stock))

    def on_chercher_community_2024(self, bouton):
        trouve = config.chercher_community_2024()
        if not trouve:
            self.afficher_erreur(T(
                "Aucun dossier Community de MSFS 2024 trouvé dans les "
                "bibliothèques Steam.\nChoisis-le avec « Parcourir… »."
            ))
            return
        self.champ_community_2024.set_text(trouve)
        self.afficher_info(T(
            "Dossier Community de MSFS 2024 trouvé :\n%s\n\n"
            "Vérifie, puis clique sur « Enregistrer »."
        ) % trouve)

    def on_enregistrer(self, bouton):
        community = self.champ_community.get_text().strip()
        community_2024 = self.champ_community_2024.get_text().strip()
        if community_2024 and not os.path.isdir(community_2024):
            self.afficher_erreur(T("Dossier introuvable : %s") % community_2024)
            return
        if not community and not community_2024:
            self.afficher_erreur(T(
                "Indique au moins un dossier Community (MSFS 2020 ou MSFS 2024)."
            ))
            return
        if community and not os.path.isdir(community):
            self.afficher_erreur(T("Dossier introuvable : %s") % community)
            return
        stock = self.champ_stock.get_text().strip()
        if not stock:
            # Pas de stock choisi : on propose l'emplacement habituel.
            stock = config.stock_par_defaut(community or community_2024)
            self.champ_stock.set_text(stock)
        lettre = self.champ_lettre.get_text().strip().upper()
        if not os.path.isdir(stock):
            if not self.confirmer(
                T("Le dossier de stockage n'existe pas encore :\n%s\n\nLe créer ?") % stock
            ):
                return
            try:
                os.makedirs(stock)
            except OSError as erreur:
                self.afficher_erreur(T("Impossible de créer le dossier : %s") % erreur)
                return
        if not re.fullmatch(r"[A-Z]:", lettre):
            self.afficher_erreur(T(
                "La lettre du disque doit ressembler à E: (une lettre suivie de deux-points)."
            ))
            return
        derogation = self.case_derogation.get_active()
        if derogation and not self.ignorer_protection():
            avertissement = T(
                "ATTENTION : en ignorant la protection, tu pourras déplacer des mods "
                "gérés par des installateurs externes (PMDG Operations Center, FlyByWire…).\n"
                "Cela peut les casser ou leur faire perdre leurs mises à jour.\n\n"
                "Continuer, à tes risques et périls ?"
            )
            if not self.confirmer(avertissement):
                self.case_derogation.set_active(False)
                return
        pmdg = self.champ_pmdg.get_text().strip()
        if pmdg and not os.path.isdir(os.path.dirname(pmdg.rstrip("/"))):
            self.afficher_erreur(T("Dossier introuvable : %s") % os.path.dirname(pmdg))
            return
        reglages = dict(self.reglages)  # garde les réglages sans champ (ex. dossier_pmdg)
        reglages.update({
            "community": community,
            "community_2024": community_2024,
            "stock": stock,
            "lettre_windows": lettre,
            "zoom_mode": self.combo_zoom.get_active_id() or "Les deux",
            "zoom_delai": self.champ_delai.get_value(),
            "ignorer_protection": derogation,
            "langue": self.combo_langue.get_active_id() or "auto",
            "affichage_simulateurs": self.combo_affichage.get_active_id() or "deux",
        })
        if pmdg:
            reglages["dossier_pmdg"] = pmdg
        else:
            reglages.pop("dossier_pmdg", None)
        langue_changee = reglages["langue"] != self.reglages.get("langue", "auto")
        config.enregistrer(reglages)
        self.reglages = reglages
        moteur.COMMUNITY = community
        moteur.STOCK = stock
        moteur.COMMUNITY_2024 = community_2024
        moteur.DOSSIER_PMDG = reglages.get("dossier_pmdg")
        self.recharger()
        self.carte.actualiser()
        self.afficher_info(T("Réglages enregistrés, liste rechargée."))
        if langue_changee:
            self.afficher_info(
                T("La nouvelle langue sera utilisée au prochain lancement de l'outil.")
                + "\n\n" + T(
                    "Les dossiers de catégories déjà créés dans le stock gardent "
                    "leur nom. Pour les renommer dans la nouvelle langue, "
                    "regarde l'onglet Aide."
                )
            )
            self.onglets.set_current_page(self.onglets.get_n_pages() - 1)

    def on_reparer_liens(self, bouton):
        if not self.confirmer(T(
            "Recréer les liens cassés de Community vers le stock et le dossier "
            "PMDG actuels ?\n(Pense à enregistrer d'abord les nouveaux chemins.)"
        )):
            return
        repares, introuvables = liens.reparer_liens()
        self.recharger()
        texte = T("%d lien(s) réparé(s).") % repares
        if introuvables:
            texte += T("\n\nIntrouvables (ni dans le stock, ni dans le dossier PMDG) :\n%s") % (
                "\n".join(introuvables[:30])
            )
        self.afficher_info(texte)

    # ----- Taille de la fenêtre -----
    def on_taille_changee(self, fenetre, evenement):
        # On ne retient que la taille « normale », pas celle d'une fenêtre agrandie.
        if not self.is_maximized():
            self.taille_normale = self.get_size()
        return False

    def on_fermeture(self, fenetre, evenement):
        largeur, hauteur = self.taille_normale
        config.enregistrer_fenetre({
            "largeur": largeur,
            "hauteur": hauteur,
            "maximisee": self.is_maximized(),
        })
        return False

    # ----- Boîtes de dialogue -----
    def choisir_simulateur(self):
        # Simulateur concerné par « Remettre dans Community » : celui affiché
        # (un simulateur à la fois), sinon on le demande. None = annulé.
        if not moteur.dossiers_community_2024():
            return "2020"
        seul = self.simulateur_seul()
        if seul:
            return seul
        boite = Gtk.MessageDialog(
            transient_for=self, flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.NONE,
            text=T("Remettre dans le Community de quel simulateur ?"),
        )
        boite.add_buttons(
            T("Annuler"), Gtk.ResponseType.CANCEL,
            "MSFS 2020", 2020, "MSFS 2024", 2024,
        )
        reponse = boite.run()
        boite.destroy()
        if reponse in (2020, 2024):
            return str(reponse)
        return None

    def confirmer(self, texte):
        boite = Gtk.MessageDialog(
            transient_for=self, flags=0,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO, text=texte,
        )
        reponse = boite.run()
        boite.destroy()
        return reponse == Gtk.ResponseType.YES

    def afficher_erreur(self, texte):
        boite = Gtk.MessageDialog(
            transient_for=self, flags=0,
            message_type=Gtk.MessageType.ERROR,
            buttons=Gtk.ButtonsType.OK, text=T("Erreur"),
        )
        boite.format_secondary_text(texte)
        boite.run()
        boite.destroy()

    def afficher_info(self, texte):
        boite = Gtk.MessageDialog(
            transient_for=self, flags=0,
            message_type=Gtk.MessageType.INFO,
            buttons=Gtk.ButtonsType.OK, text=texte,
        )
        boite.run()
        boite.destroy()


GLib.set_prgname("msfs-addon-linker")
GLib.set_application_name("MSFS Addon Linker")
try:
    Gtk.Window.set_default_icon_from_file(
        os.path.join(lanceur.DOSSIER_OUTIL, "extras", "msfs-addon-linker.svg")
    )
except GLib.Error:
    Gtk.Window.set_default_icon_name("msfs-addon-linker")
lanceur.mettre_a_jour()
fenetre = Fenetre()
fenetre.connect("destroy", Gtk.main_quit)
fenetre.show_all()
Gtk.main()
