"""
lecture.py : lit le classeur Excel de l'ancien logiciel avec pandas.

Les colonnes de l'ancien logiciel ont des libellés français ("Code client",
"N° facture"...). On les renomme en noms courts utilisés dans le code, et on
vérifie qu'aucune colonne attendue ne manque AVANT de commencer la migration.
"""

# pandas : lecture d'Excel en tableaux (DataFrame).
import pandas as pd

# Pour chaque feuille : libellé dans l'Excel -> nom utilisé dans le code.
COLONNES = {
    "Clients": {
        "Code client": "code",
        "Raison sociale": "nom",
        "Adresse": "adresse",
        "CP": "cp",
        "Ville": "ville",
        "Pays": "pays",
        "Email": "email",
        "Téléphone": "telephone",
        "Conditions de paiement": "conditions",
    },
    "Produits": {
        "Référence": "reference",
        "Désignation": "nom",
        "Famille": "famille",
        "Prix vente HT": "prix_vente",
        "Prix achat HT": "prix_achat",
        "Taux TVA": "taux_tva",
        "Stocké": "stocke",
    },
    "Factures": {
        "N° facture": "numero",
        "Date facture": "date",
        "Code client": "code_client",
        "Référence produit": "reference",
        "Quantité": "quantite",
        "Prix unitaire HT": "prix_unitaire",
        "Taux TVA": "taux_tva",
        "Statut": "statut",
    },
}


class FichierInvalide(Exception):
    """Le classeur ne peut pas être migré (feuille ou colonne manquante)."""


def lire_classeur(chemin):
    """Lit les trois feuilles et renvoie {nom de feuille: DataFrame aux colonnes renommées}.

    Chaque DataFrame reçoit une colonne "ligne" : le numéro de ligne dans Excel
    (ligne 1 = en-têtes, donc la 1re donnée est en ligne 2), pour le rapport.
    """
    try:
        # sheet_name=None : lit TOUTES les feuilles d'un coup (dictionnaire).
        # dtype=object : pandas ne convertit rien (un code "C0001" reste du texte,
        # un code postal 01000 n'est pas transformé, une date reste une date).
        # keep_default_na=False + na_values=[""] : par défaut pandas considère "N/A", "NA",
        # "null"... comme des cases vides. Ici seule une case réellement vide est vide :
        # un prix "N/A" doit être signalé comme illisible, pas disparaître en silence.
        feuilles = pd.read_excel(chemin, sheet_name=None, dtype=object, engine="openpyxl",
                                 keep_default_na=False, na_values=[""])
    except FileNotFoundError:
        raise FichierInvalide(f"fichier introuvable : {chemin}") from None

    resultat = {}
    for feuille, correspondance in COLONNES.items():
        # La feuille doit exister.
        if feuille not in feuilles:
            raise FichierInvalide(f"feuille « {feuille} » absente du classeur")
        tableau = feuilles[feuille]
        # Toutes les colonnes attendues doivent être présentes.
        manquantes = [col for col in correspondance if col not in tableau.columns]
        if manquantes:
            raise FichierInvalide(f"feuille « {feuille} » : colonnes manquantes {manquantes}")
        # On ne garde que les colonnes connues, renommées.
        tableau = tableau[list(correspondance)].rename(columns=correspondance)
        # Les cases vides (NaN) deviennent None : plus simple à tester ensuite.
        tableau = tableau.astype(object).where(tableau.notna(), None)
        # Numéro de ligne Excel : index pandas (0, 1, 2...) + 2.
        tableau["ligne"] = tableau.index + 2
        resultat[feuille] = tableau
    return resultat
