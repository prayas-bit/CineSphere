# CineSphere

A local movie ticket booking application built with FastAPI, SQLite, React, and Vite.

## Features

- User registration and login with JWT authentication
- Role-based access control (`CUSTOMER` and `ADMIN`)
- Movie browsing with search, genre, screen, and date filters
- Interactive seat map with temporary 5-minute seat holds and booking confirmation
- Admin dashboard for managing movies, poster uploads, screen seat layouts, showtimes, and live occupancy

## Tech Stack

- **Backend:** FastAPI, SQLAlchemy (async), SQLite (`aiosqlite`), Pydantic, python-jose, passlib
- **Frontend:** React, Vite, React Router, Tailwind CSS, Lucide Icons, React Toastify

## Project Structure

```text
movie-booking-app/
├── backend/
│   ├── app/
│   │   ├── core/          # Settings and JWT/password helpers
│   │   ├── routers/       # auth, catalog, bookings, admin
│   │   ├── database.py    # SQLite async engine and session
│   │   ├── main.py        # FastAPI app, CORS, static uploads
│   │   └── models.py      # SQLAlchemy ORM models
│   ├── init_db.py         # Manual DB table initializer
│   ├── promote_admin.py   # CLI script to promote a user to ADMIN
│   └── requirements.txt
└── frontend/
    ├── public/
    ├── src/
    │   ├── components/
    │   ├── context/       # AuthContext
    │   ├── lib/           # cinemaApi, formatters, notifications
    │   └── pages/
    ├── index.html
    └── package.json
```

## Getting Started

### Backend

```powershell
cd backend
uv venv
uv pip install -r requirements.txt
uv run uvicorn app.main:app --reload --port 8000
```

SQLite tables are created automatically on startup in `backend/cinesphere.db`.

To promote a registered user to admin:

```powershell
uv run python promote_admin.py your@email.com
```

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

The frontend runs on `http://localhost:5173` and connects to the backend at `http://localhost:8000` (configurable via `VITE_API_URL`).
