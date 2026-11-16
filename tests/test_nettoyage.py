"""
Tests unitaires des fonctions de nettoyage : aucun serveur Odoo n'est nécessaire.

@pytest.mark.parametrize exécute le même test avec plusieurs jeux de données :
chaque tuple (entrée, attendu) donne un test séparé dans le rapport de pytest.
"""

# date, datetime : valeurs de test pour les dates de facture.
from datetime import date, datetime

# pytest : le framework de tests.
import pytest

from migration.nettoyage import (cle_doublon, code_postal, date_facture, email, euros, montant,
                                 nombre_fr, oui_non, telephone, texte, vide)


@pytest.mark.parametrize("valeur, attendu", [
    (None, True),
    (float("nan"), True),
    ("   ", True),
    ("", True),
    ("x", False),
    (0, False),
])
def test_vide(valeur, attendu):
    assert vide(valeur) is attendu


@pytest.mark.parametrize("valeur, attendu", [
    ("  Garage   des Alpes ", "Garage des Alpes"),
    (None, ""),
    (1000.0, "1000"),     # un code devenu décimal dans Excel
    (42, "42"),
])
def test_texte(valeur, attendu):
    assert texte(valeur) == attendu


@pytest.mark.parametrize("a, b", [
    ("Boulangerie Au Bon Pain", "boulangerie au bon pain"),
    ("Hôtel Bellecour", "Hotel Bellecour SARL"),
    ("Cabinet Durand & Associés", "CABINET DURAND ASSOCIES"),
])
def test_cle_doublon_rapproche_les_variantes(a, b):
    assert cle_doublon(a) == cle_doublon(b)


def test_cle_doublon_distingue_deux_entreprises():
    assert cle_doublon("Garage des Alpes") != cle_doublon("Garage des Vosges")


@pytest.mark.parametrize("valeur, attendu, avertit", [
    (" RESERVATION@HOTEL-BELLECOUR.EXAMPLE ", "reservation@hotel-bellecour.example", False),
    ("accueil@@mairie-st-exemple", "", True),
    ("pas-un-email", "", True),
    ("", "", False),
])
def test_email(valeur, attendu, avertit):
    propre, avertissement = email(valeur)
    assert propre == attendu
    assert (avertissement is not None) is avertit


@pytest.mark.parametrize("valeur, attendu", [
    ("04 78 00 00 12", "+33 4 78 00 00 12"),
    ("0478000012", "+33 4 78 00 00 12"),
    ("04.78.00.00.12", "+33 4 78 00 00 12"),
    ("+33 (0)4 78 00 00 12", "+33 4 78 00 00 12"),
    ("+33 4 78 00 00 12", "+33 4 78 00 00 12"),
    ("0033 4 78 00 00 12", "+33 4 78 00 00 12"),
    ("", ""),
])
def test_telephone(valeur, attendu):
    assert telephone(valeur)[0] == attendu


def test_telephone_inconnu_garde_la_valeur_et_avertit():
    propre, avertissement = telephone("poste 214")
    assert propre == "poste 214"
    assert avertissement


@pytest.mark.parametrize("valeur, attendu, avertit", [
    (1000, "01000", True),       # zéro perdu par Excel
    ("1700", "01700", True),
    ("69002", "69002", False),
    ("", "", False),
])
def test_code_postal(valeur, attendu, avertit):
    propre, avertissement = code_postal(valeur)
    assert propre == attendu
    assert (avertissement is not None) is avertit


@pytest.mark.parametrize("valeur, attendu", [
    (1190, 1190.0),
    ("259,90", 259.9),
    ("1 299,00", 1299.0),
    ("1\u00a0299,00", 1299.0),   # espace insécable des exports Excel
    ("-5", -5.0),
])
def test_montant(valeur, attendu):
    assert montant(valeur) == attendu


@pytest.mark.parametrize("valeur", ["N/A", "", None, "12 euros"])
def test_montant_illisible(valeur):
    # pytest.raises vérifie qu'une exception est levée, et match vérifie son message.
    with pytest.raises(ValueError, match="prix"):
        montant(valeur, "prix")


@pytest.mark.parametrize("valeur, attendu", [
    (datetime(2025, 3, 14, 0, 0), date(2025, 3, 14)),
    (date(2025, 3, 14), date(2025, 3, 14)),
    ("14/03/2025", date(2025, 3, 14)),
    ("2025-03-14", date(2025, 3, 14)),
])
def test_date_facture(valeur, attendu):
    assert date_facture(valeur) == attendu


@pytest.mark.parametrize("valeur", ["31/02/2025", "", "hier", None])
def test_date_facture_invalide(valeur):
    with pytest.raises(ValueError, match="date invalide"):
        date_facture(valeur)


@pytest.mark.parametrize("valeur, attendu", [("Oui", True), ("non", False), ("X", True), (None, False)])
def test_oui_non(valeur, attendu):
    assert oui_non(valeur) is attendu


def test_oui_non_ambigu():
    with pytest.raises(ValueError):
        oui_non("peut-être")


def test_formats_francais():
    assert nombre_fr(5.5) == "5,5"
    assert nombre_fr(20.0) == "20"
    assert euros(3018.5) == "3 018,50 €"
