"""Declared ``VARCHAR`` lengths hold on SQLite too, not only PG/MySQL.

SQLite ignores the length in ``VARCHAR(n)``, so a 129-char collection name
or a 65-char checksum stored silently there while PostgreSQL/MySQL reject
the identical row at flush: the same writer converges on one backend and
fails on another, and the merge path copies source primary keys verbatim.
The bounds below are the schema's own declared lengths, enforced in
``CHECK`` so the bound is a database invariant on every backend.  Existing
rows are validated by the rebuild/``ADD CONSTRAINT`` migration, which
refuses overlong legacy rows instead of blessing them.
"""

import unittest

from sqlalchemy.exc import IntegrityError
from sqlmodel import Session, SQLModel, text

from resembl.database import create_db_engine
from resembl.models import AppMeta, Collection, LSHBucket, Snippet


class TestDeclaredLengthChecks(unittest.TestCase):
    """Overlong keys are rejected at the declared ``VARCHAR`` length."""

    def test_overlong_keys_are_rejected(self):
        """Each declared length rejects one char past it and accepts the bound."""
        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Snippet(checksum="a" * 64, names="[]", code="ret", minhash=b"x", tags="[]"))
            session.commit()
            attempts = (
                lambda: Collection(name="x" * 129, description="d"),
                lambda: Snippet(
                    checksum="b" * 64,
                    names="[]",
                    code="ret",
                    minhash=b"x",
                    tags="[]",
                    collection="x" * 129,
                ),
                lambda: LSHBucket(band=0, bucket="ab" * 320 + "a", checksum="a" * 64),
                lambda: AppMeta(key="k" * 65, value="v"),
            )
            for make in attempts:
                session.add(make())
                with self.assertRaises(IntegrityError):
                    session.commit()
                session.rollback()
            # At the bound exactly: still accepted. Every bound in the
            # overlong attempts above needs its at-bound accept, or a
            # CHECK off by one the wrong way (``<= 641`` for a 640
            # column) passes: the 642-char bucket attempt refused even
            # a 641 bound, and no attempt here pinned 640/64 at all.
            session.add(Collection(name="x" * 128, description="d"))
            session.add(LSHBucket(band=0, bucket="ab" * 320, checksum="a" * 64))
            session.add(AppMeta(key="k" * 64, value="v"))
            session.commit()
        engine.dispose()

    def test_overlong_child_checksums_are_rejected_without_fk(self):
        """Child checksum bounds hold even where the FK does not (DuckDB shape).

        With ``foreign_keys`` off the parent lookup cannot mask the length
        check, so the ``CHECK`` alone must refuse a 65-char child key.
        """
        engine = create_db_engine("sqlite:///:memory:")
        SQLModel.metadata.create_all(engine)
        with engine.begin() as conn:
            conn.execute(text("PRAGMA foreign_keys=OFF"))
            with self.assertRaises(IntegrityError):
                conn.execute(
                    text(
                        "INSERT INTO snippetversion "
                        "(id, snippet_checksum, code, minhash, created_at) VALUES "
                        "(1, :c, 'ret', x'01', '2024-01-01T00:00:00Z')"
                    ),
                    {"c": "c" * 65},
                )
            with self.assertRaises(IntegrityError):
                conn.execute(
                    text("INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (0, 'ab', :c)"),
                    {"c": "d" * 65},
                )
            # At the bound exactly: still accepted (pins ``<= 64``, so a
            # ``<= 63`` child CHECK cannot pass by refusal alone).
            conn.execute(
                text(
                    "INSERT INTO snippetversion "
                    "(id, snippet_checksum, code, minhash, created_at) VALUES "
                    "(1, :c, 'ret', x'01', '2024-01-01T00:00:00Z')"
                ),
                {"c": "c" * 64},
            )
            conn.execute(
                text("INSERT INTO lsh_bucket (band, bucket, checksum) VALUES (0, 'ab', :c)"),
                {"c": "d" * 64},
            )
        engine.dispose()


if __name__ == "__main__":
    unittest.main()
