-- SATrack
-- 03_triggers.sql: rules that span rows or tables
use satrack;
delimiter //

-- Inquiries ------------------------------------------------------------
create trigger trg_inquiries_bi before insert on inquiries
for each row
begin
  if new.status <> 'new' then
    signal sqlstate '45000' set message_text = 'A new inquiry must start with status new';
  end if;
end//

-- new -> consulted -> enrolled or dropped, or new -> no_reply
create trigger trg_inquiries_bu before update on inquiries
for each row
begin
  if new.status <> old.status and not (
       (old.status = 'new'       and new.status in ('consulted', 'no_reply'))
    or (old.status = 'consulted' and new.status in ('enrolled', 'dropped'))) then
    signal sqlstate '45000' set message_text = 'This status change is not allowed';
  end if;
  if new.status = 'enrolled' and old.status <> 'enrolled'
     and not exists (select 1 from students where inquiry_id = new.inquiry_id) then
    signal sqlstate '45000' set message_text = 'An inquiry is enrolled only when a student is created from it';
  end if;
  if not (new.assigned_to <=> old.assigned_to) then
    if old.status in ('enrolled', 'dropped', 'no_reply') then
      signal sqlstate '45000' set message_text = 'A closed inquiry cannot be reassigned';
    end if;
    if new.assigned_to is not null
       and not exists (select 1 from users where user_id = new.assigned_to and is_active) then
      signal sqlstate '45000' set message_text = 'The consultant is not active';
    end if;
  end if;
end//

-- Students --------------------------------------------------------------
create trigger trg_students_bi before insert on students
for each row
begin
  if not exists (select 1 from inquiries
                 where inquiry_id = new.inquiry_id and status = 'consulted') then
    signal sqlstate '45000' set message_text = 'A student can only come from a consulted inquiry';
  end if;
end//

-- Withdrawing consent also takes the student off the Hall of Fame
create trigger trg_students_bu before update on students
for each row
begin
  if not new.hof_consent and new.hof_visible then
    if old.hof_visible then
      set new.hof_visible = false;
    else
      signal sqlstate '45000' set message_text = 'The family has not agreed to the Hall of Fame';
    end if;
  end if;
end//

-- Courses and classes ------------------------------------------------------
create trigger trg_courses_bu before update on courses
for each row
begin
  if new.subject <> old.subject and exists (select 1 from classes where course_id = old.course_id) then
    signal sqlstate '45000' set message_text = 'This course has classes, so its subject is locked';
  end if;
end//

-- A course for both subjects (SAT Private) is one-to-one, so its classes have one seat
create trigger trg_classes_bi before insert on classes
for each row
begin
  if new.max_size <> 1 and (select subject from courses where course_id = new.course_id) = 'both' then
    signal sqlstate '45000' set message_text = 'An SAT Private class has exactly one seat';
  end if;
  if not exists (select 1 from users where user_id = new.tutor_id and is_active) then
    signal sqlstate '45000' set message_text = 'The tutor is not active';
  end if;
  if not exists (select 1 from tutors t join courses c on c.course_id = new.course_id
                 where t.user_id = new.tutor_id
                   and (t.subject = c.subject or 'both' in (t.subject, c.subject))) then
    signal sqlstate '45000' set message_text = 'This tutor does not teach the subject of the course';
  end if;
end//

create trigger trg_classes_bu before update on classes
for each row
begin
  if old.ended_on is not null then
    signal sqlstate '45000' set message_text = 'This class has ended and cannot be changed';
  end if;
  if new.max_size <> 1 and (select subject from courses where course_id = new.course_id) = 'both' then
    signal sqlstate '45000' set message_text = 'An SAT Private class has exactly one seat';
  end if;
  if new.tutor_id <> old.tutor_id then
    if not exists (select 1 from users where user_id = new.tutor_id and is_active) then
      signal sqlstate '45000' set message_text = 'The tutor is not active';
    end if;
    if not exists (select 1 from tutors t join courses c on c.course_id = new.course_id
                   where t.user_id = new.tutor_id
                     and (t.subject = c.subject or 'both' in (t.subject, c.subject))) then
      signal sqlstate '45000' set message_text = 'This tutor does not teach the subject of the course';
    end if;
  end if;
  if new.fee <> old.fee
     and exists (select 1 from enrollments
                 where course_id = old.course_id and start_date = old.start_date
                   and section_no = old.section_no) then
    signal sqlstate '45000' set message_text = 'Students have enrolled, so the fee is locked';
  end if;
  if new.max_size < (select count(*) from enrollments
                     where course_id = old.course_id and start_date = old.start_date
                       and section_no = old.section_no) then
    signal sqlstate '45000' set message_text = 'max_size is below the number of enrolled students';
  end if;
end//

-- When a class ends, its students become alumni unless another class is unfinished
create trigger trg_classes_au after update on classes
for each row
begin
  if new.ended_on is not null and old.ended_on is null then
    update students s
    join enrollments e on e.student_id = s.student_id
    set s.status = 'alumni'
    where e.course_id = new.course_id and e.start_date = new.start_date
      and e.section_no = new.section_no
      and not exists (select 1 from enrollments e2
                      join classes c on c.course_id = e2.course_id and c.start_date = e2.start_date
                                    and c.section_no = e2.section_no
                      where e2.student_id = s.student_id and c.ended_on is null);
  end if;
end//

-- Enrollments -------------------------------------------------------------
-- The class row is locked first, then seats are counted with a locking read, so
-- two confirmations for the last seat are handled one after the other
create trigger trg_enrollments_bi before insert on enrollments
for each row
begin
  declare v_max, v_taken int;
  if new.enrolled_on >= new.start_date then
    signal sqlstate '45000' set message_text = 'This class has already started';
  end if;
  select max_size into v_max from classes
  where course_id = new.course_id and start_date = new.start_date
    and section_no = new.section_no for update;
  select count(*) into v_taken from enrollments
  where course_id = new.course_id and start_date = new.start_date
    and section_no = new.section_no for share;
  if v_taken >= v_max then
    signal sqlstate '45000' set message_text = 'The class is full';
  end if;
end//

create trigger trg_enrollments_ai after insert on enrollments
for each row
begin
  update students set status = 'active' where student_id = new.student_id;
end//

create trigger trg_enrollments_bu before update on enrollments
for each row
begin
  signal sqlstate '45000' set message_text = 'Enrollments are not edited; remove the student and enroll again';
end//

create trigger trg_enrollments_bd before delete on enrollments
for each row
begin
  if old.start_date <= curdate() then
    signal sqlstate '45000' set message_text = 'The class has started, so the student stays on its list';
  end if;
end//

-- A student whose remaining classes have all ended is alumni again
create trigger trg_enrollments_ad after delete on enrollments
for each row
begin
  if exists (select 1 from enrollments where student_id = old.student_id)
     and not exists (select 1 from enrollments e
                     join classes c on c.course_id = e.course_id and c.start_date = e.start_date
                                   and c.section_no = e.section_no
                     where e.student_id = old.student_id and c.ended_on is null) then
    update students set status = 'alumni' where student_id = old.student_id;
  end if;
end//

-- Practice ------------------------------------------------------------------
create trigger trg_attempts_bi before insert on attempts
for each row
begin
  if new.wrong_count > (select num_questions from tests where test_id = new.test_id) then
    signal sqlstate '45000' set message_text = 'wrong_count is above the number of questions';
  end if;
end//

create trigger trg_attempts_bu before update on attempts
for each row
begin
  if new.wrong_count > (select num_questions from tests where test_id = new.test_id) then
    signal sqlstate '45000' set message_text = 'wrong_count is above the number of questions';
  end if;
end//

create trigger trg_tests_bu before update on tests
for each row
begin
  if (new.num_questions <> old.num_questions or new.type_id <> old.type_id)
     and exists (select 1 from attempts where test_id = old.test_id) then
    signal sqlstate '45000' set message_text = 'This set has attempts, so its type and size are locked';
  end if;
end//

-- Staff roles and phone numbers -----------------------------------------------
create trigger trg_users_bu before update on users
for each row
begin
  if old.is_admin and not new.is_admin then
    signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
  end if;
end//

create trigger trg_tutors_bu before update on tutors
for each row
begin
  if new.subject not in (old.subject, 'both')
     and exists (select 1 from classes cl join courses c on c.course_id = cl.course_id
                 where cl.tutor_id = old.user_id and cl.ended_on is null
                   and c.subject not in (new.subject, 'both')) then
    signal sqlstate '45000' set message_text = 'This tutor has an unfinished class in the other subject';
  end if;
end//

create trigger trg_tutors_bd before delete on tutors
for each row
begin
  signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
end//

create trigger trg_consultants_bd before delete on consultants
for each row
begin
  signal sqlstate '45000' set message_text = 'Roles are not removed; deactivate the account instead';
end//

create trigger trg_contact_phones_bd before delete on contact_phones
for each row
begin
  if (select count(*) from contact_phones where contact_id = old.contact_id) <= 1 then
    signal sqlstate '45000' set message_text = 'A contact must keep at least one phone number';
  end if;
end//

delimiter ;
