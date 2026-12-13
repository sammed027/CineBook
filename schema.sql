CREATE DATABASE IF NOT EXISTS movie_booking CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
USE movie_booking;

CREATE TABLE IF NOT EXISTS users (
  user_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(100) NOT NULL,
  email VARCHAR(150) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  role ENUM('user','admin') NOT NULL DEFAULT 'user',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS movies (
  movie_id INT AUTO_INCREMENT PRIMARY KEY,
  title VARCHAR(150) NOT NULL,
  genre VARCHAR(100),
  language VARCHAR(60),
  duration_minutes INT NOT NULL,
  description TEXT,
  poster_url VARCHAR(500),
  status ENUM('active','inactive') NOT NULL DEFAULT 'active'
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS theatres (
  theatre_id INT AUTO_INCREMENT PRIMARY KEY,
  name VARCHAR(150) NOT NULL,
  location VARCHAR(200) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS screens (
  screen_id INT AUTO_INCREMENT PRIMARY KEY,
  theatre_id INT NOT NULL,
  screen_name VARCHAR(80) NOT NULL,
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
  status ENUM('active','cancelled','completed') NOT NULL DEFAULT 'active',
  FOREIGN KEY (movie_id) REFERENCES movies(movie_id),
  FOREIGN KEY (screen_id) REFERENCES screens(screen_id),
  INDEX idx_show_movie_time(movie_id,start_time)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS bookings (
  booking_id INT AUTO_INCREMENT PRIMARY KEY,
  user_id INT NOT NULL,
  show_id INT NOT NULL,
  total_amount DECIMAL(10,2) NOT NULL,
  status ENUM('confirmed','cancelled') NOT NULL DEFAULT 'confirmed',
  created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
  cancelled_at DATETIME NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS booking_seats (
  booking_seat_id INT AUTO_INCREMENT PRIMARY KEY,
  booking_id INT NOT NULL,
  show_id INT NOT NULL,
  seat_id INT NOT NULL,
  price DECIMAL(8,2) NOT NULL,
  FOREIGN KEY (booking_id) REFERENCES bookings(booking_id),
  FOREIGN KEY (show_id) REFERENCES shows(show_id),
  FOREIGN KEY (seat_id) REFERENCES seats(seat_id),
  INDEX idx_booking_seat_history(booking_id)
) ENGINE=InnoDB;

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

-- Demo theatre and sample seat layout
INSERT INTO theatres(name,location)
SELECT 'CineMax Central','Hubballi'
WHERE NOT EXISTS (SELECT 1 FROM theatres WHERE name='CineMax Central');

INSERT INTO screens(theatre_id,screen_name)
SELECT theatre_id,'Screen 1' FROM theatres
WHERE name='CineMax Central'
AND NOT EXISTS (SELECT 1 FROM screens s WHERE s.theatre_id=theatres.theatre_id AND s.screen_name='Screen 1');

INSERT INTO seats(screen_id,row_label,seat_number,seat_type,price)
SELECT sc.screen_id, r.row_label, n.seat_number,
       CASE WHEN r.row_label IN ('A','B') THEN 'premium' ELSE 'regular' END,
       CASE WHEN r.row_label IN ('A','B') THEN 220.00 ELSE 180.00 END
FROM screens sc
JOIN (SELECT 'A' row_label UNION ALL SELECT 'B' UNION ALL SELECT 'C' UNION ALL SELECT 'D' UNION ALL SELECT 'E') r
JOIN (SELECT 1 seat_number UNION ALL SELECT 2 UNION ALL SELECT 3 UNION ALL SELECT 4 UNION ALL SELECT 5 UNION ALL SELECT 6 UNION ALL SELECT 7 UNION ALL SELECT 8) n
WHERE sc.screen_name='Screen 1'
AND NOT EXISTS (
 SELECT 1 FROM seats s WHERE s.screen_id=sc.screen_id AND s.row_label=r.row_label AND s.seat_number=n.seat_number
);

INSERT INTO movies(title,genre,language,duration_minutes,description,poster_url)
SELECT 'Interstellar','Sci-Fi / Adventure','English',169,'A journey beyond the stars. Demo movie for the booking project.','https://image.tmdb.org/t/p/w500/gEU2QniE6E77NI6lCU6MxlNBvIx.jpg'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Interstellar');

INSERT INTO movies(title,genre,language,duration_minutes,description,poster_url)
SELECT 'The Dark Knight','Action / Crime','English',152,'A city, a hero and a test of justice. Demo movie for the booking project.','https://image.tmdb.org/t/p/w500/qJ2tW6WMUDux911r6m7haRef0WH.jpg'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='The Dark Knight');

INSERT INTO movies(title,genre,language,duration_minutes,description,poster_url)
SELECT 'Inception','Sci-Fi / Thriller','English',148,'A mind-bending thriller. Demo movie for the booking project.','https://image.tmdb.org/t/p/w500/oYuLEt3zVCKq57qu2F8dT7NIa6f.jpg'
WHERE NOT EXISTS (SELECT 1 FROM movies WHERE title='Inception');

-- One sample show in the future. Run schema.sql once; add further shows in Admin.
INSERT INTO shows(movie_id,screen_id,start_time,end_time,language,format)
SELECT m.movie_id,sc.screen_id,DATE_ADD(NOW(), INTERVAL 1 DAY),
       DATE_ADD(NOW(), INTERVAL 1 DAY) + INTERVAL m.duration_minutes+20 MINUTE,
       m.language,'2D'
FROM movies m CROSS JOIN screens sc
WHERE m.title='Interstellar' AND sc.screen_name='Screen 1'
AND NOT EXISTS (SELECT 1 FROM shows sh WHERE sh.movie_id=m.movie_id AND sh.screen_id=sc.screen_id);

SHOW DATABASES;

USE movie_booking;

SHOW TABLES;
