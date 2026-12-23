# Mess Management System

A digital mess management system that streamlines meal booking, menu planning, inventory tracking, payments, announcements, and feedback across student, staff, and admin roles.

## Project Overview

The Mess Management System replaces manual mess operations with a modern web application.

- Students can view menus and payments, manage their own future meal bookings, edit or remove pending feedback, and update their profiles.
- Staff can verify meals, monitor meal counts, and create, view, edit, and delete inventory items or adjust stock.
- Admins can create, view, edit, activate/deactivate, and delete student and staff accounts, create menus, manage inventory, view reports, and oversee system operations.

## Key Features

- Multi-role access: student, staff, and admin dashboards
- Role-based CRUD panels with ownership checks for student records
- Meal booking and verification
- Weekly menu management
- Payment tracking and reporting
- Inventory management with low-stock alerts
- Feedback and announcement system
- Daily and monthly reports
- Email notification support
- Secure login and role-based access control

## Technology Stack

- Backend: Flask (Python)
- Database: SQLAlchemy with SQLite for local development or PostgreSQL for deployment
- Frontend: HTML5, CSS3, Bootstrap 5, JavaScript
- ORM: SQLAlchemy

## Setup Instructions

1. Clone the repository.
2. Create and activate the virtual environment:
   ```powershell
   .\venv\Scripts\activate.bat
   ```
3. Install dependencies:
   ```powershell
   pip install -r requirements.txt
   ```
4. To use PostgreSQL, create a database with your provider, then set its connection URL in `.env`:
   ```text
   DATABASE_URL=postgresql://USER:PASSWORD@HOST:5432/DATABASE_NAME
   ```
   Replace the placeholders with the values from your PostgreSQL provider and URL-encode special characters in the password. Keep `.env` private. Render-provided `postgres://` and `postgresql://` URLs are supported. If `DATABASE_URL` is unset, the app uses its local SQLite database.
5. Run the application:
   ```powershell
   python run.py
   ```
6. Open the app in a browser:
   ```text
   http://127.0.0.1:5000
   ```

## Gmail Email Verification

Student registration requires entering a six-digit code sent to the supplied email address. Codes expire after 10 minutes, and five incorrect attempts require requesting a new code. Configure Gmail SMTP in the private `.env` file before running the app:

```text
MAIL_SERVER=smtp.gmail.com
MAIL_PORT=587
MAIL_USE_TLS=true
MAIL_USERNAME=your-address@gmail.com
MAIL_PASSWORD=your-16-character-google-app-password
MAIL_DEFAULT_SENDER=your-address@gmail.com
SECRET_KEY=replace-with-a-long-random-secret
```

For Gmail, enable 2-Step Verification on the Google account and create an App Password. Use that 16-character App Password for `MAIL_PASSWORD`, not your regular Google password. Users can request a new code from the Verify Email page. Set the same environment variables in the deployment service when deploying.

The login page also provides password recovery by verified email. Reset links expire after 30 minutes and can only be used once.

## Render Deployment

The `.python-version` file pins the Render runtime to Python 3.12.8 for compatibility with the dependencies. Use `pip install -r requirements.txt` as the build command and `gunicorn run:app --bind 0.0.0.0:$PORT` as the start command.

Create a Render PostgreSQL database in the same region as the web service. Copy its internal connection URL into the web service's `DATABASE_URL` environment variable, then redeploy. The app creates missing tables on startup.

To create the first administrator on Render's free plan (which does not include Shell access), temporarily set `ADMIN_USERNAME`, `ADMIN_EMAIL`, `ADMIN_FULL_NAME`, and `ADMIN_PASSWORD` in the web service's Environment settings. Use a password with at least 12 characters. After the next successful deploy, remove all four `ADMIN_*` variables and redeploy; the account remains in PostgreSQL. Never put these credentials in source code or share them in logs. On plans with Shell access, you can instead run `flask --app run create-admin`. If the database was previously initialized with demo accounts, run `flask --app run disable-demo-accounts` to deactivate those accounts without deleting their associated data. New student accounts can register through the app.

## Notes

- The repository already ignores environment files such as `.env` and `.env.*`.
- Use `.env` for sensitive credentials and do not commit secret values to Git.
- The app creates missing tables on startup, but switching from SQLite to PostgreSQL does not copy existing records.

## Documentation

Additional documentation files include:
- `PROJECT_INTRODUCTION.md`
- `QUICK_START.md`
- `A2Z_DOCUMENTATION.md`
- `TIER1_FEATURES_DOCUMENTATION.md`
- `EMAIL_CONFIGURATION.md`
- `PROJECT_STATUS_REPORT.md`

## License

Use the project according to your institution or organization guidelines.