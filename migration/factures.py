"""
factures.py : reprise de la feuille "Factures" en factures clients Odoo (account.move).

L'ancien logiciel exporte UNE LIGNE PAR ARTICLE facturé : une facture de trois
articles occupe trois lignes portant le même numéro. On regroupe donc les
lignes par numéro avant de créer une facture Odoo par groupe.

Règles :
  - une facture est reprise entière ou pas du tout : une seule ligne fausse
    (produit inconnu, taux de TVA inexistant...) fait refuser toute la facture ;
  - l'ancien numéro est conservé dans le champ "Référence" (ref) de la facture
    Odoo : c'est lui qui évite de la créer deux fois lors d'un nouveau passage ;
  - la facture est validée (comptabilisée) à sa date d'origine ;
  - une facture "Payée" reçoit un paiement à la même date.
"""

# Fonctions de nettoyage.
from .nettoyage import cle_doublon, date_facture, euros, montant, nombre_fr, texte
# OdooError : erreur renvoyée par Odoo.
from .odoo_client import OdooError

FEUILLE = "Factures"

# Statut de l'ancien logiciel (clé normalisée) -> facture payée ?
STATUTS = {"payee": True, "a payer": False}


def preparer_factures(tableau, rapport):
    """Regroupe les lignes par facture et contrôle ce qui peut l'être sans Odoo."""
    # Numéro de facture -> liste de ses lignes (l'ordre du fichier est conservé).
    groupes = {}
    for ligne in tableau.to_dict("records"):
        numero = texte(ligne["numero"]).upper()
        if not numero:
            rapport.ajouter(FEUILLE, ligne["ligne"], "?", "erreur", "numéro de facture vide")
            continue
        # setdefault crée la liste au premier passage, puis la réutilise.
        groupes.setdefault(numero, []).append(ligne)

    factures = []
    for numero, lignes in groupes.items():
        # Les numéros de lignes Excel de la facture, pour le rapport ("12, 13, 14").
        numeros = ", ".join(str(l["ligne"]) for l in lignes)
        try:
            # --- En-tête : identique sur toutes les lignes ----------------------
            # Un set (ensemble) élimine les répétitions : plus d'une valeur = incohérence.
            if len({texte(l["code_client"]).upper() for l in lignes}) > 1:
                raise ValueError("code client différent selon les lignes")
            if len({texte(l["statut"]).lower() for l in lignes}) > 1:
                raise ValueError("statut différent selon les lignes")
            # Chaque date est lue (ValueError si impossible), puis comparée.
            dates = {date_facture(l["date"]) for l in lignes}
            if len(dates) > 1:
                raise ValueError("date différente selon les lignes")
            statut = texte(lignes[0]["statut"])
            if cle_doublon(statut) not in STATUTS:
                raise ValueError(f"statut « {statut} » inconnu (attendu : Payée ou À payer)")

            # --- Lignes d'articles ---------------------------------------------
            articles = []
            for l in lignes:
                reference = texte(l["reference"]).upper()
                if not reference:
                    raise ValueError(f"ligne {l['ligne']} : référence produit vide")
                quantite = montant(l["quantite"], "quantité")
                if quantite <= 0:
                    raise ValueError(f"ligne {l['ligne']} : quantité {nombre_fr(quantite)} (doit être positive)")
                prix = montant(l["prix_unitaire"], "prix unitaire")
                if prix < 0:
                    raise ValueError(f"ligne {l['ligne']} : prix unitaire négatif")
                articles.append({
                    "ligne": l["ligne"],
                    "reference": reference,
                    "quantite": quantite,
                    "prix": prix,
                    "taux": montant(l["taux_tva"], "taux de TVA"),
                })
        except ValueError as erreur:
            rapport.ajouter(FEUILLE, numeros, numero, "erreur", f"{erreur} : facture non reprise")
            continue

        factures.append({
            "numero": numero,
            "lignes": numeros,
            # dates ne contient qu'un élément : next(iter(...)) le récupère.
            "date": next(iter(dates)),
            "code_client": texte(lignes[0]["code_client"]).upper(),
            "payee": STATUTS[cle_doublon(statut)],
            "articles": articles,
        })
    return factures


def creer_et_valider(odoo, valeurs):
    """Crée la facture en brouillon puis la valide. Renvoie son id.

    Chaque appel JSON-2 est une transaction séparée : si la validation échoue,
    le brouillon déjà créé est supprimé pour ne rien laisser à moitié fait.
    """
    facture_id = odoo.create("account.move", valeurs, context={"default_move_type": "out_invoice"})
    try:
        # action_post = bouton "Confirmer" : la facture reçoit son numéro définitif et ses écritures.
        odoo.call("account.move", "action_post", ids=[facture_id])
    except OdooError:
        odoo.call("account.move", "unlink", ids=[facture_id])
        # raise sans argument : on relance la même erreur, pour le rapport.
        raise
    return facture_id


def payer(odoo, facture_id, jour):
    """Enregistre le paiement complet d'une facture, à la date donnée.

    C'est l'assistant du bouton "Payer" : on le crée avec la facture dans le
    contexte (active_ids), puis on clique sur "Créer un paiement".
    """
    contexte = {"active_model": "account.move", "active_ids": [facture_id]}
    assistant = odoo.create("account.payment.register", {"payment_date": jour.isoformat()}, context=contexte)
    odoo.call("account.payment.register", "action_create_payments", ids=[assistant], context=contexte)


def importer_factures(odoo, factures, partenaires, clients_rejetes, articles, taxes, rapport, simulation=False):
    """Crée et valide les factures, puis enregistre les paiements.

    partenaires     : {code client de l'ancien logiciel: id du partenaire Odoo} (doublons compris) ;
    clients_rejetes : codes des clients refusés dans la feuille Clients ;
    articles        : {référence: {"id": variante, "service": bool}} (produits.py) ;
    taxes           : objet Taxes (taxes.py).
    """
    # Factures déjà reprises lors d'un passage précédent (leur ancien numéro est dans "ref").
    numeros = [f["numero"] for f in factures]
    deja = {m["ref"]: m for m in odoo.search_read(
        "account.move", [("move_type", "=", "out_invoice"), ("ref", "in", numeros)], ["name", "ref", "state"])}

    # Ordre chronologique : Odoo numérote les factures dans l'ordre de leurs dates.
    for facture in sorted(factures, key=lambda f: (f["date"], f["numero"])):
        numero, lignes = facture["numero"], facture["lignes"]

        # --- Déjà reprise : on ne la recrée pas ------------------------------
        if numero in deja:
            rapport.ajouter(FEUILLE, lignes, numero, "déjà présent", f"déjà reprise dans Odoo : {deja[numero]['name']}")
            continue

        # --- Résolution du client, des articles et des taxes -----------------
        try:
            code = facture["code_client"]
            if code in clients_rejetes:
                raise ValueError(f"client {code} rejeté dans la feuille Clients")
            if code not in partenaires:
                raise ValueError(f"client {code} absent de la feuille Clients")
            lignes_odoo = []
            for article in facture["articles"]:
                produit = articles.get(article["reference"])
                if produit is None:
                    raise ValueError(f"ligne {article['ligne']} : produit {article['reference']} inconnu "
                                     "(ni dans la feuille Produits ni dans Odoo)")
                try:
                    taxe = taxes.trouver(article["taux"], produit["service"])
                except ValueError as erreur:
                    raise ValueError(f"ligne {article['ligne']} : {erreur}") from None
                # (0, 0, {valeurs}) : "crée cette ligne avec la facture".
                lignes_odoo.append((0, 0, {
                    "product_id": produit["id"],
                    "quantity": article["quantite"],
                    "price_unit": article["prix"],
                    "tax_ids": [(6, 0, [taxe])],
                }))
        except ValueError as erreur:
            rapport.ajouter(FEUILLE, lignes, numero, "erreur", f"{erreur} : facture non reprise")
            continue

        # Total HT, pour le rapport.
        total_ht = sum(a["quantite"] * a["prix"] for a in facture["articles"])
        etat = "payée" if facture["payee"] else "à payer"

        if simulation:
            rapport.ajouter(FEUILLE, lignes, numero, "créé",
                            f"simulation : serait créée ({euros(total_ht)} HT, {etat})")
            continue

        # --- Création, validation, paiement ----------------------------------
        valeurs = {
            "move_type": "out_invoice",
            "partner_id": partenaires[code],
            # Les dates voyagent en texte ISO dans le JSON : "2025-03-14".
            "invoice_date": facture["date"].isoformat(),
            "ref": numero,
            "invoice_line_ids": lignes_odoo,
        }
        try:
            facture_id = creer_et_valider(odoo, valeurs)
        except OdooError as erreur:
            rapport.ajouter(FEUILLE, lignes, numero, "erreur", str(erreur))
            continue

        if facture["payee"]:
            try:
                payer(odoo, facture_id, facture["date"])
            except OdooError as erreur:
                # La facture est bien créée : on avertit seulement que le paiement manque.
                rapport.avertir(FEUILLE, lignes, numero, f"facture créée mais paiement non enregistré : {erreur}")
                etat = "à payer"

        # Relecture : numéro Odoo et total TTC calculé par Odoo.
        cree = odoo.read("account.move", [facture_id], ["name", "amount_total"])[0]
        rapport.ajouter(FEUILLE, lignes, numero, "créé",
                        f"{cree['name']} : {euros(cree['amount_total'])} TTC, {etat}")
