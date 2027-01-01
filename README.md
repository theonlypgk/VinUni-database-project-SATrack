# SATrack

SATrack is a management system for a small online SAT center, built on MySQL with a Flask web app. It follows a family from the first message to the center, through enrollment and practice, to the official SAT score.

Final group project for COMP3030 Databases and Database Systems, VinUniversity, Fall 2026.

## What it does

| Role | Main tasks |
|---|---|
| Consultant | records inquiries, claims them from a shared queue, enrolls students in classes |
| Tutor | manages practice sets, records results and sees weak question types for students in their own classes, ends a class |
| Admin | manages courses, classes and accounts, assigns waiting inquiries, chooses the Hall of Fame, compares channels by inquiries, conversion and revenue |
| Public | sees the Hall of Fame, without logging in |

One person can hold several roles, which is common in a small center.

![Reports page of the admin](docs/screenshots/admin_reports.png)

*Figure 1. The Reports page, seen by the admin after login. It shows inquiries per channel over time, the share of inquiries that became students, the number of students so far, and enrollments and revenue per channel. The data is invented.*

## Setup and how to run

You need [Git](https://git-scm.com) and [VS Code](https://code.visualstudio.com) on your computer. Run the commands one line at a time in the VS Code terminal, and wait until each one finishes.

### Step 1. Install the tools (once per computer)

1. Open VS Code and click *Terminal → New Terminal*.
2. Install Python 3.13.

   **Windows** (if a question appears, type `Y` and press Enter)
   ```
   winget install Python.Python.3.13
   ```

   **Mac** (needs [Homebrew](https://brew.sh))
   ```
   brew install python@3.13
   ```

3. Install MySQL 8.4.

   **Windows:** download the MSI installer of version 8.4 LTS from [dev.mysql.com](https://dev.mysql.com/downloads/mysql/) and install it. MySQL Configurator opens at the end. Keep the default settings, choose a root password and remember it, because step 4 asks for it.

   **Mac** (the root password is empty)
   ```
   brew install mysql@8.4
   brew services start mysql@8.4
   ```

4. Close VS Code completely and open it again, so that it finds the new tools.

### Step 2. Download the project

1. Click *Terminal → New Terminal* and run (Windows and Mac):
   ```
   cd ~
   git clone https://github.com/theonlypgk/VinUni-database-project-SATrack.git satrack
   ```

2. Click *File → Open Folder* and choose `satrack` in your home folder (Windows: `C:\Users\<your name>`, Mac: `/Users/<your name>`). If VS Code asks, click *Yes, I trust the authors*.

### Step 3. Install the packages

Click *Terminal → New Terminal* and run:

**Windows**
```
py -3.13 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
```

**Mac**
```
python3.13 -m venv .venv
.venv/bin/python -m pip install -r requirements.txt
```

### Step 4. Create the database

1. Create the settings file. Type the MySQL root password when asked and press Enter. Nothing appears while you type.

   **Windows**
   ```
   .venv\Scripts\python.exe scripts\init_env.py
   ```

   **Mac**
   ```
   .venv/bin/python scripts/init_env.py
   ```

   The last line shows the **demo password**. All accounts of the website use it. You can find it again in the file `.env`, on the line `DEMO_PASSWORD`.

2. Build the database, then load the sample data. This deletes an existing database called `satrack`.

   **Windows**
   ```
   .venv\Scripts\python.exe scripts\setup_db.py
   .venv\Scripts\python.exe scripts\generate_data.py
   ```

   **Mac**
   ```
   .venv/bin/python scripts/setup_db.py
   .venv/bin/python scripts/generate_data.py
   ```

   The first command ends with `created accounts`. The second prints the number of rows in each table, for example 755 inquiries and 260 students.

### Step 5. Open the website

1. Run:

   **Windows**
   ```
   .venv\Scripts\python.exe run.py
   ```

   **Mac**
   ```
   .venv/bin/python run.py
   ```

2. Open http://127.0.0.1:5000 in the browser and click *Staff login*. Use the demo password from step 4 with one of these accounts:

   | Username | Roles |
   |---|---|
   | `admin_lan` | admin |
   | `sales_minh` | consultant |
   | `kp` | consultant and Verbal tutor |
   | `co_ha` | Math tutor |
   | `thay_nam` | consultant and tutor for both subjects |

3. Keep the terminal open while using the website. To stop it, press *Ctrl + C* in the terminal (Windows and Mac).

### Step 6. Show the proof and run the tests

Click *Terminal → New Terminal* to open a second terminal, so that the website keeps running.

**Windows**
```
.venv\Scripts\python.exe scripts\demo.py
.venv\Scripts\python.exe -m pytest
```

**Mac**
```
.venv/bin/python scripts/demo.py
.venv/bin/python -m pytest
```

- `demo.py` shows the proof for each activity, described in the next section. Press Enter to go to the next part.
- `pytest` takes over a minute and ends with `92 passed`. It rebuilds the database and loads the sample data again.

### If something goes wrong

| Message | Solution |
|---|---|
| `Access denied for user 'root'` | The root password was wrong. Delete the file `.env` and run step 4 again. |
| `Can't connect to MySQL server` | MySQL is not running. Windows: open *Services*, right-click `MySQL84` and choose *Start*. Mac: run `brew services start mysql@8.4`. |
| `No module named ...` | The packages are missing. Run step 3 again. |

## Project activities: work, output and proof

The project has five activities, plus security requirements. For each one, this section says what the work is, what it produces and how to prove it.

`demo.py` from step 6 prints the proof straight from MySQL and pauses after each part. A number from 1 to 5 runs one part, for example `.venv\Scripts\python.exe scripts\demo.py 3` (Mac: `.venv/bin/python scripts/demo.py 3`). It leaves the sample data unchanged.

### Activity 1: conceptual and logical design

- Work: decide what the system must do, draw the ERD, normalize to 3NF and write the DDL.
- Output: the [design document](docs/design/SATrack_Design_Document.pdf) and [`sql/01_schema.sql`](sql/01_schema.sql). Due 25 December.
- Proof: `demo.py 1` lists the 16 tables in MySQL with their primary keys and the tables they refer to. They match the ERD.

### Activity 2: physical implementation

- Work: build the database in MySQL and load data. The brief asks for at least one view, two stored procedures and one trigger, with indexes or partitions.
- Output: the scripts in [`sql/`](sql) and the data generator. The database has 16 tables, 9 views, 21 triggers, 19 procedures and 5 secondary indexes.
- Proof: `demo.py 2` counts the objects and rows, then takes an inquiry through the procedures: created, claimed, consulted. It also shows the phone number stored encrypted.

### Activity 3: verification and validation

- Work: test that the database refuses wrong data and that every function works.
- Output: 92 automated tests in [`tests/`](tests), summarized in [docs/testing.md](docs/testing.md).
- Proof: `demo.py 3` tries eight wrong changes, such as a score of 805 or a second student in a one-to-one class, and prints the reason MySQL gives for refusing each. `python -m pytest` ends with `92 passed`; it takes over a minute, so run it before the presentation.

### Activity 4: performance testing

- Work: speed up queries and measure them before and after.
- Output: timings and execution plans for five indexes in [docs/performance](docs/performance), on the real data size and on a copy ten times larger.
- Proof: `demo.py 4` runs one query without and with its index. The plan changes from reading all 755 inquiries to reading 25. It then prints the results of the eight sample reports.

### Security requirements

- Work: give each role only the rights it needs, encrypt sensitive fields and prevent SQL injection.
- Output: [`sql/05_security.sql`](sql/05_security.sql) with five roles, encrypted contacts and salted password hashes.
- Proof: `demo.py 5` logs in to MySQL as each role and shows it being refused, for example an admin reading phone numbers. It then shows the hashes and a login with injection text that finds no user.

### Activity 5: final presentation

- Work: a demonstration of 10 to 15 minutes covering CRUD, reports and admin functions, and a response to peer feedback.
- Output: slides and the final report, due 1 January 2027, and the presentation on 11 January 2027. The answers to the peer review are in section 9 of the design document.
- Proof: the website, following the walkthrough below.

### Demo walkthrough on the website

1. Open the home page. The Hall of Fame needs no login.
2. Log in as `admin_lan` and open Classes. Try to open a SAT Math class with the tutor `kp`, who teaches Verbal. A trigger refuses it.
3. Choose SAT 1400+ with `kp` and a start date in the future. The class is saved.
4. Log in as `kp`. Add an inquiry, claim it and mark it as consulted.
5. On the same page, enroll a student in the new class. The inquiry becomes enrolled.
6. Open Inquiries, then search, filter by status and sort.
7. Open Progress and the new student. Add a practice result, change the number of wrong answers, then delete it.
8. Open a student with more practice to see the weakest question types and the progress chart.
9. Log in as `admin_lan` and open Reports: inquiries by day, month and year, and conversion and revenue per channel.
10. Still as `admin_lan`, open `/consultant/inquiries`. The page is refused, because an admin cannot see phone numbers.

To return to the original data, run step 4.2 of the setup again.

## Larger data set and performance

To repeat the measurements on ten times the data, run these commands. They overwrite the results in [docs/performance](docs/performance) for the size that is loaded. Run step 4.2 again afterwards to return to the normal data.

**Windows**
```
.venv\Scripts\python.exe scripts\setup_db.py
.venv\Scripts\python.exe scripts\generate_data.py --scale 10
.venv\Scripts\python.exe scripts\benchmark.py
```

**Mac**
```
.venv/bin/python scripts/setup_db.py
.venv/bin/python scripts/generate_data.py --scale 10
.venv/bin/python scripts/benchmark.py
```

On ten times the real data, the indexes cut the time of the five measured queries by at least half, and every report runs in under 20 ms.

## Database design

![Entity-relationship diagram](docs/erd/erd.png)

*Figure 2. ER diagram of the 16 tables and the RESULTS supertype in Crow's foot notation. Solid lines are identifying relationships and dashed lines are non-identifying.*

The full design, with requirements, business rules, normalization and the reasons behind each choice, is in the [design document](docs/design/SATrack_Design_Document.pdf).

- 16 tables in third normal form, with triggers for the rules that constraints cannot express.
- Stored procedures for every multi-step operation. Claiming an inquiry and taking the last seat lock their rows, so two users cannot both succeed.
- Nine views, four of them with window functions.
- Five secondary indexes, each measured before and after.

## Security

- The app uses five MySQL accounts, one per kind of work, each with only the rights it needs.
- Phone numbers and emails are encrypted with `aes_encrypt`. The key stays in `.env`, which git ignores.
- Passwords are salted SHA-256 hashes. A production system would use bcrypt.
- Ordinary queries are prepared statements, and the MySQL connector escapes the values of procedure calls. Every form that changes data carries a CSRF token.

## Project layout

```
app/            Flask app: one file per role, templates and static files
docs/
  design/       design document (PDF)
  erd/          ER diagrams and the script that draws them
  performance/  benchmark results with execution plans
  screenshots/  pages of the web app
  testing.md    what the tests cover
scripts/        setup, sample data, demo and benchmark
sql/            numbered scripts: schema, views and indexes, triggers,
                procedures, security, reference data, sample queries
tests/          automated tests (pytest)
run.py          starts the web app
```

## Known limits

- Tracking of tuition payments, attendance and individual test answers are out of scope.
- Emails cannot be searched, because they are stored encrypted.
- Class fees give the revenue of a channel. Discounts and refunds are not recorded.
- The app runs on Flask's development server and is meant for local use.

## Team Nghịch tử DS

| Member | Student ID | Work |
|---|---|---|
| Phùng Gia Khánh | V202502792 | database, security, performance |
| Trần Minh Phú | V202502173 | web application, Windows setup, testing, slides |
| Trần Chí Minh | V202502890 | design document, admin pages, demo scripts, README, final report |
