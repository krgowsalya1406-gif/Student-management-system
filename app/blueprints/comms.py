"""Announcements, events, reminders and faculty-to-class messages."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from markupsafe import Markup
from .. import db, forms, lookups, services, ui
from ..security import STAFF, is_admin, login_required

bp = Blueprint("comms", __name__, url_prefix="/announcements")
CATEGORIES = ["Announcement", "Important", "Event", "Academic Reminder", "Message"]
AUDIENCES = {"everyone": "Everyone", "students": "All students", "faculty": "All faculty", "class": "One class"}


def visible(limit=100):
    sql = """SELECT a.*, u.name author, c.code course FROM announcements a JOIN users u ON u.id=a.created_by
        LEFT JOIN courses c ON c.id=a.course_id"""
    args = []
    role = g.user["role"]
    if role == "student":
        s = g.student
        sql += """ WHERE a.audience IN ('everyone','students') OR (a.audience='class' AND a.course_id=%s AND a.semester=%s
            AND (a.section IS NULL OR a.section=%s))"""
        args = [s["course_id"], s["semester"], s["section"]]
    elif role == "faculty":
        sql += " WHERE a.audience IN ('everyone','faculty') OR a.created_by=%s"
        args = [g.user["id"]]
    return db.query(sql + f" ORDER BY a.id DESC LIMIT {int(limit)}", args)


def class_options():
    if is_admin():
        rows = db.query("""SELECT DISTINCT st.course_id, c.code course, st.semester, st.section FROM students st JOIN courses c ON c.id=st.course_id
            WHERE st.status='active' ORDER BY c.code, st.semester, st.section""")
    else:
        rows = lookups.allocations()
    return sorted({(f"{r['course_id']}-{r['semester']}-{r['section']}", f"{r['course']} Sem {r['semester']}-{r['section']}") for r in rows}, key=lambda x: x[1])


@bp.route("/", methods=["GET", "POST"])
@login_required()
def index():
    if request.method == "POST":
        if g.user["role"] == "student":
            abort(403)
        data = {"title": forms.text("title", "Title", max_len=150), "body": forms.text("body", "Message", max_len=3000),
                "category": forms.choice("category", "Category", CATEGORIES),
                "audience": forms.choice("audience", "Audience", list(AUDIENCES) if is_admin() else ["class"]),
                "event_date": forms.day("event_date", "Event date", False), "created_by": g.user["id"], "created_at": services.now()}
        if data["category"] == "Event" and not data["event_date"]:
            raise forms.Invalid("Give the event a date.")
        if data["audience"] == "class":
            key = forms.choice("class_key", "Class", [k for k, _ in class_options()])
            course, semester, section = key.split("-", 2)
            data.update(course_id=int(course), semester=int(semester), section=section)
            users = services.class_user_ids(course, semester, section)
        else:
            roles = {"everyone": ["super_admin", "college_admin", "faculty", "student"], "students": ["student"], "faculty": ["faculty"]}[data["audience"]]
            marks = ",".join(["%s"] * len(roles))
            users = [r["id"] for r in db.query(f"SELECT id FROM users WHERE is_active=1 AND role IN ({marks})", roles)]
        aid = db.insert("announcements", data)
        services.notify([u for u in users if u != g.user["id"]], data["title"], data["body"][:200], url_for("comms.index"), f"ann-{aid}")
        services.log(f"Posted {data['category'].lower()}: {data['title']}")
        db.commit()
        flash("Published and notifications sent.", "success")
        return redirect(url_for("comms.index"))
    blocks = []
    if g.user["role"] in STAFF:
        fields = [ui.field("title", "Title", col=6, maxlength=150),
                  ui.field("category", "Category", options=CATEGORIES, value="Announcement" if is_admin() else "Message", col=3),
                  ui.field("event_date", "Event date", "date", required=False, col=3)]
        if is_admin():
            fields.append(ui.field("audience", "Audience", options=list(AUDIENCES.items()), col=6))
        else:
            fields.append(ui.field("audience", "", "hidden", "class"))
        fields += [ui.field("class_key", "Class (for “One class”)", options=[("", "—")] + class_options(), required=False, col=6),
                   ui.field("body", "Message", "textarea", col=12)]
        blocks.append(ui.form(fields, "New announcement or message", submit="Publish"))
    rows = []
    for a in visible():
        who = f"{a['course']} Sem {a['semester']}-{a['section']}" if a["audience"] == "class" else AUDIENCES[a["audience"]]
        event = Markup("<br><small>Event: {}</small>").format(f"{a['event_date']:%d %b %Y}") if a["event_date"] else ""
        row = [Markup("{}{}").format(ui.badge(a["category"]), event),
               Markup('<div class="fw-semibold">{}</div><div class="text-body-secondary pre">{}</div>').format(a["title"], a["body"]),
               f"{a['author']} → {who}", f"{a['created_at']:%d %b %Y}",
               [ui.delete(url_for("comms.delete", ann_id=a["id"]), "this announcement")] if is_admin() or a["created_by"] == g.user["id"] else []]
        rows.append(row)
    blocks.append(ui.table(["Type", "Message", "From → to", "Date", ""], rows, empty="No announcements yet."))
    return ui.page("Communication centre", *blocks)


@bp.post("/<int:ann_id>/delete")
@login_required(*STAFF)
def delete(ann_id):
    a = db.one("SELECT * FROM announcements WHERE id=%s", (ann_id,)) or abort(404)
    if not is_admin() and a["created_by"] != g.user["id"]:
        abort(403)
    db.execute("DELETE FROM announcements WHERE id=%s", (ann_id,))
    db.execute("DELETE FROM notifications WHERE dedupe_key=%s", (f"ann-{ann_id}",))
    db.commit()
    flash("Announcement deleted.", "success")
    return redirect(url_for("comms.index"))
