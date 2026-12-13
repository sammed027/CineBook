# CineBook — Movie Ticket Booking System

A full-stack movie ticket booking and seat allocation web application built as a college mini-project. CineBook lets customers explore movies, choose showtimes, select seats, and manage bookings, while administrators manage movie and show information.

<p align="center">
  <strong>Flask · MySQL · HTML · CSS · JavaScript</strong>
</p>

## Project overview

CineBook demonstrates the core workflow of an online cinema booking platform, including user authentication, movie and show listings, seat selection, booking history, cancellation, and administrative management.

## Features

### Customer
- Register, log in, and log out.
- Browse the movie catalogue and view movie details.
- View theatres, screens, and available showtimes.
- Select one or more seats for a show.
- View booking history.
- Cancel a booking; released seats become available again.

### Administrator
- Access an admin dashboard.
- Add movies and schedule shows.

### Booking integrity
- Uses MySQL InnoDB transactions for booking operations.
- Locks the show row with `SELECT ... FOR UPDATE` while processing a booking.
- Rechecks seat availability before allocation.
- Uses a unique current-allocation key `(show_id, seat_id)` as an additional safeguard against duplicate seat allocation.
- Keeps booking history when current seat allocations are released during cancellation.

## Technology stack

| Layer | Technology |
|---|---|
| Backend | Python, Flask |
| Database | MySQL 8.0, InnoDB |
| Frontend | HTML, CSS, JavaScript |
| Templates | Jinja |
| Database setup | SQL schema |

## Repository structure

```text
CineBook/
├── app.py
├── schema.sql
├── requirements.txt
├── .env.example
├── .gitignore
├── README.md
├── static/
│   ├── css/
│   │   └── style.css
│   └── js/
│       └── app.js
└── templates/
    ├── admin.html
    ├── auth.html
    ├── base.html
    ├── bookings.html
    ├── index.html
    ├── movie.html
    └── seats.html
```

## Prerequisites

- Python 3.10 or newer
- MySQL 8.0 or newer
- Git

## Setup and run

The commands below use macOS/Linux shell syntax. On Windows, activate the virtual environment with `venv\\Scripts\\activate`.

### 1. Clone the repository

```bash
git clone https://github.com/sammed027/CineBook.git
cd CineBook
```

### 2. Create and activate a virtual environment

```bash
python3 -m venv venv
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Create the database

1. Start your local MySQL server.
2. Open MySQL Workbench or the MySQL command-line client.
3. Execute the SQL script in `schema.sql`.

The schema creates the `movie_booking` database and the project's initial sample data.

### 5. Configure environment variables

Copy the example file:

```bash
cp .env.example .env
```

Edit `.env` and set values for your local MySQL account and a private Flask secret key:

```env
DB_HOST=localhost
DB_PORT=3306
DB_USER=root
DB_PASSWORD=your_mysql_password
DB_NAME=movie_booking
SECRET_KEY=replace-with-a-long-random-secret
```

Do not commit your real `.env` file or share production credentials.

### 6. Run the application

```bash
python app.py
```

Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Create an administrator account

Register through the application first. Then, using a trusted local MySQL session, promote that account:

```sql
USE movie_booking;
UPDATE users
SET role = 'admin'
WHERE email = 'your-email@example.com';
```

Replace the email with the account you registered. Public registration is not intended to create administrator accounts.

## Demo workflow

1. Register a customer account and log in.
2. Browse the movie catalogue.
3. Open a movie and select a showtime.
4. Choose available seats and confirm the booking.
5. Open the bookings page to review or cancel a booking.
6. To explore admin features, promote a test account using the SQL above and sign in again.

## Concurrency and seat allocation

The booking flow is designed to protect seat allocation from conflicting booking attempts. It starts an InnoDB transaction, locks the relevant show row using `SELECT ... FOR UPDATE`, checks the requested seats again, writes the booking and current seat allocations, and commits the transaction. The unique key on `(show_id, seat_id)` provides a database-level safeguard against duplicate current allocations.

When a booking is cancelled, its current allocation rows are removed so those seats can become available again, while the booking history is retained.

## Project scope and limitations

- This is an academic project prototype, not a production-ready ticketing service.
- Payment confirmation is simulated; no live payment gateway is integrated.
- Before public production use, add and verify appropriate CSRF protection, rate limiting, production secret management, secure deployment configuration, monitoring, and payment-provider integration.

## Contributing

This repository is maintained as a college mini-project. Suggestions and bug reports are welcome through GitHub Issues.

## Author

**Sammed Patil**

GitHub: [@sammed027](https://github.com/sammed027)

---

If you find this project useful for learning, consider giving the repository a star.
