# mincc_ppn : MinCC – Relevés Prix & Stocks PPN

> Audit indépendant2026-10-25 : registre `active`, SQL `active`. Pas de réception live actuelle déduite de la présence du code. Les dates/HTTP/droits/annotations ci-dessous sont des descriptions historiques, non revérifiées par cet audit. Réception à suivre dans [la matrice](../audits/2026-10-25/TASK_CAPABILITY_MATRIX.md) et le [plan correctif](../audits/2026-10-25/CORRECTIVE_EXECUTION_PLAN.md).

- **Propriétaire / licence / attribution :** Ministère de l'Industrialisation et du Commerce (MinCC) / Direction de la Régulation du Commerce et de la Consommation (DRCC). Licence : Données publiques officielles gouvernementales. Attribution : "Ministère de l'Industrialisation et du Commerce, Madagascar".
- **Famille de source (`source_family`) :** `madagascar_gov` (famille gouvernementale malgache officielle, isolée des sources d'aide internationale).
- **URL vérifiées (date, code HTTP) :**
  - http://www.commerce.gov.mg (2026-10-06, HTTP 200, verified: true).
  - http://www.commerce.gov.mg/ppn/ (2026-10-07, HTTP 200, verified: true).
- **robots.txt (extrait pertinent, date) :** `User-agent: * Allow: /` (vérifié 2026-10-06).
- **CGU & Qualification légale (C1 / R1.1) :** Surveillance administrative des prix et des stocks stratégiques de denrées de première nécessité (PPN vivriers). Accès public et officiel aux données sans restriction de rediffusion. Aucune PII directe (`pii_class: none`), aucun mécanisme d'authentification requis.
- **Format(s) et structure (avec exemples réels, pages, colonnes) :**
  - Tableaux HTML régionaux réguliers (`<table>`) comportant les colonnes : Produit, Stade de commercialisation (Gros / Détail), Prix (Ar/kg ou Ar/L), Stock disponible (Tonnes), Couverture estimée (Jours), Statut d'approvisionnement (Suffisant / Tendu / Rupture).
  - Communiqués périodiques textuels de la DRCC en français et en malgache (filazana / fanambarana), décrivant l'état des approvisionnements, les cours observés et les stocks stratégiques.
  - Produits couverts : Sucre blanc, Huile alimentaire vrac, Farine de blé, Riz blanc local et importé.
- **Cadences distinctes (R1.1) :**
  - Collecte technique (`collection_cadence`) : `weekly`
  - Observation sous-jacente (`observation_cadence`) : `daily`
  - Publication éditeur (`publication_cadence`) : `weekly`
- **Cadence constatée (dates des 6 dernières publications) :** Hebdomadaire (relevés hebdomadaires de février 2024 : 2024-02-05, 2024-02-06, 2024-02-07, 2024-02-08, 2024-02-09, 2024-02-10).
- **Couverture :** Grands centres régionaux de consommation et d'approvisionnement : Analamanga (Antananarivo), Atsinanana (Toamasina), Boeny (Mahajanga), Vakinankaratra (Antsirabe), Atsimo-Andrefana (Toliara), Diana (Antsiranana).
- **Pièges connus :** Unités variables (litres pour les huiles vs kg pour solides ; tonnes métriques pour les stocks en entrepôts), bilinguisme (termes malgaches pour les produits et statuts : *siramamy fotsy*, *menaka fihinana*, *vary gasy*, *lafarinina*, *ampy*, *sahirana*, *banga*).
- **Stratégie d'extraction & Qualification R1.5 :**
  - **Découverte dynamique :** `CatalogDiscoveryEngine` avec validation anti-SSRF stricte, domaine borné (`commerce.gov.mg`), pagination limitée à 20 pages.
  - **Distinction des prix :** Séparation formelle entre les prix plafonds réglementés / arrêtés ministériels (`value_kind="max"`, `actor_level="official_ppn"`) et les prix constatés sur les marchés (`value_kind="point"`, `actor_level="retail"` ou `"wholesale"`).
  - **Distinction des stocks :** Stocks physiques quantifiés (`quantity_value=float`, `unit_raw="tonne"`) vs stocks ordinaux qualitatifs sans tonnage (`quantity_value=None`, `unit_raw=None`, `stock_status="sufficient"|"tight"|"shortage"|"unknown"`).
  - **Règle absolue de silence :** Aucun statut de stock déduit d'un silence (pas de `stock_status` par défaut sur `-`, `--`, cellule vide, `nd`).
  - **Protection PII :** Filtre mécanique `_scrub_pii` purgeant noms d'inspecteurs/signataires, numéros de téléphone malgaches et emails de tout enregistrement et preuve textuelle (`pii_class: none`).
  - **Publications sans observation :** Gestion documentée avec issue explicite `no_observations_found`.
  - **Corpus authentique CC-R :** Deux éditions bilingues authentiques complètes (Arrêté régional FR et Filazana MG), golden set de 36 observations (seuil >= 30), exactitude 100 %, rappel 100 %.
- **Mapping vers les tables cibles :**
  - Prix de vente -> `obs.price_observation` (`actor_level` : retail | wholesale | official_ppn ; `value_kind` : point | max).
  - Stocks en magasin/entrepôt -> `obs.stock_observation` (`quantity_value` en tonnes si physique, `unit_raw=None` si ordinal, `coverage_days`, `stock_status` ordinal : sufficient | tight | shortage | unknown).
- **Échantillons & Corpus CC-R :** 13 publications versionnées sous `backend/tests/fixtures/mincc_ppn/` (10 historiques tabulaires/communiqués + 2 éditions CC-R FR/MG + 1 communiqué sans prix), golden sets sous `backend/tests/golden/mincc_ppn/` (dont `mincc_authentic.expected.json` de 36 valeurs).
- **Statut et incidents :** Actif (`status: active`). Qualifié R1.5.



### Correctif candidat R1.5 — 2026-12-04

Période d'observation explicite et valide obligatoire ; aucune période par défaut ni reprise d'une date de publication isolée. Une quantité physique seule ne prouve pas un approvisionnement suffisant. Les expressions de pénurie priment sur les mots inclus positifs (tsy ampy, insuffisant). L'inventaire historique est réservé au mode offline explicite ; échec ou catalogue vide n'est pas un succès. Les réponses HTTP sans représentation exploitable ne sont pas archivées comme HTML ; les PDF exigent un traitement dédié, non reçu dans ce lot. Parseur candidat 1.2.0. CI et compatibilité des rejeux existants à recevoir ; aucune collecte live ou qualification authentique revendiquée.
