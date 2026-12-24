"""Create .env with random secrets. Asks once for the MySQL root password."""
import getpass
import secrets
from pathlib import Path

ENV = Path(__file__).resolve().parent.parent / ".env"


def main():
    if ENV.exists():
        print(".env already exists, nothing changed.")
        return
    root = getpass.getpass("MySQL root password (typing stays hidden): ")
    # Single quotes keep characters such as # and spaces as they are
    root = root.replace("\\", "\\\\").replace("'", "\\'")
    lines = ["DB_HOST=127.0.0.1", "DB_PORT=3306", "DB_ROOT_USER=root",
             f"DB_ROOT_PASSWORD='{root}'"]
    for role in ("AUTH", "PUBLIC", "CONSULTANT", "TUTOR", "ADMIN"):
        # The prefix satisfies MySQL's default password policy
        lines.append(f"APP_{role}_PASSWORD=Aa1-{secrets.token_urlsafe(18)}")
    demo = "Demo-" + secrets.token_hex(4)
    lines += [f"AES_KEY={secrets.token_hex(16)}",
              f"FLASK_SECRET_KEY={secrets.token_hex(32)}",
              f"DEMO_PASSWORD={demo}"]
    ENV.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote .env. Demo password for the sample accounts: {demo}")


if __name__ == "__main__":
    main()
