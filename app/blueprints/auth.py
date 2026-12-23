from datetime import timedelta
from flask import Blueprint, flash, g, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash
from .. import db, forms, services, ui
from ..security import login_required

bp = Blueprint("auth", __name__)
DUMMY = generate_password_hash("timing-equaliser")


def start_session(user):
    db.update("users", user["id"], {"failed_logins": 0, "locked_until": None, "last_login": services.now()})
    db.commit()
    session.clear()
    session.permanent = True
    session.update(uid=user["id"], sv=user["session_version"])
    flash(f"Welcome, {user['name']}.", "success")
    return redirect(url_for("main.dashboard"))


@bp.route("/login", methods=["GET", "POST"])
def login():
    if g.user:
        return redirect(url_for("main.dashboard"))
    error = None
    if request.method == "POST":
        mail = (request.form.get("email") or "").strip().lower()
        pw = request.form.get("password") or ""
        user = db.one("SELECT * FROM users WHERE email=%s", (mail,))
        now = services.now()
        if user and user["locked_until"] and user["locked_until"] > now:
            error = "Too many failed attempts. Try again in 15 minutes."
        elif check_password_hash(user["password_hash"] if user else DUMMY, pw) and user and user["is_active"]:
            return start_session(user)
        else:
            if user:
                fails = user["failed_logins"] + 1
                db.update("users", user["id"], {"failed_logins": 0 if fails >= 5 else fails,
                                                 "locked_until": now + timedelta(minutes=15) if fails >= 5 else None})
                db.commit()
            error = "Incorrect email or password."
    return render_template("login.html", error=error)


@bp.post("/logout")
def logout():
    if g.user:
        # invalidates every cookie issued to this account
        db.update("users", g.user["id"], {"session_version": g.user["session_version"] + 1})
        db.commit()
    session.clear()
    flash("You have signed out.", "success")
    return redirect(url_for("auth.login"))


@bp.route("/profile", methods=["GET", "POST"])
@login_required()
def profile():
    u = g.user
    if request.method == "POST":
        if request.form.get("form") == "password":
            if not check_password_hash(u["password_hash"], request.form.get("current") or ""):
                raise forms.Invalid("Current password is incorrect.")
            new = forms.password("new", "New password")
            if new != request.form.get("confirm"):
                raise forms.Invalid("The new passwords do not match.")
            if check_password_hash(u["password_hash"], new):
                raise forms.Invalid("Choose a password different from the current one.")
            version = u["session_version"] + 1
            db.update("users", u["id"], {"password_hash": generate_password_hash(new), "must_change_password": 0,
                                         "session_version": version})
            session["sv"] = version
            db.commit()
            flash("Password changed.", "success")
            return redirect(url_for("main.dashboard"))
        table, record = ("students", g.student) if g.student else ("faculty", g.faculty)
        if not record:
            raise forms.Invalid("There are no editable details for this account.")
        data = {"phone": forms.phone("phone", "Phone")}
        if g.student:
            data.update(address=forms.text("address", "Address", False),
                        guardian_name=forms.text("guardian_name", "Guardian name", False, 100),
                        guardian_phone=forms.phone("guardian_phone", "Guardian phone", False))
        photo = services.save_upload(request.files.get("photo"), services.IMAGES, "Photograph", 2 * 1024 * 1024)
        if photo:
            data["photo_file_id"] = photo
        db.update(table, record["id"], data)
        db.commit()
        flash("Profile updated.", "success")
        return redirect(url_for("auth.profile"))

    blocks = []
    if u["must_change_password"]:
        blocks.append(ui.note("Set your own password before continuing.", "warning"))
    record = g.student or g.faculty
    pairs = [("Name", u["name"]), ("Email", u["email"])]
    if g.student:
        pairs.append(("Student ID", record["student_code"]))
    if g.faculty:
        pairs.append(("Employee code", record["employee_code"]))
    photo = url_for("main.file", file_id=record["photo_file_id"]) if record and record["photo_file_id"] else None
    blocks.append(ui.details("Account", pairs, photo))
    if record and not u["must_change_password"]:
        fields = [ui.field("phone", "Phone", "tel", record["phone"])]
        if g.student:
            fields += [ui.field("guardian_name", "Guardian name", value=record["guardian_name"], required=False),
                       ui.field("guardian_phone", "Guardian phone", "tel", record["guardian_phone"], required=False),
                       ui.field("address", "Address", value=record["address"], required=False, col=12)]
        fields.append(ui.field("photo", "Photograph (JPG/PNG, 2 MB)", "file", required=False, accept=".jpg,.jpeg,.png"))
        blocks.append(ui.form(fields, "Contact details"))
    pw = ui.form([ui.field("form", "", "hidden", "password"),
                  ui.field("current", "Current password", "password", col=4),
                  ui.field("new", "New password", "password", col=4, help="8+ characters with a letter and a number"),
                  ui.field("confirm", "Confirm new password", "password", col=4)], "Change password", submit="Change password")
    blocks.append(pw)
    return ui.page("My profile", *blocks)
