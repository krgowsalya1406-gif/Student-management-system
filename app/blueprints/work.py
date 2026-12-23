"""Assignments and submissions."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from .. import db, forms, lookups, services, ui
from ..security import STAFF, is_admin, login_required

bp = Blueprint("work", __name__, url_prefix="/assignments")


def assignments_for():
    allocs = {a["id"]: a for a in lookups.allocations()}
    if not allocs:
        return []
    marks = ",".join(["%s"] * len(allocs))
    rows = db.query(f"SELECT * FROM assignments WHERE allocation_id IN ({marks}) ORDER BY due_at DESC", list(allocs))
    subs = {}
    if g.student:
        subs = {s["assignment_id"]: s for s in db.query("SELECT * FROM submissions WHERE student_id=%s", (g.student["id"],))}
    now = services.now()
    for r in rows:
        r["alloc"] = allocs[r["allocation_id"]]
        s = r["submission"] = subs.get(r["id"])
        r["state"] = ("Graded" if s and s["graded_at"] else "Submitted" if s else "Open" if r["due_at"] > now else "Missing")
    return rows


def get_assignment(aid):
    return next((a for a in assignments_for() if a["id"] == aid), None) or abort(404)


def assignment_form(cur=None):
    v = cur or {}
    fields = []
    if not cur:
        fields.append(ui.field("allocation_id", "Class and subject", options=[(a["id"], lookups.alloc_label(a)) for a in lookups.allocations()], col=12))
    fields += [ui.field("title", "Title", value=v.get("title"), col=6, maxlength=150),
               ui.field("due_at", "Deadline", "datetime-local", v["due_at"].strftime("%Y-%m-%dT%H:%M") if cur else None, col=4),
               ui.field("max_marks", "Max marks", "number", v.get("max_marks", 20), col=2, min=1, step="0.01"),
               ui.field("description", "Instructions", "textarea", v.get("description"), col=12),
               ui.field("file", "Attachment (optional, 5 MB)", "file", required=False, col=12)]
    return ui.form(fields, None if cur else "Create assignment", submit="Save" if cur else "Create")


def read_assignment():
    data = {"title": forms.text("title", "Title", max_len=150), "description": forms.text("description", "Instructions", max_len=5000),
            "due_at": forms.moment("due_at", "Deadline"), "max_marks": forms.decimal("max_marks", "Max marks", 1, 1000)}
    f = services.save_upload(request.files.get("file"), services.DOCS, "Attachment")
    if f:
        data["file_id"] = f
    return data


@bp.route("/", methods=["GET", "POST"])
@login_required()
def index():
    if request.method == "POST":
        if g.user["role"] == "student":
            abort(403)
        alloc = lookups.allocation(forms.integer("allocation_id", "Class", 1))
        data = read_assignment()
        if data["due_at"] <= services.now():
            raise forms.Invalid("The deadline must be in the future.")
        data.update(allocation_id=alloc["id"], created_at=services.now())
        aid = db.insert("assignments", data)
        services.notify(services.class_user_ids(alloc["course_id"], alloc["semester"], alloc["section"]),
                        f"New assignment: {data['title']}", f"{alloc['subject']} – due {data['due_at']:%d %b %Y, %I:%M %p}.",
                        url_for("work.view", assignment_id=aid))
        services.log(f"Created assignment '{data['title']}'")
        db.commit()
        flash("Assignment created and students notified.", "success")
        return redirect(url_for("work.index"))
    items = assignments_for()
    if g.student:
        rows = [[ui.link(a["title"], url_for("work.view", assignment_id=a["id"])), a["alloc"]["subject"], f"{a['due_at']:%d %b %Y %H:%M}", ui.badge(a["state"]),
                 f"{a['submission']['marks']:g}/{a['max_marks']:g}" if a["state"] == "Graded" else "—"] for a in items]
        return ui.page("My assignments", ui.table(["Title", "Subject", "Deadline", "Status", "Marks"], rows, empty="No assignments yet."))
    counts = {r["assignment_id"]: r for r in db.query("SELECT assignment_id, COUNT(*) n, SUM(graded_at IS NOT NULL) g FROM submissions GROUP BY assignment_id")}
    rows = []
    for a in items:
        al = a["alloc"]
        total = len(lookups.class_students(al["course_id"], al["semester"], al["section"]))
        c = counts.get(a["id"], {"n": 0, "g": 0})
        rows.append([ui.link(a["title"], url_for("work.view", assignment_id=a["id"])), lookups.alloc_label(al), f"{a['due_at']:%d %b %Y %H:%M}",
                     f"{c['n']} / {total}", max(total - c["n"], 0), int(c["g"] or 0),
                     [ui.button("Review", url_for("work.view", assignment_id=a["id"]), "eye", "outline-primary"),
                      ui.edit(url_for("work.edit", assignment_id=a["id"])), ui.delete(url_for("work.delete", assignment_id=a["id"]), f"'{a['title']}' and its submissions")]])
    return ui.page("Assignments", assignment_form() if lookups.allocations() else ui.note("No classes are allocated yet.", "warning"),
                   ui.table(["Title", "Class", "Deadline", "Submitted", "Pending", "Graded", ""], rows, empty="No assignments yet."))


@bp.route("/<int:assignment_id>", methods=["GET", "POST"])
@login_required()
def view(assignment_id):
    a = get_assignment(assignment_id)
    al = a["alloc"]
    attach = ui.link("Download attachment", url_for("main.file", file_id=a["file_id"])) if a["file_id"] else "—"
    info = ui.details(a["title"], [("Class", lookups.alloc_label(al)), ("Faculty", al["faculty"]), ("Deadline", f"{a['due_at']:%d %b %Y, %I:%M %p}"),
                                   ("Maximum marks", f"{a['max_marks']:g}"), ("Instructions", a["description"]), ("Attachment", attach)])
    if g.student:
        s = a["submission"]
        closed = services.now() >= a["due_at"] or bool(s and s["graded_at"])
        if request.method == "POST":
            if closed:
                raise forms.Invalid("Submission is closed for this assignment.")
            fid = services.save_upload(request.files.get("file"), services.DOCS, "Document")
            if not fid:
                raise forms.Invalid("Choose a document to upload.")
            data = {"file_id": fid, "note": forms.text("note", "Note", False, 500), "submitted_at": services.now()}
            if s:
                db.update("submissions", s["id"], data)
                db.execute("DELETE FROM files WHERE id=%s", (s["file_id"],))
            else:
                db.insert("submissions", dict(data, assignment_id=assignment_id, student_id=g.student["id"]))
            services.notify([al["faculty_user_id"]], f"Submission: {a['title']}", f"{g.user['name']} submitted work.", url_for("work.view", assignment_id=assignment_id))
            db.commit()
            flash("Submitted successfully.", "success")
            return redirect(url_for("work.view", assignment_id=assignment_id))
        blocks = [info]
        if s:
            blocks.append(ui.details("My submission", [("Status", ui.badge(a["state"])), ("Submitted", f"{s['submitted_at']:%d %b %Y, %I:%M %p}"),
                          ("File", ui.link("Download", url_for("main.file", file_id=s["file_id"]))), ("Note", s["note"] or "—"),
                          ("Marks", f"{s['marks']:g} / {a['max_marks']:g}" if s["graded_at"] else "Not graded yet"), ("Feedback", s["feedback"] or "—")]))
        if not closed:
            blocks.append(ui.form([ui.field("file", "Document (PDF, Office, ZIP, TXT or image; 5 MB)", "file", col=12),
                                   ui.field("note", "Note to faculty", required=False, col=12)], "Replace submission" if s else "Submit your work", submit="Upload"))
        elif not s:
            blocks.append(ui.note("The deadline has passed and no work was submitted.", "danger"))
        return ui.page("Assignment", *blocks)
    subs = {s["student_id"]: s for s in db.query("SELECT * FROM submissions WHERE assignment_id=%s", (assignment_id,))}
    rows = []
    for st in lookups.class_students(al["course_id"], al["semester"], al["section"]):
        s = subs.get(st["id"])
        if s:
            status = ui.badge("Graded" if s["graded_at"] else "Submitted")
            rows.append([st["student_code"], st["name"], status, f"{s['submitted_at']:%d %b %H:%M}", ui.link("Download", url_for("main.file", file_id=s["file_id"])),
                         f"{s['marks']:g}" if s["graded_at"] else "—", [ui.button("Grade", url_for("work.grade", submission_id=s["id"]), "pencil-square", "outline-primary")]])
        else:
            rows.append([st["student_code"], st["name"], ui.badge("Pending" if a["due_at"] > services.now() else "Missing"), "—", "—", "—", []])
    return ui.page("Review submissions", info, ui.table(["Student ID", "Name", "Status", "Submitted", "File", "Marks", ""], rows, empty="No students in this class."))


@bp.route("/<int:assignment_id>/edit", methods=["GET", "POST"])
@login_required(*STAFF)
def edit(assignment_id):
    a = get_assignment(assignment_id)
    if request.method == "POST":
        data = read_assignment()
        highest = db.scalar("SELECT MAX(marks) FROM submissions WHERE assignment_id=%s", (assignment_id,))
        if highest is not None and data["max_marks"] < highest:
            raise forms.Invalid(f"A submission already has {highest:g} marks.")
        db.update("assignments", assignment_id, data)
        db.commit()
        flash("Assignment updated.", "success")
        return redirect(url_for("work.view", assignment_id=assignment_id))
    return ui.page(f"Edit: {a['title']}", assignment_form(a))


@bp.post("/<int:assignment_id>/delete")
@login_required(*STAFF)
def delete(assignment_id):
    a = get_assignment(assignment_id)
    files = [r["file_id"] for r in db.query("SELECT file_id FROM submissions WHERE assignment_id=%s", (assignment_id,))] + [a["file_id"]]
    db.execute("DELETE FROM assignments WHERE id=%s", (assignment_id,))
    for f in filter(None, files):
        db.execute("DELETE FROM files WHERE id=%s", (f,))
    services.log(f"Deleted assignment '{a['title']}'")
    db.commit()
    flash("Assignment deleted.", "success")
    return redirect(url_for("work.index"))


@bp.route("/submission/<int:submission_id>", methods=["GET", "POST"])
@login_required(*STAFF)
def grade(submission_id):
    s = db.one("""SELECT s.*, u.name, st.user_id, st.student_code FROM submissions s JOIN students st ON st.id=s.student_id
        JOIN users u ON u.id=st.user_id WHERE s.id=%s""", (submission_id,)) or abort(404)
    a = get_assignment(s["assignment_id"])  # 404 unless the class is the current user's
    if request.method == "POST":
        db.update("submissions", submission_id, {"marks": forms.decimal("marks", "Marks", 0, a["max_marks"]),
                  "feedback": forms.text("feedback", "Feedback", False, 1000), "graded_at": services.now()})
        services.notify([s["user_id"]], f"Feedback: {a['title']}", "Your submission has been graded.", url_for("work.view", assignment_id=a["id"]))
        db.commit()
        flash("Marks and feedback saved.", "success")
        return redirect(url_for("work.view", assignment_id=a["id"]))
    return ui.page(f"Grade: {s['name']}",
                   ui.details(a["title"], [("Student", f"{s['name']} ({s['student_code']})"), ("Submitted", f"{s['submitted_at']:%d %b %Y %H:%M}"),
                                           ("Note", s["note"] or "—"), ("File", ui.link("Download", url_for("main.file", file_id=s["file_id"])))]),
                   ui.form([ui.field("marks", f"Marks (out of {a['max_marks']:g})", "number", s["marks"], col=3, min=0, max=a["max_marks"], step="0.01"),
                            ui.field("feedback", "Feedback", "textarea", s["feedback"], required=False, col=12)],
                           cancel=url_for("work.view", assignment_id=a["id"])))
