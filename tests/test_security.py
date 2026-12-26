"""Least privilege, password storage and SQL injection at the database level."""
import pytest

from conftest import PASSWORD

DENIED = {
    "public": ["select * from students", "select * from users", "select * from official_results"],
    "auth": ["select * from users", "select * from contacts"],
    "consultant": ["select password_hash from users", "select * from attempts", "update inquiries set status = 'dropped'",
                   "update inquiries set inquired_on = '2026-01-01'",
                   "insert into enrollments values (1, 1, '2027-01-01', 1, '2026-12-01')", "update students set hof_visible = true",
                   "update students set status = 'alumni'", "insert into classes values (1, '2027-01-01', 1, 3, 100, 5, null)"],
    "tutor": ["select * from contacts", "select * from contact_phones", "select * from inquiries",
              "update students set full_name = 'x'", "insert into attempts values (1, 1, curdate(), 0)",
              "delete from official_results", "delete from question_types", "select * from v_channel_conversion"],
    "admin": ["select password_hash from users", "select email_enc from contacts", "select * from contact_phones",
              "update users set is_active = false", "delete from inquiries", "drop table channels"],
}
ALLOWED = {
    "public": ["select * from v_hall_of_fame"],
    "consultant": ["select * from inquiries", "select * from contact_phones", "select * from v_class_roster"],
    "tutor": ["select * from v_type_progress", "select * from tests", "select * from official_results"],
    "admin": ["select * from v_channel_conversion", "select * from v_inquiry_stats", "select * from v_staff"],
}


@pytest.mark.parametrize("role", DENIED)
def test_denied(db, as_role, role):
    account = as_role(role)
    for sql in DENIED[role]:
        account.fails("denied", account.run, sql)
    for sql in ALLOWED.get(role, []):
        account.run(sql)


def test_procedures_belong_to_one_role(db, as_role):
    tutor, consultant = as_role("tutor"), as_role("consultant")
    tutor.fails("denied", tutor.call, "sp_claim_inquiry", db.w.inquiry, db.w.kp)
    consultant.fails("denied", consultant.call, "sp_assign_inquiry", db.w.inquiry, db.w.kp)
    consultant.fails("denied", consultant.call, "sp_create_user", "x", PASSWORD, True, None, None, 0)
    consultant.fails("denied", consultant.call, "sp_delete_inquiry", db.w.inquiry)
    consultant.call("sp_claim_inquiry", db.w.inquiry, db.w.kp)


def test_passwords_are_salted_hashes(db):
    stored = db.run("select password_hash, salt from users")
    assert len({h for h, _ in stored}) == len(stored) == len({s for _, s in stored})
    assert PASSWORD not in str(stored)
    assert db.one("select count(*) from users where password_hash = sha2(concat(salt, %s), 256)", (PASSWORD,)) == 4


def login(account, username, password):
    with account.conn.cursor() as cur:
        cur.callproc("sp_login", (username, password))
        return [r for result in cur.stored_results() for r in result.fetchall()]


def test_login(db, as_role):
    auth = as_role("auth")
    assert len(login(auth, "kp", PASSWORD)) == 1
    assert login(auth, "kp", "wrong-password") == []
    assert login(auth, "nobody", PASSWORD) == []
    db.run("delete from classes where tutor_id = %s", (db.w.ha,))
    db.call("sp_set_user_active", db.w.ha, False)
    assert login(auth, "ha", PASSWORD) == []


@pytest.mark.parametrize("text", ["' or '1'='1", "admin' -- ", "'; drop table users; -- "])
def test_injection_text_is_only_text(db, as_role, text):
    auth = as_role("auth")
    assert login(auth, text, text) == [] and login(auth, "admin", text) == []
    assert db.one("select count(*) from users") == 4
