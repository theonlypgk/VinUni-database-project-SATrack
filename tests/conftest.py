"""Tests rebuild the satrack database, then restore the sample data at the end."""
import os
import sys
from datetime import date, timedelta
from pathlib import Path

import mysql.connector
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "scripts")]

import generate_data  # noqa: E402
import setup_db  # noqa: E402
from common import role_connection, root_connection, setting  # noqa: E402

PASSWORD = "Test-password-1"
KEY = setting("AES_KEY")


class Database:
    """Small helper around one connection."""

    def __init__(self, conn):
        self.conn = conn
        conn.autocommit = True

    def run(self, sql, params=()):
        with self.conn.cursor() as cur:
            cur.execute(sql, params)
            return cur.fetchall() if cur.with_rows else cur.rowcount

    def one(self, sql, params=()):
        return self.run(sql, params)[0][0]

    def call(self, name, *args):
        with self.conn.cursor() as cur:
            result = cur.callproc(name, args)
            return result

    def fails(self, text, action, *args):
        """The action must be refused with an error that contains `text`."""
        with pytest.raises(mysql.connector.Error) as error:
            action(*args)
        assert text.lower() in str(error.value).lower()
        self.conn.rollback()


class World:
    """Ids of a small data set that the tests share."""


@pytest.fixture(scope="session", autouse=True)
def restore_sample_data():
    yield
    if "SKIP_RESTORE" in os.environ:
        return
    setup_db.main()
    conn = root_connection()
    generate_data.Generator(conn, 1).run()
    conn.close()


@pytest.fixture()
def db():
    """A fresh database with staff, two classes that start soon, two sets and one inquiry."""
    setup_db.main()
    base = Database(root_connection())
    w = World()
    create = lambda *a: base.call("sp_create_user", *a, 0)[5]  # noqa: E731
    w.admin = create("admin", PASSWORD, True, None, None)
    w.minh = create("minh", PASSWORD, False, None, 2)
    w.kp = create("kp", PASSWORD, False, "verbal", 5)
    w.ha = create("ha", PASSWORD, False, "math", None)
    w.start, w.past = date.today() + timedelta(days=10), date.today() - timedelta(days=60)
    add_class(base, 1, w.start, w.kp, seats=2)
    add_class(base, 4, w.start, w.ha, fee=9_000_000, seats=1)
    base.run("insert into tests (type_id, test_name, num_questions) values (1, 'WIC drill 1', 10), (11, 'R59 set A', 5)")
    w.inquiry = inquiry(base)
    base.w = w
    yield base
    base.conn.close()


def add_class(db, course, start, tutor, section=1, fee=5_000_000, seats=5):
    db.run("insert into classes values (%s, %s, %s, %s, %s, %s, null)", (course, start, section, tutor, fee, seats))


def inquiry(db, phone="0912345678", name="Nguyễn Thị Lan", days_ago=0):
    return db.call("sp_create_inquiry", name, phone, "lan@example.com", 1,
                   date.today() - timedelta(days=days_ago), KEY, 0, 0)[6]


def person(db, name="Nguyễn An", course=1, section=1, start=None, **extra):
    chosen = {"course_id": course, "start_date": (start or db.w.start).isoformat(), "section_no": section}
    return {"full_name": name, "grad_year": 2028, "target_score": 1400, "hof_consent": 1,
            "classes": [chosen], **extra}


@pytest.fixture()
def as_role():
    opened = []

    def connect(role):
        opened.append(role_connection(role))
        return Database(opened[-1])
    yield connect
    for conn in opened:
        conn.close()
