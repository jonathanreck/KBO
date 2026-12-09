"""
Étape 2 : Création de l'échantillon de 20 000 entreprises (`data_echantillon/`).

Pourquoi ce script ?
- L'énoncé (`exercices.md`) s'appuie sur un dossier `data_echantillon/` contenant
  20 000 entreprises et leurs données liées.
- Le dossier `KboOpenData_0568_2026_12_08_Full/` contient l'extrait complet belge
  (près de 2 millions d'entreprises et ~34 millions de lignes dans `activity.csv`, ~1,5 Go).
- Ce script lit les CSV complets en streaming (ligne par ligne, sans tout charger en RAM)
  et extrait uniquement les lignes cohérentes pour 20 000 entreprises, afin de pouvoir
  développer, tester et exécuter les requêtes en quelques secondes.
"""

import csv
import shutil
from pathlib import Path

# Dossiers source (extrait complet) et destination (échantillon)
BASE_DIR = Path(__file__).resolve().parent
FULL_DIR = BASE_DIR / "KboOpenData_0568_2026_12_08_Full"
SAMPLE_DIR = BASE_DIR / "data_echantillon"

NB_ENTREPRISES = 20_000


def extraire_premier_champ(ligne: str) -> str:
    """Extrait rapidement la première colonne CSV (ex. EntityNumber) sans parser toute la ligne."""
    if ligne.startswith('"'):
        fin = ligne.find('"', 1)
        if fin != -1:
            return ligne[1:fin]
    # Repli sûr avec le module csv si le format n'est pas entre guillemets
    return next(csv.reader([ligne]))[0]


def main() -> None:
    SAMPLE_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Sélectionner les 20 000 premières entreprises de enterprise.csv
    #    (Nous avons vérifié qu'elles contiennent déjà des entreprises à Bruxelles,
    #    des entreprises centenaires actives, des établissements et des restaurants NACE 56111.)
    enterprise_ids: set[str] = set()
    src_ent = FULL_DIR / "enterprise.csv"
    dst_ent = SAMPLE_DIR / "enterprise.csv"

    with src_ent.open("r", encoding="utf-8", newline="") as fin, \
         dst_ent.open("w", encoding="utf-8", newline="") as fout:
        header = fin.readline()
        fout.write(header)
        for i, ligne in enumerate(fin):
            if i >= NB_ENTREPRISES:
                break
            fout.write(ligne)
            enterprise_ids.add(extraire_premier_champ(ligne))

    print(f"[1/6] enterprise.csv : {len(enterprise_ids)} entreprises extraites.")

    # 2. Extraire les établissements (establishment.csv) appartenant à ces entreprises
    #    Note : ici EnterpriseNumber est la 3e colonne (index 2).
    establishment_ids: set[str] = set()
    src_est = FULL_DIR / "establishment.csv"
    dst_est = SAMPLE_DIR / "establishment.csv"

    with src_est.open("r", encoding="utf-8", newline="") as fin, \
         dst_est.open("w", encoding="utf-8", newline="") as fout:
        reader = csv.reader(fin)
        writer = csv.writer(fout)
        header = next(reader)
        writer.writerow(header)
        for row in reader:
            if row[2] in enterprise_ids:
                writer.writerow(row)
                establishment_ids.add(row[0])

    print(f"[2/6] establishment.csv : {len(establishment_ids)} établissements extraits.")

    # Les fichiers denomination, address, activity et contact utilisent `EntityNumber`,
    # qui peut référencer soit une entreprise, soit un établissement.
    valid_entity_ids = enterprise_ids | establishment_ids

    # 3. Filtrer denomination.csv, address.csv, contact.csv et activity.csv en streaming
    for idx, filename in enumerate(
        ["denomination.csv", "address.csv", "contact.csv", "activity.csv"], start=3
    ):
        src = FULL_DIR / filename
        dst = SAMPLE_DIR / filename
        count = 0
        with src.open("r", encoding="utf-8", newline="") as fin, \
             dst.open("w", encoding="utf-8", newline="") as fout:
            header = fin.readline()
            fout.write(header)
            for ligne in fin:
                if extraire_premier_champ(ligne) in valid_entity_ids:
                    fout.write(ligne)
                    count += 1
        print(f"[{idx}/6] {filename} : {count:,} lignes extraites.")

    # 4. Copier code.csv en entier (table de référence des libellés, ~21 000 lignes)
    shutil.copy2(FULL_DIR / "code.csv", SAMPLE_DIR / "code.csv")
    print("[7/7] code.csv : copié en entier.")
    print(f"Échantillon prêt dans : {SAMPLE_DIR}")


if __name__ == "__main__":
    main()
