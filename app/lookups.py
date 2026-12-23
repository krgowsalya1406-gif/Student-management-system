"""Option lists and ownership checks shared by several modules."""
from flask import abort, g
from . import db


def departments():
    return [(r["id"], r["name"]) for r in db.query("SELECT id,name FROM departments ORDER BY name")]


def courses():
    return [(r["id"], f"{r['code']} – {r['name']}") for r in db.query("SELECT id,code,name FROM courses ORDER BY code")]


ALLOC_SQL = """SELECT al.id, al.section, al.faculty_id, su.id subject_id, su.code, su.name subject, su.semester, su.course_id,
  c.code course, u.name faculty, u.id faculty_user_id FROM allocations al JOIN subjects su ON su.id=al.subject_id
  JOIN courses c ON c.id=su.course_id JOIN faculty f ON f.id=al.faculty_id JOIN users u ON u.id=f.user_id"""


def allocations():
    """Classes the current user may work with."""
    where, args = "1=1", []
    if g.user["role"] == "faculty":
        where, args = "al.faculty_id=%s", [g.faculty["id"]]
    elif g.user["role"] == "student":
        s = g.student
        where, args = "su.course_id=%s AND su.semester=%s AND al.section=%s", [s["course_id"], s["semester"], s["section"]]
    return db.query(f"{ALLOC_SQL} WHERE {where} ORDER BY c.code, su.semester, al.section, su.code", args)


def alloc_label(a):
    return f"{a['course']} Sem {a['semester']}-{a['section']} · {a['code']} {a['subject']}"


def allocation(alloc_id):
    a = next((x for x in allocations() if x["id"] == alloc_id), None)
    if not a:
        abort(403)
    return a


def class_students(course_id, semester, section=None):
    sql = """SELECT st.id, st.student_code, st.section, st.user_id, u.name FROM students st JOIN users u ON u.id=st.user_id
      WHERE st.status='active' AND st.course_id=%s AND st.semester=%s"""
    args = [course_id, semester]
    if section:
        sql += " AND st.section=%s"
        args.append(section)
    return db.query(sql + " ORDER BY st.student_code", args)


def teaches(student):
    return any(a["course_id"] == student["course_id"] and a["semester"] == student["semester"] and a["section"] == student["section"]
               for a in allocations())
