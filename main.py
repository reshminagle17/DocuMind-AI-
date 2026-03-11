# ============================================================
#  FILE: main.py  (backend)
#  DocuMind - FastAPI Backend WITH SQLite Database
#  All data persists in ducumind.db file
# ============================================================

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from groq import Groq
import os
import shutil
import uuid
import sqlite3
from pathlib import Path
import PyPDF2
import docx
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="DocuMind API", version="2.0.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

DB_PATH = "ducumind.db"

# ── LLM Client ─────────────────────────────────────────────
client = Groq(api_key=os.getenv("GROQ_API_KEY"))


# ════════════════════════════════════════════════════════════
#  DATABASE SETUP
# ════════════════════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    # Table 1: documents
    c.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id          TEXT PRIMARY KEY,
            filename    TEXT NOT NULL,
            file_path   TEXT NOT NULL,
            text        TEXT NOT NULL,
            word_count  INTEGER,
            char_count  INTEGER,
            uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Table 2: qa_history
    c.execute("""
        CREATE TABLE IF NOT EXISTS qa_history (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            question   TEXT NOT NULL,
            answer     TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id) REFERENCES documents(id)
        )
    """)

    # Table 3: summaries
    c.execute("""
        CREATE TABLE IF NOT EXISTS summaries (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            style      TEXT NOT NULL,
            summary    TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id) REFERENCES documents(id)
        )
    """)

    # Table 4: keywords
    c.execute("""
        CREATE TABLE IF NOT EXISTS keywords (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            keyword    TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id) REFERENCES documents(id)
        )
    """)

    conn.commit()
    conn.close()
    print("Database ready: ducumind.db")


init_db()


# ════════════════════════════════════════════════════════════
#  TEXT EXTRACTION
# ════════════════════════════════════════════════════════════

def extract_text_from_pdf(file_path):
    text = ""
    with open(file_path, "rb") as f:
        reader = PyPDF2.PdfReader(f)
        for page in reader.pages:
            extracted = page.extract_text()
            if extracted:
                text += extracted + "\n"
    return text.strip()


def extract_text_from_docx(file_path):
    document = docx.Document(file_path)
    return "\n".join([p.text for p in document.paragraphs if p.text.strip()])


def extract_text_from_txt(file_path):
    with open(file_path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()


def extract_text(file_path, filename):
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":           return extract_text_from_pdf(file_path)
    elif ext in [".docx",".doc"]: return extract_text_from_docx(file_path)
    elif ext == ".txt":         return extract_text_from_txt(file_path)
    else: raise ValueError(f"Unsupported: {ext}")


def chunk_text(text, max_chars=12000):
    return text[:max_chars]


def call_llm(system_prompt, user_prompt, max_tokens=1000):
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        max_tokens=max_tokens,
        temperature=0.3,
    )
    return response.choices[0].message.content.strip()


# ════════════════════════════════════════════════════════════
#  REQUEST MODELS
# ════════════════════════════════════════════════════════════

class QARequest(BaseModel):
    doc_id: str
    question: str

class SummarizeRequest(BaseModel):
    doc_id: str
    style: str = "concise"

class KeywordsRequest(BaseModel):
    doc_id: str


# ════════════════════════════════════════════════════════════
#  ROUTES
# ════════════════════════════════════════════════════════════

@app.get("/")
def root():
    return {"message": "DocuMind API v2.0 with SQLite", "db": DB_PATH}


# ── Upload ─────────────────────────────────────────────────
@app.post("/upload")
async def upload_document(file: UploadFile = File(...)):
    allowed = [".pdf", ".docx", ".doc", ".txt"]
    ext = Path(file.filename).suffix.lower()
    if ext not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported type '{ext}'.")

    doc_id    = str(uuid.uuid4())
    save_path = UPLOAD_DIR / f"{doc_id}{ext}"

    with open(save_path, "wb") as f:
        shutil.copyfileobj(file.file, f)

    try:
        text = extract_text(str(save_path), file.filename)
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    if not text:
        raise HTTPException(status_code=400, detail="No readable text found.")

    conn = get_db()
    conn.execute(
        "INSERT INTO documents (id, filename, file_path, text, word_count, char_count) VALUES (?,?,?,?,?,?)",
        (doc_id, file.filename, str(save_path), text, len(text.split()), len(text))
    )
    conn.commit()
    conn.close()

    return {"doc_id": doc_id, "filename": file.filename, "word_count": len(text.split()), "message": "Saved to database!"}


# ── List Documents ─────────────────────────────────────────
@app.get("/documents")
def list_documents():
    conn = get_db()
    rows = conn.execute("SELECT id, filename, word_count, uploaded_at FROM documents ORDER BY uploaded_at DESC").fetchall()
    conn.close()
    return [dict(row) for row in rows]


# ── Delete Document ────────────────────────────────────────
@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    conn = get_db()
    if not conn.execute("SELECT id FROM documents WHERE id=?", (doc_id,)).fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Not found.")
    conn.execute("DELETE FROM qa_history WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM summaries  WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM keywords   WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM documents  WHERE id=?",     (doc_id,))
    conn.commit()
    conn.close()
    return {"message": "Deleted from database."}


# ── Q&A ────────────────────────────────────────────────────
@app.post("/qa")
def question_answer(req: QARequest):
    conn = get_db()
    row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text   = chunk_text(row["text"])
    system = (
        "You are DocuMind, an expert AI assistant for document analysis. "
        "Answer questions accurately using ONLY the document content. "
        "If the answer is not in the document say so clearly. Never make up information."
    )
    user   = f"DOCUMENT:\n{text}\n\n---\nQUESTION: {req.question}"
    answer = call_llm(system, user, max_tokens=800)

    conn.execute("INSERT INTO qa_history (doc_id, question, answer) VALUES (?,?,?)",
                 (req.doc_id, req.question, answer))
    conn.commit()
    conn.close()
    return {"answer": answer}


# ── Q&A History ────────────────────────────────────────────
@app.get("/qa/history/{doc_id}")
def get_qa_history(doc_id: str):
    conn = get_db()
    rows = conn.execute(
        "SELECT question, answer, created_at FROM qa_history WHERE doc_id=? ORDER BY created_at ASC",
        (doc_id,)
    ).fetchall()
    conn.close()
    return [dict(row) for row in rows]


# ── Summarize ──────────────────────────────────────────────
@app.post("/summarize")
def summarize(req: SummarizeRequest):
    conn = get_db()
    row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text = chunk_text(row["text"])
    styles = {
        "concise":  "Provide a concise 3-5 sentence summary.",
        "detailed": "Provide a detailed summary covering all topics.",
        "bullet":   "Provide bullet-point key takeaways using bullet points. 6-10 points.",
    }
    summary = call_llm("You are DocuMind, an expert summarizer.",
                       f"{styles.get(req.style, styles['concise'])}\n\nDOCUMENT:\n{text}", 1000)

    conn.execute("INSERT INTO summaries (doc_id, style, summary) VALUES (?,?,?)",
                 (req.doc_id, req.style, summary))
    conn.commit()
    conn.close()
    return {"summary": summary, "style": req.style}


# ── Keywords ───────────────────────────────────────────────
@app.post("/keywords")
def extract_keywords(req: KeywordsRequest):
    conn = get_db()
    row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text     = chunk_text(row["text"], 8000)
    result   = call_llm("You are a keyword extraction AI.",
                        f"Extract top 10 keywords as comma-separated list only.\n\nDOCUMENT:\n{text}", 200)
    keywords = [k.strip() for k in result.split(",") if k.strip()]

    conn.execute("DELETE FROM keywords WHERE doc_id=?", (req.doc_id,))
    for kw in keywords:
        conn.execute("INSERT INTO keywords (doc_id, keyword) VALUES (?,?)", (req.doc_id, kw))
    conn.commit()
    conn.close()
    return {"keywords": keywords, "count": len(keywords)}


# ── Stats ──────────────────────────────────────────────────
@app.get("/stats")
def get_stats():
    conn = get_db()
    docs  = conn.execute("SELECT COUNT(*) as c FROM documents").fetchone()["c"]
    qa    = conn.execute("SELECT COUNT(*) as c FROM qa_history").fetchone()["c"]
    summs = conn.execute("SELECT COUNT(*) as c FROM summaries").fetchone()["c"]
    kws   = conn.execute("SELECT COUNT(*) as c FROM keywords").fetchone()["c"]
    conn.close()
    return {"total_documents": docs, "total_questions": qa,
            "total_summaries": summs, "total_keywords": kws, "database": DB_PATH}


# Run: uvicorn main:app --reload --port 8001