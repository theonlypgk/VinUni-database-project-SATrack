"""Settings and database helpers shared by the scripts and tests."""
import os
from datetime import datetime
from pathlib import Path

import mysql.connector
from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

ROLES = ("auth", "public", "consultant", "tutor", "admin")


def setting(name):
    value = os.environ.get(name)
    if value is None:
        raise SystemExit(f"{name} is missing. Run: python scripts/init_env.py")
    return value


def local_offset():
    """This computer's UTC offset, so curdate() in MySQL and today's date agree."""
    offset = datetime.now().astimezone().strftime("%z")
    return f"{offset[:3]}:{offset[3:]}"


def connect(user, password, database="satrack", **kwargs):
    return mysql.connector.connect(
        host=setting("DB_HOST"), port=int(setting("DB_PORT")), user=user,
        password=password, database=database, charset="utf8mb4",
        collation="utf8mb4_0900_ai_ci", time_zone=local_offset(), **kwargs)


def root_connection(database="satrack", **kwargs):
    return connect(setting("DB_ROOT_USER"), setting("DB_ROOT_PASSWORD"), database, **kwargs)


def role_connection(role, **kwargs):
    return connect(f"app_{role}", setting(f"APP_{role.upper()}_PASSWORD"), **kwargs)


def split_sql(text):
    """Yield single statements from a script, following DELIMITER lines."""
    delimiter, buffer = ";", []
    for line in text.splitlines():
        stripped = line.strip()
        if stripped.lower().startswith("delimiter "):
            delimiter = stripped.split()[1]
            continue
        if not buffer and (not stripped or stripped.startswith("--")):
            continue
        buffer.append(line)
        if stripped.endswith(delimiter):
            yield "\n".join(buffer).rstrip()[: -len(delimiter)]
            buffer = []
    if "".join(buffer).strip():
        raise ValueError("Script ends inside a statement: " + buffer[0])


def run_script(conn, path):
    cur = conn.cursor()
    for statement in split_sql(Path(path).read_text(encoding="utf-8")):
        cur.execute(statement)
        if cur.with_rows:
            cur.fetchall()
    conn.commit()
    cur.close()
