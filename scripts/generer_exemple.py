"""
generer_exemple.py : fabrique le fichier donnees/ancien_logiciel.xlsx.

Il imite l'export Excel d'un vieux logiciel de gestion commerciale, AVEC les
défauts qu'on rencontre dans une vraie reprise de données :
  - doublons (même client saisi deux fois, même référence produit deux fois) ;
  - champs obligatoires vides, e-mails invalides, espaces en trop ;
  - codes postaux qui ont perdu leur zéro (01000 devenu 1000 dans Excel) ;
  - téléphones dans tous les formats ;
  - dates tantôt en vraies dates Excel, tantôt en texte, parfois impossibles ;
  - factures qui pointent vers un client ou un produit inexistant, taux de TVA inconnu.

Utilisation : python scripts/generer_exemple.py
"""

# datetime : fabriquer des dates de facture.
from datetime import date, timedelta
# Path : chemin du fichier à écrire.
from pathlib import Path
# random : tirer des lignes de facture au hasard (avec une graine fixe = toujours le même fichier).
import random

# pandas : construire les tableaux et les écrire dans Excel.
import pandas as pd

# Le fichier produit, dans le dossier donnees/ du projet.
FICHIER = Path(__file__).resolve().parent.parent / "donnees" / "ancien_logiciel.xlsx"

# --- Feuille "Clients" --------------------------------------------------------
# Colonnes telles que l'ancien logiciel les exporte (libellés français, accents).
CLIENTS = [
    # Code, Raison sociale, Adresse, CP, Ville, Pays, Email, Téléphone, Conditions
    ("C0001", "Cabinet Durand & Associés", "15 rue Garibaldi", "69003", "Lyon", "France", "contact@cabinet-durand.example", "04 00 00 01 01", "30 jours"),
    ("C0002", "Agence Pixel & Code", "80 cours Émile Zola", "69100", "Villeurbanne", "France", "hello@pixel-code.example", "04.00.00.01.02", "30 jours"),
    ("C0003", "Boulangerie Au Bon Pain", "3 place du Marché", "69005", "Lyon", "France", "contact@aubonpain.example", "0478000003", "Comptant"),
    ("C0004", "  Garage   des Alpes ", "  21 route de Grenoble", "38100", "Grenoble", "France", "atelier@garage-alpes.example", "04 76 00 00 04", "30 jours"),
    ("C0005", "Hôtel Bellecour", "1 place Bellecour", "69002", "Lyon", "France", " RESERVATION@HOTEL-BELLECOUR.EXAMPLE ", "+33 4 78 00 00 05", "30 jours"),
    ("C0006", "Clinique du Val d'Azergues", "10 avenue de la Clinique", "69480", "Anse", "France", "direction@clinique-azergues.example", "04 74 00 00 06", "30 jours"),
    # Doublon de C0003 : même nom, casse et accents différents.
    ("C0007", "boulangerie au bon pain", "3, place du Marché", "69005", "LYON", "France", "", "04 78 00 00 03", "Comptant"),
    # Raison sociale vide : ligne inutilisable.
    ("C0008", "", "5 rue Inconnue", "69001", "Lyon", "France", "inconnu@example.com", "", "30 jours"),
    # E-mail invalide (deux @).
    ("C0009", "Mairie de Saint-Exemple", "Place de la Mairie", "69650", "Saint-Exemple", "France", "accueil@@mairie-st-exemple", "04 78 00 00 09", "30 jours"),
    # Code postal 01000 devenu 1000 dans Excel.
    ("C0010", "Imprimerie de l'Ain", "7 rue des Presses", 1000, "Bourg-en-Bresse", "France", "contact@imprimerie-ain.example", "04 74 00 00 10", "30 jours"),
    ("C0011", "Atelier Couture Soie & Fil", "14 montée de la Grande Côte", "69001", "Lyon", "France", "atelier@soie-fil.example", "+33 (0)4 78 00 00 11", "Comptant"),
    ("C0012", "Transports Rhodaniens", "52 avenue de l'Europe", "69140", "Rillieux-la-Pape", "France", "exploitation@transports-rhodaniens.example", "0478000012", "30 jours"),
    ("C0013", "Cabinet Vétérinaire des Monts", "8 chemin des Monts", "69450", "Saint-Cyr-au-Mont-d'Or", "France", "accueil@veto-monts.example", "04 78 00 00 13", "30 jours"),
    ("C0014", "Librairie La Page Blanche", "33 rue Mercière", "69002", "Lyon", "France", "contact@pageblanche.example", "04 78 00 00 14", "Comptant"),
    # Doublon de C0005 : nom différent mais même e-mail.
    ("C0015", "Hotel Bellecour SARL", "1 place Bellecour", "69002", "Lyon", "France", "reservation@hotel-bellecour.example", "04 78 00 00 05", "30 jours"),
    ("C0016", "Collège Les Tilleuls", "2 allée des Tilleuls", "69300", "Caluire-et-Cuire", "France", "intendance@college-tilleuls.example", "04 78 00 00 16", "30 jours"),
    ("C0017", "Pharmacie de la Croix-Rousse", "90 boulevard de la Croix-Rousse", "69004", "Lyon", "France", "officine@pharma-croixrousse.example", "04 78 00 00 17", "Comptant"),
    ("C0018", "Studio Photo Lumière Vive", "6 rue des Remparts d'Ainay", "69002", "Lyon", "France", "studio@lumiere-vive.example", "06 00 00 00 18", "Comptant"),
    ("C0019", "Association Sport Pour Tous", "Gymnase Municipal", "69200", "Vénissieux", "France", "tresorier@sport-pour-tous.example", "", "Comptant"),
    ("C0020", "Menuiserie Bois Durable", "45 zone artisanale", "01700", "Miribel", "France", "contact@bois-durable.example", "04 78 00 00 20", "30 jours"),
]

# --- Feuille "Produits" -------------------------------------------------------
PRODUITS = [
    # Référence, Désignation, Famille, Prix vente HT, Prix achat HT, Taux TVA, Stocké
    # Ces deux références existent déjà dans Odoo (catalogue du projet odoo-pme-fictive).
    ("PORT-001", "PC portable Dell Latitude 5440", "Portables", "1190", "890", "20", "Oui"),
    ("ECR-001", "Ecran Dell 24p", "Écrans", "229", "165", "20", "Oui"),
    # Nouvelles références.
    ("PORT-101", "PC portable Asus ExpertBook B1", "Portables", "749", "560", "20", "Oui"),
    ("PORT-102", "MacBook Air 13 pouces M3", "Portables", "1 299,00", "1 050,00", "20", "Oui"),
    ("ECR-101", "Écran Samsung 27 pouces incurvé", "Écrans", "259,90", "185", "20", "Oui"),
    ("IMP-001", "Imprimante multifonction Epson EcoTank", "Imprimantes", "329", "240", "20", "Oui"),
    ("IMP-002", "Imprimante étiquettes Dymo LabelWriter", "Imprimantes", "149", "98", "20", "Oui"),
    ("CAB-001", "Câble RJ45 Cat6 3 m", "Câblage", "6,50", "1,80", "20", "Oui"),
    ("CAB-002", "Multiprise parafoudre 6 prises", "Câblage", "34,90", "19", "20", "Oui"),
    ("ONDU-001", "Onduleur APC Back-UPS 700 VA", "Énergie", "119", "82", "20", "Oui"),
    ("LOG-001", "Licence antivirus 1 poste 1 an", "Logiciels", "45", "28", "20", "Non"),
    ("SERV-101", "Forfait dépannage sur site (1 h)", "Services", "75", "0", "20", "Non"),
    ("SERV-102", "Contrat de maintenance annuel", "Services", "490", "0", "20", "Non"),
    # Référence en double : la 2e ligne doit être ignorée.
    ("CAB-001", "Cable reseau 3m (ancien libellé)", "Câblage", "5,90", "1,80", "20", "Oui"),
    # Référence vide.
    ("", "Souris sans fil sans référence", "Périphériques", "19", "9", "20", "Oui"),
    # Prix illisible.
    ("PER-101", "Clavier ergonomique", "Périphériques", "N/A", "30", "20", "Oui"),
    # Prix négatif.
    ("PER-102", "Tapis de souris", "Périphériques", "-5", "1", "20", "Oui"),
]


def lignes_factures():
    """Fabrique les lignes de la feuille "Factures" (une ligne par article facturé)."""
    # Graine fixe : le fichier est identique à chaque génération.
    hasard = random.Random(2025)
    # Clients facturables (codes valides, y compris le doublon C0007 et C0015).
    codes = ["C0001", "C0002", "C0003", "C0004", "C0005", "C0006", "C0007", "C0009", "C0010", "C0011",
             "C0012", "C0013", "C0014", "C0015", "C0016", "C0017", "C0018", "C0019", "C0020"]
    # Articles facturables : (référence, prix HT). ACC-002 n'est pas dans la feuille Produits
    # mais existe déjà dans Odoo : le script doit le retrouver.
    articles = [("PORT-001", 1190), ("ECR-001", 229), ("PORT-101", 749), ("ECR-101", 259.9),
                ("IMP-001", 329), ("CAB-001", 6.5), ("CAB-002", 34.9), ("ONDU-001", 119),
                ("LOG-001", 45), ("SERV-101", 75), ("SERV-102", 490), ("ACC-002", 12.9)]
    lignes = []
    # 30 factures valides réparties sur l'année 2025.
    for numero in range(1, 31):
        # Date de facture : du 6 janvier 2025, tous les 11 à 12 jours environ.
        jour = date(2025, 1, 6) + timedelta(days=(numero - 1) * 11 + hasard.randint(0, 3))
        # Les vieux exports mélangent les formats : une facture sur trois en texte JJ/MM/AAAA.
        date_cellule = jour.strftime("%d/%m/%Y") if numero % 3 == 0 else jour
        client = hasard.choice(codes)
        # Les factures récentes (après octobre) ne sont pas encore payées.
        statut = "À payer" if jour >= date(2025, 10, 15) else "Payée"
        # 1 à 4 articles différents par facture.
        for reference, prix in hasard.sample(articles, hasard.randint(1, 4)):
            quantite = hasard.randint(1, 5) if prix < 500 else hasard.randint(1, 2)
            lignes.append((f"FA-2025-{numero:04d}", date_cellule, client, reference, quantite, prix, 20, statut))
    # Factures volontairement fausses :
    lignes += [
        # Client inconnu.
        ("FA-2025-0031", date(2025, 12, 1), "C0099", "IMP-001", 1, 329, 20, "À payer"),
        # Produit inconnu (2e ligne) : TOUTE la facture doit être refusée.
        ("FA-2025-0032", date(2025, 12, 2), "C0004", "CAB-002", 2, 34.9, 20, "À payer"),
        ("FA-2025-0032", date(2025, 12, 2), "C0004", "XXX-999", 1, 10, 20, "À payer"),
        # Taux de TVA qui n'existe pas en France.
        ("FA-2025-0033", date(2025, 12, 3), "C0006", "ONDU-001", 1, 119, 7, "À payer"),
        # Quantité nulle.
        ("FA-2025-0034", date(2025, 12, 4), "C0012", "LOG-001", 0, 45, 20, "À payer"),
        # Date impossible.
        ("FA-2025-0035", "31/02/2025", "C0013", "SERV-101", 1, 75, 20, "À payer"),
        # Client rejeté à l'import (raison sociale vide).
        ("FA-2025-0036", date(2025, 12, 5), "C0008", "CAB-001", 3, 6.5, 20, "À payer"),
    ]
    return lignes


def main():
    """Écrit les trois feuilles dans le fichier Excel."""
    # Chaque tableau pandas reçoit les libellés de colonnes de l'ancien logiciel.
    clients = pd.DataFrame(CLIENTS, columns=["Code client", "Raison sociale", "Adresse", "CP", "Ville", "Pays",
                                             "Email", "Téléphone", "Conditions de paiement"])
    produits = pd.DataFrame(PRODUITS, columns=["Référence", "Désignation", "Famille", "Prix vente HT",
                                               "Prix achat HT", "Taux TVA", "Stocké"])
    factures = pd.DataFrame(lignes_factures(), columns=["N° facture", "Date facture", "Code client",
                                                        "Référence produit", "Quantité", "Prix unitaire HT",
                                                        "Taux TVA", "Statut"])
    # Crée le dossier donnees/ s'il n'existe pas.
    FICHIER.parent.mkdir(exist_ok=True)
    # ExcelWriter écrit plusieurs feuilles dans le même classeur (moteur openpyxl).
    with pd.ExcelWriter(FICHIER, engine="openpyxl") as classeur:
        clients.to_excel(classeur, sheet_name="Clients", index=False)
        produits.to_excel(classeur, sheet_name="Produits", index=False)
        factures.to_excel(classeur, sheet_name="Factures", index=False)
    # Petit résumé.
    print(f"{FICHIER.name} : {len(clients)} clients, {len(produits)} produits, "
          f"{factures['N° facture'].nunique()} factures ({len(factures)} lignes)")


if __name__ == "__main__":
    main()
