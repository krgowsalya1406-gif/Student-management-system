import calendar
from datetime import datetime
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from .. import db, exports, forms, lookups, services, ui
from ..security import STAFF, login_required

bp = Blueprint("attendance", __name__, url_prefix="/attendance")
STATUSES = ["present", "absent", "leave"]


def formula_note():
    limit = services.current_app.config["LOW_ATTENDANCE"]
    return ui.note(f"Attendance % = present ÷ (present + absent) × 100. Approved leave is not counted. Alerts apply below {limit:g}%.")


@bp.get("/")
@login_required()
def index():
    if g.user["role"] != "student":
        return redirect(url_for("attendance.mark"))
    sid = g.student["id"]
    subjects = services.attendance_by_subject(sid)
    history = db.query("""SELECT a.date, a.status, s.code, s.name FROM attendance a JOIN subjects s ON s.id=a.subject_id
        WHERE a.student_id=%s ORDER BY a.date DESC, s.code LIMIT 60""", (sid,))
    pred = services.attendance_prediction(sid)
    blocks = [formula_note()]
    if pred:
        blocks.append(ui.note(f"Projection: you attended {pred['recent_rate']}% of your last {pred['window']} classes. At that rate over the "
                              f"next {pred['ahead']} classes your overall attendance would be {pred['projected']}%.",
                              "warning" if pred["warning"] else "secondary"))
    advice = lambda a: f"Attend next {a['need']}" if a["need"] else f"Can miss {a['can_miss']}"
    blocks += [ui.table(["Subject", "Present", "Absent", "Leave", "Attendance", "What you need"],
                        [[f"{a['code']} {a['name']}", a["present"], a["absent"], a["leave"],
                          ui.badge(f"{a['percent']}%", "danger" if a["need"] else "success") if a["total"] else "—",
                          advice(a) if a["total"] else "—"] for a in subjects], "Subject-wise", "No attendance recorded yet."),
               ui.table(["Date", "Subject", "Status"], [[f"{h['date']:%d %b %Y}", f"{h['code']} {h['name']}", ui.badge(h["status"])] for h in history],
                        "Recent classes")]
    return ui.page("My attendance", *blocks, actions=[ui.button("Download report", url_for("attendance.mine", format="pdf"), "download", "outline-primary")])


@bp.get("/mine")
@login_required("student")
def mine():
    rows = [[f"{a['code']} {a['name']}", a["present"], a["absent"], a["leave"], f"{a['percent']}%" if a["total"] else "—"]
            for a in services.attendance_by_subject(g.student["id"])]
    return exports.export("xlsx" if request.args.get("format") == "xlsx" else "pdf", "Attendance report",
                          ["Subject", "Present", "Absent", "Leave", "Attendance"], rows, "my-attendance",
                          [f"{g.user['name']} ({g.student['student_code']})", "Percentage = present / (present + absent)."])


def chosen_allocation(allocs):
    wanted = ui.arg_int("allocation")
    if wanted:
        return lookups.allocation(wanted)
    return allocs[0] if allocs else None


def picker(allocs, current, *extra):
    f = ui.filters(ui.field("allocation", "Class and subject", options=[(a["id"], lookups.alloc_label(a)) for a in allocs], col=6), *extra)
    f["fields"][0]["value"] = str(current["id"])
    return f


@bp.route("/mark", methods=["GET", "POST"])
@login_required(*STAFF)
def mark():
    allocs = lookups.allocations()
    alloc = chosen_allocation(allocs)
    if not alloc:
        return ui.page("Mark attendance", ui.note("No classes are allocated yet.", "warning"))
    try:
        date = datetime.strptime(request.args.get("date") or "", "%Y-%m-%d").date()
    except ValueError:
        date = services.today()
    if date > services.today():
        raise forms.Invalid("Attendance cannot be marked for a future date.")
    students = lookups.class_students(alloc["course_id"], alloc["semester"], alloc["section"])
    saved = {r["student_id"]: r["status"] for r in db.query("SELECT student_id,status FROM attendance WHERE subject_id=%s AND date=%s",
                                                            (alloc["subject_id"], date))}
    here = url_for("attendance.mark", allocation=alloc["id"], date=date)
    if request.method == "POST":
        if not students:
            raise forms.Invalid("There are no active students in this class.")
        for s in students:
            status = forms.choice(f"status_{s['id']}", "Status", STATUSES)
            db.execute("""INSERT INTO attendance (student_id,subject_id,date,status,marked_by) VALUES (%s,%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE status=VALUES(status), marked_by=VALUES(marked_by)""",
                       (s["id"], alloc["subject_id"], date, status, g.user["id"]))
        services.alert_low_attendance([s["id"] for s in students], alloc["subject_id"])
        services.log(f"Marked attendance: {lookups.alloc_label(alloc)} on {date:%d %b}")
        db.commit()
        flash("Attendance saved.", "success")
        return redirect(here)
    rows = [[s["student_code"], s["name"], ui.select(f"status_{s['id']}", STATUSES, saved.get(s["id"], "present"), s["name"])] for s in students]
    return ui.page("Mark attendance",
                   picker(allocs, alloc, ui.field("date", "Date", "date", date, col=3, max=services.today())),
                   ui.note(f"{'Editing saved attendance' if saved else 'Not yet saved'} for {date:%A, %d %b %Y}.", "info" if saved else "warning"),
                   ui.table(["Student ID", "Name", "Status"], rows, empty="No active students in this class.", form=here, submit="Save attendance"),
                   actions=[ui.button("Monthly report", url_for("attendance.report", allocation=alloc["id"]), "table", "outline-primary")])


@bp.get("/report")
@login_required(*STAFF)
def report():
    allocs = lookups.allocations()
    alloc = chosen_allocation(allocs)
    if not alloc:
        return ui.page("Attendance report", ui.note("No classes are allocated yet.", "warning"))
    month = request.args.get("month") or f"{services.today():%Y-%m}"
    try:
        start = datetime.strptime(month, "%Y-%m").date()
    except ValueError:
        abort(400, "Invalid month.")
    end = start.replace(day=calendar.monthrange(start.year, start.month)[1])
    counts = {r["student_id"]: r for r in db.query("""SELECT student_id, SUM(status='present') p, SUM(status='absent') a, SUM(status='leave') l
        FROM attendance WHERE subject_id=%s AND date BETWEEN %s AND %s GROUP BY student_id""", (alloc["subject_id"], start, end))}
    limit = services.current_app.config["LOW_ATTENDANCE"]
    plain = []
    for s in lookups.class_students(alloc["course_id"], alloc["semester"], alloc["section"]):
        c = counts.get(s["id"], {})
        p, a, l = int(c.get("p") or 0), int(c.get("a") or 0), int(c.get("l") or 0)
        percent = services.pct(p, p + a)
        plain.append([s["student_code"], s["name"], p, a, l, "—" if percent is None else f"{percent}%",
                      "" if percent is None else ("Low" if percent < limit else "OK")])
    headers = ["Student ID", "Name", "Present", "Absent", "Leave", "Attendance", "Alert"]
    title = f"Attendance {start:%B %Y}"
    if request.args.get("format") in ("xlsx", "pdf"):
        return exports.export(request.args["format"], title, headers, plain, f"attendance-{alloc['code']}-{month}", [lookups.alloc_label(alloc)])
    shown = [r[:6] + [ui.badge(r[6], "danger" if r[6] == "Low" else "success") if r[6] else ""] for r in plain]
    return ui.page("Monthly attendance report", picker(allocs, alloc, ui.field("month", "Month", "month", month, col=3)),
                   formula_note(), ui.table(headers, shown, f"{lookups.alloc_label(alloc)} · {start:%B %Y}", "No students in this class."),
                   actions=ui.export_buttons("attendance.report", allocation=alloc["id"], month=month) +
                   [ui.button("Mark attendance", url_for("attendance.mark", allocation=alloc["id"]), "calendar-check")])
