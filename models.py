"""
Étape 3 : Modélisation ORM SQLAlchemy des tables de la KBO (Banque-Carrefour des Entreprises).

Ce module définit :
1. La connexion à la base SQLite (`kbo.db`) et la fabrique de sessions (`SessionLocal`).
2. La classe de base `Base` (style moderne SQLAlchemy 2.0 avec `Mapped` et `mapped_column`).
3. Les 7 modèles correspondant aux fichiers CSV demandés dans l'énoncé :
   - Enterprise (`enterprise.csv`)
   - Establishment (`establishment.csv`)
   - Denomination (`denomination.csv`)
   - Address (`address.csv`)
   - Activity (`activity.csv`)
   - Contact (`contact.csv`)
   - Code (`code.csv`)

Points d'architecture importants :
- Relation polymorphe sur `entity_number` : dans les CSV KBO, `denomination`, `address`,
  `activity` et `contact` utilisent une colonne `EntityNumber` qui peut contenir soit un
  numéro d'entreprise (`0xxx.xxx.xxx`), soit un numéro d'établissement (`2.xxx.xxx.xxx`).
  On indexe donc `entity_number` sans poser de contrainte SQL `FOREIGN KEY` bloquante vers
  `enterprise`, et on déclare les relations ORM avec `primaryjoin` + `foreign(...)` et
  `viewonly=True`.
- Question 6 : la colonne `Activity.nace_code` n'est volontairement PAS indexée à la création
  de la table, afin de pouvoir comparer `EXPLAIN QUERY PLAN` avant et après la création
  de l'index dans l'exercice 6.
"""

from datetime import date
from pathlib import Path
from typing import Optional

from sqlalchemy import Date, ForeignKey, Integer, String, Text, create_engine
from sqlalchemy.orm import DeclarativeBase, Mapped, foreign, mapped_column, relationship, sessionmaker

# Chemin vers la base SQLite locale dans le dossier du projet
BASE_DIR = Path(__file__).resolve().parent
DB_PATH = BASE_DIR / "kbo.db"
DATABASE_URL = f"sqlite:///{DB_PATH}"

# Moteur SQLAlchemy (`echo=False` pour éviter d'inonder la console lors des imports par lots)
engine = create_engine(DATABASE_URL, echo=False, future=True)

# Fabrique de sessions pour exécuter les requêtes ORM
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    """Classe mère déclarative pour tous les modèles SQLAlchemy 2.0."""
    pass


class Enterprise(Base):
    """Table principale des entreprises (`enterprise.csv`)."""

    __tablename__ = "enterprise"

    # Identifiant unique belge, ex. "0200.065.765"
    enterprise_number: Mapped[str] = mapped_column(String(12), primary_key=True)
    # Statut administratif : "AC" = Actif
    status: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    # Code situation juridique (référence dans `code` avec Category='JuridicalSituation')
    juridical_situation: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    # Type d'entreprise ("1" = personne physique, "2" = personne morale)
    type_of_enterprise: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    # Forme juridique (référence dans `code` avec Category='JuridicalForm')
    juridical_form: Mapped[Optional[str]] = mapped_column(String(10), nullable=True, index=True)
    # Forme juridique CAC (souvent vide dans le CSV)
    juridical_form_cac: Mapped[Optional[str]] = mapped_column(String(10), nullable=True)
    # Date de début d'activité (convertie depuis DD-MM-YYYY vers un vrai type Date SQL)
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True, index=True)

    # Relation 1-N classique avec clé étrangère vers les unités d'établissement
    establishments: Mapped[list["Establishment"]] = relationship(
        back_populates="enterprise",
        cascade="all, delete-orphan",
    )

    # Relations ORM en lecture seule vers les tables utilisant le champ polymorphe `entity_number`
    denominations: Mapped[list["Denomination"]] = relationship(
        primaryjoin="Enterprise.enterprise_number == foreign(Denomination.entity_number)",
        viewonly=True,
    )
    addresses: Mapped[list["Address"]] = relationship(
        primaryjoin="Enterprise.enterprise_number == foreign(Address.entity_number)",
        viewonly=True,
    )
    activities: Mapped[list["Activity"]] = relationship(
        primaryjoin="Enterprise.enterprise_number == foreign(Activity.entity_number)",
        viewonly=True,
    )
    contacts: Mapped[list["Contact"]] = relationship(
        primaryjoin="Enterprise.enterprise_number == foreign(Contact.entity_number)",
        viewonly=True,
    )

    def __repr__(self) -> str:
        return f"<Enterprise({self.enterprise_number!r}, status={self.status!r})>"


class Establishment(Base):
    """Table des unités d'établissement (`establishment.csv`)."""

    __tablename__ = "establishment"

    # Numéro d'unité d'établissement, ex. "2.000.000.339"
    establishment_number: Mapped[str] = mapped_column(String(13), primary_key=True)
    # Date de création de l'établissement
    start_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    # Clé étrangère vers l'entreprise mère
    enterprise_number: Mapped[str] = mapped_column(
        String(12),
        ForeignKey("enterprise.enterprise_number", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    enterprise: Mapped["Enterprise"] = relationship(back_populates="establishments")

    def __repr__(self) -> str:
        return f"<Establishment({self.establishment_number!r} -> {self.enterprise_number!r})>"


class Denomination(Base):
    """Dénominations officielles, abréviations et noms commerciaux (`denomination.csv`)."""

    __tablename__ = "denomination"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Peut pointer vers une Enterprise ou un Establishment
    entity_number: Mapped[str] = mapped_column(String(13), nullable=False, index=True)
    # Code langue KBO : "1"=français, "2"=néerlandais, "3"=allemand, "4"=anglais, "0"=inconnu
    language: Mapped[str] = mapped_column(String(5), nullable=False)
    # Type : "001"=Dénomination officielle, "002"=Abréviation, "003"=Commerciale, "004"=Succursale
    type_of_denomination: Mapped[str] = mapped_column(String(5), nullable=False)
    # Nom de l'entité
    denomination: Mapped[str] = mapped_column(Text, nullable=False)


class Address(Base):
    """Adresses des entreprises et des établissements (`address.csv`)."""

    __tablename__ = "address"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_number: Mapped[str] = mapped_column(String(13), nullable=False, index=True)
    # Type d'adresse : "REGO"=Siège social, "BAET"=Unité d'établissement, "OBAD", "ABBR"
    type_of_address: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    country_nl: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    country_fr: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    zipcode: Mapped[Optional[str]] = mapped_column(String(20), nullable=True)
    municipality_nl: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)
    municipality_fr: Mapped[Optional[str]] = mapped_column(String(100), nullable=True, index=True)
    street_nl: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    street_fr: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    house_number: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    box: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    extra_address_info: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    date_striking_off: Mapped[Optional[date]] = mapped_column(Date, nullable=True)


class Activity(Base):
    """Activités économiques NACE (`activity.csv`)."""

    __tablename__ = "activity"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_number: Mapped[str] = mapped_column(String(13), nullable=False, index=True)
    # Groupe d'activité ("001" TVA, "006", etc.)
    activity_group: Mapped[str] = mapped_column(String(10), nullable=False)
    # Nomenclature NACE : "2003", "2008", "2025"
    nace_version: Mapped[str] = mapped_column(String(10), nullable=False)
    # Code NACE : PAS d'index ici au départ pour l'exercice 6 !
    nace_code: Mapped[str] = mapped_column(String(20), nullable=False)
    # Classification : "MAIN" (principale), "SECO" (secondaire), "ANCI" (auxiliaire)
    classification: Mapped[str] = mapped_column(String(10), nullable=False)


class Contact(Base):
    """Coordonnées de contact (`contact.csv`)."""

    __tablename__ = "contact"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    entity_number: Mapped[str] = mapped_column(String(13), nullable=False, index=True)
    # "ENT" (entreprise) ou "EST" (établissement)
    entity_contact: Mapped[str] = mapped_column(String(10), nullable=False)
    # "TEL", "EMAIL", "WEB", "FAX"
    contact_type: Mapped[str] = mapped_column(String(10), nullable=False, index=True)
    value: Mapped[str] = mapped_column(String(255), nullable=False)


class Code(Base):
    """Table de référence / dictionnaire des codes KBO (`code.csv`)."""

    __tablename__ = "code"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    # Catégorie de code, ex. "JuridicalForm", "Nace2025", "Language", "TypeOfAddress"
    category: Mapped[str] = mapped_column(String(50), nullable=False, index=True)
    # Valeur du code, ex. "56111", "416", "1"
    code: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    # Langue du libellé : "FR", "NL", "DE", "EN"
    language: Mapped[str] = mapped_column(String(5), nullable=False)
    # Libellé lisible en clair
    description: Mapped[str] = mapped_column(Text, nullable=False)


def create_tables() -> None:
    """Crée toutes les tables dans la base SQLite si elles n'existent pas encore."""
    Base.metadata.create_all(bind=engine)


if __name__ == "__main__":
    create_tables()
    print(f"Tables créées avec succès dans {DB_PATH}")
