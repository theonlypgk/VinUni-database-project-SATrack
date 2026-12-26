"""Activity 3: business rules in the triggers and stored procedures."""
import json
from datetime import date, timedelta

import pytest

from conftest import KEY, PASSWORD, add_class, inquiry, person


def enrolled(db, *people, phone=None, user=None, on=None):
    """Create an inquiry, take it to enrolled and return the new student ids."""
    user = user or db.w.kp
    number = phone or "09" + str(10000000 + db.one("select count(*) from inquiries"))
    item = inquiry(db, number)
    db.call("sp_claim_inquiry", item, user)
    db.call("sp_set_inquiry_status", item, user, "consulted")
    db.call("sp_enroll_inquiry", item, user, json.dumps(people or [person(db)]), on or date.today())
    return [r[0] for r in db.run("select student_id from students where inquiry_id = %s order by 1", (item,))]


def past_class(db, course=1, tutor=None, **kw):
    """A class that has started, with one student who enrolled in time."""
    add_class(db, course, db.w.past, tutor or db.w.kp, **kw)
    return enrolled(db, person(db, course=course, start=db.w.past), on=db.w.past - timedelta(days=5))[0]


def status(db, item):
    return db.one("select status from inquiries where inquiry_id = %s", (item,))


# Accounts ---------------------------------------------------------------------

def test_user_needs_a_role_and_a_password(db):
    db.fails("at least one role", db.call, "sp_create_user", "x_user", PASSWORD, False, None, None, 0)
    db.fails("8 characters", db.call, "sp_create_user", "x_user", "short", True, None, None, 0)
    assert db.one("select count(*) from users") == 4


def test_failed_user_creation_leaves_nothing_behind(db):
    db.fails("truncated", db.call, "sp_create_user", "x_user", PASSWORD, False, "physics", None, 0)
    assert db.one("select count(*) from users where username = 'x_user'") == 0


def test_roles_cannot_be_removed(db):
    db.fails("not removed", db.run, "delete from tutors where user_id = %s", (db.w.ha,))
    db.fails("not removed", db.run, "delete from consultants where user_id = %s", (db.w.minh,))
    db.fails("not removed", db.run, "update users set is_admin = false where user_id = %s", (db.w.admin,))


def test_deactivation_rules(db):
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.minh)
    db.fails("open inquiries first", db.call, "sp_set_user_active", db.w.minh, False)
    db.call("sp_assign_inquiry", db.w.inquiry, db.w.kp)
    db.call("sp_set_user_active", db.w.minh, False)
    db.fails("active consultant", db.call, "sp_assign_inquiry", db.w.inquiry, db.w.minh)
    db.fails("one active admin", db.call, "sp_set_user_active", db.w.admin, False)
    db.fails("unfinished classes to a colleague", db.call, "sp_set_user_active", db.w.ha, False)
    db.run("delete from classes where tutor_id = %s", (db.w.ha,))
    db.call("sp_set_user_active", db.w.ha, False)
    db.fails("tutor is not active", add_class, db, 3, db.w.start, db.w.ha)


def test_tutor_must_teach_the_subject(db):
    db.fails("does not teach", add_class, db, 3, db.w.start, db.w.kp)          # verbal tutor, math course
    db.fails("does not teach", db.run, "update classes set tutor_id = %s where course_id = 1", (db.w.ha,))
    db.run("update tutors set subject = 'both' where user_id = %s", (db.w.kp,))
    add_class(db, 3, db.w.start, db.w.kp)
    db.fails("unfinished class in the other subject", db.run,
             "update tutors set subject = 'verbal' where user_id = %s", (db.w.kp,))
    db.fails("subject is locked", db.run, "update courses set subject = 'math' where course_id = 1")


# Contacts and phone numbers -------------------------------------------------------

@pytest.mark.parametrize("typed", ["+84 912 345 678", "0912.345.678", "912345678", "(091) 234-5678"])
def test_same_number_reuses_the_contact(db, typed):
    second = inquiry(db, typed, None)
    assert db.one("select count(*) from contacts") == 1
    assert db.one("select contact_id from inquiries where inquiry_id = %s", (second,)) == 1
    assert db.one("select count(*) from contact_phones") == 1


def test_phone_rules(db):
    db.fails("10 digits", inquiry, db, "12345")
    db.fails("needs a name", inquiry, db, "0987654321", " ")
    other = inquiry(db, "0987654321", "Trần Văn Bình")
    contact = db.one("select contact_id from inquiries where inquiry_id = %s", (other,))
    db.fails("already belongs", db.call, "sp_add_phone", contact, "+84912345678", KEY)
    db.fails("at least one phone", db.run, "delete from contact_phones where contact_id = %s", (contact,))
    db.call("sp_add_phone", contact, "0911111111", KEY)
    db.run("delete from contact_phones where contact_id = %s limit 1", (contact,))


def test_phone_and_email_are_encrypted(db):
    phone, email = db.run("""select phone_enc, email_enc from contacts join contact_phones using (contact_id)""")[0]
    assert b"0912345678" not in bytes(phone) and b"lan@" not in bytes(email)
    assert db.one("select cast(aes_decrypt(phone_enc, %s) as char) from contact_phones", (KEY,)) == "0912345678"


# Inquiries --------------------------------------------------------------------------

def test_status_moves_forward_only(db):
    item, user = db.w.inquiry, db.w.kp
    db.fails("Only the consultant", db.call, "sp_set_inquiry_status", item, user, "consulted")
    db.call("sp_claim_inquiry", item, user)
    db.fails("not allowed", db.run, "update inquiries set status = 'enrolled' where inquiry_id = %s", (item,))
    db.call("sp_set_inquiry_status", item, user, "consulted")
    db.fails("only when a student", db.run, "update inquiries set status = 'enrolled' where inquiry_id = %s", (item,))
    db.fails("consulted or dropped", db.call, "sp_set_inquiry_status", item, user, "enrolled")
    db.fails("not allowed", db.run, "update inquiries set status = 'new' where inquiry_id = %s", (item,))
    db.call("sp_set_inquiry_status", item, user, "dropped")
    db.fails("not allowed", db.call, "sp_set_inquiry_status", item, user, "consulted")
    db.fails("open inquiry", db.call, "sp_assign_inquiry", item, db.w.minh)


def test_no_reply(db):
    item, user = db.w.inquiry, db.w.kp
    db.fails("Only the consultant in charge", db.call, "sp_close_unanswered", item, user)
    db.call("sp_claim_inquiry", item, user)
    db.fails("not allowed", db.call, "sp_set_inquiry_status", item, user, "dropped")
    db.run("update inquiries set inquired_on = curdate() - interval 13 day")
    db.fails("Wait 14 days", db.call, "sp_close_unanswered", item, user)
    db.run("update inquiries set inquired_on = curdate() - interval 14 day")
    db.call("sp_close_unanswered", item, user)
    assert db.run("select contact_id, channel_id, status from inquiries") == [(None, 1, "no_reply")]
    assert db.one("select count(*) from contacts") == db.one("select count(*) from contact_phones") == 0
    inquiry(db)                                            # the same person writes again
    assert db.one("select count(*) from contacts") == 1


def test_no_reply_keeps_a_contact_with_other_inquiries(db):
    late = inquiry(db, days_ago=20)
    db.call("sp_claim_inquiry", late, db.w.kp)
    db.call("sp_close_unanswered", late, db.w.kp)
    assert db.one("select contact_id from inquiries where inquiry_id = %s", (late,)) == 1
    assert db.one("select count(*) from contacts") == 1    # the first inquiry is still open
    db.run("update inquiries set inquired_on = curdate() - interval 15 day where inquiry_id = %s", (db.w.inquiry,))
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.kp)
    db.call("sp_close_unanswered", db.w.inquiry, db.w.kp)  # never replied to either inquiry
    assert db.one("select count(*) from contacts") == 0
    assert db.one("select count(*) from inquiries where status = 'no_reply' and contact_id is null") == 2


def test_claim_rules(db):
    db.call("sp_claim_inquiry", db.w.inquiry, db.w.kp)
    db.fails("no longer in the queue", db.call, "sp_claim_inquiry", db.w.inquiry, db.w.minh)
    db.fails("active consultant", db.call, "sp_claim_inquiry", inquiry(db, "0900000001"), db.w.ha)
    db.fails("Only the consultant", db.call, "sp_set_inquiry_status", db.w.inquiry, db.w.minh, "consulted")
    for n in (2, 3):
        db.call("sp_claim_inquiry", inquiry(db, f"090000000{n}"), db.w.minh)
    extra = inquiry(db, "0900000004")
    db.fails("maximum number", db.call, "sp_claim_inquiry", extra, db.w.minh)
    db.fails("maximum number", db.call, "sp_assign_inquiry", extra, db.w.minh)


def test_delete_inquiry(db):
    second = inquiry(db, "0912345678")
    db.call("sp_delete_inquiry", second)
    assert db.one("select count(*) from contacts") == 1
    db.call("sp_delete_inquiry", db.w.inquiry)
    assert db.one("select count(*) from contacts") == 0
    assert db.one("select count(*) from contact_phones") == 0
    student, = enrolled(db)
    db.fails("led to a student", db.call, "sp_delete_inquiry",
             db.one("select inquiry_id from students where student_id = %s", (student,)))


# Enrollment ----------------------------------------------------------------------------

def test_siblings_enroll_together(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo", course=4))
    assert db.one("select status from inquiries order by inquiry_id desc limit 1") == "enrolled"
    assert db.one("select count(*) from enrollments where student_id in (%s, %s)", (a, b)) == 2


def test_enrollment_is_all_or_nothing(db):
    enrolled(db, person(db, course=4))                     # the private class is now full
    item = inquiry(db, "0977777777")
    db.call("sp_claim_inquiry", item, db.w.kp)
    db.call("sp_set_inquiry_status", item, db.w.kp, "consulted")
    people = json.dumps([person(db, "An"), person(db, "Bảo", course=4)])
    db.fails("class is full", db.call, "sp_enroll_inquiry", item, db.w.kp, people, date.today())
    assert db.one("select count(*) from students") == 1 and status(db, item) == "consulted"


def test_enrollment_needs_a_consulted_inquiry(db):
    data = json.dumps([person(db)])
    db.fails("consulted inquiry", db.call, "sp_enroll_inquiry", db.w.inquiry, db.w.kp, data, date.today())
    db.fails("at least one student", db.call, "sp_enroll_inquiry", db.w.inquiry, db.w.kp, "[]", date.today())
    db.fails("consulted inquiry", db.run,
             "insert into students (inquiry_id, full_name, grad_year) values (%s, 'X', 2028)", (db.w.inquiry,))


def test_two_private_classes_on_one_day(db):
    add_class(db, 4, db.w.start, db.w.kp, section=2, seats=1)
    enrolled(db, person(db, "An", course=4), person(db, "Bảo", course=4, section=2))
    assert db.one("select sum(seats_left) from v_class_roster where course_id = 4") == 0
    db.fails("exactly one seat", add_class, db, 4, db.w.start, db.w.kp, 3, 9_000_000, 2)
    db.fails("exactly one seat", db.run, "update classes set max_size = 2 where course_id = 4")


def test_math_and_verbal_are_two_enrollments(db):
    add_class(db, 3, db.w.start, db.w.ha, fee=6_000_000)
    both = person(db)
    both["classes"] += person(db, course=3)["classes"]
    student, = enrolled(db, both)
    assert db.one("select count(*) from enrollments where student_id = %s", (student,)) == 2
    assert db.one("select sum(revenue) from v_channel_course_sales") == 11_000_000
    db.fails("at least one class", enrolled, db, person(db, classes=[]))


def test_capacity_and_removal(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo"))
    c, = enrolled(db, person(db, "Chi", course=4))
    slot = (1, db.w.start, 1)
    db.fails("class is full", db.call, "sp_enroll_existing", c, *slot, date.today())
    db.fails("max_size is below", db.run, "update classes set max_size = 1 where course_id = 1")
    db.fails("fee is locked", db.run, "update classes set fee = 1 where course_id = 1")
    db.call("sp_remove_student", a, *slot)
    db.fails("not in this class", db.call, "sp_remove_student", a, *slot)
    db.call("sp_enroll_existing", c, *slot, date.today())
    db.fails("class is full", db.call, "sp_enroll_existing", a, *slot, date.today())
    db.run("update classes set max_size = 5 where course_id = 1")
    db.fails("already in this class", db.call, "sp_enroll_existing", b, *slot, date.today())


def test_a_started_class_is_closed(db):
    student = past_class(db)
    other, = enrolled(db)
    db.fails("already started", db.call, "sp_enroll_existing", other, 1, db.w.past, 1, date.today())
    db.fails("already started", db.call, "sp_enroll_existing", other, 1, db.w.past, 1, db.w.past)
    db.fails("stays on its list", db.call, "sp_remove_student", student, 1, db.w.past, 1)
    db.fails("not edited", db.run, "update enrollments set enrolled_on = '2020-01-01'")


def test_alumni_when_the_last_class_ends(db):
    student = past_class(db)
    slot, read = (1, db.w.past, 1), lambda: db.one("select status from students where student_id = %s", (student,))
    db.call("sp_enroll_existing", student, 1, db.w.start, 1, date.today())
    db.fails("tutor of the class or an admin", db.call, "sp_end_class", db.w.ha, *slot, date.today())
    db.fails("between its start date and today", db.call, "sp_end_class", db.w.kp, 1, db.w.start, 1, date.today())
    db.call("sp_end_class", db.w.kp, *slot, date.today())
    assert read() == "active"                              # another class is still to come
    db.fails("has ended", db.call, "sp_end_class", db.w.admin, *slot, date.today())
    db.call("sp_remove_student", student, 1, db.w.start, 1)
    assert read() == "alumni"
    before = db.one("select count(*) from inquiries")
    db.call("sp_enroll_existing", student, 1, db.w.start, 1, date.today())
    assert read() == "active" and db.one("select count(*) from inquiries") == before


def test_admin_can_end_a_class(db):
    student = past_class(db)
    db.call("sp_end_class", db.w.admin, 1, db.w.past, 1, date.today())
    assert db.one("select status from students where student_id = %s", (student,)) == "alumni"


# Practice and reports ---------------------------------------------------------------------

def test_tutor_records_only_own_students(db):
    student, day = past_class(db), date.today()
    db.run("insert into tests (type_id, test_name, num_questions) values (14, 'Algebra drill', 10)")
    db.fails("do not teach this student", db.call, "sp_record_attempt", db.w.ha, student, 1, day, 2)
    db.fails("this subject", db.call, "sp_record_attempt", db.w.kp, student, 3, day, 2)      # math set, verbal class
    db.fails("do not teach", db.call, "sp_record_result", db.w.ha, student, None, day, 700, 700)
    db.call("sp_record_attempt", db.w.kp, student, 1, day, 2)
    db.fails("already recorded", db.call, "sp_record_attempt", db.w.kp, student, 1, day, 0)
    db.fails("do not teach", db.call, "sp_correct_attempt", db.w.ha, student, 1, 0)
    db.call("sp_correct_attempt", db.w.kp, student, 1, 3)
    assert db.one("select wrong_count from attempts") == 3
    db.call("sp_end_class", db.w.kp, 1, db.w.past, 1, day)
    db.call("sp_record_result", db.w.kp, student, None, day, 700, 720)                       # after the class
    db.call("sp_record_result", db.w.kp, student, "PT4", day, 650, 700)
    db.call("sp_delete_result", db.w.kp, student, "PT4", day)
    assert db.one("select count(*) from official_results") == 1 and db.one("select count(*) from mock_results") == 0


def test_private_class_follows_the_subject_of_its_tutor(db):
    student, = enrolled(db, person(db, course=4))
    db.run("insert into tests (type_id, test_name, num_questions) values (14, 'Algebra drill', 10)")
    db.call("sp_record_attempt", db.w.ha, student, 3, date.today(), 2)                        # math tutor
    db.fails("this subject", db.call, "sp_record_attempt", db.w.ha, student, 1, date.today(), 2)
    db.run("update tutors set subject = 'both' where user_id = %s", (db.w.ha,))
    db.call("sp_record_attempt", db.w.ha, student, 1, date.today(), 2)


def test_used_practice_set_is_locked(db):
    student, = enrolled(db)
    db.run("update tests set num_questions = 12 where test_id = 1")
    db.run("insert into attempts values (%s, 1, '2026-12-01', 4)", (student,))
    db.fails("locked", db.run, "update tests set num_questions = 3 where test_id = 1")
    db.fails("above the number", db.run, "update attempts set wrong_count = 13")
    db.run("update tests set test_name = 'WIC drill one' where test_id = 1")


def test_progress_view(db):
    student, = enrolled(db)
    db.run("insert into tests (type_id, test_name, num_questions) values (1, 'WIC drill 2', 8)")
    db.run("""insert into attempts values (%s, 1, '2026-12-01', 4), (%s, 3, '2026-12-08', 1),
              (%s, 2, '2026-12-09', 5)""", (student,) * 3)
    found = db.run("select error_rate, change_from_prev from v_type_progress order by taken_on")
    assert [tuple(None if v is None else float(v) for v in r) for r in found] == [(0.4, None), (0.125, -0.275)]
    assert db.run("select type_name, drills, weakness_rank from v_type_weakness") == [("Words in Context", 2, 1)]


def test_hall_of_fame(db):
    a, b = enrolled(db, person(db, "An"), person(db, "Bảo", hof_consent=0))
    db.run("""insert into official_results values (%s, '2026-10-03', 720, 770), (%s, '2026-12-05', 750, 760),
              (%s, '2026-12-05', 800, 800)""", (a, a, b))
    assert db.run("select * from v_hall_of_fame") == []                    # the admin has not chosen yet
    db.fails("has not agreed", db.run, "update students set hof_visible = true where student_id = %s", (b,))
    db.run("update students set hof_visible = true where student_id = %s", (a,))
    assert db.run("select * from v_hall_of_fame") == [("An", 1520, date(2026, 12, 1))]
    db.run("update students set hof_consent = false where student_id = %s", (a,))
    assert db.run("select * from v_hall_of_fame") == []


def test_channel_views(db):
    enrolled(db)
    late = inquiry(db, "0900000009", days_ago=20)
    db.call("sp_claim_inquiry", late, db.w.kp)
    db.call("sp_close_unanswered", late, db.w.kp)
    db.run("update inquiries set channel_id = 5 where inquiry_id = %s", (db.w.inquiry,))
    rates = {r[0]: r[1:] for r in db.run(
        "select channel_name, inquiries, no_reply, enrolled, pct_of_all, pct_of_replied from v_channel_conversion")}
    assert [float(v) for v in rates["Facebook Ads"]] == [2, 1, 1, 50, 100]
    assert float(rates["Referral"][3]) == 0 and rates["TikTok Ads"][3] is None
    assert rates["Referral"][4] is None    # its only inquiry has no answer yet
    assert db.run("select * from v_channel_course_sales") == [("Facebook Ads", "SAT Foundation", "verbal", 1, 5_000_000)]
    assert db.one("select sum(inquiries) from v_inquiry_stats where grain = 'year'") == 3
    assert db.run("select new_students, running_total from v_new_students_monthly") == [(1, 1)]
