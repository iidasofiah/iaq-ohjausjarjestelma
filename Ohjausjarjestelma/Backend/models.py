import sqlite3
import os
import datetime
import hashlib

DB_FILE = os.path.join(os.path.dirname(__file__), "database.db")

def _conn():
    return sqlite3.connect(DB_FILE)

def _now_iso():
    return datetime.datetime.now().isoformat(timespec="seconds")

def _hash_password(password: str) -> str:
    return hashlib.sha256(password.encode("utf-8")).hexdigest()

def init_db():
    con = _conn()
    cur = con.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS measurements(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            timestamp TEXT NOT NULL,
            temperature REAL NOT NULL,
            humidity REAL NOT NULL,
            co2 INTEGER NOT NULL,
            ventilation INTEGER NOT NULL,
            heating INTEGER NOT NULL
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS users(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT NOT NULL UNIQUE,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL
        )
        """
    )

    con.commit()

    cur.execute("SELECT COUNT(*) FROM users")
    count = cur.fetchone()[0]
    if count == 0:
        cur.execute(
            "INSERT INTO users(username, password_hash, role) VALUES (?,?,?)",
            ("admin", _hash_password("admin123"), "admin"),
        )
        con.commit()
        print("[AUTH] Default admin created: admin / admin123 (CHANGE THIS!)")

    con.close()

def insert_measurement(temperature: float, humidity: float, co2: int, ventilation: int, heating: int):
    con = _conn()
    cur = con.cursor()
    cur.execute(
        """
        INSERT INTO measurements(timestamp, temperature, humidity, co2, ventilation, heating)
        VALUES (?,?,?,?,?,?)
        """,
        (_now_iso(), float(temperature), float(humidity), int(co2), int(ventilation), int(heating)),
    )
    con.commit()
    con.close()
    
def insert_measurement_at(ts_iso: str, temperature: float, humidity: float, co2: int, ventilation: int, heating: int):
    con = _conn()
    cur = con.cursor()
    cur.execute(
        """
        INSERT INTO measurements(timestamp, temperature, humidity, co2, ventilation, heating)
        VALUES (?,?,?,?,?,?)
        """,
        (ts_iso, float(temperature), float(humidity), int(co2), int(ventilation), int(heating)),
    )
    con.commit()
    con.close()

def get_latest_data():
    con = _conn()
    cur = con.cursor()
    cur.execute(
        """
        SELECT timestamp, temperature, humidity, co2, ventilation, heating
        FROM measurements
        ORDER BY id DESC
        LIMIT 1
        """
    )
    row = cur.fetchone()
    con.close()

    if not row:
        return {
            "timestamp": None,
            "temperature": 0.0,
            "humidity": 0.0,
            "co2": 0,
            "ventilation": 0,
            "heating": 0,
        }

    return {
        "timestamp": row[0],
        "temperature": row[1],
        "humidity": row[2],
        "co2": row[3],
        "ventilation": row[4],
        "heating": row[5],
    }

def get_history(limit=30, offset=0):
    con = _conn()
    cur = con.cursor()

    cur.execute(
        """
        SELECT timestamp, temperature, humidity, co2, ventilation, heating
        FROM measurements
        ORDER BY id DESC
        LIMIT ?
        OFFSET ?
        """,
        (int(limit), int(offset)),
    )
    rows = cur.fetchall()
    con.close()

    rows.reverse()
    out = []
    for r in rows:
        out.append(
            {
                "timestamp": r[0],
                "temperature": r[1],
                "humidity": r[2],
                "co2": r[3],
                "ventilation": r[4],
                "heating": r[5],
            }
        )
    return out

def get_history_filtered(day: str | None = None, month: str | None = None, limit=500):
    """
    day: 'YYYY-MM-DD'
    month: 'YYYY-MM'
    """
    con = _conn()
    cur = con.cursor()

    where = ""
    params = []

    if day:
        where = "WHERE substr(timestamp,1,10)=?"
        params.append(day)
    elif month:
        where = "WHERE substr(timestamp,1,7)=?"
        params.append(month)

    cur.execute(
        f"""
        SELECT timestamp, temperature, humidity, co2, ventilation, heating
        FROM measurements
        {where}
        ORDER BY id DESC
        LIMIT ?
        """,
        (*params, int(limit)),
    )
    rows = cur.fetchall()
    con.close()

    rows.reverse()
    return [
        {"timestamp": r[0], "temperature": r[1], "humidity": r[2], "co2": r[3], "ventilation": r[4], "heating": r[5]}
        for r in rows
    ]

def get_daily_averages(days=30):
    con = _conn()
    cur = con.cursor()
    cur.execute(
        """
        SELECT substr(timestamp,1,10) as day,
               AVG(temperature) as avg_temp,
               AVG(humidity) as avg_hum,
               AVG(co2) as avg_co2
        FROM measurements
        GROUP BY day
        ORDER BY day DESC
        LIMIT ?
        """,
        (int(days),),
    )
    rows = cur.fetchall()
    con.close()

    rows.reverse()
    return [
        {"day": r[0], "temperature": r[1], "humidity": r[2], "co2": r[3]}
        for r in rows
    ]

def get_monthly_averages(months=12):
    con = _conn()
    cur = con.cursor()
    cur.execute(
        """
        SELECT substr(timestamp,1,7) as month,
               AVG(temperature) as avg_temp,
               AVG(humidity) as avg_hum,
               AVG(co2) as avg_co2
        FROM measurements
        GROUP BY month
        ORDER BY month DESC
        LIMIT ?
        """,
        (int(months),),
    )
    rows = cur.fetchall()
    con.close()

    rows.reverse()
    return [
        {"month": r[0], "temperature": r[1], "humidity": r[2], "co2": r[3]}
        for r in rows
    ]

def verify_user(username: str, password: str):
    con = _conn()
    cur = con.cursor()
    cur.execute("SELECT id, username, password_hash, role FROM users WHERE username=?", (username,))
    row = cur.fetchone()
    con.close()
    if not row:
        return None
    if _hash_password(password) != row[2]:
        return None
    return {"id": row[0], "username": row[1], "role": row[3]}

def create_user(username: str, password: str, role: str):
    username = (username or "").strip()
    role = (role or "").strip()

    if not username:
        raise ValueError("username_required")
    if role not in ("viewer", "operator", "admin"):
        raise ValueError("invalid_role")
    if len(password or "") < 6:
        raise ValueError("password_too_short")
    if user_exists(username):
        raise ValueError("username_taken")

    con = _conn()
    cur = con.cursor()
    cur.execute(
        "INSERT INTO users(username, password_hash, role) VALUES (?,?,?)",
        (username, _hash_password(password), role),
    )
    con.commit()
    con.close()

def list_users():
    con = _conn()
    cur = con.cursor()
    cur.execute("SELECT id, username, role FROM users ORDER BY id ASC")
    rows = cur.fetchall()
    con.close()
    return [{"id": r[0], "username": r[1], "role": r[2]} for r in rows]

ROLE_ORDER = {"viewer": 1, "operator": 2, "admin": 3}

def user_exists(username: str) -> bool:
    con = _conn()
    cur = con.cursor()
    cur.execute("SELECT 1 FROM users WHERE username=?", (username,))
    ok = cur.fetchone() is not None
    con.close()
    return ok

def set_user_password(user_id: int, new_password: str):
    con = _conn()
    cur = con.cursor()
    cur.execute(
        "UPDATE users SET password_hash=? WHERE id=?",
        (_hash_password(new_password), int(user_id)),
    )
    con.commit()
    con.close()

def change_password(username: str, old_password: str, new_password: str) -> bool:
    u = verify_user(username, old_password)
    if not u:
        return False
    set_user_password(u["id"], new_password)
    return True

def delete_user(user_id: int):
    con = _conn()
    cur = con.cursor()
    cur.execute("DELETE FROM users WHERE id=?", (int(user_id),))
    con.commit()
    con.close()
