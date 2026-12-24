-- SATrack
-- 05_security.sql: one MySQL role per app role, with only the rights it needs.
-- scripts/setup_db.py creates the five login accounts and their passwords
use satrack;

-- Staff list without password hashes or salts
create or replace view v_staff as
select u.user_id, u.username, u.is_active, u.is_admin,
       t.user_id is not null as is_tutor, t.subject,
       c.user_id is not null as is_consultant, c.max_open_inquiries
from users u
left join tutors t      on t.user_id = u.user_id
left join consultants c on c.user_id = u.user_id;

drop role if exists satrack_auth, satrack_public, satrack_consultant, satrack_tutor, satrack_admin;
create role satrack_auth, satrack_public, satrack_consultant, satrack_tutor, satrack_admin;

-- Login: checks a password, never reads the hash
grant execute on procedure satrack.sp_login to satrack_auth;
grant select on satrack.v_staff to satrack_auth;

-- Public page
grant select on satrack.v_hall_of_fame to satrack_public;

-- Consultant
grant select on satrack.channels       to satrack_consultant;
grant select on satrack.courses        to satrack_consultant;
grant select on satrack.classes        to satrack_consultant;
grant select on satrack.enrollments    to satrack_consultant;
grant select on satrack.inquiries      to satrack_consultant;
grant select on satrack.v_staff        to satrack_consultant;
grant select on satrack.v_class_roster to satrack_consultant;
grant select, update (full_name, email_enc) on satrack.contacts to satrack_consultant;
grant select, delete on satrack.contact_phones to satrack_consultant;
grant select, update (full_name, grad_year, target_score, hof_consent)
  on satrack.students to satrack_consultant;
grant update (channel_id) on satrack.inquiries to satrack_consultant;
grant execute on function  satrack.fn_normalize_phone    to satrack_consultant;
grant execute on procedure satrack.sp_create_inquiry     to satrack_consultant;
grant execute on procedure satrack.sp_add_phone          to satrack_consultant;
grant execute on procedure satrack.sp_claim_inquiry      to satrack_consultant;
grant execute on procedure satrack.sp_set_inquiry_status to satrack_consultant;
grant execute on procedure satrack.sp_close_unanswered   to satrack_consultant;
grant execute on procedure satrack.sp_enroll_inquiry     to satrack_consultant;
grant execute on procedure satrack.sp_enroll_existing    to satrack_consultant;
grant execute on procedure satrack.sp_remove_student     to satrack_consultant;

-- Tutor
grant select on satrack.students        to satrack_tutor;
grant select on satrack.courses         to satrack_tutor;
grant select on satrack.tutors          to satrack_tutor;
grant select on satrack.classes         to satrack_tutor;
grant select on satrack.enrollments     to satrack_tutor;
grant select on satrack.question_types  to satrack_tutor;
grant select on satrack.v_class_roster  to satrack_tutor;
grant select on satrack.v_type_progress to satrack_tutor;
grant select on satrack.v_type_weakness to satrack_tutor;
grant select, insert, delete, update (type_id, test_name, num_questions)
  on satrack.tests to satrack_tutor;
grant select on satrack.attempts         to satrack_tutor;
grant select on satrack.official_results to satrack_tutor;
grant select on satrack.mock_results     to satrack_tutor;
grant execute on procedure satrack.sp_record_attempt  to satrack_tutor;
grant execute on procedure satrack.sp_correct_attempt to satrack_tutor;
grant execute on procedure satrack.sp_record_result   to satrack_tutor;
grant execute on procedure satrack.sp_delete_result   to satrack_tutor;
grant execute on procedure satrack.sp_end_class       to satrack_tutor;

-- Admin: no access to phone numbers, emails or password hashes
grant select, insert, update, delete on satrack.channels       to satrack_admin;
grant select, insert, update, delete on satrack.courses        to satrack_admin;
grant select, insert, update, delete on satrack.classes        to satrack_admin;
grant select, insert, update, delete on satrack.question_types to satrack_admin;
grant select on satrack.enrollments to satrack_admin;
grant select, update (hof_visible) on satrack.students to satrack_admin;
grant select on satrack.official_results to satrack_admin;
grant select on satrack.inquiries   to satrack_admin;
grant select on satrack.tests       to satrack_admin;
grant select (contact_id, full_name) on satrack.contacts to satrack_admin;
grant select, insert, update (subject) on satrack.tutors to satrack_admin;
grant select, insert, update (max_open_inquiries) on satrack.consultants to satrack_admin;
grant select on satrack.v_staff                to satrack_admin;
grant select on satrack.v_class_roster         to satrack_admin;
grant select on satrack.v_channel_conversion   to satrack_admin;
grant select on satrack.v_inquiry_stats        to satrack_admin;
grant select on satrack.v_channel_course_sales to satrack_admin;
grant select on satrack.v_new_students_monthly to satrack_admin;
grant execute on procedure satrack.sp_create_user     to satrack_admin;
grant execute on procedure satrack.sp_set_user_active to satrack_admin;
grant execute on procedure satrack.sp_set_password    to satrack_admin;
grant execute on procedure satrack.sp_assign_inquiry  to satrack_admin;
grant execute on procedure satrack.sp_delete_inquiry  to satrack_admin;
grant execute on procedure satrack.sp_end_class       to satrack_admin;
