"""Consultant pages: inquiries, contacts, enrollment and students."""
import json
from datetime import date

from flask import (Blueprint, abort, current_app, flash, g, redirect, render_template, request, url_for)

from . import db
from .auth import role_required

bp = Blueprint("consultant", __name__, url_prefix="/consultant")
PAGE = 25
SORTS = {"newest": "i.inquired_on desc, i.inquiry_id desc", "oldest": "i.inquired_on, i.inquiry_id",
         "name": "c.full_name, i.inquiry_id", "channel": "ch.channel_name, i.inquired_on desc"}


def key():
    return current_app.config["AES_KEY"]


def open_classes():
    """Classes that have not started and still have a seat."""
    return db.rows("consultant", """
        select course_id, course_name, subject, start_date, section_no, tutor, fee, seats_left from v_class_roster
        where seats_left > 0 and start_date > curdate() order by start_date, course_name, section_no""")


def class_key(form, name):
    try:
        course, start, section = (form.get(name) or "").split("|")
        return int(course), date.fromisoformat(start), int(section)
    except ValueError:
        raise db.InputError("Choose a class.") from None


@bp.get("/inquiries")
@role_required("consultant")
def inquiries():
    args = request.args
    where, params = ["true"], []
    search = args.get("q", "").strip()
    if search:
        if any(ch.isalpha() for ch in search):
            where.append("c.full_name like %s")
            params.append(db.like(search))
        else:
            try:
                normal = db.row("consultant", "select fn_normalize_phone(%s) as p", (search[:40],))["p"]
            except Exception:
                normal = ""
            where.append("""i.contact_id in (select contact_id from contact_phones
                                             where phone_enc = aes_encrypt(%s, %s))""")
            params += [normal, key()]
    if args.get("status") in ("new", "consulted", "enrolled", "dropped", "no_reply"):
        where.append("i.status = %s")
        params.append(args["status"])
    if args.get("channel", type=int):
        where.append("i.channel_id = %s")
        params.append(args.get("channel", type=int))
    owner = args.get("owner", "")
    if owner == "queue":
        where.append("i.assigned_to is null and i.status = 'new'")
    elif owner.isdigit():
        where.append("i.assigned_to = %s")
        params.append(int(owner))
    for name, sign in (("from", ">="), ("to", "<=")):
        value = db.day(args, name, "Date", required=False, future=True)
        if value:
            where.append(f"i.inquired_on {sign} %s")
            params.append(value)
    condition = " and ".join(where)
    sort = args.get("sort") if args.get("sort") in SORTS else ("oldest" if owner == "queue" else "newest")
    page = max(args.get("page", 1, type=int), 1)
    total = db.row("consultant", f"""select count(*) as n from inquiries i
        left join contacts c on c.contact_id = i.contact_id where {condition}""", params)["n"]
    found = db.rows("consultant", f"""
        select i.*, c.full_name, ch.channel_name, s.username as consultant,
               datediff(curdate(), i.inquired_on) as age
        from inquiries i
        left join contacts c  on c.contact_id  = i.contact_id
        join channels ch on ch.channel_id = i.channel_id
        left join v_staff s on s.user_id  = i.assigned_to
        where {condition} order by {SORTS[sort]} limit %s offset %s""",
        params + [PAGE, (page - 1) * PAGE])
    counts = db.row("consultant", """
        select (select count(*) from inquiries where status = 'new' and assigned_to is null) as queue,
               (select count(*) from inquiries where assigned_to = %s
                and status in ('new', 'consulted')) as mine""", (g.user["user_id"],))
    return render_template(
        "consultant/inquiries.html", inquiries=found, total=total, page=page,
        pages=max(1, -(-total // PAGE)), sort=sort, counts=counts,
        channels=db.rows("consultant", "select * from channels order by channel_name"),
        staff=db.rows("consultant", "select user_id, username from v_staff where is_consultant order by username"))


@bp.route("/inquiries/new", methods=["GET", "POST"])
@role_required("consultant")
def new_inquiry():
    if request.method == "POST":
        form = request.form
        result = db.call("consultant", "sp_create_inquiry",
                         db.text(form, "full_name", "Name", required=False),
                         db.text(form, "phone", "Phone number", limit=40),
                         db.text(form, "email", "Email", required=False, limit=254),
                         db.number(form, "channel_id", "Channel", 1, 127),
                         db.day(form, "inquired_on", "Date"), key(), 0, 0)
        flash("Inquiry added to the queue.", "success")
        return redirect(url_for(".inquiry", inquiry_id=result[6]))
    return render_template("consultant/new_inquiry.html",
                           channels=db.rows("consultant", "select * from channels order by channel_name"))


@bp.get("/inquiries/<int:inquiry_id>")
@role_required("consultant")
def inquiry(inquiry_id):
    item = db.row("consultant", """
        select i.*, c.full_name, cast(aes_decrypt(c.email_enc, %s) as char) as email,
               ch.channel_name, s.username as consultant, datediff(curdate(), i.inquired_on) as age
        from inquiries i
        left join contacts c  on c.contact_id  = i.contact_id
        join channels ch on ch.channel_id = i.channel_id
        left join v_staff s on s.user_id  = i.assigned_to
        where i.inquiry_id = %s""", (key(), inquiry_id)) or abort(404)
    contact = (item["contact_id"],)
    return render_template(
        "consultant/inquiry.html", item=item,
        phones=db.rows("consultant", """select hex(phone_enc) as id, cast(aes_decrypt(phone_enc, %s) as char) as number
                                        from contact_phones where contact_id = %s order by number""", (key(), *contact)),
        history=db.rows("consultant", """select i.*, ch.channel_name from inquiries i
                                         join channels ch on ch.channel_id = i.channel_id
                                         where contact_id = %s order by inquired_on desc, inquiry_id desc""", contact),
        students=db.rows("consultant", """select s.* from students s join inquiries i on i.inquiry_id = s.inquiry_id
                                          where i.contact_id = %s order by s.student_id""", contact),
        channels=db.rows("consultant", "select * from channels order by channel_name"),
        classes=open_classes() if item["status"] == "consulted" else [])


@bp.post("/inquiries/<int:inquiry_id>/<action>")
@role_required("consultant")
def inquiry_action(inquiry_id, action):
    form, user = request.form, g.user["user_id"]
    here = redirect(url_for(".inquiry", inquiry_id=inquiry_id))
    if action == "claim":
        db.call("consultant", "sp_claim_inquiry", inquiry_id, user)
        flash("The inquiry is yours.", "success")
    elif action in ("consulted", "dropped"):
        db.call("consultant", "sp_set_inquiry_status", inquiry_id, user, action)
        flash(f"Marked as {action}.", "success")
    elif action == "edit":
        db.execute("consultant", "update inquiries set channel_id = %s where inquiry_id = %s",
                   (db.number(form, "channel_id", "Channel", 1, 127), inquiry_id))
        flash("Inquiry saved.", "success")
    elif action == "no-reply":
        db.call("consultant", "sp_close_unanswered", inquiry_id, user)
        flash("Closed without a reply. A contact who never replied has been deleted.", "success")
    elif action == "enroll":
        people = []
        for n in ("1", "2", "3"):
            if not (form.get("full_name" + n) or "").strip():
                continue
            chosen = [class_key(form, "class" + n)]
            if form.get("extra" + n):
                chosen.append(class_key(form, "extra" + n))
            people.append({
                "full_name": db.text(form, "full_name" + n, "Student name"),
                "grad_year": db.number(form, "grad_year" + n, "Graduation year", 2020, 2040),
                "target_score": db.number(form, "target_score" + n, "Target score", 400, 1600, False, 10),
                "hof_consent": int("hof_consent" + n in form),
                "classes": [{"course_id": c, "start_date": d.isoformat(), "section_no": s} for c, d, s in chosen]})
        db.call("consultant", "sp_enroll_inquiry", inquiry_id, user, json.dumps(people), date.today())
        flash(f"Enrolled {len(people)} student{'s' if len(people) > 1 else ''}.", "success")
    else:
        abort(404)
    return here


@bp.post("/contacts/<int:contact_id>/<action>")
@role_required("consultant")
def contact_action(contact_id, action):
    form = request.form
    if action == "edit":
        db.execute("consultant", "update contacts set full_name = %s, email_enc = aes_encrypt(%s, %s) where contact_id = %s",
                   (db.text(form, "full_name", "Name"), db.text(form, "email", "Email", False, 254), key(), contact_id))
        flash("Contact saved.", "success")
    elif action == "add-phone":
        db.call("consultant", "sp_add_phone", contact_id, db.text(form, "phone", "Phone number", limit=40), key())
        flash("Phone number added.", "success")
    elif action == "delete-phone":
        try:
            phone = bytes.fromhex(form.get("phone_id", ""))
        except ValueError:
            abort(400)
        db.execute("consultant", "delete from contact_phones where phone_enc = %s and contact_id = %s", (phone, contact_id))
        flash("Phone number deleted.", "success")
    else:
        abort(404)
    return redirect(url_for(".inquiry", inquiry_id=db.number(form, "inquiry_id", "Inquiry", 1, 2**31 - 1)))


@bp.get("/students")
@role_required("consultant")
def students():
    where, params = ["true"], []
    if request.args.get("q", "").strip():
        where.append("s.full_name like %s")
        params.append(db.like(request.args["q"].strip()))
    if request.args.get("status") in ("active", "alumni"):
        where.append("s.status = %s")
        params.append(request.args["status"])
    condition = " and ".join(where)
    page = max(request.args.get("page", 1, type=int), 1)
    total = db.row("consultant", f"select count(*) as n from students s where {condition}", params)["n"]
    found = db.rows("consultant", f"""
        select s.*, c.full_name as contact from students s
        join inquiries i on i.inquiry_id = s.inquiry_id
        join contacts c  on c.contact_id = i.contact_id
        where {condition} order by s.student_id desc limit %s offset %s""", params + [PAGE, (page - 1) * PAGE])
    return render_template("consultant/students.html", students=found, total=total, page=page,
                           pages=max(1, -(-total // PAGE)))


@bp.route("/students/<int:student_id>", methods=["GET", "POST"])
@role_required("consultant")
def student(student_id):
    form = request.form
    if request.method == "POST":
        action = form.get("action")
        if action == "edit":
            db.execute("consultant", """update students set full_name = %s, grad_year = %s, target_score = %s,
                                        hof_consent = %s where student_id = %s""",
                       (db.text(form, "full_name", "Name"), db.number(form, "grad_year", "Graduation year", 2020, 2040),
                        db.number(form, "target_score", "Target score", 400, 1600, False, 10),
                        "hof_consent" in form, student_id))
            flash("Student saved.", "success")
        elif action == "enroll":
            db.call("consultant", "sp_enroll_existing", student_id, *class_key(form, "class"), date.today())
            flash("Enrolled in the class.", "success")
        elif action == "remove":
            db.call("consultant", "sp_remove_student", student_id, *class_key(form, "class"))
            flash("Removed from the class.", "success")
        else:
            abort(400)
        return redirect(url_for(".student", student_id=student_id))
    item = db.row("consultant", """
        select s.*, c.full_name as contact, i.contact_id, ch.channel_name from students s
        join inquiries i on i.inquiry_id = s.inquiry_id
        join contacts c  on c.contact_id = i.contact_id
        join channels ch on ch.channel_id = i.channel_id
        where s.student_id = %s""", (student_id,)) or abort(404)
    enrolled = db.rows("consultant", """select e.*, co.course_name, cl.ended_on from enrollments e
                                        join courses co on co.course_id = e.course_id
                                        join classes cl on cl.course_id = e.course_id and cl.start_date = e.start_date
                                                       and cl.section_no = e.section_no
                                        where student_id = %s order by e.start_date desc""", (student_id,))
    return render_template("consultant/student.html", item=item, enrollments=enrolled, classes=open_classes())
