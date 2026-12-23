"""Integration tests against a real MySQL/MariaDB database, which is wiped on each run.
   TEST_MYSQL_DATABASE (default sms_test) plus the usual MYSQL_HOST/USER/PASSWORD."""
import io
import os
import re
from datetime import timedelta

import pytest

os.environ["MYSQL_DATABASE"] = os.getenv("TEST_MYSQL_DATABASE", "sms_test")
os.environ.pop("MYSQL_URL", None)
os.environ.update(SEED_DEMO_DATA="true", DEMO_PASSWORD="Demo@12345", SUPERADMIN_EMAIL="", SUPERADMIN_PASSWORD="")

from app import create_app, db, services  # noqa: E402
from app.seed import bootstrap  # noqa: E402

PW = "Demo@12345"


@pytest.fixture(scope="module")
def app():
    app = create_app({"TESTING": True})
    assert "test" in app.config["DB"]["database"], "refusing to wipe a non-test database"
    with app.app_context():
        with db.conn().cursor() as cur:
            cur.execute("SET FOREIGN_KEY_CHECKS=0")
            cur.execute("SHOW TABLES")
            for row in cur.fetchall():
                cur.execute(f"DROP TABLE `{next(iter(row.values()))}`")
            cur.execute("SET FOREIGN_KEY_CHECKS=1")
    bootstrap(app)
    return app


def sql(app, query, *args):
    with app.app_context():
        rows = db.query(query, args)
        return rows


def token(client, path="/login"):
    client.get(path)
    with client.session_transaction() as s:
        return s["_csrf"]


def login(app, email, password=PW):
    c = app.test_client()
    r = c.post("/login", data={"email": email, "password": password, "_csrf": token(c)})
    assert r.status_code == 302, f"login failed for {email}"
    return c


def post(c, url, data=None, **kw):
    with c.session_transaction() as s:
        s.setdefault("_csrf", "t")
        t = s["_csrf"]
    return c.post(url, data=dict(data or {}, _csrf=t), follow_redirects=True, **kw)


def ok(response, *texts):
    assert response.status_code == 200, response.status_code
    body = response.get_data(as_text=True)
    for t in texts:
        assert t in body, f"missing {t!r}: {re.findall(r'toast-body[^>]*>([^<]+)', body)}"
    return body


ADMIN, SUPER, FAC, STU = "admin@demo.edu", "super@demo.edu", "faculty1@demo.edu", "student1@demo.edu"


@pytest.mark.parametrize("email", [SUPER, ADMIN, FAC, "faculty3@demo.edu", STU, "student4@demo.edu"])
def test_every_link_works_for_each_role(app, email):
    c = login(app, email)
    seen, queue = set(), ["/"]
    while queue:
        url = queue.pop()
        if url in seen:
            continue
        seen.add(url)
        r = c.get(url, follow_redirects=True)
        assert r.status_code == 200, f"{email} {url} -> {r.status_code}"
        if r.mimetype == "text/html":
            html = r.get_data(as_text=True)
            with c.session_transaction() as sess:
                expected = sess["_csrf"]
            for f in re.findall(r'<form[^>]*method="post"[^>]*>.*?</form>', html, re.S):
                assert f'name="_csrf" value="{expected}"' in f, f"form without valid CSRF token on {url}"
            for href in re.findall(r'href="(/[^"]*)"', r.get_data(as_text=True)):
                href = href.replace("&amp;", "&")
                # one example of each id-based page is enough
                shape = re.sub(r"\d+", "N", href)
                if not href.startswith("/static/") and sum(re.sub(r"\d+", "N", u) == shape for u in seen | set(queue)) < 4:
                    queue.append(href)
    assert len(seen) >= 8


def test_login_protection(app):
    c = app.test_client()
    assert c.get("/students").status_code == 302
    r = c.post("/login", data={"email": ADMIN, "password": PW})
    assert r.status_code == 400  # CSRF token required
    t = token(c)
    for _ in range(5):
        ok(c.post("/login", data={"email": "faculty4@demo.edu", "password": "wrong", "_csrf": t}), "Incorrect")
    ok(c.post("/login", data={"email": "faculty4@demo.edu", "password": PW, "_csrf": t}), "Too many failed")


def test_role_restrictions(app):
    student, faculty, admin = login(app, STU), login(app, FAC), login(app, ADMIN)
    for url in ["/students", "/faculty", "/departments", "/reports/", "/accounts", "/students/new", "/search?q=ai"]:
        assert student.get(url).status_code == 403, url
    for url in ["/faculty", "/fees/", "/accounts", "/students/new", "/reports/?kind=fees"]:
        assert faculty.get(url).status_code == 403, url
    assert admin.get("/accounts").status_code == 403
    ids = {r["email"]: r["id"] for r in sql(app, "SELECT st.id,u.email FROM students st JOIN users u ON u.id=st.user_id")}
    assert student.get(f"/students/{ids[STU]}").status_code == 200
    assert student.get(f"/students/{ids['student2@demo.edu']}").status_code == 403
    assert student.get(f"/results/{ids['student2@demo.edu']}/card").status_code == 403
    assert faculty.get(f"/students/{ids['student3@demo.edu']}").status_code == 403  # a commerce student, not taught by faculty1
    other_fee = sql(app, "SELECT id FROM fees WHERE student_id=%s", ids["student2@demo.edu"])[0]["id"]
    assert student.get(f"/fees/{other_fee}").status_code == 403


def test_student_crud_duplicates_and_search(app):
    admin = login(app, ADMIN)
    course = sql(app, "SELECT id FROM courses WHERE code='BCA'")[0]["id"]
    form = dict(name="Test Person", email="tp@demo.edu", password="Temp@12345", course_id=course, semester=3, section="a",
                dob="2005-04-05", gender="Male", phone="9876543210", admission_date="2025-07-01", status="active",
                photo=(io.BytesIO(b"\x89PNG\r\n\x1a\n" + b"0" * 50), "me.png"))
    ok(post(admin, "/students/new", form), "Student added with ID")
    s = sql(app, "SELECT st.* FROM students st JOIN users u ON u.id=st.user_id WHERE u.email='tp@demo.edu'")[0]
    assert re.fullmatch(r"\d{4}-BCA-001", s["student_code"]) and s["section"] == "A" and s["photo_file_id"]
    assert admin.get(f"/files/{s['photo_file_id']}").status_code == 200
    assert login(app, STU).get(f"/files/{s['photo_file_id']}").status_code == 403
    form.pop("photo")
    ok(post(admin, "/students/new", form), "already exists")
    ok(post(admin, "/students/new", dict(form, email="tp2@demo.edu")), "same name and date of birth")
    ok(post(admin, "/students/new", dict(form, email="bad")), "not a valid email")
    ok(post(admin, "/students/new", dict(form, email="x@demo.edu", phone="12")), "10 to 14 digits")
    ok(post(admin, "/students/new", dict(form, email="x@demo.edu", name="Other", semester=9)), "only 6 semesters")
    assert sql(app, "SELECT COUNT(*) n FROM users WHERE email='x@demo.edu'")[0]["n"] == 0  # rolled back
    ok(post(admin, f"/students/{s['id']}/edit", dict(form, name="Renamed Person")), "Student updated", "Renamed Person")
    assert admin.get("/search?q=renamed bca").get_json()[0]["name"] == "Renamed Person"
    assert admin.get("/search?q=%25%25").get_json() == []
    assert admin.get("/students?format=xlsx").data[:2] == b"PK"
    assert admin.get("/students?format=pdf").data[:4] == b"%PDF"
    # first sign-in forces a password change
    fresh = login(app, "tp@demo.edu", "Temp@12345")
    assert fresh.get("/").headers["Location"].endswith("/profile")
    ok(post(fresh, "/profile", {"form": "password", "current": "Temp@12345", "new": "Better@123", "confirm": "Better@123"}), "Password changed")
    ok(post(fresh, "/profile", {"phone": "9999999999", "address": "New address"}), "Profile updated")
    ok(post(admin, f"/students/{s['id']}/delete"), "Student deleted")
    assert not sql(app, "SELECT id FROM users WHERE email='tp@demo.edu'")
    assert fresh.get("/").status_code == 302
    paid = sql(app, "SELECT f.student_id i FROM payments p JOIN fees f ON f.id=p.fee_id LIMIT 1")[0]["i"]
    ok(post(admin, f"/students/{paid}/delete"), "payment records")


def test_academic_crud_and_constraints(app):
    admin = login(app, ADMIN)
    ok(post(admin, "/departments", {"code": "PHY", "name": "Physics"}), "saved")
    ok(post(admin, "/departments", {"code": "PHY", "name": "Physics 2"}), "already exists")
    d = sql(app, "SELECT id FROM departments WHERE code='PHY'")[0]["id"]
    ok(post(admin, f"/departments?edit={d}", {"code": "PHY", "name": "Applied Physics"}), "Applied Physics")
    ok(post(admin, "/courses", {"department_id": d, "code": "BPH", "name": "B.Sc Physics", "duration_semesters": 6, "semester_fee": "15000"}), "saved")
    c = sql(app, "SELECT id FROM courses WHERE code='BPH'")[0]["id"]
    ok(post(admin, "/subjects", {"course_id": c, "semester": 1, "code": "PH101", "name": "Mechanics", "credits": 4}), "saved")
    su = sql(app, "SELECT id FROM subjects WHERE code='PH101'")[0]["id"]
    ok(post(admin, "/faculty/new", {"name": "New Teacher", "email": "nt@demo.edu", "password": "Temp@12345", "employee_code": "e99",
                                    "department_id": d, "designation": "Lecturer", "phone": "9876500000"}), "Faculty saved")
    f = sql(app, "SELECT id FROM faculty WHERE employee_code='E99'")[0]["id"]
    ok(post(admin, f"/faculty/{f}/edit", {"name": "New Teacher", "email": "nt@demo.edu", "employee_code": "E99", "department_id": d,
                                          "designation": "Senior Lecturer", "phone": "9876500000"}), "Senior Lecturer")
    ok(post(admin, "/allocations", {"subject_id": su, "section": "A", "faculty_id": f}), "Allocation saved")
    al = sql(app, "SELECT id FROM allocations WHERE subject_id=%s", su)[0]["id"]
    ok(post(admin, f"/departments/{d}/delete"), "in use")
    ok(post(admin, f"/faculty/{f}/delete"), "reassign")
    period = {"allocation_id": al, "day_of_week": 6, "start_time": "14:00", "end_time": "15:00", "room": "P1"}
    ok(post(admin, "/timetable", period), "Period added")
    ok(post(admin, "/timetable", dict(period, start_time="14:30", end_time="15:30", room="P2")), "already has a class")
    ok(post(admin, "/timetable", dict(period, start_time="16:00", end_time="15:00")), "after start")
    ok(post(admin, "/faculty-attendance", {f"status_{r['id']}": "present" for r in sql(app, "SELECT id FROM faculty")}), "saved")
    t = sql(app, "SELECT id FROM timetables WHERE allocation_id=%s", al)[0]["id"]
    for url in [f"/timetable/{t}/delete", f"/allocations/{al}/delete", f"/faculty/{f}/delete", f"/subjects/{su}/delete",
                f"/courses/{c}/delete", f"/departments/{d}/delete"]:
        ok(post(admin, url), "deleted")


def first_alloc(app):
    return sql(app, """SELECT al.id, al.subject_id, su.course_id FROM allocations al JOIN faculty f ON f.id=al.faculty_id JOIN users u ON u.id=f.user_id
        JOIN subjects su ON su.id=al.subject_id WHERE u.email=%s ORDER BY al.id""", FAC)[0]


def test_attendance_calculation_and_marking(app):
    with app.app_context():
        a = services.attendance_outlook(6, 4, 75)
        assert (a["percent"], a["need"]) == (60.0, 6)  # (6+6)/(10+6) = 75%
        a = services.attendance_outlook(9, 1, 75)
        assert (a["percent"], a["can_miss"]) == (90.0, 2)  # 9/12 = 75%
        assert services.attendance_outlook(0, 0, 75)["percent"] is None
        assert services.attendance_outlook(3, 1, 75)["need"] == 0
    faculty = login(app, FAC)
    al = first_alloc(app)
    studs = sql(app, "SELECT id FROM students WHERE course_id=%s", al["course_id"])
    data = {f"status_{s['id']}": "present" for s in studs}
    data[f"status_{studs[0]['id']}"] = "leave"
    with app.app_context():
        today = services.today()
        before = services.attendance_outlook(0, 0)
    url = f"/attendance/mark?allocation={al['id']}&date={today}"
    ok(post(faculty, url, data), "Attendance saved")
    ok(post(faculty, url, data), "Attendance saved")  # editing does not duplicate
    n = sql(app, "SELECT COUNT(*) n FROM attendance WHERE subject_id=%s AND date=%s", al["subject_id"], today)[0]["n"]
    assert n == len(studs) and before["total"] == 0
    ok(post(faculty, f"/attendance/mark?allocation={al['id']}&date={today + timedelta(1)}", data), "future date")
    other = sql(app, "SELECT al.id FROM allocations al JOIN subjects s ON s.id=al.subject_id WHERE s.course_id<>%s AND al.faculty_id<>(SELECT faculty_id FROM allocations WHERE id=%s)", al["course_id"], al["id"])[0]["id"]
    assert faculty.get(f"/attendance/mark?allocation={other}").status_code == 403
    assert faculty.get(f"/attendance/report?allocation={al['id']}&format=xlsx").data[:2] == b"PK"
    assert faculty.get(f"/attendance/report?allocation={al['id']}&format=pdf").data[:4] == b"%PDF"
    assert login(app, STU).get("/attendance/mine?format=pdf").data[:4] == b"%PDF"


def test_marks_grades_and_publishing(app):
    with app.app_context():
        assert [services.grade_for(p)[1] for p in (95, 90, 89.9, 70, 60, 55, 50, 49.9)] == [10, 10, 9, 8, 7, 6, 5, 0]
        assert services.grade_for(99, False) == ("F", 0)
    admin, faculty = login(app, ADMIN), login(app, FAC)
    course = first_alloc(app)["course_id"]
    ok(post(admin, "/exams", {"name": "Unit Test X", "type": "internal", "course_id": course, "semester": 3, "academic_year": "2026-27"}), "Examination saved")
    e = sql(app, "SELECT id FROM examinations WHERE name='Unit Test X'")[0]["id"]
    sub = first_alloc(app)["subject_id"]
    paper = {"subject_id": sub, "exam_date": "2027-02-01", "start_time": "10:00", "end_time": "11:00", "max_marks": 50, "pass_marks": 20}
    ok(post(admin, f"/exams/{e}", dict(paper, pass_marks=60)), "cannot exceed")
    ok(post(admin, f"/exams/{e}", paper), "Paper added")
    p = sql(app, "SELECT id FROM exam_papers WHERE exam_id=%s", e)[0]["id"]
    ok(post(admin, f"/exams/{e}/publish"), "Enter marks before")
    studs = sql(app, "SELECT id FROM students WHERE course_id=%s", course)
    ok(post(faculty, f"/marks/{p}", {f"m_{studs[0]['id']}": "51"}), "between 0 and 50")
    ok(post(faculty, f"/marks/{p}", {f"m_{studs[0]['id']}": "45", f"a_{studs[1]['id']}": "1"}), "Marks saved")
    assert sql(app, "SELECT COUNT(*) n FROM marks WHERE paper_id=%s", p)[0]["n"] == 2
    ok(post(admin, f"/exams/{e}/publish"), "Results published")
    ok(post(faculty, f"/marks/{p}", {f"m_{studs[0]['id']}": "1"}), "Results are published")
    with app.test_request_context():
        r = services.results_for(studs[0]["id"])
        done = [x for s in r["semesters"].values() for x in s["subjects"] if x["points"] is not None]
        assert r["cgpa"] == round(sum(x["credits"] * x["points"] for x in done) / sum(x["credits"] for x in done), 2)
    student = login(app, STU)
    ok(student.get("/results"), "CGPA")
    sid = sql(app, "SELECT st.id FROM students st JOIN users u ON u.id=st.user_id WHERE u.email=%s", STU)[0]["id"]
    assert student.get(f"/results/{sid}/card").data[:4] == b"%PDF"
    ok(post(admin, f"/exams/{e}/delete"), "deleted")


def test_fee_payments_and_receipts(app):
    admin, student = login(app, ADMIN), login(app, STU)
    st = sql(app, "SELECT st.id, st.student_code FROM students st JOIN users u ON u.id=st.user_id WHERE u.email=%s", STU)[0]
    fee_form = {"title": "Lab fee", "due_date": "2027-01-15", "semester": 3, "student_code": st["student_code"], "amount": "1000"}
    ok(post(admin, "/fees/assign", fee_form), "assigned to 1")
    ok(post(admin, "/fees/assign", fee_form), "already assigned")
    fee = sql(app, "SELECT id FROM fees WHERE title='Lab fee'")[0]["id"]
    with app.app_context():
        day = str(services.today())
    pay = {"amount": "400", "method": "UPI", "reference": "REF-1", "paid_on": day}
    ok(post(admin, f"/fees/{fee}", dict(pay, amount="1500")), "exceeds")
    ok(post(admin, f"/fees/{fee}", dict(pay, amount="-5")), "between")
    ok(post(admin, f"/fees/{fee}", dict(pay, amount="NaN")), "between")
    ok(post(admin, f"/fees/{fee}", dict(pay, reference="")), "Reference is required")
    ok(post(admin, f"/fees/{fee}", pay), "Payment recorded", "Partial")
    ok(post(admin, f"/fees/{fee}", pay), "already exists")  # same transaction reference
    ok(post(admin, f"/fees/{fee}", {"amount": "600", "method": "Cash", "paid_on": day}), "Paid")
    pid = sql(app, "SELECT id FROM payments WHERE fee_id=%s ORDER BY id", fee)[0]["id"]
    assert student.get(f"/fees/receipt/{pid}").data[:4] == b"%PDF"
    assert login(app, "student2@demo.edu").get(f"/fees/receipt/{pid}").status_code == 403
    assert post(student, f"/fees/{fee}", pay).status_code == 403
    ok(post(admin, f"/fees/{fee}/edit", {"title": "Lab fee", "amount": "500", "due_date": "2027-01-15"}), "cannot be less")
    ok(post(admin, f"/fees/{fee}/delete"), "in use")
    ok(post(admin, "/fees/remind"), "due or overdue")
    assert student.get("/fees/history?format=xlsx").data[:2] == b"PK"


def test_assignments_uploads_and_access(app):
    faculty, student = login(app, FAC), login(app, STU)
    al = first_alloc(app)
    with app.app_context():
        due = (services.now() + timedelta(3)).strftime("%Y-%m-%dT%H:%M")
    ok(post(faculty, "/assignments/", {"allocation_id": al["id"], "title": "Upload test", "description": "Do it", "due_at": due, "max_marks": 10}), "Assignment created")
    a = sql(app, "SELECT id FROM assignments WHERE title='Upload test'")[0]["id"]
    ok(post(student, f"/assignments/{a}", {"file": (io.BytesIO(b"MZ evil"), "x.exe")}), "must be one of")
    ok(post(student, f"/assignments/{a}", {"file": (io.BytesIO(b"not really"), "x.pdf")}), "does not match")
    ok(post(student, f"/assignments/{a}", {"file": (io.BytesIO(b"%PDF-1.4 v1"), "work.pdf")}), "Submitted successfully")
    ok(post(student, f"/assignments/{a}", {"file": (io.BytesIO(b"%PDF-1.4 v2"), "work2.pdf")}), "Submitted successfully")
    subs = sql(app, "SELECT * FROM submissions WHERE assignment_id=%s", a)
    assert len(subs) == 1
    fid = subs[0]["file_id"]
    assert student.get(f"/files/{fid}").data == b"%PDF-1.4 v2"
    assert faculty.get(f"/files/{fid}").status_code == 200
    assert login(app, "student2@demo.edu").get(f"/files/{fid}").status_code == 403
    assert login(app, "faculty3@demo.edu").get(f"/files/{fid}").status_code == 403
    ok(post(faculty, f"/assignments/submission/{subs[0]['id']}", {"marks": "11"}), "between 0 and 10")
    ok(post(faculty, f"/assignments/submission/{subs[0]['id']}", {"marks": "8", "feedback": "Good work"}), "saved")
    ok(student.get(f"/assignments/{a}"), "Good work")
    ok(post(faculty, f"/assignments/{a}/delete"), "Assignment deleted")


def test_communication_and_accounts(app):
    faculty, student, boss = login(app, FAC), login(app, STU), login(app, SUPER)
    al = first_alloc(app)
    cls = sql(app, "SELECT course_id FROM subjects WHERE id=%s", al["subject_id"])[0]["course_id"]
    msg = {"title": "Bring lab record", "body": "<script>x</script>", "category": "Message", "audience": "class", "class_key": f"{cls}-3-A"}
    ok(post(faculty, "/announcements/", msg), "notifications sent")
    body = ok(student.get("/announcements/"), "Bring lab record")
    assert "<script>x</script>" not in body
    ok(student.get("/notifications"), "Bring lab record")
    ok(post(faculty, "/announcements/", dict(msg, audience="everyone")), "valid audience")
    assert post(student, "/announcements/", msg).status_code == 403
    ok(post(boss, "/accounts", {"name": "Second Admin", "email": "a2@demo.edu", "role": "college_admin", "password": "Temp@12345"}), "created")
    uid = sql(app, "SELECT id FROM users WHERE email='a2@demo.edu'")[0]["id"]
    second = login(app, "a2@demo.edu", "Temp@12345")
    ok(post(boss, f"/accounts/{uid}/toggle"), "updated")
    assert second.get("/").status_code == 302


def test_reports_logout_and_health(app):
    admin = login(app, ADMIN)
    for kind in ["performance", "attendance", "progress", "risk", "fees", "departments"]:
        ok(admin.get(f"/reports/?kind={kind}"))
        assert admin.get(f"/reports/?kind={kind}&format=pdf").data[:4] == b"%PDF"
        assert admin.get(f"/reports/?kind={kind}&format=xlsx").data[:2] == b"PK"
    assert app.test_client().get("/health").get_json()["database"] == "ok"
    with admin.session_transaction() as s:
        saved = dict(s)
    post(admin, "/logout")
    assert admin.get("/").status_code == 302
    replay = app.test_client()
    with replay.session_transaction() as s:
        s.update(saved)
    assert replay.get("/").status_code == 302  # old cookie is dead after sign-out
