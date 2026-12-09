"""
Étape 4 : Chargement des données CSV par lots (bulk insert) dans SQLite via SQLAlchemy.

Pourquoi charger par lots ?
- Insérer ligne par ligne avec `session.add(obj)` instancie des centaines de milliers
  d'objets Python et multiplie les requêtes SQL : sur `activity.csv` (282 000 lignes
  dans l'échantillon, 34 millions dans l'extrait complet), cela prendrait beaucoup trop
  de temps et de mémoire.
- Ici, on lit chaque CSV en streaming et on accumule des dictionnaires dans un tampon
  (`batch`) de 10 000 lignes. Dès que le lot est plein, on l'envoie en une seule
  opération SQL via `session.execute(insert(Model), batch)`.
- C'est la méthode recommandée en SQLAlchemy 2.0 (équivalent moderne de
  `bulk_insert_mappings`) : elle garde le mapping sur nos modèles tout en évitant
  le coût d'instanciation des objets ORM.
"""

import csv
import time
from datetime import date, datetime
from pathlib import Path
from typing import Callable, Optional

from sqlalchemy import func, insert, select, text
from sqlalchemy.orm import Session

from models import (
    Activity,
    Address,
    Base,
    Code,
    Contact,
    Denomination,
    Enterprise,
    Establishment,
    SessionLocal,
    engine,
)

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data_echantillon"
BATCH_SIZE = 10_000


def parse_date(raw: str) -> Optional[date]:
    """Convertit une date KBO 'JJ-MM-AAAA' en objet `datetime.date`, ou None si vide."""
    raw = raw.strip()
    if not raw:
        return None
    return datetime.strptime(raw, "%d-%m-%Y").date()


def empty_to_none(raw: str) -> Optional[str]:
    """Transforme une chaîne vide en None (NULL en SQL) pour les colonnes optionnelles."""
    val = raw.strip()
    return val if val else None


# Fonctions de transformation (une par fichier CSV) :
# chacune transforme une ligne `dict[str, str]` du CSV en un dict compatible
# avec les noms d'attributs du modèle SQLAlchemy correspondant.

def map_enterprise(row: dict[str, str]) -> dict:
    return {
        "enterprise_number": row["EnterpriseNumber"],
        "status": row["Status"],
        "juridical_situation": empty_to_none(row["JuridicalSituation"]),
        "type_of_enterprise": empty_to_none(row["TypeOfEnterprise"]),
        "juridical_form": empty_to_none(row["JuridicalForm"]),
        "juridical_form_cac": empty_to_none(row["JuridicalFormCAC"]),
        "start_date": parse_date(row["StartDate"]),
    }


def map_establishment(row: dict[str, str]) -> dict:
    return {
        "establishment_number": row["EstablishmentNumber"],
        "start_date": parse_date(row["StartDate"]),
        "enterprise_number": row["EnterpriseNumber"],
    }


def map_denomination(row: dict[str, str]) -> dict:
    return {
        "entity_number": row["EntityNumber"],
        "language": row["Language"],
        "type_of_denomination": row["TypeOfDenomination"],
        "denomination": row["Denomination"],
    }


def map_address(row: dict[str, str]) -> dict:
    return {
        "entity_number": row["EntityNumber"],
        "type_of_address": row["TypeOfAddress"],
        "country_nl": empty_to_none(row["CountryNL"]),
        "country_fr": empty_to_none(row["CountryFR"]),
        "zipcode": empty_to_none(row["Zipcode"]),
        "municipality_nl": empty_to_none(row["MunicipalityNL"]),
        "municipality_fr": empty_to_none(row["MunicipalityFR"]),
        "street_nl": empty_to_none(row["StreetNL"]),
        "street_fr": empty_to_none(row["StreetFR"]),
        "house_number": empty_to_none(row["HouseNumber"]),
        "box": empty_to_none(row["Box"]),
        "extra_address_info": empty_to_none(row["ExtraAddressInfo"]),
        "date_striking_off": parse_date(row["DateStrikingOff"]),
    }


def map_activity(row: dict[str, str]) -> dict:
    return {
        "entity_number": row["EntityNumber"],
        "activity_group": row["ActivityGroup"],
        "nace_version": row["NaceVersion"],
        "nace_code": row["NaceCode"],
        "classification": row["Classification"],
    }


def map_contact(row: dict[str, str]) -> dict:
    return {
        "entity_number": row["EntityNumber"],
        "entity_contact": row["EntityContact"],
        "contact_type": row["ContactType"],
        "value": row["Value"],
    }


def map_code(row: dict[str, str]) -> dict:
    return {
        "category": row["Category"],
        "code": row["Code"],
        "language": row["Language"],
        "description": row["Description"],
    }


def load_csv_in_batches(
    session: Session,
    csv_path: Path,
    model: type[Base],
    mapper: Callable[[dict[str, str]], dict],
    batch_size: int = BATCH_SIZE,
) -> int:
    """
    Lit un fichier CSV ligne par ligne et l'insère en base par lots de `batch_size`.

    Retourne le nombre total de lignes insérées.
    """
    t0 = time.perf_counter()
    batch: list[dict] = []
    total = 0

    with csv_path.open("r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            batch.append(mapper(row))
            if len(batch) >= batch_size:
                # Exécute un INSERT multi-lignes en une seule instruction SQL
                session.execute(insert(model), batch)
                total += len(batch)
                batch.clear()

        # Ne pas oublier le dernier lot incomplet en fin de fichier
        if batch:
            session.execute(insert(model), batch)
            total += len(batch)

    session.commit()
    elapsed = time.perf_counter() - t0
    print(f"  - {csv_path.name:<18} -> {total:>8,} lignes chargées en {elapsed:.2f} s")
    return total


def main(data_dir: Path = DATA_DIR) -> None:
    """Réinitialise la base puis charge les 7 fichiers CSV par lots."""
    t_start = time.perf_counter()

    # On repart d'une base propre pour garantir l'idempotence (pas de doublons si on relance)
    print("Réinitialisation des tables dans kbo.db...")
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)

    # Ordre d'import : d'abord les tables parentes (`Enterprise`), puis les tables liées
    imports: list[tuple[str, type[Base], Callable[[dict[str, str]], dict]]] = [
        ("code.csv", Code, map_code),
        ("enterprise.csv", Enterprise, map_enterprise),
        ("establishment.csv", Establishment, map_establishment),
        ("denomination.csv", Denomination, map_denomination),
        ("address.csv", Address, map_address),
        ("contact.csv", Contact, map_contact),
        ("activity.csv", Activity, map_activity),
    ]

    with SessionLocal() as session:
        # Optimisations SQLite pour accélérer les écritures massives :
        # - WAL (Write-Ahead Logging) et synchronous=NORMAL réduisent les accès disque
        session.execute(text("PRAGMA journal_mode = WAL"))
        session.execute(text("PRAGMA synchronous = NORMAL"))
        session.commit()

        print(f"Chargement des CSV depuis {data_dir} (lots de {BATCH_SIZE:,} lignes)...")
        for filename, model, mapper in imports:
            load_csv_in_batches(session, data_dir / filename, model, mapper)

        # Vérification finale des comptages en base
        print("\nVérification des effectifs en base :")
        for _, model, _ in imports:
            count = session.scalar(select(func.count()).select_from(model))
            print(f"  * {model.__tablename__:<15} : {count:>8,} lignes")

    print(f"\nImport terminé en {time.perf_counter() - t_start:.2f} s.")


if __name__ == "__main__":
    main()
