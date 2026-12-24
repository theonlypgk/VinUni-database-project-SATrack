-- SATrack
-- 04_procedures.sql: multi-step operations. The app accounts call these and
-- have no direct write access to the tables behind them
use satrack;
delimiter //

-- '+84 912 345 678', '0912.345.678' and '912345678' all become '0912345678'
create function fn_normalize_phone(p_phone varchar(40)) returns varchar(15)
deterministic no sql
begin
  declare v varchar(40) default regexp_replace(p_phone, '[^0-9]', '');
  if v like '84%' and char_length(v) = 11 then
    set v = concat('0', substring(v, 3));
  elseif char_length(v) = 9 and v not like '0%' then
    set v = concat('0', v);
  end if;
  if v is null or v not regexp '^0[0-9]{9}$' then
    signal sqlstate '45000' set message_text = 'Phone number must have 10 digits, for example 0912345678';
  end if;
  return v;
end//

-- Does this tutor teach (or did teach) the student? p_section null = any subject.
-- In a one-to-one course for both subjects, the tutor's own subject also limits it
create function fn_teaches(p_tutor_id int, p_student_id int, p_section varchar(10)) returns boolean
not deterministic reads sql data
begin
  return exists (select 1 from enrollments e
                 join classes cl on cl.course_id = e.course_id and cl.start_date = e.start_date
                                and cl.section_no = e.section_no
                 join courses c  on c.course_id = e.course_id
                 join tutors t   on t.user_id = cl.tutor_id
                 where e.student_id = p_student_id and cl.tutor_id = p_tutor_id
                   and (p_section is null or (c.subject in (p_section, 'both')
                                              and t.subject in (p_section, 'both'))));
end//

-- Accounts ---------------------------------------------------------------
-- One row when the login is right and the account is active, else no row
create procedure sp_login(in p_username varchar(40), in p_password varchar(100))
begin
  select u.user_id, u.username, u.is_admin,
         t.user_id is not null as is_tutor,
         c.user_id is not null as is_consultant
  from users u
  left join tutors t      on t.user_id = u.user_id
  left join consultants c on c.user_id = u.user_id
  where u.username = p_username and u.is_active
    and u.password_hash = sha2(concat(u.salt, p_password), 256);
end//

-- p_subject null = not a tutor, p_max_open null = not a consultant
create procedure sp_create_user(
  in p_username varchar(40), in p_password varchar(100), in p_is_admin boolean,
  in p_subject varchar(10), in p_max_open tinyint, out p_user_id int)
begin
  declare v_salt char(32) default lower(hex(random_bytes(16)));
  declare exit handler for sqlexception begin rollback; resignal; end;
  if not p_is_admin and p_subject is null and p_max_open is null then
    signal sqlstate '45000' set message_text = 'A user needs at least one role';
  end if;
  if p_password is null or char_length(p_password) < 8 then
    signal sqlstate '45000' set message_text = 'The password needs at least 8 characters';
  end if;
  start transaction;
  insert into users (username, password_hash, salt, is_admin)
  values (trim(p_username), sha2(concat(v_salt, p_password), 256), v_salt, p_is_admin);
  set p_user_id = last_insert_id();
  if p_subject is not null then
    insert into tutors (user_id, subject) values (p_user_id, p_subject);
  end if;
  if p_max_open is not null then
    insert into consultants (user_id, max_open_inquiries) values (p_user_id, p_max_open);
  end if;
  commit;
end//

-- Deactivating needs open inquiries and unfinished classes given to a colleague,
-- and one active admin left
create procedure sp_set_user_active(in p_user_id int, in p_active boolean)
begin
  declare v_admin boolean;
  declare v_other_admins int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  start transaction;
  -- lock every admin row and this user, so two admins cannot deactivate each other
  select count(*) into v_other_admins from users
  where is_admin and is_active and user_id <> p_user_id for update;
  select is_admin into v_admin from users where user_id = p_user_id for update;
  if v_admin is null then
    signal sqlstate '45000' set message_text = 'User not found';
  end if;
  if not p_active then
    if exists (select 1 from inquiries
               where assigned_to = p_user_id and status in ('new', 'consulted') for share) then
      signal sqlstate '45000' set message_text = 'Reassign this consultant''s open inquiries first';
    end if;
    if exists (select 1 from classes where tutor_id = p_user_id and ended_on is null for share) then
      signal sqlstate '45000' set message_text = 'Give this tutor''s unfinished classes to a colleague first';
    end if;
    if v_admin and v_other_admins = 0 then
      signal sqlstate '45000' set message_text = 'The center needs at least one active admin';
    end if;
  end if;
  update users set is_active = p_active where user_id = p_user_id;
  commit;
end//

create procedure sp_set_password(in p_user_id int, in p_password varchar(100))
begin
  declare v_salt char(32) default lower(hex(random_bytes(16)));
  if p_password is null or char_length(p_password) < 8 then
    signal sqlstate '45000' set message_text = 'The password needs at least 8 characters';
  end if;
  update users set salt = v_salt, password_hash = sha2(concat(v_salt, p_password), 256)
  where user_id = p_user_id;
end//

-- Inquiries -------------------------------------------------------------------
-- Reuses the contact when the phone number is already known
create procedure sp_create_inquiry(
  in p_full_name varchar(100), in p_phone varchar(40), in p_email varchar(254),
  in p_channel_id tinyint, in p_inquired_on date, in p_key varchar(128),
  out p_inquiry_id int, out p_contact_id int)
begin
  declare v_phone varbinary(32);
  declare exit handler for sqlexception begin rollback; resignal; end;
  set v_phone = aes_encrypt(fn_normalize_phone(p_phone), p_key);
  set p_contact_id = null;
  start transaction;
  select contact_id into p_contact_id from contact_phones where phone_enc = v_phone;
  if p_contact_id is null then
    if nullif(trim(p_full_name), '') is null then
      signal sqlstate '45000' set message_text = 'A new contact needs a name';
    end if;
    insert into contacts (full_name, email_enc)
    values (trim(p_full_name), aes_encrypt(nullif(trim(p_email), ''), p_key));
    set p_contact_id = last_insert_id();
    insert into contact_phones (phone_enc, contact_id) values (v_phone, p_contact_id);
  end if;
  insert into inquiries (contact_id, channel_id, inquired_on)
  values (p_contact_id, p_channel_id, p_inquired_on);
  set p_inquiry_id = last_insert_id();
  commit;
end//

create procedure sp_add_phone(in p_contact_id int, in p_phone varchar(40), in p_key varchar(128))
begin
  declare exit handler for 1062
    signal sqlstate '45000' set message_text = 'This phone number already belongs to a contact';
  insert into contact_phones (phone_enc, contact_id)
  values (aes_encrypt(fn_normalize_phone(p_phone), p_key), p_contact_id);
end//

-- The first claim wins. The consultant row is locked before counting, so the cap holds
create procedure sp_claim_inquiry(in p_inquiry_id int, in p_user_id int)
begin
  declare v_cap, v_open int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  start transaction;
  select c.max_open_inquiries into v_cap
  from consultants c join users u on u.user_id = c.user_id
  where c.user_id = p_user_id and u.is_active for update;
  if v_cap is null then
    signal sqlstate '45000' set message_text = 'Only an active consultant can take an inquiry';
  end if;
  select count(*) into v_open from inquiries
  where assigned_to = p_user_id and status in ('new', 'consulted') for share;
  if v_open >= v_cap then
    signal sqlstate '45000' set message_text = 'This consultant already holds the maximum number of open inquiries';
  end if;
  update inquiries set assigned_to = p_user_id
  where inquiry_id = p_inquiry_id and assigned_to is null and status = 'new';
  if row_count() = 0 then
    signal sqlstate '45000' set message_text = 'This inquiry is no longer in the queue';
  end if;
  commit;
end//

-- Admin only: assigns a waiting inquiry or moves an open one
create procedure sp_assign_inquiry(in p_inquiry_id int, in p_user_id int)
begin
  declare v_cap, v_open int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  start transaction;
  select c.max_open_inquiries into v_cap
  from consultants c join users u on u.user_id = c.user_id
  where c.user_id = p_user_id and u.is_active for update;
  if v_cap is null then
    signal sqlstate '45000' set message_text = 'Only an active consultant can take an inquiry';
  end if;
  select count(*) into v_open from inquiries
  where assigned_to = p_user_id and status in ('new', 'consulted')
    and inquiry_id <> p_inquiry_id for share;
  if v_open >= v_cap then
    signal sqlstate '45000' set message_text = 'This consultant already holds the maximum number of open inquiries';
  end if;
  if not exists (select 1 from inquiries
                 where inquiry_id = p_inquiry_id and status in ('new', 'consulted') for update) then
    signal sqlstate '45000' set message_text = 'Only an open inquiry can be assigned';
  end if;
  update inquiries set assigned_to = p_user_id where inquiry_id = p_inquiry_id;
  commit;
end//

-- For the consultant in charge: consulted (the contact replied) or dropped
create procedure sp_set_inquiry_status(in p_inquiry_id int, in p_user_id int, in p_status varchar(10))
begin
  if p_status not in ('consulted', 'dropped') then
    signal sqlstate '45000' set message_text = 'Status must be consulted or dropped';
  end if;
  update inquiries set status = p_status
  where inquiry_id = p_inquiry_id and assigned_to = p_user_id;
  if row_count() = 0 then
    signal sqlstate '45000' set message_text = 'Only the consultant holding this inquiry can change it';
  end if;
end//

-- For the consultant in charge, 14 days after an inquiry with no reply. The inquiry
-- keeps its channel and date; a contact who never replied to any inquiry is deleted
create procedure sp_close_unanswered(in p_inquiry_id int, in p_user_id int)
begin
  declare v_contact, v_age int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  start transaction;
  select contact_id, datediff(curdate(), inquired_on) into v_contact, v_age from inquiries
  where inquiry_id = p_inquiry_id and assigned_to = p_user_id and status = 'new' for update;
  if v_contact is null then
    signal sqlstate '45000' set message_text = 'Only the consultant in charge can close a new inquiry';
  end if;
  if v_age < 14 then
    signal sqlstate '45000' set message_text = 'Wait 14 days for a reply before closing';
  end if;
  update inquiries set status = 'no_reply' where inquiry_id = p_inquiry_id;
  if not exists (select 1 from inquiries
                 where contact_id = v_contact and status <> 'no_reply' for share) then
    update inquiries set contact_id = null where contact_id = v_contact;
    delete from contacts where contact_id = v_contact;
  end if;
  commit;
end//

-- Admin only: deletes an inquiry entered by mistake, and its contact if no other
-- inquiry is open or was answered
create procedure sp_delete_inquiry(in p_inquiry_id int)
begin
  declare v_contact, v_found int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  start transaction;
  select inquiry_id, contact_id into v_found, v_contact from inquiries
  where inquiry_id = p_inquiry_id for update;
  if v_found is null then
    signal sqlstate '45000' set message_text = 'Inquiry not found';
  end if;
  if exists (select 1 from students where inquiry_id = p_inquiry_id) then
    signal sqlstate '45000' set message_text = 'This inquiry led to a student and cannot be deleted';
  end if;
  delete from inquiries where inquiry_id = p_inquiry_id;
  if v_contact is not null
     and not exists (select 1 from inquiries
                     where contact_id = v_contact and status <> 'no_reply' for share) then
    update inquiries set contact_id = null where contact_id = v_contact;
    delete from contacts where contact_id = v_contact;
  end if;
  commit;
end//

-- Enrollment --------------------------------------------------------------------
-- p_students is a JSON array, one object per new student:
-- {"full_name", "grad_year", "target_score", "hof_consent",
--  "classes": [{"course_id", "start_date", "section_no"}, ...]}
create procedure sp_enroll_inquiry(
  in p_inquiry_id int, in p_user_id int, in p_students json, in p_enrolled_on date)
begin
  declare v_i, v_j int default 0;
  declare v_n int default json_length(p_students);
  declare v_s, v_c json;
  declare v_student int;
  declare exit handler for sqlexception begin rollback; resignal; end;
  if coalesce(v_n, 0) = 0 then
    signal sqlstate '45000' set message_text = 'Add at least one student';
  end if;
  start transaction;
  if not exists (select 1 from inquiries
                 where inquiry_id = p_inquiry_id and assigned_to = p_user_id
                   and status = 'consulted' for update) then
    signal sqlstate '45000' set message_text = 'Only the consultant holding a consulted inquiry can enroll from it';
  end if;
  while v_i < v_n do
    set v_s = json_extract(p_students, concat('$[', v_i, ']'));
    if coalesce(json_length(v_s, '$.classes'), 0) = 0 then
      signal sqlstate '45000' set message_text = 'Choose at least one class for every student';
    end if;
    insert into students (inquiry_id, full_name, grad_year, target_score, hof_consent)
    values (p_inquiry_id,
            json_value(v_s, '$.full_name'    returning char(100)),
            json_value(v_s, '$.grad_year'    returning signed),
            json_value(v_s, '$.target_score' returning signed),
            coalesce(json_value(v_s, '$.hof_consent' returning signed), 0));
    set v_student = last_insert_id();
    set v_j = 0;
    while v_j < json_length(v_s, '$.classes') do
      set v_c = json_extract(v_s, concat('$.classes[', v_j, ']'));
      insert into enrollments (student_id, course_id, start_date, section_no, enrolled_on)
      values (v_student,
              json_value(v_c, '$.course_id'  returning signed),
              json_value(v_c, '$.start_date' returning date),
              json_value(v_c, '$.section_no' returning signed),
              p_enrolled_on);
      set v_j = v_j + 1;
    end while;
    set v_i = v_i + 1;
  end while;
  update inquiries set status = 'enrolled' where inquiry_id = p_inquiry_id;
  commit;
end//

-- A current student taking one more class, or an alumnus coming back.
-- No inquiry is created, and a trigger sets the student active
create procedure sp_enroll_existing(
  in p_student_id int, in p_course_id smallint, in p_start_date date,
  in p_section_no tinyint, in p_enrolled_on date)
begin
  declare exit handler for 1062
    signal sqlstate '45000' set message_text = 'The student is already in this class';
  insert into enrollments (student_id, course_id, start_date, section_no, enrolled_on)
  values (p_student_id, p_course_id, p_start_date, p_section_no, p_enrolled_on);
end//

-- Only before the start date (trigger)
create procedure sp_remove_student(
  in p_student_id int, in p_course_id smallint, in p_start_date date, in p_section_no tinyint)
begin
  delete from enrollments
  where student_id = p_student_id and course_id = p_course_id
    and start_date = p_start_date and section_no = p_section_no;
  if row_count() = 0 then
    signal sqlstate '45000' set message_text = 'The student is not in this class';
  end if;
end//

-- For the tutor of the class or an admin. Students with no unfinished class
-- become alumni (trigger)
create procedure sp_end_class(
  in p_user_id int, in p_course_id smallint, in p_start_date date,
  in p_section_no tinyint, in p_ended_on date)
begin
  if p_ended_on < p_start_date or p_ended_on > curdate() then
    signal sqlstate '45000' set message_text = 'A class ends between its start date and today';
  end if;
  if not exists (select 1 from users u
                 where u.user_id = p_user_id and u.is_active
                   and (u.is_admin or exists (select 1 from classes
                                              where course_id = p_course_id and start_date = p_start_date
                                                and section_no = p_section_no and tutor_id = p_user_id))) then
    signal sqlstate '45000' set message_text = 'Only the tutor of the class or an admin can end it';
  end if;
  update classes set ended_on = p_ended_on
  where course_id = p_course_id and start_date = p_start_date and section_no = p_section_no;
  if row_count() = 0 then
    signal sqlstate '45000' set message_text = 'Class not found';
  end if;
end//

-- Results. Every procedure checks that the tutor teaches the student -------------
create procedure sp_record_attempt(
  in p_tutor_id int, in p_student_id int, in p_test_id int, in p_taken_on date, in p_wrong_count tinyint)
begin
  declare v_section varchar(10);
  declare exit handler for 1062
    signal sqlstate '45000' set message_text = 'The first try at this set is already recorded';
  select q.section into v_section
  from tests t join question_types q on q.type_id = t.type_id where t.test_id = p_test_id;
  if v_section is null then
    signal sqlstate '45000' set message_text = 'Practice set not found';
  end if;
  if not fn_teaches(p_tutor_id, p_student_id, v_section) then
    signal sqlstate '45000' set message_text = 'You do not teach this student this subject';
  end if;
  insert into attempts (student_id, test_id, taken_on, wrong_count)
  values (p_student_id, p_test_id, p_taken_on, p_wrong_count);
end//

-- Corrects a typing mistake. p_wrong_count null = delete the attempt
create procedure sp_correct_attempt(
  in p_tutor_id int, in p_student_id int, in p_test_id int, in p_wrong_count tinyint)
begin
  if not exists (select 1 from tests t join question_types q on q.type_id = t.type_id
                 where t.test_id = p_test_id and fn_teaches(p_tutor_id, p_student_id, q.section)) then
    signal sqlstate '45000' set message_text = 'You do not teach this student this subject';
  end if;
  if p_wrong_count is null then
    delete from attempts where student_id = p_student_id and test_id = p_test_id;
  else
    update attempts set wrong_count = p_wrong_count
    where student_id = p_student_id and test_id = p_test_id;
  end if;
end//

-- p_mock_name null = official result
create procedure sp_record_result(
  in p_tutor_id int, in p_student_id int, in p_mock_name varchar(80), in p_taken_on date,
  in p_rw_score smallint, in p_math_score smallint)
begin
  if not fn_teaches(p_tutor_id, p_student_id, null) then
    signal sqlstate '45000' set message_text = 'You do not teach this student';
  end if;
  if p_mock_name is null then
    insert into official_results (student_id, taken_on, rw_score, math_score)
    values (p_student_id, p_taken_on, p_rw_score, p_math_score);
  else
    insert into mock_results (student_id, mock_name, taken_on, rw_score, math_score)
    values (p_student_id, p_mock_name, p_taken_on, p_rw_score, p_math_score);
  end if;
end//

create procedure sp_delete_result(
  in p_tutor_id int, in p_student_id int, in p_mock_name varchar(80), in p_taken_on date)
begin
  if not fn_teaches(p_tutor_id, p_student_id, null) then
    signal sqlstate '45000' set message_text = 'You do not teach this student';
  end if;
  if p_mock_name is null then
    delete from official_results where student_id = p_student_id and taken_on = p_taken_on;
  else
    delete from mock_results
    where student_id = p_student_id and mock_name = p_mock_name and taken_on = p_taken_on;
  end if;
end//

delimiter ;
