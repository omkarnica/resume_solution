DataSense Resume Feedback API (MVP)
===================================

Simple FastAPI backend that accepts a resume (PDF or DOCX), extracts text in-memory, computes a basic score (0–100), and returns feedback.

Endpoints
---------
- POST `/upload`: multipart form-data with field `file` (PDF or DOCX). Returns JSON with `score`, `feedback`, and `text_excerpt` (first 500 chars).

Local Setup (uv)
----------------

```bash
uv venv
source .venv/bin/activate
uv add fastapi uvicorn pymupdf python-docx pytest
uvicorn main:app --reload
```

Usage Example
-------------

```bash
curl -F "file=@/path/to/resume.pdf" http://127.0.0.1:8000/upload
```

Notes
-----
- Everything is synchronous and in-memory. No DB, storage, or auth.
- PDF parsing uses PyMuPDF (`fitz`); DOCX uses `python-docx`.
- Scoring considers word count (ideal 400–700), presence of Education/Experience/Skills, and action verbs.
