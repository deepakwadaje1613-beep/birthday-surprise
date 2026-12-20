"""Tiny backend for the surprise page.

Stores ONLY what the visitor explicitly submits: a written reply, or a promise
she ticks/unticks. No IP addresses, user agents or open-tracking are stored.
"""
import hmac
import html
import os
import sqlite3
import time

from flask import Flask, Response, abort, jsonify, request

app = Flask(__name__, static_folder="static", static_url_path="")
DB_PATH = os.environ.get("DB_PATH", "answers.db")
ADMIN_KEY = os.environ.get("ADMIN_KEY", "")
MAX_ROWS = 2000


def db():
    con = sqlite3.connect(DB_PATH)
    con.execute(
        "CREATE TABLE IF NOT EXISTS answers ("
        "id INTEGER PRIMARY KEY AUTOINCREMENT, ts INTEGER NOT NULL, "
        "kind TEXT NOT NULL, promise TEXT, checked INTEGER, text TEXT)"
    )
    return con


def require_admin():
    key = request.args.get("key", "")
    if not ADMIN_KEY:
        abort(503, "Set the ADMIN_KEY environment variable first.")
    if not hmac.compare_digest(key.encode(), ADMIN_KEY.encode()):
        abort(403)


@app.get("/")
def index():
    return app.send_static_file("index.html")


@app.post("/api/answer")
def answer():
    d = request.get_json(silent=True) or {}
    kind = d.get("kind")
    if kind not in ("reply", "tick"):
        abort(400)
    text = str(d.get("text", ""))[:4000] if kind == "reply" else None
    promise = str(d.get("promise", ""))[:300] if kind == "tick" else None
    checked = int(bool(d.get("checked"))) if kind == "tick" else None
    if kind == "reply" and not text.strip():
        abort(400)
    con = db()
    with con:
        if con.execute("SELECT COUNT(*) FROM answers").fetchone()[0] >= MAX_ROWS:
            abort(429)
        con.execute(
            "INSERT INTO answers (ts, kind, promise, checked, text) VALUES (?,?,?,?,?)",
            (int(time.time()), kind, promise, checked, text),
        )
    return jsonify(ok=True)


@app.get("/api/answers")
def export():
    require_admin()
    rows = db().execute(
        "SELECT ts, kind, promise, checked, text FROM answers ORDER BY id"
    ).fetchall()
    return jsonify(
        [dict(ts=r[0], kind=r[1], promise=r[2], checked=r[3], text=r[4]) for r in rows]
    )


@app.get("/admin")
def admin():
    require_admin()
    rows = db().execute(
        "SELECT ts, kind, promise, checked, text FROM answers ORDER BY id DESC"
    ).fetchall()
    out = []
    for ts, kind, promise, checked, text in rows:
        when = time.strftime("%d %b %Y, %H:%M", time.localtime(ts))
        if kind == "reply":
            what = "<b>Reply:</b> " + html.escape(text or "").replace("\n", "<br>")
        else:
            what = ("✅ ticked" if checked else "⬜ unticked") + ": " + html.escape(promise or "")
        out.append(f"<tr><td>{when}</td><td>{what}</td></tr>")
    body = (
        "<meta name=viewport content='width=device-width,initial-scale=1'>"
        "<style>body{font:16px system-ui;max-width:720px;margin:24px auto;padding:0 12px}"
        "td{padding:8px;border-bottom:1px solid #ddd;vertical-align:top}</style>"
        "<h2>Answers</h2><table>" + ("".join(out) or "<tr><td>Nothing yet.</td></tr>") + "</table>"
    )
    return Response(body, mimetype="text/html")


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)))
