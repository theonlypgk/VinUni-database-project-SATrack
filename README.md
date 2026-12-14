# SATrack: SAT Center Management System

COMP3030 Databases and Database Systems, Final Group Project, Fall 2026, VinUni

**Team:** Nghịch tử DS · **Repository:** VinUni-database-project-SATrack

## 📌 Project Title

**SATrack: SAT Center Management System**, a MySQL-backed web system that follows every customer of a small SAT test-prep center from the first inquiry to the official SAT result.

## 📄 Brief Description

### Context

Small SAT test-prep centers in Vietnam typically have a handful of tutors, one or two consultants, and a few classes per intake. The center teaches online, so new students never walk in: they find it through paid ads on Facebook and TikTok, posts on the center's page or a tutor's own page, or a referral from a past student. Day-to-day records are kept in spreadsheets, chat apps (Zalo, Messenger) and each tutor's personal files.

### Problem

This setup causes two problems.

1. **No visibility into marketing.** Nobody records which channel an inquiry came from, who is handling it, or whether it turned into an enrollment. The center cannot tell which channels bring in students, and some inquiries are never followed up.
2. **Scattered learning data and lost alumni.** Practice results live in each tutor's own files, so nobody can see which question types a student keeps getting wrong. Once a course ends, the center stops collecting students' official SAT scores and has no record of results to show new parents.

### Proposed solution

SATrack keeps this data in one MySQL database behind a role-based web interface. It covers the full customer lifecycle: *inquiry → consultation → enrollment → practice by question type → mock tests → official SAT → Hall of Fame*.

Practice is tracked by the **number of wrong answers per question type** rather than by total correct answers. A student can score well overall and still miss the same two or three questions of one type on every set. Counting mistakes per type shows that pattern.

### Scope

**In scope:** marketing channels and inquiries, consultant assignment, students and guardians, courses, classes and enrollments, practice sets by question type, mock and official SAT scores, Hall of Fame, analytics and role-based access.

**Out of scope (in consideration, waiting for advice in lab):** tuition payments, session-level attendance, a full question bank with per-question answers, university admission outcomes.

## 🎯 Functional and Non-functional Requirements

### Users and roles

| Role | Responsibilities in the system |
| :- | :- |
| Admin | Manages accounts, courses, classes, marketing channels and question types; reassigns inquiries; sees all reports. |
| Consultant | Claims inquiries from the unassigned queue, records consultation status, enrolls students from inquiries. |
| Tutor | Teaches classes, records practice results and SAT scores, reviews student progress. |
| Public visitor | Views the Hall of Fame page without logging in. |

### Functional requirements

**FR1. Authentication and access control**
- Users log in with a username and password. An account holds one or more roles (admin, consultant, tutor), because in a small center one person often covers several jobs.
- A user can do everything allowed by any of their roles and nothing more. The web interface shows only the menus of those roles, and the database session turns on only those roles' privileges.

**FR2. Inquiry management (Consultant)**
- Store each person once as a contact and each time they reach out as a new inquiry, so a repeat inquiry keeps its own channel, date and status. Add, edit, delete and search both by name or phone number. A contact can have several phone numbers, and one number cannot belong to two contacts.
- Filter and sort inquiries by channel, status (new → consulted → enrolled / dropped), consultant and date.
- New inquiries wait in an unassigned queue. A consultant claims one to handle it; an admin can reassign it to another consultant.

**FR3. Enrollment**
- Enroll one or more students from an inquiry in one transaction: create the student records, enroll them in a class and mark the inquiry as enrolled.
- Reject an enrollment when the class is full.
- Mark students as alumni at the end of their course instead of deleting them.

**FR4. Course and class management (Admin)**
- Manage courses and classes.
- Each class is identified by its course and start month, with at most one class per course per month.
- View class rosters with current enrollment against capacity.

**FR5. Practice tracking (Tutor)**
- Manage practice sets; each set targets one question type or one group of types (for example "Reading 5-9") and has a fixed number of questions.
- Record each student's first attempt at a set as the number of wrong answers.
- Compare a student's error rate across sets of the same type to see whether they are improving.

**FR6. SAT score tracking**
- Record full-length mock test scores and official SAT scores (Reading and Writing, Math), including for alumni.

**FR7. Hall of Fame**
- A public page listing every student who has an official SAT result and whose parent has agreed to be listed (`hof_consent`).
- Each student is shown once with their superscore (best Reading and Writing plus best Math across official sittings).
- Sorted by month of the most recent official sitting (newest first), then by superscore (highest first) within each month.

**FR8. Analytics and reporting**
- Inquiries per day, month and year, by channel; conversion rate per channel.
- New students per month with a running total.
- Mistakes per question type per student, and the change between consecutive practice sets of the same type.
- Reports use GROUP BY and window functions and are backed by views.

### Non-functional requirements

- **Security**
  - Least-privilege MySQL accounts per role
  - Passwords hashed with SHA2 and a per-user salt
  - Guardian phone numbers and emails encrypted with AES_ENCRYPT; phone numbers are also stored as a keyed hash so duplicates can be found
  - All application queries use prepared statements
- **Data integrity**
  - Primary, foreign, unique and check constraints
  - Multi-step operations run inside transactions
  - The business rules below are enforced with check constraints, triggers and stored procedures
  - Concurrent actions (two consultants claiming the same inquiry, two enrollments for the last seat in a class) are handled with conditional updates and row locks
- **Performance:** we generate about five years of realistic data (around 37,500 practice attempts for 50 students a year) and a 10× copy as a stress test. On both, each report query should return in under 200 ms, and every index we add comes with before/after EXPLAIN ANALYZE plans and run times.
- **Reproducibility:** cloning the repository and following this README rebuilds the same schema, sample data and outputs.
- **Usability:** a simple, consistent web interface with a dashboard for each role.

### Business rules

**Structural rules (cardinalities, used to draw the ERD)**
- A user can be a tutor, a consultant, an admin or any combination of these, and holds at least one.
- A channel brings zero or more inquiries; each inquiry comes through exactly one channel.
- A contact makes one or more inquiries; each inquiry is made by exactly one contact.
- A contact has one or more phone numbers; each phone number belongs to exactly one contact.
- A consultant handles zero or more inquiries; each inquiry is handled by at most one consultant.
- An inquiry leads to zero or more students; each student comes from exactly one inquiry.
- A course opens zero or more classes, at most one per month; each class belongs to exactly one course.
- A tutor teaches zero or more classes; each class is taught by exactly one tutor.
- A student enrolls in zero or more classes; a class has zero to `max_size` students.
- A question type is covered by zero or more practice sets; each set covers exactly one type or group of types.
- A student attempts zero or more practice sets, and each set at most once (only the first attempt counts).
- A student has zero or more SAT results; each result belongs to exactly one student and is either a mock or an official sitting.

**Integrity rules (enforced with constraints, triggers and procedures)**
- Every user holds at least one role.
- A user who leaves is deactivated (`is_active = false`), not deleted, and can no longer log in.
- A user's tutor role cannot be removed while they teach an unfinished class, and their consultant role cannot be removed while they handle an open inquiry.
- Only a consultant can claim an inquiry, and only while it is unassigned; if two consultants claim at once, the first claim wins. A consultant cannot hold more open inquiries than their `max_open_inquiries`. Only an admin can reassign an inquiry.
- Inquiry status moves new → consulted → enrolled or dropped. An inquiry must have a consultant before it is marked consulted, and it becomes enrolled only when a student is created from it.
- The center teaches online, so there are no walk-in students: every student comes from an inquiry.
- A class cannot have more students than `max_size`.
- `wrong_count` is between 0 and the set's `num_questions`.
- SAT section scores are between 200 and 800 in steps of 10; a mock result has a `mock_name` and an official result does not.
- A student appears on the Hall of Fame only if a parent has agreed (`hof_consent = true`); the page shows only the name and scores.

## 🧱 Planned Core Entities

| Entity | Type | Represents | Key attributes | Main relationships |
| :- | :- | :- | :- | :- |
| channels | Strong | A marketing channel (Facebook Ads, TikTok Ads, fanpage post, tutor's personal post, referral) | channel_id (PK), channel_name (unique), channel_type | One channel brings many inquiries |
| users | Strong, supertype | A staff account; admins are marked with is_admin | user_id (PK), username (unique), password_hash, salt, is_admin, is_active | Specialized into tutors and consultants; one person can be both |
| tutors | Subtype of users | Tutor subtype of users | user_id (PK, FK), subject (math / verbal) | Teaches many classes |
| consultants | Subtype of users | Consultant subtype of users | user_id (PK, FK), max_open_inquiries | Handles many inquiries, up to max_open_inquiries open at a time |
| contacts | Strong | A person who reaches out, usually a parent, stored once however many times they inquire | contact_id (PK), full_name, email_enc (encrypted) | Makes one or more inquiries; has one or more phone numbers |
| contact_phones | Strong | One phone number of a contact; a contact can have several | phone_hash (PK), contact_id (FK), phone_enc | Belongs to exactly one contact |
| inquiries | Strong | One time a contact reaches out; each repeat inquiry gets its own row | inquiry_id (PK), contact_id (FK), channel_id (FK), assigned_to (FK, nullable), inquired_on, status | Made by one contact through one channel; claimed by at most one consultant; leads to zero or more students |
| students | Strong | An enrolled learner, current or alumni | student_id (PK), inquiry_id (FK), full_name, grad_year, target_score, status, hof_consent | Comes from exactly one inquiry; enrolls in classes; takes practice sets; sits SAT tests |
| courses | Strong | A course offered by the center (for example "SAT 1400+") | course_id (PK), course_name (unique), level | One course opens many classes |
| classes | Weak (owner: courses) | One run of a course, starting in a given month | (course_id, start_month) (PK), tutor_id (FK), max_size; start_month is a DATE (first day of the month) | Taught by one tutor; contains many enrollments |
| enrollments | Associative | Associative entity between students and classes | (student_id, course_id, start_month) (PK), enrolled_on, status | Resolves the many-to-many between students and classes |
| question_types | Strong | A SAT question type or a group of types (for example "Words in Context", "Reading 5-9") | type_id (PK), section, type_name, category (single / group) | One type is covered by many practice sets |
| tests | Strong | A practice set for one question type or group | test_id (PK), type_id (FK), test_name, num_questions | Taken by many students |
| attempts | Associative | A student's first attempt at a practice set | (student_id, test_id) (PK), taken_on, wrong_count | Resolves the many-to-many between students and tests |
| sat_results | Weak (owner: students), supertype | One full-length SAT test taken by a student: either a practice (mock) test or the official exam | (student_id, taken_on) (PK), kind, mock_name, rw_score, math_score | Official results feed the Hall of Fame |

*Foreign keys are not all listed in this table; see the ERD for every foreign key.*

### ERD (Crow's Foot, preliminary)

![SATrack ERD](docs/erd/erd.png)

### Design notes

- `users` has overlapping, total subtypes Tutor and Consultant: one person can teach and consult. Each subtype has its own attribute (`subject`; `max_open_inquiries`), so each is a table whose primary key is also a foreign key to `users`. Admins are marked with `is_admin`.
- `classes.tutor_id` references `tutors` and `inquiries.assigned_to` references `consultants`, so the foreign keys themselves guarantee the right role.
- `sat_results` has disjoint, total subtypes Mock and Official. Only Mock has its own attribute (`mock_name`), so both stay in one table with a `kind` column.
- A contact can have several phone numbers, so they live in `contact_phones`. Its primary key is `phone_hash`, a keyed hash of the normalized number, so one number cannot be attached to a second contact and duplicate contacts are caught. `phone_enc` is the encrypted copy for display; it cannot be the key because AES with a random IV gives a different result each time.

### Planned database objects (preliminary)

- **Views**
  - `v_class_roster`: students in each class against its capacity
  - `v_channel_conversion`: inquiries, enrollments and conversion rate per channel
  - `v_type_progress`: error rate per question type and the change from the previous set
  - `v_hall_of_fame`: superscore ranking by month of the latest official SAT
- **Stored procedures**
  - `sp_create_user`: creates an account with its tutor and/or consultant rows in one transaction
  - `sp_claim_inquiry`: lets a consultant claim an unassigned inquiry; the first claim wins and no one goes over `max_open_inquiries`
  - `sp_enroll_inquiry`: creates the students from an inquiry and enrolls them in a class in one transaction
  - `sp_graduate_student`: marks a student as alumni
- **Triggers**
  - inquiry status transitions (new → consulted → enrolled or dropped)
  - class capacity check on enrollment
  - `wrong_count` not above the set's `num_questions`
  - no changes to a practice set once students have attempted it
  - every user keeps at least one role
  - every contact keeps at least one phone number

## 🔧 Tech Stack

| Layer | Technology |
| :- | :- |
| Database | MySQL 8.0, MySQL Workbench |
| Backend | Python 3, Flask, mysql-connector-python (parameterized SQL, no ORM) |
| Frontend | Jinja2 templates, Bootstrap 5, Chart.js |
| Sample data | Python Faker |
| Version control | Git and GitHub |

## 👥 Team Members and Roles

| Member | Student ID | Role |
| :- | :- | :- |
| Phung Gia Khanh | V202502792 | Team lead. Database design, stored procedures and triggers, backend, performance tuning, security configuration. |
| Tran Minh Phu | V202502173 | Frontend pages and dashboards, functional and end-to-end testing, presentation slides. |
| Tran Chi Minh | V202502890 | Sample data generation, constraint test cases, report and documentation. |

Each member will present one part of the system and answer questions on it.

## 📅 Project Timeline

| Phase | Dates | Milestone |
| :- | :- | :- |
| 1. Proposal | Dec 12 – 13 | Team registration, topic and README submitted (Dec 13) |
| 2. Peer review and requirements | Dec 14 – 18 | Peer reviews submitted (Dec 18) |
| 3. Design and implementation | Dec 19 – 25 | Design document: ERD, DDL, task division (Dec 25) |
| 4. Validation, tuning and security | Dec 25 – 27 | Final report, slides and code (Dec 27) |
| 5. Presentation | Dec 28 | In-class demo and Q&A |

### Phase 1. Proposal (Dec 12 – 13)
- Form the team and choose the topic (all).
- Create the public repository and add all members as collaborators (Khanh).
- Write and review this README (Khanh writes, Phu and Minh review).

**Deliverable:** public repository with README; link submitted on Canvas.

### Phase 2. Peer review and requirements (Dec 14 – 18)
- Review other teams' proposals (all).
- Read the feedback on our proposal and update the README where needed (all).
- Update the ERD and business rules based on peer feedback (Khanh).
- Set up the environment: MySQL, Flask skeleton, repository folder structure (Khanh, Phu).
- Write the Faker script outline for sample data (Minh).

**Deliverable:** peer reviews (Dec 18); draft ERD and requirements in the repository.

### Phase 3. Design and implementation (Dec 19 – 25)
- Finalize the ERD and normalize every table to 3NF, documenting keys, functional dependencies and indexes (Khanh).
- Write the DDL scripts with all constraints and deploy the schema (Khanh).
- Generate and load sample data, including a large data set for performance tests (Minh).
- Implement views, stored procedures and triggers (Phu, Khanh).
- Build the web pages: login, management pages with search, filter and sort, practice entry, Hall of Fame, report dashboard (Phu, with Khanh on the backend).
- Write the task division for the design document (all).

**Deliverable:** design document with ERD, normalization notes, DDL and task division (Dec 25); working schema and core web pages.

### Phase 4. Validation, tuning and security (Dec 25 – 27)
- Verification: check the schema against each requirement; test constraints and referential integrity with invalid inserts that must fail (Minh).
- End-to-end testing of every web feature, recorded as test cases (Phu).
- Performance: generate about five years of data (around 37,500 practice attempts) plus a 10× stress-test copy; on both, measure the heaviest report queries with EXPLAIN ANALYZE, add indexes, measure again and record the comparison (Khanh).
- Security: create the role-based MySQL accounts, verify each one's privileges, encrypt sensitive fields, and demonstrate that SQL injection attempts fail (Khanh).
- Write the final report and slides; check that a fresh clone reproduces the results (Minh, Phu).

**Deliverable:** report (PDF), slides (PDF) and documented, reproducible code on GitHub (Dec 27).

### Phase 5. Presentation (Dec 28)
- 10 to 15 minute demo following one story: a consultant receives an inquiry from Facebook and enrolls the student; a tutor records practice results and sees which question types need work; an official score is recorded and the Hall of Fame updates; the admin reviews reports and access control.
- Q&A on design decisions, with each member covering their own part; incorporate peer feedback.

**Deliverable:** in-class presentation and Q&A.
