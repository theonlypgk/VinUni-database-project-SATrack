-- SATrack
-- 07_sample_queries.sql: queries for the demo and the report. Run them after
-- loading the sample data. They only read data
use satrack;

-- 1. Which channels bring students who enroll?
select channel_name, inquiries, no_reply, enrolled, pct_of_all, pct_of_replied
from v_channel_conversion
order by pct_of_all desc;

-- 2. Inquiries per month in 2026 and the change from the month before, one channel
select period_start, inquiries, enrolled, change_from_prev
from v_inquiry_stats
where grain = 'month' and channel_name = 'Referral' and period_start >= '2026-01-01'
order by period_start;

-- 3. How much revenue does each channel bring, and from which course?
select coalesce(channel_name, 'all channels') as channel, coalesce(course_name, 'all courses') as course,
       sum(enrollments) as enrollments, sum(revenue) as revenue
from v_channel_course_sales
group by channel_name, course_name with rollup;

-- 4. New students per month with a running total, last 12 months in the data
select month_start, new_students, running_total
from v_new_students_monthly
order by month_start desc
limit 12;

-- 5. Three weakest question types of current students
select w.student_id, s.full_name, w.type_name, w.error_rate
from v_type_weakness w
join students s on s.student_id = w.student_id
where w.weakness_rank <= 3 and s.status = 'active'
order by w.student_id, w.weakness_rank
limit 15;

-- 6. Does one student improve? Error rate of each drill and its change
select type_name, taken_on, error_rate, change_from_prev
from v_type_progress
where student_id = 1
order by type_name, taken_on
limit 15;

-- 7. Average gain from the first mock to the best official score
select round(avg(o.best - m.first_total)) as avg_gain, count(*) as students
from (
  select student_id, rw_score + math_score as first_total,
         row_number() over (partition by student_id order by taken_on) as n
  from mock_results
) m
join (
  select student_id, max(rw_score) + max(math_score) as best
  from official_results group by student_id
) o on o.student_id = m.student_id
where m.n = 1;

-- 8. Public Hall of Fame
select full_name, superscore, latest_month
from v_hall_of_fame
order by latest_month desc, superscore desc
limit 10;
