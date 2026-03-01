import os
import sqlite3
import hashlib

from flask import Flask, jsonify, request, make_response, send_from_directory

from auth import create_token, require_role
from models import (
    init_db,
    get_latest_data,
    get_history,
    verify_user,
    create_user,
    list_users,
    get_daily_averages,
    get_monthly_averages,
)
from simulator import simulate, backfill
from scheduler import start_scheduler

# ---------- Paths ----------
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FRONTEND_DIR = os.path.abspath(os.path.join(BASE_DIR, "..", "Frontend"))
DB_FILE = os.path.join(BASE_DIR, "database.db")


# ---------- Flask ----------
app = Flask(__name__)


# ---------- Helpers ----------
def _db_conn():
    return sqlite3.connect(DB_FILE)


def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()


def _json_error(msg: str, code: int = 400):
    return jsonify({"error": msg}), code


def _set_token_cookie(resp, token: str | None):
    """
    Aseta tai poista token-cookie.
    """
    if token:
        resp.set_cookie(
            "token",
            token,
            httponly=True,
            samesite="Lax",
            secure=False,  # jos käytät https -> True
            max_age=60 * 60 * 8,
            path="/",
        )
    else:
        resp.set_cookie(
            "token",
            "",
            httponly=True,
            samesite="Lax",
            secure=False,
            expires=0,
            path="/",
        )
    return resp


# ---------- Frontend ----------
@app.get("/")
def index():
    return send_from_directory(FRONTEND_DIR, "index.html")


# (valinnainen) jos sinulla on muita tiedostoja frontend-kansiossa myöhemmin
@app.get("/<path:path>")
def static_files(path):
    file_path = os.path.join(FRONTEND_DIR, path)
    if os.path.isfile(file_path):
        return send_from_directory(FRONTEND_DIR, path)
    return send_from_directory(FRONTEND_DIR, "index.html")


# ---------- Auth ----------
@app.post("/api/auth/login")
def api_login():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""

    if not username or not password:
        return _json_error("missing_credentials", 400)

    user = verify_user(username, password)
    if not user:
        return _json_error("invalid_credentials", 401)

    token = create_token(user["id"], user["username"], user["role"])
    resp = make_response(jsonify({"token": token, "user": user}))
    resp = _set_token_cookie(resp, token)
    return resp


@app.post("/api/auth/logout")
def api_logout():
    resp = make_response(jsonify({"ok": True}))
    resp = _set_token_cookie(resp, None)
    return resp


# ---------- Core data ----------
@app.get("/api/status")
@require_role("viewer")
def api_status():
    return jsonify(get_latest_data())


@app.get("/api/history")
@require_role("viewer")
def api_history():
    limit = int(request.args.get("limit", "30"))
    offset = int(request.args.get("offset", "0"))
    return jsonify(get_history(limit=limit, offset=offset))


@app.get("/api/history_filtered")
@require_role("viewer")
def api_history_filtered():
    """
    Suodatettu historia:
      - /api/history_filtered?day=YYYY-MM-DD&limit=2000
      - /api/history_filtered?month=YYYY-MM&limit=5000
    """
    day = request.args.get("day")
    month = request.args.get("month")
    limit = int(request.args.get("limit", "2000"))
    offset = int(request.args.get("offset", "0"))

    if not day and not month:
        return _json_error("missing_day_or_month", 400)

    con = _db_conn()
    cur = con.cursor()

    if day:
        like = f"{day}%"
        cur.execute(
            """
            SELECT timestamp, temperature, humidity, co2, ventilation, heating
            FROM measurements
            WHERE timestamp LIKE ?
            ORDER BY id DESC
            LIMIT ?
            OFFSET ?
            """,
            (like, int(limit), int(offset)),
        )
    else:
        like = f"{month}%"
        cur.execute(
            """
            SELECT timestamp, temperature, humidity, co2, ventilation, heating
            FROM measurements
            WHERE timestamp LIKE ?
            ORDER BY id DESC
            LIMIT ?
            OFFSET ?
            """,
            (like, int(limit), int(offset)),
        )

    rows = cur.fetchall()
    con.close()

    rows.reverse()
    out = [
        {
            "timestamp": r[0],
            "temperature": r[1],
            "humidity": r[2],
            "co2": r[3],
            "ventilation": r[4],
            "heating": r[5],
        }
        for r in rows
    ]
    return jsonify(out)


# ---------- Summary ----------
@app.get("/api/summary/monthly")
@require_role("viewer")
def api_summary_monthly():
    months = int(request.args.get("months", "12"))
    return jsonify(get_monthly_averages(months=months))


@app.get("/api/summary/daily")
@require_role("viewer")
def api_summary_daily():
    days = int(request.args.get("days", "30"))
    return jsonify(get_daily_averages(days=days))


# ---------- Simulate ----------
@app.get("/api/simulate")
@require_role("operator")
def api_simulate():
    # tekee yhden uuden pisteen "nyt"
    return jsonify(simulate())


# ---------- Admin: Backfill ----------
@app.get("/api/admin/backfill")
@require_role("admin")
def api_admin_backfill():
    """
    Luo historiadataa menneisyyteen:
      /api/admin/backfill?days=365&step=10
    """
    days = int(request.args.get("days", "365"))
    step = int(request.args.get("step", "10"))
    out = backfill(days=days, step_minutes=step)
    return jsonify(out)


# ---------- Users (Admin) ----------
@app.get("/api/users")
@require_role("admin")
def api_users_list():
    return jsonify(list_users())


@app.post("/api/users")
@require_role("admin")
def api_users_create():
    data = request.get_json(silent=True) or {}
    username = (data.get("username") or "").strip()
    password = data.get("password") or ""
    role = (data.get("role") or "viewer").strip()

    if not username:
        return _json_error("username_required", 400)
    if len(password) < 6:
        return _json_error("password_too_short", 400)
    if role not in ("viewer", "operator", "admin"):
        return _json_error("invalid_role", 400)

    try:
        create_user(username, password, role)
    except Exception as e:
        # usein UNIQUE constraint -> käyttäjä jo olemassa
        return _json_error(f"create_failed: {e}", 400)

    return jsonify({"ok": True})


@app.post("/api/users/<int:user_id>/reset-password")
@require_role("admin")
def api_users_reset_password(user_id: int):
    data = request.get_json(silent=True) or {}
    new_password = data.get("new_password") or ""

    if len(new_password) < 6:
        return _json_error("password_too_short", 400)

    con = _db_conn()
    cur = con.cursor()
    cur.execute("SELECT id FROM users WHERE id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        con.close()
        return _json_error("user_not_found", 404)

    cur.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (_hash_password(new_password), user_id),
    )
    con.commit()
    con.close()

    return jsonify({"ok": True})


@app.delete("/api/users/<int:user_id>")
@require_role("admin")
def api_users_delete(user_id: int):
    # estetään adminin poistaminen (valinnainen turva)
    con = _db_conn()
    cur = con.cursor()
    cur.execute("SELECT username, role FROM users WHERE id=?", (user_id,))
    row = cur.fetchone()
    if not row:
        con.close()
        return _json_error("user_not_found", 404)

    username, role = row[0], row[1]
    if role == "admin" and username == "admin":
        con.close()
        return _json_error("cannot_delete_default_admin", 400)

    cur.execute("DELETE FROM users WHERE id=?", (user_id,))
    con.commit()
    con.close()

    return jsonify({"ok": True})


# ---------- Main ----------
def create_app():
    init_db()
    start_scheduler()
    return app


if __name__ == "__main__":
    init_db()
    start_scheduler()
    app.run(host="0.0.0.0", port=5000, debug=True)
