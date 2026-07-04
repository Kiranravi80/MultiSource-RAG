@echo off
REM One-command local startup (no Docker) for Windows.

if not exist ".env" (
  echo No .env found. Copy .env.example to .env and fill in GROQ_API_KEY + MONGODB_URI first.
  exit /b 1
)

echo ==> Setting up backend virtualenv (first run only)...
cd backend
if not exist ".venv" (
  python -m venv .venv
)
call .venv\Scripts\activate.bat
pip install -q -r requirements.txt
copy /Y ..\.env .env >nul

start "RAG Backend" cmd /k "call .venv\Scripts\activate.bat && uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload"

cd ..\frontend
if not exist "node_modules" (
  echo ==> Installing frontend deps first run only...
  call npm install
)

start "RAG Frontend" cmd /k "npm run dev"

echo.
echo Backend:  http://localhost:8000
echo Frontend: http://localhost:5173
echo Two new terminal windows were opened for backend/frontend. Close them to stop.
