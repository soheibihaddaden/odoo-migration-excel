"""
conftest.py : fixtures partagées par les tests (pytest le charge automatiquement).
"""

import pytest
import requests

from migration.odoo_client import OdooClient, OdooError


@pytest.fixture(scope="session")
def odoo():
    """Client JSON-2 vers le serveur Odoo, ou test ignoré si le serveur est injoignable."""
    try:
        client = OdooClient.depuis_env()
        # Petit appel de vérification : la clé API est-elle acceptée ?
        client.call("res.users", "context_get")
    except (OdooError, requests.RequestException) as erreur:
        pytest.skip(f"Odoo indisponible : {erreur}")
    return client
