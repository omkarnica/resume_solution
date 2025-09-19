from __future__ import annotations

import io
import re
from typing import List, Tuple

from fastapi import FastAPI, File, HTTPException, UploadFile


app = FastAPI(title="DataSense Resume Feedback API", version="0.1.0")


def _extract_text_from_pdf(file_bytes: bytes) -> str:
    """Extract plain text from a PDF (bytes) using PyMuPDF (fitz).

    Imports are local to avoid import costs when unused (e.g., during tests without PDF parsing).
    """
    try:
        import fitz  # type: ignore
    except Exception as exc:  # pragma: no cover - environment specific
        raise HTTPException(status_code=500, detail=f"PDF parser not available: {exc}") from exc

    try:
        text_chunks: List[str] = []
        with fitz.open(stream=file_bytes, filetype="pdf") as doc:
            for page in doc:
                # "text" extracts layout-aware text with newlines
                text_chunks.append(page.get_text("text"))
        return "\n".join(text_chunks)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read PDF: {exc}") from exc


def _extract_text_from_docx(file_bytes: bytes) -> str:
    """Extract plain text from a DOCX (bytes) using python-docx.

    Returns paragraphs joined with newlines.
    """
    try:
        from docx import Document  # type: ignore
    except Exception as exc:  # pragma: no cover - environment specific
        raise HTTPException(status_code=500, detail=f"DOCX parser not available: {exc}") from exc

    try:
        with io.BytesIO(file_bytes) as buffer:
            doc = Document(buffer)
            paragraphs = [p.text for p in doc.paragraphs if p.text]
        return "\n".join(paragraphs)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Failed to read DOCX: {exc}") from exc


def _normalize_whitespace(text: str) -> str:
    """Normalize whitespace for consistent tokenization and scoring."""
    return re.sub(r"\s+", " ", text).strip()


def _count_words(text: str) -> int:
    """Count words using a simple word regex."""
    return len(re.findall(r"\b\w+\b", text))


def _count_action_verbs(text: str) -> int:
    """Count occurrences of strong action verbs as whole words (case-insensitive)."""
    verbs = [
        "led",
        "built",
        "designed",
        "managed",
        "created",
        "developed",
        "implemented",
        "optimized",
        "launched",
        "improved",
        "increased",
        "reduced",
        "owned",
        "delivered",
        "automated",
        "engineered",
        "analyzed",
        "architected",
        "mentored",
        "spearheaded",
        "drove",
        "collaborated",
        "deployed",
        "tested",
        "debugged",
        "refactored",
    ]
    pattern = r"\b(" + "|".join(map(re.escape, verbs)) + r")\b"
    return len(re.findall(pattern, text, flags=re.IGNORECASE))


def compute_score_and_feedback(text: str) -> Tuple[int, List[str]]:
    """Compute a 0–100 score and generate 2–3 feedback items.

    Scoring weights (sum to 100):
      - Word count suitability: 50
      - Section presence (Education, Experience, Skills): 30 (10 each)
      - Action verbs usage: 20 (scaled by count up to a cap)
    """
    cleaned = _normalize_whitespace(text)
    num_words = _count_words(cleaned)

    # 1) Word count scoring
    word_count_weight = 50.0
    if 400 <= num_words <= 700:
        word_points = word_count_weight
    elif num_words < 400:
        # Linear scale up to 400
        word_points = word_count_weight * max(0.0, num_words / 400.0)
    else:
        # Linear decrease beyond 700 down to 0 at ~1400
        word_points = word_count_weight * max(0.0, 1.0 - (num_words - 700.0) / 700.0)

    # 2) Section presence
    sections = ["education", "experience", "skills"]
    section_weight_each = 10.0
    section_points = 0.0
    present_sections: List[str] = []
    for sec in sections:
        if re.search(rf"\b{sec}\b", cleaned, flags=re.IGNORECASE):
            section_points += section_weight_each
            present_sections.append(sec)

    # 3) Action verbs
    action_verbs_weight = 20.0
    verb_count = _count_action_verbs(cleaned)
    # Full points at 10+ occurrences, linear below that
    action_points = action_verbs_weight * min(verb_count, 10) / 10.0

    raw_score = word_points + section_points + action_points
    score = int(round(max(0.0, min(100.0, raw_score))))

    # Feedback generation (2–3 items)
    feedback: List[str] = []

    # Length feedback
    if num_words < 400:
        feedback.append("Your resume seems short; aim for 400–700 words for better depth.")
    elif num_words > 700:
        feedback.append("Your resume seems long; consider tightening to 400–700 words.")

    # Missing sections
    missing = [s.title() for s in sections if s not in present_sections]
    if missing:
        feedback.append(
            f"Consider adding clear sections: {', '.join(missing)}."
        )

    # Action verbs feedback
    if verb_count < 5:
        feedback.append(
            "Use stronger action verbs (e.g., Led, Built, Designed) and measurable outcomes."
        )

    # Ensure at least 1, and normalize to 2–3 items when possible
    if len(feedback) == 0:
        feedback.append("Good foundation. Keep using action verbs and quantify outcomes.")
    if len(feedback) == 1:
        feedback.append("Quantify impact (%, $, time saved) to strengthen achievements.")
    if len(feedback) > 3:
        feedback = feedback[:3]

    return score, feedback


def _extract_text_from_pdf_or_docx(filename: str, file_bytes: bytes) -> str:
    lower = filename.lower()
    if lower.endswith(".pdf"):
        return _extract_text_from_pdf(file_bytes)
    if lower.endswith(".docx"):
        return _extract_text_from_docx(file_bytes)
    raise HTTPException(status_code=400, detail="Unsupported file type. Use PDF or DOCX.")



def analyze_text_for_analytics(text: str) -> dict:
    cleaned = _normalize_whitespace(text)
    word_count = _count_words(cleaned)
    sections = ["education", "experience", "skills"]
    sections_present = {sec: bool(re.search(rf"\b{sec}\b", cleaned, flags=re.IGNORECASE)) for sec in sections}
    action_verbs_count = _count_action_verbs(cleaned)
    return {
        "word_count": word_count,
        "sections_present": sections_present,
        "action_verbs_count": action_verbs_count,
    }


@app.get("/health")
async def health() -> dict:
    return {"status": "ok"}


@app.post("/upload")
async def upload(file: UploadFile = File(...)) -> dict:
    """Accept a PDF or DOCX via multipart form-data and return score, feedback, excerpt."""
    filename = file.filename or "uploaded_file"
    try:
        content = await file.read()
    except Exception as exc:  # pragma: no cover - I/O errors are environment-specific
        raise HTTPException(status_code=400, detail=f"Failed to read upload: {exc}") from exc

    if not content:
        raise HTTPException(status_code=400, detail="Empty file upload.")

    text = _extract_text_from_pdf_or_docx(filename, content)
    text = _normalize_whitespace(text)
    score, feedback = compute_score_and_feedback(text)
    excerpt = text[:500]

    return {
        "score": score,
        "feedback": feedback,
        "text_excerpt": excerpt,
        "word_count": _count_words(text),
        "sections_present": {"education": bool(re.search(r"\beducation\b", text, flags=re.IGNORECASE)), "experience": bool(re.search(r"\bexperience\b", text, flags=re.IGNORECASE)), "skills": bool(re.search(r"\bskills\b", text, flags=re.IGNORECASE))},
        "action_verbs_count": _count_action_verbs(text),
    }
