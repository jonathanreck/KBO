# TP SQLAlchemy · Données KBO

Implémentation en Python / SQLAlchemy 2.0 des exercices décrits dans [exercices.md](exercices.md) sur un échantillon de 20 000 entreprises belges (`data_echantillon/`).

## Installation et exécution

Depuis le dossier du projet :

```powershell
# 1. Créer et activer un environnement virtuel
python -m venv .venv
.\.venv\Scripts\Activate.ps1   # Linux/macOS : source .venv/bin/activate

# 2. Installer les dépendances (SQLAlchemy)
pip install -r requirements.txt

# 3. Créer les tables et charger les CSV de data_echantillon/ par lots
python load_data.py

# 4. Exécuter les 6 requêtes et la comparaison EXPLAIN QUERY PLAN
python queries.py
```

## Structure du dépôt

- `models.py` : modélisation ORM SQLAlchemy 2.0 des 7 tables KBO et connexion SQLite (`kbo.db`).
- `load_data.py` : chargement par lots de 10 000 lignes des CSV de `data_echantillon/`.
- `queries.py` : une fonction par question (`question_1` à `question_6`) + comparaison `EXPLAIN QUERY PLAN`.
- `prepare_sample.py` : script utilisé pour extraire l'échantillon de 20 000 entreprises depuis l'extrait complet KBO.
- `EXPLICATION_TP.md` : explication détaillée pas à pas de la démarche et des choix techniques.
- `data_echantillon/` : échantillon CSV prêt à être chargé.
