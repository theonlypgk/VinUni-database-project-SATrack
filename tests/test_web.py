"""End-to-end tests of the web app, page by page, through the real role accounts."""
import re
from datetime import date

import pytest

from app import create_app
from conftest import PASSWORD, inquiry
from test_procedures import enrolled, past_class


class Browser:
    def __init__(self, app):
        self.client = app.test_client()

    def get(self, url, status=200):
        response = self.client.get(url, headers={"Referer": "http://localhost/"})
        assert response.status_code == status, (url, response.status_code)
        return response.get_data(as_text=True)

    def token(self):
        if not hasattr(self, "_token"):
            page = self.get("/login")
            self._token = re.search(r'name="csrf_token" value="([^"]+)"', page).group(1)
        return self._token

    def post(self, url, expect=None, **form):
        """Send a form and return the page it leads to."""
        response = self.client.post(url, data={"csrf_token": self.token(), **form},
                                    headers={"Referer": f"http://localhost{url}"}, follow_redirects=True)
        page = response.get_data(as_text=True)
        assert response.status_code == 200, (url, response.status_code)
        if expect:
            assert expect in page, re.findall(r'role="alert">([^<]*)', page)
        return page

    def login(self, username, password=PASSWORD):
        page = self.post("/login", username=username, password=password)
        self.__dict__.pop("_token", None)
        return page


@pytest.fixture()
def web(db):
    app = create_app()
    app.config["TESTING"] = False

    def open_as(username=None):
        browser = Browser(app)
        if username:
            browser.login(username)
        return browser
    return open_as


def test_login_and_roles(db, web):
    visitor = web()
    assert "Hall of Fame" in visitor.get("/")
    visitor.get("/admin/dashboard", 302)
    assert "Wrong username or password" in visitor.login("kp", "not-the-password")
    assert "Wrong username or password" in visitor.login("' or 1=1 -- ", "' or 1=1 -- ")
    kp = web("kp")
    page = kp.get("/consultant/inquiries")
    assert "Practice sets" in page and "Accounts" not in page
    for url in ("/admin/dashboard", "/admin/users", "/admin/inquiries"):
        kp.get(url, 403)
    web("minh").get("/tutor/students", 403)
    web("ha").get("/consultant/inquiries", 403)
    kp.get("/nowhere", 404)


def test_every_page_opens(db, web):
    student, = enrolled(db)
    pages = {
        "admin": ["dashboard", "dashboard?grain=day", "dashboard?grain=year", "inquiries", "classes", "classes?course=1",
                  "lists/channels", "lists/courses", "lists/question-types", "users", "hall-of-fame"],
        "consultant": ["inquiries", "inquiries?owner=queue", "inquiries/new", "inquiries/1", "students", f"students/{student}"],
        "tutor": ["students", "students?status=any&q=N", f"students/{student}", "tests", "tests?q=WIC&type=1", "classes",
                  f"classes/1/{db.w.start}/1"]}
    for role, urls in pages.items():
        browser = web("admin" if role == "admin" else "kp")
        for url in urls:
            browser.get(f"/{role}/{url}")


def test_form_without_token_is_refused(db, web):
    kp = web("kp")
    response = kp.client.post(f"/consultant/inquiries/{db.w.inquiry}/claim")
    assert response.status_code == 400
    assert db.one("select count(*) from inquiries where assigned_to is not null") == 0


def test_deactivated_user_is_out_at_once(db, web):
    ha, admin = web("ha"), web("admin")
    db.run("delete from classes where tutor_id = %s", (db.w.ha,))
    ha.get("/tutor/students")
    admin.post("/admin/users", "Account deactivated", action="deactivate", user_id=db.w.ha)
    ha.get("/tutor/students", 302)


def test_inquiry_to_enrollment(db, web):
    kp, start = web("kp"), db.w.start.isoformat()
    page = kp.post("/consultant/inquiries/new", "Inquiry added", phone="0987 654 321", full_name="Phạm Tuấn",
                   email="tuan@example.com", channel_id=2, inquired_on=date.today())
    item = db.one("select max(inquiry_id) from inquiries")
    assert "0987654321" in page and "tuan@example.com" in page
    url = f"/consultant/inquiries/{item}"
    kp.post(f"{url}/claim", "The inquiry is yours")
    web("minh").post(f"{url}/dropped", "Only the consultant holding")
    kp.post(f"{url}/consulted", "Marked as consulted")
    form = {"full_name1": "Phạm An", "grad_year1": 2028, "target_score1": 1450, "class1": f"1|{start}|1", "hof_consent1": "on"}
    kp.post(f"{url}/enroll", "steps of 10", **{**form, "target_score1": 1455})
    kp.post(f"{url}/enroll", "Enrolled 1 student.", **form)
    assert db.run("select full_name, status, hof_consent from students") == [("Phạm An", "active", 1)]


def test_search_filter_and_sort(db, web):
    inquiry(db, "0987654321", "Phạm Tuấn")
    kp = web("kp")
    search = lambda query: kp.get("/consultant/inquiries?" + query)  # noqa: E731
    assert "Phạm Tuấn" in search("q=Phạm") and "Thị Lan" not in search("q=Phạm")
    assert "Thị Lan" in search("q=%2B84912345678") and "Phạm Tuấn" not in search("q=0912345678")
    assert "No inquiries match" in search("q=%25") and "No inquiries match" in search("q=123")
    assert "No inquiries match" in search("status=dropped") and "2 found" in search("status=new&channel=1&sort=name")
    assert "No inquiries match" in search("to=2020-01-01")
    assert "2 found" in search("sort=inquired_on;drop table users")


def test_contact_edit(db, web):
    kp = web("kp")
    kp.post("/consultant/contacts/1/edit", "Contact saved", inquiry_id=1, full_name="Lan <script>", email="new@example.com")
    page = kp.get("/consultant/inquiries/1")
    assert "Lan &lt;script&gt;" in page and "<script>Lan" not in page and "new@example.com" in page
    kp.post("/consultant/contacts/1/add-phone", "Phone number added", inquiry_id=1, phone="0911111111")
    phone = db.one("select hex(phone_enc) from contact_phones limit 1")
    kp.post("/consultant/contacts/1/delete-phone", "Phone number deleted", inquiry_id=1, phone_id=phone)


def test_close_without_reply(db, web):
    kp, url = web("kp"), f"/consultant/inquiries/{db.w.inquiry}"
    kp.post(f"{url}/claim", "The inquiry is yours")
    assert "Close: no reply" not in kp.get(url)
    kp.post(f"{url}/no-reply", "Wait 14 days")
    db.run("update inquiries set inquired_on = curdate() - interval 20 day")
    assert "Close: no reply" in kp.get(url)
    kp.post(f"{url}/no-reply", "Closed without a reply")
    assert "Deleted contact" in kp.get(url) and "deleted contact" in kp.get("/consultant/inquiries?status=no_reply")


def test_student_pages(db, web):
    student, = enrolled(db)
    kp, url, start = web("kp"), f"/consultant/students/{student}", db.w.start.isoformat()
    kp.post(url, "Student saved", action="edit", full_name="An Mới", grad_year=2029, target_score="")
    kp.post(url, "Enrolled in the class", action="enroll", **{"class": f"4|{start}|1"})
    kp.post(url, "Removed", action="remove", **{"class": f"4|{start}|1"})
    assert db.run("select full_name, target_score, hof_consent from students") == [("An Mới", None, 0)]


def test_tutor_records_results(db, web):
    student = past_class(db)
    kp, url, today = web("kp"), f"/tutor/students/{student}", date.today()
    kp.post(url, "above the number", action="add-attempt", test_id=1, taken_on=today, wrong_count=11)
    kp.post(url, "cannot be in the future", action="add-attempt", test_id=1, taken_on="2099-01-01", wrong_count=1)
    kp.post(url, "Attempt saved", action="add-attempt", test_id=1, taken_on=today, wrong_count=3)
    kp.post(url, "already recorded", action="add-attempt", test_id=1, taken_on=today, wrong_count=0)
    assert "30%" in kp.post(url, "Attempt saved", action="edit-attempt", test_id=1, wrong_count=3)
    kp.post(url, "Score saved", action="add-mock", mock_name="Bluebook PT4", taken_on=today, rw_score=650, math_score=700)
    kp.post(url, "Score saved", action="add-official", taken_on=today, rw_score=700, math_score=750)
    kp.post(url, "steps of 10", action="add-official", taken_on=today, rw_score=705, math_score=750)
    assert "1450" not in web().get("/")
    web("admin").post("/admin/hall-of-fame", "Shown on the Hall of Fame", action="show", student_id=student)
    assert "1450" in web().get("/")
    web("ha").get(url, 404)                                # not this tutor's student
    kp.post(url, "Score deleted", action="delete-official", taken_on=today)
    kp.post(url, "Score deleted", action="delete-mock", mock_name="Bluebook PT4", taken_on=today)
    kp.post(url, "Attempt deleted", action="delete-attempt", test_id=1)
    kp.post(f"/tutor/classes/1/{db.w.past}/1/end", "Class ended")


def test_practice_sets(db, web):
    kp = web("kp")
    kp.post("/tutor/tests", "Practice set saved", action="add", test_name="Drill X", type_id=2, num_questions=8)
    item = db.one("select max(test_id) from tests")
    kp.post("/tutor/tests", "Practice set saved", action="edit", test_id=item, test_name="Drill Y", type_id=3, num_questions=9)
    kp.post("/tutor/tests", "already exists", action="add", test_name="Drill Y", type_id=2, num_questions=8)
    kp.post("/tutor/tests", "Practice set deleted", action="delete", test_id=item)


def test_admin_work(db, web):
    admin = web("admin")
    admin.post("/admin/inquiries", "Inquiry assigned", inquiry_id=db.w.inquiry, user_id=db.w.minh)
    form = {"course_id": 2, "start_date": "2027-01-15", "section_no": 1}
    admin.post("/admin/classes", "Class saved", action="add", tutor_id=db.w.kp, fee=6500000, max_size=8, **form)
    admin.post("/admin/classes", "Class saved", action="edit", tutor_id=db.w.kp, fee=7000000, max_size=9, **form)
    admin.post("/admin/classes", "does not teach", action="edit", tutor_id=db.w.ha, fee=7000000, max_size=9, **form)
    admin.post("/admin/classes", "Class deleted", action="delete", **form)
    past_class(db)
    form = {"course_id": 1, "start_date": db.w.past.isoformat(), "section_no": 1}
    admin.post("/admin/classes", "used elsewhere", action="delete", **form)
    admin.post("/admin/classes", "Class ended", action="end", **form)
    admin.post("/admin/lists/channels", "Saved", action="add", channel_name="Zalo", channel_type="organic")
    admin.post("/admin/lists/channels", "Saved", action="edit", id=6, channel_name="Zalo OA", channel_type="paid")
    admin.post("/admin/lists/channels", "Deleted", action="delete", id=6)
    admin.post("/admin/lists/channels", "used elsewhere", action="delete", id=1)
    admin.post("/admin/inquiries", "Inquiry deleted", action="delete", inquiry_id=db.w.inquiry)


def test_accounts(db, web):
    admin = web("admin")
    admin.post("/admin/users", "at least one role", action="create", username="lan", password=PASSWORD)
    admin.post("/admin/users", "Account created", action="create", username="lan", password=PASSWORD, subject="math")
    lan = db.one("select user_id from users where username = 'lan'")
    admin.post("/admin/users", "Consultant role saved", action="consultant", user_id=lan, max_open=7)
    admin.post("/admin/users", "Password changed", action="password", user_id=lan, password="Another-pass-2")
    admin.post("/admin/users", "Subject saved", action="subject", user_id=lan, subject="both")
    page = web().login("lan", "Another-pass-2")
    assert "My classes" in page and "Enrollment" in page and "Accounts" not in page
    admin.post("/admin/users", "one active admin", action="deactivate", user_id=db.w.admin)
