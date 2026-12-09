"""
Étape 5 : Résolution des 6 questions du TP KBO avec SQLAlchemy 2.0.

Chaque question de `exercices.md` dispose de sa propre fonction dédiée :
- question_1(session) : Siège social (REGO) à Bruxelles + dénomination officielle FR
- question_2(session) : Entreprises actives (AC) > 100 ans sans numéro de téléphone
- question_3(session) : Top 10 des entreprises avec le plus d'établissements
- question_4(session) : Nombre d'entreprises actives par forme juridique (en français)
- question_5(session) : Recherche du code NACE 2025 puis entreprises (MAIN = Restauration à service complet)
- question_6(session) : Création d'un index sur `activity.nace_code` et comparaison `EXPLAIN QUERY PLAN`

Exécuter directement ce fichier (`python queries.py`) lance les 6 exercices
et affiche un aperçu des résultats dans la console.
"""

import time
from datetime import date

from sqlalchemy import Index, Select, desc, func, select, text
from sqlalchemy.orm import Session

from models import (
    Activity,
    Address,
    Code,
    Contact,
    Denomination,
    Enterprise,
    Establishment,
    SessionLocal,
    engine,
)


def question_1(session: Session) -> list[tuple[str, str]]:
    """
    1. Obtenir les entreprises dont le siège social (adresse de type « REGO »)
    se trouve dans la commune de « Bruxelles », avec leur dénomination officielle en français.

    Rappel des codes KBO (table `code`) :
    - `Address.type_of_address == "REGO"` -> Siège social
    - `Denomination.language == "1"` -> Français
    - `Denomination.type_of_denomination == "001"` -> Dénomination officielle
    """
    stmt = (
        select(Enterprise.enterprise_number, Denomination.denomination)
        .join(Address, Address.entity_number == Enterprise.enterprise_number)
        .join(Denomination, Denomination.entity_number == Enterprise.enterprise_number)
        .where(
            Address.type_of_address == "REGO",
            Address.municipality_fr == "Bruxelles",
            Denomination.language == "1",
            Denomination.type_of_denomination == "001",
        )
        .distinct()
        .order_by(Enterprise.enterprise_number)
    )
    return [tuple(row) for row in session.execute(stmt).all()]


def question_2(session: Session) -> list[Enterprise]:
    """
    2. Obtenir les entreprises actives (statut « AC ») établies il y a plus de 100 ans
    et qui n'ont aucun numéro de téléphone.

    Notes :
    - La date seuil (il y a 100 ans par rapport à aujourd'hui) est calculée dynamiquement.
    - `~Enterprise.contacts.any(Contact.contact_type == "TEL")` se traduit en SQL par
      un `NOT EXISTS (...)` vérifiant l'absence de contact téléphonique pour l'entreprise.
    """
    today = date.today()
    try:
        date_il_y_a_100_ans = today.replace(year=today.year - 100)
    except ValueError:
        # Gestion du 29 février lors des années bissextiles
        date_il_y_a_100_ans = today.replace(year=today.year - 100, day=28)

    stmt = (
        select(Enterprise)
        .where(
            Enterprise.status == "AC",
            Enterprise.start_date.is_not(None),
            Enterprise.start_date < date_il_y_a_100_ans,
            ~Enterprise.contacts.any(Contact.contact_type == "TEL"),
        )
        .order_by(Enterprise.start_date)
    )
    return list(session.scalars(stmt).all())


def question_3(session: Session, limit: int = 10) -> list[tuple[str, int]]:
    """
    3. Obtenir les 10 entreprises ayant le plus grand nombre d'établissements.

    On joint `Enterprise` à `Establishment`, on regroupe par numéro d'entreprise,
    on compte les établissements avec `func.count`, puis on trie par ordre décroissant.
    """
    nb_etab = func.count(Establishment.establishment_number).label("nb_etablissements")
    stmt = (
        select(Enterprise.enterprise_number, nb_etab)
        .join(Establishment, Establishment.enterprise_number == Enterprise.enterprise_number)
        .group_by(Enterprise.enterprise_number)
        .order_by(desc(nb_etab), Enterprise.enterprise_number)
        .limit(limit)
    )
    return [tuple(row) for row in session.execute(stmt).all()]


def question_4(session: Session) -> list[tuple[str, int]]:
    """
    4. Obtenir, pour chaque forme juridique (en toutes lettres et en français),
    le nombre d'entreprises actives, de la plus fréquente à la moins fréquente.

    On fait la jointure avec la table `code` sur :
    - `Code.category == "JuridicalForm"`
    - `Code.language == "FR"`
    - `Code.code == Enterprise.juridical_form`
    """
    nb_ent = func.count(Enterprise.enterprise_number).label("nb_entreprises")
    stmt = (
        select(Code.description, nb_ent)
        .join(
            Code,
            (Code.code == Enterprise.juridical_form)
            & (Code.category == "JuridicalForm")
            & (Code.language == "FR"),
        )
        .where(Enterprise.status == "AC")
        .group_by(Code.code, Code.description)
        .order_by(desc(nb_ent))
    )
    return [tuple(row) for row in session.execute(stmt).all()]


def find_nace_code(
    session: Session,
    description: str = "Restauration à service complet",
    nace_version: str = "2025",
    language: str = "FR",
) -> str:
    """
    Retrouve dans la table `code` le code exact correspondant à un libellé NACE donné.
    """
    category = f"Nace{nace_version}"
    stmt = select(Code.code).where(
        Code.category == category,
        Code.language == language,
        Code.description == description,
    )
    nace_code = session.scalar(stmt)
    if nace_code is None:
        raise ValueError(f"Code NACE introuvable dans `code` pour {category} / {description!r}")
    return nace_code


def build_question_5_query(nace_code: str) -> Select[tuple[Enterprise]]:
    """
    Construit la requête SQLAlchemy de la question 5 sans l'exécuter,
    afin qu'elle puisse être réutilisée à l'identique dans la question 6 (`EXPLAIN QUERY PLAN`).
    """
    return (
        select(Enterprise)
        .join(Activity, Activity.entity_number == Enterprise.enterprise_number)
        .where(
            Activity.nace_version == "2025",
            Activity.classification == "MAIN",
            Activity.nace_code == nace_code,
        )
        .distinct()
        .order_by(Enterprise.enterprise_number)
    )


def question_5(session: Session) -> tuple[str, list[Enterprise]]:
    """
    5. Obtenir les entreprises dont l'activité principale (classification « MAIN »,
    nomenclature NACE 2025) est « Restauration à service complet ».
    Retourne le code NACE trouvé dans `code` ainsi que la liste des entreprises.
    """
    nace_code = find_nace_code(
        session,
        description="Restauration à service complet",
        nace_version="2025",
        language="FR",
    )
    stmt = build_question_5_query(nace_code)
    entreprises = list(session.scalars(stmt).all())
    return nace_code, entreprises


def explain_query_plan(session: Session, stmt: Select) -> list[str]:
    """
    Compile une requête SQLAlchemy avec ses valeurs littérales (`literal_binds=True`)
    et exécute `EXPLAIN QUERY PLAN` sur SQLite.
    Retourne les lignes de détail du plan d'exécution.
    """
    compiled_sql = str(
        stmt.compile(bind=engine, compile_kwargs={"literal_binds": True})
    )
    rows = session.execute(text(f"EXPLAIN QUERY PLAN {compiled_sql}")).all()
    # Sous SQLite, chaque ligne de EXPLAIN QUERY PLAN contient (id, parent, notused, detail)
    return [row[-1] for row in rows]


def measure_query_ms(session: Session, stmt: Select, runs: int = 5) -> float:
    """Mesure le temps d'exécution moyen (en ms) d'une requête sur `runs` exécutions."""
    t0 = time.perf_counter()
    for _ in range(runs):
        session.scalars(stmt).all()
    return ((time.perf_counter() - t0) / runs) * 1000


def question_6(session: Session) -> dict[str, object]:
    """
    6. Créer un index sur la colonne `nace_code` de la table `activity`,
    puis comparer le plan d'exécution (`EXPLAIN QUERY PLAN`) de la requête
    de l'exercice 5 avant et après.
    """
    nace_code = find_nace_code(session)
    stmt = build_question_5_query(nace_code)

    # S'assurer que l'index n'existe pas encore pour la mesure "AVANT"
    session.execute(text("DROP INDEX IF EXISTS ix_activity_nace_code"))
    session.commit()

    plan_avant = explain_query_plan(session, stmt)
    temps_avant_ms = measure_query_ms(session, stmt)

    # Création de l'index sur `activity.nace_code` via l'API SQLAlchemy `Index`
    idx = Index("ix_activity_nace_code", Activity.nace_code)
    idx.create(bind=session.get_bind())

    # Met à jour les statistiques internes de SQLite pour l'optimiseur de requêtes
    session.execute(text("ANALYZE"))
    session.commit()

    plan_apres = explain_query_plan(session, stmt)
    temps_apres_ms = measure_query_ms(session, stmt)

    return {
        "nace_code": nace_code,
        "plan_avant": plan_avant,
        "temps_avant_ms": temps_avant_ms,
        "plan_apres": plan_apres,
        "temps_apres_ms": temps_apres_ms,
    }


def main() -> None:
    """Exécute les 6 questions et affiche un résumé lisible des résultats."""
    with SessionLocal() as session:
        # Question 1
        q1 = question_1(session)
        print(f"=== Question 1 : Siège social REGO à Bruxelles (FR) -> {len(q1)} résultats ===")
        for num, denom in q1[:5]:
            print(f"  {num} : {denom}")

        # Question 2
        q2 = question_2(session)
        print(f"\n=== Question 2 : Actives > 100 ans sans téléphone -> {len(q2)} résultats ===")
        for ent in q2[:5]:
            print(f"  {ent.enterprise_number} (créée le {ent.start_date})")

        # Question 3
        q3 = question_3(session)
        print("\n=== Question 3 : Top 10 par nombre d'établissements ===")
        for num, nb in q3:
            print(f"  {num} : {nb} établissements")

        # Question 4
        q4 = question_4(session)
        print(f"\n=== Question 4 : Entreprises actives par forme juridique -> {len(q4)} formes ===")
        for forme, nb in q4[:10]:
            print(f"  {forme} : {nb}")

        # Question 5
        nace_code, q5 = question_5(session)
        print(
            f"\n=== Question 5 : NACE 2025 MAIN 'Restauration à service complet' "
            f"(code {nace_code}) -> {len(q5)} entreprises ==="
        )
        for ent in q5[:5]:
            print(f"  {ent.enterprise_number} (statut={ent.status}, début={ent.start_date})")

        # Question 6
        q6 = question_6(session)
        print("\n=== Question 6 : EXPLAIN QUERY PLAN avant / après index sur activity.nace_code ===")
        print(f"AVANT index ({q6['temps_avant_ms']:.2f} ms en moyenne) :")
        for line in q6["plan_avant"]:
            print(f"  {line}")
        print(f"APRÈS index ({q6['temps_apres_ms']:.2f} ms en moyenne) :")
        for line in q6["plan_apres"]:
            print(f"  {line}")


if __name__ == "__main__":
    main()
