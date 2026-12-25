#!/usr/bin/env python3
# Onglet « Carte » de l'Addon Linker : les scenery placées sur une carte du monde.
# Molette : zoom. Glisser : déplacer la carte. Clic : placer la scenery choisie.
import math
import os
import re

import cairo
import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk, Pango

import carte
import moteur
from textes import T

ZOOM_MAX = 100.0
PAS_DE_GRILLE = (30, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05, 0.02, 0.01)
MAX_AEROPORTS_DETAIL = 4000  # au-delà, des points plus petits, sans contour
MAX_AEROPORTS_NOMMES = 150  # au-delà, on affiche les points sans leur code
MAX_TUILES = 12            # tuiles de relief gardées en mémoire
TAILLE_ILES = 14           # taille du nom des îles
HELIPORTS_SOUS = 1.5       # largeur visible (degrés) sous laquelle on montre les héliports
ROUGE = (0.85, 0.1, 0.1)
JAUNE = (1.0, 0.85, 0.0)
BLEU = (0.2, 0.55, 1.0)    # sceneries placées d'après leurs objets (sans aérodrome)
RAYON_ACCROCHE = 12        # en pixels : le clic s'accroche à un aéroport proche
MAX_VILLES = 200           # nombre maximum de villes nommées à l'écran


class OngletCarte(Gtk.Box):
    def __init__(self):
        super().__init__(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        self.set_border_width(6)
        self.titres = {}
        self.chemins_mods = {}
        self.positions = {}
        self.autres = {}
        self.occupes = []
        self.terrains = {}   # nom du mod : (code, nom, altitude, type) ou None
        self.types_choisis = {}  # nom du mod : type choisi à la main
        self.tuiles = {}     # (colonne, ligne) : surface cairo de la tuile
        self.ordre_tuiles = []
        self.nom_selectionne = None
        self.visibles = []
        self.proche = None
        self.appui = None
        self.deplace = False
        self.zoom = 1.0
        self.surface = None
        try:
            self.image = GdkPixbuf.Pixbuf.new_from_file(carte.IMAGE_CARTE)
        except Exception:
            self.image = None
        if self.image:
            self.cx = self.image.get_width() / 2
            self.cy = self.image.get_height() / 2
            try:
                self.surface = Gdk.cairo_surface_create_from_pixbuf(
                    self.image, 1, None
                )
            except Exception:
                self.surface = None

        # --- Colonne de gauche : liste et boutons ---
        gauche = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        self.magasin = Gtk.ListStore(str, str, str, str)  # nom, titre, position, type
        self.vue = Gtk.TreeView(model=self.magasin)
        for numero, titre in ((1, T("Scenery")), (2, T("Position")), (3, T("Type"))):
            rendu = Gtk.CellRendererText()
            colonne = Gtk.TreeViewColumn(titre, rendu, text=numero)
            colonne.set_resizable(True)
            if numero == 1:
                # Nom raccourci (« … ») si besoin : Position et Type restent visibles.
                rendu.set_property("ellipsize", Pango.EllipsizeMode.END)
                colonne.set_sizing(Gtk.TreeViewColumnSizing.FIXED)
                colonne.set_fixed_width(170)
            colonne.set_sort_column_id(numero)
            self.vue.append_column(colonne)
        self.vue.get_selection().connect("changed", self.on_selection)
        # Clic dans la zone vide sous la liste, ou Échap : plus rien de choisi.
        self.vue.connect("button-press-event", self.on_clic_liste)
        self.vue.connect("key-press-event", self.on_touche_liste)
        defilement = Gtk.ScrolledWindow()
        defilement.set_min_content_width(260)
        # Pas de défilement horizontal : la liste tient dans la largeur.
        defilement.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        defilement.add(self.vue)
        gauche.pack_start(defilement, True, True, 0)

        aide = Gtk.Label(
            label=T("Choisis une scenery dans la liste, puis clique sur la carte "
            "pour la placer (le clic s'accroche à un aéroport proche). "
            "Molette : zoom. Glisser : déplacer la carte. "
            "Point jaune : la scenery choisie ; points rouges : les autres.")
        )
        aide.set_line_wrap(True)
        aide.set_max_width_chars(36)
        aide.set_xalign(0)
        gauche.pack_start(aide, False, False, 0)

        ligne_icao = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        self.entree_icao = Gtk.Entry()
        self.entree_icao.set_placeholder_text(T("Code ICAO ou lat, lon"))
        self.entree_icao.set_width_chars(12)
        self.entree_icao.connect("activate", self.on_placer_icao)
        bouton_icao = Gtk.Button(label=T("Placer"))
        bouton_icao.connect("clicked", self.on_placer_icao)
        ligne_icao.pack_start(self.entree_icao, True, True, 0)
        ligne_icao.pack_start(bouton_icao, False, False, 0)
        gauche.pack_start(ligne_icao, False, False, 0)

        bouton_retirer = Gtk.Button(label=T("Retirer la position choisie à la main"))
        bouton_retirer.connect("clicked", self.on_retirer)
        gauche.pack_start(bouton_retirer, False, False, 0)
        bouton_actualiser = Gtk.Button(label=T("Actualiser la liste"))
        bouton_actualiser.connect("clicked", lambda b: self.actualiser())
        gauche.pack_start(bouton_actualiser, False, False, 0)

        # --- Colonne de droite : outils de zoom, carte, ligne d'état ---
        droite = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        outils = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=4)
        for texte, action in (
            ("−", lambda b: self.changer_zoom(1 / 1.6)),
            ("+", lambda b: self.changer_zoom(1.6)),
            (T("Tout voir"), lambda b: self.tout_voir()),
        ):
            bouton = Gtk.Button(label=texte)
            bouton.connect("clicked", action)
            outils.pack_start(bouton, False, False, 0)
        self.case_legende = Gtk.CheckButton(label=T("Légende"))
        self.case_legende.set_active(True)
        self.case_legende.connect("toggled", lambda c: self.zone.queue_draw())
        outils.pack_end(self.case_legende, False, False, 0)
        droite.pack_start(outils, False, False, 0)

        self.zone = Gtk.DrawingArea()
        self.zone.set_size_request(400, 300)
        self.zone.add_events(
            Gdk.EventMask.BUTTON_PRESS_MASK
            | Gdk.EventMask.BUTTON_RELEASE_MASK
            | Gdk.EventMask.POINTER_MOTION_MASK
            | Gdk.EventMask.SCROLL_MASK
        )
        self.zone.connect("draw", self.on_dessin)
        self.zone.connect("button-press-event", self.on_appui)
        self.zone.connect("button-release-event", self.on_relache)
        self.zone.connect("motion-notify-event", self.on_mouvement)
        self.zone.connect("scroll-event", self.on_molette)
        droite.pack_start(self.zone, True, True, 0)

        self.etat = Gtk.Label(label="")
        self.etat.set_xalign(0)
        droite.pack_start(self.etat, False, False, 0)

        volet = Gtk.Paned(orientation=Gtk.Orientation.HORIZONTAL)
        volet.pack1(gauche, False, False)
        volet.pack2(droite, True, False)
        volet.set_position(380)
        self.pack_start(volet, True, True, 0)
        self.actualiser()

    # ----- Données -----
    @staticmethod
    def texte_position(position, autres=()):
        if position is None:
            return T("à placer")
        if position[2] == "manuel":
            return T("à la main")
        if position[2] == "objets":
            return T("objets")
        if autres:
            # Pack de plusieurs aéroports : aéroport principal + nombre d'autres.
            return "%s +%d" % (position[2], len(autres))
        return position[2]

    def actualiser(self):
        self.titres = {}
        self.chemins_mods = {}
        self.positions = {}
        self.autres = {}
        self.terrains = {}
        self.types_choisis = carte.charger_types()
        self.magasin.clear()
        for m in moteur.lister_mods():
            if m["categorie"] not in moteur.noms_categorie("Scenery"):
                continue
            position = carte.position_de(m["nom"], m["titre"], m["chemin"])
            self.titres[m["nom"]] = m["titre"]
            self.chemins_mods[m["nom"]] = m["chemin"]
            self.positions[m["nom"]] = position
            autres = carte.autres_points(position, m["chemin"])
            self.autres[m["nom"]] = autres
            self.terrains[m["nom"]] = carte.terrain_de(position)
            self.magasin.append([
                m["nom"], m["titre"], self.texte_position(position, autres),
                self.texte_type(m["nom"]),
            ])
        self.sans_selection()
        self.zone.queue_draw()

    def texte_type(self, nom):
        sorte = self.sorte(nom)
        return T(carte.NOMS_TYPES[sorte]) if sorte in carte.NOMS_TYPES else ""

    def sans_selection(self):
        # Rien de choisi au départ. GTK choisit tout seul la première ligne
        # quand la liste reçoit le focus, sauf si un « curseur » existe déjà :
        # on en pose un sur la première ligne, puis on enlève la sélection.
        if len(self.magasin):
            self.vue.set_cursor(Gtk.TreePath.new_first(), None, False)
        self.vue.get_selection().unselect_all()
        self.nom_selectionne = None

    def on_clic_liste(self, vue, evenement):
        resultat = vue.get_path_at_pos(int(evenement.x), int(evenement.y))
        if evenement.button == 1 and resultat is None:
            vue.get_selection().unselect_all()
            return True
        if evenement.button == 3 and resultat is not None:
            # Clic droit sur une scenery : choisir son type à la main.
            vue.get_selection().select_path(resultat[0])
            nom = self.magasin[resultat[0]][0]
            menu = Gtk.Menu()
            titre = Gtk.MenuItem(label=T("Type de la scenery :"))
            titre.set_sensitive(False)
            menu.append(titre)
            actuel = self.types_choisis.get(nom)
            for sorte in (carte.GRAND, carte.MOYEN, carte.PETIT, carte.MILITAIRE,
                          carte.HYDRO, carte.HELIPORT):
                texte = T(carte.NOMS_TYPES[sorte])
                element = Gtk.CheckMenuItem(label=texte)
                element.set_draw_as_radio(True)
                element.set_active(actuel == sorte)
                element.connect("activate", self.on_choisir_type, nom, sorte)
                menu.append(element)
            menu.append(Gtk.SeparatorMenuItem())
            auto = Gtk.CheckMenuItem(label=T("Automatique (d'après la base des aéroports)"))
            auto.set_draw_as_radio(True)
            auto.set_active(actuel is None)
            auto.connect("activate", self.on_choisir_type, nom, None)
            menu.append(auto)
            menu.show_all()
            menu.popup_at_pointer(evenement)
            return True
        return False

    def on_choisir_type(self, element, nom, sorte):
        if not element.get_active():
            return
        if sorte is None:
            self.types_choisis.pop(nom, None)
        else:
            self.types_choisis[nom] = sorte
        carte.enregistrer_types(self.types_choisis)
        for ligne in self.magasin:
            if ligne[0] == nom:
                ligne[3] = self.texte_type(nom)
        self.zone.queue_draw()

    def on_touche_liste(self, vue, evenement):
        if evenement.keyval == Gdk.KEY_Escape:
            vue.get_selection().unselect_all()
            return True
        return False

    def maj_position(self, nom):
        position = carte.position_de(
            nom, self.titres.get(nom, ""), self.chemins_mods.get(nom, "")
        )
        self.positions[nom] = position
        autres = carte.autres_points(position, self.chemins_mods.get(nom, ""))
        self.autres[nom] = autres
        self.terrains[nom] = carte.terrain_de(position)
        for ligne in self.magasin:
            if ligne[0] == nom:
                ligne[2] = self.texte_position(position, autres)
                ligne[3] = self.texte_type(nom)
        self.zone.queue_draw()

    def placer(self, nom, lat, lon):
        positions = carte.charger_positions()
        positions[nom] = [round(lat, 4), round(lon, 4)]
        carte.enregistrer_positions(positions)
        self.maj_position(nom)

    # ----- Actions -----
    def on_selection(self, selection):
        modele, ligne = selection.get_selected()
        self.nom_selectionne = modele[ligne][0] if ligne else None
        self.zone.queue_draw()

    def on_retirer(self, bouton):
        if not self.nom_selectionne:
            return
        positions = carte.charger_positions()
        if positions.pop(self.nom_selectionne, None) is not None:
            carte.enregistrer_positions(positions)
        self.maj_position(self.nom_selectionne)

    def on_placer_icao(self, widget):
        if not self.nom_selectionne:
            self.etat.set_text(T("Choisis d'abord une scenery dans la liste."))
            return
        texte = self.entree_icao.get_text().strip()
        nombres = re.findall(r"-?\d+(?:[.,]\d+)?", texte)
        if len(nombres) == 2 and not re.search(r"[A-Za-z]", texte):
            lat, lon = (float(n.replace(",", ".")) for n in nombres)
            if not (-90 <= lat <= 90 and -180 <= lon <= 180):
                self.etat.set_text(T("Coordonnées hors limites : %s") % texte)
                return
            self.placer(self.nom_selectionne, lat, lon)
            self.centrer_sur(lat, lon, 12.0)
            self.etat.set_text(T("Placée en %.4f°, %.4f°") % (lat, lon))
            return
        code = texte.upper()
        trouve = carte.aeroports().get(code)
        if not trouve:
            self.etat.set_text(T("Code inconnu : %s") % (code or T("(vide)")))
            return
        self.placer(self.nom_selectionne, trouve[0], trouve[1])
        self.centrer_sur(trouve[0], trouve[1], 12.0)
        self.etat.set_text(T("Placée sur %s : %s") % (code, trouve[2]))

    # ----- Zoom et déplacement -----
    def tout_voir(self):
        if not self.image:
            return
        self.zoom = 1.0
        self.cx = self.image.get_width() / 2
        self.cy = self.image.get_height() / 2
        self.zone.queue_draw()

    def centrer_sur(self, lat, lon, zoom):
        if not self.image:
            return
        x, y = carte.vers_pixels(
            lat, lon, self.image.get_width(), self.image.get_height()
        )
        self.zoom = min(max(zoom, 1.0), ZOOM_MAX)
        self.cx, self.cy = x, y
        self.zone.queue_draw()

    def changer_zoom(self, facteur, mx=None, my=None):
        # Zoom en gardant fixe le point de la carte situé sous (mx, my).
        if not self.image:
            return
        zone = self.zone.get_allocation()
        if zone.width < 2 or zone.height < 2:
            return
        if mx is None:
            mx, my = zone.width / 2, zone.height / 2
        echelle, decalage_x, decalage_y = self.geometrie()
        ix = (mx - decalage_x) / echelle
        iy = (my - decalage_y) / echelle
        self.zoom = min(max(self.zoom * facteur, 1.0), ZOOM_MAX)
        base = min(
            zone.width / self.image.get_width(), zone.height / self.image.get_height()
        )
        nouvelle = base * self.zoom
        self.cx = ix + (zone.width / 2 - mx) / nouvelle
        self.cy = iy + (zone.height / 2 - my) / nouvelle
        self.zone.queue_draw()

    def on_molette(self, zone, evenement):
        if evenement.direction == Gdk.ScrollDirection.UP:
            self.changer_zoom(1.3, evenement.x, evenement.y)
        elif evenement.direction == Gdk.ScrollDirection.DOWN:
            self.changer_zoom(1 / 1.3, evenement.x, evenement.y)
        return True

    def on_appui(self, zone, evenement):
        if evenement.button == 1:
            self.appui = (evenement.x, evenement.y, self.cx, self.cy)
            self.deplace = False
        return True

    def on_mouvement(self, zone, evenement):
        if not self.image:
            return False
        if self.appui and evenement.state & Gdk.ModifierType.BUTTON1_MASK:
            x0, y0, cx0, cy0 = self.appui
            if abs(evenement.x - x0) + abs(evenement.y - y0) > 6:
                self.deplace = True
            if self.deplace:
                echelle = self.geometrie()[0]
                self.cx = cx0 - (evenement.x - x0) / echelle
                self.cy = cy0 - (evenement.y - y0) / echelle
                self.zone.queue_draw()
        self.maj_etat(evenement.x, evenement.y)
        return False

    def on_relache(self, zone, evenement):
        if evenement.button != 1 or not self.appui:
            return False
        deplace = self.deplace
        self.appui = None
        self.deplace = False
        if deplace or not self.nom_selectionne or not self.image:
            return True
        point = self.point_de_la_carte(evenement.x, evenement.y)
        if point is None:
            return True
        self.maj_etat(evenement.x, evenement.y)
        if self.proche:
            lat, lon = self.proche[1], self.proche[2]
        else:
            lat, lon = point
        if self.positions.get(self.nom_selectionne) and not self.confirmer(
            T("Déplacer « %s » ici ?") % self.titres.get(
                self.nom_selectionne, self.nom_selectionne
            )
        ):
            return True
        self.placer(self.nom_selectionne, lat, lon)
        return True

    def confirmer(self, question):
        dialogue = Gtk.MessageDialog(
            transient_for=self.get_toplevel(), modal=True,
            message_type=Gtk.MessageType.QUESTION,
            buttons=Gtk.ButtonsType.YES_NO, text=question,
        )
        reponse = dialogue.run()
        dialogue.destroy()
        return reponse == Gtk.ResponseType.YES

    # ----- Calculs d'affichage -----
    def geometrie(self):
        # Échelle et décalage de la carte dans la zone, selon le zoom et le centre.
        zone = self.zone.get_allocation()
        if not self.image or zone.width < 2 or zone.height < 2:
            return 1.0, 0.0, 0.0
        largeur, hauteur = self.image.get_width(), self.image.get_height()
        base = min(zone.width / largeur, zone.height / hauteur)
        echelle = base * self.zoom
        demi_l = zone.width / (2 * echelle)
        demi_h = zone.height / (2 * echelle)
        if demi_l >= largeur / 2:
            self.cx = largeur / 2
        else:
            self.cx = min(max(self.cx, demi_l), largeur - demi_l)
        if demi_h >= hauteur / 2:
            self.cy = hauteur / 2
        else:
            self.cy = min(max(self.cy, demi_h), hauteur - demi_h)
        decalage_x = zone.width / 2 - self.cx * echelle
        decalage_y = zone.height / 2 - self.cy * echelle
        return echelle, decalage_x, decalage_y

    def vers_ecran(self, lat, lon):
        echelle, decalage_x, decalage_y = self.geometrie()
        x, y = carte.vers_pixels(
            lat, lon, self.image.get_width(), self.image.get_height()
        )
        return decalage_x + x * echelle, decalage_y + y * echelle

    def point_de_la_carte(self, mx, my):
        # (latitude, longitude) sous un point de l'écran, ou None hors de la carte.
        echelle, decalage_x, decalage_y = self.geometrie()
        largeur, hauteur = self.image.get_width(), self.image.get_height()
        x = (mx - decalage_x) / echelle
        y = (my - decalage_y) / echelle
        if not (0 <= x <= largeur and 0 <= y <= hauteur):
            return None
        return carte.vers_coordonnees(x, y, largeur, hauteur)

    def emprise(self):
        # Partie visible de la carte : (lat haut, lat bas, lon gauche, lon droite).
        zone = self.zone.get_allocation()
        echelle, decalage_x, decalage_y = self.geometrie()
        largeur, hauteur = self.image.get_width(), self.image.get_height()
        x0 = max(0.0, -decalage_x / echelle)
        x1 = min(float(largeur), (zone.width - decalage_x) / echelle)
        y0 = max(0.0, -decalage_y / echelle)
        y1 = min(float(hauteur), (zone.height - decalage_y) / echelle)
        lat_haut, lon_gauche = carte.vers_coordonnees(x0, y0, largeur, hauteur)
        lat_bas, lon_droite = carte.vers_coordonnees(x1, y1, largeur, hauteur)
        return lat_haut, lat_bas, lon_gauche, lon_droite

    def calculer_visibles(self, emprise):
        # Aéroports de la partie visible (seulement quand on est assez zoomé).
        lat_haut, lat_bas, lon_g, lon_d = emprise
        self.visibles = []
        if lon_d - lon_g > 30:
            return
        trouves = []
        # Héliports et terrains de ballons : très nombreux (plates-formes en
        # mer, hôpitaux...), seulement quand on est très près.
        tous = lon_d - lon_g < HELIPORTS_SOUS
        for code, (lat, lon, nom, altitude, sorte) in carte.aeroports().items():
            if lat_bas <= lat <= lat_haut and lon_g <= lon <= lon_d:
                if tous or sorte not in (carte.HELIPORT, carte.BALLON):
                    trouves.append((code, lat, lon, nom, altitude, sorte))
        # Les plus hauts en dernier : dessinés par-dessus les autres.
        trouves.sort(key=lambda a: -1 if a[4] is None else a[4])
        self.visibles = trouves

    def maj_etat(self, mx, my):
        # Ligne d'état : coordonnées sous la souris et aéroport le plus proche.
        point = self.point_de_la_carte(mx, my)
        self.proche = None
        if point is None:
            self.etat.set_text("")
            return
        meilleur = RAYON_ACCROCHE ** 2
        for aeroport in self.visibles:
            ex, ey = self.vers_ecran(aeroport[1], aeroport[2])
            distance = (ex - mx) ** 2 + (ey - my) ** 2
            if distance <= meilleur:
                meilleur = distance
                self.proche = aeroport
        texte = "Lat %.3f°   Lon %.3f°" % point
        if self.proche:
            texte += T("   —   %s : %s (clic = placer ici)") % (
                self.proche[0], self.proche[3],
            )
            if self.proche[4] is not None:
                texte += "   —   %d ft" % self.proche[4]
        self.etat.set_text(texte)

    # ----- Dessin -----
    @staticmethod
    def texte_avec_contour(cr, x, y, texte, taille):
        cr.set_font_size(taille)
        cr.set_source_rgba(0, 0, 0, 0.8)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            cr.move_to(x + dx, y + dy)
            cr.show_text(texte)
        cr.set_source_rgb(1, 1, 1)
        cr.move_to(x, y)
        cr.show_text(texte)

    def dessiner_grille(self, cr, emprise):
        # Lignes de latitude et de longitude, avec leurs valeurs.
        zone = self.zone.get_allocation()
        echelle, decalage_x, decalage_y = self.geometrie()
        largeur, hauteur = self.image.get_width(), self.image.get_height()
        lat_haut, lat_bas, lon_g, lon_d = emprise
        pas = PAS_DE_GRILLE[-1]
        for candidat in PAS_DE_GRILLE:
            if (lon_d - lon_g) / candidat >= 6:
                pas = candidat
                break
        gauche = max(0.0, decalage_x)
        droite = min(float(zone.width), decalage_x + largeur * echelle)
        haut = max(0.0, decalage_y)
        bas = min(float(zone.height), decalage_y + hauteur * echelle)
        cr.set_line_width(1)
        cr.select_font_face("Sans")
        for i in range(math.ceil(lon_g / pas), math.floor(lon_d / pas) + 1):
            lon = round(i * pas, 4)
            x = self.vers_ecran(0, lon)[0]
            cr.set_source_rgba(1, 1, 1, 0.35)
            cr.move_to(x, haut)
            cr.line_to(x, bas)
            cr.stroke()
            self.texte_avec_contour(cr, x + 3, haut + 12, "%g°" % lon, 10)
        for i in range(math.ceil(lat_bas / pas), math.floor(lat_haut / pas) + 1):
            lat = round(i * pas, 4)
            y = self.vers_ecran(lat, 0)[1]
            cr.set_source_rgba(1, 1, 1, 0.35)
            cr.move_to(gauche, y)
            cr.line_to(droite, y)
            cr.stroke()
            self.texte_avec_contour(cr, gauche + 3, y - 3, "%g°" % lat, 10)

    def niveau_de_zoom(self):
        # Niveau de zoom « façon carte web » (0 = monde entier sur 256 pixels),
        # pour utiliser les niveaux d'affichage fournis par Natural Earth.
        pixels_par_degre = self.vers_ecran(0, 1)[0] - self.vers_ecran(0, 0)[0]
        return math.log2(max(pixels_par_degre, 0.001) * 360 / 256)

    def place_libre(self, x, y, largeur, hauteur):
        # Vrai (et la place est réservée) si ce rectangle ne chevauche aucun texte.
        for (ox, oy, ol, oh) in self.occupes:
            if x < ox + ol and ox < x + largeur and y < oy + oh and oy < y + hauteur:
                return False
        self.occupes.append((x, y, largeur, hauteur))
        return True

    def dessiner_pays(self, cr, emprise):
        # Noms des pays, en majuscules, centrés sur leur point d'étiquette.
        lat_haut, lat_bas, lon_g, lon_d = emprise
        niveau = self.niveau_de_zoom()
        cr.select_font_face("Sans", 0, 1)  # gras
        for nom, lat, lon, zoom_min, zoom_max in carte.pays():
            if not (zoom_min <= niveau + 1 and niveau <= zoom_max + 1):
                continue
            if not (lat_bas <= lat <= lat_haut and lon_g <= lon <= lon_d):
                continue
            texte = nom.upper()
            cr.set_font_size(13)
            mesure = cr.text_extents(texte)
            x, y = self.vers_ecran(lat, lon)
            x -= mesure.width / 2
            if self.place_libre(x - 2, y - 15, mesure.width + 4, 19):
                self.texte_colore(cr, x, y, texte, 13, (1.0, 1.0, 1.0))
        cr.select_font_face("Sans")

    def dessiner_iles(self, cr, emprise):
        # Îles et territoires rattachés à un pays (La Réunion, Corse...), en
        # gras italique, après les pays : un nom de pays reste prioritaire.
        # La place est réservée maintenant, mais les noms sont écrits à la
        # fin (ecrire_iles), par-dessus les points des aérodromes.
        self.noms_iles = []
        lat_haut, lat_bas, lon_g, lon_d = emprise
        niveau = self.niveau_de_zoom()
        cr.select_font_face("Sans", 1, 1)  # gras italique
        for nom, lat, lon, zoom_min, zoom_max in carte.iles():
            if zoom_min > niveau + 1:
                break  # liste triée : les suivantes demandent plus de zoom
            if niveau > zoom_max + 1:
                continue
            if not (lat_bas <= lat <= lat_haut and lon_g <= lon <= lon_d):
                continue
            cr.set_font_size(TAILLE_ILES)
            mesure = cr.text_extents(nom)
            cx, cy = self.vers_ecran(lat, lon)
            # Sous l'île d'abord (les petites îles restent visibles), sinon
            # au-dessus, sinon à droite : sans cacher les sceneries.
            for x, y in (
                (cx - mesure.width / 2, cy + 22),
                (cx - mesure.width / 2, cy - 12),
                (cx + 14, cy + 5),
            ):
                if self.place_libre(x - 2, y - 16, mesure.width + 4, 21):
                    self.noms_iles.append((x, y, nom))
                    break
        cr.select_font_face("Sans")

    def ecrire_iles(self, cr):
        cr.select_font_face("Sans", 1, 1)
        for x, y, nom in getattr(self, "noms_iles", ()):
            self.texte_colore(cr, x, y, nom, TAILLE_ILES, (0.8, 0.93, 1.0))
        cr.select_font_face("Sans")

    def dessiner_villes(self, cr, emprise):
        # Un petit point et le nom, les villes les plus importantes d'abord.
        lat_haut, lat_bas, lon_g, lon_d = emprise
        niveau = self.niveau_de_zoom()
        cr.select_font_face("Sans", 0, 0)
        nombre = 0
        for nom, lat, lon, zoom_min in carte.villes():
            if zoom_min > niveau + 1:
                break  # liste triée : les suivantes sont encore moins importantes
            if not (lat_bas <= lat <= lat_haut and lon_g <= lon <= lon_d):
                continue
            x, y = self.vers_ecran(lat, lon)
            cr.set_font_size(11)
            mesure = cr.text_extents(nom)
            if not self.place_libre(x - 3, y - 12, mesure.width + 10, 16):
                continue
            cr.new_path()
            cr.arc(x, y, 2.5, 0, 2 * math.pi)
            cr.set_source_rgb(1.0, 0.9, 0.6)
            cr.fill()
            self.texte_colore(cr, x + 5, y + 4, nom, 11, (1.0, 0.9, 0.6))
            nombre += 1
            if nombre >= MAX_VILLES:
                break
        cr.select_font_face("Sans")

    @staticmethod
    def texte_colore(cr, x, y, texte, taille, couleur):
        cr.set_font_size(taille)
        cr.set_source_rgba(0, 0, 0, 0.75)
        for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
            cr.move_to(x + dx, y + dy)
            cr.show_text(texte)
        cr.set_source_rgb(*couleur)
        cr.move_to(x, y)
        cr.show_text(texte)

    def dessiner_aeroports(self, cr):
        # Tous les terrains de la partie visible, colorés selon leur altitude.
        nommes = len(self.visibles) <= MAX_AEROPORTS_NOMMES
        detail = len(self.visibles) <= MAX_AEROPORTS_DETAIL
        cr.set_line_width(1)
        for code, lat, lon, nom, altitude, sorte in self.visibles:
            x, y = self.vers_ecran(lat, lon)
            cr.new_path()
            cr.arc(x, y, 3.2 if detail else 2, 0, 2 * math.pi)
            cr.set_source_rgb(*carte.couleur_altitude(altitude))
            if detail:
                cr.fill_preserve()
                cr.set_source_rgb(0, 0, 0)
                cr.stroke()
            else:
                cr.fill()
            if nommes:
                cr.set_font_size(10)
                mesure = cr.text_extents(code)
                if self.place_libre(x + 4, y - 15, mesure.width + 4, 13):
                    self.texte_avec_contour(cr, x + 6, y - 5, code, 10)

    def point(self, cr, position, rayon, couleur, sorte=None):
        x, y = self.vers_ecran(position[0], position[1])
        self.symbole(cr, x, y, rayon, couleur, sorte)

    @staticmethod
    def symbole(cr, x, y, rayon, couleur, sorte=None):
        # Symbole d'une scenery installée selon le type du terrain : cercle
        # (grand cercle cerclé pour un grand aéroport, petit pour un aérodrome),
        # triangle (militaire), losange (hydrobase), carré « H » (héliport).
        cr.new_path()
        if sorte == carte.MILITAIRE:
            r = rayon * 1.35
            cr.move_to(x, y - r)
            cr.line_to(x + r * 0.95, y + r * 0.7)
            cr.line_to(x - r * 0.95, y + r * 0.7)
            cr.close_path()
        elif sorte == carte.HYDRO:
            r = rayon * 1.3
            cr.move_to(x, y - r)
            cr.line_to(x + r, y)
            cr.line_to(x, y + r)
            cr.line_to(x - r, y)
            cr.close_path()
        elif sorte == carte.HELIPORT:
            r = rayon * 0.95
            cr.rectangle(x - r, y - r, 2 * r, 2 * r)
        else:
            facteur = {carte.GRAND: 1.3, carte.PETIT: 0.8}.get(sorte, 1.0)
            cr.arc(x, y, rayon * facteur, 0, 2 * math.pi)
        # Liseré blanc autour : les sceneries ressortent parmi les terrains.
        cr.set_source_rgb(1, 1, 1)
        cr.set_line_width(4)
        cr.stroke_preserve()
        cr.set_source_rgb(*couleur)
        cr.fill_preserve()
        cr.set_source_rgb(0, 0, 0)
        cr.set_line_width(1.5)
        cr.stroke()
        if sorte == carte.GRAND:
            cr.new_path()
            cr.arc(x, y, rayon * 0.5, 0, 2 * math.pi)
            cr.stroke()
        elif sorte == carte.HELIPORT and rayon >= 4:
            cr.set_font_size(rayon * 1.5)
            mesure = cr.text_extents("H")
            cr.move_to(x - mesure.width / 2 - mesure.x_bearing, y + mesure.height / 2)
            cr.show_text("H")
            cr.new_path()

    # ----- Fond de carte détaillé (tuiles de relief) -----
    def tuile(self, colonne, ligne):
        # Surface cairo d'une tuile de relief (chargée à la demande, les plus
        # récentes gardées en mémoire), ou None si le fichier manque.
        cle = (colonne, ligne)
        if cle in self.tuiles:
            self.ordre_tuiles.remove(cle)
            self.ordre_tuiles.append(cle)
            return self.tuiles[cle]
        surface = None
        chemin = os.path.join(carte.DOSSIER_RELIEF, "%d_%d.jpg" % cle)
        try:
            image = GdkPixbuf.Pixbuf.new_from_file(chemin)
            surface = Gdk.cairo_surface_create_from_pixbuf(image, 1, None)
        except Exception:
            surface = None
        self.tuiles[cle] = surface
        self.ordre_tuiles.append(cle)
        while len(self.ordre_tuiles) > MAX_TUILES:
            del self.tuiles[self.ordre_tuiles.pop(0)]
        return surface

    def dessiner_relief(self, cr, echelle, decalage_x, decalage_y):
        # Quand on zoome, l'image de base (2048 pixels de large) devient floue :
        # on dessine par-dessus les tuiles de l'image détaillée qui sont visibles.
        largeur, hauteur = self.image.get_width(), self.image.get_height()
        detail = carte.TUILES_X * carte.TAILLE_TUILE / largeur  # 5,27 en général
        if echelle < 1.2:
            return
        zone = self.zone.get_allocation()
        cote = largeur / carte.TUILES_X  # côté d'une tuile, en pixels de base
        x0 = max(0.0, -decalage_x / echelle)
        x1 = min(float(largeur), (zone.width - decalage_x) / echelle)
        y0 = max(0.0, -decalage_y / echelle)
        y1 = min(float(hauteur), (zone.height - decalage_y) / echelle)
        for ligne in range(int(y0 // cote), min(carte.TUILES_Y, int(y1 // cote) + 1)):
            for colonne in range(
                int(x0 // cote), min(carte.TUILES_X, int(x1 // cote) + 1)
            ):
                surface = self.tuile(colonne, ligne)
                if surface is None:
                    continue
                cr.save()
                cr.translate(
                    decalage_x + colonne * cote * echelle,
                    decalage_y + ligne * cote * echelle,
                )
                cr.scale(echelle / detail, echelle / detail)
                cr.set_source_surface(surface, 0, 0)
                cr.get_source().set_extend(cairo.EXTEND_PAD)
                cr.rectangle(0, 0, carte.TAILLE_TUILE, carte.TAILLE_TUILE)
                cr.fill()
                cr.restore()

    # ----- Légende -----
    def dessiner_legende(self, cr):
        # Coin en bas à droite : couleurs d'altitude (quand les terrains sont
        # affichés) et symboles des types de terrain des sceneries.
        if not self.case_legende.get_active():
            return
        zone = self.zone.get_allocation()
        lignes = []
        if self.visibles:
            lignes.append(("titre", T("Altitude du terrain")))
            for texte, altitude in (
                ("< 1 500 ft", 500), ("1 500 – 3 000 ft", 2200),
                ("3 000 – 5 000 ft", 4000), ("5 000 – 7 000 ft", 6000),
                ("7 000 – 9 000 ft", 8000), ("> 9 000 ft", 9500),
                (T("altitude inconnue"), None),
            ):
                lignes.append(("altitude", texte, altitude))
        lignes.append(("titre", T("Tes sceneries")))
        for sorte in (carte.GRAND, carte.MOYEN, carte.PETIT, carte.MILITAIRE,
                      carte.HYDRO, carte.HELIPORT):
            texte = T(carte.NOMS_TYPES[sorte])
            if sorte == carte.MILITAIRE:
                texte += " " + T("(d'après le nom)")
            lignes.append(("type", texte, sorte))
        lignes.append(("objets", T("Objets, sans aérodrome"), None))
        cr.select_font_face("Sans")
        cr.set_font_size(12)
        largeur = 30 + max(cr.text_extents(l[1]).x_advance for l in lignes)
        hauteur = 10 + 20 * len(lignes)
        x0, y0 = zone.width - largeur - 10, zone.height - hauteur - 10
        cr.new_path()
        cr.rectangle(x0, y0, largeur, hauteur)
        cr.set_source_rgba(0.1, 0.07, 0.2, 0.78)
        cr.fill()
        y = y0 + 20
        for l in lignes:
            if l[0] == "titre":
                cr.select_font_face("Sans", 0, 1)
                cr.set_source_rgb(1, 1, 1)
                cr.move_to(x0 + 8, y)
                cr.show_text(l[1])
                cr.select_font_face("Sans")
            else:
                if l[0] == "altitude":
                    cr.new_path()
                    cr.arc(x0 + 14, y - 4, 4.5, 0, 2 * math.pi)
                    cr.set_source_rgb(*carte.couleur_altitude(l[2]))
                    cr.fill_preserve()
                    cr.set_source_rgb(0, 0, 0)
                    cr.set_line_width(1)
                    cr.stroke()
                elif l[0] == "objets":
                    self.symbole(cr, x0 + 14, y - 4, 5, BLEU)
                else:
                    self.symbole(cr, x0 + 14, y - 4, 5, ROUGE, l[2])
                cr.set_source_rgb(1, 1, 1)
                cr.set_font_size(12)
                cr.move_to(x0 + 26, y)
                cr.show_text(l[1])
            y += 20
        cr.new_path()

    def on_dessin(self, zone, cr):
        if not self.image:
            return False
        echelle, decalage_x, decalage_y = self.geometrie()
        cr.save()
        cr.translate(decalage_x, decalage_y)
        cr.scale(echelle, echelle)
        if self.surface:
            cr.set_source_surface(self.surface, 0, 0)
        else:
            Gdk.cairo_set_source_pixbuf(cr, self.image, 0, 0)
        cr.paint()
        cr.restore()
        self.dessiner_relief(cr, echelle, decalage_x, decalage_y)

        emprise = self.emprise()
        self.calculer_visibles(emprise)
        self.dessiner_grille(cr, emprise)
        # Rectangles déjà occupés par un texte : un nom n'est écrit que s'il
        # ne chevauche rien. Ordre de priorité : scenery choisie, pays,
        # aéroports, puis villes.
        self.occupes = []
        # Les symboles des sceneries ne sont jamais recouverts par un nom.
        for position in self.positions.values():
            if position:
                x, y = self.vers_ecran(position[0], position[1])
                self.occupes.append((x - 9, y - 9, 18, 18))
        choisie = self.positions.get(self.nom_selectionne)
        if choisie:
            x, y = self.vers_ecran(choisie[0], choisie[1])
            cr.set_font_size(12)
            mesure = cr.text_extents(self.titres.get(self.nom_selectionne, ""))
            self.place_libre(x - 8, y - 10, mesure.width + 22, 18)
        self.dessiner_pays(cr, emprise)
        self.dessiner_iles(cr, emprise)
        self.dessiner_aeroports(cr)
        self.dessiner_villes(cr, emprise)
        self.ecrire_iles(cr)
        for nom, position in self.positions.items():
            if position and nom != self.nom_selectionne:
                for autre in self.autres.get(nom, ()):
                    self.point(cr, autre, 3.5, (0.85, 0.1, 0.1))
                self.point(
                    cr, position, 5.5, self.couleur(nom, position), self.sorte(nom)
                )
        choisie = self.positions.get(self.nom_selectionne)
        if choisie:
            # Les autres aéroports du pack en jaune, avec leur code.
            for autre in self.autres.get(self.nom_selectionne, ()):
                self.point(cr, autre, 5, (1.0, 0.85, 0.0))
                x, y = self.vers_ecran(autre[0], autre[1])
                cr.set_font_size(10)
                mesure = cr.text_extents(autre[2])
                if self.place_libre(x + 5, y - 13, mesure.width + 4, 13):
                    self.texte_avec_contour(cr, x + 7, y - 3, autre[2], 10)
            self.point(
                cr, choisie, 8, (1.0, 0.85, 0.0), self.sorte(self.nom_selectionne)
            )
            x, y = self.vers_ecran(choisie[0], choisie[1])
            self.texte_avec_contour(
                cr, x + 12, y + 4, self.titres.get(self.nom_selectionne, ""), 12
            )
        self.dessiner_legende(cr)
        return False

    def sorte(self, nom):
        # Type choisi à la main, sinon celui de la base des aéroports.
        if nom in self.types_choisis:
            return self.types_choisis[nom]
        terrain = self.terrains.get(nom)
        return terrain[3] if terrain else None

    def couleur(self, nom, position):
        # Rouge, ou bleu pour une scenery placée d'après ses objets.
        return BLEU if position and position[2] == "objets" else ROUGE
