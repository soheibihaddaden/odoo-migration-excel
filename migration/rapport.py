"""
rapport.py : le RAPPORT D'IMPORT.

Chaque ligne de l'Excel reçoit un statut :
  - "créé"          : l'enregistrement a été créé dans Odoo ;
  - "déjà présent"  : il existait déjà dans Odoo (rien n'est dupliqué) ;
  - "doublon"       : la ligne répète une ligne précédente du fichier, elle est ignorée ;
  - "erreur"        : la ligne est rejetée, avec la raison.
En plus, une ligne importée peut porter des "avertissements" (valeur corrigée
ou abandonnée). À la fin, le rapport s'affiche et s'enregistre dans un Excel.
"""

# dataclass : déclarer une petite classe de données en une ligne par champ.
from dataclasses import asdict, dataclass
# datetime : horodater le nom du fichier de rapport.
from datetime import datetime
# Path : chemin du dossier de rapports.
from pathlib import Path

# pandas : mettre le rapport en tableau et l'écrire dans Excel.
import pandas as pd
# get_column_letter : numéro de colonne -> lettre Excel (1 -> "A").
from openpyxl.utils import get_column_letter

# Les statuts possibles, dans l'ordre des colonnes du résumé.
STATUTS = ["créé", "déjà présent", "doublon", "erreur"]
# Les feuilles, dans l'ordre du traitement.
FEUILLES = ["Clients", "Produits", "Factures"]


@dataclass
class Entree:
    """Une ligne du rapport détaillé."""
    feuille: str    # "Clients", "Produits" ou "Factures"
    ligne: str      # numéro(s) de ligne dans l'Excel, pour retrouver la donnée
    cle: str        # code client, référence produit ou numéro de facture
    statut: str     # un des STATUTS, ou "avertissement"
    message: str    # explication lisible


class Rapport:
    """Collecte les résultats de la migration, ligne par ligne."""

    def __init__(self, simulation=False):
        # En simulation, rien n'est écrit dans Odoo : le rapport le rappelle.
        self.simulation = simulation
        # Toutes les entrées, dans l'ordre où elles arrivent.
        self.entrees = []

    def ajouter(self, feuille, ligne, cle, statut, message=""):
        """Ajoute un résultat (statut principal d'une ligne)."""
        self.entrees.append(Entree(feuille, str(ligne), str(cle), statut, message))

    def avertir(self, feuille, ligne, cle, message):
        """Ajoute un avertissement : la ligne est importée, mais une valeur a été corrigée."""
        self.ajouter(feuille, ligne, cle, "avertissement", message)

    def compter(self, feuille, statut):
        """Nombre de lignes d'une feuille ayant ce statut."""
        return sum(1 for e in self.entrees if e.feuille == feuille and e.statut == statut)

    def triees(self):
        """Les entrées triées par feuille puis par numéro de ligne Excel (lecture plus facile)."""
        def ordre(entree):
            # Pour une facture sur plusieurs lignes ("12, 13"), on trie sur la première.
            premiere = entree.ligne.split(",")[0].strip()
            return FEUILLES.index(entree.feuille), int(premiere) if premiere.isdigit() else 0
        # sorted est "stable" : à ligne égale, l'ordre d'arrivée est conservé.
        return sorted(self.entrees, key=ordre)

    def resume(self):
        """Tableau de synthèse : une ligne par feuille, une colonne par statut."""
        lignes = []
        for feuille in FEUILLES:
            # Comptage de chaque statut pour cette feuille.
            compte = {statut: self.compter(feuille, statut) for statut in STATUTS}
            compte["avertissements"] = self.compter(feuille, "avertissement")
            lignes.append({"feuille": feuille, **compte})
        return pd.DataFrame(lignes)

    def afficher(self):
        """Affiche le résumé et la liste des erreurs dans le terminal."""
        titre = "RAPPORT D'IMPORT" + (" (SIMULATION : rien n'a été écrit dans Odoo)" if self.simulation else "")
        print()
        print(titre)
        print("=" * len(titre))
        # to_string(index=False) : le tableau sans la colonne d'index de pandas.
        print(self.resume().to_string(index=False))
        # Détail des lignes rejetées : c'est ce que le client doit corriger.
        erreurs = [e for e in self.triees() if e.statut == "erreur"]
        if erreurs:
            print()
            print(f"Lignes rejetées ({len(erreurs)}) :")
            for e in erreurs:
                print(f"  - {e.feuille} ligne {e.ligne} [{e.cle}] : {e.message}")

    def enregistrer(self, dossier):
        """Écrit le rapport complet dans un fichier Excel horodaté et renvoie son chemin."""
        dossier = Path(dossier)
        # Crée le dossier si besoin.
        dossier.mkdir(parents=True, exist_ok=True)
        # Nom du fichier : rapport_import_AAAAMMJJ-HHMMSS.xlsx (+ "_simulation").
        horodatage = datetime.now().strftime("%Y%m%d-%H%M%S")
        suffixe = "_simulation" if self.simulation else ""
        chemin = dossier / f"rapport_import_{horodatage}{suffixe}.xlsx"
        # Le détail : une ligne par entrée (asdict transforme l'objet en dictionnaire).
        detail = pd.DataFrame([asdict(e) for e in self.triees()], columns=["feuille", "ligne", "cle", "statut", "message"])
        # Deux onglets : la synthèse et le détail.
        ecrire_classeur(chemin, {"Résumé": self.resume(), "Détail": detail})
        return chemin


def ecrire_classeur(chemin, onglets):
    """Écrit des tableaux pandas dans un classeur Excel lisible : {nom d'onglet: tableau}."""
    with pd.ExcelWriter(chemin, engine="openpyxl") as classeur:
        for nom, tableau in onglets.items():
            tableau.to_excel(classeur, sheet_name=nom, index=False)
            # La feuille openpyxl correspondante, pour la mise en forme.
            feuille = classeur.sheets[nom]
            # Largeur de chaque colonne : sa plus longue valeur (bornée à 100 caractères).
            for numero, colonne in enumerate(tableau.columns, start=1):
                largeur = max([len(str(colonne))] + [len(str(valeur)) for valeur in tableau[colonne]])
                feuille.column_dimensions[get_column_letter(numero)].width = min(largeur + 2, 100)
            # Ligne d'en-têtes figée : elle reste visible quand on fait défiler.
            feuille.freeze_panes = "A2"
            # Filtre automatique : trier ou filtrer par statut directement dans Excel.
            feuille.auto_filter.ref = feuille.dimensions
