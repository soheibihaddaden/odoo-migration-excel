"""
Tests d'intégration contre un vrai serveur Odoo 19 (celui du projet odoo-pme-fictive).

Ils sont ignorés automatiquement si Odoo n'est pas joignable (voir conftest.py).
Attention : ils importent réellement le fichier d'exemple dans la base.
"""

from pathlib import Path

import pytest

from migration.execution import executer, preparer
from migration.lecture import lire_classeur
from migration.rapport import Rapport

EXEMPLE = Path(__file__).resolve().parent.parent / "donnees" / "ancien_logiciel.xlsx"
# Ce qu'on compte avant/après pour prouver qu'une simulation n'écrit rien.
MODELES = ["res.partner", "product.template", "product.category", "account.move", "account.payment"]


def compter(odoo):
    """Nombre d'enregistrements de chaque modèle surveillé."""
    return {modele: odoo.call(modele, "search_count", domain=[]) for modele in MODELES}


def test_simulation_ne_cree_rien(odoo):
    avant = compter(odoo)
    rapport = executer(EXEMPLE, odoo=odoo, simulation=True)
    assert compter(odoo) == avant
    # La simulation a tout de même analysé les trois feuilles.
    assert rapport.compter("Factures", "créé") + rapport.compter("Factures", "déjà présent") == 30


@pytest.fixture(scope="module")
def migration(odoo):
    """Lance la vraie migration une fois (elle peut avoir déjà été faite : c'est sans risque)."""
    return executer(EXEMPLE, odoo=odoo)


def test_tous_les_clients_valides_sont_dans_odoo(odoo, migration):
    donnees = preparer(EXEMPLE, Rapport())
    codes = {c["code"] for c in donnees["clients"]}
    trouves = odoo.search_read("res.partner", [("ref", "in", list(codes))], ["ref"])
    # Chaque code une et une seule fois : pas de doublon créé.
    assert sorted(p["ref"] for p in trouves) == sorted(codes)


def test_chaque_facture_existe_une_seule_fois(odoo, migration):
    factures = odoo.search_read("account.move", [("move_type", "=", "out_invoice"), ("ref", "like", "FA-2025-")],
                                ["ref", "state", "payment_state", "invoice_date"])
    refs = [f["ref"] for f in factures]
    assert len(refs) == len(set(refs)) == 30
    assert all(f["state"] == "posted" for f in factures)
    # Les factures antérieures au 15/10/2025 sont "Payée" dans le fichier.
    payees = [f for f in factures if f["invoice_date"] < "2025-10-15"]
    assert payees and all(f["payment_state"] in ("paid", "in_payment") for f in payees)


def test_doublon_rattache_au_premier_client(odoo, migration):
    # Numéros des factures du code C0007, doublon de C0003 dans le fichier.
    lignes = lire_classeur(EXEMPLE)["Factures"]
    numeros = sorted(set(lignes.loc[lignes["code_client"] == "C0007", "numero"]))
    assert numeros
    factures = odoo.search_read("account.move", [("ref", "in", numeros)], ["partner_id"])
    partenaires = odoo.read("res.partner", list({f["partner_id"][0] for f in factures}), ["ref"])
    # Toutes au nom du client C0003, et aucun partenaire C0007 n'a été créé.
    assert [p["ref"] for p in partenaires] == ["C0003"]
    assert not odoo.search_read("res.partner", [("ref", "=", "C0007")], ["id"])


def test_factures_fausses_signalees(migration):
    erreurs = {e.cle for e in migration.entrees if e.feuille == "Factures" and e.statut == "erreur"}
    assert erreurs == {f"FA-2025-00{n}" for n in range(31, 37)}


def test_deuxieme_passage_ne_cree_rien(odoo, migration):
    avant = compter(odoo)
    rapport = executer(EXEMPLE, odoo=odoo)
    assert compter(odoo) == avant
    assert sum(rapport.compter(feuille, "créé") for feuille in ("Clients", "Produits", "Factures")) == 0
