-- SATrack: SAT Center Management System
-- 01_schema.sql: tables, keys and constraints (MySQL 8.0.16 or later)
drop database if exists satrack;
create database satrack character set utf8mb4 collate utf8mb4_0900_ai_ci;
use satrack;

-- Marketing channels
create table channels (
  channel_id    tinyint      not null auto_increment,
  channel_name  varchar(60)  not null,
  channel_type  enum('paid','organic','referral') not null,
  constraint pk_channels primary key (channel_id),
  constraint uq_channels_name unique (channel_name)
);

-- Staff: supertype users, inclusive subtypes tutors and consultants
create table users (
  user_id        int          not null auto_increment,
  username       varchar(40)  not null,
  password_hash  char(64)     not null,   -- sha2(concat(salt, password), 256)
  salt           char(32)     not null,   -- random per user
  is_admin       boolean      not null default false,
  is_active      boolean      not null default true,   -- false = left the center
  constraint pk_users primary key (user_id),
  constraint uq_users_username unique (username)
);

create table tutors (
  user_id  int not null,
  subject  enum('math','verbal','both') not null,   -- what the tutor can teach
  constraint pk_tutors primary key (user_id),
  constraint fk_tutors_user foreign key (user_id) references users (user_id)
);

create table consultants (
  user_id             int     not null,
  max_open_inquiries  tinyint not null default 15,
  constraint pk_consultants primary key (user_id),
  constraint fk_consultants_user foreign key (user_id) references users (user_id),
  constraint ck_consultants_cap check (max_open_inquiries between 1 and 50)
);

-- Contacts (whoever writes to the center) and their phone numbers
create table contacts (
  contact_id  int            not null auto_increment,
  full_name   varchar(100)   not null,
  email_enc   varbinary(320) null,        -- aes_encrypt(email, key)
  constraint pk_contacts primary key (contact_id)
);

create table contact_phones (
  phone_enc   varbinary(32) not null,     -- aes_encrypt(normalized number, key)
  contact_id  int           not null,
  constraint pk_contact_phones primary key (phone_enc),
  constraint fk_phones_contact foreign key (contact_id)
    references contacts (contact_id) on delete cascade
);

-- Inquiries (always about new students) and students
create table inquiries (
  inquiry_id   int      not null auto_increment,
  contact_id   int      null,             -- null = never replied, contact deleted
  channel_id   tinyint  not null,
  assigned_to  int      null,             -- null = waiting in the queue
  inquired_on  date     not null,
  status       enum('new','consulted','enrolled','dropped','no_reply') not null default 'new',
  constraint pk_inquiries primary key (inquiry_id),
  constraint fk_inq_contact    foreign key (contact_id)  references contacts (contact_id),
  constraint fk_inq_channel    foreign key (channel_id)  references channels (channel_id),
  constraint fk_inq_consultant foreign key (assigned_to) references consultants (user_id),
  constraint ck_inq_contact  check (contact_id is not null or status = 'no_reply'),
  constraint ck_inq_assigned check (status = 'new' or assigned_to is not null)
);

create table students (
  student_id    int          not null auto_increment,
  inquiry_id    int          not null,    -- the inquiry that brought them in
  full_name     varchar(100) not null,
  grad_year     smallint     not null,    -- high-school graduation year
  target_score  smallint     null,
  status        enum('active','alumni') not null default 'active',  -- kept by trigger
  hof_consent   boolean      not null default false,             -- the family agreed
  hof_visible   boolean      not null default false,             -- the center shows the score
  constraint pk_students primary key (student_id),
  constraint fk_students_inquiry foreign key (inquiry_id) references inquiries (inquiry_id),
  constraint ck_students_hof    check (hof_consent or not hof_visible),
  constraint ck_students_grad   check (grad_year between 2020 and 2040),
  constraint ck_students_target check (target_score between 400 and 1600
                                       and target_score % 10 = 0)
);

-- Courses, classes (ID-dependent on courses), enrollments
create table courses (
  course_id    smallint    not null auto_increment,
  course_name  varchar(80) not null,      -- for example 'SAT 1400+'
  subject      enum('math','verbal','both') not null,   -- both = the student chooses
  level        enum('foundation','advanced','all levels') not null,
  constraint pk_courses primary key (course_id),
  constraint uq_courses_name unique (course_name)
);

create table classes (
  course_id    smallint not null,
  start_date   date     not null,         -- first lesson
  section_no   tinyint  not null default 1,
  tutor_id     int      not null,
  fee          int      not null,         -- tuition per student, in VND
  max_size     tinyint  not null,
  ended_on     date     null,             -- null = not finished yet
  constraint pk_classes primary key (course_id, start_date, section_no),
  constraint fk_classes_course foreign key (course_id) references courses (course_id),
  constraint fk_classes_tutor  foreign key (tutor_id)  references tutors (user_id),
  constraint ck_classes_section check (section_no between 1 and 99),
  constraint ck_classes_fee     check (fee >= 0),
  constraint ck_classes_size    check (max_size between 1 and 30),
  constraint ck_classes_end     check (ended_on >= start_date)
);

create table enrollments (
  student_id   int      not null,
  course_id    smallint not null,
  start_date   date     not null,
  section_no   tinyint  not null,
  enrolled_on  date     not null,
  constraint pk_enrollments primary key (student_id, course_id, start_date, section_no),
  constraint fk_enr_student foreign key (student_id) references students (student_id),
  constraint fk_enr_class   foreign key (course_id, start_date, section_no)
    references classes (course_id, start_date, section_no),
  constraint ck_enr_before_start check (enrolled_on < start_date)
);

-- Practice by question type
create table question_types (
  type_id    smallint     not null auto_increment,
  section    enum('math','verbal') not null,     -- verbal = Reading and Writing
  type_name  varchar(100) not null,
  category   enum('single','group') not null,   -- group = timed section practice
  constraint pk_question_types primary key (type_id),
  constraint uq_qtypes_name unique (section, type_name)
);

create table tests (
  test_id        int          not null auto_increment,
  type_id        smallint     not null,
  test_name      varchar(120) not null,
  num_questions  tinyint      not null,
  constraint pk_tests primary key (test_id),
  constraint uq_tests_name unique (test_name),
  constraint fk_tests_type foreign key (type_id) references question_types (type_id),
  constraint ck_tests_num check (num_questions between 1 and 100)
);

create table attempts (
  student_id   int     not null,
  test_id      int     not null,
  taken_on     date    not null,
  wrong_count  tinyint not null,          -- <= num_questions, checked by trigger
  constraint pk_attempts primary key (student_id, test_id),   -- first attempt only
  constraint fk_att_student foreign key (student_id) references students (student_id),
  constraint fk_att_test    foreign key (test_id)    references tests (test_id),
  constraint ck_att_wrong check (wrong_count >= 0)
);

-- RESULTS supertype (exclusive subtypes): one table per subtype
create table official_results (
  student_id  int      not null,
  taken_on    date     not null,          -- official test date
  rw_score    smallint not null,
  math_score  smallint not null,
  constraint pk_official_results primary key (student_id, taken_on),
  constraint fk_official_student foreign key (student_id) references students (student_id),
  constraint ck_official_rw   check (rw_score   between 200 and 800 and rw_score   % 10 = 0),
  constraint ck_official_math check (math_score between 200 and 800 and math_score % 10 = 0)
);

create table mock_results (
  student_id  int         not null,
  mock_name   varchar(80) not null,       -- for example 'Bluebook PT4'
  taken_on    date        not null,
  rw_score    smallint    not null,
  math_score  smallint    not null,
  constraint pk_mock_results primary key (student_id, mock_name, taken_on),
  constraint fk_mock_student foreign key (student_id) references students (student_id),
  constraint ck_mock_rw   check (rw_score   between 200 and 800 and rw_score   % 10 = 0),
  constraint ck_mock_math check (math_score between 200 and 800 and math_score % 10 = 0)
);
