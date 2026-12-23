-- SATrack
-- 02_views_indexes.sql: secondary indexes and reporting views
use satrack;

-- Indexes. MySQL already indexes every primary, unique and foreign key.
-- An index that starts with a foreign-key column replaces the automatic one.

-- inquiry list filtered by status, sorted by date
create index idx_inq_status_date on inquiries (status, inquired_on);
-- a consultant's open inquiries, and the cap check when claiming
create index idx_inq_consultant_status on inquiries (assigned_to, status);
-- channel reports over a date range
create index idx_inq_channel_date on inquiries (channel_id, inquired_on, status);
-- name search: like 'Nguyen%'
create index idx_contacts_name on contacts (full_name);
create index idx_students_name on students (full_name);

-- FR4: students of each class against its capacity
create or replace view v_class_roster as
select cl.course_id, co.course_name, cl.start_date, cl.section_no, co.subject,
       cl.tutor_id, u.username as tutor, cl.fee, cl.max_size, cl.ended_on,
       count(e.student_id)               as enrolled,
       cl.max_size - count(e.student_id) as seats_left
from classes cl
join courses co on co.course_id = cl.course_id
join users u    on u.user_id    = cl.tutor_id
left join enrollments e
       on e.course_id = cl.course_id and e.start_date = cl.start_date
      and e.section_no = cl.section_no
group by cl.course_id, co.course_name, cl.start_date, cl.section_no, co.subject,
         cl.tutor_id, u.username, cl.fee, cl.max_size, cl.ended_on;

-- FR8: how many people each channel attracts, and how many of them enroll,
-- out of all inquiries and out of those that got a reply
create or replace view v_channel_conversion as
select channel_id, channel_name, channel_type, inquiries, no_reply, enrolled,
       round(100 * enrolled / nullif(inquiries, 0), 1)            as pct_of_all,
       round(100 * enrolled / nullif(replied, 0), 1)              as pct_of_replied
from (
  select ch.channel_id, ch.channel_name, ch.channel_type,
         count(i.inquiry_id)                               as inquiries,
         count(case when i.status = 'no_reply' then 1 end) as no_reply,
         count(case when i.status in ('consulted', 'enrolled', 'dropped') then 1 end) as replied,
         count(case when i.status = 'enrolled' then 1 end) as enrolled
  from channels ch
  left join inquiries i on i.channel_id = ch.channel_id
  group by ch.channel_id, ch.channel_name, ch.channel_type
) counts;

-- FR8: inquiries per channel by day, month and year, with the change from the
-- previous period in which that channel had an inquiry
create or replace view v_inquiry_stats as
with periods as (
  select 'day' as grain, channel_id, inquired_on as period_start, status from inquiries
  union all
  select 'month', channel_id, cast(date_format(inquired_on, '%Y-%m-01') as date), status from inquiries
  union all
  select 'year', channel_id, cast(date_format(inquired_on, '%Y-01-01') as date), status from inquiries
),
counts as (
  select grain, channel_id, period_start, count(*) as inquiries,
         cast(sum(status = 'enrolled') as signed) as enrolled
  from periods
  group by grain, channel_id, period_start
)
select c.grain, c.period_start, ch.channel_name, c.inquiries, c.enrolled,
       c.inquiries - lag(c.inquiries) over w as change_from_prev
from counts c
join channels ch on ch.channel_id = c.channel_id
window w as (partition by c.grain, c.channel_id order by c.period_start);

-- FR8: enrollments and revenue per course and channel. Revenue is the sum of the
-- class fees. It counts for the channel that first brought the student in
create or replace view v_channel_course_sales as
select ch.channel_name, co.course_name, co.subject,
       count(*) as enrollments, sum(cl.fee) as revenue
from enrollments e
join classes cl  on cl.course_id = e.course_id and cl.start_date = e.start_date
                and cl.section_no = e.section_no
join courses co  on co.course_id  = e.course_id
join students s  on s.student_id  = e.student_id
join inquiries i on i.inquiry_id  = s.inquiry_id
join channels ch on ch.channel_id = i.channel_id
group by ch.channel_name, co.course_name, co.subject;

-- FR8: new students per month (first enrollment) with a running total
create or replace view v_new_students_monthly as
select month_start, new_students,
       sum(new_students) over (order by month_start) as running_total
from (
  select month_start, count(*) as new_students
  from (
    select student_id,
           cast(date_format(min(enrolled_on), '%Y-%m-01') as date) as month_start
    from enrollments
    group by student_id
  ) first_enrollment
  group by month_start
) monthly;

-- FR5: error rate of each single-type drill and the change from the previous
-- drill of the same type. Group sets are timed practice and are left out
create or replace view v_type_progress as
select a.student_id, s.full_name, q.type_id, q.section, q.type_name,
       a.test_id, t.test_name, a.taken_on, a.wrong_count, t.num_questions,
       round(a.wrong_count / t.num_questions, 3) as error_rate,
       round(a.wrong_count / t.num_questions
             - lag(a.wrong_count / t.num_questions) over w, 3) as change_from_prev
from attempts a
join students s       on s.student_id = a.student_id
join tests t          on t.test_id    = a.test_id
join question_types q on q.type_id    = t.type_id
where q.category = 'single'
window w as (partition by a.student_id, q.type_id order by a.taken_on, a.test_id);

-- FR5: weakest question types of each student (1 = highest error rate)
create or replace view v_type_weakness as
select student_id, section, type_name, drills, wrong_total, question_total, error_rate,
       rank() over (partition by student_id order by error_rate desc) as weakness_rank
from (
  select a.student_id, q.section, q.type_name, count(*) as drills,
         sum(a.wrong_count) as wrong_total, sum(t.num_questions) as question_total,
         round(sum(a.wrong_count) / sum(t.num_questions), 3) as error_rate
  from attempts a
  join tests t          on t.test_id = a.test_id
  join question_types q on q.type_id = t.type_id
  where q.category = 'single'
  group by a.student_id, q.section, q.type_name
) per_type;

-- FR7: public Hall of Fame, names and superscores only. The page sorts by
-- latest_month desc, superscore desc
create or replace view v_hall_of_fame as
select s.full_name,
       max(r.rw_score) + max(r.math_score) as superscore,
       cast(date_format(max(r.taken_on), '%Y-%m-01') as date) as latest_month
from students s
join official_results r on r.student_id = s.student_id
where s.hof_visible = true
group by s.student_id, s.full_name;
