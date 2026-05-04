# ============================================================
#  FILE: main.py
#  DocuMind v3.0 - FastAPI + SQLite + JWT Auth
#  Login: Email + Password
#  Admin: Can see ALL users' data
# ============================================================

from fastapi import FastAPI, UploadFile, File, HTTPException, Depends
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from pydantic import BaseModel
from groq import Groq
import os, shutil, uuid, sqlite3, hashlib
from pathlib import Path
from datetime import datetime, timedelta
import PyPDF2, docx
from dotenv import load_dotenv
import jwt

load_dotenv()

app = FastAPI(title="DocuMind API v3.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

UPLOAD_DIR = Path("uploads")
UPLOAD_DIR.mkdir(exist_ok=True)

DB_PATH    = "ducumind.db"
JWT_SECRET = os.getenv("JWT_SECRET", "ducumind_secret_key_2024")
JWT_EXPIRE = 24  # hours

client   = Groq(api_key=os.getenv("GROQ_API_KEY"))
security = HTTPBearer()


# ════════════════════════════════════════════════════════════
#  DATABASE
# ════════════════════════════════════════════════════════════

def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    conn = get_db()
    c = conn.cursor()

    # Users
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            id            TEXT PRIMARY KEY,
            full_name     TEXT NOT NULL,
            email         TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            is_admin      INTEGER DEFAULT 0,
            created_at    TEXT DEFAULT CURRENT_TIMESTAMP
        )
    """)

    # Sessions
    c.execute("""
        CREATE TABLE IF NOT EXISTS sessions (
            token      TEXT PRIMARY KEY,
            user_id    TEXT NOT NULL,
            expires_at TEXT NOT NULL,
            is_active  INTEGER DEFAULT 1,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Documents
    c.execute("""
        CREATE TABLE IF NOT EXISTS documents (
            id          TEXT PRIMARY KEY,
            user_id     TEXT NOT NULL,
            filename    TEXT NOT NULL,
            file_path   TEXT NOT NULL,
            text        TEXT NOT NULL,
            word_count  INTEGER,
            char_count  INTEGER,
            uploaded_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # QA History
    c.execute("""
        CREATE TABLE IF NOT EXISTS qa_history (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            user_id    TEXT NOT NULL,
            question   TEXT NOT NULL,
            answer     TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id)  REFERENCES documents(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Summaries
    c.execute("""
        CREATE TABLE IF NOT EXISTS summaries (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            user_id    TEXT NOT NULL,
            style      TEXT NOT NULL,
            summary    TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id)  REFERENCES documents(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    # Keywords
    c.execute("""
        CREATE TABLE IF NOT EXISTS keywords (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id     TEXT NOT NULL,
            user_id    TEXT NOT NULL,
            keyword    TEXT NOT NULL,
            created_at TEXT DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (doc_id)  REFERENCES documents(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    """)

    conn.commit()
    conn.close()
    print("✅ Database ready: ducumind.db")


init_db()


# ════════════════════════════════════════════════════════════
#  AUTH HELPERS
# ════════════════════════════════════════════════════════════

def hash_password(password: str) -> str:
    return hashlib.sha256(f"ducumind_salt_{password}".encode()).hexdigest()


def create_token(user_id: str, email: str, is_admin: bool) -> str:
    payload = {
        "user_id":  user_id,
        "email":    email,
        "is_admin": is_admin,
        "exp":      datetime.utcnow() + timedelta(hours=JWT_EXPIRE),
    }
    return jwt.encode(payload, JWT_SECRET, algorithm="HS256")


def verify_token(token: str) -> dict:
    try:
        return jwt.decode(token, JWT_SECRET, algorithms=["HS256"])
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Session expired. Please login again.")
    except jwt.InvalidTokenError:
        raise HTTPException(status_code=401, detail="Invalid token. Please login again.")


def get_current_user(creds: HTTPAuthorizationCredentials = Depends(security)):
    token   = creds.credentials
    payload = verify_token(token)

    conn    = get_db()
    session = conn.execute(
        "SELECT is_active FROM sessions WHERE token=? AND user_id=?",
        (token, payload["user_id"])
    ).fetchone()
    conn.close()

    if not session or not session["is_active"]:
        raise HTTPException(status_code=401, detail="Session expired. Please login again.")

    return {
        "user_id":  payload["user_id"],
        "email":    payload["email"],
        "is_admin": payload["is_admin"],
        "token":    token,
    }


def require_admin(current_user=Depends(get_current_user)):
    if not current_user["is_admin"]:
        raise HTTPException(status_code=403, detail="Admin access required.")
    return current_user


# ════════════════════════════════════════════════════════════
#  TEXT EXTRACTION
# ════════════════════════════════════════════════════════════

def extract_text_from_pdf(path):
    text = ""
    with open(path, "rb") as f:
        for page in PyPDF2.PdfReader(f).pages:
            t = page.extract_text()
            if t: text += t + "\n"
    return text.strip()

def extract_text_from_docx(path):
    doc = docx.Document(path)
    return "\n".join([p.text for p in doc.paragraphs if p.text.strip()])

def extract_text_from_txt(path):
    with open(path, "r", encoding="utf-8", errors="ignore") as f:
        return f.read().strip()

def extract_text(path, filename):
    ext = Path(filename).suffix.lower()
    if ext == ".pdf":              return extract_text_from_pdf(path)
    elif ext in [".docx", ".doc"]: return extract_text_from_docx(path)
    elif ext == ".txt":            return extract_text_from_txt(path)
    else: raise ValueError(f"Unsupported file type: {ext}")

def chunk_text(text, max_chars=12000):
    return text[:max_chars]

def call_llm(system, user, max_tokens=1000):
    r = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[
            {"role": "system", "content": system},
            {"role": "user",   "content": user},
        ],
        max_tokens=max_tokens,
        temperature=0.3,
    )
    return r.choices[0].message.content.strip()


# ════════════════════════════════════════════════════════════
#  REQUEST MODELS
# ════════════════════════════════════════════════════════════

class RegisterRequest(BaseModel):
    full_name: str
    email:     str
    password:  str

class LoginRequest(BaseModel):
    email:    str
    password: str

class QARequest(BaseModel):
    doc_id:   str
    question: str

class SummarizeRequest(BaseModel):
    doc_id: str
    style:  str = "concise"

class KeywordsRequest(BaseModel):
    doc_id: str


# ════════════════════════════════════════════════════════════
#  AUTH ROUTES
# ════════════════════════════════════════════════════════════

@app.get("/")
def root():
    return {"message": "DocuMind API v3.0 — Email + Password Auth"}


@app.post("/auth/register")
def register(req: RegisterRequest):
    if len(req.full_name.strip()) < 2:
        raise HTTPException(status_code=400, detail="Full name must be at least 2 characters.")
    if "@" not in req.email or "." not in req.email:
        raise HTTPException(status_code=400, detail="Invalid email address.")
    if len(req.password) < 6:
        raise HTTPException(status_code=400, detail="Password must be at least 6 characters.")

    conn = get_db()
    existing = conn.execute("SELECT id FROM users WHERE email=?", (req.email.lower(),)).fetchone()
    if existing:
        conn.close()
        raise HTTPException(status_code=400, detail="This email is already registered.")

    user_id = str(uuid.uuid4())
    conn.execute(
        "INSERT INTO users (id, full_name, email, password_hash) VALUES (?,?,?,?)",
        (user_id, req.full_name.strip(), req.email.lower(), hash_password(req.password))
    )
    conn.commit()
    conn.close()
    return {"message": f"Account created! Welcome {req.full_name} 🎉"}


@app.post("/auth/login")
def login(req: LoginRequest):
    conn  = get_db()
    user  = conn.execute(
        "SELECT * FROM users WHERE email=? AND password_hash=?",
        (req.email.lower(), hash_password(req.password))
    ).fetchone()

    if not user:
        conn.close()
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    token      = create_token(user["id"], user["email"], bool(user["is_admin"]))
    expires_at = (datetime.utcnow() + timedelta(hours=JWT_EXPIRE)).isoformat()

    conn.execute(
        "INSERT INTO sessions (token, user_id, expires_at) VALUES (?,?,?)",
        (token, user["id"], expires_at)
    )
    conn.commit()
    conn.close()

    return {
        "token":     token,
        "full_name": user["full_name"],
        "email":     user["email"],
        "is_admin":  bool(user["is_admin"]),
        "message":   f"Welcome back, {user['full_name']}! 👋"
    }


@app.post("/auth/logout")
def logout(current_user=Depends(get_current_user)):
    conn = get_db()
    conn.execute("UPDATE sessions SET is_active=0 WHERE token=?", (current_user["token"],))
    conn.commit()
    conn.close()
    return {"message": "Logged out successfully. See you soon! 👋"}


@app.get("/auth/me")
def get_profile(current_user=Depends(get_current_user)):
    conn = get_db()
    user = conn.execute(
        "SELECT id, full_name, email, is_admin, created_at FROM users WHERE id=?",
        (current_user["user_id"],)
    ).fetchone()
    docs = conn.execute("SELECT COUNT(*) as c FROM documents  WHERE user_id=?", (current_user["user_id"],)).fetchone()["c"]
    qa   = conn.execute("SELECT COUNT(*) as c FROM qa_history WHERE user_id=?", (current_user["user_id"],)).fetchone()["c"]
    conn.close()
    return {**dict(user), "total_documents": docs, "total_questions": qa}


# ════════════════════════════════════════════════════════════
#  DOCUMENT ROUTES
# ════════════════════════════════════════════════════════════

@app.post("/upload")
async def upload_document(file: UploadFile = File(...), current_user=Depends(get_current_user)):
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
        "INSERT INTO documents (id, user_id, filename, file_path, text, word_count, char_count) VALUES (?,?,?,?,?,?,?)",
        (doc_id, current_user["user_id"], file.filename, str(save_path), text, len(text.split()), len(text))
    )
    conn.commit()
    conn.close()
    return {"doc_id": doc_id, "filename": file.filename, "word_count": len(text.split()), "message": "Uploaded!"}


@app.get("/documents")
def list_documents(current_user=Depends(get_current_user)):
    conn = get_db()
    rows = conn.execute(
        "SELECT id, filename, word_count, uploaded_at FROM documents WHERE user_id=? ORDER BY uploaded_at DESC",
        (current_user["user_id"],)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str, current_user=Depends(get_current_user)):
    conn = get_db()
    # Admin can delete any doc; regular user only their own
    if current_user["is_admin"]:
        doc = conn.execute("SELECT id FROM documents WHERE id=?", (doc_id,)).fetchone()
    else:
        doc = conn.execute("SELECT id FROM documents WHERE id=? AND user_id=?",
                           (doc_id, current_user["user_id"])).fetchone()
    if not doc:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    conn.execute("DELETE FROM qa_history WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM summaries  WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM keywords   WHERE doc_id=?", (doc_id,))
    conn.execute("DELETE FROM documents  WHERE id=?",     (doc_id,))
    conn.commit()
    conn.close()
    return {"message": "Deleted."}


@app.post("/qa")
def question_answer(req: QARequest, current_user=Depends(get_current_user)):
    conn = get_db()
    if current_user["is_admin"]:
        row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    else:
        row = conn.execute("SELECT text FROM documents WHERE id=? AND user_id=?",
                           (req.doc_id, current_user["user_id"])).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text   = chunk_text(row["text"])
    system = (
        "You are DocuMind, an expert AI assistant. "
        "Answer using ONLY the document content. "
        "If not found, say so clearly. Never make up information."
    )
    answer = call_llm(system, f"DOCUMENT:\n{text}\n\n---\nQUESTION: {req.question}", 800)

    conn.execute(
        "INSERT INTO qa_history (doc_id, user_id, question, answer) VALUES (?,?,?,?)",
        (req.doc_id, current_user["user_id"], req.question, answer)
    )
    conn.commit()
    conn.close()
    return {"answer": answer}


@app.get("/qa/history/{doc_id}")
def get_qa_history(doc_id: str, current_user=Depends(get_current_user)):
    conn = get_db()
    rows = conn.execute(
        "SELECT question, answer, created_at FROM qa_history WHERE doc_id=? AND user_id=? ORDER BY created_at ASC",
        (doc_id, current_user["user_id"])
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/summarize")
def summarize(req: SummarizeRequest, current_user=Depends(get_current_user)):
    conn = get_db()
    if current_user["is_admin"]:
        row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    else:
        row = conn.execute("SELECT text FROM documents WHERE id=? AND user_id=?",
                           (req.doc_id, current_user["user_id"])).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text = chunk_text(row["text"])
    styles = {
        "concise":  "Provide a concise 3-5 sentence summary.",
        "detailed": "Provide a detailed summary covering all topics.",
        "bullet":   "Provide bullet-point key takeaways. 6-10 points.",
    }
    summary = call_llm("You are DocuMind, an expert summarizer.",
                       f"{styles.get(req.style, styles['concise'])}\n\nDOCUMENT:\n{text}", 1000)
    conn.execute(
        "INSERT INTO summaries (doc_id, user_id, style, summary) VALUES (?,?,?,?)",
        (req.doc_id, current_user["user_id"], req.style, summary)
    )
    conn.commit()
    conn.close()
    return {"summary": summary, "style": req.style}


@app.post("/keywords")
def extract_keywords(req: KeywordsRequest, current_user=Depends(get_current_user)):
    conn = get_db()
    if current_user["is_admin"]:
        row = conn.execute("SELECT text FROM documents WHERE id=?", (req.doc_id,)).fetchone()
    else:
        row = conn.execute("SELECT text FROM documents WHERE id=? AND user_id=?",
                           (req.doc_id, current_user["user_id"])).fetchone()
    if not row:
        conn.close()
        raise HTTPException(status_code=404, detail="Document not found.")

    text     = chunk_text(row["text"], 8000)
    result   = call_llm("You are a keyword extraction AI.",
                        f"Extract top 10 keywords as comma-separated list only.\n\nDOCUMENT:\n{text}", 200)
    keywords = [k.strip() for k in result.split(",") if k.strip()]

    conn.execute("DELETE FROM keywords WHERE doc_id=? AND user_id=?", (req.doc_id, current_user["user_id"]))
    for kw in keywords:
        conn.execute("INSERT INTO keywords (doc_id, user_id, keyword) VALUES (?,?,?)",
                     (req.doc_id, current_user["user_id"], kw))
    conn.commit()
    conn.close()
    return {"keywords": keywords}


@app.get("/stats")
def get_stats(current_user=Depends(get_current_user)):
    conn = get_db()
    uid   = current_user["user_id"]
    docs  = conn.execute("SELECT COUNT(*) as c FROM documents  WHERE user_id=?", (uid,)).fetchone()["c"]
    qa    = conn.execute("SELECT COUNT(*) as c FROM qa_history WHERE user_id=?", (uid,)).fetchone()["c"]
    summs = conn.execute("SELECT COUNT(*) as c FROM summaries  WHERE user_id=?", (uid,)).fetchone()["c"]
    conn.close()
    return {"total_documents": docs, "total_questions": qa, "total_summaries": summs}


# ════════════════════════════════════════════════════════════
#  ADMIN ROUTES — Admin sees ALL users' data
# ════════════════════════════════════════════════════════════

@app.get("/admin/users")
def admin_list_users(admin=Depends(require_admin)):
    conn = get_db()
    rows = conn.execute("""
        SELECT u.id, u.full_name, u.email, u.is_admin, u.created_at,
               COUNT(DISTINCT d.id) as doc_count,
               COUNT(DISTINCT q.id) as qa_count
        FROM users u
        LEFT JOIN documents  d ON d.user_id = u.id
        LEFT JOIN qa_history q ON q.user_id = u.id
        GROUP BY u.id
        ORDER BY u.created_at DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/admin/documents")
def admin_list_all_documents(admin=Depends(require_admin)):
    """Admin sees ALL documents from ALL users."""
    conn = get_db()
    rows = conn.execute("""
        SELECT d.id, d.filename, d.word_count, d.uploaded_at,
               u.full_name, u.email
        FROM documents d
        JOIN users u ON u.id = d.user_id
        ORDER BY d.uploaded_at DESC
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/admin/qa")
def admin_list_all_qa(admin=Depends(require_admin)):
    """Admin sees ALL Q&A from ALL users."""
    conn = get_db()
    rows = conn.execute("""
        SELECT q.question, q.answer, q.created_at,
               u.full_name, u.email, d.filename
        FROM qa_history q
        JOIN users     u ON u.id = q.user_id
        JOIN documents d ON d.id = q.doc_id
        ORDER BY q.created_at DESC
        LIMIT 100
    """).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.get("/admin/stats")
def admin_stats(admin=Depends(require_admin)):
    conn = get_db()
    users = conn.execute("SELECT COUNT(*) as c FROM users").fetchone()["c"]
    docs  = conn.execute("SELECT COUNT(*) as c FROM documents").fetchone()["c"]
    qa    = conn.execute("SELECT COUNT(*) as c FROM qa_history").fetchone()["c"]
    summs = conn.execute("SELECT COUNT(*) as c FROM summaries").fetchone()["c"]
    conn.close()
    return {"total_users": users, "total_documents": docs,
            "total_questions": qa, "total_summaries": summs}


@app.put("/admin/make-admin/{user_id}")
def make_admin(user_id: str, admin=Depends(require_admin)):
    """Promote a user to admin."""
    conn = get_db()
    conn.execute("UPDATE users SET is_admin=1 WHERE id=?", (user_id,))
    conn.commit()
    conn.close()
    return {"message": "User promoted to admin."}


# Run: uvicorn main:app --reload --port 8001
