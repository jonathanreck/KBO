# Explication du TP SQLAlchemy · Données KBO

Ce document explique pas à pas la démarche suivie pour résoudre le TP décrit dans [exercices.md](exercices.md) sur les données ouvertes de la **Banque-Carrefour des Entreprises (KBO)**.

---

## Étape 1 : Mise en place de l'environnement Python et SQLAlchemy

1. **Vérification de Python** : Python `3.15.2` a été détecté via le gestionnaire Windows (`py`).
2. **Création d'un environnement virtuel isolé (`.venv`)** :
   ```powershell
   C:\Users\YVES\AppData\Local\Python\pythoncore-3.15-64\python.exe -m venv .venv
   ```
   Un environnement virtuel permet d'installer les bibliothèques du projet sans polluer l'installation globale de Windows.
3. **Installation de SQLAlchemy** :
   ```powershell
   .venv\Scripts\python.exe -m pip install --upgrade pip sqlalchemy
   ```
   Version installée : **SQLAlchemy 2.1.10**.
4. **Hygiène Git (`.gitignore`)** : ajout de `.gitignore` pour ignorer `.venv/`, `__pycache__/` et `*.db` (fichiers générés localement).

---

## Étape 2 : Exploration des CSV et création de l'échantillon (`data_echantillon/`)

Les fichiers complets dans `KboOpenData_0568_2026_12_08_Full/` représentent des millions de lignes (`activity.csv` pèse environ 1,5 Go avec ~34 millions de lignes). L'énoncé propose de travailler sur un échantillon de **20 000 entreprises** (`data_echantillon/`).

### Observations clés sur les données réelles
En inspectant les en-têtes et les premières valeurs, plusieurs subtilités apparaissent :
- **Encodage** : tous les CSV sont encodés en **UTF-8**.
- **Format des dates** : les dates (`StartDate`, `DateStrikingOff`) sont au format `JJ-MM-AAAA` (ex. `09-08-1960`), il faut donc les convertir en objets `datetime.date` Python avant insertion.
- **Identifiant polymorphe `EntityNumber`** : dans `denomination.csv`, `address.csv`, `activity.csv` et `contact.csv`, la colonne `EntityNumber` peut désigner **une entreprise** (`0xxx.xxx.xxx` / `1xxx.xxx.xxx`), **un établissement** (`2.xxx.xxx.xxx`) ou **une succursale** (`9.xxx.xxx.xxx`).
- **Table `code.csv`** : contient la traduction de tous les codes KBO (`Language`, `TypeOfDenomination`, `TypeOfAddress`, `JuridicalForm`, `Nace2025`, etc.).
  - Dans `denomination.csv`, la langue française correspond au code `"1"` et la dénomination officielle au code `"001"`.
  - Dans `code.csv`, la langue est notée `"FR"` en toutes lettres.

### Script réalisé : `prepare_sample.py`
Le script lit les CSV complets **en streaming** (ligne par ligne, sans charger 1,5 Go en mémoire) :
1. Extrait les **20 000 premières entreprises** de `enterprise.csv`.
2. Extrait les **36 741 établissements** associés dans `establishment.csv`.
3. Filtre `denomination.csv` (53 283 lignes), `address.csv` (56 741 lignes), `contact.csv` (13 911 lignes) et `activity.csv` (282 676 lignes) pour ne garder que les lignes liées à ces entités.
4. Copie `code.csv` en entier.

---

## Étape 3 : Modélisation ORM avec SQLAlchemy (`models.py`)

Nous avons modélisé les 7 tables demandées en utilisant la syntaxe moderne de **SQLAlchemy 2.0** (`DeclarativeBase`, `Mapped`, `mapped_column`, `relationship`) sur une base SQLite (`kbo.db`).

### Schéma relationnel et choix techniques

| Modèle / Table | Fichier CSV | Clé primaire | Rôle |
| :--- | :--- | :--- | :--- |
| `Enterprise` (`enterprise`) | `enterprise.csv` | `enterprise_number` | Entreprise (statut, forme juridique, date de début) |
| `Establishment` (`establishment`) | `establishment.csv` | `establishment_number` | Unité d'établissement rattachée à une entreprise (`ForeignKey`) |
| `Denomination` (`denomination`) | `denomination.csv` | `id` (auto) | Noms officiels, commerciaux et abréviations |
| `Address` (`address`) | `address.csv` | `id` (auto) | Adresses (`REGO` pour siège social, `BAET`, etc.) |
| `Activity` (`activity`) | `activity.csv` | `id` (auto) | Codes NACE et classification (`MAIN`, `SECO`, `ANCI`) |
| `Contact` (`contact`) | `contact.csv` | `id` (auto) | Téléphones (`TEL`), emails (`EMAIL`), sites web (`WEB`) |
| `Code` (`code`) | `code.csv` | `id` (auto) | Dictionnaire des libellés par catégorie et langue |

### Deux décisions importantes dans `models.py`
1. **Relation polymorphe sans contrainte FK stricte sur `entity_number`** :
   Comme `entity_number` dans `Address`, `Denomination`, `Activity` et `Contact` référence autant des établissements (`2.xxx`) que des entreprises (`0xxx`), poser une `ForeignKey("enterprise.enterprise_number")` bloquerait l'insertion des lignes liées aux établissements. Nous avons donc :
   - conservé une vraie `ForeignKey` entre `Establishment.enterprise_number` et `Enterprise.enterprise_number` ;
   - indexé `entity_number` sur les autres tables ;
   - relié ces tables à `Enterprise` via `relationship(primaryjoin=..., viewonly=True)` avec `foreign(...)`.
2. **Pas d'index initial sur `Activity.nace_code`** :
   Pour préparer l'**exercice 6**, la colonne `nace_code` est volontairement laissée sans index lors de la création initiale de la table, afin de pouvoir mesurer l'impact d'un `CREATE INDEX` sur `EXPLAIN QUERY PLAN`.

---

## Étape 4 : Chargement des CSV par lots (`load_data.py`)

Pour charger efficacement les 7 fichiers (notamment `activity.csv` avec ses 282 676 lignes dans l'échantillon), nous avons évité les insertions unitaires (`session.add()` à chaque ligne) au profit d'un chargement **par lots (batch insert)** :

1. **Lecture en streaming + tampon de 10 000 lignes** : chaque ligne du CSV est nettoyée (`parse_date` pour passer de `JJ-MM-AAAA` à `datetime.date`, `empty_to_none` pour transformer `""` en `NULL`), puis ajoutée à une liste `batch`.
2. **Insertion Core groupée (`session.execute(insert(Model), batch)`)** : dès que le lot atteint `10 000` dictionnaires (ou en fin de fichier), SQLAlchemy génère une insertion multi-lignes en une seule opération SQL, sans créer des centaines de milliers d'objets ORM Python en mémoire.
3. **Optimisations SQLite & idempotence** :
   - Activation du mode `PRAGMA journal_mode = WAL` et `PRAGMA synchronous = NORMAL` pour accélérer les écritures massives.
   - Réinitialisation des tables (`drop_all` + `create_all`) au début du script pour pouvoir le relancer sans risque de doublons.
4. **Résultats mesurés sur l'échantillon** (import complet en **18,26 s**) :
   - `code` : 21 468 lignes
   - `enterprise` : 20 000 lignes
   - `establishment` : 36 741 lignes
   - `denomination` : 53 283 lignes
   - `address` : 56 741 lignes
   - `contact` : 13 911 lignes
   - `activity` : 282 676 lignes

---

## Étape 5 : Résolution des 6 questions et comparaison `EXPLAIN QUERY PLAN` (`queries.py`)

Chaque question de l'énoncé est implémentée dans sa propre fonction dans [queries.py](queries.py).

### 1. Siège social à Bruxelles et dénomination officielle en français (`question_1`)
- **Logique** : jointure entre `Enterprise`, `Address` et `Denomination` sur `entity_number == enterprise_number`.
- **Filtres clés** :
  - `Address.type_of_address == "REGO"` (siège social) et `Address.municipality_fr == "Bruxelles"`
  - `Denomination.language == "1"` (français dans `code.csv`) et `Denomination.type_of_denomination == "001"` (dénomination officielle)
- **Résultat sur l'échantillon** : **481 entreprises** (ex. `VIVAQUA`, `BRULABO`, `Banque Nationale de Belgique`).

### 2. Entreprises actives de plus de 100 ans sans téléphone (`question_2`)
- **Logique** :
  - Calcul dynamique de la date seuil (`date.today().replace(year=today.year - 100)`, avec repli au 28 février si année bissextile).
  - Filtre sur `Enterprise.status == "AC"` et `Enterprise.start_date < date_il_y_a_100_ans`.
  - Exclusion des entreprises ayant un téléphone via la relation ORM : `~Enterprise.contacts.any(Contact.contact_type == "TEL")`, que SQLAlchemy traduit en `NOT EXISTS (...)`.
- **Résultat sur l'échantillon** : **873 entreprises** (les plus anciennes remontant à 1810).

### 3. Top 10 des entreprises ayant le plus d'établissements (`question_3`)
- **Logique** : jointure `Enterprise` -> `Establishment`, agrégation `group_by(Enterprise.enterprise_number)`, comptage avec `func.count(Establishment.establishment_number)`, tri décroissant et `.limit(10)`.
- **Résultat sur l'échantillon** : la première entreprise (`0214.596.464`) compte **1 052 établissements**.

### 4. Entreprises actives par forme juridique en français (`question_4`)
- **Logique** : jointure `Enterprise` -> `Code` avec les 3 conditions `Code.code == Enterprise.juridical_form`, `Code.category == "JuridicalForm"` et `Code.language == "FR"`, filtre `Enterprise.status == "AC"`, `group_by` sur la forme juridique et tri décroissant sur `func.count`.
- **Résultat sur l'échantillon** : **60 formes juridiques** actives recensées (en tête : *Société anonyme* avec 6 039, *Etablissement public* avec 3 641, *Société privée à responsabilité limitée* avec 3 630).

### 5. Activité principale NACE 2025 « Restauration à service complet » (`question_5`)
- **Étape 5a (`find_nace_code`)** : interrogation préalable de `code` avec `category == "Nace2025"`, `language == "FR"`, `description == "Restauration à service complet"` -> retourne le code **`56111`**.
- **Étape 5b (`build_question_5_query`)** : jointure `Enterprise` -> `Activity` sur `entity_number`, filtres `nace_version == "2025"`, `classification == "MAIN"`, `nace_code == "56111"`, avec `.distinct()` (une entreprise peut déclarer la même activité principale sous plusieurs `ActivityGroup`, par ex. `001` et `006`).
- **Résultat sur l'échantillon** : **36 entreprises**.

### 6. Création de l'index sur `activity.nace_code` et comparaison `EXPLAIN QUERY PLAN` (`question_6`)
- **Avant création de l'index (`ix_activity_nace_code`)** :
  - Sans statistiques (`ANALYZE`) : SQLite fait un **`SCAN activity`** (parcours séquentiel complet de la table `activity`, ~58,93 ms).
  - Avec statistiques (`ANALYZE`) : SQLite choisit **`SCAN enterprise`** puis `SEARCH activity USING INDEX ix_activity_entity_number` (~30,60 ms), car `activity.nace_code` n'est pas indexé.
- **Création de l'index** : `Index("ix_activity_nace_code", Activity.nace_code).create(bind=...)`.
- **Après création de l'index** :
  - Plan SQLite : **`SEARCH activity USING INDEX ix_activity_nace_code (nace_code=?)`** puis `SEARCH enterprise USING INDEX sqlite_autoindex_enterprise_1 (enterprise_number=?)`.
  - Temps moyen mesuré sur l'échantillon : **~2,05 à 2,39 ms** (gain supérieur à 12× à 25× sur l'échantillon, et encore plus décisif sur les 34 millions de lignes complètes).

---

## Récapitulatif des fichiers créés et comment relancer le TP

- [prepare_sample.py](prepare_sample.py) : génère `data_echantillon/` (20 000 entreprises) depuis l'extrait complet.
- [models.py](models.py) : définit les 7 modèles SQLAlchemy et crée `kbo.db`.
- [load_data.py](load_data.py) : charge les 7 CSV par lots de 10 000 lignes dans `kbo.db`.
- [queries.py](queries.py) : contient les fonctions `question_1` à `question_6` et affiche les résultats.
- [EXPLICATION_TP.md](EXPLICATION_TP.md) : ce document explicatif.

### Commandes pour tout réexécuter depuis zéro
```powershell
.venv\Scripts\python.exe prepare_sample.py
.venv\Scripts\python.exe load_data.py
.venv\Scripts\python.exe queries.py
```
