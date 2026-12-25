"""Tutor pages: classes, practice sets, attempts and SAT scores."""
from datetime import date

from flask import Blueprint, abort, flash, g, redirect, render_template, request, url_for

from . import db
from .auth import role_required

bp = Blueprint("tutor", __name__, url_prefix="/tutor")
PAGE = 25


@bp.get("/classes")
@role_required("tutor")
def classes():
    return render_template("tutor/classes.html", classes=db.rows(
        "tutor", "select * from v_class_roster where tutor_id = %s order by start_date desc, course_name, section_no",
        (g.user["user_id"],)))


def class_slot(course_id, start, section_no):
    try:
        return course_id, date.fromisoformat(start), section_no
    except ValueError:
        abort(404)


@bp.get("/classes/<int:course_id>/<start>/<int:section_no>")
@role_required("tutor")
def roster(course_id, start, section_no):
    slot = class_slot(course_id, start, section_no)
    item = db.row("tutor", """select * from v_class_roster where course_id = %s and start_date = %s
                              and section_no = %s and tutor_id = %s""", (*slot, g.user["user_id"])) or abort(404)
    return render_template("tutor/roster.html", item=item, students=db.rows("tutor", """
        select s.*, e.enrolled_on from enrollments e
        join students s on s.student_id = e.student_id
        where e.course_id = %s and e.start_date = %s and e.section_no = %s order by s.full_name""", slot))


@bp.post("/classes/<int:course_id>/<start>/<int:section_no>/end")
@role_required("tutor")
def end_class(course_id, start, section_no):
    db.call("tutor", "sp_end_class", g.user["user_id"], *class_slot(course_id, start, section_no), date.today())
    flash("Class ended. Students with no other class are now alumni.", "success")
    return redirect(url_for(".classes"))


# A tutor works only with students of their own classes
MINE = """exists (select 1 from enrollments e
                  join classes cl on cl.course_id = e.course_id and cl.start_date = e.start_date
                                 and cl.section_no = e.section_no
                  where e.student_id = students.student_id and cl.tutor_id = %s)"""


@bp.get("/students")
@role_required("tutor")
def students():
    where, params = [MINE], [g.user["user_id"]]
    if request.args.get("q", "").strip():
        where.append("full_name like %s")
        params.append(db.like(request.args["q"].strip()))
    status = request.args.get("status", "active")
    if status in ("active", "alumni"):
        where.append("status = %s")
        params.append(status)
    condition = " and ".join(where)
    page = max(request.args.get("page", 1, type=int), 1)
    total = db.row("tutor", f"select count(*) as n from students where {condition}", params)["n"]
    return render_template("tutor/students.html", total=total, page=page, status=status,
                           pages=max(1, -(-total // PAGE)), students=db.rows("tutor", f"""
        select * from students where {condition} order by student_id desc limit %s offset %s""",
        params + [PAGE, (page - 1) * PAGE]))


@bp.route("/students/<int:student_id>", methods=["GET", "POST"])
@role_required("tutor")
def student(student_id):
    if request.method == "POST":
        flash(save_result(student_id, request.form), "success")
        return redirect(url_for(".student", student_id=student_id, type=request.form.get("type") or None))
    item = db.row("tutor", f"select * from students where student_id = %s and {MINE}",
                  (student_id, g.user["user_id"])) or abort(404)
    me = (student_id,)
    progress = db.rows("tutor", """select * from v_type_progress where student_id = %s
                                   order by taken_on, test_id""", me)
    weakness = db.rows("tutor", """select w.*, q.type_id from v_type_weakness w
                                   join question_types q on q.section = w.section and q.type_name = w.type_name
                                   where student_id = %s order by weakness_rank, w.type_name""", me)
    chosen = request.args.get("type", type=int) or (weakness[0]["type_id"] if weakness else None)
    series = [p for p in progress if p["type_id"] == chosen]
    mocks = db.rows("tutor", "select * from mock_results where student_id = %s order by taken_on, mock_name", me)
    officials = db.rows("tutor", "select * from official_results where student_id = %s order by taken_on", me)
    return render_template(
        "tutor/student.html", item=item, weakness=weakness, chosen=chosen, series=series,
        mocks=mocks, officials=officials,
        chart={"labels": [p["taken_on"].strftime("%d %b") for p in series],
               "values": [round(float(p["error_rate"]) * 100, 1) for p in series]},
        attempts=db.rows("tutor", """select a.*, t.test_name, t.num_questions, q.category from attempts a
                                     join tests t on t.test_id = a.test_id
                                     join question_types q on q.type_id = t.type_id
                                     where student_id = %s order by taken_on desc, test_id desc limit 15""", me),
        open_tests=db.rows("tutor", """
            select t.test_id, t.test_name, t.num_questions from tests t
            join question_types q on q.type_id = t.type_id
            where not exists (select 1 from attempts a where a.test_id = t.test_id and a.student_id = %s)
              and exists (select 1 from enrollments e
                          join classes cl on cl.course_id = e.course_id and cl.start_date = e.start_date
                                         and cl.section_no = e.section_no
                          join courses c  on c.course_id = e.course_id
                          join tutors t   on t.user_id = cl.tutor_id
                          where e.student_id = %s and cl.tutor_id = %s and c.subject in (q.section, 'both')
                            and t.subject in (q.section, 'both'))
            order by t.test_name""", (student_id, student_id, g.user["user_id"])))


def save_result(student_id, form):
    action, who = form.get("action"), (g.user["user_id"], student_id)
    if action in ("add-attempt", "edit-attempt", "delete-attempt"):
        test = db.number(form, "test_id", "Practice set", 1, 2**31 - 1)
        wrong = None if action == "delete-attempt" else db.number(form, "wrong_count", "Wrong answers", 0, 100)
        if action == "add-attempt":
            db.call("tutor", "sp_record_attempt", *who, test, db.day(form, "taken_on", "Date"), wrong)
        else:
            db.call("tutor", "sp_correct_attempt", *who, test, wrong)
        return "Attempt deleted." if wrong is None else "Attempt saved."
    if action in ("add-mock", "add-official", "delete-mock", "delete-official"):
        mock = db.text(form, "mock_name", "Mock name", limit=80) if action.endswith("mock") else None
        taken = db.day(form, "taken_on", "Date")
        if action.startswith("delete"):
            db.call("tutor", "sp_delete_result", *who, mock, taken)
            return "Score deleted."
        db.call("tutor", "sp_record_result", *who, mock, taken,
                db.number(form, "rw_score", "Reading and Writing", 200, 800, step=10),
                db.number(form, "math_score", "Math", 200, 800, step=10))
        return "Score saved."
    abort(400)


@bp.route("/tests", methods=["GET", "POST"])
@role_required("tutor")
def tests():
    if request.method == "POST":
        form, action = request.form, request.form.get("action")
        if action == "delete":
            db.execute("tutor", "delete from tests where test_id = %s",
                       (db.number(form, "test_id", "Practice set", 1, 2**31 - 1),))
            flash("Practice set deleted.", "success")
        else:
            values = (db.number(form, "type_id", "Question type", 1, 32767),
                      db.text(form, "test_name", "Name", limit=120),
                      db.number(form, "num_questions", "Questions", 1, 100))
            if action == "edit":
                db.execute("tutor", "update tests set type_id = %s, test_name = %s, num_questions = %s where test_id = %s",
                           (*values, db.number(form, "test_id", "Practice set", 1, 2**31 - 1)))
            else:
                db.execute("tutor", "insert into tests (type_id, test_name, num_questions) values (%s, %s, %s)", values)
            flash("Practice set saved.", "success")
        return redirect(url_for(".tests", **{k: v for k, v in request.args.items() if k in ("q", "type")}))
    where, params = ["true"], []
    if request.args.get("q", "").strip():
        where.append("t.test_name like %s")
        params.append(db.like(request.args["q"].strip()))
    if request.args.get("type", type=int):
        where.append("t.type_id = %s")
        params.append(request.args.get("type", type=int))
    return render_template(
        "tutor/tests.html",
        types=db.rows("tutor", "select * from question_types order by section, category, type_name"),
        tests=db.rows("tutor", f"""
            select t.*, q.type_name, q.section, q.category, count(a.student_id) as attempts,
                   round(100 * avg(a.wrong_count / t.num_questions), 1) as error_pct
            from tests t join question_types q on q.type_id = t.type_id
            left join attempts a on a.test_id = t.test_id
            where {' and '.join(where)}
            group by t.test_id order by q.section, q.type_name, t.test_id""", params))
