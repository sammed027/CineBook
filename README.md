# Team 09 — Movie Ticket Booking & Seat Allocation System

A BookMyShow-inspired college mini-project prototype built with Flask, MySQL and InnoDB.

## Features
- Customer registration and login with password hashing
- Movie catalogue and movie details
- Theatre, screen and showtime listing
- Interactive seat selection with available/booked status
- Multi-seat booking and booking history
- Cancellation with seat release while retaining booking history
- Admin dashboard to add movies and schedule shows
- InnoDB transaction and show-row locking to serialize booking attempts
- Unique current allocation key `(show_id, seat_id)` to prevent duplicate seat allocation

## Requirements
- Python 3.10+
- MySQL 8.0+
- MySQL Workbench or MySQL command line

## Setup (Windows CMD)
```cmd
cd movie_booking_bms
py -m venv venv
venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Database
1. Open MySQL Workbench.
2. Open your local MySQL connection.
3. Open `schema.sql` and execute the whole script.
4. The script creates database `movie_booking`, sample movies, one demo theatre, one screen, 40 seats and a sample future show.

## Configure database
Set these variables in the same CMD window (replace the password):
```cmd
set DB_HOST=localhost
set DB_PORT=3306
set DB_USER=root
set DB_PASSWORD=YOUR_MYSQL_PASSWORD
set DB_NAME=movie_booking
set SECRET_KEY=change-this-to-a-long-random-value
```

## Create the first admin account
Register a normal account through the website, then run this SQL in Workbench:
```sql
USE movie_booking;
UPDATE users SET role='admin' WHERE email='your-email@example.com';
```
Public registration intentionally cannot create admin accounts.

## Run
```cmd
python app.py
```
Open `http://127.0.0.1:5000`.

## Demo flow
1. Register a customer.
2. Log in.
3. Open Interstellar.
4. Choose the sample show.
5. Select one or more seats and confirm.
6. Open My Bookings to view or cancel.
7. For admin features, promote a registered account using the SQL above, log out and log in again.

## Important architecture mapping
- E1: users, movies, theatres, screens, seats and show master data
- E2: show-specific seat availability display
- E3: transaction-safe booking, cancellation and booking history
- E4: currently represented by show listings and can be extended with deterministic alternatives/recommendations

## Concurrency note
The booking endpoint starts an InnoDB transaction, locks the show row using `SELECT ... FOR UPDATE`, rechecks the requested seats, inserts booking history and current seat allocations, then commits. The primary key `(show_id, seat_id)` is an additional database-level safeguard. Cancellation deletes only the current allocation rows and preserves historical `booking_seats`.

This is a college-project prototype, not a production ticketing/payment platform. It uses simulated payment confirmation. Add CSRF protection, rate limiting, stronger secret management, production deployment settings and payment-provider integration before any public deployment.
