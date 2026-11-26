import sys
from pathlib import Path
from functools import wraps
import os
import re
from markupsafe import escape as esc
from flask import Flask, request, redirect, render_template_string, Response

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "app"))
import db

ADMIN_USER = "admin"
ADMIN_PASS = os.environ["SVIAMS_ADMIN_PASS"]

app = Flask(__name__)
db.init_db()

def auth(f):
    @wraps(f)
    def wrapper(*a, **kw):
        c = request.authorization
        if not c or c.username != ADMIN_USER or c.password != ADMIN_PASS:
            return Response("Login required", 401,
                            {"WWW-Authenticate": 'Basic realm="SVIAMS"'})
        return f(*a, **kw)
    return wrapper

PAGE = """
<!doctype html>
<html><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>SVIAMS Admin</title>
<style>
:root{--g:#14532d;--g2:#166534;--g3:#22c55e;--bg:#f0f5f1;--line:#dce6de}
*{box-sizing:border-box}
body{margin:0;font-family:system-ui,Segoe UI,Arial,sans-serif;background:var(--bg);color:#1f2937}
header{background:var(--g);color:#fff;padding:14px 24px;display:flex;align-items:center;gap:12px;border-bottom:4px solid var(--g3)}
header b{font-size:20px;letter-spacing:.5px} header span{opacity:.75;font-size:13px}
.wrap{display:flex;min-height:calc(100vh - 64px)}
nav{width:200px;background:#fff;border-right:1px solid var(--line);padding:16px 0;flex-shrink:0}
nav a{display:block;padding:11px 24px;color:#374151;text-decoration:none;font-weight:500;border-left:4px solid transparent}
nav a:hover{background:#ecf7ef}
nav a.on{background:#e3f4e8;color:var(--g);border-left-color:var(--g3);font-weight:600}
main{flex:1;padding:24px;min-width:0}
.card{background:#fff;border:1px solid var(--line);border-radius:10px;padding:20px;box-shadow:0 1px 3px rgba(0,0,0,.05);overflow-x:auto}
h2{margin:0 0 16px;color:var(--g);font-size:22px}
table{border-collapse:collapse;width:100%;font-size:14px}
th{background:var(--g2);color:#fff;text-align:left;padding:10px;font-weight:600}
td{padding:9px 10px;border-bottom:1px solid var(--line)}
tr:nth-child(even) td{background:#f7fbf8} tr:hover td{background:#e9f7ee}
input,select{padding:7px 9px;border:1px solid #bcc9bf;border-radius:6px;font-size:14px}
input:focus,select:focus{outline:2px solid var(--g3);border-color:var(--g3)}
button{background:var(--g2);color:#fff;border:0;border-radius:6px;padding:7px 14px;font-size:14px;cursor:pointer}
button:hover{background:var(--g)}
form{margin-bottom:14px}
.b{display:inline-block;padding:2px 10px;border-radius:12px;font-size:12px;font-weight:600}
.ok{background:#dcfce7;color:#166534}.warn{background:#fef3c7;color:#92400e}
.bad{background:#fee2e2;color:#991b1b}.info{background:#dbeafe;color:#1e40af}.mut{background:#e5e7eb;color:#374151}
@media(max-width:700px){.wrap{flex-direction:column}nav{width:100%;display:flex;overflow-x:auto;padding:0}nav a{border-left:0;border-bottom:3px solid transparent;white-space:nowrap;padding:12px 16px}nav a.on{border-bottom-color:var(--g3)}}
</style></head><body>
<header><b>SVIAMS</b><span>Smart Vehicle Identification and Access Management System</span></header>
<div class="wrap">
<nav>
<a href="/" class="{{ 'on' if request.path=='/' }}">Tags</a>
<a href="/visits" class="{{ 'on' if request.path=='/visits' }}">Visits</a>
<a href="/events" class="{{ 'on' if request.path=='/events' }}">Events</a>
<a href="/export" class="{{ 'on' if request.path=='/export' }}">Export</a>
</nav>
<main><div class="card">{{ body|safe }}</div></main>
</div></body></html>
"""

def badge(text, cls):
    return f"<span class='b {cls}'>{esc(text)}</span>"
TAG_CLS = {"available": "ok", "issued": "info", "lost": "bad"}

@app.route("/")
@auth
def tags():
    rows = ""
    for t in db.list_tags():
        if t["status"] == "issued":
            delete = "in use"
        else:
            delete = (f"<form method=post action='/tags/{esc(t['uid'])}/delete' style='display:inline' "
                      f"onsubmit=\"return confirm('Delete this tag?')\"><button>Delete</button></form>")
        rows += (f"<tr><td>{esc(t['uid'])}</td><td>{esc(t['label'] or '')}</td><td>{badge(t['status'], TAG_CLS.get(t['status'], 'mut'))}</td>"
                 f"<td><form method=post action='/tags/{esc(t['uid'])}/status' style='display:inline'>"
                 f"<select name=status><option>available</option><option>lost</option></select>"
                 f"<button>Set</button></form></td><td>{delete}</td></tr>")
    body = f"""
    <h2>Tags</h2>
    <form method=post action=/tags>
      UID <input name=uid required> Label <input name=label>
      <button>Add tag</button>
    </form><br>
    <table><tr><th>UID</th><th>Label</th><th>Status</th><th>Change</th><th>Delete</th></tr>{rows}</table>
    """
    return render_template_string(PAGE, body=body)

@app.post("/tags")
@auth
def add_tag():
    uid = request.form["uid"].strip().upper()
    if not re.fullmatch(r"[0-9A-F]{8}", uid):
        return redirect("/")
    db.add_tag(uid, request.form.get("label", "").strip())
    return redirect("/")

@app.post("/tags/<uid>/delete")
@auth
def delete_tag(uid):
    db.delete_tag(uid)
    return redirect("/")

@app.post("/tags/<uid>/status")
@auth
def tag_status(uid):
    if request.form["status"] not in ("available", "lost"):
        return redirect("/")
    db.set_tag_status(uid, request.form["status"])
    return redirect("/")

@app.route("/visits")
@auth
def visits():
    q = request.args.get("q", "").strip().upper()
    day = request.args.get("date", "")
    only = request.args.get("override")
    rows = ""
    for v in db.list_visits(1000):
        if q and q not in v["plate"] and q not in v["tag_uid"]:
            continue
        if day and not v["entry_time"].startswith(day):
            continue
        if only and not v["override"]:
            continue
        flags = (badge("OVERRIDE", "warn") if v["override"] else "") + (badge("edited", "mut") if v["edited_by_guard"] else "")
        if v["exit_time"]:
            action = ""
        else:
            action = (f"<form method=post action='/visits/{v['id']}/close' style='display:inline' "
                      f"onsubmit=\"return confirm('Force exit this visit?')\"><button>Force exit</button></form>")
        rows += (f"<tr><td>{esc(v['plate'])}</td><td>{esc(v['tag_uid'])}</td>"
                 f"<td>{v['entry_time']}</td><td>{v['exit_time'] or badge('INSIDE', 'ok')}</td>"
                 f"<td>{flags}</td><td>{action}</td></tr>")
    body = f"""<h2>Visits</h2>
    <form>Plate/Tag <input name=q value="{esc(q)}"> Date <input type=date name=date value="{esc(day)}">
    <label><input type=checkbox name=override {'checked' if only else ''}> overrides only</label>
    <button>Search</button></form><br>
    <table><tr><th>Plate</th><th>Tag</th><th>Entry</th><th>Exit</th><th>Flags</th><th>Action</th></tr>{rows}</table>"""
    return render_template_string(PAGE, body=body)

@app.post("/visits/<int:visit_id>/close")
@auth
def close_visit(visit_id):
    db.force_exit(visit_id)
    return redirect("/visits")

@app.route("/events")
@auth
def events():
    rows = "".join(
        f"<tr><td>{e['time']}</td><td>{esc(e['type'])}</td><td>{esc(e['plate'] or '')}</td><td>{esc(e['tag_uid'] or '')}</td></tr>"
        for e in db.list_events())
    body = f"<h2>Events</h2><table><tr><th>Time</th><th>Type</th><th>Plate</th><th>Tag</th></tr>{rows}</table>"
    return render_template_string(PAGE, body=body)

import csv, io

@app.route("/export")
@auth
def export_page():
    body = """<h2>Export visits</h2>
    <form action="/export.csv">From <input type=date name=start required>
    To <input type=date name=end required> <button>Download CSV</button></form>"""
    return render_template_string(PAGE, body=body)

@app.route("/export.csv")
@auth
def export_csv():
    start = request.args.get("start", "")
    end = request.args.get("end", "")
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["plate", "tag", "entry_time", "exit_time", "override", "edited_by_guard", "confidence"])
    for v in db.list_visits(100000):
        day = v["entry_time"][:10]
        if start <= day <= end:
            w.writerow([v["plate"], v["tag_uid"], v["entry_time"], v["exit_time"] or "",
                        v["override"], v["edited_by_guard"], v["confidence"]])
    return Response(out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": f"attachment; filename=visits_{start}_to_{end}.csv"})

if __name__ == "__main__":
    db.purge_old()
    app.run(host="0.0.0.0", port=5000)