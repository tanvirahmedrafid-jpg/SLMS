# S-liBro — DIU Smart Library Management System

Production-ready Django + Django REST Framework + Google Gemini AI Smart Library Management System built around the S-liBro SLMS Portal frontend.

## Features Implemented
- **Custom User & Role-Based Access Control**: `STUDENT`, `LIBRARIAN`, and `ADMIN` roles with email-based login, student-only public registration, email verification, password reset, login throttling/lockout (5 failed attempts), and audit logging.
- **Catalog & Physical Copies**: `Category`, `Author`, `Publisher`, `Course`, `Book`, and `BookCopy` with availability tracking, search logging, and librarian restock/archive endpoints.
- **Circulation & Fines**: Atomic borrowing (max 5 active books, 3–30 day duration, default 14), renewals (+7 days, blocked if overdue or reserved), reservation queue with automatic promotion on return, and configurable overdue fines (default 10 BDT/day).
- **QR Issue Slips**: Backend-generated QR codes (`qrcode`) linked to access-controlled verification endpoints (`/api/circulation/qr/<token>/`).
- **Explainable Demand & Recommendations**: Deterministic demand score engine (`D = 0.40B + 0.25R + 0.20S + 0.15Q`) with normalized signals and student interest matching.
- **LibroAI (Google Gemini)**: Server-side `google-genai` integration grounded in live database catalog records, with usage logging and graceful offline fallback.
- **Idempotent Notifications & Scheduler**: `python manage.py run_library_scheduler` for due-date reminders and overdue alerts.

## Installation & Local Setup

1. **Create & activate a virtual environment** (recommended):
   ```bash
   python -m venv venv
   # Windows: venv\Scripts\activate
   # Linux/macOS: source venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure environment variables**:
   ```bash
   cp .env.example .env
   ```
   Edit `.env` and set `SECRET_KEY`, `GEMINI_API_KEY`, `GEMINI_MODEL` (e.g. `gemini-2.5-flash`), and email/database settings as needed.

3. **Run database migrations**:
   ```bash
   python manage.py migrate
   ```

4. **Create Admin (Superuser) and Librarian accounts**:
   ```bash
   python manage.py createsuperuser
   python manage.py create_librarian --email librarian@diu.edu.bd --password "YourStrongPassword!" --employee-id EMP-101
   ```

5. **Run the development server**:
   ```bash
   python manage.py runserver
   ```
   Visit `http://127.0.0.1:8000/`.

## Running Automated Tests
```bash
python manage.py test apps.core
```

## Production Deployment Notes
- Set `DEBUG=False`, a strong `SECRET_KEY`, and `ALLOWED_HOSTS`.
- Configure `DATABASE_URL` for PostgreSQL.
- Run `python manage.py collectstatic --noinput` (served via WhiteNoise).
- Run with Gunicorn: `gunicorn config.wsgi:application`.

## Team & Contributors (DIU Capstone Batch 44 I2)
- **Tanvir Ahmmed** (`251-35-446`) — UI/UX Design, Full-Stack Architecture, Django REST APIs, Neon PostgreSQL Integration & Render Deployment
- **Araf Chowdhury Suaze** (`251-35-434`) — Resource Collection, Catalog & Circulation Workflows, LibroAI Integration
- **MD. Maruf** (`251-35-471`) — Authentication, Role-Based Access Control, Testing & Documentation
