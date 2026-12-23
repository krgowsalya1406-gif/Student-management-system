"""Thin PyMySQL layer. Every query is parameterised; one transaction per request."""
import ssl
import pymysql
from flask import g, current_app


def connect(cfg):
    kwargs = dict(cfg["DB"], charset="utf8mb4", autocommit=False,
                  cursorclass=pymysql.cursors.DictCursor, connect_timeout=10)
    if cfg.get("MYSQL_SSL") or cfg.get("MYSQL_SSL_CA"):
        ca = cfg.get("MYSQL_SSL_CA")
        if ca and ca.lstrip().startswith("-----BEGIN"):
            kwargs["ssl"] = ssl.create_default_context(cadata=ca)
        else:
            kwargs["ssl"] = ssl.create_default_context(cafile=ca or None)
    return pymysql.connect(**kwargs)


def conn():
    if "db" not in g:
        g.db = connect(current_app.config)
    return g.db


def query(sql, args=()):
    with conn().cursor() as cur:
        cur.execute(sql, args)
        return cur.fetchall()


def one(sql, args=()):
    rows = query(sql, args)
    return rows[0] if rows else None


def scalar(sql, args=()):
    row = one(sql, args)
    return next(iter(row.values())) if row else None


def execute(sql, args=()):
    with conn().cursor() as cur:
        cur.execute(sql, args)
        return cur.lastrowid


def insert(table, data):
    # table and column names come only from application code, never from requests
    cols = ",".join(data)
    marks = ",".join(["%s"] * len(data))
    return execute(f"INSERT INTO {table} ({cols}) VALUES ({marks})", list(data.values()))


def update(table, row_id, data):
    sets = ",".join(f"{c}=%s" for c in data)
    execute(f"UPDATE {table} SET {sets} WHERE id=%s", [*data.values(), row_id])


def commit():
    conn().commit()


def rollback():
    if "db" in g:
        g.db.rollback()


def close(_exc=None):
    db = g.pop("db", None)
    if db:
        db.close()  # uncommitted work is discarded


def init_schema(connection):
    import os
    with open(os.path.join(os.path.dirname(__file__), "schema.sql"), encoding="utf-8") as fh:
        text = "\n".join(l for l in fh.read().splitlines() if not l.strip().startswith("--"))
    with connection.cursor() as cur:
        for stmt in text.split(";"):
            if stmt.strip():
                cur.execute(stmt)
    connection.commit()
