"""Business rules. Every figure shown in the app is calculated here from database rows."""
import math
from datetime import datetime, timedelta
from decimal import Decimal
from zoneinfo import ZoneInfo
from flask import current_app, g, url_for
from . import db, forms

GRADES = [(90, "O", 10), (80, "A+", 9), (70, "A", 8), (60, "B+", 7), (55, "B", 6), (50, "C", 5), (0, "F", 0)]


def now():
    return datetime.now(ZoneInfo(current_app.config["TIMEZONE"])).replace(tzinfo=None, microsecond=0)


def today():
    return now().date()


def grade_for(percent, passed=True):
    if not passed:
        return "F", 0
    for floor, letter, points in GRADES:
        if percent >= floor:
            return letter, points


def pct(part, whole):
    return round(float(part) * 100 / float(whole), 1) if whole else None


def log(action):
    db.insert("activity_log", {"user_id": g.user["id"] if g.user else None, "action": action[:255], "created_at": now()})


def notify(user_ids, title, body, link=None, key=None):
    stamp = now()
    for uid in set(user_ids):
        db.execute("INSERT IGNORE INTO notifications (user_id,title,body,link,dedupe_key,created_at) VALUES (%s,%s,%s,%s,%s,%s)",
                   (uid, title[:150], body[:500], link, key, stamp))


def class_user_ids(course_id, semester, section=None):
    sql = "SELECT user_id FROM students WHERE status='active' AND course_id=%s AND semester=%s"
    args = [course_id, semester]
    if section:
        sql += " AND section=%s"
        args.append(section)
    return [r["user_id"] for r in db.query(sql, args)]


# ---------- attendance ----------
def attendance_outlook(present, absent, threshold=None):
    """percentage = present / (present + absent); approved leave is not counted."""
    t = (threshold if threshold is not None else current_app.config["LOW_ATTENDANCE"]) / 100
    total = present + absent
    out = {"present": present, "absent": absent, "total": total, "percent": pct(present, total), "need": 0, "can_miss": 0}
    if total:
        if present / total < t:
            out["need"] = math.ceil((t * total - present) / (1 - t) - 1e-9) if t < 1 else None
        else:
            out["can_miss"] = int(present / t - total + 1e-9) if t else 0
    return out


def attendance_by_subject(student_id):
    rows = db.query("""SELECT s.id, s.code, s.name, SUM(a.status='present') p, SUM(a.status='absent') ab, SUM(a.status='leave') l
        FROM attendance a JOIN subjects s ON s.id=a.subject_id WHERE a.student_id=%s GROUP BY s.id,s.code,s.name ORDER BY s.code""", (student_id,))
    return [dict(attendance_outlook(int(r["p"]), int(r["ab"])), code=r["code"], name=r["name"], leave=int(r["l"]), subject_id=r["id"]) for r in rows]


def overall_attendance(student_id):
    r = db.one("SELECT SUM(status='present') p, SUM(status='absent') ab FROM attendance WHERE student_id=%s", (student_id,))
    return attendance_outlook(int(r["p"] or 0), int(r["ab"] or 0))


def attendance_prediction(student_id, window=10, ahead=20):
    """Projection: if the next `ahead` classes follow the rate of the last `window` counted classes."""
    recent = db.query("""SELECT status FROM attendance WHERE student_id=%s AND status<>'leave'
        ORDER BY date DESC, id DESC LIMIT %s""", (student_id, window))
    now_ = overall_attendance(student_id)
    if not recent or not now_["total"]:
        return None
    rate = sum(r["status"] == "present" for r in recent) / len(recent)
    projected = round((now_["present"] + rate * ahead) * 100 / (now_["total"] + ahead), 1)
    return {"recent_rate": round(rate * 100, 1), "window": len(recent), "ahead": ahead, "projected": projected,
            "warning": projected < current_app.config["LOW_ATTENDANCE"]}


def alert_low_attendance(student_ids, subject_id):
    subject = db.one("SELECT name FROM subjects WHERE id=%s", (subject_id,))
    for sid in student_ids:
        row = next((r for r in attendance_by_subject(sid) if r["subject_id"] == subject_id), None)
        if row and row["percent"] is not None and row["percent"] < current_app.config["LOW_ATTENDANCE"]:
            uid = db.scalar("SELECT user_id FROM students WHERE id=%s", (sid,))
            notify([uid], "Low attendance alert",
                   f"{subject['name']}: {row['percent']}%. Attend the next {row['need']} classes to get back to "
                   f"{current_app.config['LOW_ATTENDANCE']:g}%.", url_for("attendance.index"), f"low-{subject_id}-{today():%Y%m}")


# ---------- results ----------
def results_for(student_id, published_only=True):
    """Returns per-paper history, per-semester subject results with SGPA, and CGPA."""
    sql = """SELECT m.marks_obtained, m.is_absent, p.max_marks, p.pass_marks, p.exam_date, e.id exam_id, e.name exam, e.type,
        e.semester, e.academic_year, e.published, s.id subject_id, s.code, s.name subject, s.credits
        FROM marks m JOIN exam_papers p ON p.id=m.paper_id JOIN examinations e ON e.id=p.exam_id
        JOIN subjects s ON s.id=p.subject_id WHERE m.student_id=%s"""
    if published_only:
        sql += " AND e.published=1"
    papers = db.query(sql + " ORDER BY e.semester, p.exam_date, s.code", (student_id,))
    groups = {}
    for p in papers:
        passed = not p["is_absent"] and p["marks_obtained"] >= p["pass_marks"]
        p["percent"] = pct(p["marks_obtained"], p["max_marks"])
        p["passed"] = passed
        p["grade"] = grade_for(p["percent"], passed)[0]
        item = groups.setdefault((p["semester"], p["subject_id"]), {"code": p["code"], "subject": p["subject"],
              "credits": p["credits"], "got": Decimal(0), "max": Decimal(0), "sem_exam": None})
        item["got"] += p["marks_obtained"]
        item["max"] += p["max_marks"]
        if p["type"] == "semester":
            item["sem_exam"] = passed if item["sem_exam"] is None else item["sem_exam"] and passed
    semesters = {}
    for (sem, _), item in groups.items():
        item["percent"] = pct(item["got"], item["max"])
        if item["sem_exam"] is None:
            item["grade"], item["points"] = "Awaited", None
        else:
            item["grade"], item["points"] = grade_for(item["percent"], item["sem_exam"] and item["percent"] >= 50)
        semesters.setdefault(sem, {"subjects": []})["subjects"].append(item)

    def gpa(items):
        done = [i for i in items if i["points"] is not None]
        credits = sum(i["credits"] for i in done)
        return round(sum(i["credits"] * i["points"] for i in done) / credits, 2) if credits else None

    for sem in semesters.values():
        sem["sgpa"] = gpa(sem["subjects"])
    everything = [i for s in semesters.values() for i in s["subjects"]]
    got = sum((i["got"] for i in everything), Decimal(0))
    maximum = sum((i["max"] for i in everything), Decimal(0))
    return {"papers": papers, "semesters": dict(sorted(semesters.items())), "cgpa": gpa(everything),
            "percent": pct(got, maximum), "backlogs": sum(i["points"] == 0 for i in everything)}


# ---------- risk ----------
def at_risk(course_id=None, faculty_id=None):
    """A student is flagged when at least one documented rule is true. No model or guesswork."""
    limit = current_app.config["LOW_ATTENDANCE"]
    where, args = ["st.status='active'"], []
    if course_id:
        where.append("st.course_id=%s")
        args.append(course_id)
    if faculty_id:
        where.append("""EXISTS (SELECT 1 FROM allocations al JOIN subjects su ON su.id=al.subject_id WHERE al.faculty_id=%s
            AND su.course_id=st.course_id AND su.semester=st.semester AND al.section=st.section)""")
        args.append(faculty_id)
    w = " AND ".join(where)
    students = db.query(f"""SELECT st.id, st.student_code, u.name, c.code course, st.semester, st.section FROM students st
        JOIN users u ON u.id=st.user_id JOIN courses c ON c.id=st.course_id WHERE {w}""", args)
    att = {r["student_id"]: pct(r["p"], r["t"]) for r in db.query(
        "SELECT student_id, SUM(status='present') p, SUM(status<>'leave') t FROM attendance GROUP BY student_id")}
    mk = {r["student_id"]: r for r in db.query("""SELECT m.student_id, SUM(m.marks_obtained) got, SUM(p.max_marks) mx,
        SUM(m.is_absent=1 OR m.marks_obtained<p.pass_marks) failed FROM marks m JOIN exam_papers p ON p.id=m.paper_id
        JOIN examinations e ON e.id=p.exam_id WHERE e.published=1 GROUP BY m.student_id""")}
    missed = {r["id"]: r["n"] for r in db.query("""SELECT st.id, COUNT(*) n FROM students st
        JOIN subjects su ON su.course_id=st.course_id AND su.semester=st.semester
        JOIN allocations al ON al.subject_id=su.id AND al.section=st.section
        JOIN assignments a ON a.allocation_id=al.id AND a.due_at<%s
        LEFT JOIN submissions s ON s.assignment_id=a.id AND s.student_id=st.id
        WHERE s.id IS NULL GROUP BY st.id""", (now(),))}
    flagged = []
    for s in students:
        reasons = []
        a = att.get(s["id"])
        if a is not None and a < limit:
            reasons.append(f"Attendance {a}% (below {limit:g}%)")
        m = mk.get(s["id"])
        if m:
            avg = pct(m["got"], m["mx"])
            if avg < 50:
                reasons.append(f"Average marks {avg}% (below 50%)")
            if m["failed"]:
                reasons.append(f"{int(m['failed'])} failed paper(s)")
        if missed.get(s["id"], 0) >= 2:
            reasons.append(f"{missed[s['id']]} assignments overdue")
        if reasons:
            flagged.append(dict(s, reasons=reasons, attendance=a, score=len(reasons)))
    return sorted(flagged, key=lambda x: (-x["score"], x["name"]))


# ---------- fees ----------
FEE_SQL = """SELECT f.*, st.student_code, st.user_id, u.name, c.code course, c.department_id,
  COALESCE((SELECT SUM(amount) FROM payments p WHERE p.fee_id=f.id),0) paid
  FROM fees f JOIN students st ON st.id=f.student_id JOIN users u ON u.id=st.user_id JOIN courses c ON c.id=st.course_id"""


def fee_rows(where="1=1", args=()):
    rows = db.query(f"{FEE_SQL} WHERE {where} ORDER BY f.due_date DESC, u.name", args)
    t = today()
    for r in rows:
        r["balance"] = r["amount"] - r["paid"]
        r["status"] = "Paid" if r["balance"] <= 0 else "Overdue" if r["due_date"] < t else "Partial" if r["paid"] else "Pending"
    return rows


def send_fee_reminders(student_id=None, days=7):
    """Notifies once per fee per state (due soon / overdue)."""
    where, args = "f.due_date<=%s", [today() + timedelta(days=days)]
    if student_id:
        where += " AND f.student_id=%s"
        args.append(student_id)
    sent = 0
    for r in fee_rows(where, args):
        if r["balance"] > 0:
            state = "overdue" if r["status"] == "Overdue" else "due"
            notify([r["user_id"]], f"Fee {'overdue' if state == 'overdue' else 'due soon'}: {r['title']}",
                   f"Balance ₹{r['balance']:,.2f}, due date {r['due_date']:%d %b %Y}.", url_for("fees.index"), f"fee-{r['id']}-{state}")
            sent += 1
    return sent


# ---------- files ----------
TYPES = {"pdf": ("application/pdf", b"%PDF"), "png": ("image/png", b"\x89PNG\r\n"), "jpg": ("image/jpeg", b"\xff\xd8\xff"),
         "jpeg": ("image/jpeg", b"\xff\xd8\xff"),
         "docx": ("application/vnd.openxmlformats-officedocument.wordprocessingml.document", b"PK\x03\x04"),
         "xlsx": ("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", b"PK\x03\x04"),
         "pptx": ("application/vnd.openxmlformats-officedocument.presentationml.presentation", b"PK\x03\x04"),
         "zip": ("application/zip", b"PK\x03\x04"), "txt": ("text/plain", b"")}
IMAGES = ("png", "jpg", "jpeg")
DOCS = ("pdf", "docx", "xlsx", "pptx", "zip", "txt", "png", "jpg", "jpeg")


def save_upload(storage, allowed, label="File", max_bytes=5 * 1024 * 1024):
    """Checks extension, size and file signature, then stores the bytes in MySQL (survives redeploys)."""
    if not storage or not storage.filename:
        return None
    name = storage.filename.replace("\\", "/").split("/")[-1][-200:]
    ext = name.rsplit(".", 1)[-1].lower() if "." in name else ""
    if ext not in allowed:
        raise forms.Invalid(f"{label} must be one of: {', '.join(allowed)}.")
    data = storage.read(max_bytes + 1)
    if not data or len(data) > max_bytes:
        raise forms.Invalid(f"{label} must be between 1 byte and {max_bytes // (1024 * 1024)} MB.")
    mime, magic = TYPES[ext]
    if not data.startswith(magic) or (ext == "txt" and b"\x00" in data):
        raise forms.Invalid(f"{label} content does not match its .{ext} extension.")
    return db.insert("files", {"original_name": name, "mime": mime, "size": len(data), "data": data,
                               "uploaded_by": g.user["id"], "created_at": now()})
