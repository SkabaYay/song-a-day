import datetime

from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import CheckConstraint, ForeignKey, MetaData, Uuid, event
from sqlalchemy.orm import (
    DeclarativeBase,
    Mapped,
    Session,
    mapped_column,
    relationship,
)

from songaday.matching import matching_key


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
    __table_args__ = (
        CheckConstraint(r"title ~ '\S'", name="title_not_blank"),
        CheckConstraint(r"artist ~ '\S'", name="artist_not_blank"),
    )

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
    # Set below whenever a Song is saved through the session. Never set it
    # yourself, and don't use the session's bulk_* methods or the bare table for
    # Songs: they skip that step, and nothing here stops them.
    matching_key: Mapped[str] = mapped_column(unique=True)


@event.listens_for(Song, "before_insert")
@event.listens_for(Song, "before_update")
def set_matching_key(_mapper, _connection, song):
    # Postgres refuses a missing title or artist, so leave that to it.
    if song.title is not None and song.artist is not None:
        song.matching_key = matching_key(song.title, song.artist)


@event.listens_for(Session, "do_orm_execute")
def refuse_bulk_song_changes(execution):
    # These skip the step above, which could leave a Song with the wrong key.
    changes = execution.is_insert or execution.is_update
    if changes and execution.bind_mapper is Song.__mapper__:
        raise RuntimeError(
            "Save Songs one at a time, so that each matching key is set."
        )


class DailyPick(db.Model):
    """The one song for a UTC date, with its details as they were when picked."""

    __tablename__ = "daily_picks"
    __table_args__ = (
        CheckConstraint(
            "popularity_label IN ('Popular', 'Moderate', 'Niche')",
            name="popularity_label_known",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    date: Mapped[datetime.date] = mapped_column(unique=True)
    song_id: Mapped[int] = mapped_column(ForeignKey(Song.id), unique=True)
    genre: Mapped[str]
    popularity_label: Mapped[str]
    listener_count: Mapped[int]

    song: Mapped[Song] = relationship()
