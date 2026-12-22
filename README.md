# Krikbuzz Live

Krikbuzz Live is a real-time cricket match centre built with React, Vite,
FastAPI, SQLAlchemy, MySQL, WebSockets and Gemini.

## Technology

- Frontend: React, Vite, JavaScript, Axios, React Router
- Backend: Python, FastAPI, Pydantic, SQLAlchemy
- Database: MySQL
- Authentication: JWT and bcrypt password hashing
- Real-time: Native FastAPI WebSockets

## Project structure

```text
KrikBuzz/
  backend/
    main.py
    models.py
    schemas.py
    auth.py
    database.py
    simulator.py
    connection_manager.py
    ai.py
    test_*.py
  frontend/
    src/
      App.jsx
      App.css
      api.js
      main.jsx
```

Important files:

- `backend/main.py` defines FastAPI routes and starts the demo simulator.
- `backend/models.py` contains MySQL table models.
- `backend/simulator.py` generates and persists deliveries every three seconds.
- `backend/connection_manager.py` manages WebSocket fans.
- `backend/auth.py` creates and validates JWT access tokens.
- `backend/ai.py` integrates Gemini and deterministic fallback commentary.
- `frontend/src/App.jsx` contains the React pages and match centre.
- `frontend/src/App.css` contains the responsive dark sports interface.

## Prerequisites

- Python 3.12
- Node.js and npm
- MySQL 8.0 running locally

## First-time backend setup

Open this directory:

```powershell
cd C:\Users\sarat\OneDrive\Desktop\KrikBuzz\backend
```

Create and activate the virtual environment:

```powershell
python -m venv .venv
& ".\.venv\Scripts\Activate.ps1"
python -m pip install -r requirements.txt
```

Copy the environment example:

```powershell
Copy-Item .env.example .env
```

Configure `backend/.env` with your local MySQL password and a random JWT secret:

```env
MYSQL_HOST=127.0.0.1
MYSQL_PORT=3306
MYSQL_USER=root
MYSQL_PASSWORD=your-mysql-password
MYSQL_DATABASE=krikbuzz_live
JWT_SECRET=replace-with-a-long-random-secret
JWT_ALGORITHM=HS256
JWT_EXPIRE_MINUTES=60
GEMINI_API_KEY=your-gemini-key-if-used
CORS_ORIGINS=http://127.0.0.1:5174,http://localhost:5174
```

Create the database once:

```powershell
mysql -u root -p -e "CREATE DATABASE IF NOT EXISTS krikbuzz_live CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
```

Start FastAPI:

```powershell
& ".\.venv\Scripts\python.exe" -m uvicorn main:app --reload --host 127.0.0.1 --port 8000
```

Open:

- API docs: `http://127.0.0.1:8000/docs`
- Health: `http://127.0.0.1:8000/api/health`

## Frontend setup

Open a second terminal:

```powershell
cd C:\Users\sarat\OneDrive\Desktop\KrikBuzz\frontend
npm install
npm run dev -- --host 127.0.0.1 --port 5174
```

Open:

- `http://127.0.0.1:5174`
- `http://127.0.0.1:5174/match/demo`

Port `5173` can be occupied by another application. This project intentionally
uses `5174`.

## Tests

Run backend tests:

```powershell
cd C:\Users\sarat\OneDrive\Desktop\KrikBuzz\backend
& ".\.venv\Scripts\python.exe" -m pytest -q
```

Build the frontend:

```powershell
cd C:\Users\sarat\OneDrive\Desktop\KrikBuzz\frontend
npm run build
npm run lint
```

## Main API endpoints

```text
GET  /api/health
POST /api/auth/signup
POST /api/auth/login
GET  /api/matches
GET  /api/matches/{id}/balls?since={seq}
POST /api/matches/{id}/predictions
GET  /api/matches/{id}/leaderboard
POST /api/matches/{id}/chat
POST /api/matches/{id}/ask
POST /api/matches/{id}/simulate
WS   /ws?matchId={id}&since={seq}
```

Manual simulation requires the JWT role `admin`. This rule is enforced by
FastAPI and cannot be bypassed by React.

## Gemini

Gemini is optional. With no `GEMINI_API_KEY`, the application uses deterministic
safe commentary and Ask the Match answers based on MySQL data. Never place a
real API key in source code or commit it to the repository.

## Demo flow

1. Start MySQL.
2. Start FastAPI.
3. Start Vite.
4. Sign up for a fan account.
5. Open the demo match centre.
6. Observe live balls and scoreboard updates.
7. Submit a prediction.
8. Send chat messages.
9. Ask about score, wickets, overs or run rate.
