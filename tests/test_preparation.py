"""
Tests de la préparation du fichier d'exemple : contrôles faits SANS Odoo.

Le fichier donnees/ancien_logiciel.xlsx contient des défauts volontaires
(voir scripts/generer_exemple.py) : on vérifie que chacun est détecté.
"""

# Path : chemin du fichier d'exemple.
from pathlib import Path

import pandas as pd
import pytest

from migration.execution import preparer
from migration.lecture import FichierInvalide, lire_classeur
from migration.rapport import Rapport

EXEMPLE = Path(__file__).resolve().parent.parent / "donnees" / "ancien_logiciel.xlsx"


@pytest.fixture(scope="module")
def resultat():
    """Prépare le fichier une seule fois pour tous les tests du module."""
    rapport = Rapport()
    donnees = preparer(EXEMPLE, rapport)
    return donnees, rapport


def messages(rapport, feuille, statut):
    """{clé: message} des entrées d'une feuille ayant un statut donné."""
    return {e.cle: e.message for e in rapport.entrees if e.feuille == feuille and e.statut == statut}


def test_clients(resultat):
    donnees, rapport = resultat
    assert len(donnees["clients"]) == 17
    # Les doublons pointent vers le premier client.
    assert donnees["alias"]["C0007"] == "C0003"
    assert donnees["alias"]["C0015"] == "C0005"
    assert donnees["clients_rejetes"] == {"C0008"}
    assert set(messages(rapport, "Clients", "doublon")) == {"C0007", "C0015"}


def test_clients_valeurs_nettoyees(resultat):
    donnees, _ = resultat
    clients = {c["code"]: c for c in donnees["clients"]}
    assert clients["C0004"]["nom"] == "Garage des Alpes"
    assert clients["C0005"]["email"] == "reservation@hotel-bellecour.example"
    assert clients["C0009"]["email"] == ""                 # e-mail invalide abandonné
    assert clients["C0010"]["cp"] == "01000"
    assert clients["C0011"]["telephone"] == "+33 4 78 00 00 11"
    assert clients["C0003"]["conditions"] == "account.account_payment_term_immediate"


def test_produits(resultat):
    donnees, rapport = resultat
    produits = {p["reference"]: p for p in donnees["produits"]}
    assert len(produits) == 13
    assert produits["PORT-102"]["prix_vente"] == 1299.0      # "1 299,00"
    assert produits["SERV-101"]["service"] is True
    assert produits["LOG-001"]["categorie"] == "Logiciels"
    erreurs = messages(rapport, "Produits", "erreur")
    assert "illisible" in erreurs["PER-101"]
    assert "négatif" in erreurs["PER-102"]
    assert "?" in erreurs                                     # référence vide
    assert set(messages(rapport, "Produits", "doublon")) == {"CAB-001"}


def test_factures(resultat):
    donnees, rapport = resultat
    factures = {f["numero"]: f for f in donnees["factures"]}
    # 36 numéros dans le fichier, 2 refusés dès la préparation.
    assert len(factures) == 34
    erreurs = messages(rapport, "Factures", "erreur")
    assert "quantité 0" in erreurs["FA-2025-0034"]
    assert "date invalide" in erreurs["FA-2025-0035"]
    # Les lignes d'une même facture sont regroupées.
    assert len(factures["FA-2025-0032"]["articles"]) == 2
    # Les dates texte "JJ/MM/AAAA" et les vraies dates Excel sont lues pareil.
    assert all(hasattr(f["date"], "year") for f in factures.values())


def test_feuille_manquante(tmp_path):
    """Un classeur sans feuille Factures est refusé avant tout import."""
    # tmp_path : dossier temporaire fourni par pytest, effacé après le test.
    fichier = tmp_path / "incomplet.xlsx"
    with pd.ExcelWriter(fichier) as classeur:
        pd.read_excel(EXEMPLE, sheet_name="Clients").to_excel(classeur, sheet_name="Clients", index=False)
        pd.read_excel(EXEMPLE, sheet_name="Produits").to_excel(classeur, sheet_name="Produits", index=False)
    with pytest.raises(FichierInvalide, match="Factures"):
        lire_classeur(fichier)
