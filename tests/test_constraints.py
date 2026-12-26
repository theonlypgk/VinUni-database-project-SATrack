"""Activity 3: every constraint and foreign key refuses bad data."""
import pytest


@pytest.fixture()
def student(db):
    from test_procedures import enrolled
    return enrolled(db)[0]


BAD_ROWS = [
    ("duplicate channel, other case", "Duplicate", "insert into channels (channel_name, channel_type) values ('FACEBOOK ads', 'paid')"),
    ("channel type", "truncated", "insert into channels (channel_name, channel_type) values ('Radio', 'free')"),
    ("duplicate username", "Duplicate", "insert into users (username, password_hash, salt) values ('KP', 'x', 'y')"),
    ("tutor without user", "foreign key", "insert into tutors values (999, 'math')"),
    ("consultant cap", "ck_consultants_cap", "insert into consultants values (4, 0)"),
    ("inquiry channel", "foreign key", "insert into inquiries (contact_id, channel_id, inquired_on) values (1, 99, curdate())"),
    ("inquiry contact", "foreign key", "insert into inquiries (contact_id, channel_id, inquired_on) values (99, 1, curdate())"),
    ("consulted without consultant", "ck_inq_assigned", "update inquiries set status = 'consulted'"),
    ("tutor-only user as consultant", "foreign key", "update inquiries set assigned_to = 4"),
    ("negative fee", "ck_classes_fee", "insert into classes values (1, '2026-05-01', 1, 3, -1, 5, null)"),
    ("class without seats", "ck_classes_size", "insert into classes values (1, '2026-05-01', 1, 3, 100, 0, null)"),
    ("class section 0", "ck_classes_section", "insert into classes values (1, '2026-05-01', 0, 3, 100, 5, null)"),
    ("class ends before it starts", "ck_classes_end", "insert into classes values (1, '2026-05-01', 1, 3, 100, 5, '2026-04-01')"),
    ("class taught by a non-tutor", "does not teach", "insert into classes values (1, '2026-05-01', 1, 2, 100, 5, null)"),
    ("inquiry without contact", "ck_inq_contact", "insert into inquiries (channel_id, inquired_on) values (1, curdate())"),
    ("same class twice", "Duplicate", "insert into classes select * from classes limit 1"),
    ("duplicate question type", "Duplicate", "insert into question_types (section, type_name, category) values ('verbal', 'Transitions', 'single')"),
    ("empty practice set", "ck_tests_num", "insert into tests (type_id, test_name, num_questions) values (1, 'x', 0)"),
    ("channel in use", "foreign key", "delete from channels where channel_id = 1"),
    ("course in use", "foreign key", "delete from courses where course_id = 1"),
    ("contact in use", "foreign key", "delete from contacts where contact_id = 1"),
]


@pytest.mark.parametrize("name, message, sql", BAD_ROWS, ids=[r[0] for r in BAD_ROWS])
def test_bad_row_is_refused(db, name, message, sql):
    db.fails(message, db.run, sql)


STUDENT_ROWS = [
    ("negative wrong_count", "ck_att_wrong", "insert into attempts values ({s}, 1, curdate(), -1)"),
    ("wrong_count above size", "above the number", "insert into attempts values ({s}, 1, curdate(), 11)"),
    ("unknown practice set", "foreign key", "insert into attempts values ({s}, 99, curdate(), 1)"),
    ("score not in tens", "ck_official_rw", "insert into official_results values ({s}, '2026-12-05', 705, 700)"),
    ("score above 800", "ck_mock_math", "insert into mock_results values ({s}, 'PT4', '2026-12-05', 700, 810)"),
    ("score below 200", "ck_official_math", "insert into official_results values ({s}, '2026-12-05', 700, 190)"),
    ("target not in tens", "ck_students_target", "update students set target_score = 1405 where student_id = {s}"),
    ("graduation year", "ck_students_grad", "update students set grad_year = 1999 where student_id = {s}"),
    ("student in use", "foreign key", "delete from students where student_id = {s}"),
    ("class in use", "foreign key", "delete from classes where course_id = 1"),
]


@pytest.mark.parametrize("name, message, sql", STUDENT_ROWS, ids=[r[0] for r in STUDENT_ROWS])
def test_bad_student_row_is_refused(db, student, name, message, sql):
    db.fails(message, db.run, sql.format(s=student))


def test_only_the_first_attempt_counts(db, student):
    db.run("insert into attempts values (%s, 1, '2026-12-01', 10)", (student,))
    db.fails("Duplicate", db.run, "insert into attempts values (%s, 1, '2026-12-08', 2)", (student,))


def test_result_keys(db, student):
    db.run("insert into official_results values (%s, '2026-12-05', 700, 700)", (student,))
    db.fails("Duplicate", db.run, "insert into official_results values (%s, '2026-12-05', 710, 700)", (student,))
    # Two mocks on one day, and the same mock again later, are both fine
    db.run("""insert into mock_results values (%s, 'PT4', '2026-12-01', 600, 600),
              (%s, 'PT5', '2026-12-01', 620, 600), (%s, 'PT4', '2026-12-08', 640, 620)""", (student,) * 3)
    db.fails("Duplicate", db.run, "insert into mock_results values (%s, 'PT4', '2026-12-01', 700, 700)", (student,))
