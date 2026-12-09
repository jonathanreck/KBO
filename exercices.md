# TP SQLAlchemy · KBO (données réelles)

Données : les CSV du dossier `data_echantillon/` (échantillon de 20 000 entreprises). Les **colonnes sont les en-têtes** de chaque fichier.
Fichiers : `enterprise`, `establishment`, `denomination`, `address`, `activity`, `contact`, `code`.

Extrait complet (34 millions de lignes d'activité) : `https://kbopub.economie.fgov.be/kbo-open-data/`

## Préparation

Modélisez ces fichiers (et les relations entre eux), créez les tables, puis chargez-y les données.
`activity.csv` contient des dizaines de millions de lignes : chargez **par lots**, pas ligne par ligne.

## Questions

Écrivez une fonction par question.

1. Obtenir les entreprises dont le siège social (adresse de type « REGO ») se trouve dans la commune de « Bruxelles », avec leur dénomination officielle en français.
2. Obtenir les entreprises actives (statut « AC ») établies il y a plus de 100 ans et qui n'ont aucun numéro de téléphone.
3. Obtenir les 10 entreprises ayant le plus grand nombre d'établissements.
4. Obtenir, pour chaque forme juridique (en toutes lettres et en français), le nombre d'entreprises actives, de la plus fréquente à la moins fréquente.
5. Obtenir les entreprises dont l'activité principale (classification « MAIN », nomenclature NACE 2025) est « Restauration à service complet ». Retrouvez d'abord, dans la table `code`, le code exact de cette activité.
6. Créer un index sur la colonne `nace_code` de la table `activity`, puis comparer le plan d'exécution (`EXPLAIN QUERY PLAN`) de la requête de l'exercice 5 avant et après.
