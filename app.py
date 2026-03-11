# ============================================================
#  FILE: app.py  (frontend)
#  DocuMind - Streamlit UI with DB-backed history
# ============================================================

import streamlit as st
import requests

API_URL = "http://localhost:8001"

st.set_page_config(
    page_title="DocuMind – AI Knowledge Extraction",
    page_icon="🧠",
    layout="wide",
    initial_sidebar_state="expanded",
)

st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background: linear-gradient(135deg, #0f1117 0%, #1a1d2e 60%, #0f1117 100%); }
.hero-title {
    font-size: 3.8rem; font-weight: 800;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    text-align: center; margin-bottom: 0.2rem;
}
.hero-sub { text-align: center; color: #8b949e; font-size: 1.15rem; margin-bottom: 2rem; }
.feature-card {
    background: rgba(255,255,255,0.04); border: 1px solid rgba(102,126,234,0.2);
    border-radius: 16px; padding: 2rem 1.5rem; text-align: center;
}
.active-doc-card {
    background: linear-gradient(135deg, rgba(102,126,234,0.12), rgba(118,75,162,0.12));
    border: 1px solid rgba(102,126,234,0.35); border-radius: 12px;
    padding: 1rem 1.5rem; margin-bottom: 1.5rem;
}
.question-bubble {
    background: rgba(240,147,251,0.08); border-left: 4px solid #f093fb;
    border-radius: 0 10px 10px 0; padding: 0.8rem 1.2rem;
    margin: 0.5rem 0; color: #c9d1d9; font-size: 0.9rem;
}
.answer-box {
    background: rgba(102,126,234,0.07); border-left: 4px solid #667eea;
    border-radius: 0 10px 10px 0; padding: 1.2rem 1.5rem;
    margin: 0.5rem 0 1rem 0; color: #e6edf3; line-height: 1.75;
}
.summary-box {
    background: rgba(118,75,162,0.07); border-left: 4px solid #764ba2;
    border-radius: 0 10px 10px 0; padding: 1.2rem 1.5rem;
    margin-top: 1rem; color: #e6edf3; line-height: 1.8;
}
.kw-chip {
    display: inline-block;
    background: linear-gradient(135deg, rgba(102,126,234,0.18), rgba(118,75,162,0.18));
    border: 1px solid rgba(102,126,234,0.4); border-radius: 20px;
    padding: 0.35rem 1rem; margin: 0.3rem 0.2rem; font-size: 0.85rem; color: #a5b4fc;
}
.stat-card {
    background: rgba(255,255,255,0.04); border: 1px solid rgba(102,126,234,0.25);
    border-radius: 12px; padding: 1rem; text-align: center;
}
.stat-num   { font-size: 2rem; font-weight: 700; color: #667eea; }
.stat-label { color: #8b949e; font-size: 0.8rem; }
.stButton > button {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
    color: white !important; border: none !important;
    border-radius: 8px !important; font-weight: 600 !important;
}
[data-testid="stSidebar"] { background: rgba(15,17,23,0.95) !important; }
div[data-testid="stFileUploader"] > div {
    border: 2px dashed rgba(102,126,234,0.4) !important;
    border-radius: 12px !important;
}
.stTabs [aria-selected="true"] {
    background: linear-gradient(135deg,rgba(102,126,234,0.3),rgba(118,75,162,0.3)) !important;
    color: #e6edf3 !important; border-radius: 8px;
}
.stTextInput > div > div > input {
    background: rgba(255,255,255,0.04) !important;
    border: 1px solid rgba(255,255,255,0.1) !important; color: #e6edf3 !important;
}
hr { border-color: rgba(255,255,255,0.07) !important; }
</style>
""", unsafe_allow_html=True)


# ── Session State ──────────────────────────────────────────
if "selected_doc_id"   not in st.session_state: st.session_state.selected_doc_id   = None
if "selected_doc_name" not in st.session_state: st.session_state.selected_doc_name = ""
if "last_summary"      not in st.session_state: st.session_state.last_summary      = ""
if "last_keywords"     not in st.session_state: st.session_state.last_keywords     = []


# ── API Helpers ────────────────────────────────────────────
def api_get(endpoint):
    try:
        r = requests.get(f"{API_URL}{endpoint}", timeout=10)
        return r.json() if r.ok else None
    except: return None

def api_post(endpoint, payload):
    try:
        r = requests.post(f"{API_URL}{endpoint}", json=payload, timeout=30)
        return r.json() if r.ok else {"error": r.json().get("detail", "Error")}
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot connect to backend. Is uvicorn running on port 8001?"}

def api_upload(file_obj):
    try:
        files = {"file": (file_obj.name, file_obj.getvalue(), file_obj.type)}
        r = requests.post(f"{API_URL}/upload", files=files, timeout=30)
        return r.json() if r.ok else {"error": r.json().get("detail", "Upload failed")}
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot connect to backend."}

def api_delete(doc_id):
    try: requests.delete(f"{API_URL}/documents/{doc_id}", timeout=10)
    except: pass

def get_documents():
    result = api_get("/documents")
    return result if isinstance(result, list) else None

def get_qa_history(doc_id):
    result = api_get(f"/qa/history/{doc_id}")
    return result if isinstance(result, list) else []

def get_stats():
    return api_get("/stats")


# ════════════════════════════════════════════════════════════
#  SIDEBAR
# ════════════════════════════════════════════════════════════
with st.sidebar:
    st.markdown("""
    <div style="text-align:center;padding:1rem 0 0.5rem">
        <span style="font-size:2.5rem">🧠</span><br>
        <span style="font-size:1.3rem;font-weight:700;background:linear-gradient(135deg,#667eea,#f093fb);
        -webkit-background-clip:text;-webkit-text-fill-color:transparent;">DocuMind</span>
    </div>""", unsafe_allow_html=True)
    st.markdown("---")

    st.markdown("### 📂 Upload Document")
    st.caption("Supported: PDF, DOCX, TXT")
    uploaded_file = st.file_uploader("Choose file", type=["pdf","docx","txt"], label_visibility="collapsed")

    if uploaded_file:
        if st.button("⬆️ Upload & Process", use_container_width=True):
            with st.spinner("Uploading..."):
                result = api_upload(uploaded_file)
            if "error" in result:
                st.error(result["error"])
            else:
                st.success(f"✅ Saved! {result['word_count']:,} words")
                st.session_state.selected_doc_id   = result["doc_id"]
                st.session_state.selected_doc_name = result["filename"]
                st.session_state.last_summary      = ""
                st.session_state.last_keywords     = []
                st.rerun()

    st.markdown("---")
    st.markdown("### 📋 My Documents")
    docs = get_documents()

    if docs is None:
        st.error("Backend not running!\nRun: uvicorn main:app --reload --port 8001")
    elif len(docs) == 0:
        st.info("No documents yet.")
    else:
        for doc in docs:
            short     = doc["filename"][:22] + ("..." if len(doc["filename"]) > 22 else "")
            is_active = doc["id"] == st.session_state.selected_doc_id
            col_a, col_b = st.columns([5,1])
            with col_a:
                if st.button(f"{'▶ ' if is_active else '📄 '}{short}", key=f"sel_{doc['id']}", use_container_width=True):
                    st.session_state.selected_doc_id   = doc["id"]
                    st.session_state.selected_doc_name = doc["filename"]
                    st.session_state.last_summary      = ""
                    st.session_state.last_keywords     = []
                    st.rerun()
            with col_b:
                if st.button("🗑", key=f"del_{doc['id']}"):
                    api_delete(doc["id"])
                    if st.session_state.selected_doc_id == doc["id"]:
                        st.session_state.selected_doc_id = None
                    st.rerun()

    st.markdown("---")
    st.markdown("<small style='color:#555;text-align:center;display:block'>DocuMind v2.0 | SQLite + Groq</small>", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════
#  MAIN AREA
# ════════════════════════════════════════════════════════════
st.markdown('<div class="hero-title">🧠 DocuMind</div>', unsafe_allow_html=True)
st.markdown('<div class="hero-sub">AI-Driven Intelligent Knowledge Extraction</div>', unsafe_allow_html=True)


# ── Landing ────────────────────────────────────────────────
if not st.session_state.selected_doc_id:
    st.markdown("---")

    # Stats from DB
    stats = get_stats()
    if stats:
        c1, c2, c3, c4 = st.columns(4)
        for col, num, label in [
            (c1, stats.get("total_documents",0),  "Documents Stored"),
            (c2, stats.get("total_questions",0),  "Questions Asked"),
            (c3, stats.get("total_summaries",0),  "Summaries Made"),
            (c4, stats.get("total_keywords",0),   "Keywords Found"),
        ]:
            with col:
                st.markdown(f"""<div class="stat-card">
                    <div class="stat-num">{num}</div>
                    <div class="stat-label">{label}</div>
                </div>""", unsafe_allow_html=True)
        st.markdown("<br>", unsafe_allow_html=True)

    c1, c2, c3 = st.columns(3)
    for col, icon, title, desc in [
        (c1, "📄", "Smart Upload",  "Upload PDF, DOCX or TXT. Text auto-extracted & saved to SQLite DB."),
        (c2, "💬", "AI Q&A Chat",   "Ask questions. All answers saved permanently in database."),
        (c3, "✨", "Summarize",     "Concise, detailed, or bullet summary — all stored in DB."),
    ]:
        with col:
            st.markdown(f"""<div class="feature-card">
                <div style="font-size:2.8rem">{icon}</div>
                <div style="color:#e6edf3;font-weight:600;margin:0.5rem 0">{title}</div>
                <div style="color:#8b949e;font-size:0.85rem">{desc}</div>
            </div>""", unsafe_allow_html=True)

    st.markdown("<br><div style='text-align:center;color:#8b949e'>👈 Upload a document from the sidebar</div>", unsafe_allow_html=True)


# ── Active Document ────────────────────────────────────────
else:
    doc_id   = st.session_state.selected_doc_id
    doc_name = st.session_state.selected_doc_name

    st.markdown(f"""<div class="active-doc-card">
        <span style="font-size:1.5rem">📄</span>
        <span style="color:#a5b4fc;font-weight:600;font-size:1rem;margin-left:0.8rem">{doc_name}</span>
        <span style="color:#8b949e;font-size:0.8rem;margin-left:0.5rem">— All data saved to SQLite database</span>
    </div>""", unsafe_allow_html=True)

    tab_qa, tab_summary, tab_keywords, tab_history = st.tabs([
        "💬  Q&A Chat", "📋  Summarize", "🏷️  Keywords", "📜  History"
    ])


    # ── TAB 1: Q&A ─────────────────────────────────────────
    with tab_qa:
        st.markdown("#### 💬 Ask Anything About Your Document")
        st.caption("Every question & answer is saved permanently in the database.")

        # Load history from DB
        qa_history = get_qa_history(doc_id)
        if qa_history:
            for entry in qa_history:
                st.markdown(f'<div class="question-bubble">🙋 <b>You:</b> {entry["question"]}</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="answer-box">🤖 <b>DocuMind:</b> {entry["answer"]}</div>', unsafe_allow_html=True)

        with st.form("qa_form", clear_on_submit=True):
            question  = st.text_input("Question", placeholder="e.g. What is this document about?", label_visibility="collapsed")
            submitted = st.form_submit_button("Ask DocuMind ➤", use_container_width=True)

        if submitted and question.strip():
            with st.spinner("Thinking..."):
                result = api_post("/qa", {"doc_id": doc_id, "question": question.strip()})
            if "error" in result:
                st.error(result["error"])
            else:
                st.rerun()

        if not qa_history:
            st.markdown("""<div style="color:#8b949e;text-align:center;padding:2rem;font-size:0.9rem">
            💡 Try: "What is this document about?" | "List key points" | "What recommendations are made?"
            </div>""", unsafe_allow_html=True)


    # ── TAB 2: SUMMARIZE ───────────────────────────────────
    with tab_summary:
        st.markdown("#### 📋 Generate Document Summary")
        st.caption("Summaries are saved in the database.")

        col1, col2 = st.columns([2,1])
        with col1:
            style = st.selectbox("Style", ["concise","detailed","bullet"],
                format_func=lambda x: {"concise":"⚡ Concise","detailed":"📖 Detailed","bullet":"• Bullet Points"}[x])
        with col2:
            st.markdown("<br>", unsafe_allow_html=True)
            gen = st.button("Generate ✨", use_container_width=True)

        if gen:
            with st.spinner("Summarizing..."):
                result = api_post("/summarize", {"doc_id": doc_id, "style": style})
            if "error" in result:
                st.error(result["error"])
            else:
                st.session_state.last_summary = result["summary"]

        if st.session_state.last_summary:
            st.markdown(f'<div class="summary-box">{st.session_state.last_summary}</div>', unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)
            st.download_button("💾 Download Summary", data=st.session_state.last_summary,
                               file_name=f"summary_{doc_name}.txt", mime="text/plain", use_container_width=True)
        else:
            st.markdown("""<div style="color:#8b949e;text-align:center;padding:2rem;font-size:0.9rem">
            Select a style and click Generate.</div>""", unsafe_allow_html=True)


    # ── TAB 3: KEYWORDS ────────────────────────────────────
    with tab_keywords:
        st.markdown("#### 🏷️ Extract Key Terms")
        st.caption("Keywords are saved in the database.")

        if st.button("🔍 Extract Keywords", use_container_width=True):
            with st.spinner("Extracting..."):
                result = api_post("/keywords", {"doc_id": doc_id})
            if "error" in result:
                st.error(result["error"])
            else:
                st.session_state.last_keywords = result["keywords"]

        if st.session_state.last_keywords:
            chips = "".join([f'<span class="kw-chip">🔑 {kw}</span>' for kw in st.session_state.last_keywords])
            st.markdown(f'<div style="margin:1rem 0">{chips}</div>', unsafe_allow_html=True)
            st.download_button("💾 Download Keywords", data="\n".join(st.session_state.last_keywords),
                               file_name=f"keywords_{doc_name}.txt", mime="text/plain", use_container_width=True)
        else:
            st.markdown("""<div style="color:#8b949e;text-align:center;padding:2rem;font-size:0.9rem">
            Click Extract Keywords to identify key terms.</div>""", unsafe_allow_html=True)


    # ── TAB 4: HISTORY (from DB) ───────────────────────────
    with tab_history:
        st.markdown("#### 📜 Complete Q&A History from Database")
        st.caption("All past questions and answers for this document.")

        history = get_qa_history(doc_id)
        if history:
            st.success(f"✅ {len(history)} question(s) found in database")
            for i, entry in enumerate(history, 1):
                with st.expander(f"Q{i}: {entry['question'][:60]}..."):
                    st.markdown(f"**🕐 Asked at:** {entry['created_at']}")
                    st.markdown(f"**🙋 Question:** {entry['question']}")
                    st.markdown(f"**🤖 Answer:** {entry['answer']}")
        else:
            st.info("No Q&A history yet for this document. Ask some questions first!")


# Run: streamlit run app.py