"""
odoo_client.py : un petit client pour l'API JSON-2 d'Odoo 19.

Depuis Odoo 19, l'API externe recommandée est JSON-2 (les anciennes API XML-RPC
et JSON-RPC sont dépréciées). Le principe est simple :
    POST {url}/json/2/{modèle}/{méthode}
    en-têtes : Authorization: bearer <clé API>   et   X-Odoo-Database: <base>
    corps JSON : les arguments NOMMÉS de la méthode Python appelée
                 (+ "ids" pour une méthode d'enregistrement, + "context").
Chaque appel est une transaction : s'il échoue, rien n'est enregistré.
"""

# os : lire les variables d'environnement.
import os
# Path : manipuler des chemins de fichiers (trouver le .env du projet).
from pathlib import Path

# requests : la bibliothèque HTTP la plus utilisée en Python.
import requests
# load_dotenv : charge le fichier .env dans les variables d'environnement.
from dotenv import load_dotenv

# Le dossier racine du projet = le parent du dossier "migration".
RACINE = Path(__file__).resolve().parent.parent

# En mode simulation, rien n'est créé : un enregistrement "qui serait créé" reçoit
# cet identifiant fictif (les vrais identifiants Odoo commencent à 1).
ID_FICTIF = 0


class OdooError(Exception):
    """Erreur renvoyée par Odoo (droit refusé, champ inconnu, règle métier...)."""


class OdooClient:
    """Envoie des appels JSON-2 à une base Odoo."""

    def __init__(self, url, db, api_key, lang="fr_FR"):
        # On retire un éventuel "/" final de l'URL pour construire les chemins proprement.
        self.url = url.rstrip("/")
        # Nom de la base Odoo.
        self.db = db
        # Langue des libellés renvoyés (noms de pays, d'états...).
        self.lang = lang
        # Une Session réutilise la connexion HTTP entre les appels (plus rapide).
        self.session = requests.Session()
        # En-têtes envoyés avec CHAQUE requête.
        self.session.headers.update({
            # Authentification par clé API (pas de mot de passe dans les scripts).
            "Authorization": f"bearer {api_key}",
            # La base à utiliser (un serveur Odoo peut en héberger plusieurs).
            "X-Odoo-Database": db,
            # On envoie du JSON encodé en UTF-8 (accents).
            "Content-Type": "application/json; charset=utf-8",
            # On s'identifie poliment auprès du serveur.
            "User-Agent": "migration-excel/1.0",
        })

    @classmethod
    def depuis_env(cls):
        """Crée un client à partir du fichier .env (ODOO_URL, ODOO_DB, ODOO_API_KEY)."""
        # Charge .env sans écraser des variables déjà définies dans le terminal.
        load_dotenv(RACINE / ".env")
        # Lecture des trois paramètres, avec des valeurs par défaut pour l'URL et la base.
        url = os.environ.get("ODOO_URL", "http://localhost:8069")
        db = os.environ.get("ODOO_DB", "infomat")
        api_key = os.environ.get("ODOO_API_KEY", "")
        # Sans clé, aucun appel ne passera : on le dit clairement.
        if not api_key:
            raise OdooError("ODOO_API_KEY est vide : renseignez le fichier .env (voir le README)")
        # On renvoie un client prêt à l'emploi.
        return cls(url, db, api_key)

    def call(self, model, method, ids=None, context=None, **kwargs):
        """Appelle model.method(**kwargs) sur le serveur et renvoie le résultat.

        ids     : liste d'identifiants pour une méthode d'enregistrement
                  (ex. action_confirm sur une commande), None sinon.
        context : dictionnaire de contexte Odoo (langue, active_ids pour les assistants...).
        kwargs  : les arguments nommés de la méthode (ex. domain=..., fields=...).
        """
        # Le contexte par défaut contient au moins la langue.
        ctx = {"lang": self.lang, **(context or {})}
        # Corps de la requête : arguments nommés + contexte.
        corps = {**kwargs, "context": ctx}
        # On n'ajoute "ids" que pour les méthodes d'enregistrement.
        if ids is not None:
            corps["ids"] = list(ids)
        # Envoi de la requête POST (timeout pour ne jamais rester bloqué).
        reponse = self.session.post(f"{self.url}/json/2/{model}/{method}", json=corps, timeout=120)
        # Code 200 : succès, le corps est directement le résultat de la méthode.
        if reponse.status_code == 200:
            return reponse.json()
        # Sinon Odoo renvoie un JSON décrivant l'erreur ; on en extrait le message.
        try:
            message = reponse.json().get("message", reponse.text)
        except ValueError:
            message = reponse.text
        # On lève une exception lisible : "modèle.méthode -> HTTP 403 : message".
        raise OdooError(f"{model}.{method} -> HTTP {reponse.status_code} : {message}")

    # --- Raccourcis pour les méthodes les plus courantes ------------------------

    def search_read(self, model, domain, fields, **kwargs):
        """Cherche des enregistrements et lit leurs champs (équivalent d'un SELECT)."""
        return self.call(model, "search_read", domain=domain, fields=fields, **kwargs)

    def create(self, model, vals, context=None):
        """Crée UN enregistrement et renvoie son identifiant."""
        # create attend une LISTE de dictionnaires et renvoie une liste d'ids.
        return self.call(model, "create", vals_list=[vals], context=context)[0]

    def read(self, model, ids, fields):
        """Lit des champs sur des enregistrements connus."""
        return self.call(model, "read", ids=ids, fields=fields)

    def write(self, model, ids, vals):
        """Modifie des enregistrements (équivalent d'un UPDATE)."""
        return self.call(model, "write", ids=ids, vals=vals)

    def ref(self, xmlid):
        """Renvoie l'id d'un enregistrement à partir de son identifiant externe 'module.nom'."""
        # Un identifiant externe est stocké dans la table ir.model.data.
        module, nom = xmlid.split(".", 1)
        trouve = self.search_read("ir.model.data", [("module", "=", module), ("name", "=", nom)], ["res_id"], limit=1)
        # S'il n'existe pas, on préfère une erreur claire à un None silencieux.
        if not trouve:
            raise OdooError(f"identifiant externe introuvable : {xmlid}")
        return trouve[0]["res_id"]
