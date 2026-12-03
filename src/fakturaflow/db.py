"""Database med SQLAlchemy 2.0.

Dubletter: (cvr, fakturanummer) er kun unik for ORIGINALER. En dublet gemmes
med dublet_af_id, der peger på originalen, og den unikke indeksering gælder
kun rækker, hvor dublet_af_id er tom (et "partial unique index"). Databasen
garanterer altså stadig, at der kun er én original pr. faktura, mens en
dublet kan gemmes til gennemsyn i stedet for at crashe.
"""

import os
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import (JSON, DateTime, Engine, ForeignKey, Index, Numeric, String,
                        create_engine, func, select, text)
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship

STANDARD_DATABASE_URL = "sqlite:///data/fakturaflow.db"


class Base(DeclarativeBase):
    pass


class FakturaDB(Base):
    __tablename__ = "fakturaer"

    id: Mapped[int] = mapped_column(primary_key=True)
    filnavn: Mapped[str] = mapped_column(String(255))

    # De 7 felter fra udtrækket
    leverandoer: Mapped[str] = mapped_column(String(255))
    cvr: Mapped[str] = mapped_column(String(8))
    fakturanummer: Mapped[str] = mapped_column(String(100))
    dato: Mapped[date] = mapped_column()
    beloeb_ex_moms: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    moms: Mapped[Decimal] = mapped_column(Numeric(14, 2))
    total: Mapped[Decimal] = mapped_column(Numeric(14, 2))

    sikkerhed: Mapped[float]
    status: Mapped[str] = mapped_column(String(20))
    dublet_af_id: Mapped[int | None] = mapped_column(ForeignKey("fakturaer.id"))

    # Metadata fra API-kaldet
    model: Mapped[str] = mapped_column(String(100))
    input_tokens: Mapped[int]
    output_tokens: Mapped[int]
    pris_usd: Mapped[float]
    varighed_s: Mapped[float]
    raa_svar: Mapped[dict] = mapped_column(JSON)  # værktøjskaldets input før validering
    oprettet: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    fund: Mapped[list["ValideringsfundDB"]] = relationship(
        back_populates="faktura", cascade="all, delete-orphan")

    __table_args__ = (
        Index("uq_original_cvr_fakturanummer", "cvr", "fakturanummer", unique=True,
              sqlite_where=text("dublet_af_id IS NULL"),
              postgresql_where=text("dublet_af_id IS NULL")),
    )


class ValideringsfundDB(Base):
    __tablename__ = "valideringsfund"

    id: Mapped[int] = mapped_column(primary_key=True)
    faktura_id: Mapped[int] = mapped_column(ForeignKey("fakturaer.id"))
    kode: Mapped[str] = mapped_column(String(50))
    alvorlighed: Mapped[str] = mapped_column(String(20))
    besked: Mapped[str] = mapped_column(String(500))

    faktura: Mapped[FakturaDB] = relationship(back_populates="fund")


def get_engine(url: str | None = None) -> Engine:
    """Opretter forbindelsen og tabellerne (hvis de ikke findes)."""
    load_dotenv()
    url = url or os.getenv("DATABASE_URL", STANDARD_DATABASE_URL)
    if url.startswith("sqlite:///"):
        Path(url.removeprefix("sqlite:///")).parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(url)
    Base.metadata.create_all(engine)
    return engine


def find_original(session: Session, cvr: str, fakturanummer: str) -> FakturaDB | None:
    return session.scalar(select(FakturaDB).where(
        FakturaDB.cvr == cvr,
        FakturaDB.fakturanummer == fakturanummer,
        FakturaDB.dublet_af_id.is_(None),
    ))
