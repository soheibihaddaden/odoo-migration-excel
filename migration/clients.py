"""
clients.py : reprise de la feuille "Clients" dans les partenaires Odoo (res.partner).

Deux étapes :
  1. preparer_clients : nettoie et contrôle le fichier, SANS Odoo
     (lignes inutilisables, doublons à l'intérieur du fichier) ;
  2. importer_clients : compare avec Odoo et crée seulement ce qui manque.

Règles de dédoublonnage :
  - dans le fichier : même raison sociale (sans tenir compte des accents, de la
    casse ni de la forme juridique) OU même e-mail -> la 2e ligne est un doublon,
    ses factures sont rattachées au premier client ;
  - avec Odoo : même code client (champ "Référence"), sinon même e-mail, sinon
    même raison sociale -> le client est "déjà présent", rien n'est dupliqué.
"""

# Les fonctions de nettoyage de valeurs.
from .nettoyage import cle_doublon, code_postal, email, telephone, texte
# ID_FICTIF : identifiant donné en simulation ; OdooError : erreur renvoyée par Odoo.
from .odoo_client import ID_FICTIF, OdooError

# Nom de la feuille, repris dans le rapport.
FEUILLE = "Clients"

# Conditions de paiement de l'ancien logiciel -> identifiant externe de la condition Odoo.
CONDITIONS = {
    "30 jours": "account.account_payment_term_30days",
    "comptant": "account.account_payment_term_immediate",
    "immediat": "account.account_payment_term_immediate",
}


def preparer_clients(tableau, rapport):
    """Contrôle la feuille Clients. Renvoie (clients valides, alias, codes rejetés).

    alias : code de l'ancien logiciel -> code du client retenu. Un client valide
            pointe vers lui-même, un doublon vers le client qu'il répète
            (C0007 -> C0003). Les factures se servent de cette table.
    """
    # Les clients qui seront envoyés à Odoo.
    valides = []
    # code -> code retenu (voir docstring).
    alias = {}
    # Codes des lignes en erreur : leurs factures seront refusées avec un message clair.
    rejetes = set()
    # Pour repérer les doublons : clé de nom -> code, e-mail -> code.
    par_nom, par_email = {}, {}

    # to_dict("records") : une liste de dictionnaires, un par ligne Excel.
    for ligne in tableau.to_dict("records"):
        # Numéro de ligne dans Excel (ajouté par lecture.py).
        numero = ligne["ligne"]
        # Code en majuscules et sans espaces parasites ("c0001 " -> "C0001").
        code = texte(ligne["code"]).upper()
        nom = texte(ligne["nom"])

        # --- Champs obligatoires -------------------------------------------
        if not code:
            rapport.ajouter(FEUILLE, numero, "?", "erreur", "code client vide")
            continue
        if code in alias or code in rejetes:
            rapport.ajouter(FEUILLE, numero, code, "erreur", "code client utilisé sur une ligne précédente")
            continue
        if not nom:
            rapport.ajouter(FEUILLE, numero, code, "erreur", "raison sociale vide")
            rejetes.add(code)
            continue

        # --- Nettoyage de l'e-mail (avant le contrôle des doublons) ---------
        mail, avert_mail = email(ligne["email"])
        cle = cle_doublon(nom)

        # --- Doublons dans le fichier ---------------------------------------
        # Le client qui a le même nom, ou à défaut le même e-mail.
        premier = par_nom.get(cle) or (par_email.get(mail) if mail else None)
        if premier:
            # On explique pourquoi la ligne est considérée comme un doublon.
            raisons = []
            if par_nom.get(cle) == premier:
                raisons.append("même raison sociale")
            if mail and par_email.get(mail) == premier:
                raisons.append("même e-mail")
            alias[code] = premier
            rapport.ajouter(FEUILLE, numero, code, "doublon",
                            f"doublon de {premier} ({' et '.join(raisons)}) : ses factures iront à {premier}")
            continue

        # --- Nettoyage des autres champs ------------------------------------
        tel, avert_tel = telephone(ligne["telephone"])
        cp, avert_cp = code_postal(ligne["cp"])
        conditions = texte(ligne["conditions"])
        # La clé sans accents ni majuscules permet d'accepter "Comptant", "COMPTANT", "Immédiat"...
        xmlid_conditions = CONDITIONS.get(cle_doublon(conditions)) if conditions else None
        avert_conditions = None
        if conditions and not xmlid_conditions:
            avert_conditions = f"conditions de paiement « {conditions} » inconnues : laissées vides"

        # Avertissements : la ligne est importée, mais une valeur a été corrigée ou abandonnée.
        for avertissement in (avert_mail, avert_tel, avert_cp, avert_conditions):
            if avertissement:
                rapport.avertir(FEUILLE, numero, code, avertissement)

        # Le client est retenu.
        valides.append({
            "ligne": numero,
            "code": code,
            "nom": nom,
            "cle": cle,
            "adresse": texte(ligne["adresse"]),
            "cp": cp,
            "ville": texte(ligne["ville"]),
            "pays": texte(ligne["pays"]),
            "email": mail,
            "telephone": tel,
            "conditions": xmlid_conditions,
        })
        # Il pointe vers lui-même, et on mémorise son nom et son e-mail pour les lignes suivantes.
        alias[code] = code
        par_nom[cle] = code
        if mail:
            par_email[mail] = code

    return valides, alias, rejetes


def importer_clients(odoo, valides, rapport, simulation=False):
    """Crée dans Odoo les clients qui n'y sont pas encore. Renvoie {code: id du partenaire}."""
    # Partenaires existants "de premier niveau" (on exclut les contacts rattachés à une société).
    existants = odoo.search_read("res.partner", [("parent_id", "=", False)], ["name", "ref", "email"])
    # Trois index pour retrouver un client : par code, par e-mail, par nom normalisé.
    par_ref = {p["ref"].upper(): p for p in existants if p["ref"]}
    par_email = {p["email"].lower(): p for p in existants if p["email"]}
    par_nom = {cle_doublon(p["name"]): p for p in existants}
    # Les pays, indexés par nom normalisé ("France" -> 75). Lus une seule fois.
    pays = {cle_doublon(p["name"]): p["id"] for p in odoo.search_read("res.country", [], ["name"])}
    # Cache des conditions de paiement (identifiant externe -> id).
    conditions = {}
    # Résultat : code de l'ancien logiciel -> id du partenaire Odoo.
    ids = {}

    for client in valides:
        code, numero = client["code"], client["ligne"]
        try:
            # --- Le client existe-t-il déjà dans Odoo ? ---------------------
            if code in par_ref:
                partenaire, critere = par_ref[code], "même code client"
            elif client["email"] and client["email"] in par_email:
                partenaire, critere = par_email[client["email"]], "même e-mail"
            elif client["cle"] in par_nom:
                partenaire, critere = par_nom[client["cle"]], "même raison sociale"
            else:
                partenaire, critere = None, None

            if partenaire:
                ids[code] = partenaire["id"]
                message = f"existe déjà dans Odoo ({critere}) : « {partenaire['name']} »"
                # On garde la trace du code de l'ancien logiciel dans la fiche (champ "Référence").
                if not partenaire["ref"]:
                    if not simulation:
                        odoo.write("res.partner", [partenaire["id"]], {"ref": code})
                    message += f", code {code} reporté dans sa référence"
                rapport.ajouter(FEUILLE, numero, code, "déjà présent", message)
                continue

            # --- Nouveau client : on prépare la fiche -------------------------
            valeurs = {
                "name": client["nom"],
                # Le code de l'ancien logiciel, pour retrouver le client lors d'un nouveau passage.
                "ref": code,
                # Une raison sociale = une société (et non une personne).
                "is_company": True,
                # customer_rank > 0 : le partenaire apparaît dans la liste des clients.
                "customer_rank": 1,
                # Odoo attend False (et non "") pour un champ vide.
                "street": client["adresse"] or False,
                "zip": client["cp"] or False,
                "city": client["ville"] or False,
                "email": client["email"] or False,
                "phone": client["telephone"] or False,
            }
            # Pays : on cherche son id par le nom.
            if client["pays"]:
                pays_id = pays.get(cle_doublon(client["pays"]))
                if pays_id:
                    valeurs["country_id"] = pays_id
                else:
                    rapport.avertir(FEUILLE, numero, code, f"pays « {client['pays']} » inconnu dans Odoo : laissé vide")
            # Conditions de paiement : l'identifiant externe est traduit en id (une seule fois par condition).
            if client["conditions"]:
                if client["conditions"] not in conditions:
                    conditions[client["conditions"]] = odoo.ref(client["conditions"])
                valeurs["property_payment_term_id"] = conditions[client["conditions"]]

            # --- Création (sauf en simulation) -------------------------------
            if simulation:
                ids[code] = ID_FICTIF
                rapport.ajouter(FEUILLE, numero, code, "créé", "simulation : serait créé")
            else:
                ids[code] = odoo.create("res.partner", valeurs)
                rapport.ajouter(FEUILLE, numero, code, "créé", f"partenaire n° {ids[code]}")
        except OdooError as erreur:
            # Une erreur Odoo sur un client n'arrête pas la migration des autres.
            rapport.ajouter(FEUILLE, numero, code, "erreur", str(erreur))

    return ids
