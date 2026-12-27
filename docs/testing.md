# Testing

`python -m pytest` runs 92 automated tests against a real MySQL server. All pass on MySQL 8.0.46 and 8.4.2.

| File | What it checks |
|---|---|
| `tests/test_constraints.py` | keys, foreign keys and check constraints reject bad rows |
| `tests/test_procedures.py` | stored procedures, triggers, encryption and views, including rejected cases |
| `tests/test_concurrency.py` | two users at the same time: claiming one inquiry, passing the cap, taking the last seat |
| `tests/test_security.py` | rights of each MySQL account, password hashing, login and injection text |
| `tests/test_web.py` | pages of each role, from login to Hall of Fame, plus CSRF and SQL injection attempts |

The tests rebuild the `satrack` database, so anything typed in by hand is lost. The sample data is loaded again at the end.
