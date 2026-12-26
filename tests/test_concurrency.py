"""Two sessions at the same moment must not break a rule."""
import json
import threading
from datetime import date

import mysql.connector

from common import root_connection
from conftest import add_class, inquiry, person
from test_procedures import enrolled


def race(*calls):
    """Run every (procedure, args) at once and return the error text, or None, of each."""
    barrier, results = threading.Barrier(len(calls)), [None] * len(calls)

    def work(i, name, args):
        conn = root_connection(autocommit=True)
        cur = conn.cursor()
        barrier.wait()
        try:
            cur.callproc(name, args)
        except mysql.connector.Error as error:
            results[i] = error.msg
        conn.close()
    threads = [threading.Thread(target=work, args=(i, *c)) for i, c in enumerate(calls)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    return results


def test_two_consultants_claim_one_inquiry(db):
    for n in range(10):
        item = inquiry(db, f"09000001{n:02}")
        results = race(("sp_claim_inquiry", (item, db.w.kp)), ("sp_claim_inquiry", (item, db.w.minh)))
        assert results.count(None) == 1
        db.call("sp_delete_inquiry", item)


def test_cap_holds_when_claims_overlap(db):
    items = [inquiry(db, f"09000002{n:02}") for n in range(6)]
    race(*[("sp_claim_inquiry", (i, db.w.minh)) for i in items])
    assert db.one("select count(*) from inquiries where assigned_to = %s", (db.w.minh,)) == 2


def test_last_seat(db):
    students = []
    for n in range(2, 6):
        add_class(db, 4, db.w.start, db.w.kp, section=n, seats=1)
        students += enrolled(db, person(db, f"S{n}", course=4, section=n))
    results = race(*[("sp_enroll_existing", (s, 1, db.w.start, 1, date.today())) for s in students])
    assert results.count(None) == 2
    assert db.one("select seats_left from v_class_roster where course_id = 1") == 0


def test_two_admins_cannot_deactivate_each_other(db):
    second = db.call("sp_create_user", "admin2", "Test-password-1", True, None, None, 0)[5]
    race(("sp_set_user_active", (db.w.admin, False)), ("sp_set_user_active", (second, False)))
    assert db.one("select count(*) from users where is_admin and is_active") == 1
