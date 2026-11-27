# Script de migration vers Odoo 19 (Excel → API JSON-2)

Reprise des données d'un **ancien logiciel de gestion commerciale** vers Odoo :
un script Python lit l'export Excel (clients, produits, factures), nettoie et
contrôle chaque ligne, écarte les doublons, importe le reste dans Odoo par
l'**API JSON-2** et produit un **rapport d'import** ligne par ligne.

> Projet de portfolio, profil **consultant technique ERP**. Il s'appuie sur
> [odoo-pme-fictive](https://github.com/soheibihaddaden/odoo-pme-fictive) :
> l'Odoo 19 paramétré pour *InfoMat Distribution*, revendeur de matériel informatique à Lyon.

| | |
|---|---|
| **Outils** | Python · pandas · requests · Odoo 19 Community · PyTest |
| **Entrée** | `donnees/ancien_logiciel.xlsx` : 3 feuilles, 20 clients, 17 produits, 36 factures (85 lignes) |
| **Sortie** | partenaires, articles, factures validées et paiements dans Odoo + rapport Excel |
| **Garanties** | mode simulation sans écriture · relance sans doublon · facture reprise entière ou pas du tout |

---

## Le besoin

InfoMat Distribution quitte son ancien logiciel pour Odoo. Le prestataire
fournit un export Excel « tel quel », avec les défauts habituels : clients
saisis deux fois, e-mails faux, codes postaux abîmés par Excel, téléphones dans
tous les formats, dates en texte, prix écrits « 1 299,00 »… Il faut :

1. reprendre les **clients**, les **produits** et l'**historique des factures 2025** ;
2. ne **rien dupliquer** dans Odoo, ni avec ce qui y est déjà, ni en relançant le script ;
3. **refuser proprement** ce qui est faux, et dire au client quoi corriger.

## Fonctionnement

```
 ancien_logiciel.xlsx
        │  lecture.py      pandas : 3 feuilles, colonnes renommées et vérifiées
        ▼
 ┌──────────────────────── préparation (sans Odoo) ────────────────────────┐
 │ nettoyage.py   espaces, e-mails, téléphones, codes postaux, montants,   │
 │                dates, Oui/Non                                           │
 │ clients.py     champs obligatoires, doublons internes au fichier       │
 │ produits.py    prix, famille → catégorie, bien ou service               │
 │ factures.py    regroupement des lignes par numéro, quantités, dates     │
 └──────────────────────────────────────────────────────────────────────────┘
        │  odoo_client.py  API JSON-2 (requests)
        ▼
 ┌────────────────────────── import dans Odoo ─────────────────────────────┐
 │ 1. clients    déjà présent ? (code, e-mail, nom)  sinon création        │
 │ 2. produits   déjà présent ? (référence)          sinon création        │
 │ 3. factures   déjà reprise ? (ancien numéro)      sinon création,       │
 │               validation à la date d'origine, paiement si « Payée »     │
 └──────────────────────────────────────────────────────────────────────────┘
        │  rapport.py
        ▼
 résumé à l'écran + rapports/rapport_import_AAAAMMJJ-HHMMSS.xlsx
```

## Règles de reprise

| Situation | Traitement | Statut dans le rapport |
|---|---|---|
| Client absent d'Odoo | créé avec son ancien code dans le champ *Référence* | `créé` |
| Client déjà dans Odoo (même code, sinon même e-mail, sinon même raison sociale) | non dupliqué ; l'ancien code est reporté dans sa fiche | `déjà présent` |
| Même client deux fois dans le fichier (raison sociale identique hors accents, casse et forme juridique, ou même e-mail) | 2e ligne ignorée, **ses factures vont au premier client** | `doublon` |
| Produit déjà dans Odoo (même référence) | **non modifié** : Odoo fait foi, un écart de prix est signalé | `déjà présent` |
| Même référence deux fois dans le fichier | 2e ligne ignorée | `doublon` |
| Famille inconnue d'Odoo (« Logiciels ») | catégorie créée | `avertissement` |
| Famille « Services » | article de type service, TVA « 20 % S » | – |
| Facture déjà reprise (ancien numéro dans le champ *Référence*) | non recréée | `déjà présent` |
| Une seule ligne de facture fausse | **toute la facture** est refusée | `erreur` |
| E-mail invalide, code postal 1000, téléphone inconnu | valeur corrigée ou abandonnée, la ligne est importée | `avertissement` |
| Champ obligatoire vide, prix illisible ou négatif, date impossible | ligne refusée avec la raison | `erreur` |

Le choix de la taxe suit la localisation française d'Odoo : un taux « 20 » donne
**20 % G** pour un bien et **20 % S** pour un service. Un taux sans taxe active
(7 %) ou ambigu (0 % : exonéré, export ou intracommunautaire ?) est refusé
plutôt que deviné.

## Installation

Prérequis : l'Odoo du projet [odoo-pme-fictive](https://github.com/soheibihaddaden/odoo-pme-fictive)
démarré (`./scripts/init.sh`), et Python 3.11 ou plus récent (exigence de pandas 3).

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Dans `.env`, renseigner `ODOO_API_KEY`, au choix :
- copier la clé générée par `init.sh` dans le fichier `.env` du projet odoo-pme-fictive ;
- ou, dans Odoo : avatar en haut à droite → **Mes préférences** → onglet **Sécurité** → **Ajouter une clé API**.

## Utilisation

```bash
python migrer.py --simulation    # 1. tout contrôler, sans rien écrire dans Odoo
python migrer.py                 # 2. migration réelle
python migrer.py autre.xlsx      #    (un autre fichier au même format)
python scripts/generer_exemple.py  # régénérer le fichier d'exemple
```

La **simulation** fait tout le travail (lecture, contrôles, comparaison avec
Odoo, choix des taxes) sauf les écritures : c'est l'étape à montrer au client
avant la vraie reprise.

Premier passage sur la base d'odoo-pme-fictive (22 secondes) :

```
RAPPORT D'IMPORT
================
 feuille  créé  déjà présent  doublon  erreur  avertissements
 Clients    15             2        2       1               2
Produits    11             2        1       3               1
Factures    30             0        0       6               0

Lignes rejetées (10) :
  - Clients ligne 9 [C0008] : raison sociale vide
  - Produits ligne 16 [?] : référence vide (« Souris sans fil sans référence »)
  - Produits ligne 17 [PER-101] : prix de vente illisible « N/A »
  - Produits ligne 18 [PER-102] : prix de vente négatif (-5)
  - Factures ligne 80 [FA-2025-0031] : client C0099 absent de la feuille Clients : facture non reprise
  - Factures ligne 81, 82 [FA-2025-0032] : ligne 82 : produit XXX-999 inconnu (ni dans la feuille Produits ni dans Odoo) : facture non reprise
  - Factures ligne 83 [FA-2025-0033] : ligne 83 : aucune taxe de vente à 7 % active dans Odoo : facture non reprise
  - Factures ligne 84 [FA-2025-0034] : ligne 84 : quantité 0 (doit être positive) : facture non reprise
  - Factures ligne 85 [FA-2025-0035] : date invalide « 31/02/2025 » : facture non reprise
  - Factures ligne 86 [FA-2025-0036] : client C0008 rejeté dans la feuille Clients : facture non reprise

Rapport détaillé : rapports/rapport_import_20261126-162847.xlsx
```

Deuxième passage : `0` créé, tout est `déjà présent`. Dans Odoo, on retrouve
les factures **FAC/2025/00001 à 00030** dans l'ordre de leurs dates : 26 payées,
4 à payer (celles émises après le 15 octobre).

Le rapport Excel a deux onglets : **Résumé** (le tableau ci-dessus) et
**Détail** (une ligne par ligne du fichier, avec son statut et la raison).
Exemple : [docs/exemple_rapport_import.xlsx](docs/exemple_rapport_import.xlsx).

## Le fichier d'exemple et ses pièges

`scripts/generer_exemple.py` fabrique `donnees/ancien_logiciel.xlsx` avec des
défauts volontaires, chacun couvert par un test :

| Feuille | Piège | Résultat attendu |
|---|---|---|
| Clients | C0001, C0002 déjà dans Odoo (sans code) | `déjà présent`, code reporté |
| Clients | C0007 « boulangerie au bon pain » = C0003 | `doublon`, factures → C0003 |
| Clients | C0015 « Hotel Bellecour SARL », même e-mail que C0005 | `doublon`, factures → C0005 |
| Clients | C0008 sans raison sociale | `erreur` (et ses factures aussi) |
| Clients | `accueil@@mairie…`, CP `1000`, `+33 (0)4…`, `" RESERVATION@… "` | corrigés ou signalés |
| Produits | PORT-001, ECR-001 déjà dans Odoo | `déjà présent`, non modifiés |
| Produits | CAB-001 deux fois | `doublon` |
| Produits | référence vide, prix `N/A`, prix `-5` | `erreur` |
| Produits | prix `"1 299,00"`, famille « Logiciels » | lu `1299.0`, catégorie créée |
| Factures | dates en vraies dates Excel **et** en texte `JJ/MM/AAAA` | lues de la même façon |
| Factures | ACC-002 absent de la feuille Produits mais présent dans Odoo | retrouvé dans Odoo |
| Factures | client inconnu, produit inconnu, TVA 7 %, quantité 0, 31/02 | `erreur`, facture entière refusée |

Piège pandas évité au passage : par défaut, `read_excel` transforme « N/A »,
« NA » ou « null » en cases vides. Le script les lit tels quels
(`keep_default_na=False`), sinon un prix « N/A » disparaîtrait au lieu d'être signalé.

## Pourquoi l'API JSON-2

Depuis Odoo 19, l'API externe recommandée est **JSON-2** ; XML-RPC et JSON-RPC
sont dépréciées. Un appel = une requête HTTP :

```bash
curl -X POST http://localhost:8069/json/2/res.partner/search_read \
     -H "Authorization: bearer $ODOO_API_KEY" \
     -H "X-Odoo-Database: infomat" \
     -H "Content-Type: application/json" \
     -d '{"domain": [["ref", "=", "C0003"]], "fields": ["name", "email"]}'
```

- authentification par **clé API** (pas de mot de passe dans le script) ;
- le corps contient les **arguments nommés** de la méthode Python appelée ;
- chaque appel est **une transaction** : c'est pourquoi `factures.py` supprime
  le brouillon si la validation échoue, pour ne jamais laisser de facture à moitié reprise.

## Tests

```bash
pytest
```

| Fichier | Ce qui est vérifié | Odoo nécessaire |
|---|---|---|
| `test_nettoyage.py` | chaque fonction de nettoyage (53 cas paramétrés) | non |
| `test_preparation.py` | les pièges du fichier d'exemple sont tous détectés | non |
| `test_migration_odoo.py` | simulation sans écriture, 1 facture par ancien numéro, paiements, doublons rattachés, 2e passage sans création | oui (ignoré s'il est injoignable) |

Résultat : **64 tests passés**, y compris sur une base Odoo neuve.

## Arborescence

```
odoo-migration-excel/
├── migrer.py                 # point d'entrée (options --simulation, --rapports)
├── migration/
│   ├── lecture.py            # lecture Excel, contrôle des colonnes
│   ├── nettoyage.py          # fonctions pures de nettoyage
│   ├── clients.py            # feuille Clients → res.partner
│   ├── produits.py           # feuille Produits → product.template
│   ├── factures.py           # feuille Factures → account.move + paiements
│   ├── taxes.py              # taux de TVA → taxe Odoo (bien / service)
│   ├── rapport.py            # rapport écran + Excel
│   ├── execution.py          # enchaînement des étapes
│   └── odoo_client.py        # client API JSON-2
├── scripts/generer_exemple.py
├── donnees/ancien_logiciel.xlsx
├── docs/exemple_rapport_import.xlsx
├── tests/
├── rapports/                 # rapports générés (non versionnés)
├── requirements.txt
└── .env.example
```

## Limites assumées

- Les fiches déjà présentes dans Odoo ne sont **jamais écrasées** (sauf l'ajout
  de l'ancien code client) : c'est le choix le plus sûr pour une reprise.
- Une seule société, en euros ; les factures sont reprises au prix HT du fichier.
- Le stock n'est pas repris : l'inventaire de départ se fait dans Odoo
  (*Inventaire › Opérations › Ajustements › Inventaire physique*).
