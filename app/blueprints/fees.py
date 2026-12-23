"""Fee details, payments (recorded by the office - no online gateway), receipts and reminders."""
from flask import Blueprint, abort, flash, g, redirect, request, url_for
from .. import db, exports, forms, lookups, services, ui
from ..security import ADMINS, is_admin, login_required

bp = Blueprint("fees", __name__, url_prefix="/fees")
METHODS = ["Cash", "UPI", "Card", "Bank Transfer", "Cheque"]


def get_fee(fee_id):
    rows = services.fee_rows("f.id=%s", (fee_id,))
    if not rows:
        abort(404)
    if not is_admin() and not (g.student and rows[0]["student_id"] == g.student["id"]):
        abort(403)
    return rows[0]


@bp.get("/")
@login_required("student", *ADMINS)
def index():
    if g.user["role"] == "student":
        services.send_fee_reminders(g.student["id"])
        db.commit()
        rows = services.fee_rows("f.student_id=%s", (g.student["id"],))
    else:
        where, args = ["1=1"], []
        q = (request.args.get("q") or "").strip()
        if q:
            where.append("(u.name LIKE %s OR st.student_code LIKE %s OR f.title LIKE %s)")
            args += [f"%{q}%"] * 3
        if ui.arg_int("course"):
            where.append("st.course_id=%s")
            args.append(ui.arg_int("course"))
        rows = services.fee_rows(" AND ".join(where), args)
        if request.args.get("status"):
            rows = [r for r in rows if r["status"] == request.args["status"]]
    total = sum(r["amount"] for r in rows)
    paid = sum(r["paid"] for r in rows)
    headers = ([] if g.student else ["Student"]) + ["Fee", "Sem", "Amount", "Paid", "Balance", "Due", "Status", ""]
    data = [([] if g.student else [f"{r['name']} ({r['student_code']})"]) +
            [r["title"], r["semester"], f"₹{r['amount']:,.2f}", f"₹{r['paid']:,.2f}", f"₹{r['balance']:,.2f}", f"{r['due_date']:%d %b %Y}",
             ui.badge(r["status"]), [ui.button("Details" if g.student else "Details / Pay", url_for("fees.view", fee_id=r["id"]), "eye", "outline-primary")]] for r in rows]
    blocks = [ui.stats(("Total fees", f"₹{total:,.0f}", "receipt", "primary", None), ("Paid", f"₹{paid:,.0f}", "check-circle", "success", None),
                       ("Balance", f"₹{total - paid:,.0f}", "hourglass-split", "warning", None),
                       ("Overdue items", sum(r["status"] == "Overdue" for r in rows), "exclamation-octagon", "danger", None))]
    if is_admin():
        blocks.append(ui.filters(ui.field("q", "Search student, ID or fee", col=4), ui.field("course", "Course", options=[("", "All courses")] + lookups.courses(), col=3),
                                 ui.field("status", "Status", options=[("", "Any"), "Paid", "Partial", "Pending", "Overdue"], col=3)))
    blocks.append(ui.table(headers, data, empty="No fee records."))
    return ui.page("Fees" if is_admin() else "My fees", *blocks, actions=[
        ui.button("Assign fee", url_for("fees.assign"), "plus-circle") if is_admin() else None,
        ui.button("Send due reminders", url_for("fees.remind"), "bell", "outline-warning", "post", "Notify all students with fees due within 7 days or overdue?") if is_admin() else None,
        ui.button("Payment history", url_for("fees.history"), "clock-history", "outline-primary")])


@bp.route("/assign", methods=["GET", "POST"])
@login_required(*ADMINS)
def assign():
    if request.method == "POST":
        title = forms.text("title", "Fee title", max_len=100)
        due = forms.day("due_date", "Due date")
        semester = forms.integer("semester", "Semester", 1, 12)
        code = forms.text("student_code", "Student ID", False, 24)
        if code:
            targets = db.query("SELECT st.id, st.user_id, c.semester_fee FROM students st JOIN courses c ON c.id=st.course_id WHERE st.student_code=%s", (code,))
            if not targets:
                raise forms.Invalid("No student has that ID.")
        else:
            course = forms.integer("course_id", "Course (or enter a student ID)", 1)
            targets = db.query("""SELECT st.id, st.user_id, c.semester_fee FROM students st JOIN courses c ON c.id=st.course_id
                WHERE st.status='active' AND st.course_id=%s AND st.semester=%s""", (course, semester))
            if not targets:
                raise forms.Invalid("No active students in that course and semester.")
        fixed = forms.decimal("amount", "Amount", 1) if (request.form.get("amount") or "").strip() else None
        added = 0
        for t in targets:
            amount = fixed or t["semester_fee"]
            if not amount:
                raise forms.Invalid("The course has no semester fee set; enter an amount.")
            if db.one("SELECT id FROM fees WHERE student_id=%s AND semester=%s AND title=%s", (t["id"], semester, title)):
                continue
            db.insert("fees", {"student_id": t["id"], "title": title, "semester": semester, "amount": amount, "due_date": due})
            services.notify([t["user_id"]], f"New fee: {title}", f"₹{amount:,.2f} due on {due:%d %b %Y}.", url_for("fees.index"))
            added += 1
        if not added:
            raise forms.Invalid("That fee is already assigned (no duplicates created).")
        services.log(f"Assigned fee '{title}' to {added} student(s)")
        db.commit()
        flash(f"Fee assigned to {added} student(s).", "success")
        return redirect(url_for("fees.index"))
    return ui.page("Assign fee", ui.form([
        ui.field("title", "Fee title", value="Tuition fee"), ui.field("due_date", "Due date", "date"),
        ui.field("course_id", "Whole class: course", options=[("", "—")] + lookups.courses(), required=False, col=4),
        ui.field("semester", "Semester", "number", 1, col=2, min=1, max=12),
        ui.field("student_code", "…or one student ID", required=False, col=3),
        ui.field("amount", "Amount (₹)", "number", required=False, col=3, min=1, step="0.01", help="Blank = course semester fee")],
        submit="Assign", cancel=url_for("fees.index")))


@bp.post("/remind")
@login_required(*ADMINS)
def remind():
    n = services.send_fee_reminders()
    db.commit()
    flash(f"Checked {n} due or overdue fee(s). Each student is notified once per fee and stage.", "success")
    return redirect(url_for("fees.index"))


@bp.route("/<int:fee_id>", methods=["GET", "POST"])
@login_required("student", *ADMINS)
def view(fee_id):
    fee = get_fee(fee_id)
    if request.method == "POST":
        if not is_admin():
            abort(403)
        db.one("SELECT id FROM fees WHERE id=%s FOR UPDATE", (fee_id,))  # serialise concurrent payments
        paid = db.one("SELECT COALESCE(SUM(amount),0) s FROM payments WHERE fee_id=%s FOR UPDATE", (fee_id,))["s"]
        balance = fee["amount"] - paid
        amount = forms.decimal("amount", "Amount", 1)
        if amount > balance:
            raise forms.Invalid(f"Amount exceeds the outstanding balance of ₹{max(balance, 0):,.2f}.")
        on = forms.day("paid_on", "Payment date")
        if on > services.today():
            raise forms.Invalid("Payment date cannot be in the future.")
        method = forms.choice("method", "Method", METHODS)
        reference = forms.text("reference", "Reference", method != "Cash", 60)
        pid = db.insert("payments", {"fee_id": fee_id, "amount": amount, "method": method, "reference": reference,
                                     "paid_on": on, "recorded_by": g.user["id"]})
        receipt = f"RCPT-{on.year}-{pid:05d}"
        db.update("payments", pid, {"receipt_no": receipt})
        services.notify([fee["user_id"]], "Payment received", f"₹{amount:,.2f} for {fee['title']}. Receipt {receipt}.", url_for("fees.view", fee_id=fee_id))
        services.log(f"Recorded payment {receipt} of ₹{amount:,.2f}")
        db.commit()
        flash(f"Payment recorded. Receipt {receipt}.", "success")
        return redirect(url_for("fees.view", fee_id=fee_id))
    pays = db.query("SELECT * FROM payments WHERE fee_id=%s ORDER BY id", (fee_id,))
    blocks = [ui.details(fee["title"], [("Student", f"{fee['name']} ({fee['student_code']})"), ("Course", fee["course"]), ("Semester", fee["semester"]),
                                        ("Amount", f"₹{fee['amount']:,.2f}"), ("Paid", f"₹{fee['paid']:,.2f}"), ("Balance", f"₹{fee['balance']:,.2f}"),
                                        ("Due date", f"{fee['due_date']:%d %b %Y}"), ("Status", ui.badge(fee["status"]))]),
              ui.table(["Receipt", "Date", "Method", "Reference", "Amount", ""],
                       [[p["receipt_no"], f"{p['paid_on']:%d %b %Y}", p["method"], p["reference"] or "—", f"₹{p['amount']:,.2f}",
                         [ui.button("Receipt", url_for("fees.receipt", payment_id=p["id"]), "download", "outline-primary")]] for p in pays],
                       "Payments", "No payments yet.")]
    if is_admin() and fee["balance"] > 0:
        blocks.append(ui.form([ui.field("amount", "Amount (₹)", "number", fee["balance"], col=3, min=1, max=fee["balance"], step="0.01"),
                               ui.field("method", "Method", options=METHODS, col=3),
                               ui.field("reference", "Transaction / cheque no.", required=False, col=3, help="Required unless paid in cash"),
                               ui.field("paid_on", "Date", "date", services.today(), col=3)], "Record a payment", submit="Record payment"))
    deletable = is_admin() and not pays
    return ui.page("Fee details", *blocks, actions=[
        ui.button("Edit", url_for("fees.edit", fee_id=fee_id), "pencil", "outline-primary") if is_admin() else None,
        ui.delete(url_for("fees.delete", fee_id=fee_id), "this fee") if deletable else None])


@bp.route("/<int:fee_id>/edit", methods=["GET", "POST"])
@login_required(*ADMINS)
def edit(fee_id):
    fee = get_fee(fee_id)
    if request.method == "POST":
        amount = forms.decimal("amount", "Amount", 1)
        if amount < fee["paid"]:
            raise forms.Invalid(f"Amount cannot be less than the ₹{fee['paid']:,.2f} already paid.")
        db.update("fees", fee_id, {"title": forms.text("title", "Title", max_len=100), "amount": amount, "due_date": forms.day("due_date", "Due date")})
        services.log(f"Updated fee for {fee['name']}")
        db.commit()
        flash("Fee updated.", "success")
        return redirect(url_for("fees.view", fee_id=fee_id))
    return ui.page("Edit fee", ui.form([ui.field("title", "Title", value=fee["title"]), ui.field("amount", "Amount (₹)", "number", fee["amount"], col=3, step="0.01"),
                                        ui.field("due_date", "Due date", "date", fee["due_date"], col=3)], cancel=url_for("fees.view", fee_id=fee_id)))


@bp.post("/<int:fee_id>/delete")
@login_required(*ADMINS)
def delete(fee_id):
    get_fee(fee_id)
    db.execute("DELETE FROM fees WHERE id=%s", (fee_id,))  # blocked by the database once payments exist
    db.commit()
    flash("Fee deleted.", "success")
    return redirect(url_for("fees.index"))


@bp.get("/history")
@login_required("student", *ADMINS)
def history():
    where, args = "1=1", []
    if g.student:
        where, args = "st.id=%s", [g.student["id"]]
    rows = db.query(f"""SELECT p.*, f.title, u.name, st.student_code FROM payments p JOIN fees f ON f.id=p.fee_id
        JOIN students st ON st.id=f.student_id JOIN users u ON u.id=st.user_id WHERE {where} ORDER BY p.paid_on DESC, p.id DESC""", args)
    headers = ["Receipt", "Date", "Student", "Fee", "Method", "Amount"]
    plain = [[p["receipt_no"], f"{p['paid_on']:%d %b %Y}", f"{p['name']} ({p['student_code']})", p["title"], p["method"], f"₹{p['amount']:,.2f}"] for p in rows]
    if request.args.get("format") in ("xlsx", "pdf"):
        return exports.export(request.args["format"], "Payment history", headers, plain, "payments")
    data = [r + [[ui.button("Receipt", url_for("fees.receipt", payment_id=p["id"]), "download", "outline-primary")]] for r, p in zip(plain, rows)]
    return ui.page("Payment history", ui.table(headers + [""], data, empty="No payments yet."), actions=ui.export_buttons("fees.history"))


@bp.get("/receipt/<int:payment_id>")
@login_required("student", *ADMINS)
def receipt(payment_id):
    p = db.one("SELECT * FROM payments WHERE id=%s", (payment_id,)) or abort(404)
    fee = get_fee(p["fee_id"])
    upto = db.scalar("SELECT SUM(amount) FROM payments WHERE fee_id=%s AND id<=%s", (fee["id"], payment_id))
    rows = [["Receipt number", p["receipt_no"]], ["Payment date", f"{p['paid_on']:%d %b %Y}"], ["Student", fee["name"]],
            ["Student ID", fee["student_code"]], ["Course / semester", f"{fee['course']} / {fee['semester']}"], ["Fee", fee["title"]],
            ["Fee amount", f"₹{fee['amount']:,.2f}"], ["Paid now", f"₹{p['amount']:,.2f}"], ["Balance after this payment", f"₹{fee['amount'] - upto:,.2f}"],
            ["Method", p["method"]], ["Reference", p["reference"] or "—"]]
    return exports.pdf("Fee receipt", ["Item", "Details"], rows, p["receipt_no"], wide=False)
