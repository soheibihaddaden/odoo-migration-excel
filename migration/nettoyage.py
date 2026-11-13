"""
nettoyage.py : les fonctions qui NETTOIENT et VÉRIFIENT une valeur venue d'Excel.

Ce sont des fonctions "pures" : elles ne parlent pas à Odoo, elles prennent une
valeur et renvoient une valeur propre (ou lèvent une erreur). On peut donc les
tester sans serveur (tests/test_nettoyage.py).

Convention : quand une valeur est corrigée ou abandonnée, la fonction renvoie
aussi un "avertissement" (texte), pour que le rapport d'import le signale.
"""

# math : détecter les valeurs NaN (cases vides lues par pandas).
import math
# re : expressions régulières (motifs de texte).
import re
# unicodedata : retirer les accents ("Hôtel" -> "Hotel").
import unicodedata
# date, datetime : manipuler les dates de facture.
from datetime import date, datetime


def vide(valeur):
    """Vrai si la case Excel est vide (None, NaN ou seulement des espaces)."""
    # None : case vide convertie par la lecture.
    if valeur is None:
        return True
    # NaN : "Not a Number", la valeur vide de pandas pour les nombres.
    if isinstance(valeur, float) and math.isnan(valeur):
        return True
    # Texte composé uniquement d'espaces.
    return isinstance(valeur, str) and not valeur.strip()


def texte(valeur):
    """Renvoie un texte propre : sans espaces au début, à la fin, ni en double."""
    # Case vide -> texte vide.
    if vide(valeur):
        return ""
    # Excel transforme parfois un code en nombre décimal (1000 -> 1000.0) : on le remet en entier.
    if isinstance(valeur, float) and valeur.is_integer():
        valeur = int(valeur)
    # split() coupe sur tous les espaces (même multiples), " ".join() recolle avec un seul.
    return " ".join(str(valeur).split())


def cle_doublon(nom):
    """Clé de comparaison pour repérer deux saisies du même nom.

    "Hôtel Bellecour SARL" et "hotel  bellecour" donnent la même clé "hotel bellecour".
    """
    # Décomposition des lettres accentuées (é -> e + accent) puis suppression des accents.
    sans_accents = unicodedata.normalize("NFKD", texte(nom)).encode("ascii", "ignore").decode()
    # Minuscules, et tout ce qui n'est ni lettre ni chiffre devient un espace ("&", ",", "-").
    mots = re.sub(r"[^a-z0-9]+", " ", sans_accents.lower()).split()
    # On retire les formes juridiques, qui ne distinguent pas deux entreprises.
    formes = {"sarl", "sas", "sasu", "sa", "eurl", "sci", "snc"}
    return " ".join(m for m in mots if m not in formes)


# Motif simple d'adresse e-mail : "quelque chose @ quelque chose . quelque chose", sans espace ni 2e @.
MOTIF_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def email(valeur):
    """Renvoie (email propre, avertissement). Un e-mail invalide est abandonné."""
    # Minuscules et sans espaces autour.
    propre = texte(valeur).lower()
    # Vide : rien à signaler.
    if not propre:
        return "", None
    # Valide : on le garde.
    if MOTIF_EMAIL.match(propre):
        return propre, None
    # Invalide : on ne l'importe pas, mais on le signale.
    return "", f"e-mail invalide « {propre} » non importé"


def telephone(valeur):
    """Renvoie (téléphone au format international, avertissement).

    "04 78 00 00 12", "0478000012", "+33 (0)4 78 00 00 12" -> "+33 4 78 00 00 12"
    """
    brut = texte(valeur)
    # Vide : rien à signaler.
    if not brut:
        return "", None
    # Le "(0)" des numéros écrits à l'anglaise est à retirer avant de garder les chiffres.
    chiffres = re.sub(r"\D", "", brut.replace("(0)", ""))
    # Préfixe international composé "00" (0033...) : équivalent du "+".
    if chiffres.startswith("0033"):
        chiffres = chiffres[2:]
    # Format international français : 33 + 9 chiffres -> on revient au format national 0XXXXXXXXX.
    if chiffres.startswith("33") and len(chiffres) == 11:
        chiffres = "0" + chiffres[2:]
    # Numéro français : 10 chiffres commençant par 0.
    if len(chiffres) == 10 and chiffres.startswith("0"):
        # On découpe en blocs de 2 : +33 4 78 00 00 12.
        reste = chiffres[1:]
        return "+33 " + reste[0] + " " + " ".join(reste[i:i + 2] for i in range(1, 9, 2)), None
    # Format inconnu : on garde tel quel et on prévient.
    return brut, f"téléphone « {brut} » dans un format non reconnu, importé tel quel"


def code_postal(valeur):
    """Renvoie (code postal sur 5 chiffres, avertissement).

    Excel enlève le zéro des codes postaux de l'Ain, de l'Aisne... : 1000 -> 01000.
    """
    propre = texte(valeur)
    # Vide : rien à signaler.
    if not propre:
        return "", None
    # 4 chiffres : il manque le zéro initial.
    if propre.isdigit() and len(propre) == 4:
        return "0" + propre, f"code postal « {propre} » corrigé en « 0{propre} »"
    # 5 chiffres : correct.
    if propre.isdigit() and len(propre) == 5:
        return propre, None
    # Autre chose : on garde et on prévient.
    return propre, f"code postal « {propre} » inhabituel"


def montant(valeur, libelle="montant"):
    """Convertit un nombre venu d'Excel en décimal. Lève ValueError s'il est illisible.

    Accepte 1190, 1190.5, "1 299,00" (espace des milliers, virgule décimale).
    libelle : nom de la donnée, repris dans le message d'erreur ("prix de vente", "quantité"...).
    """
    # Un vrai nombre Excel : il suffit de le convertir (bool exclu : True n'est pas un prix).
    if isinstance(valeur, (int, float)) and not isinstance(valeur, bool):
        if isinstance(valeur, float) and math.isnan(valeur):
            raise ValueError(f"{libelle} vide")
        return float(valeur)
    # Sinon c'est du texte : on retire les espaces (y compris insécables) et on passe la virgule en point.
    propre = texte(valeur).replace("\u00a0", "").replace(" ", "").replace(",", ".")
    if not propre:
        raise ValueError(f"{libelle} vide")
    try:
        return float(propre)
    except ValueError:
        # Message clair, repris tel quel dans le rapport.
        raise ValueError(f"{libelle} illisible « {texte(valeur)} »") from None


def nombre_fr(valeur):
    """Écrit un nombre à la française, sans zéros inutiles : 5.5 -> "5,5", 20.0 -> "20"."""
    # Le format "g" retire les zéros inutiles ; on remplace ensuite le point par une virgule.
    return f"{valeur:g}".replace(".", ",")


def euros(valeur):
    """Écrit un montant à la française : 3018.5 -> "3 018,50 €"."""
    # "{:,.2f}" donne "3,018.50" : on échange les séparateurs (virgule -> espace, point -> virgule).
    return f"{valeur:,.2f}".replace(",", " ").replace(".", ",") + " €"


def date_facture(valeur):
    """Convertit une date Excel (vraie date ou texte JJ/MM/AAAA) en date. ValueError sinon."""
    # pandas renvoie les vraies dates Excel sous forme de datetime (ou Timestamp, qui en hérite).
    if isinstance(valeur, datetime):
        return valeur.date()
    # Un objet date pur.
    if isinstance(valeur, date):
        return valeur
    propre = texte(valeur)
    # On essaie les deux formats rencontrés dans les exports.
    for format_date in ("%d/%m/%Y", "%Y-%m-%d"):
        try:
            return datetime.strptime(propre, format_date).date()
        except ValueError:
            continue
    # Aucun format ne marche (ou date impossible comme le 31/02).
    raise ValueError(f"date invalide « {propre} »")


def oui_non(valeur):
    """Convertit Oui/Non (et variantes) en booléen. ValueError si la réponse est ambiguë."""
    propre = texte(valeur).lower()
    if propre in {"oui", "o", "yes", "y", "1", "vrai", "x"}:
        return True
    if propre in {"non", "n", "no", "0", "faux", ""}:
        return False
    raise ValueError(f"valeur « {texte(valeur)} » au lieu de Oui/Non")
