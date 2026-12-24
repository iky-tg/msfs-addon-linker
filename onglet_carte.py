#!/usr/bin/env python3
# Onglet « Carte » de l'Addon Linker : les scenery placées sur une carte du monde.
# Molette : zoom. Glisser : déplacer la carte. Clic : placer la scenery choisie.
import math
import re

import gi

gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import Gdk, GdkPixbuf, Gtk

import carte
import moteur
from textes import T

ZOOM_MAX = 40.0
PAS_DE_GRILLE = (30, 10, 5, 2, 1, 0.5, 0.2, 0.1, 0.05)
MAX_AEROPORTS = 1500       # au-delà, trop dense : on ne les affiche pas
MAX_AEROPORTS_NOMMES = 150  # au-delà, on affiche les points sans leur code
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
        self.magasin = Gtk.ListStore(str, str, str)  # nom, titre, position
        self.vue = Gtk.TreeView(model=self.magasin)
        for numero, titre in ((1, T("Scenery")), (2, T("Position"))):
            colonne = Gtk.TreeViewColumn(titre, Gtk.CellRendererText(), text=numero)
            colonne.set_resizable(True)
            colonne.set_sort_column_id(numero)
            self.vue.append_column(colonne)
        self.vue.get_selection().connect("changed", self.on_selection)
        defilement = Gtk.ScrolledWindow()
        defilement.set_min_content_width(260)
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
        volet.set_position(300)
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
            self.magasin.append(
                [m["nom"], m["titre"], self.texte_position(position, autres)]
            )
        self.zone.queue_draw()

    def maj_position(self, nom):
        position = carte.position_de(
            nom, self.titres.get(nom, ""), self.chemins_mods.get(nom, "")
        )
        self.positions[nom] = position
        autres = carte.autres_points(position, self.chemins_mods.get(nom, ""))
        self.autres[nom] = autres
        for ligne in self.magasin:
            if ligne[0] == nom:
                ligne[2] = self.texte_position(position, autres)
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
        self.placer(self.nom_selectionne, lat, lon)
        return True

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
        for code, (lat, lon, nom) in carte.aeroports().items():
            if lat_bas <= lat <= lat_haut and lon_g <= lon <= lon_d:
                trouves.append((code, lat, lon, nom))
                if len(trouves) > MAX_AEROPORTS:
                    return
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
        nommes = len(self.visibles) <= MAX_AEROPORTS_NOMMES
        for code, lat, lon, nom in self.visibles:
            x, y = self.vers_ecran(lat, lon)
            cr.new_path()
            cr.arc(x, y, 3, 0, 2 * math.pi)
            cr.set_source_rgb(0.15, 0.15, 0.15)
            cr.fill_preserve()
            cr.set_source_rgb(1, 1, 1)
            cr.set_line_width(1)
            cr.stroke()
            if nommes:
                cr.set_font_size(10)
                mesure = cr.text_extents(code)
                if self.place_libre(x + 4, y - 15, mesure.width + 4, 13):
                    self.texte_avec_contour(cr, x + 6, y - 5, code, 10)

    def point(self, cr, position, rayon, couleur):
        x, y = self.vers_ecran(position[0], position[1])
        cr.new_path()
        cr.arc(x, y, rayon, 0, 2 * math.pi)
        cr.set_source_rgb(*couleur)
        cr.fill_preserve()
        cr.set_source_rgb(0, 0, 0)
        cr.set_line_width(1.5)
        cr.stroke()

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

        emprise = self.emprise()
        self.calculer_visibles(emprise)
        self.dessiner_grille(cr, emprise)
        # Rectangles déjà occupés par un texte : un nom n'est écrit que s'il
        # ne chevauche rien. Ordre de priorité : scenery choisie, pays,
        # aéroports, puis villes.
        self.occupes = []
        choisie = self.positions.get(self.nom_selectionne)
        if choisie:
            x, y = self.vers_ecran(choisie[0], choisie[1])
            cr.set_font_size(12)
            mesure = cr.text_extents(self.titres.get(self.nom_selectionne, ""))
            self.place_libre(x - 8, y - 10, mesure.width + 22, 18)
        self.dessiner_pays(cr, emprise)
        self.dessiner_aeroports(cr)
        self.dessiner_villes(cr, emprise)
        for nom, position in self.positions.items():
            if position and nom != self.nom_selectionne:
                for autre in self.autres.get(nom, ()):
                    self.point(cr, autre, 3.5, (0.85, 0.1, 0.1))
                self.point(cr, position, 5, (0.85, 0.1, 0.1))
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
            self.point(cr, choisie, 8, (1.0, 0.85, 0.0))
            x, y = self.vers_ecran(choisie[0], choisie[1])
            self.texte_avec_contour(
                cr, x + 11, y + 4, self.titres.get(self.nom_selectionne, ""), 12
            )
        return False
