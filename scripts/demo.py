"""Print the evidence for each project activity, for the demo and the report.

python scripts/demo.py        everything, pausing after each part
python scripts/demo.py 2      one part (1 to 5)

Run it after generate_data.py. The database ends with the data it started with:
direct changes are rolled back and the demo inquiry is deleted.
"""
import re
import sys
from datetime import date, timedelta

import mysql.connector

from common import ROOT, role_connection, root_connection, setting, split_sql

conn = root_connection()
cur = conn.cursor()


def title(text):
    print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")


def table(sql, params=(), limit=12):
    cur.execute(sql, params)
    names, rows = cur.column_names, cur.fetchall()
    cells = [[("" if v is None else str(v)) for v in row] for row in rows[:limit]]
    width = [max(len(n), *(len(r[i]) for r in cells)) if cells else len(n) for i, n in enumerate(names)]
    print("  " + "  ".join(n.ljust(w) for n, w in zip(names, width)))
    print("  " + "  ".join("-" * w for w in width))
    for row in cells:
        print("  " + "  ".join(v.ljust(w) for v, w in zip(row, width)))
    if len(rows) > limit:
        print(f"  ... {len(rows) - limit} more rows")


def refused(what, sql, params=(), connection=conn):
    """Run a statement that must fail and show the reason MySQL gives."""
    cursor = connection.cursor()
    try:
        cursor.execute(sql, params)
        if cursor.with_rows:
            cursor.fetchall()
        print(f"  NOT REFUSED  {what}")
    except mysql.connector.Error as err:
        print(f"  refused  {what}\n           {err.msg}")
    finally:
        connection.rollback()
        cursor.close()


def call(name, *args):
    cur.callproc(name, args)
    conn.commit()


def design():
    title("Activity 1. Tables, primary keys and foreign keys in MySQL")
    table("""select t.table_name as table_name,
                    group_concat(distinct if(k.constraint_name = 'PRIMARY', k.column_name, null)
                                 order by k.ordinal_position separator ', ') as primary_key,
                    group_concat(distinct k.referenced_table_name separator ', ') as refers_to
             from information_schema.tables t
             join information_schema.key_column_usage k using (table_schema, table_name)
             where t.table_schema = 'satrack' and t.table_type = 'BASE TABLE'
             group by t.table_name order by t.table_name""", limit=20)
    print("\n  Requirements, ERD, 3NF and DDL: docs/design/SATrack_Design_Document.pdf")


def implementation():
    title("Activity 2. Database objects")
    table("""select 'tables' as object, count(*) as total from information_schema.tables
             where table_schema = 'satrack' and table_type = 'BASE TABLE'
             union all select 'views', count(*) from information_schema.views where table_schema = 'satrack'
             union all select 'triggers', count(*) from information_schema.triggers where trigger_schema = 'satrack'
             union all select 'procedures', count(*) from information_schema.routines
             where routine_schema = 'satrack' and routine_type = 'PROCEDURE'
             union all select 'secondary indexes', count(distinct index_name) from information_schema.statistics
             where table_schema = 'satrack' and index_name like 'idx%'""")
    title("Activity 2. Sample data")
    table("""select (select count(*) from contacts) as contacts, (select count(*) from inquiries) as inquiries,
                    (select count(*) from students) as students, (select count(*) from classes) as classes,
                    (select count(*) from enrollments) as enrollments, (select count(*) from attempts) as attempts""")

    title("Activity 2. Stored procedures: one inquiry from the queue to consulted")
    cur.execute("select user_id from users where username = 'kp'")
    kp = cur.fetchone()[0]
    cur.execute("set @i = null, @c = null")
    cur.execute("call sp_create_inquiry('Demo Parent', '0999 000 111', null, 1, curdate(), %s, @i, @c)",
                (setting("AES_KEY"),))
    conn.commit()
    cur.execute("select @i")
    inquiry = cur.fetchone()[0]
    show = "select inquiry_id, assigned_to, status from inquiries where inquiry_id = %s"
    try:
        print("  call sp_create_inquiry(...)")
        table(show, (inquiry,))
        call("sp_claim_inquiry", inquiry, kp)
        print("\n  call sp_claim_inquiry(...)")
        table(show, (inquiry,))
        call("sp_set_inquiry_status", inquiry, kp, "consulted")
        print("\n  call sp_set_inquiry_status(..., 'consulted')")
        table(show, (inquiry,))
        print("\n  The phone number is stored encrypted:")
        table("""select hex(p.phone_enc) as phone_enc from contact_phones p
                 join inquiries i using (contact_id) where i.inquiry_id = %s""", (inquiry,))
    finally:
        call("sp_delete_inquiry", inquiry)
    print("\n  call sp_delete_inquiry(...)  the demo inquiry and its contact are gone")


def validation():
    title("Activity 3. Wrong data is refused by the database")
    today = date.today()
    cur.execute("""select student_id, test_id, num_questions from attempts join tests using (test_id) limit 1""")
    student, test, size = cur.fetchone()
    cur.execute("select inquiry_id from inquiries where status = 'enrolled' limit 1")
    enrolled = cur.fetchone()[0]
    cur.execute("""select student_id, course_id, start_date, section_no from enrollments
                   where start_date <= curdate() limit 1""")
    seat = cur.fetchone()

    refused("check: an SAT section score of 805",
            "insert into official_results values (%s, %s, 805, 700)", (student, today))
    refused("primary key: the same student records the same set twice",
            "insert into attempts values (%s, %s, %s, 0)", (student, test, today))
    refused("foreign key: an inquiry from a channel that does not exist",
            "insert into inquiries (contact_id, channel_id, inquired_on) select contact_id, 99, curdate() from contacts limit 1")
    refused("foreign key: deleting a student who has classes and results",
            "delete from students where student_id = %s", (student,))
    refused("trigger: an enrolled inquiry goes back to new",
            "update inquiries set status = 'new' where inquiry_id = %s", (enrolled,))
    refused("trigger: more wrong answers than questions",
            "update attempts set wrong_count = %s where student_id = %s and test_id = %s", (size + 1, student, test))
    refused("trigger: removing a student after the class has started",
            "delete from enrollments where student_id = %s and course_id = %s and start_date = %s and section_no = %s", seat)

    start = today + timedelta(days=30)
    cur.execute("select tutor_id from classes join courses using (course_id) where course_name = 'SAT Private' and ended_on is null limit 1")
    row = cur.fetchone()
    if row is None:
        cur.execute("select user_id from tutors where subject = 'both' limit 1")
        row = cur.fetchone()
    cur.execute("select course_id from courses where course_name = 'SAT Private'")
    course = cur.fetchone()[0]
    cur.execute("insert into classes values (%s, %s, 99, %s, 1000000, 1, null)", (course, start, row[0]))
    cur.execute("select student_id from students limit 2")
    one, two = (r[0] for r in cur.fetchall())
    add = "insert into enrollments values (%s, %s, %s, 99, %s)"
    cur.execute(add, (one, course, start, today))
    refused("trigger: a second student in a one-to-one class", add, (two, course, start, today))
    print("\n  All 92 tests: python -m pytest (rebuilds the database)")


def performance():
    title("Activity 4. Execution plan before and after an index")
    query = """select inquiry_id, inquired_on from {} where status = 'dropped'
               order by inquired_on desc limit 25"""
    for label, source in (("Without the index", "inquiries ignore index (idx_inq_status_date)"),
                          ("With idx_inq_status_date", "inquiries")):
        cur.execute("explain analyze " + query.format(source))
        print(f"\n  {label}\n" + "\n".join("    " + line for line in cur.fetchone()[0].splitlines()))
    print("\n  Timings of all five indexes: docs/performance, or python scripts/benchmark.py")

    title("Activity 4. Reports")
    text = (ROOT / "sql" / "07_sample_queries.sql").read_text(encoding="utf-8")
    names = re.findall(r"^-- (\d+\. .+)", text, re.M)
    queries = [q for q in split_sql(text) if q.lstrip().startswith("select")]
    for name, sql in zip(names, queries):
        print(f"\n  {name}")
        table(sql, limit=8)


def security():
    title("Security. MySQL refuses what a role may not do")
    for role, what, sql in (
            ("public", "the public page reads students", "select * from students"),
            ("tutor", "a tutor reads phone numbers", "select * from contact_phones"),
            ("consultant", "a consultant reads test scores", "select * from official_results"),
            ("admin", "an admin reads phone numbers", "select * from contact_phones"),
            ("admin", "an admin reads password hashes", "select password_hash from users"),
            ("consultant", "a consultant deletes a student", "delete from students")):
        connection = role_connection(role)
        refused(what, sql, connection=connection)
        connection.close()
    title("Security. Passwords are salted hashes")
    table("select username, left(salt, 12) as salt_start, left(password_hash, 24) as hash_start from users")
    title("Security. A login with injection text finds no user")
    connection = role_connection("auth")
    cursor = connection.cursor()
    cursor.callproc("sp_login", ("' or '1'='1", "' or '1'='1"))
    found = sum(len(result.fetchall()) for result in cursor.stored_results())
    print(f"  sp_login(\"' or '1'='1\", \"' or '1'='1\") returned {found} rows")
    connection.close()


PARTS = [design, implementation, validation, performance, security]

if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    chosen = sys.argv[1:]
    if any(c not in "12345" or len(c) != 1 for c in chosen):
        raise SystemExit("Choose a part from 1 to 5")
    parts = [PARTS[int(c) - 1] for c in chosen] or PARTS
    for part in parts:
        part()
        if part is not parts[-1] and sys.stdin.isatty():
            input("\nPress Enter for the next part ")
    conn.close()
