"""
taxes.py : retrouve la taxe de vente Odoo qui correspond à un taux de TVA.

L'ancien logiciel ne connaît qu'un taux ("20"). La localisation française
d'Odoo crée, elle, une taxe par taux ET par nature :
    "20% G" pour les biens    (tax_scope = "consu")
    "20% S" pour les services (tax_scope = "service")
On choisit donc la taxe selon le taux et le type d'article.
"""

# montant : lire le taux ("20", 20, "5,5"), nombre_fr : l'écrire dans les messages.
from .nettoyage import montant, nombre_fr


class Taxes:
    """Les taxes de vente actives d'Odoo, lues une seule fois au démarrage."""

    def __init__(self, odoo):
        # Taxes de vente en pourcentage. Les taxes inactives (10 %, 5,5 %... non utilisées
        # par l'entreprise) ne sont pas renvoyées par Odoo : on ne s'en servira pas.
        taxes = odoo.search_read(
            "account.tax",
            [("type_tax_use", "=", "sale"), ("amount_type", "=", "percent")],
            ["name", "amount", "tax_scope", "price_include"],
        )
        # On écarte les taxes "TTC" (prix taxe incluse) : les prix de l'ancien logiciel sont HT.
        self.taxes = [t for t in taxes if not t["price_include"]]

    def trouver(self, taux, service=False):
        """Renvoie l'id de la taxe à appliquer. Lève ValueError si aucune ou plusieurs conviennent."""
        # Le taux peut arriver en texte ("5,5") : on le convertit.
        valeur = montant(taux, "taux de TVA")
        # Portée recherchée : biens ou services.
        portee = "service" if service else "consu"
        # Toutes les taxes à ce taux (comparaison avec une petite tolérance pour les décimaux).
        candidates = [t for t in self.taxes if abs(t["amount"] - valeur) < 0.001]
        if not candidates:
            raise ValueError(f"aucune taxe de vente à {nombre_fr(valeur)} % active dans Odoo")
        # 1er choix : une taxe de la bonne portée ; 2e choix : une taxe sans portée (valable partout).
        for choix in ([t for t in candidates if t["tax_scope"] == portee],
                      [t for t in candidates if not t["tax_scope"]]):
            # Exactement une : c'est la bonne.
            if len(choix) == 1:
                return choix[0]["id"]
            # Plusieurs (ex. 0 % exonéré, 0 % export, 0 % intracommunautaire) : on ne devine pas.
            if len(choix) > 1:
                noms = ", ".join(t["name"] for t in choix)
                raise ValueError(f"taux de {nombre_fr(valeur)} % ambigu dans Odoo ({noms})")
        # Des taxes existent à ce taux, mais pas pour cette nature d'article.
        nature = "les services" if service else "les biens"
        raise ValueError(f"aucune taxe à {nombre_fr(valeur)} % pour {nature} dans Odoo")
