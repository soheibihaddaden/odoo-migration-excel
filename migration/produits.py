"""
produits.py : reprise de la feuille "Produits" dans les articles Odoo.

Dans Odoo, un article a deux niveaux :
  - product.template : la fiche (nom, prix, catégorie, taxes...) ;
  - product.product  : la variante réellement vendue (taille, couleur...).
Un article sans variante a exactement UNE product.product : c'est elle qu'on
met sur les lignes de facture.

Règles :
  - la référence (champ "Référence interne", default_code) identifie l'article ;
  - une référence déjà présente dans Odoo n'est PAS modifiée (Odoo fait foi) ;
  - la "Famille" de l'ancien logiciel est traduite en catégorie Odoo ;
  - la famille "Services" donne un article de type service (non stockable).
"""

# Fonctions de nettoyage.
from .nettoyage import cle_doublon, euros, montant, nombre_fr, oui_non, texte, vide
# ID_FICTIF : identifiant en simulation ; OdooError : erreur renvoyée par Odoo.
from .odoo_client import ID_FICTIF, OdooError

FEUILLE = "Produits"

# Famille de l'ancien logiciel (clé normalisée) -> chemin complet de la catégorie Odoo.
# Les catégories du projet odoo-pme-fictive sont réutilisées ; "Logiciels" sera créée.
FAMILLES = {
    "portables": "Matériel informatique / Ordinateurs portables",
    "fixes": "Matériel informatique / Ordinateurs fixes",
    "ecrans": "Matériel informatique / Écrans",
    "peripheriques": "Matériel informatique / Périphériques",
    "imprimantes": "Matériel informatique / Périphériques",
    "accessoires": "Matériel informatique / Accessoires",
    "cablage": "Matériel informatique / Accessoires",
    "energie": "Matériel informatique / Accessoires",
    "logiciels": "Logiciels",
    "services": "Services",
}
# Catégorie utilisée quand la famille est vide ou inconnue.
CATEGORIE_PAR_DEFAUT = "Matériel informatique"


def preparer_produits(tableau, rapport):
    """Contrôle la feuille Produits et renvoie la liste des articles valides."""
    valides = []
    # Référence -> numéro de la ligne où elle a été vue (pour signaler les doublons).
    vues = {}

    for ligne in tableau.to_dict("records"):
        numero = ligne["ligne"]
        # Référence en majuscules, sans espaces parasites.
        reference = texte(ligne["reference"]).upper()
        nom = texte(ligne["nom"])

        # --- Champs obligatoires et doublons --------------------------------
        if not reference:
            rapport.ajouter(FEUILLE, numero, "?", "erreur", f"référence vide (« {nom} »)")
            continue
        if not nom:
            rapport.ajouter(FEUILLE, numero, reference, "erreur", "désignation vide")
            continue
        if reference in vues:
            rapport.ajouter(FEUILLE, numero, reference, "doublon",
                            f"référence déjà présente ligne {vues[reference]} : ligne ignorée")
            continue

        # --- Valeurs numériques et Oui/Non ----------------------------------
        try:
            prix_vente = montant(ligne["prix_vente"], "prix de vente")
            # Un prix d'achat absent vaut 0 (cas des services).
            prix_achat = 0.0 if vide(ligne["prix_achat"]) else montant(ligne["prix_achat"], "prix d'achat")
            if prix_vente < 0:
                raise ValueError(f"prix de vente négatif ({nombre_fr(prix_vente)})")
            if prix_achat < 0:
                raise ValueError(f"prix d'achat négatif ({nombre_fr(prix_achat)})")
            # Le taux est seulement lu ici ; la taxe Odoo correspondante est cherchée à l'import.
            taux = montant(ligne["taux_tva"], "taux de TVA")
            stocke = oui_non(ligne["stocke"])
        except ValueError as erreur:
            rapport.ajouter(FEUILLE, numero, reference, "erreur", str(erreur))
            continue

        # --- Famille -> catégorie Odoo --------------------------------------
        famille = texte(ligne["famille"])
        categorie = FAMILLES.get(cle_doublon(famille))
        if not categorie:
            categorie = CATEGORIE_PAR_DEFAUT
            rapport.avertir(FEUILLE, numero, reference,
                            f"famille « {famille} » inconnue : article classé dans « {CATEGORIE_PAR_DEFAUT} »")
        # Les articles de la famille Services sont des prestations, pas des biens.
        service = categorie == "Services"
        if service and stocke:
            rapport.avertir(FEUILLE, numero, reference, "un service ne se stocke pas : « Stocké = Oui » ignoré")
            stocke = False

        # L'article est retenu.
        vues[reference] = numero
        valides.append({
            "ligne": numero,
            "reference": reference,
            "nom": nom,
            "categorie": categorie,
            "service": service,
            "stocke": stocke,
            "prix_vente": prix_vente,
            "prix_achat": prix_achat,
            "taux": taux,
        })
    return valides


def categorie_id(odoo, chemin, categories, simulation):
    """Renvoie l'id de la catégorie "Parent / Enfant", en créant les niveaux manquants.

    categories : cache {chemin complet: id}, complété au fil des créations.
    """
    # Déjà connue : rien à faire.
    if chemin in categories:
        return categories[chemin]
    # Sinon on la crée sous son parent (lui-même créé si besoin, d'où l'appel récursif).
    parent, _, nom = chemin.rpartition(" / ")
    valeurs = {"name": nom}
    if parent:
        valeurs["parent_id"] = categorie_id(odoo, parent, categories, simulation)
    # En simulation, on ne crée rien.
    categories[chemin] = ID_FICTIF if simulation else odoo.create("product.category", valeurs)
    return categories[chemin]


def importer_produits(odoo, valides, taxes, rapport, simulation=False):
    """Crée les articles manquants. Renvoie {référence: {"id": variante, "service": bool}}.

    Le résultat contient AUSSI les articles qui existaient déjà dans Odoo sans être
    dans le fichier (ex. ACC-002) : une facture peut très bien les utiliser.
    """
    # Toutes les variantes qui ont une référence : c'est la base de la recherche de doublons.
    existants = odoo.search_read("product.product", [("default_code", "!=", False)],
                                 ["default_code", "name", "type", "list_price"])
    par_ref = {p["default_code"].upper(): p for p in existants}
    # Résultat, initialisé avec le catalogue Odoo existant.
    articles = {ref: {"id": p["id"], "service": p["type"] == "service"} for ref, p in par_ref.items()}
    # Catégories existantes : chemin complet ("Matériel informatique / Écrans") -> id.
    categories = {c["complete_name"]: c["id"] for c in odoo.search_read("product.category", [], ["complete_name"])}

    for produit in valides:
        reference, numero = produit["reference"], produit["ligne"]
        try:
            # --- Déjà dans Odoo : on ne touche à rien ------------------------
            if reference in par_ref:
                existant = par_ref[reference]
                message = f"existe déjà dans Odoo : « {existant['name']} », non modifié"
                # On signale tout de même un écart de prix, à vérifier par le client.
                if abs(existant["list_price"] - produit["prix_vente"]) > 0.005:
                    message += (f" (prix Odoo {euros(existant['list_price'])} conservé, "
                                f"fichier {euros(produit['prix_vente'])})")
                rapport.ajouter(FEUILLE, numero, reference, "déjà présent", message)
                continue

            # --- Taxe de vente : selon le taux ET la nature (bien / service) -
            try:
                taxe = taxes.trouver(produit["taux"], produit["service"])
            except ValueError as erreur:
                rapport.ajouter(FEUILLE, numero, reference, "erreur", str(erreur))
                continue

            # --- Catégorie (créée si elle n'existe pas encore) ----------------
            nouvelle = produit["categorie"] not in categories
            categ = categorie_id(odoo, produit["categorie"], categories, simulation)
            if nouvelle:
                rapport.avertir(FEUILLE, numero, reference, f"catégorie « {produit['categorie']} » créée dans Odoo")

            valeurs = {
                "name": produit["nom"],
                "default_code": reference,
                "categ_id": categ,
                # Odoo 19 : "consu" = bien, "service" = prestation ; is_storable = suivi du stock.
                "type": "service" if produit["service"] else "consu",
                "is_storable": produit["stocke"],
                "list_price": produit["prix_vente"],
                "standard_price": produit["prix_achat"],
                # (6, 0, [ids]) : "remplace la liste des taxes par celle-ci".
                "taxes_id": [(6, 0, [taxe])],
                # Mêmes règles que le catalogue existant : biens facturés à la livraison,
                # services à la commande.
                "invoice_policy": "order" if produit["service"] else "delivery",
                "purchase_method": "purchase" if produit["service"] else "receive",
                "sale_ok": True,
                "purchase_ok": True,
            }

            if simulation:
                articles[reference] = {"id": ID_FICTIF, "service": produit["service"]}
                rapport.ajouter(FEUILLE, numero, reference, "créé", "simulation : serait créé")
                continue

            # Création de la fiche, puis lecture de sa variante unique.
            modele = odoo.create("product.template", valeurs)
            variante = odoo.read("product.template", [modele], ["product_variant_id"])[0]["product_variant_id"][0]
            articles[reference] = {"id": variante, "service": produit["service"]}
            rapport.ajouter(FEUILLE, numero, reference, "créé", f"article n° {modele}")
        except OdooError as erreur:
            rapport.ajouter(FEUILLE, numero, reference, "erreur", str(erreur))

    return articles
