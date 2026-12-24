"""Rebuild the satrack database: schema, views, triggers, procedures, roles,
login accounts and reference data. Drops an existing satrack database."""
from common import ROLES, ROOT, root_connection, run_script, setting

FILES = ["01_schema.sql", "02_views_indexes.sql", "03_triggers.sql",
         "04_procedures.sql", "05_security.sql", "06_seed_reference.sql"]


def create_accounts(conn):
    cur = conn.cursor()
    for role in ROLES:
        cur.execute(f"drop user if exists 'app_{role}'@'localhost'")
        cur.execute(f"create user 'app_{role}'@'localhost' identified by %s",
                    (setting(f"APP_{role.upper()}_PASSWORD"),))
        cur.execute(f"grant 'satrack_{role}' to 'app_{role}'@'localhost'")
        cur.execute(f"set default role 'satrack_{role}' to 'app_{role}'@'localhost'")
    conn.commit()
    cur.close()


def main():
    conn = root_connection(database=None)
    for name in FILES:
        run_script(conn, ROOT / "sql" / name)
        print("ran", name)
    create_accounts(conn)
    print("created accounts:", ", ".join(f"app_{r}" for r in ROLES))
    conn.close()


if __name__ == "__main__":
    main()
