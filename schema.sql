CREATE DATABASE IF NOT EXISTS movie_booking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE movie_booking;

CREATE TABLE IF NOT EXISTS users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('user','admin') NOT NULL DEFAULT 'user',
  status ENUM('Active','Inactive') NOT NULL DEFAULT 'Active',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS movies (
  movie_id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(150) NOT NULL,
  genre VARCHAR(100),
  language VARCHAR(60),
  duration_minutes INT NOT NULL,
  certificate VARCHAR(15) NOT NULL DEFAULT 'UA',
  rating DECIMAL(3,1) NOT NULL DEFAULT 8.0,
  release_year INT DEFAULT 2024,
  release_date DATE NULL,
  director VARCHAR(120) DEFAULT '',
  cast_summary VARCHAR(255) DEFAULT '',
  description TEXT,
  poster_url VARCHAR(500),
  featured TINYINT(1) NOT NULL DEFAULT 0,
  status ENUM('Active','Coming Soon','Inactive') NOT NULL DEFAULT 'Active',
  INDEX idx_movies_status_feat_rating(status, featured, rating)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS theatres (
  theatre_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(150) NOT NULL,
  location VARCHAR(200) NOT NULL,
  amenities VARCHAR(200) DEFAULT 'Dolby Atmos · M-Ticket · F&B'
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS screens (
  screen_id INT AUTO_INCREMENT PRIMARY KEY,
  theatre_id INT NOT NULL,
  screen_name VARCHAR(80) NOT NULL,
  screen_type VARCHAR(40) NOT NULL DEFAULT 'Standard',
  FOREIGN KEY (theatre_id) REFERENCES theatres(theatre_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS seats (
  seat_id INT AUTO_INCREMENT PRIMARY KEY,
  screen_id INT NOT NULL,
  row_label VARCHAR(5) NOT NULL,
  seat_number INT NOT NULL,
  seat_type ENUM('regular','premium','recliner') NOT NULL DEFAULT 'regular',
  price DECIMAL(8,2) NOT NULL DEFAULT 180.00,
  UNIQUE KEY uq_screen_seat(screen_id,row_label,seat_number),
  FOREIGN KEY (screen_id) REFERENCES screens(screen_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS shows (
  show_id INT AUTO_INCREMENT PRIMARY KEY,
  movie_id INT NOT NULL,
  screen_id INT NOT NULL,
  start_time DATETIME NOT NULL,
  end_time DATETIME NOT NULL,
  language VARCHAR(60),
  format VARCHAR(20) DEFAULT '2D',
  base_price DECIMAL(8,2) NOT NULL DEFAULT 180.00,
  status ENUM('Scheduled','Cancelled','Completed') NOT NULL DEFAULT 'Scheduled',
  FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
  FOREIGN KEY (screen_id) REFERENCES screens(screen_id),
  INDEX idx_show_movie_time(movie_id,start_time),
  INDEX idx_shows_status_time(status,start_time),
  INDEX idx_shows_screen_status_time(screen_id,status,start_time)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
  booking_id INT AUTO_INCREMENT PRIMARY KEY,
  booking_reference VARCHAR(24) NOT NULL UNIQUE,
  user_id INT NOT NULL,
  show_id INT NOT NULL,
  total_amount DECIMAL(10,2) NOT NULL,
  status ENUM('Confirmed','Cancelled') NOT NULL DEFAULT 'Confirmed',
  ticket_amount DECIMAL(10,2) NULL,
  food_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  tax_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  booked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  cancelled_at DATETIME NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  INDEX idx_bookings_status_date(status,booked_at),
  INDEX idx_bookings_user_date(user_id,booked_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS booking_seats (
  booking_seat_id INT AUTO_INCREMENT PRIMARY KEY,
  booking_id INT NOT NULL,
  show_id INT NOT NULL,
  seat_id INT NOT NULL,
  price DECIMAL(8,2) NOT NULL,
  allocation_status ENUM('Held','Booked','Released') NOT NULL DEFAULT 'Booked',
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  FOREIGN KEY (seat_id) REFERENCES seats(seat_id),
  INDEX idx_booking_seat_history(booking_id),
  INDEX idx_bs_show_status(show_id,allocation_status),
  INDEX idx_bs_status_booking(allocation_status,booking_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS app_settings (
  setting_key VARCHAR(60) PRIMARY KEY,
  setting_value VARCHAR(255) NOT NULL,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP
) ENGINE=InnoDB;

INSERT IGNORE INTO app_settings (setting_key, setting_value) VALUES
  ('site_name', 'CineBook'),
  ('default_city', 'Hubballi'),
  ('convenience_fee_pct', '0'),
  ('food_tax_pct', '5'),
  ('cancel_cutoff_minutes', '30'),
  ('support_email', 'support@cinebook.in');

-- Current allocation table: one row per occupied seat for a particular show.
-- E3 deletes this row on cancellation while booking_seats preserves history.
CREATE TABLE IF NOT EXISTS seat_allocations (
  show_id INT NOT NULL,
  seat_id INT NOT NULL,
  booking_id INT NOT NULL,
  allocated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  PRIMARY KEY(show_id,seat_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  FOREIGN KEY (seat_id) REFERENCES seats(seat_id),
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS notifications (
  id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  title VARCHAR(140) NOT NULL,
  message VARCHAR(500) NOT NULL,
  notification_type ENUM('booking_confirmed','booking_cancelled','payment_success','payment_failed','booking_expired','account_update') NOT NULL DEFAULT 'account_update',
  related_booking_id INT NULL,
  event_key VARCHAR(120) NULL,
  is_read TINYINT(1) NOT NULL DEFAULT 0,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (related_booking_id) REFERENCES bookings(booking_id) ON DELETE SET NULL,
  UNIQUE KEY uq_notif_user_event (user_id, event_key),
  INDEX idx_notif_user_unread_date (user_id, is_read, created_at),
  INDEX idx_notif_user_date (user_id, created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS payments (
  payment_id INT AUTO_INCREMENT PRIMARY KEY,
  booking_id INT NULL,
  user_id INT NOT NULL,
  show_id INT NOT NULL,
  mode ENUM('simulated','razorpay_test','razorpay_live') NOT NULL DEFAULT 'simulated',
  razorpay_order_id VARCHAR(64) NOT NULL UNIQUE,
  razorpay_payment_id VARCHAR(64) NULL UNIQUE,
  amount_paise INT NOT NULL,
  currency VARCHAR(10) NOT NULL DEFAULT 'INR',
  status ENUM('Created','Pending','Successful','Failed','Cancelled') NOT NULL DEFAULT 'Created',
  verified_signature TINYINT(1) NOT NULL DEFAULT 0,
  failure_reason VARCHAR(255) NULL,
  food_payload_json TEXT NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE SET NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  INDEX idx_payments_user_status (user_id, status),
  INDEX idx_payments_booking (booking_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS food_items (
  food_item_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(120) NOT NULL,
  category ENUM('Popcorn','Cold Drinks','Vegetarian Snacks','Other Snacks','Combo Offers') NOT NULL,
  description VARCHAR(280) NOT NULL,
  image_url VARCHAR(500) NOT NULL,
  has_sizes TINYINT(1) NOT NULL DEFAULT 0,
  price_default DECIMAL(8,2) NOT NULL,
  price_small DECIMAL(8,2) NULL,
  price_medium DECIMAL(8,2) NULL,
  price_large DECIMAL(8,2) NULL,
  is_veg TINYINT(1) NOT NULL DEFAULT 1,
  is_active TINYINT(1) NOT NULL DEFAULT 1,
  display_order INT NOT NULL DEFAULT 10,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_food_name_cat (name, category),
  INDEX idx_food_active_cat (is_active, category, display_order)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS food_orders (
  food_order_id INT AUTO_INCREMENT PRIMARY KEY,
  food_order_reference VARCHAR(24) NOT NULL UNIQUE,
  booking_id INT NOT NULL UNIQUE,
  user_id INT NOT NULL,
  theatre_id INT NOT NULL,
  show_id INT NOT NULL,
  total_food_amount DECIMAL(10,2) NOT NULL,
  food_tax_amount DECIMAL(10,2) NOT NULL DEFAULT 0.00,
  status ENUM('Pending','Preparing','Ready for Pickup','Collected','Cancelled') NOT NULL DEFAULT 'Pending',
  prep_updated_at DATETIME NULL,
  collected_at DATETIME NULL,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (theatre_id) REFERENCES theatres(theatre_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  INDEX idx_food_orders_status_date (status, created_at),
  INDEX idx_food_orders_theatre_date (theatre_id, created_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS food_order_items (
  food_order_item_id INT AUTO_INCREMENT PRIMARY KEY,
  food_order_id INT NOT NULL,
  food_item_id INT NOT NULL,
  item_name VARCHAR(120) NOT NULL,
  selected_size ENUM('Regular','Small','Medium','Large') NOT NULL DEFAULT 'Regular',
  quantity INT NOT NULL,
  unit_price DECIMAL(8,2) NOT NULL,
  line_total DECIMAL(10,2) NOT NULL,
  FOREIGN KEY (food_order_id) REFERENCES food_orders(food_order_id) ON DELETE CASCADE,
  FOREIGN KEY (food_item_id) REFERENCES food_items(food_item_id),
  INDEX idx_foi_order (food_order_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS movie_reviews (
  review_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  movie_id INT NOT NULL,
  booking_id INT NOT NULL,
  rating TINYINT NOT NULL,
  headline VARCHAR(120) NOT NULL DEFAULT '',
  review_text VARCHAR(1000) NOT NULL DEFAULT '',
  is_verified_watch TINYINT(1) NOT NULL DEFAULT 1,
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
  UNIQUE KEY uq_review_user_movie (user_id, movie_id),
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  FOREIGN KEY (movie_id) REFERENCES movies(movie_id) ON DELETE CASCADE,
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id) ON DELETE CASCADE,
  INDEX idx_reviews_movie_date (movie_id, created_at),
  INDEX idx_reviews_user (user_id, updated_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS user_achievements (
  achievement_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  badge_code VARCHAR(50) NOT NULL,
  badge_title VARCHAR(100) NOT NULL,
  badge_description VARCHAR(240) NOT NULL,
  points INT NOT NULL DEFAULT 0,
  unlocked_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uq_user_badge (user_id, badge_code),
  FOREIGN KEY (user_id) REFERENCES users(user_id) ON DELETE CASCADE,
  INDEX idx_ua_user (user_id, unlocked_at)
) ENGINE=InnoDB;

-- Theatres & Screens
INSERT INTO theatres(name,location,amenities)
SELECT 'CineMax Central','Gokul Road, Hubballi','IMAX Laser · Dolby Atmos · M-Ticket'
WHERE NOT EXISTS (SELECT 1 FROM theatres WHERE name='CineMax Central');

INSERT INTO theatres(name,location,amenities)
SELECT 'PVR Nexus Mall','Vidyanagar, Hubballi','4DX · Recliner Lounge · Food Court'
WHERE NOT EXISTS (SELECT 1 FROM theatres WHERE name='PVR Nexus Mall');

INSERT INTO theatres(name,location,amenities)
SELECT 'INOX Urban Oasis','Keshwapur, Hubballi','Insignia VIP · Dolby 7.1 · M-Ticket'
WHERE NOT EXISTS (SELECT 1 FROM theatres WHERE name='INOX Urban Oasis');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Screen 1 (IMAX)','IMAX' FROM theatres t
WHERE t.name='CineMax Central'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Screen 1 (IMAX)');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Screen 2 (Dolby Atmos)','Dolby Atmos' FROM theatres t
WHERE t.name='CineMax Central'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Screen 2 (Dolby Atmos)');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Audi 1','Standard 3D' FROM theatres t
WHERE t.name='PVR Nexus Mall'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Audi 1');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Audi 2 (4DX)','4DX' FROM theatres t
WHERE t.name='PVR Nexus Mall'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Audi 2 (4DX)');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Screen 1','Standard 2D' FROM theatres t
WHERE t.name='INOX Urban Oasis'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Screen 1');

INSERT INTO screens(theatre_id,screen_name,screen_type)
SELECT t.theatre_id,'Insignia VIP','VIP Recliner' FROM theatres t
WHERE t.name='INOX Urban Oasis'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=t.theatre_id AND s.screen_name='Insignia VIP');

-- 56 seats per screen: Rows A-C Regular (180), D-F Premium (240), G Recliner (340)
INSERT INTO seats(screen_id,row_label,seat_number,seat_type,price)
SELECT sc.screen_id, r.row_label, n.seat_number,
       CASE
         WHEN r.row_label = 'G' THEN 'recliner'
         WHEN r.row_label IN ('D','E','F') THEN 'premium'
         ELSE 'regular'
       END,
       CASE
         WHEN r.row_label = 'G' THEN 340.00
         WHEN r.row_label IN ('D','E','F') THEN 240.00
         ELSE 180.00
       END
FROM screens sc
JOIN (SELECT 'A' row_label UNION ALL SELECT 'B' UNION ALL SELECT 'C' UNION ALL SELECT 'D' UNION ALL SELECT 'E' UNION ALL SELECT 'F' UNION ALL SELECT 'G') r
JOIN (SELECT 1 seat_number UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8) n
WHERE NOT EXISTS (
  SELECT 1 FROM seats s WHERE s.screen_id=sc.screen_id AND s.row_label=r.row_label AND s.seat_number=n.seat_number
);

-- Curated 14-movie catalogue
INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Interstellar','Sci-Fi / Adventure','English',169,'UA',8.7,2014,'Christopher Nolan','Matthew McConaughey, Anne Hathaway, Jessica Chastain',
       'When Earth becomes uninhabitable in the future, a former NASA pilot leads a daring mission through a wormhole to find a new home for humanity.',
       '/static/posters/interstellar.jpg',1,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Interstellar');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Dune: Part Two','Sci-Fi / Epic','English',166,'UA',8.6,2024,'Denis Villeneuve','Timothee Chalamet, Zendaya, Rebecca Ferguson',
       'Paul Atreides unites with Chani and the Fremen while seeking revenge against the conspirators who destroyed his family.',
       '/static/posters/dune-part-two.jpg',1,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Dune: Part Two');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Oppenheimer','Biography / Drama','English',180,'UA',8.4,2023,'Christopher Nolan','Cillian Murphy, Emily Blunt, Robert Downey Jr.',
       'The gripping story of theoretical physicist J. Robert Oppenheimer and his pivotal role in developing the atomic bomb.',
       '/static/posters/oppenheimer.jpg',1,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Oppenheimer');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'The Dark Knight','Action / Crime','English',152,'UA',9.0,2008,'Christopher Nolan','Christian Bale, Heath Ledger, Aaron Eckhart',
       'Batman faces his greatest psychological and physical test yet when the Joker wreaks havoc on Gotham City.',
       '/static/posters/the-dark-knight.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='The Dark Knight');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Inception','Sci-Fi / Thriller','English',148,'UA',8.8,2010,'Christopher Nolan','Leonardo DiCaprio, Joseph Gordon-Levitt, Elliot Page',
       'A skilled thief who steals corporate secrets through dream-sharing technology is tasked with planting an idea into the mind of a CEO.',
       '/static/posters/inception.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Inception');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Spider-Man: Across the Spider-Verse','Animation / Action','English',140,'U',8.6,2023,'Joaquim Dos Santos','Shameik Moore, Hailee Steinfeld, Oscar Isaac',
       'Miles Morales catapults across the Multiverse, encountering a team of Spider-People charged with protecting its very existence.',
       '/static/posters/spider-verse.jpg',1,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Spider-Man: Across the Spider-Verse');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'RRR','Action / Epic','Telugu',187,'UA',8.0,2022,'S. S. Rajamouli','N. T. Rama Rao Jr., Ram Charan, Alia Bhatt',
       'A fearless revolutionary and an officer in the British force forge an unforgettable friendship while fighting for freedom.',
       '/static/posters/rrr.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='RRR');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT '3 Idiots','Comedy / Drama','Hindi',170,'UA',8.4,2009,'Rajkumar Hirani','Aamir Khan, R. Madhavan, Sharman Joshi',
       'Two friends embark on a quest for a lost buddy, reminiscing about their college days and the free-spirited genius who changed their lives.',
       '/static/posters/3-idiots.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='3 Idiots');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Avengers: Endgame','Action / Sci-Fi','English',181,'UA',8.4,2019,'Anthony & Joe Russo','Robert Downey Jr., Chris Evans, Scarlett Johansson',
       'After Thanos wipes out half of all life, the surviving Avengers assemble one last time to restore order to the universe.',
       '/static/posters/avengers-endgame.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Avengers: Endgame');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'The Batman','Action / Mystery','English',176,'UA',7.8,2022,'Matt Reeves','Robert Pattinson, Zoe Kravitz, Paul Dano',
       'When a sadistic serial killer leaves behind a trail of cryptic clues, Batman ventures into Gotham''s underworld.',
       '/static/posters/the-batman.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='The Batman');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Top Gun: Maverick','Action / Drama','English',130,'UA',8.2,2022,'Joseph Kosinski','Tom Cruise, Miles Teller, Jennifer Connelly',
       'After thirty years of service, Pete "Maverick" Mitchell trains a detachment of Top Gun graduates for a specialized mission.',
       '/static/posters/top-gun-maverick.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Top Gun: Maverick');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Avatar: The Way of Water','Sci-Fi / Adventure','English',192,'UA',7.6,2022,'James Cameron','Sam Worthington, Zoe Saldana, Sigourney Weaver',
       'Jake Sully lives with his newfound family on Pandora until an ancient threat forces him to fight alongside the oceanic Metkayina clan.',
       '/static/posters/avatar-way-of-water.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Avatar: The Way of Water');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Parasite','Thriller / Drama','Korean',132,'A',8.5,2019,'Bong Joon-ho','Song Kang-ho, Lee Sun-kyun, Cho Yeo-jeong',
       'Greed and class discrimination threaten the newly formed symbiotic relationship between the wealthy Park family and the destitute Kim clan.',
       '/static/posters/parasite.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Parasite');

INSERT INTO movies(title,genre,language,duration_minutes,certificate,rating,release_year,director,cast_summary,description,poster_url,featured,status)
SELECT 'Spider-Man: No Way Home','Action / Adventure','English',148,'UA',8.2,2021,'Jon Watts','Tom Holland, Zendaya, Benedict Cumberbatch',
       'With Spider-Man''s identity revealed, Peter asks Doctor Strange for help—unleashing dangerous foes from alternate realities.',
       '/static/posters/spider-man-no-way-home.jpg',0,'Active'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Spider-Man: No Way Home');
