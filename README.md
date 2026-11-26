# Universal Application Agent — Phase 2

Phase 2 adds a usable founder/company knowledge dashboard, document upload and text extraction, and evidence-backed profile facts to the Phase 1 foundation.

## Included
- FastAPI + SQLAlchemy + PostgreSQL
- Founder/profile and company profile CRUD
- PDF, DOCX, and TXT upload with text extraction
- Document metadata and extracted text stored in PostgreSQL; original files stored locally under `storage/uploads`
- Knowledge facts with source/provenance and confidence
- Next.js dashboard for profile, company, document upload, and facts
- CORS configured for `http://localhost:3000`

## Important limitations
- This is a local development starter, not production-hardened.
- No AI-generated answers or browser automation are included yet; those are later phases.
- Extracted document text is not guaranteed complete for scanned/image-only PDFs. OCR is not included.
- Do not upload highly sensitive identity, financial, or credential documents to an unsecured local development app.
- There is no authentication yet. Keep the services on localhost.

## Requirements
- Python 3.10+
- Node.js 18+
- Docker Desktop running

## 1. Start PostgreSQL
From the project root:
```powershell
docker compose up -d db
docker compose ps
```

## 2. Configure backend
```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
```
The default `.env` connects to PostgreSQL on `localhost:5433`.

## 3. Start backend
In the `backend` folder:
```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```
API docs: http://127.0.0.1:8000/docs

## 4. Start frontend (new terminal)
From project root:
```powershell
cd frontend
Copy-Item .env.local.example .env.local
npm install
npm run dev
```
Dashboard: http://localhost:3000

## API endpoints
- `GET/POST /api/v1/profiles`
- `GET /api/v1/profiles/{profile_id}`
- `GET/POST /api/v1/companies`
- `POST /api/v1/founders`
- `GET/POST /api/v1/profile-facts`
- `GET/POST /api/v1/documents`
- `GET /api/v1/documents/{document_id}`
- `DELETE /api/v1/documents/{document_id}`
- `GET /api/v1/knowledge/summary`

## Notes
Tables are created automatically at startup for local development. Use Alembic migrations before production.
