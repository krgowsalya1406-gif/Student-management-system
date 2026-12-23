from flask import Blueprint, abort, g, request, url_for
from .. import db, exports, lookups, services, ui
from ..security import ADMINS, STAFF, is_admin, login_required

bp = Blueprint("reports", __name__, url_prefix="/reports")


def student_base():
    where, args = ["st.status='active'"], []
    if ui.arg_int("course"):
        where.append("st.course_id=%s")
        args.append(ui.arg_int("course"))
    if g.user["role"] == "faculty":
        where.append("""EXISTS (SELECT 1 FROM allocations al JOIN subjects su ON su.id=al.subject_id WHERE al.faculty_id=%s
            AND su.course_id=st.course_id AND su.semester=st.semester AND al.section=st.section)""")
        args.append(g.faculty["id"])
    return db.query(f"""SELECT st.id, st.student_code, u.name, c.code course, st.semester, st.section FROM students st JOIN users u ON u.id=st.user_id
        JOIN courses c ON c.id=st.course_id WHERE {' AND '.join(where)} ORDER BY st.student_code""", args)


def performance():
    rows = []
    for s in student_base():
        r = services.results_for(s["id"])
        rows.append([s["student_code"], s["name"], s["course"], s["semester"], r["percent"] if r["percent"] is not None else "—",
                     r["cgpa"] if r["cgpa"] is not None else "—", r["backlogs"]])
    return ["Student ID", "Name", "Course", "Sem", "Marks %", "CGPA", "Backlogs"], rows, "Based on published results."


def attendance():
    rows = []
    for s in student_base():
        a = services.overall_attendance(s["id"])
        rows.append([s["student_code"], s["name"], s["course"], s["semester"], a["present"], a["absent"],
                     a["percent"] if a["percent"] is not None else "—", a["need"] or 0])
    return ["Student ID", "Name", "Course", "Sem", "Present", "Absent", "Attendance %", "Classes needed"], rows, "Present ÷ (present + absent); leave excluded."


def fees():
    where, args = ("st.course_id=%s", [ui.arg_int("course")]) if ui.arg_int("course") else ("1=1", [])
    rows = [[r["student_code"], r["name"], r["course"], r["title"], f"{r['amount']:.2f}", f"{r['paid']:.2f}", f"{r['balance']:.2f}",
             f"{r['due_date']:%d %b %Y}", r["status"]] for r in services.fee_rows(where, args)]
    return ["Student ID", "Name", "Course", "Fee", "Amount", "Paid", "Balance", "Due", "Status"], rows, "Amounts in rupees."


def departments():
    fee = services.fee_rows()
    rows = []
    for d in db.query("SELECT * FROM departments ORDER BY name"):
        students = db.scalar("SELECT COUNT(*) FROM students s JOIN courses c ON c.id=s.course_id WHERE c.department_id=%s AND s.status='active'", (d["id"],))
        staff = db.scalar("SELECT COUNT(*) FROM faculty WHERE department_id=%s", (d["id"],))
        a = db.one("""SELECT SUM(a.status='present') p, SUM(a.status<>'leave') t FROM attendance a JOIN students s ON s.id=a.student_id
            JOIN courses c ON c.id=s.course_id WHERE c.department_id=%s""", (d["id"],))
        m = db.one("""SELECT SUM(m.marks_obtained) got, SUM(p.max_marks) mx FROM marks m JOIN exam_papers p ON p.id=m.paper_id
            JOIN examinations e ON e.id=p.exam_id JOIN courses c ON c.id=e.course_id WHERE e.published=1 AND c.department_id=%s""", (d["id"],))
        mine = [f for f in fee if f["department_id"] == d["id"]]
        show = lambda v: "—" if v is None else v
        rows.append([d["name"], students, staff, show(services.pct(a["p"] or 0, a["t"])), show(services.pct(m["got"] or 0, m["mx"])),
                     f"{sum(f['paid'] for f in mine):.2f}", f"{sum(max(f['balance'], 0) for f in mine):.2f}"])
    return ["Department", "Students", "Faculty", "Attendance %", "Average marks %", "Fees collected", "Fees pending"], rows, "Live totals by department."


def progress():
    rows = []
    for s in student_base():
        r = services.results_for(s["id"])
        for sem, d in r["semesters"].items():
            rows.append([s["student_code"], s["name"], s["course"], sem, d["sgpa"] if d["sgpa"] is not None else "—",
                         sum(x["credits"] for x in d["subjects"] if x["points"]), r["cgpa"] if r["cgpa"] is not None else "—"])
    return ["Student ID", "Name", "Course", "Semester", "SGPA", "Credits earned", "CGPA"], rows, "Semester-by-semester progress from published results."


def risk_data():
    rows = [[r["student_code"], r["name"], r["course"], r["semester"], "; ".join(r["reasons"])]
            for r in services.at_risk(ui.arg_int("course"), g.faculty["id"] if g.faculty else None)]
    limit = services.current_app.config["LOW_ATTENDANCE"]
    rule = (f"Flagged when any is true: attendance below {limit:g}%; average published marks below 50%; a failed paper; "
            "2 or more assignments past deadline without submission.")
    return ["Student ID", "Name", "Course", "Sem", "Reasons"], rows, rule


REPORTS = {"performance": ("Student performance", performance), "attendance": ("Attendance", attendance), "progress": ("Academic progress", progress),
           "risk": ("Students at academic risk", risk_data), "fees": ("Fees", fees), "departments": ("Department statistics", departments)}


def render(key):
    title, builder = REPORTS[key]
    if key in ("fees", "departments") and not is_admin():
        abort(403)
    headers, rows, explanation = builder()
    fmt = request.args.get("format")
    if fmt in ("xlsx", "pdf"):
        return exports.export(fmt, f"{title} report", headers, rows, f"{key}-report", [explanation])
    keys = [k for k in REPORTS if is_admin() or k not in ("fees", "departments")]
    tabs = {"kind": "tabs", "items": [(REPORTS[k][0], url_for("reports.index", kind=k), k == key) for k in keys]}
    blocks = [tabs]
    if key != "departments":
        blocks.append(ui.filters(ui.field("course", "Course", options=[("", "All courses")] + lookups.courses(), col=4)))
    blocks.append(ui.note(explanation))
    blocks.append(ui.table(headers, rows, f"{title} ({len(rows)})", "No data for this report."))
    buttons = ui.export_buttons("reports.index", kind=key)
    return ui.page("Reports and analytics", *blocks, actions=buttons)


@bp.get("/")
@login_required(*STAFF)
def index():
    key = request.args.get("kind", "performance")
    if key not in REPORTS:
        abort(404)
    return render(key)


@bp.get("/at-risk")
@login_required(*STAFF)
def risk():
    return render("risk")
