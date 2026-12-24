-- SATrack
-- 06_seed_reference.sql: channels, courses and SAT question types
use satrack;

insert into channels (channel_name, channel_type) values
  ('Facebook Ads', 'paid'),
  ('TikTok Ads', 'paid'),
  ('Fanpage post', 'organic'),
  ('Tutor''s personal post', 'organic'),
  ('Referral', 'referral');

insert into courses (course_name, subject, level) values
  ('SAT Foundation', 'verbal', 'foundation'),
  ('SAT 1400+', 'verbal', 'advanced'),
  ('SAT Math', 'math', 'all levels'),
  ('SAT Private', 'both', 'all levels');

insert into question_types (section, type_name, category) values
  ('verbal', 'Words in Context', 'single'),
  ('verbal', 'Text Structure and Purpose', 'single'),
  ('verbal', 'Cross-Text Connections', 'single'),
  ('verbal', 'Central Ideas and Details', 'single'),
  ('verbal', 'Command of Evidence', 'single'),
  ('verbal', 'Inferences', 'single'),
  ('verbal', 'Boundaries', 'single'),
  ('verbal', 'Form, Structure, and Sense', 'single'),
  ('verbal', 'Rhetorical Synthesis', 'single'),
  ('verbal', 'Transitions', 'single'),
  ('verbal', 'Reading 5-9', 'group'),
  ('verbal', 'COE + INFER', 'group'),
  ('verbal', 'Writing', 'group'),
  ('math', 'Linear equations in one variable', 'single'),
  ('math', 'Linear functions', 'single'),
  ('math', 'Linear equations in two variables', 'single'),
  ('math', 'Systems of two linear equations', 'single'),
  ('math', 'Linear inequalities', 'single'),
  ('math', 'Equivalent expressions', 'single'),
  ('math', 'Nonlinear equations and systems', 'single'),
  ('math', 'Nonlinear functions', 'single'),
  ('math', 'Ratios, rates and units', 'single'),
  ('math', 'Percentages', 'single'),
  ('math', 'One-variable data', 'single'),
  ('math', 'Two-variable data', 'single'),
  ('math', 'Probability', 'single'),
  ('math', 'Sample statistics and margin of error', 'single'),
  ('math', 'Evaluating statistical claims', 'single'),
  ('math', 'Area and volume', 'single'),
  ('math', 'Lines, angles, and triangles', 'single'),
  ('math', 'Right triangles and trigonometry', 'single'),
  ('math', 'Circles', 'single');
