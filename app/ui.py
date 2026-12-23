"""Small building blocks so every screen shares one layout, one table style and one form style."""
from flask import render_template, request, url_for
from markupsafe import Markup, escape


def page(title, *blocks, subtitle=None, actions=(), **extra):
    return render_template("page.html", title=title, subtitle=subtitle, actions=[a for a in actions if a],
                           blocks=[b for b in blocks if b], **extra)


def button(label, url, icon=None, style="primary", method="get", confirm=None):
    return {"label": label, "url": url, "icon": icon, "style": style, "method": method, "confirm": confirm}


def edit(url):
    return button("Edit", url, "pencil", "outline-primary")


def delete(url, what):
    return button("Delete", url, "trash", "outline-danger", "post", f"Delete {what}? This cannot be undone.")


def field(name, label, type="text", value=None, options=None, required=True, help=None, col=6, **attrs):
    if options is not None:
        type = "select"
        options = [(str(o[0]), o[1]) if isinstance(o, (tuple, list)) else (str(o), o) for o in options]
    if request.method == "POST" and type not in ("password", "file"):
        value = request.form.get(name, value)
    return {"name": name, "label": label, "type": type, "value": "" if value is None else value, "options": options,
            "required": required, "help": help, "col": col, "attrs": attrs}


def form(fields, title=None, action="", submit="Save", cancel=None):
    return {"kind": "form", "title": title, "fields": fields, "action": action, "submit": submit, "cancel": cancel,
            "multipart": any(f["type"] == "file" for f in fields)}


def filters(*fields):
    for f in fields:
        f["value"] = request.args.get(f["name"], f["value"])
        f["required"] = False
    return {"kind": "filters", "fields": fields}


def table(headers, rows, title=None, empty="Nothing here yet.", form=None, submit=None, pager=None, buttons=()):
    """rows: list of lists. A cell may be text, Markup or a list of button() dicts."""
    return {"kind": "table", "title": title, "headers": headers, "rows": rows, "empty": empty,
            "form": form, "submit": submit, "pager": pager, "buttons": [b for b in buttons if b]}


def stats(*items):
    """items: (label, value, icon, colour, url)"""
    return {"kind": "stats", "items": items}


def details(title, pairs, photo=None):
    return {"kind": "details", "title": title, "pairs": pairs, "photo": photo}


def chart(title, type, labels, datasets, suffix="", col=6):
    cfg = {"type": type, "labels": labels, "datasets": [{"label": l, "data": d} for l, d in datasets], "suffix": suffix}
    return {"kind": "chart", "title": title, "config": cfg, "col": col, "empty": not any(v for _, d in datasets for v in d)}


def note(text, style="info"):
    return {"kind": "note", "text": text, "style": style}


def badge(text, colour=None):
    colours = {"Paid": "success", "Partial": "info", "Pending": "warning", "Overdue": "danger", "present": "success",
               "absent": "danger", "leave": "warning", "active": "success", "inactive": "secondary", "graduated": "info",
               "Submitted": "success", "Late": "warning", "Missing": "danger", "Open": "info", "Graded": "primary",
               "Pass": "success", "Fail": "danger", "Published": "success", "Draft": "secondary", "Important": "danger",
               "Event": "info", "Academic Reminder": "warning"}
    return Markup('<span class="badge text-bg-{}">{}</span>').format(colour or colours.get(text, "secondary"), text)


def link(text, url):
    return Markup('<a href="{}" class="fw-semibold">{}</a>').format(url, text)


def inp(name, value="", **attrs):
    extra = Markup(" ").join(Markup('{}="{}"').format(k.rstrip("_").replace("_", "-"), v) for k, v in attrs.items())
    return Markup('<input class="form-control form-control-sm" name="{}" value="{}" {}>').format(name, "" if value is None else value, extra)


def select(name, options, value, label=""):
    opts = Markup("").join(Markup('<option value="{}"{}>{}</option>').format(o, Markup(" selected") if o == value else "", str(o).title()) for o in options)
    return Markup('<select class="form-select form-select-sm" name="{}" aria-label="{}">{}</select>').format(name, label or name, opts)


def export_buttons(endpoint, **kw):
    args = dict(request.args.to_dict(), **kw)
    args.pop("format", None)
    args.pop("page", None)
    return [button("Excel", url_for(endpoint, format="xlsx", **args), "file-earmark-excel", "outline-success"),
            button("PDF", url_for(endpoint, format="pdf", **args), "file-earmark-pdf", "outline-danger")]


def arg_int(name):
    v = request.args.get(name, "")
    return int(v) if v.isascii() and v.isdigit() else None
