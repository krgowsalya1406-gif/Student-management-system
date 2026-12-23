"""Students and faculty."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from markupsafe import Markup
from werkzeug.security import generate_password_hash
from .. import db, exports, forms, lookups, services, ui
from ..security import ADMINS, STAFF, is_admin, login_required

bp = Blueprint("people", __name__)
PER_PAGE = 15

STUDENT_SQL = """FROM students st JOIN users u ON u.id=st.user_id JOIN courses c ON c.id=st.course_id
  JOIN departments d ON d.id=c.department_id"""


def search_students(args, limit=None, offset=0):
    """Smart search: every word must match one of name, ID, email, phone, course or department."""
    where, params = ["1=1"], []
    for word in (args.get("q") or "").split()[:5]:
        like = "%" + word.replace("\\", "\\\\").replace("%", r"\%").replace("_", r"\_") + "%"
        where.append("(u.name LIKE %s OR st.student_code LIKE %s OR u.email LIKE %s OR st.phone LIKE %s OR c.code LIKE %s OR c.name LIKE %s OR d.name LIKE %s)")
        params += [like] * 7
    for key, col in (("department", "d.id"), ("course", "c.id"), ("semester", "st.semester"), ("section", "st.section"),
                     ("status", "st.status"), ("gender", "st.gender")):
        if args.get(key):
            where.append(f"{col}=%s")
            params.append(args[key])
    if args.get("year"):
        where.append("CEIL(st.semester/2)=%s")
        params.append(args["year"])
    if g.user["role"] == "faculty":
        where.append("""EXISTS (SELECT 1 FROM allocations al JOIN subjects su ON su.id=al.subject_id WHERE al.faculty_id=%s
            AND su.course_id=st.course_id AND su.semester=st.semester AND al.section=st.section)""")
        params.append(g.faculty["id"])
    clause = " AND ".join(where)
    total = db.scalar(f"SELECT COUNT(*) {STUDENT_SQL} WHERE {clause}", params)
    sql = f"SELECT st.*, u.name, u.email, c.code course, d.name department {STUDENT_SQL} WHERE {clause} ORDER BY st.student_code"
    if limit:
        sql += f" LIMIT {int(limit)} OFFSET {int(offset)}"
    return db.query(sql, params), total


@bp.get("/students")
@login_required(*STAFF)
def students():
    args = request.args.to_dict()
    if args.get("format") in ("xlsx", "pdf"):
        rows, _ = search_students(args)
        headers = ["Student ID", "Name", "Email", "Phone", "Course", "Semester", "Section", "Status"]
        return exports.export(args["format"], "Student records", headers,
                              [[r["student_code"], r["name"], r["email"], r["phone"], r["course"], r["semester"], r["section"], r["status"]]
                               for r in rows], "students")
    page = max(1, ui.arg_int("page") or 1)
    rows, total = search_students(args, PER_PAGE, (page - 1) * PER_PAGE)
    data = [[r["student_code"], ui.link(r["name"], url_for("people.student", student_id=r["id"])), r["course"],
             f"{r['semester']}-{r['section']}", r["phone"], ui.badge(r["status"]),
             [ui.button("View", url_for("people.student", student_id=r["id"]), "eye", "outline-secondary")] +
             ([ui.edit(url_for("people.student_edit", student_id=r["id"])),
               ui.delete(url_for("people.student_delete", student_id=r["id"]), r["name"])] if is_admin() else [])] for r in rows]
    pages = (total + PER_PAGE - 1) // PER_PAGE
    args.pop("page", None)
    pager = {"page": page, "pages": pages, "total": total, "url": lambda n: url_for("people.students", page=n, **args)}
    return ui.page(
        "Students" if is_admin() else "My students",
        ui.filters(ui.field("q", "Search name, ID, email, phone, course", col=4),
                   ui.field("course", "Course", options=[("", "All courses")] + lookups.courses(), col=3),
                   ui.field("year", "Year", options=[("", "All years"), 1, 2, 3, 4, 5, 6], col=2),
                   ui.field("status", "Status", options=[("", "Any status"), "active", "inactive", "graduated"], col=2)),
        ui.table(["Student ID", "Name", "Course", "Sem", "Phone", "Status", ""], data, empty="No students match.", pager=pager),
        actions=[ui.button("Add student", url_for("people.student_new"), "person-plus")] * is_admin() +
                [ui.button("Possible duplicates", url_for("people.duplicates"), "intersect", "outline-warning") if is_admin() else None] +
                ui.export_buttons("people.students"))


def next_student_code(course_id):
    course = db.one("SELECT code FROM courses WHERE id=%s", (course_id,))
    prefix = f"{services.today().year}-{course['code']}-"
    last = db.scalar("SELECT MAX(CAST(SUBSTRING(student_code,%s) AS UNSIGNED)) FROM students WHERE student_code LIKE %s",
                     (len(prefix) + 1, prefix + "%"))
    return f"{prefix}{(last or 0) + 1:03d}"


def check_course_semester(course_id, semester):
    course = db.one("SELECT * FROM courses WHERE id=%s", (course_id,))
    if not course:
        raise forms.Invalid("Choose a valid course.")
    if semester > course["duration_semesters"]:
        raise forms.Invalid(f"{course['code']} has only {course['duration_semesters']} semesters.")


def student_form(student=None):
    s = student or {}
    fields = [ui.field("name", "Full name", value=s.get("name")), ui.field("email", "Email (used to sign in)", "email", s.get("email"))]
    if not student:
        fields.append(ui.field("password", "Temporary password", "password", help="The student must change it at first sign-in."))
    fields += [
        ui.field("course_id", "Course", options=lookups.courses(), value=s.get("course_id")),
        ui.field("semester", "Semester", "number", s.get("semester", 1), col=3, min=1, max=12),
        ui.field("section", "Section", value=s.get("section", "A"), col=3, maxlength=4),
        ui.field("dob", "Date of birth", "date", s.get("dob")),
        ui.field("gender", "Gender", options=["Female", "Male", "Other"], value=s.get("gender")),
        ui.field("phone", "Phone", "tel", s.get("phone")),
        ui.field("admission_date", "Admission date", "date", s.get("admission_date", services.today())),
        ui.field("guardian_name", "Guardian name", value=s.get("guardian_name"), required=False),
        ui.field("guardian_phone", "Guardian phone", "tel", s.get("guardian_phone"), required=False),
        ui.field("address", "Address", value=s.get("address"), required=False, col=12),
        ui.field("status", "Status", options=["active", "inactive", "graduated"], value=s.get("status", "active")),
        ui.field("photo", "Photograph (JPG/PNG, 2 MB)", "file", required=False, accept=".jpg,.jpeg,.png")]
    if request.method == "POST" and not student:
        fields.append(ui.field("confirm_duplicate", "This is a different person — save even though details match", "checkbox",
                               required=False, col=12))
    return ui.form(fields, cancel=url_for("people.students"))


def read_student(student_id=None):
    name = forms.text("name", "Full name", max_len=100)
    mail = forms.email()
    data = {"course_id": forms.integer("course_id", "Course", 1),
            "semester": forms.integer("semester", "Semester", 1, 12),
            "section": forms.text("section", "Section", max_len=4).upper(),
            "dob": forms.day("dob", "Date of birth"),
            "gender": forms.choice("gender", "Gender", ["Female", "Male", "Other"]),
            "phone": forms.phone("phone", "Phone"),
            "address": forms.text("address", "Address", False),
            "guardian_name": forms.text("guardian_name", "Guardian name", False, 100),
            "guardian_phone": forms.phone("guardian_phone", "Guardian phone", False),
            "admission_date": forms.day("admission_date", "Admission date"),
            "status": forms.choice("status", "Status", ["active", "inactive", "graduated"])}
    check_course_semester(data["course_id"], data["semester"])
    age = (services.today() - data["dob"]).days / 365.25
    if not 14 <= age <= 90:
        raise forms.Invalid("Date of birth must give an age between 14 and 90.")
    if db.scalar("SELECT COUNT(*) FROM users u JOIN students st ON st.user_id=u.id WHERE LOWER(u.name)=LOWER(%s) AND st.dob=%s AND st.id<>%s",
                 (name, data["dob"], student_id or 0)) and not request.form.get("confirm_duplicate") and not student_id:
        raise_dup = "A student with the same name and date of birth already exists. Tick the confirmation box if this is a different person."
        raise Duplicate(raise_dup)
    return name, mail, data


class Duplicate(Exception):
    pass


@bp.route("/students/new", methods=["GET", "POST"])
@login_required(*ADMINS)
def student_new():
    if request.method == "POST":
        try:
            name, mail, data = read_student()
        except Duplicate as e:
            flash(str(e), "warning")
            return ui.page("Add student", student_form())
        uid = db.insert("users", {"name": name, "email": mail, "role": "student", "must_change_password": 1,
                                  "password_hash": generate_password_hash(forms.password()), "created_at": services.now()})
        data.update(user_id=uid, student_code=next_student_code(data["course_id"]),
                    photo_file_id=services.save_upload(request.files.get("photo"), services.IMAGES, "Photograph", 2 * 1024 * 1024))
        sid = db.insert("students", data)
        services.log(f"Added student {name} ({data['student_code']})")
        db.commit()
        flash(f"Student added with ID {data['student_code']}.", "success")
        return redirect(url_for("people.student", student_id=sid))
    return ui.page("Add student", student_form())


def get_student(student_id):
    return db.one(f"SELECT st.*, u.name, u.email, c.code course, c.name course_name, d.name department {STUDENT_SQL} WHERE st.id=%s",
                  (student_id,)) or abort(404)


@bp.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
@login_required(*ADMINS)
def student_edit(student_id):
    s = get_student(student_id)
    if request.method == "POST":
        name, mail, data = read_student(student_id)
        photo = services.save_upload(request.files.get("photo"), services.IMAGES, "Photograph", 2 * 1024 * 1024)
        if photo:
            data["photo_file_id"] = photo
        db.update("users", s["user_id"], {"name": name, "email": mail, "is_active": 0 if data["status"] == "inactive" else 1})
        db.update("students", student_id, data)
        services.log(f"Updated student {name}")
        db.commit()
        flash("Student updated.", "success")
        return redirect(url_for("people.student", student_id=student_id))
    return ui.page(f"Edit {s['name']}", student_form(s))


@bp.post("/students/<int:student_id>/delete")
@login_required(*ADMINS)
def student_delete(student_id):
    s = get_student(student_id)
    if db.scalar("SELECT COUNT(*) FROM payments p JOIN fees f ON f.id=p.fee_id WHERE f.student_id=%s", (student_id,)):
        raise forms.Invalid(f"{s['name']} has payment records, which must be kept. Edit the student and set the status to inactive instead.")
    files = [r["file_id"] for r in db.query("SELECT file_id FROM submissions WHERE student_id=%s", (student_id,))] + [s["photo_file_id"]]
    db.execute("DELETE FROM fees WHERE student_id=%s", (student_id,))
    db.execute("DELETE FROM users WHERE id=%s", (s["user_id"],))  # cascades to the student's academic records
    for fid in filter(None, files):
        db.execute("DELETE FROM files WHERE id=%s", (fid,))
    services.log(f"Deleted student {s['name']} ({s['student_code']})")
    db.commit()
    flash("Student deleted.", "success")
    return redirect(url_for("people.students"))


@bp.get("/students/<int:student_id>")
@login_required()
def student(student_id):
    s = get_student(student_id)
    if g.user["role"] == "student" and s["user_id"] != g.user["id"]:
        abort(403)
    if g.user["role"] == "faculty" and not lookups.teaches(s):
        abort(403)
    photo = url_for("main.file", file_id=s["photo_file_id"]) if s["photo_file_id"] else None
    att = services.attendance_by_subject(student_id)
    res = services.results_for(student_id, published_only=not is_admin())
    blocks = [ui.details("Profile", [
        ("Student ID", s["student_code"]), ("Name", s["name"]), ("Email", s["email"]), ("Phone", s["phone"]),
        ("Department", s["department"]), ("Course", f"{s['course']} – {s['course_name']}"),
        ("Year / Semester / Section", f"Year {(s['semester'] + 1) // 2} · Sem {s['semester']} · {s['section']}"),
        ("Date of birth", f"{s['dob']:%d %b %Y}"), ("Gender", s["gender"]), ("Admitted", f"{s['admission_date']:%d %b %Y}"),
        ("Guardian", " · ".join(filter(None, [s["guardian_name"], s["guardian_phone"]])) or "—"),
        ("Address", s["address"] or "—"), ("Status", ui.badge(s["status"])), ("CGPA", res["cgpa"] if res["cgpa"] is not None else "—")], photo),
        ui.table(["Subject", "Present", "Absent", "Leave", "Attendance"],
                 [[f"{a['code']} {a['name']}", a["present"], a["absent"], a["leave"], f"{a['percent']}%" if a["percent"] is not None else "—"] for a in att],
                 "Attendance", "No attendance recorded."),
        ui.table(["Exam", "Subject", "Marks", "Grade"],
                 [[p["exam"], p["subject"], "Absent" if p["is_absent"] else f"{p['marks_obtained']:g} / {p['max_marks']:g}", p["grade"]] for p in res["papers"]],
                 "Result history", "No results yet.")]
    if is_admin():
        fees = services.fee_rows("f.student_id=%s", (student_id,))
        blocks.append(ui.table(["Fee", "Amount", "Paid", "Balance", "Status"],
                               [[ui.link(f["title"], url_for("fees.view", fee_id=f["id"])), f"₹{f['amount']:,.2f}", f"₹{f['paid']:,.2f}",
                                 f"₹{f['balance']:,.2f}", ui.badge(f["status"])] for f in fees], "Fees", "No fees assigned."))
    return ui.page(s["name"], *blocks, subtitle=s["student_code"], actions=[
        ui.edit(url_for("people.student_edit", student_id=student_id)) if is_admin() else None,
        ui.button("Result card", url_for("exams.result_card", student_id=student_id), "download", "outline-primary")
        if g.user["role"] != "faculty" else None])


@bp.get("/students/duplicates")
@login_required(*ADMINS)
def duplicates():
    rows = []
    for reason, expr in (("Same name and date of birth", "CONCAT(LOWER(u.name),'|',st.dob)"), ("Same phone number", "st.phone")):
        for grp in db.query(f"SELECT {expr} k, GROUP_CONCAT(st.id) ids FROM students st JOIN users u ON u.id=st.user_id GROUP BY k HAVING COUNT(*)>1"):
            links = []
            for sid in grp["ids"].split(","):
                s = get_student(int(sid))
                links.append(ui.link(f"{s['name']} ({s['student_code']})", url_for("people.student", student_id=s["id"])))
            rows.append([reason, Markup("<br>").join(links)])
    return ui.page("Possible duplicate records", ui.note("Records are compared on name + date of birth and on phone number. "
                   "Email addresses and student IDs are already forced to be unique."),
                   ui.table(["Why flagged", "Records"], rows, empty="No likely duplicates found."))


# ---------- faculty ----------
FAC_SQL = """SELECT f.*, u.name, u.email, d.name department FROM faculty f JOIN users u ON u.id=f.user_id
  JOIN departments d ON d.id=f.department_id"""


def get_faculty(fid):
    return db.one(FAC_SQL + " WHERE f.id=%s", (fid,)) or abort(404)


@bp.get("/faculty")
@login_required(*ADMINS)
def faculty_list():
    q, dept = f"%{request.args.get('q', '').strip()}%", ui.arg_int("department")
    sql = FAC_SQL + " WHERE (u.name LIKE %s OR f.employee_code LIKE %s OR u.email LIKE %s)"
    args = [q, q, q]
    if dept:
        sql += " AND f.department_id=%s"
        args.append(dept)
    rows = db.query(sql + " ORDER BY u.name", args)
    data = [[r["employee_code"], ui.link(r["name"], url_for("people.faculty", faculty_id=r["id"])), r["department"], r["designation"], r["phone"],
             [ui.button("View", url_for("people.faculty", faculty_id=r["id"]), "eye", "outline-secondary"),
              ui.edit(url_for("people.faculty_edit", faculty_id=r["id"])), ui.delete(url_for("people.faculty_delete", faculty_id=r["id"]), r["name"])]]
            for r in rows]
    return ui.page("Faculty", ui.filters(ui.field("q", "Search name, code or email", col=5),
                   ui.field("department", "Department", options=[("", "All departments")] + lookups.departments(), col=4)),
                   ui.table(["Code", "Name", "Department", "Designation", "Phone", ""], data, empty="No faculty found."),
                   actions=[ui.button("Add faculty", url_for("people.faculty_new"), "person-plus"),
                            ui.button("Faculty attendance", url_for("people.faculty_attendance"), "calendar-check", "outline-primary"),
                            ui.button("Subject allocation", url_for("academics.allocations"), "diagram-3", "outline-primary")])


def faculty_form(f=None):
    s = f or {}
    fields = [ui.field("name", "Full name", value=s.get("name")), ui.field("email", "Email (used to sign in)", "email", s.get("email"))]
    if not f:
        fields.append(ui.field("password", "Temporary password", "password"))
    fields += [ui.field("employee_code", "Employee code", value=s.get("employee_code")),
               ui.field("department_id", "Department", options=lookups.departments(), value=s.get("department_id")),
               ui.field("designation", "Designation", value=s.get("designation", "Assistant Professor")),
               ui.field("qualification", "Qualification", value=s.get("qualification"), required=False),
               ui.field("phone", "Phone", "tel", s.get("phone")),
               ui.field("joining_date", "Joining date", "date", s.get("joining_date"), required=False),
               ui.field("photo", "Photograph (JPG/PNG, 2 MB)", "file", required=False, accept=".jpg,.jpeg,.png")]
    return ui.form(fields, cancel=url_for("people.faculty_list"))


def save_faculty(existing=None):
    name, mail = forms.text("name", "Full name", max_len=100), forms.email()
    data = {"employee_code": forms.text("employee_code", "Employee code", max_len=20).upper(),
            "department_id": forms.integer("department_id", "Department", 1),
            "designation": forms.text("designation", "Designation", max_len=80),
            "qualification": forms.text("qualification", "Qualification", False, 120),
            "phone": forms.phone("phone", "Phone"), "joining_date": forms.day("joining_date", "Joining date", False)}
    photo = services.save_upload(request.files.get("photo"), services.IMAGES, "Photograph", 2 * 1024 * 1024)
    if photo:
        data["photo_file_id"] = photo
    if existing:
        db.update("users", existing["user_id"], {"name": name, "email": mail})
        db.update("faculty", existing["id"], data)
        fid = existing["id"]
    else:
        data["user_id"] = db.insert("users", {"name": name, "email": mail, "role": "faculty", "must_change_password": 1,
                                              "password_hash": generate_password_hash(forms.password()), "created_at": services.now()})
        fid = db.insert("faculty", data)
    services.log(f"{'Updated' if existing else 'Added'} faculty {name}")
    db.commit()
    flash("Faculty saved.", "success")
    return redirect(url_for("people.faculty", faculty_id=fid))


@bp.route("/faculty/new", methods=["GET", "POST"])
@login_required(*ADMINS)
def faculty_new():
    return save_faculty() if request.method == "POST" else ui.page("Add faculty", faculty_form())


@bp.route("/faculty/<int:faculty_id>/edit", methods=["GET", "POST"])
@login_required(*ADMINS)
def faculty_edit(faculty_id):
    f = get_faculty(faculty_id)
    return save_faculty(f) if request.method == "POST" else ui.page(f"Edit {f['name']}", faculty_form(f))


@bp.post("/faculty/<int:faculty_id>/delete")
@login_required(*ADMINS)
def faculty_delete(faculty_id):
    f = get_faculty(faculty_id)
    if db.scalar("SELECT COUNT(*) FROM allocations WHERE faculty_id=%s", (faculty_id,)):
        raise forms.Invalid("Remove or reassign this person's subject allocations first.")
    db.execute("DELETE FROM users WHERE id=%s", (f["user_id"],))
    services.log(f"Deleted faculty {f['name']}")
    db.commit()
    flash("Faculty deleted.", "success")
    return redirect(url_for("people.faculty_list"))


@bp.get("/faculty/<int:faculty_id>")
@login_required("super_admin", "college_admin", "faculty")
def faculty(faculty_id):
    if g.user["role"] == "faculty" and g.faculty["id"] != faculty_id:
        abort(403)
    f = get_faculty(faculty_id)
    photo = url_for("main.file", file_id=f["photo_file_id"]) if f["photo_file_id"] else None
    allocs = db.query(lookups.ALLOC_SQL + " WHERE al.faculty_id=%s ORDER BY c.code, su.semester", (faculty_id,))
    att = db.one("SELECT SUM(status='present') p, SUM(status='absent') a, SUM(status='leave') l FROM faculty_attendance WHERE faculty_id=%s", (faculty_id,))
    present, absent = int(att["p"] or 0), int(att["a"] or 0)
    percent = services.pct(present, present + absent)
    from .academics import week_grid
    return ui.page(f["name"], ui.details("Faculty profile", [
        ("Employee code", f["employee_code"]), ("Email", f["email"]), ("Phone", f["phone"]), ("Department", f["department"]),
        ("Designation", f["designation"]), ("Qualification", f["qualification"] or "—"),
        ("Joined", f"{f['joining_date']:%d %b %Y}" if f["joining_date"] else "—"),
        ("Attendance", f"{percent}% ({present} present, {absent} absent, {int(att['l'] or 0)} leave)" if percent is not None else "Not recorded")], photo),
        ui.table(["Course", "Class", "Subject"], [[a["course"], f"Sem {a['semester']}-{a['section']}", f"{a['code']} {a['subject']}"] for a in allocs],
                 "Assigned classes and subjects", "Nothing assigned yet."),
        week_grid("al.faculty_id=%s", (faculty_id,), "Weekly schedule"),
        actions=[ui.edit(url_for("people.faculty_edit", faculty_id=faculty_id)) if is_admin() else None])


@bp.route("/faculty-attendance", methods=["GET", "POST"])
@login_required(*ADMINS)
def faculty_attendance():
    try:
        date = services.datetime.strptime(request.values.get("date") or "", "%Y-%m-%d").date()
    except ValueError:
        date = services.today()
    if date > services.today():
        raise forms.Invalid("Attendance cannot be marked for a future date.")
    rows = db.query("""SELECT f.id, f.employee_code, u.name, a.status FROM faculty f JOIN users u ON u.id=f.user_id
        LEFT JOIN faculty_attendance a ON a.faculty_id=f.id AND a.date=%s ORDER BY u.name""", (date,))
    if request.method == "POST":
        for r in rows:
            status = forms.choice(f"status_{r['id']}", "Status", ["present", "absent", "leave"])
            db.execute("""INSERT INTO faculty_attendance (faculty_id,date,status) VALUES (%s,%s,%s)
                ON DUPLICATE KEY UPDATE status=VALUES(status)""", (r["id"], date, status))
        services.log(f"Marked faculty attendance for {date}")
        db.commit()
        flash("Faculty attendance saved.", "success")
        return redirect(url_for("people.faculty_attendance", date=date))
    data = [[r["employee_code"], r["name"], ui.select(f"status_{r['id']}", ["present", "absent", "leave"], r["status"] or "present", r["name"])] for r in rows]
    return ui.page("Faculty attendance", ui.filters(ui.field("date", "Date", "date", date, col=3, max=services.today())),
                   ui.table(["Code", "Name", "Status"], data, empty="No faculty yet.",
                            form=url_for("people.faculty_attendance", date=date), submit="Save attendance"))
