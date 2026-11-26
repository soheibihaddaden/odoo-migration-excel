"""
migrer.py : point d'entrée en ligne de commande.

Exemples :
    python migrer.py --simulation          # contrôle complet, rien n'est écrit dans Odoo
    python migrer.py                       # migration réelle du fichier d'exemple
    python migrer.py export_client.xlsx    # migration d'un autre fichier
"""

# argparse : lire les options de la ligne de commande.
import argparse
# sys : code de sortie et sortie d'erreur.
import sys

# requests : pour reconnaître une erreur de connexion (Odoo arrêté...).
import requests

from migration.execution import executer
from migration.lecture import FichierInvalide
from migration.odoo_client import OdooError


def main():
    """Lance la migration et renvoie le code de sortie (0 = terminé, 1 = impossible)."""
    parseur = argparse.ArgumentParser(
        description="Reprise des clients, produits et factures d'un ancien logiciel (Excel) dans Odoo 19 (API JSON-2).")
    parseur.add_argument("fichier", nargs="?", default="donnees/ancien_logiciel.xlsx",
                         help="classeur Excel à migrer (défaut : le fichier d'exemple)")
    parseur.add_argument("--simulation", action="store_true",
                         help="tout contrôler et comparer avec Odoo sans rien y écrire")
    parseur.add_argument("--rapports", default="rapports",
                         help="dossier où écrire le rapport Excel (défaut : rapports/)")
    options = parseur.parse_args()

    try:
        rapport = executer(options.fichier, simulation=options.simulation)
    except (FichierInvalide, OdooError, requests.RequestException) as erreur:
        # Problème bloquant (fichier mal formé, Odoo injoignable, clé refusée) : rien n'a été importé.
        print(f"Migration impossible : {erreur}", file=sys.stderr)
        return 1

    # Résumé à l'écran + rapport détaillé dans un fichier Excel.
    rapport.afficher()
    chemin = rapport.enregistrer(options.rapports)
    print(f"\nRapport détaillé : {chemin}")
    return 0


if __name__ == "__main__":
    # sys.exit transmet le code de sortie au terminal (utile dans un script ou une CI).
    sys.exit(main())
