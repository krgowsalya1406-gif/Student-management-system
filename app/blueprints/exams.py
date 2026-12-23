"""Examinations, examination timetable, marks and results."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from .. import db, exports, forms, lookups, services, ui
from ..security import ADMINS, STAFF, is_admin, login_required

bp = Blueprint("exams", __name__)

EXAM_SQL = "SELECT e.*, c.code course FROM examinations e JOIN courses c ON c.id=e.course_id"


def my_exams():
    if g.user["role"] == "student":
        return db.query(EXAM_SQL + " WHERE e.course_id=%s AND e.semester<=%s ORDER BY e.semester DESC, e.id DESC",
                        (g.student["course_id"], g.student["semester"]))
    rows = db.query(EXAM_SQL + " ORDER BY e.academic_year DESC, c.code, e.semester, e.id")
    if g.user["role"] == "faculty":
        mine = {(a["course_id"], a["semester"]) for a in lookups.allocations()}
        rows = [r for r in rows if (r["course_id"], r["semester"]) in mine]
    return rows


def get_exam(exam_id):
    return next((e for e in my_exams() if e["id"] == exam_id), None) or abort(404)


@bp.route("/exams", methods=["GET", "POST"])
@login_required()
def index():
    cur = get_exam(ui.arg_int("edit")) if ui.arg_int("edit") and is_admin() else None
    if request.method == "POST":
        if not is_admin():
            abort(403)
        data = {"name": forms.text("name", "Name", max_len=100), "type": forms.choice("type", "Type", ["internal", "semester"]),
                "course_id": forms.integer("course_id", "Course", 1), "semester": forms.integer("semester", "Semester", 1, 12),
                "academic_year": forms.text("academic_year", "Academic year", max_len=9)}
        from .people import check_course_semester
        check_course_semester(data["course_id"], data["semester"])
        if cur:
            if (data["course_id"], data["semester"]) != (cur["course_id"], cur["semester"]) and db.scalar(
                    "SELECT COUNT(*) FROM exam_papers WHERE exam_id=%s", (cur["id"],)):
                raise forms.Invalid("Delete this exam's papers before changing its course or semester.")
            db.update("examinations", cur["id"], data)
        else:
            db.insert("examinations", data)
        services.log(f"Saved examination {data['name']}")
        db.commit()
        flash("Examination saved.", "success")
        return redirect(url_for("exams.index"))
    rows = []
    for e in my_exams():
        buttons = [ui.button("Timetable & marks" if g.user["role"] != "student" else "Timetable", url_for("exams.view", exam_id=e["id"]), "eye", "outline-primary")]
        if is_admin():
            buttons += [ui.edit(url_for("exams.index", edit=e["id"])), ui.delete(url_for("exams.delete_exam", exam_id=e["id"]), f"{e['name']} and all its marks")]
        rows.append([e["name"], e["type"].title(), e["course"], e["semester"], e["academic_year"],
                     ui.badge("Published" if e["published"] else "Draft"), buttons])
    blocks = []
    if is_admin():
        v = cur or {}
        year = services.today().year - (services.today().month < 6)
        blocks.append(ui.form([ui.field("name", "Name", value=v.get("name"), col=4), ui.field("type", "Type", options=["internal", "semester"], value=v.get("type"), col=2),
                               ui.field("course_id", "Course", options=lookups.courses(), value=v.get("course_id"), col=3),
                               ui.field("semester", "Semester", "number", v.get("semester", 1), col=1, min=1, max=12),
                               ui.field("academic_year", "Academic year", value=v.get("academic_year", f"{year}-{(year + 1) % 100:02d}"), col=2)],
                              "Edit examination" if cur else "Create examination", url_for("exams.index", edit=cur["id"] if cur else None),
                              cancel=url_for("exams.index") if cur else None))
    blocks.append(ui.table(["Examination", "Type", "Course", "Sem", "Year", "Results", ""], rows, empty="No examinations scheduled."))
    return ui.page("Examinations", *blocks, actions=[ui.button("My results", url_for("exams.results"), "award") if g.user["role"] == "student" else None])


@bp.post("/exams/<int:exam_id>/delete")
@login_required(*ADMINS)
def delete_exam(exam_id):
    e = get_exam(exam_id)
    db.execute("DELETE FROM examinations WHERE id=%s", (exam_id,))
    services.log(f"Deleted examination {e['name']}")
    db.commit()
    flash("Examination deleted.", "success")
    return redirect(url_for("exams.index"))


def faculty_sections(paper_subject_id):
    return {a["section"] for a in lookups.allocations() if a["subject_id"] == paper_subject_id}


@bp.route("/exams/<int:exam_id>", methods=["GET", "POST"])
@login_required()
def view(exam_id):
    e = get_exam(exam_id)
    if request.method == "POST":
        if not is_admin():
            abort(403)
        sid = forms.integer("subject_id", "Subject", 1)
        if not db.one("SELECT id FROM subjects WHERE id=%s AND course_id=%s AND semester=%s", (sid, e["course_id"], e["semester"])):
            raise forms.Invalid("That subject does not belong to this course and semester.")
        date = forms.day("exam_date", "Date")
        start, end = forms.clock("start_time", "Start"), forms.clock("end_time", "End")
        if end <= start:
            raise forms.Invalid("End time must be after start time.")
        mx, pm = forms.decimal("max_marks", "Maximum marks", 1, 1000), forms.decimal("pass_marks", "Pass marks", 0, 1000)
        if pm > mx:
            raise forms.Invalid("Pass marks cannot exceed maximum marks.")
        if db.scalar("""SELECT COUNT(*) FROM exam_papers p JOIN examinations x ON x.id=p.exam_id WHERE x.course_id=%s AND x.semester=%s
                AND p.exam_date=%s AND p.start_time<%s AND p.end_time>%s""", (e["course_id"], e["semester"], date, end, start)):
            raise forms.Invalid("This class already has a paper at that date and time.")
        db.insert("exam_papers", {"exam_id": exam_id, "subject_id": sid, "exam_date": date, "start_time": start, "end_time": end,
                                  "room": forms.text("room", "Room", False, 30), "max_marks": mx, "pass_marks": pm})
        db.commit()
        flash("Paper added to the examination timetable.", "success")
        return redirect(url_for("exams.view", exam_id=exam_id))
    papers = db.query("""SELECT p.*, s.code, s.name subject, (SELECT COUNT(*) FROM marks m WHERE m.paper_id=p.id) entered
        FROM exam_papers p JOIN subjects s ON s.id=p.subject_id WHERE p.exam_id=%s ORDER BY p.exam_date, p.start_time""", (exam_id,))
    rows = []
    hm = lambda v: f"{int(v.total_seconds()) // 3600:02d}:{int(v.total_seconds()) % 3600 // 60:02d}"
    for p in papers:
        buttons = []
        if is_admin() or (g.user["role"] == "faculty" and faculty_sections(p["subject_id"])):
            buttons.append(ui.button("Marks", url_for("exams.marks", paper_id=p["id"]), "pencil-square", "outline-primary"))
        if is_admin():
            buttons.append(ui.delete(url_for("exams.delete_paper", paper_id=p["id"]), f"the {p['code']} paper and its marks"))
        row = [f"{p['exam_date']:%a, %d %b %Y}", f"{hm(p['start_time'])}–{hm(p['end_time'])}", f"{p['code']} {p['subject']}", p["room"] or "—",
               f"{p['max_marks']:g} (pass {p['pass_marks']:g})"]
        if g.user["role"] != "student":
            row += [p["entered"], buttons]
        rows.append(row)
    headers = ["Date", "Time", "Subject", "Room", "Marks"] + (["Entered", ""] if g.user["role"] != "student" else [])
    blocks = [ui.table(headers, rows, "Examination timetable", "No papers scheduled yet.")]
    actions = []
    if is_admin():
        subs = [(r["id"], f"{r['code']} {r['name']}") for r in db.query("SELECT * FROM subjects WHERE course_id=%s AND semester=%s ORDER BY code", (e["course_id"], e["semester"]))]
        blocks.insert(0, ui.form([ui.field("subject_id", "Subject", options=subs, col=4), ui.field("exam_date", "Date", "date", col=2),
                                  ui.field("start_time", "Start", "time", col=2), ui.field("end_time", "End", "time", col=2),
                                  ui.field("room", "Room", required=False, col=2),
                                  ui.field("max_marks", "Maximum marks", "number", 50 if e["type"] == "internal" else 100, col=2, min=1, step="0.01"),
                                  ui.field("pass_marks", "Pass marks", "number", 20 if e["type"] == "internal" else 40, col=2, min=0, step="0.01")],
                                 "Add paper", submit="Add paper"))
        actions.append(ui.button("Unpublish results" if e["published"] else "Publish results", url_for("exams.publish", exam_id=exam_id),
                                 "megaphone", "warning" if e["published"] else "success", "post",
                                 "Hide these results from students?" if e["published"] else "Publish results to students?"))
    return ui.page(e["name"], *blocks, subtitle=f"{e['course']} · Semester {e['semester']} · {e['academic_year']}", actions=actions)


@bp.post("/papers/<int:paper_id>/delete")
@login_required(*ADMINS)
def delete_paper(paper_id):
    p = db.one("SELECT * FROM exam_papers WHERE id=%s", (paper_id,)) or abort(404)
    db.execute("DELETE FROM exam_papers WHERE id=%s", (paper_id,))
    db.commit()
    flash("Paper deleted.", "success")
    return redirect(url_for("exams.view", exam_id=p["exam_id"]))


@bp.post("/exams/<int:exam_id>/publish")
@login_required(*ADMINS)
def publish(exam_id):
    e = get_exam(exam_id)
    state = 0 if e["published"] else 1
    if state and not db.scalar("SELECT COUNT(*) FROM marks m JOIN exam_papers p ON p.id=m.paper_id WHERE p.exam_id=%s", (exam_id,)):
        raise forms.Invalid("Enter marks before publishing results.")
    db.update("examinations", exam_id, {"published": state})
    if state:
        users = [r["user_id"] for r in db.query("""SELECT DISTINCT st.user_id FROM marks m JOIN exam_papers p ON p.id=m.paper_id
            JOIN students st ON st.id=m.student_id WHERE p.exam_id=%s""", (exam_id,))]
        services.notify(users, f"Results published: {e['name']}", f"{e['course']} semester {e['semester']} results are now available.",
                        url_for("exams.results"), f"result-{exam_id}")
    services.log(f"{'Published' if state else 'Unpublished'} results of {e['name']} ({e['course']})")
    db.commit()
    flash("Results published." if state else "Results hidden.", "success")
    return redirect(url_for("exams.view", exam_id=exam_id))


@bp.route("/marks/<int:paper_id>", methods=["GET", "POST"])
@login_required(*STAFF)
def marks(paper_id):
    p = db.one("""SELECT p.*, s.code, s.name subject, e.name exam, e.course_id, e.semester, e.published FROM exam_papers p
        JOIN subjects s ON s.id=p.subject_id JOIN examinations e ON e.id=p.exam_id WHERE p.id=%s""", (paper_id,)) or abort(404)
    students = lookups.class_students(p["course_id"], p["semester"])
    if not is_admin():
        sections = faculty_sections(p["subject_id"])
        if not sections:
            abort(403)
        students = [s for s in students if s["section"] in sections]
    locked = p["published"] and not is_admin()
    saved = {r["student_id"]: r for r in db.query("SELECT * FROM marks WHERE paper_id=%s", (paper_id,))}
    if request.method == "POST":
        if locked:
            raise forms.Invalid("Results are published. Ask an administrator to make corrections.")
        for s in students:
            raw = (request.form.get(f"m_{s['id']}") or "").strip()
            absent = request.form.get(f"a_{s['id']}") == "1"
            if not raw and not absent:
                db.execute("DELETE FROM marks WHERE paper_id=%s AND student_id=%s", (paper_id, s["id"]))
                continue
            value = 0 if absent else forms.number(raw, f"Marks for {s['name']}", 0, p["max_marks"])
            db.execute("""INSERT INTO marks (paper_id,student_id,marks_obtained,is_absent) VALUES (%s,%s,%s,%s)
                ON DUPLICATE KEY UPDATE marks_obtained=VALUES(marks_obtained), is_absent=VALUES(is_absent)""", (paper_id, s["id"], value, int(absent)))
        services.log(f"Saved marks: {p['code']} {p['exam']}")
        db.commit()
        flash("Marks saved.", "success")
        return redirect(url_for("exams.marks", paper_id=paper_id))
    rows = []
    for s in students:
        m = saved.get(s["id"])
        grade = "—"
        if m:
            passed = not m["is_absent"] and m["marks_obtained"] >= p["pass_marks"]
            grade = services.grade_for(services.pct(m["marks_obtained"], p["max_marks"]), passed)[0]
        value = "" if not m or m["is_absent"] else f"{m['marks_obtained']:g}"
        extra = {"disabled": "disabled"} if locked else {}
        rows.append([s["student_code"], s["name"], s["section"],
                     ui.inp(f"m_{s['id']}", value, type="number", min=0, max=f"{p['max_marks']:g}", step="0.01", aria_label=f"Marks for {s['name']}", **extra),
                     ui.select(f"a_{s['id']}", ["0", "1"], "1" if m and m["is_absent"] else "0", "Absent").replace(">0<", ">Present<").replace(">1<", ">Absent<"),
                     grade])
    blocks = [ui.note(f"Maximum {p['max_marks']:g}, pass {p['pass_marks']:g}. Leave a mark blank if not yet evaluated."
                      + (" Published results are read-only for faculty." if locked else ""))]
    blocks.append(ui.table(["Student ID", "Name", "Sec", "Marks", "Attendance", "Grade"], rows, empty="No students.",
                           form=None if locked else url_for("exams.marks", paper_id=paper_id), submit="Save marks"))
    return ui.page(f"{p['code']} {p['subject']}", *blocks, subtitle=p["exam"],
                   actions=[ui.button("Back to timetable", url_for("exams.view", exam_id=p["exam_id"]), "arrow-left", "outline-secondary")])


def result_student(student_id):
    from .people import get_student
    s = get_student(student_id)
    if g.user["role"] == "student" and s["user_id"] != g.user["id"]:
        abort(403)
    return s


SCALE = "Grades: O ≥90 (10), A+ ≥80 (9), A ≥70 (8), B+ ≥60 (7), B ≥55 (6), C ≥50 (5), F (0)."


@bp.get("/results")
@login_required("student")
def results():
    r = services.results_for(g.student["id"])
    blocks = [ui.stats(("CGPA", r["cgpa"] if r["cgpa"] is not None else "—", "award", "primary", None),
                       ("Overall marks", f"{r['percent']}%" if r["percent"] is not None else "—", "percent", "info", None),
                       ("Backlogs", r["backlogs"], "exclamation-circle", "danger" if r["backlogs"] else "success", None)),
              ui.note(SCALE + " A subject's final grade combines its internal and semester marks; a pass needs the semester paper passed and at least 50% combined. "
                      "SGPA/CGPA = Σ(credits × grade points) ÷ Σ credits.")]
    for sem, data in r["semesters"].items():
        blocks.append(ui.table(["Code", "Subject", "Credits", "Total", "%", "Grade"],
                               [[s["code"], s["subject"], s["credits"], f"{s['got']:g}/{s['max']:g}", s["percent"], s["grade"]] for s in data["subjects"]],
                               f"Semester {sem} · SGPA {data['sgpa'] if data['sgpa'] is not None else 'awaited'}"))
    labels = [f"Sem {s}" for s, d in r["semesters"].items() if d["sgpa"] is not None]
    blocks.append(ui.chart("SGPA trend", "line", labels, [("SGPA", [d["sgpa"] for d in r["semesters"].values() if d["sgpa"] is not None])], col=12))
    blocks.append(ui.table(["Exam", "Date", "Subject", "Marks", "Grade"],
                           [[p["exam"], f"{p['exam_date']:%d %b %Y}", p["subject"], "Absent" if p["is_absent"] else f"{p['marks_obtained']:g}/{p['max_marks']:g}", p["grade"]]
                            for p in r["papers"]], "Result history", "No published results yet."))
    return ui.page("My results", *blocks, actions=[ui.button("Download result card", url_for("exams.result_card", student_id=g.student["id"]), "download")])


@bp.get("/results/<int:student_id>/card")
@login_required("student", *ADMINS)
def result_card(student_id):
    s = result_student(student_id)
    r = services.results_for(student_id)
    rows = [[sem, x["code"], x["subject"], x["credits"], f"{x['got']:g}/{x['max']:g}", x["grade"]] for sem, d in r["semesters"].items() for x in d["subjects"]]
    meta = [f"{s['name']} · {s['student_code']}", f"{s['course_name']} · Semester {s['semester']} {s['section']}",
            "SGPA: " + (", ".join(f"Sem {k} = {v['sgpa']}" for k, v in r["semesters"].items() if v["sgpa"] is not None) or "awaited"),
            f"CGPA: {r['cgpa'] if r['cgpa'] is not None else 'awaited'}", SCALE]
    return exports.pdf("Statement of results", ["Sem", "Code", "Subject", "Credits", "Marks", "Grade"], rows, f"results-{s['student_code']}", meta, wide=False)
