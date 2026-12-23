import io
from datetime import timedelta
from flask import Blueprint, abort, flash, g, jsonify, redirect, request, send_file, url_for
from werkzeug.security import generate_password_hash
from .. import db, forms, lookups, services, ui
from ..security import ADMINS, ROLES, STAFF, is_admin, login_required

bp = Blueprint("main", __name__)


@bp.get("/health")
def health():
    try:
        db.scalar("SELECT 1")
        return jsonify(status="ok", database="ok")
    except Exception:
        return jsonify(status="error", database="unreachable"), 503


def months_back(n=6):
    y, m = services.today().year, services.today().month
    out = []
    for _ in range(n):
        out.append(f"{y}-{m:02d}")
        y, m = (y, m - 1) if m > 1 else (y - 1, 12)
    return out[::-1]


def monthly_attendance(where="1=1", args=()):
    rows = db.query(f"""SELECT DATE_FORMAT(a.date,'%%Y-%%m') m, SUM(a.status='present') p, SUM(a.status<>'leave') t
        FROM attendance a WHERE {where} GROUP BY m""", args)
    found = {r["m"]: services.pct(r["p"], r["t"]) for r in rows}
    months = months_back()
    return ui.chart("Attendance by month (%)", "line", months, [("Present %", [found.get(m) for m in months])], "%")


def timetable_today(allocs):
    day = services.today().isoweekday()
    ids = [a["id"] for a in allocs]
    rows = []
    if ids and day <= 6:
        marks = ",".join(["%s"] * len(ids))
        labels = {a["id"]: a for a in allocs}
        for t in db.query(f"SELECT * FROM timetables WHERE day_of_week=%s AND allocation_id IN ({marks}) ORDER BY start_time", [day, *ids]):
            a = labels[t["allocation_id"]]
            hm = lambda v: f"{int(v.total_seconds()) // 3600:02d}:{int(v.total_seconds()) % 3600 // 60:02d}"
            rows.append([f"{hm(t['start_time'])}–{hm(t['end_time'])}", lookups.alloc_label(a), t["room"]])
    return ui.table(["Time", "Class", "Room"], rows, "Today's classes", "No classes scheduled today.")


def recent_announcements():
    from .comms import visible
    rows = [[ui.badge(a["category"]), ui.link(a["title"], url_for("comms.index")), f"{a['created_at']:%d %b}"] for a in visible(5)]
    return ui.table(["Type", "Announcement", "Date"], rows, "Latest announcements", "No announcements yet.")


@bp.get("/")
@login_required()
def dashboard():
    return {"student": student_dashboard, "faculty": faculty_dashboard}.get(g.user["role"], admin_dashboard)()


def admin_dashboard():
    count = lambda t, w="1=1": db.scalar(f"SELECT COUNT(*) FROM {t} WHERE {w}")
    fees = services.fee_rows()
    paid = sum(f["paid"] for f in fees)
    due = sum(max(f["balance"], 0) for f in fees)
    overdue = sum(f["balance"] for f in fees if f["status"] == "Overdue")
    att = db.one("SELECT SUM(status='present') p, SUM(status<>'leave') t FROM attendance")
    percent = services.pct(att["p"] or 0, att["t"])
    risk = services.at_risk()
    by_dept = db.query("""SELECT d.code, COUNT(st.id) n FROM departments d LEFT JOIN courses c ON c.department_id=d.id
        LEFT JOIN students st ON st.course_id=c.id AND st.status='active' GROUP BY d.id,d.code ORDER BY d.code""")
    perf = db.query("""SELECT c.code, SUM(m.marks_obtained) got, SUM(p.max_marks) mx FROM marks m JOIN exam_papers p ON p.id=m.paper_id
        JOIN examinations e ON e.id=p.exam_id JOIN courses c ON c.id=e.course_id WHERE e.published=1 GROUP BY c.id,c.code ORDER BY c.code""")
    activity = db.query("""SELECT l.action, l.created_at, u.name FROM activity_log l LEFT JOIN users u ON u.id=l.user_id
        ORDER BY l.id DESC LIMIT 8""")
    return ui.page(
        "Dashboard",
        ui.stats(("Students", count("students", "status='active'"), "mortarboard", "primary", url_for("people.students")),
                 ("Faculty", count("faculty"), "person-badge", "info", url_for("people.faculty_list")),
                 ("Departments", count("departments"), "building", "success", url_for("academics.departments")),
                 ("Courses", count("courses"), "journal-bookmark", "warning", url_for("academics.courses")),
                 ("Attendance", "—" if percent is None else f"{percent}%", "calendar-check", "success", url_for("attendance.report")),
                 ("Fees collected", f"₹{paid:,.0f}", "cash-coin", "primary", url_for("fees.index")),
                 ("Fees pending", f"₹{due:,.0f}", "hourglass-split", "warning", url_for("fees.index")),
                 ("At academic risk", len(risk), "exclamation-triangle", "danger", url_for("reports.risk"))),
        monthly_attendance(),
        ui.chart("Academic performance by course (average %)", "bar", [r["code"] for r in perf],
                 [("Average %", [services.pct(r["got"], r["mx"]) for r in perf])], "%"),
        ui.chart("Students by department", "doughnut", [r["code"] for r in by_dept], [("Students", [r["n"] for r in by_dept])]),
        ui.chart("Fee collection (₹)", "doughnut", ["Collected", "Pending (not yet due)", "Overdue"],
                 [("Amount", [float(paid), float(due - overdue), float(overdue)])]),
        ui.table(["When", "Who", "Activity"], [[f"{a['created_at']:%d %b %H:%M}", a["name"] or "System", a["action"]] for a in activity],
                 "Recent activity", "No activity recorded yet."),
        subtitle=f"{ROLES[g.user['role']]} overview")


def faculty_dashboard():
    allocs = lookups.allocations()
    pending = db.scalar("""SELECT COUNT(*) FROM submissions s JOIN assignments a ON a.id=s.assignment_id
        JOIN allocations al ON al.id=a.allocation_id WHERE al.faculty_id=%s AND s.graded_at IS NULL""", (g.faculty["id"],))
    students = {s["id"] for a in allocs for s in lookups.class_students(a["course_id"], a["semester"], a["section"])}
    risk = services.at_risk(faculty_id=g.faculty["id"])
    classes = [[a["course"], f"Sem {a['semester']}-{a['section']}", f"{a['code']} {a['subject']}",
                [ui.button("Mark attendance", url_for("attendance.mark", allocation=a["id"]), "calendar-check", "outline-primary")]]
               for a in allocs]
    return ui.page(
        "Dashboard",
        ui.stats(("My classes", len(allocs), "easel", "primary", url_for("attendance.mark")),
                 ("My students", len(students), "people", "info", url_for("people.students")),
                 ("To review", pending, "inbox", "warning", url_for("work.index")),
                 ("At risk", len(risk), "exclamation-triangle", "danger", url_for("reports.risk"))),
        timetable_today(allocs),
        ui.table(["Course", "Class", "Subject", ""], classes, "Assigned classes", "No classes assigned yet. Ask your administrator."),
        recent_announcements(), subtitle=f"Welcome, {g.user['name']}")


def student_dashboard():
    s = g.student
    services.send_fee_reminders(s["id"])
    db.commit()
    overall = services.overall_attendance(s["id"])
    subjects = services.attendance_by_subject(s["id"])
    result = services.results_for(s["id"])
    fees = services.fee_rows("f.student_id=%s", (s["id"],))
    balance = sum(max(f["balance"], 0) for f in fees)
    from .work import assignments_for
    open_work = [a for a in assignments_for() if a["state"] == "Open"]
    blocks = [ui.stats(
        ("Attendance", "—" if overall["percent"] is None else f"{overall['percent']}%", "calendar-check", "success", url_for("attendance.index")),
        ("CGPA", result["cgpa"] if result["cgpa"] is not None else "—", "award", "primary", url_for("exams.results")),
        ("Fee balance", f"₹{balance:,.0f}", "cash-coin", "warning", url_for("fees.index")),
        ("Pending assignments", len(open_work), "journal-text", "danger", url_for("work.index")))]
    limit = services.current_app.config["LOW_ATTENDANCE"]
    if overall["percent"] is not None and overall["percent"] < limit:
        blocks.append(ui.note(f"Your attendance is {overall['percent']}%, below {limit:g}%. Attend the next {overall['need']} "
                              "classes without a break to recover.", "danger"))
    else:
        p = services.attendance_prediction(s["id"])
        if p and p["warning"]:
            blocks.append(ui.note(f"Early warning: you attended {p['recent_rate']}% of your last {p['window']} classes. If the next "
                                  f"{p['ahead']} go the same way, attendance becomes {p['projected']}%.", "warning"))
    blocks += [ui.chart("Attendance by subject (%)", "bar", [r["code"] for r in subjects], [("Present %", [r["percent"] for r in subjects])], "%"),
               monthly_attendance("a.student_id=%s", (s["id"],)),
               timetable_today(lookups.allocations()), recent_announcements()]
    return ui.page("Dashboard", *blocks, subtitle=f"{g.user['name']} · {s['student_code']}")


@bp.get("/search")
@login_required(*STAFF)
def search():
    """Live suggestions for the top search bar."""
    from .people import search_students
    q = (request.args.get("q") or "").strip()[:60]
    if len(q) < 2:
        return jsonify([])
    rows, _ = search_students({"q": q}, limit=8)
    return jsonify([{"name": r["name"], "meta": f"{r['student_code']} · {r['course']} Sem {r['semester']}",
                     "url": url_for("people.student", student_id=r["id"])} for r in rows])


def can_read_file(fid):
    u = g.user
    if is_admin():
        return True
    for row in db.query("SELECT * FROM students WHERE photo_file_id=%s", (fid,)):
        return row["user_id"] == u["id"] or (u["role"] == "faculty" and lookups.teaches(row))
    for row in db.query("SELECT user_id FROM faculty WHERE photo_file_id=%s", (fid,)):
        return row["user_id"] == u["id"]
    mine = {a["id"] for a in lookups.allocations()}
    for row in db.query("SELECT allocation_id FROM assignments WHERE file_id=%s", (fid,)):
        return row["allocation_id"] in mine
    for row in db.query("""SELECT s.student_id, a.allocation_id FROM submissions s JOIN assignments a ON a.id=s.assignment_id
                           WHERE s.file_id=%s""", (fid,)):
        if u["role"] == "student":
            return row["student_id"] == g.student["id"]
        return row["allocation_id"] in mine
    return False


@bp.get("/files/<int:file_id>")
@login_required()
def file(file_id):
    if not can_read_file(file_id):
        abort(403)
    f = db.one("SELECT * FROM files WHERE id=%s", (file_id,)) or abort(404)
    return send_file(io.BytesIO(f["data"]), mimetype=f["mime"], download_name=f["original_name"],
                     as_attachment=not f["mime"].startswith("image/"))


@bp.get("/notifications")
@login_required()
def notifications():
    rows = db.query("SELECT * FROM notifications WHERE user_id=%s ORDER BY id DESC LIMIT 100", (g.user["id"],))
    data = [[ui.badge("New", "primary") if not n["is_read"] else "", ui.link(n["title"], n["link"]) if n["link"] else n["title"],
             n["body"], f"{n['created_at']:%d %b %H:%M}"] for n in rows]
    return ui.page("Notifications", ui.table(["", "Title", "Details", "When"], data, empty="You have no notifications."),
                   actions=[ui.button("Mark all as read", url_for("main.read_all"), "check2-all", method="post") if rows else None])


@bp.post("/notifications/read")
@login_required()
def read_all():
    db.execute("UPDATE notifications SET is_read=1 WHERE user_id=%s", (g.user["id"],))
    db.commit()
    flash("All notifications marked as read.", "success")
    return redirect(url_for("main.notifications"))


# ---------- accounts (super admin) ----------
@bp.route("/accounts", methods=["GET", "POST"])
@login_required("super_admin")
def accounts():
    if request.method == "POST":
        name = forms.text("name", "Name", max_len=100)
        db.insert("users", {"name": name, "email": forms.email(), "role": forms.choice("role", "Role", ADMINS),
                            "password_hash": generate_password_hash(forms.password()), "must_change_password": 1,
                            "created_at": services.now()})
        services.log(f"Created administrator account for {name}")
        db.commit()
        flash("Administrator created. They must change the password at first sign-in.", "success")
        return redirect(url_for("main.accounts"))
    q = (request.args.get("q") or "").strip()
    rows = db.query("SELECT * FROM users WHERE name LIKE %s OR email LIKE %s ORDER BY FIELD(role,'super_admin','college_admin','faculty','student'), name LIMIT 300",
                    (f"%{q}%", f"%{q}%"))
    data = [[r["name"], r["email"], ROLES[r["role"]], ui.badge("active" if r["is_active"] else "inactive"), services_dt(r["last_login"]),
             [ui.button("Reset password", url_for("main.account_edit", user_id=r["id"]), "key", "outline-primary"),
              None if r["id"] == g.user["id"] else ui.button("Disable" if r["is_active"] else "Enable", url_for("main.account_toggle", user_id=r["id"]),
                        "power", "outline-warning", "post", f"Change sign-in access for {r['name']}?")]] for r in rows]
    add = ui.form([ui.field("name", "Name", col=3), ui.field("email", "Email", "email", col=3),
                   ui.field("role", "Role", options=[(k, ROLES[k]) for k in ADMINS], value="college_admin", col=3),
                   ui.field("password", "Temporary password", "password", col=3)], "Add administrator", submit="Create")
    return ui.page("User accounts", ui.filters(ui.field("q", "Search name or email")), ui.table(
        ["Name", "Email", "Role", "Status", "Last sign-in", ""], data), add)


def services_dt(v):
    return f"{v:%d %b %Y %H:%M}" if v else "Never"


@bp.route("/accounts/<int:user_id>", methods=["GET", "POST"])
@login_required("super_admin")
def account_edit(user_id):
    u = db.one("SELECT * FROM users WHERE id=%s", (user_id,)) or abort(404)
    if request.method == "POST":
        db.update("users", user_id, {"password_hash": generate_password_hash(forms.password()), "must_change_password": 1,
                                     "session_version": u["session_version"] + 1, "failed_logins": 0, "locked_until": None})
        services.log(f"Reset password for {u['name']}")
        db.commit()
        flash("Password reset.", "success")
        return redirect(url_for("main.accounts") if user_id != g.user["id"] else url_for("auth.login"))
    return ui.page(f"Reset password: {u['name']}", ui.form([ui.field("password", "Temporary password", "password")],
                                                           cancel=url_for("main.accounts")))


@bp.post("/accounts/<int:user_id>/toggle")
@login_required("super_admin")
def account_toggle(user_id):
    u = db.one("SELECT * FROM users WHERE id=%s", (user_id,)) or abort(404)
    if user_id == g.user["id"]:
        raise forms.Invalid("You cannot disable your own account.")
    db.update("users", user_id, {"is_active": 0 if u["is_active"] else 1, "session_version": u["session_version"] + 1})
    services.log(f"{'Disabled' if u['is_active'] else 'Enabled'} account {u['name']}")
    db.commit()
    flash("Account updated.", "success")
    return redirect(url_for("main.accounts"))
