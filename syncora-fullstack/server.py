#!/usr/bin/env python3
"""
SYNCORA — Full-Stack Smart Campus Operations & Management Platform
Zero-dependency Python 3 + SQLite3 REST API & Static File Server.

Run:
    python server.py
Then open:
    http://localhost:8000
"""

from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
import json
import os
import sqlite3
from datetime import datetime
from urllib.parse import urlparse

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
PUBLIC_DIR = os.path.join(BASE_DIR, "public")
DATA_DIR = os.path.join(BASE_DIR, "data")
DB_PATH = os.path.join(DATA_DIR, "syncora.db")
DATASET_PATH = os.path.join(DATA_DIR, "dataset.json")

STATE_KEYS = [
    "latecomers",
    "hallBookings",
    "gatePasses",
    "events",
    "complaints",
    "inquiries",
    "notifications",
]


def get_conn():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    os.makedirs(DATA_DIR, exist_ok=True)
    with get_conn() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS app_state (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                role TEXT,
                name TEXT,
                email TEXT,
                rollno TEXT,
                department TEXT,
                year TEXT,
                shift TEXT,
                designation TEXT,
                raw_json TEXT NOT NULL
            )
            """
        )
        count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        if count == 0 and os.path.exists(DATASET_PATH):
            with open(DATASET_PATH, "r", encoding="utf-8") as f:
                dataset = json.load(f)
            rows = []
            for group_name, items in dataset.items():
                if not isinstance(items, list):
                    continue
                for u in items:
                    rows.append((
                        u.get("role", group_name),
                        u.get("name", ""),
                        u.get("email", ""),
                        u.get("rollno", ""),
                        u.get("department", ""),
                        u.get("year", ""),
                        u.get("shift", ""),
                        u.get("designation", ""),
                        json.dumps(u),
                    ))
            conn.executemany(
                """
                INSERT INTO users (role, name, email, rollno, department, year, shift, designation, raw_json)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                rows,
            )
        conn.commit()


def load_state():
    with get_conn() as conn:
        rows = conn.execute("SELECT key, value_json FROM app_state").fetchall()
    return {row["key"]: json.loads(row["value_json"]) for row in rows}


def save_state_partial(payload):
    now = datetime.now().isoformat(timespec="seconds")
    with get_conn() as conn:
        for key in STATE_KEYS:
            if key in payload and isinstance(payload[key], list):
                conn.execute(
                    """
                    INSERT INTO app_state (key, value_json, updated_at)
                    VALUES (?, ?, ?)
                    ON CONFLICT(key) DO UPDATE SET value_json = excluded.value_json, updated_at = excluded.updated_at
                    """,
                    (key, json.dumps(payload[key]), now),
                )
        conn.commit()


class SyncoraHandler(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=PUBLIC_DIR, **kwargs)

    def _send_json(self, code, data):
        body = json.dumps(data).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, PUT, DELETE, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self):
        length = int(self.headers.get("Content-Length", 0))
        if length <= 0:
            return {}
        raw = self.rfile.read(length).decode("utf-8")
        return json.loads(raw)

    def do_OPTIONS(self):
        self._send_json(200, {"ok": True})

    def do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/api/health":
            with get_conn() as conn:
                user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
                state_keys = [r["key"] for r in conn.execute("SELECT key FROM app_state").fetchall()]
            return self._send_json(200, {
                "ok": True,
                "service": "SYNCORA Backend API",
                "database": "SQLite3 (data/syncora.db)",
                "users": user_count,
                "persistedKeys": state_keys,
            })

        if path == "/api/state":
            return self._send_json(200, {"ok": True, "state": load_state()})

        if path == "/api/users":
            with get_conn() as conn:
                rows = conn.execute("SELECT raw_json FROM users").fetchall()
            return self._send_json(200, {"ok": True, "users": [json.loads(r["raw_json"]) for r in rows]})

        if path in ("/api/events", "/api/complaints", "/api/enquiries", "/api/latecomers", "/api/gate-passes", "/api/hall-bookings"):
            key_map = {
                "/api/events": "events",
                "/api/complaints": "complaints",
                "/api/enquiries": "inquiries",
                "/api/latecomers": "latecomers",
                "/api/gate-passes": "gatePasses",
                "/api/hall-bookings": "hallBookings",
            }
            state = load_state()
            return self._send_json(200, {"ok": True, "items": state.get(key_map[path], [])})

        return super().do_GET()

    def do_POST(self):
        parsed = urlparse(self.path)
        path = parsed.path
        try:
            payload = self._read_json()
        except json.JSONDecodeError:
            return self._send_json(400, {"ok": False, "error": "Invalid JSON body"})

        if path == "/api/state":
            save_state_partial(payload)
            return self._send_json(200, {"ok": True, "saved": [k for k in STATE_KEYS if k in payload]})

        if path in ("/api/events", "/api/complaints", "/api/enquiries"):
            key_map = {
                "/api/events": "events",
                "/api/complaints": "complaints",
                "/api/enquiries": "inquiries",
            }
            key = key_map[path]
            state = load_state()
            items = state.get(key, [])
            items.insert(0, payload)
            save_state_partial({key: items})
            return self._send_json(201, {"ok": True, "item": payload, "count": len(items)})

        return self._send_json(404, {"ok": False, "error": "Endpoint not found"})


def main():
    init_db()
    port = int(os.environ.get("PORT", "8000"))
    server = ThreadingHTTPServer(("0.0.0.0", port), SyncoraHandler)
    print(f"SYNCORA full-stack server running at http://localhost:{port}")
    print(f"Database: {DB_PATH}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down SYNCORA server...")
        server.server_close()


if __name__ == "__main__":
    main()
