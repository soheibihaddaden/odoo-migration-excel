"""
execution.py : enchaîne toute la migration.

    1. lecture du classeur Excel ;
    2. préparation des trois feuilles (contrôles SANS Odoo) ;
    3. import dans Odoo, dans l'ordre des dépendances :
       clients et produits d'abord, factures ensuite (elles en ont besoin).
"""

# Les étapes de chaque feuille.
from .clients import importer_clients, preparer_clients
from .factures import importer_factures, preparer_factures
from .lecture import lire_classeur
from .odoo_client import OdooClient
from .produits import importer_produits, preparer_produits
from .rapport import Rapport
from .taxes import Taxes


def preparer(chemin, rapport):
    """Lit et contrôle le classeur, sans Odoo. Renvoie un dictionnaire des données prêtes."""
    feuilles = lire_classeur(chemin)
    clients, alias, rejetes = preparer_clients(feuilles["Clients"], rapport)
    return {
        "clients": clients,
        "alias": alias,
        "clients_rejetes": rejetes,
        "produits": preparer_produits(feuilles["Produits"], rapport),
        "factures": preparer_factures(feuilles["Factures"], rapport),
    }


def executer(chemin, odoo=None, simulation=False):
    """Migre le classeur dans Odoo et renvoie le rapport.

    odoo       : client JSON-2 ; par défaut, créé à partir du fichier .env ;
    simulation : True = tout contrôler et tout comparer avec Odoo, sans rien écrire.
    """
    rapport = Rapport(simulation)
    # Étape 1 et 2 : une erreur de structure (feuille absente...) arrête tout ici, avant Odoo.
    donnees = preparer(chemin, rapport)

    # Étape 3 : connexion et import.
    odoo = odoo or OdooClient.depuis_env()
    taxes = Taxes(odoo)

    print("Clients...")
    ids_clients = importer_clients(odoo, donnees["clients"], rapport, simulation)
    # Chaque code de l'ancien logiciel (doublons compris) pointe vers le partenaire retenu.
    partenaires = {code: ids_clients[retenu] for code, retenu in donnees["alias"].items() if retenu in ids_clients}

    print("Produits...")
    articles = importer_produits(odoo, donnees["produits"], taxes, rapport, simulation)

    print("Factures...")
    importer_factures(odoo, donnees["factures"], partenaires, donnees["clients_rejetes"],
                      articles, taxes, rapport, simulation)
    return rapport
