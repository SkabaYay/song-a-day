from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import MetaData, Uuid
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


class Base(DeclarativeBase):
    # Predictable names let later migrations change or drop a constraint.
    metadata = MetaData(
        naming_convention={
            "ix": "ix_%(table_name)s_%(column_0_N_name)s",
            "uq": "uq_%(table_name)s_%(column_0_N_name)s",
            "ck": "ck_%(table_name)s_%(constraint_name)s",
            "fk": "fk_%(table_name)s_%(column_0_N_name)s",
            "pk": "pk_%(table_name)s",
        }
    )


db = SQLAlchemy(model_class=Base)


class Song(db.Model):
    """A song chosen for a daily pick. Every row counts as used: see ADR-0001."""

    __tablename__ = "songs"

    id: Mapped[int] = mapped_column(primary_key=True)
    recording_mbid: Mapped[str] = mapped_column(Uuid(as_uuid=False), unique=True)
    title: Mapped[str]
    artist: Mapped[str]
    album: Mapped[str | None]
    year: Mapped[int | None]
    cover_release_mbid: Mapped[str | None] = mapped_column(Uuid(as_uuid=False))
    apple_url: Mapped[str | None]
    clip_url: Mapped[str | None]
    # None means unknown, which is not the same as "not explicit".
    explicit: Mapped[bool | None]
