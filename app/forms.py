"""Server-side validation for every form."""
import re
from datetime import date, datetime, time
from decimal import Decimal, InvalidOperation
from flask import request

EMAIL_RE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
PHONE_RE = re.compile(r"^\+?\d{10,14}$")


class Invalid(Exception):
    pass


def text(name, label, required=True, max_len=255):
    v = (request.form.get(name) or "").strip()
    if required and not v:
        raise Invalid(f"{label} is required.")
    if len(v) > max_len:
        raise Invalid(f"{label} must be at most {max_len} characters.")
    return v or None


def email(name="email", label="Email"):
    v = text(name, label, max_len=150).lower()
    if not EMAIL_RE.match(v):
        raise Invalid(f"{label} is not a valid email address.")
    return v


def phone(name, label, required=True):
    v = text(name, label, required, 20)
    if v:
        v = re.sub(r"[\s-]", "", v)
        if not PHONE_RE.match(v):
            raise Invalid(f"{label} must be 10 to 14 digits.")
    return v


def password(name="password", label="Password", required=True):
    v = request.form.get(name) or ""
    if not v and not required:
        return None
    if len(v) < 8 or len(v) > 128 or not re.search(r"[A-Za-z]", v) or not re.search(r"\d", v):
        raise Invalid(f"{label} needs at least 8 characters with a letter and a number.")
    return v


def integer(name, label, lo=None, hi=None, required=True):
    v = (request.form.get(name) or "").strip()
    if not v and not required:
        return None
    try:
        n = int(v)
    except ValueError:
        raise Invalid(f"{label} must be a whole number.")
    if (lo is not None and n < lo) or (hi is not None and n > hi):
        raise Invalid(f"{label} must be between {lo} and {hi}.")
    return n


def number(value, label, lo=0, hi=10_000_000):
    try:
        n = Decimal((value or "").strip())
    except InvalidOperation:
        raise Invalid(f"{label} must be a number.")
    if not n.is_finite() or n < lo or n > hi:
        raise Invalid(f"{label} must be between {lo} and {hi}.")
    return n.quantize(Decimal("0.01"))


def decimal(name, label, lo=0, hi=10_000_000):
    return number(request.form.get(name), label, lo, hi)


def choice(name, label, options):
    v = request.form.get(name)
    if v not in [str(o) for o in options]:
        raise Invalid(f"Choose a valid {label.lower()}.")
    return v


def _parse(name, label, fmt, required):
    v = (request.form.get(name) or "").strip()
    if not v:
        if required:
            raise Invalid(f"{label} is required.")
        return None
    try:
        return datetime.strptime(v, fmt)
    except ValueError:
        raise Invalid(f"{label} is not valid.")


def day(name, label, required=True) -> date:
    v = _parse(name, label, "%Y-%m-%d", required)
    return v.date() if v else None


def clock(name, label) -> time:
    return _parse(name, label, "%H:%M", True).time()


def moment(name, label) -> datetime:
    return _parse(name, label, "%Y-%m-%dT%H:%M", True)
