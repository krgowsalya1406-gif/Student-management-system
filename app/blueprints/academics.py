"""Departments, courses, subjects, subject/class allocation and class timetables."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from .. import db, forms, lookups, services, ui
from ..security import ADMINS, is_admin, login_required

bp = Blueprint("academics", __name__)
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"]


def done(message, endpoint, **kw):
    services.log(message)
    db.commit()
    flash(message + ".", "success")
    return redirect(url_for(endpoint, **kw))


def load(table, row_id):
    return db.one(f"SELECT * FROM {table} WHERE id=%s", (row_id,)) or abort(404)


def remove(table, row_id, label, endpoint):
    db.execute(f"DELETE FROM {table} WHERE id=%s", (row_id,))  # foreign keys block records still in use
    return done(f"{label} deleted", endpoint)


def row_actions(kind, r, label):
    if not is_admin():
        return []
    return [ui.edit(url_for(f"academics.{kind}s", edit=r["id"])), ui.delete(url_for(f"academics.{kind}_delete", row_id=r["id"]), label)]


def editing(table):
    rid = ui.arg_int("edit")
    return load(table, rid) if rid and is_admin() else None


def admin_only_post():
    if request.method == "POST" and not is_admin():
        abort(403)


@bp.route("/departments", methods=["GET", "POST"])
@login_required(*ADMINS)
def departments():
    cur = editing("departments")
    if request.method == "POST":
        data = {"code": forms.text("code", "Code", max_len=12).upper(), "name": forms.text("name", "Name", max_len=100)}
        if cur:
            db.update("departments", cur["id"], data)
        else:
            db.insert("departments", data)
        return done(f"Department {data['name']} saved", "academics.departments")
    rows = db.query("""SELECT d.*, (SELECT COUNT(*) FROM courses c WHERE c.department_id=d.id) courses,
      (SELECT COUNT(*) FROM faculty f WHERE f.department_id=d.id) faculty,
      (SELECT COUNT(*) FROM students s JOIN courses c ON c.id=s.course_id WHERE c.department_id=d.id) students FROM departments d ORDER BY d.name""")
    f = ui.form([ui.field("code", "Code", value=cur and cur["code"], col=3, maxlength=12), ui.field("name", "Name", value=cur and cur["name"], col=9)],
                "Edit department" if cur else "Add department", url_for("academics.departments", edit=cur["id"] if cur else None),
                cancel=url_for("academics.departments") if cur else None)
    return ui.page("Departments", f, ui.table(["Code", "Name", "Courses", "Faculty", "Students", ""],
                   [[r["code"], r["name"], r["courses"], r["faculty"], r["students"], row_actions("department", r, r["name"])] for r in rows]))


@bp.post("/departments/<int:row_id>/delete")
@login_required(*ADMINS)
def department_delete(row_id):
    return remove("departments", row_id, "Department", "academics.departments")


@bp.route("/courses", methods=["GET", "POST"])
@login_required(*ADMINS)
def courses():
    cur = editing("courses")
    if request.method == "POST":
        data = {"department_id": forms.integer("department_id", "Department", 1), "code": forms.text("code", "Code", max_len=12).upper(),
                "name": forms.text("name", "Name", max_len=100), "duration_semesters": forms.integer("duration_semesters", "Semesters", 1, 12),
                "semester_fee": forms.decimal("semester_fee", "Semester fee")}
        if cur:
            highest = db.scalar("SELECT GREATEST(COALESCE((SELECT MAX(semester) FROM students WHERE course_id=%s),0), COALESCE((SELECT MAX(semester) FROM subjects WHERE course_id=%s),0))", (cur["id"], cur["id"]))
            if data["duration_semesters"] < highest:
                raise forms.Invalid(f"Students or subjects already exist in semester {highest}.")
            db.update("courses", cur["id"], data)
        else:
            db.insert("courses", data)
        return done(f"Course {data['code']} saved", "academics.courses")
    rows = db.query("""SELECT c.*, d.name department, (SELECT COUNT(*) FROM students s WHERE s.course_id=c.id) students
        FROM courses c JOIN departments d ON d.id=c.department_id ORDER BY c.code""")
    v = cur or {}
    f = ui.form([ui.field("department_id", "Department", options=lookups.departments(), value=v.get("department_id"), col=4),
                 ui.field("code", "Code", value=v.get("code"), col=2, maxlength=12), ui.field("name", "Name", value=v.get("name"), col=6),
                 ui.field("duration_semesters", "Semesters", "number", v.get("duration_semesters", 6), col=4, min=1, max=12),
                 ui.field("semester_fee", "Fee per semester (₹)", "number", v.get("semester_fee"), col=4, min=0, step="0.01")],
                "Edit course" if cur else "Add course", url_for("academics.courses", edit=cur["id"] if cur else None),
                cancel=url_for("academics.courses") if cur else None)
    return ui.page("Courses and fee structure", f, ui.table(["Code", "Name", "Department", "Semesters", "Fee / semester", "Students", ""],
                   [[r["code"], r["name"], r["department"], r["duration_semesters"], f"₹{r['semester_fee']:,.2f}", r["students"],
                     row_actions("course", r, r["code"])] for r in rows]))


@bp.post("/courses/<int:row_id>/delete")
@login_required(*ADMINS)
def course_delete(row_id):
    return remove("courses", row_id, "Course", "academics.courses")


@bp.route("/subjects", methods=["GET", "POST"])
@login_required(*ADMINS)
def subjects():
    cur = editing("subjects")
    if request.method == "POST":
        data = {"course_id": forms.integer("course_id", "Course", 1), "semester": forms.integer("semester", "Semester", 1, 12),
                "code": forms.text("code", "Code", max_len=12).upper(), "name": forms.text("name", "Name", max_len=100),
                "credits": forms.integer("credits", "Credits", 1, 10)}
        from .people import check_course_semester
        check_course_semester(data["course_id"], data["semester"])
        if cur:
            if (data["course_id"], data["semester"]) != (cur["course_id"], cur["semester"]) and db.scalar(
                    "SELECT COUNT(*) FROM allocations WHERE subject_id=%s", (cur["id"],)):
                raise forms.Invalid("Remove this subject's allocations before moving it to another course or semester.")
            db.update("subjects", cur["id"], data)
        else:
            db.insert("subjects", data)
        return done(f"Subject {data['code']} saved", "academics.subjects")
    cid = ui.arg_int("course")
    rows = db.query("SELECT s.*, c.code course FROM subjects s JOIN courses c ON c.id=s.course_id WHERE (%s IS NULL OR c.id=%s) ORDER BY c.code, s.semester, s.code", (cid, cid))
    v = cur or {}
    f = ui.form([ui.field("course_id", "Course", options=lookups.courses(), value=v.get("course_id"), col=4),
                 ui.field("semester", "Semester", "number", v.get("semester", 1), col=2, min=1, max=12),
                 ui.field("code", "Code", value=v.get("code"), col=2, maxlength=12), ui.field("name", "Name", value=v.get("name"), col=4),
                 ui.field("credits", "Credits", "number", v.get("credits", 4), col=2, min=1, max=10)],
                "Edit subject" if cur else "Add subject", url_for("academics.subjects", edit=cur["id"] if cur else None),
                cancel=url_for("academics.subjects") if cur else None)
    return ui.page("Subjects", f, ui.filters(ui.field("course", "Course", options=[("", "All courses")] + lookups.courses(), col=4)),
                   ui.table(["Code", "Name", "Course", "Semester", "Credits", ""],
                            [[r["code"], r["name"], r["course"], r["semester"], r["credits"], row_actions("subject", r, r["code"])] for r in rows]))


@bp.post("/subjects/<int:row_id>/delete")
@login_required(*ADMINS)
def subject_delete(row_id):
    return remove("subjects", row_id, "Subject", "academics.subjects")


def clash_message(day, start, end, room, alloc, skip=0):
    """A faculty member, a room and a class can each be in only one place at a time."""
    rows = db.query("""SELECT t.room, al.faculty_id, al.section, su.course_id, su.semester FROM timetables t
        JOIN allocations al ON al.id=t.allocation_id JOIN subjects su ON su.id=al.subject_id
        WHERE t.day_of_week=%s AND t.start_time<%s AND t.end_time>%s AND t.id<>%s""", (day, end, start, skip))
    for r in rows:
        if r["faculty_id"] == alloc["faculty_id"]:
            return "That faculty member already has a class at this time."
        if r["room"].lower() == room.lower():
            return f"Room {room} is already booked at this time."
        if (r["course_id"], r["semester"], r["section"]) == (alloc["course_id"], alloc["semester"], alloc["section"]):
            return "This class already has a period at this time."


@bp.route("/allocations", methods=["GET", "POST"])
@login_required(*ADMINS)
def allocations():
    cur = editing("allocations")
    if request.method == "POST":
        data = {"subject_id": forms.integer("subject_id", "Subject", 1), "section": forms.text("section", "Section", max_len=4).upper(),
                "faculty_id": forms.integer("faculty_id", "Faculty", 1)}
        if cur:
            data.pop("subject_id")  # history belongs to the subject; only the teacher/section can change
            data.pop("section")
            for t in db.query("SELECT * FROM timetables WHERE allocation_id=%s", (cur["id"],)):
                if db.scalar("""SELECT COUNT(*) FROM timetables t JOIN allocations al ON al.id=t.allocation_id WHERE al.faculty_id=%s
                        AND al.id<>%s AND t.day_of_week=%s AND t.start_time<%s AND t.end_time>%s""",
                             (data["faculty_id"], cur["id"], t["day_of_week"], t["end_time"], t["start_time"])):
                    raise forms.Invalid("The new faculty member has a timetable clash with this class.")
            db.update("allocations", cur["id"], data)
        else:
            db.insert("allocations", data)
        return done("Allocation saved", "academics.allocations")
    subs = [(r["id"], f"{r['course']} Sem {r['semester']} · {r['code']} {r['name']}") for r in db.query(
        "SELECT s.*, c.code course FROM subjects s JOIN courses c ON c.id=s.course_id ORDER BY c.code, s.semester, s.code")]
    facs = [(r["id"], f"{r['name']} ({r['employee_code']})") for r in db.query(
        "SELECT f.id, f.employee_code, u.name FROM faculty f JOIN users u ON u.id=f.user_id ORDER BY u.name")]
    v = cur or {}
    fields = [ui.field("faculty_id", "Faculty", options=facs, value=v.get("faculty_id"), col=4)]
    if not cur:
        fields = [ui.field("subject_id", "Subject", options=subs, col=6), ui.field("section", "Section", value="A", col=2, maxlength=4)] + fields
    f = ui.form(fields, "Change faculty" if cur else "Assign subject and class to faculty",
                url_for("academics.allocations", edit=cur["id"] if cur else None), cancel=url_for("academics.allocations") if cur else None)
    rows = lookups.allocations()
    return ui.page("Subject and class allocation", f, ui.table(["Class", "Subject", "Faculty", ""],
                   [[f"{a['course']} Sem {a['semester']}-{a['section']}", f"{a['code']} {a['subject']}", a["faculty"], row_actions("allocation", a, a["code"])] for a in rows]))


@bp.post("/allocations/<int:row_id>/delete")
@login_required(*ADMINS)
def allocation_delete(row_id):
    return remove("allocations", row_id, "Allocation", "academics.allocations")


def week_grid(where, args, title=None, actions=False):
    rows = db.query(f"""SELECT t.*, su.code, su.name subject, su.semester, c.code course, al.section, u.name faculty FROM timetables t
        JOIN allocations al ON al.id=t.allocation_id JOIN subjects su ON su.id=al.subject_id JOIN courses c ON c.id=su.course_id
        JOIN faculty f ON f.id=al.faculty_id JOIN users u ON u.id=f.user_id WHERE {where} ORDER BY t.start_time, t.day_of_week""", args)
    slots = {}
    for r in rows:
        slots.setdefault((r["start_time"], r["end_time"]), {}).setdefault(r["day_of_week"], []).append(r)
    return {"kind": "week", "title": title, "days": DAYS, "slots": sorted(slots.items()), "actions": actions}


@bp.route("/timetable", methods=["GET", "POST"])
@login_required()
def timetable():
    admin_only_post()
    allocs = lookups.allocations()
    if request.method == "POST":
        aid = forms.integer("allocation_id", "Class", 1)
        alloc = next((a for a in allocs if a["id"] == aid), None)
        if not alloc:
            raise forms.Invalid("Choose a valid class.")
        day = int(forms.choice("day_of_week", "Day", range(1, 7)))
        start, end = forms.clock("start_time", "Start time"), forms.clock("end_time", "End time")
        room = forms.text("room", "Room", max_len=30)
        if end <= start:
            raise forms.Invalid("End time must be after start time.")
        problem = clash_message(day, start, end, room, alloc)
        if problem:
            raise forms.Invalid(problem)
        db.insert("timetables", {"allocation_id": aid, "day_of_week": day, "start_time": start, "end_time": end, "room": room})
        return done("Period added", "academics.timetable", allocation=aid)
    blocks = []
    if g.user["role"] == "student":
        s = g.student
        blocks.append(week_grid("su.course_id=%s AND su.semester=%s AND al.section=%s", (s["course_id"], s["semester"], s["section"])))
    elif g.user["role"] == "faculty":
        blocks.append(week_grid("al.faculty_id=%s", (g.faculty["id"],)))
    else:
        classes = sorted({(a["course_id"], a["course"], a["semester"], a["section"]) for a in allocs}, key=lambda x: x[1:])
        options = [(f"{c}-{s}-{sec}", f"{code} Sem {s}-{sec}") for c, code, s, sec in classes]
        picked = request.args.get("class") or (options[0][0] if options else "")
        if not request.args.get("class") and ui.arg_int("allocation"):
            a = next((x for x in allocs if x["id"] == ui.arg_int("allocation")), None)
            if a:
                picked = f"{a['course_id']}-{a['semester']}-{a['section']}"
        blocks.append(ui.form([ui.field("allocation_id", "Class and subject", options=[(a["id"], f"{lookups.alloc_label(a)} – {a['faculty']}") for a in allocs], value=ui.arg_int("allocation"), col=12),
                               ui.field("day_of_week", "Day", options=list(enumerate(DAYS, 1)), col=3),
                               ui.field("start_time", "Start", "time", col=3), ui.field("end_time", "End", "time", col=3),
                               ui.field("room", "Room", col=3, maxlength=30)], "Add period", submit="Add period"))
        if options:
            flt = ui.filters(ui.field("class", "Show class", options=options, value=picked, col=4))
            flt["fields"][0]["value"] = picked
            blocks.append(flt)
            parts = picked.split("-", 2)
            if len(parts) == 3:
                blocks.append(week_grid("su.course_id=%s AND su.semester=%s AND al.section=%s", tuple(parts), actions=True))
    blocks.append(ui.note("Examination timetables are listed under Examinations."))
    return ui.page("Weekly timetable", *blocks)


@bp.post("/timetable/<int:row_id>/delete")
@login_required(*ADMINS)
def period_delete(row_id):
    return remove("timetables", row_id, "Period", "academics.timetable")
