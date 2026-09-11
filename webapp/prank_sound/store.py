"""Private sound lists. The owner row serializes initialization and all mutations."""

from contextlib import contextmanager
import threading
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from . import schema

MAX_SOUNDS = 40
MAX_RECORDING_BYTES = 5 * 1024 * 1024
MAX_RECORDING_SECONDS = 30
DEFAULTS = (
    ("fart", "Fart"),
)
_locks = tuple(threading.RLock() for _ in range(64))
_public_columns = tuple(
    col for col in schema.sounds.c if col.name not in {"audio", "mime"}
)


class InvalidInput(Exception):
    pass


class MissingSound(Exception):
    pass


class SoundLimit(Exception):
    pass


def available():
    engine = schema.ensure_schema()
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return True


@contextmanager
def _owner(owner):
    engine = schema.ensure_schema()
    # SQLite has no FOR UPDATE; striped locks also bound process-side lock memory.
    with _locks[hash(owner) % len(_locks)], engine.begin() as connection:
        insert = sqlite_insert if engine.dialect.name == "sqlite" else pg_insert
        connection.execute(insert(schema.users).values(
            owner_sub=owner, initialized=False,
        ).on_conflict_do_nothing(index_elements=["owner_sub"]))
        initialized = connection.execute(
            select(schema.users.c.initialized)
            .where(schema.users.c.owner_sub == owner).with_for_update()
        ).scalar_one()
        if not initialized:
            connection.execute(schema.sounds.insert(), [
                dict(owner_sub=owner, id=key, name=name, kind="builtin",
                     builtin=key, position=position)
                for position, (key, name) in enumerate(DEFAULTS)
            ])
            connection.execute(schema.users.update().where(
                schema.users.c.owner_sub == owner,
            ).values(initialized=True))
        yield connection


def _where(owner, sound_id):
    return (schema.sounds.c.owner_sub == owner) & (schema.sounds.c.id == sound_id)


def _get(connection, owner, sound_id):
    row = connection.execute(select(*_public_columns).where(
        _where(owner, sound_id),
    )).mappings().first()
    if row is None:
        raise MissingSound()
    return dict(row)


def list_sounds(owner):
    with _owner(owner) as connection:
        return [dict(row) for row in connection.execute(
            select(*_public_columns).where(schema.sounds.c.owner_sub == owner)
            .order_by(schema.sounds.c.position, schema.sounds.c.id)
        ).mappings()]


def get_sound(owner, sound_id):
    with _owner(owner) as connection:
        return _get(connection, owner, sound_id)


def create_sound(owner, values):
    with _owner(owner) as connection:
        count, position = connection.execute(select(
            func.count(), func.max(schema.sounds.c.position),
        ).where(schema.sounds.c.owner_sub == owner)).one()
        if count >= MAX_SOUNDS:
            raise SoundLimit()
        sound_id = uuid.uuid4().hex
        connection.execute(schema.sounds.insert().values(
            **values, owner_sub=owner, id=sound_id, position=(position or 0) + 1,
        ))
        return _get(connection, owner, sound_id)


def update_sound(owner, sound_id, values):
    with _owner(owner) as connection:
        _get(connection, owner, sound_id)
        connection.execute(schema.sounds.update().where(
            _where(owner, sound_id),
        ).values(**values))
        return _get(connection, owner, sound_id)


def delete_sound(owner, sound_id):
    with _owner(owner) as connection:
        _get(connection, owner, sound_id)
        connection.execute(schema.sounds.delete().where(_where(owner, sound_id)))


def get_audio(owner, sound_id):
    engine = schema.ensure_schema()
    with engine.connect() as connection:
        row = connection.execute(select(
            schema.sounds.c.audio, schema.sounds.c.mime,
        ).where(_where(owner, sound_id) & (schema.sounds.c.kind == "recording"))
        ).first()
        if row is None or not row.audio:
            raise MissingSound()
        return row.audio, row.mime


def reorder_sounds(owner, sound_ids):
    with _owner(owner) as connection:
        rows = connection.execute(
            select(schema.sounds.c.id).where(schema.sounds.c.owner_sub == owner)
        ).scalars().all()
        existing_ids = set(rows)
        if set(sound_ids) != existing_ids or len(sound_ids) != len(existing_ids):
            raise InvalidInput("Sound IDs must match existing sounds.")
        for pos, sound_id in enumerate(sound_ids):
            connection.execute(
                schema.sounds.update().where(_where(owner, sound_id)).values(position=pos)
            )
        return [dict(row) for row in connection.execute(
            select(*_public_columns).where(schema.sounds.c.owner_sub == owner)
            .order_by(schema.sounds.c.position, schema.sounds.c.id)
        ).mappings()]
