"""Fill the database with five years of sample data (Jan 2022 to Dec 2026).

    python scripts/generate_data.py            about 250 students
    python scripts/generate_data.py --scale 10 the larger copy used for index tests

Inquiries, claims, enrollments and class endings go through the stored procedures,
so every trigger runs as it does in daily use. The random seed is fixed: the same
command always gives the same data.
"""
import argparse
import json
import random
from datetime import date, timedelta

from faker import Faker

from common import root_connection, setting

FIRST_MONTH, LAST_DAY = date(2022, 1, 1), date(2026, 12, 20)
CLASS_DAYS = 90
# Share of inquiries and chance of enrolling for each channel_id
CHANNELS = {1: (0.32, 0.28), 2: (0.24, 0.21), 3: (0.14, 0.42), 4: (0.14, 0.48), 5: (0.16, 0.64)}
# More inquiries before summer and at the start of the school year
SEASON = [0.8, 0.7, 1.0, 1.0, 1.3, 1.6, 1.4, 1.1, 1.2, 0.9, 0.7, 1.0]
# course_id: name, share of new students, seats, fee in 2022 (VND)
COURSES = {1: ("SAT Foundation", 0.34, 10, 4_500_000), 2: ("SAT 1400+", 0.30, 8, 6_000_000),
           3: ("SAT Math", 0.22, 10, 5_000_000), 4: ("SAT Private", 0.14, 1, 9_000_000)}
# Group courses start once a quarter, private classes any month
INTAKES = (1, 4, 7, 10)
MIDDLE_NAMES = ("Minh", "Gia", "Thu", "Ngọc", "Đức", "Hoàng", "Khánh", "Phương", "Quang", "Thanh")
GIVEN_NAMES = ("An", "Anh", "Bảo", "Bình", "Châu", "Chi", "Dũng", "Duy", "Giang", "Hà", "Hân", "Hiếu", "Huy",
               "Khoa", "Lan", "Linh", "Long", "Mai", "Nam", "Ngân", "Nhi", "Phong", "Phúc", "Quân", "Sơn",
               "Thảo", "Trang", "Trí", "Tú", "Uyên", "Vy", "Yến")
# Practice sets per question type
SETS = {("verbal", "single"): 12, ("verbal", "group"): 20, ("math", "single"): 9}
SAT_MONTHS = (3, 5, 6, 8, 10, 11, 12)


def add_months(day, months):
    index = day.year * 12 + day.month - 1 + months
    return date(index // 12, index % 12 + 1, 1)


def next_start(course, month):
    """First month from `month` on in which this course opens a class."""
    while course != 4 and month.month not in INTAKES:
        month = add_months(month, 1)
    return month


def first_saturday(month):
    return month + timedelta(days=(5 - month.weekday()) % 7)


class Generator:
    def __init__(self, conn, scale):
        self.conn, self.cur, self.scale = conn, conn.cursor(), scale
        self.rng = random.Random(42)
        self.fake = Faker("vi_VN")
        self.fake.seed_instance(42)
        self.key = setting("AES_KEY")
        self.seats = {}        # (course, month, section) -> seats left
        self.students = {}     # student_id -> facts used for practice and scores
        self.returning = {}    # month -> student ids who take another course
        self.phones = set()
        self.dates = {}        # (course, month) -> start date of the group classes
        self.known = []        # name and phone number of earlier contacts

    def call(self, name, *args):
        return self.cur.callproc(name, args)

    def staff(self):
        password = setting("DEMO_PASSWORD")
        people = [("admin_lan", True, None, None), ("sales_minh", False, None, 30),
                  ("kp", False, "verbal", 20), ("co_ha", False, "math", None),
                  ("thay_nam", False, "both", 10)]
        # The larger copy needs more staff, or everyone reaches the open-inquiry cap
        people += [(f"consultant_{n}", False, None, 50) for n in range(2, self.scale + 1)]
        ids = {}
        for username, is_admin, subject, cap in people:
            ids[username] = self.call("sp_create_user", username, password,
                                      is_admin, subject, cap, 0)[5]
        self.consultants = [ids["sales_minh"], ids["kp"], ids["thay_nam"]]
        self.weights = [6, 3, 1]
        for n in range(2, self.scale + 1):
            self.consultants.append(ids[f"consultant_{n}"])
            self.weights.append(10)
        self.tutors = {"verbal": [ids["kp"], ids["kp"], ids["thay_nam"]],
                       "math": [ids["co_ha"], ids["co_ha"], ids["thay_nam"]]}

    def practice_sets(self):
        self.cur.execute("select type_id, section, type_name, category from question_types order by type_id")
        rows = []
        for type_id, section, name, category in self.cur.fetchall():
            for n in range(1, SETS[section, category] + 1):
                size = self.rng.choice((8, 10, 12)) if category == "single" else \
                    5 if name == "Reading 5-9" else self.rng.choice((10, 12, 15))
                kind = "Drill" if category == "single" else "Set"
                rows.append((type_id, f"{name} - {kind} {n}", size))
        self.cur.executemany(
            "insert into tests (type_id, test_name, num_questions) values (%s, %s, %s)", rows)
        self.conn.commit()
        self.cur.execute("""select t.test_id, t.type_id, t.num_questions, q.section
                            from tests t join question_types q on q.type_id = t.type_id
                            order by t.test_id""")
        self.tests = self.cur.fetchall()

    def name(self):
        return f"{self.fake.last_name()} {self.rng.choice(MIDDLE_NAMES)} {self.rng.choice(GIVEN_NAMES)}"

    def phone(self):
        while True:
            number = "0" + self.rng.choice("35789") + "".join(self.rng.choices("0123456789", k=8))
            if number not in self.phones:
                self.phones.add(number)
                return number

    def seat(self, course, month, subject):
        """Return a class with a free seat, opening a new one when needed."""
        if course == 4 or (course, month) not in self.dates:
            self.dates[course, month] = month + timedelta(days=self.rng.randint(9, 19))
        start, section = self.dates[course, month], 1
        while (course, start, section) in self.seats and not self.seats[course, start, section]:
            section += 1
        slot = (course, start, section)
        if slot not in self.seats:
            _, _, size, fee = COURSES[course]
            fee += 500_000 * ((start.year >= 2024) + (start.year >= 2026))
            tutor = self.rng.choice(self.tutors[subject])
            if course == 2:                          # one tutor runs every SAT 1400+ class
                tutor = self.tutors["verbal"][0]
            self.cur.execute("insert into classes values (%s, %s, %s, %s, %s, %s, null)", (*slot, tutor, fee, size))
            self.conn.commit()
            self.seats[slot] = size
        self.seats[slot] -= 1
        return slot

    def new_inquiry(self, month):
        rng = self.rng
        days = (min(add_months(month, 1), LAST_DAY + timedelta(days=1)) - month).days
        day = month + timedelta(days=rng.randrange(days))
        channel = rng.choices(list(CHANNELS), [c[0] for c in CHANNELS.values()])[0]
        if self.known and rng.random() < 0.08:
            (name, phone), email = rng.choice(self.known), None
        else:
            name, phone = self.name(), self.phone()
            email = f"{phone}@example.com" if rng.random() < 0.6 else None
            self.known.append((name, phone))
        inquiry = self.call("sp_create_inquiry", name, phone, email, channel, day, self.key, 0, 0)[6]
        if (LAST_DAY - day).days < 6:
            return                                   # still in the queue
        consultant = rng.choices(self.consultants, self.weights)[0]
        self.call("sp_claim_inquiry", inquiry, consultant)
        if (LAST_DAY - day).days < 10:
            return                                   # claimed, not yet called
        if rng.random() < 0.12:                      # never replied
            if (LAST_DAY - day).days >= 14:
                self.call("sp_close_unanswered", inquiry, consultant)
            return
        self.call("sp_set_inquiry_status", inquiry, consultant, "consulted")
        if (LAST_DAY - day).days < 16:
            return
        if rng.random() >= CHANNELS[channel][1]:
            self.call("sp_set_inquiry_status", inquiry, consultant, "dropped")
            return
        enrolled_on = min(day + timedelta(days=rng.randint(2, 8)), LAST_DAY)
        people, plans = [], []
        for _ in range(2 if rng.random() < 0.05 else 1):
            course = rng.choices(list(COURSES), [c[1] for c in COURSES.values()])[0]
            month = next_start(course, add_months(day, 1))
            subject = {3: "math", 4: rng.choice(("math", "verbal"))}.get(course, "verbal")
            slots = [self.seat(course, month, subject)]
            subjects = {subject}
            if course in (1, 2) and rng.random() < 0.3:      # takes SAT Math as well
                slots.append(self.seat(3, month, "math"))
                subjects.add("math")
            people.append({"full_name": self.name(), "grad_year": month.year + rng.choice((0, 1, 1, 2)),
                           "target_score": rng.choice((1300, 1350, 1400, 1450, 1500, 1550)),
                           "hof_consent": int(rng.random() < 0.65),
                           "classes": [{"course_id": c, "start_date": d.isoformat(), "section_no": n}
                                       for c, d, n in slots]})
            plans.append((course, month, min(s[1] for s in slots), subjects))
        self.call("sp_enroll_inquiry", inquiry, consultant, json.dumps(people), enrolled_on)
        self.cur.execute("select student_id from students where inquiry_id = %s order by student_id", (inquiry,))
        for (student,), (course, month, start, subjects) in zip(self.cur.fetchall(), plans):
            # A few students stop coming; nothing about them changes in the database
            self.students[student] = {"start": start, "subjects": subjects, "level": rng.uniform(0.18, 0.5),
                                      "left": rng.random() < 0.04}
            if course == 1 and rng.random() < 0.35:
                back = next_start(2, add_months(month, rng.choice((3, 6))))
                self.returning.setdefault(back, []).append(student)

    def timeline(self):
        month, ended = FIRST_MONTH, set()
        while month <= LAST_DAY:
            for slot in [k for k in self.seats if k not in ended and k[1] + timedelta(days=CLASS_DAYS) < month]:
                self.cur.execute("""select tutor_id from classes
                                    where course_id = %s and start_date = %s and section_no = %s""", slot)
                self.call("sp_end_class", self.cur.fetchone()[0], *slot, slot[1] + timedelta(days=CLASS_DAYS))
                ended.add(slot)
            for student in self.returning.pop(month, []):
                if not self.students[student]["left"]:
                    self.call("sp_enroll_existing", student, *self.seat(2, month, "verbal"), month + timedelta(days=2))
            # The average is spread over the year by SEASON
            for _ in range(round(11.9 * self.scale * SEASON[month.month - 1])):
                self.new_inquiry(month)
            month = add_months(month, 1)

    def practice(self):
        rng, rows = self.rng, []
        for student, facts in self.students.items():
            pool = [t for t in self.tests if t[3] in facts["subjects"]]
            count = min(len(pool), max(5, round(rng.gauss(151 if len(facts["subjects"]) == 1 else 220, 20))))
            if facts["left"]:
                count //= 5
            weak = {t[1]: facts["level"] * rng.uniform(0.5, 1.9) for t in pool}
            day, step, done = facts["start"], 150 / count, {}
            for i, (test, type_id, size, _) in enumerate(rng.sample(pool, count)):
                taken = day + timedelta(days=int(i * step))
                if taken > LAST_DAY:
                    break
                done[type_id] = done.get(type_id, 0) + 1
                rate = min(0.9, weak[type_id] * 0.85 ** (done[type_id] - 1))
                rows.append((student, test, taken, sum(rng.random() < rate for _ in range(size))))
        for i in range(0, len(rows), 1000):
            self.cur.executemany("insert into attempts values (%s, %s, %s, %s)", rows[i:i + 1000])
            self.conn.commit()

    def scores(self):
        rng, mocks, officials = self.rng, [], []

        def score(base):
            return max(200, min(800, round(base + rng.gauss(0, 20), -1)))

        for student, facts in self.students.items():
            if facts["left"]:
                continue
            base = 760 - facts["level"] * 480
            rw, math = base + rng.uniform(-40, 40), base + rng.uniform(-20, 60)
            for n in range(1, 5):
                day = facts["start"] + timedelta(days=21 * n)
                if day <= LAST_DAY:
                    mocks.append((student, f"Bluebook PT{n + 3}", day,
                                  int(score(rw + 15 * n)), int(score(math + 15 * n))))
            month, sittings = add_months(facts["start"], 4), rng.choice((1, 1, 2, 2, 3))
            while sittings and month <= LAST_DAY:
                if month.month in SAT_MONTHS and first_saturday(month) <= LAST_DAY:
                    officials.append((student, first_saturday(month), int(score(rw + 80)), int(score(math + 80))))
                    sittings -= 1
                month = add_months(month, 1)
        self.cur.executemany("insert into mock_results values (%s, %s, %s, %s, %s)", mocks)
        self.cur.executemany("insert into official_results values (%s, %s, %s, %s)", officials)
        # The admin shows scores from 1400 up, for families that agreed
        self.cur.execute("""update students s
                            join (select student_id, max(rw_score) + max(math_score) as superscore
                                  from official_results group by student_id) r on r.student_id = s.student_id
                            set s.hof_visible = true where s.hof_consent and r.superscore >= 1400""")
        self.conn.commit()

    def run(self):
        self.staff()
        self.practice_sets()
        self.timeline()
        self.practice()
        self.scores()
        for table in ("contacts", "inquiries", "students", "classes", "enrollments", "tests",
                      "attempts", "mock_results", "official_results"):
            self.cur.execute(f"select count(*) from {table}")
            print(f"{table:17}{self.cur.fetchone()[0]:>8,}")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    parser.add_argument("--scale", type=int, default=1)
    args = parser.parse_args()
    conn = root_connection()
    cur = conn.cursor()
    cur.execute("select count(*) from users")
    if cur.fetchone()[0]:
        raise SystemExit("The database already has data. Run scripts/setup_db.py first.")
    Generator(conn, args.scale).run()
    cur.execute("analyze table inquiries, contacts, students, enrollments, attempts, official_results")
    cur.fetchall()
    conn.close()


if __name__ == "__main__":
    main()
