"""Draw the SATrack ER diagrams in Crow's foot notation (Kroenke style).

    python docs/erd/draw_erd.py     writes erd_keys.svg and erd_full.svg

Solid line = identifying, dashed line = non-identifying, rounded box = ID-dependent
entity, circle with X = exclusive subtypes, empty circle = inclusive subtypes.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROW, HEAD, FONT = 17, 22, 12.5

# name: (rounded, [(key, attribute)])
E = {
    "USERS": (0, [("PK", "user_id"), ("UK", "username"), ("", "password_hash"), ("", "salt"),
                  ("", "is_admin"), ("", "is_active")]),
    "CONSULTANTS": (0, [("PK,FK", "user_id"), ("", "max_open_inquiries")]),
    "TUTORS": (0, [("PK,FK", "user_id"), ("", "subject")]),
    "CONTACTS": (0, [("PK", "contact_id"), ("", "full_name"), ("", "email_enc")]),
    "CONTACT_PHONES": (0, [("PK", "phone_enc"), ("FK", "contact_id")]),
    "CHANNELS": (0, [("PK", "channel_id"), ("UK", "channel_name"), ("", "channel_type")]),
    "INQUIRIES": (0, [("PK", "inquiry_id"), ("FK", "contact_id"), ("FK", "channel_id"),
                      ("FK", "assigned_to"), ("", "inquired_on"), ("", "status")]),
    "STUDENTS": (0, [("PK", "student_id"), ("FK", "inquiry_id"), ("", "full_name"), ("", "grad_year"),
                     ("", "target_score"), ("", "status"), ("", "hof_consent"), ("", "hof_visible")]),
    "COURSES": (0, [("PK", "course_id"), ("UK", "course_name"), ("", "subject"), ("", "level")]),
    "CLASSES": (1, [("PK,FK", "course_id"), ("PK", "start_date"), ("PK", "section_no"),
                    ("FK", "tutor_id"), ("", "fee"), ("", "max_size"), ("", "ended_on")]),
    "ENROLLMENTS": (1, [("PK,FK", "student_id"), ("PK,FK", "course_id"), ("PK,FK", "start_date"),
                        ("PK,FK", "section_no"), ("", "enrolled_on")]),
    "QUESTION_TYPES": (0, [("PK", "type_id"), ("UK", "section"), ("UK", "type_name"), ("", "category")]),
    "TESTS": (0, [("PK", "test_id"), ("FK", "type_id"), ("UK", "test_name"), ("", "num_questions")]),
    "ATTEMPTS": (1, [("PK,FK", "student_id"), ("PK,FK", "test_id"), ("", "taken_on"), ("", "wrong_count")]),
    "RESULTS": (1, [("PK,FK", "student_id"), ("PK", "exam_name"), ("PK", "taken_on"),
                    ("", "result_kind"), ("", "rw_score"), ("", "math_score")]),
    "OFFICIAL_RESULTS": (1, [("PK,FK", "student_id"), ("PK", "taken_on"), ("", "rw_score"), ("", "math_score")]),
    "MOCK_RESULTS": (1, [("PK,FK", "student_id"), ("PK", "mock_name"), ("PK", "taken_on"),
                         ("", "rw_score"), ("", "math_score")]),
}


class Diagram:
    def __init__(self, full):
        self.full = full
        self.w = 182 if full else 148
        self.gap = 92
        self.box, self.lines, self.boxes, self.labels = {}, [], [], []

    def rows(self, name):
        return [r for r in E[name][1] if self.full or r[0]]

    def height(self, name):
        return HEAD + ROW * len(self.rows(name)) + 6

    def col(self, n):
        return 14 + n * (self.w + self.gap)

    def place(self, name, col, top):
        x, h = self.col(col), self.height(name)
        self.box[name] = (x, top, self.w, h)
        rounded, rx = E[name][0], 13
        o = self.boxes
        o.append(f'<rect x="{x}" y="{top}" width="{self.w}" height="{h}" rx="{rx if rounded else 0}" fill="white"/>')
        if rounded:
            head = (f"M{x},{top+HEAD} V{top+rx} Q{x},{top} {x+rx},{top} H{x+self.w-rx} "
                    f"Q{x+self.w},{top} {x+self.w},{top+rx} V{top+HEAD} Z")
        else:
            head = f"M{x},{top} H{x+self.w} V{top+HEAD} H{x} Z"
        o.append(f'<path d="{head}" fill="#dbe5f1"/>')
        o.append(f'<rect x="{x}" y="{top}" width="{self.w}" height="{h}" rx="{rx if rounded else 0}" '
                 f'fill="none" stroke="#222" stroke-width="1.3"/>')
        o.append(f'<path d="M{x},{top+HEAD} H{x+self.w}" stroke="#222" stroke-width="1"/>')
        o.append(f'<text x="{x+self.w/2}" y="{top+15.5}" text-anchor="middle" font-weight="bold">{name}</text>')
        for i, (key, attr) in enumerate(self.rows(name)):
            y = top + HEAD + 14.5 + i * ROW
            o.append(f'<text x="{x+7}" y="{y}" font-weight="bold" font-size="10.5">{key}</text>')
            line = ' text-decoration="underline"' if "PK" in key else ""
            o.append(f'<text x="{x+50}" y="{y}"{line}>{attr}</text>')
        return top + h

    def side(self, name, side, at=0.5):
        x, y, w, h = self.box[name]
        return {"l": (x, y + h * at, -1, 0), "r": (x + w, y + h * at, 1, 0),
                "t": (x + w * at, y, 0, -1), "b": (x + w * at, y + h, 0, 1)}[side]

    def mark(self, p, card):
        """Maximum next to the box, minimum further out."""
        x, y, dx, dy = p
        px, py = -dy, dx
        s = 'stroke="#222" stroke-width="1.3" fill="none"'

        def bar(d):
            return (f'<path d="M{x+dx*d+px*6},{y+dy*d+py*6} L{x+dx*d-px*6},{y+dy*d-py*6}" {s}/>')
        many = card[1] == "N"
        out = [f'<path d="M{x},{y} L{x+dx*(24 if many else 18)},{y+dy*(24 if many else 18)}" {s}/>']
        if many:
            out.append(f'<path d="M{x+px*7},{y+py*7} L{x+dx*13},{y+dy*13} L{x-px*7},{y-py*7}" {s}/>')
        else:
            out.append(bar(8))
        d = 18 if many else 14
        if card[0] == "0":
            d += 1
            out.append(f'<circle cx="{x+dx*d}" cy="{y+dy*d}" r="4.5" stroke="#222" stroke-width="1.3" fill="white"/>')
        else:
            out.append(bar(d))
        self.labels += out

    def link(self, parent, child, pcard, ccard, solid, via=(), label="", at=None):
        a, b = parent, child
        pts = [(a[0], a[1]), *via, (b[0], b[1])]
        dash = "" if solid else ' stroke-dasharray="6 4"'
        # dashes start beyond the marks, which are drawn solid
        pts[0] = (a[0] + a[2] * 18, a[1] + a[3] * 18)
        pts[-1] = (b[0] + b[2] * 24, b[1] + b[3] * 24)
        d = "M" + " L".join(f"{x},{y}" for x, y in pts)
        self.lines.append(f'<path d="{d}" fill="none" stroke="#222" stroke-width="1.3"{dash}/>')
        self.mark(a, pcard)
        self.mark(b, ccard)
        if label:
            x, y, anchor = at
            self.labels.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" font-size="11" font-style="italic" '
                               f'stroke="white" stroke-width="4" paint-order="stroke">{label}</text>')

    def circle(self, x, y, exclusive):
        self.labels.append(f'<circle cx="{x}" cy="{y}" r="11" fill="white" stroke="#222" stroke-width="1.3"/>')
        if exclusive:
            self.labels.append(f'<path d="M{x-7.8},{y-7.8} L{x+7.8},{y+7.8} M{x-7.8},{y+7.8} L{x+7.8},{y-7.8}" '
                               f'stroke="#222" stroke-width="1.3"/>')

    def plain(self, d):
        self.lines.append(f'<path d="{d}" fill="none" stroke="#222" stroke-width="1.3"/>')

    def draw(self):
        S, v = self.side, 80          # v = vertical gap between rows
        h, w, g = self.height, self.w, self.gap
        # row 1
        y1 = 14
        self.place("CONTACT_PHONES", 0, y1)
        self.place("CONTACTS", 1, y1)
        uy = self.place("USERS", 2.5, y1)
        # row 2: subtypes, inquiries, channels
        y2 = max(uy + 50, y1 + h("CONTACTS") + v)
        self.place("CHANNELS", 0, y2)
        self.place("INQUIRIES", 1, y2)
        self.place("CONSULTANTS", 2, y2)
        self.place("TUTORS", 3, y2)
        # row 3
        y3 = y2 + h("INQUIRIES") + v
        self.place("QUESTION_TYPES", 0, y3)
        self.place("STUDENTS", 1, y3)
        self.place("COURSES", 2, y3)
        self.place("CLASSES", 3, y3)
        # row 4
        y4 = y3 + max(h("STUDENTS"), h("CLASSES")) + v
        self.place("TESTS", 0, y4)
        self.place("ATTEMPTS", 1, y4)
        self.place("ENROLLMENTS", 2, y4)
        # row 5
        y5 = y4 + h("ENROLLMENTS") + 34
        yo = y5 - (52 if self.full else 34)
        end_o = self.place("OFFICIAL_RESULTS", 3, yo)
        self.place("MOCK_RESULTS", 3, end_o + 46)
        yr = (yo + end_o + 46 + h("MOCK_RESULTS")) / 2 - h("RESULTS") / 2
        yr = max(yr, y5)
        self.place("RESULTS", 2, yr)
        bottom = max(yr + h("RESULTS"), end_o + 46 + h("MOCK_RESULTS"))

        def mid(name, off=0):
            x, y, bw, bh = self.box[name]
            return x + bw / 2, y + bh / 2 + off

        def level(p, q, f):                       # horizontal link at a shared height
            x, y, bw, bh = self.box[p]
            yy = y + bh * f
            xq, yq, bwq, bhq = self.box[q]
            left = x < xq
            return ((x + bw, yy, 1, 0), (xq, yy, -1, 0)) if left else ((x, yy, -1, 0), (xq + bwq, yy, 1, 0))

        def above(a, b, text):                    # label over a horizontal link
            xm = (a[0] + b[0]) / 2
            return dict(label=text, at=(xm, a[1] - 11, "middle"))

        def beside(a, b, text):
            return dict(label=text, at=(a[0] + 9, (a[1] + b[1]) / 2 + 2, "start"))

        a, b = level("CONTACTS", "CONTACT_PHONES", 0.5)
        self.link(a, b, "11", "1N", False, **above(a, b, "has"))
        a, b = S("CONTACTS", "b"), S("INQUIRIES", "t")
        self.link(a, b, "01", "1N", False, **beside(a, b, "makes"))
        a, b = level("CHANNELS", "INQUIRIES", 0.5)
        self.link(a, b, "11", "0N", False, **above(a, b, "brings"))
        a, b = level("CONSULTANTS", "INQUIRIES", 0.5)
        self.link(a, b, "01", "0N", False, **above(a, b, "handles"))
        a, b = S("INQUIRIES", "b"), S("STUDENTS", "t")
        self.link(a, b, "11", "0N", False, **beside(a, b, "leads to"))
        a, b = S("TUTORS", "b"), S("CLASSES", "t")
        self.link(a, b, "11", "0N", False, **beside(a, b, "teaches"))
        a, b = level("COURSES", "CLASSES", 0.5)
        self.link(a, b, "11", "0N", True, **above(a, b, "opens"))
        a, b = S("QUESTION_TYPES", "b"), S("TESTS", "t")
        self.link(a, b, "11", "0N", False, **beside(a, b, "covers"))
        a, b = level("TESTS", "ATTEMPTS", 0.5)
        self.link(a, b, "11", "0N", True, **above(a, b, "taken in"))
        a, b = S("STUDENTS", "b"), S("ATTEMPTS", "t")
        self.link(a, b, "11", "0N", True, **beside(a, b, "makes"))
        # classes -> enrollments: down, then left
        a = S("CLASSES", "b")
        b = S("ENROLLMENTS", "r", 0.38)
        self.link(a, b, "11", "0N", True, [(a[0], b[1])], label="has",
                  at=(a[0] + 9, a[1] + 42, "start"))
        # students -> enrollments and results: two lanes in the gap
        x0, sy, sw, sh = self.box["STUDENTS"]
        right = x0 + sw
        lane1, lane2 = right + g * 0.40, right + g * 0.62
        a = (right, sy + sh - 34, 1, 0)
        b = S("ENROLLMENTS", "l", 0.38)
        self.lane(a, b, lane2, "enrolls", 1)
        a = (right, sy + sh - 14, 1, 0)
        b = S("RESULTS", "l", 0.5)
        self.lane(a, b, lane1, "sits", -1)
        # inclusive subtypes of USERS
        ux, uyb = mid("USERS")[0], self.box["USERS"][1] + self.box["USERS"][3]
        cy = (uyb + y2) / 2 - 3
        for sub in ("CONSULTANTS", "TUTORS"):
            sx = mid(sub)[0]
            self.plain(f"M{ux},{cy} L{sx},{cy} L{sx},{y2}")
        self.plain(f"M{ux},{uyb} L{ux},{cy}")
        self.circle(ux, cy, False)
        # exclusive subtypes of RESULTS
        rx = self.box["RESULTS"][0] + w
        ry = mid("RESULTS")[1]
        cx = rx + g * 0.42
        for sub in ("OFFICIAL_RESULTS", "MOCK_RESULTS"):
            sy2 = mid(sub)[1]
            self.plain(f"M{cx},{ry} L{cx},{sy2} L{self.box[sub][0]},{sy2}")
        self.plain(f"M{rx},{ry} L{cx},{ry}")
        self.circle(cx, ry, True)
        self.labels.append(f'<text x="{cx+15}" y="{ry+4}" font-size="11" font-style="italic" '
                           f'stroke="white" stroke-width="4" paint-order="stroke">result_kind</text>')
        return self.legend(y4 + h("ATTEMPTS") + (70 if self.full else 40), bottom)

    def lane(self, a, b, x, label, side):
        """Line that turns down inside the gap; marks are kept short."""
        self.lines.append(f'<path d="M{a[0]},{a[1]} L{x},{a[1]} L{x},{b[1]} L{b[0]},{b[1]}" fill="none" '
                          f'stroke="#222" stroke-width="1.3"/>')
        n = len(self.labels)
        self.mark(a, "11")
        self.mark(b, "0N")
        for i in (n, len(self.labels) - 3):       # drop the straight stubs, the line is solid
            self.labels[i] = ""
        ym = (a[1] + b[1]) / 2 if side > 0 else b[1] - 40
        anchor = "start" if side > 0 else "end"
        self.labels.append(f'<text x="{x+6*side}" y="{ym}" text-anchor="{anchor}" font-size="11" font-style="italic" '
                           f'stroke="white" stroke-width="4" paint-order="stroke">{label}</text>')

    def legend(self, top, bottom):
        x = self.col(0)
        width = 2 * self.w + self.gap - 40 if not self.full else 2 * self.w + self.gap - 40
        o = self.boxes
        items = [("solid", "identifying relationship"), ("dash", "non-identifying relationship"),
                 ("round", "ID-dependent entity"), ("X", "exclusive subtypes, by result_kind"),
                 ("O", "inclusive subtypes")]
        hgt = 12 + 19 * len(items)
        top = max(top, bottom - hgt)
        o.append(f'<rect x="{x}" y="{top}" width="{width*0.78}" height="{hgt}" fill="#fafafa" stroke="#bbb"/>')
        for i, (kind, text) in enumerate(items):
            y = top + 16 + i * 19
            if kind in ("solid", "dash"):
                dash = ' stroke-dasharray="6 4"' if kind == "dash" else ""
                o.append(f'<path d="M{x+10},{y} H{x+46}" stroke="#222" stroke-width="1.3"{dash}/>')
            elif kind == "round":
                o.append(f'<rect x="{x+14}" y="{y-6}" width="28" height="12" rx="5" fill="#dbe5f1" stroke="#222"/>')
            else:
                o.append(f'<circle cx="{x+28}" cy="{y}" r="7" fill="white" stroke="#222" stroke-width="1.2"/>')
                if kind == "X":
                    o.append(f'<path d="M{x+23},{y-5} L{x+33},{y+5} M{x+23},{y+5} L{x+33},{y-5}" stroke="#222"/>')
            o.append(f'<text x="{x+56}" y="{y+4}" font-size="11">{text}</text>')
        return max(bottom, top + hgt)

    def save(self, path):
        height = self.draw() + 14
        width = self.col(3) + self.w + 14
        body = "\n".join(self.lines + self.boxes + self.labels)
        path.write_text(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" width="{width}" '
                        f'height="{height}" font-family="Liberation Sans, Arial, sans-serif" font-size="{FONT}">\n'
                        f'<rect width="100%" height="100%" fill="white"/>\n{body}\n</svg>\n', encoding="utf-8")


for full, name in ((False, "erd_keys.svg"), (True, "erd_full.svg")):
    Diagram(full).save(HERE / name)
