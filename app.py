# ============================================================
#  FILE: app.py
#  DocuMind v3.0 - Streamlit UI
#  Login: Email + Password
#  Admin: See ALL users' documents, Q&A, stats
# ============================================================

import streamlit as st
import requests

API_URL = "http://localhost:8001"

st.set_page_config(
    page_title="DocuMind – AI Knowledge Extraction",
    page_icon="🧠", layout="wide",
    initial_sidebar_state="expanded",
)

# ════════════════════════════════════════════════════════════
#  CSS
# ════════════════════════════════════════════════════════════
st.markdown("""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@300;400;600;700;800&display=swap');
html, body, [class*="css"] { font-family: 'Inter', sans-serif; }
.stApp { background: linear-gradient(135deg, #0f1117 0%, #1a1d2e 60%, #0f1117 100%); }

.hero-title {
    font-size: 3.5rem; font-weight: 800;
    background: linear-gradient(135deg, #667eea 0%, #764ba2 50%, #f093fb 100%);
    -webkit-background-clip: text; -webkit-text-fill-color: transparent;
    text-align: center; margin-bottom: 0.2rem;
}
.hero-sub { text-align:center; color:#8b949e; font-size:1.1rem; margin-bottom:1.5rem; }

.profile-card {
    background: linear-gradient(135deg,rgba(102,126,234,0.12),rgba(118,75,162,0.12));
    border: 1px solid rgba(102,126,234,0.3);
    border-radius: 14px; padding: 1rem 1.2rem; margin-bottom: 0.8rem;
}
.active-doc-card {
    background: linear-gradient(135deg,rgba(102,126,234,0.12),rgba(118,75,162,0.12));
    border: 1px solid rgba(102,126,234,0.35);
    border-radius: 12px; padding: 1rem 1.5rem; margin-bottom: 1.5rem;
}
.stat-card { background:rgba(255,255,255,0.04); border:1px solid rgba(102,126,234,0.2); border-radius:12px; padding:1rem; text-align:center; }
.stat-num  { font-size:2rem; font-weight:700; color:#667eea; }
.stat-lbl  { color:#8b949e; font-size:0.8rem; }

.admin-stat { background:rgba(240,147,251,0.08); border:1px solid rgba(240,147,251,0.25); border-radius:12px; padding:1rem; text-align:center; }
.admin-num  { font-size:2rem; font-weight:700; color:#f093fb; }

.q-bubble { background:rgba(240,147,251,0.08); border-left:4px solid #f093fb; border-radius:0 10px 10px 0; padding:0.8rem 1.2rem; margin:0.5rem 0; color:#c9d1d9; font-size:0.9rem; }
.a-box    { background:rgba(102,126,234,0.07); border-left:4px solid #667eea; border-radius:0 10px 10px 0; padding:1.2rem 1.5rem; margin:0.5rem 0 1rem; color:#e6edf3; line-height:1.75; }
.sum-box  { background:rgba(118,75,162,0.07); border-left:4px solid #764ba2; border-radius:0 10px 10px 0; padding:1.2rem 1.5rem; margin-top:1rem; color:#e6edf3; line-height:1.8; }
.kw-chip  { display:inline-block; background:linear-gradient(135deg,rgba(102,126,234,0.18),rgba(118,75,162,0.18)); border:1px solid rgba(102,126,234,0.4); border-radius:20px; padding:0.35rem 1rem; margin:0.3rem 0.2rem; font-size:0.85rem; color:#a5b4fc; font-weight:500; }

.stButton > button {
    background: linear-gradient(135deg, #667eea 0%, #764ba2 100%) !important;
    color:white !important; border:none !important;
    border-radius:8px !important; font-weight:600 !important;
}
[data-testid="stSidebar"] { background:rgba(15,17,23,0.95) !important; }
div[data-testid="stFileUploader"] > div {
    border:2px dashed rgba(102,126,234,0.4) !important; border-radius:12px !important;
}
.stTabs [aria-selected="true"] {
    background:linear-gradient(135deg,rgba(102,126,234,0.3),rgba(118,75,162,0.3)) !important;
    color:#e6edf3 !important; border-radius:8px;
}
.stTextInput > div > div > input {
    background:rgba(255,255,255,0.04) !important;
    border:1px solid rgba(255,255,255,0.1) !important;
    color:#e6edf3 !important; border-radius:8px !important;
}
hr { border-color:rgba(255,255,255,0.07) !important; }
</style>
""", unsafe_allow_html=True)


# ════════════════════════════════════════════════════════════
#  SESSION STATE
# ════════════════════════════════════════════════════════════
defaults = {
    "token": None, "full_name": None, "email": None, "is_admin": False,
    "selected_doc_id": None, "selected_doc_name": "",
    "last_summary": "", "last_keywords": [],
    "page": "app",   # "app" | "admin"
}
for k, v in defaults.items():
    if k not in st.session_state:
        st.session_state[k] = v


# ════════════════════════════════════════════════════════════
#  API HELPERS
# ════════════════════════════════════════════════════════════
def hdrs():
    return {"Authorization": f"Bearer {st.session_state.token}"}

def api_get(endpoint, auth=True):
    try:
        r = requests.get(f"{API_URL}{endpoint}", headers=hdrs() if auth else {}, timeout=10)
        if r.status_code == 401: do_logout(); return None
        return r.json() if r.ok else None
    except: return None

def api_post(endpoint, payload=None, files=None, auth=True):
    try:
        headers = hdrs() if auth else {}
        if files:
            r = requests.post(f"{API_URL}{endpoint}", files=files, headers=headers, timeout=30)
        else:
            r = requests.post(f"{API_URL}{endpoint}", json=payload, headers=headers, timeout=30)
        if r.status_code == 401 and auth:
            do_logout()
            return {"error": "Session expired. Please login again."}
        return r.json() if r.ok else {"error": r.json().get("detail", "Error occurred")}
    except requests.exceptions.ConnectionError:
        return {"error": "Cannot connect to backend. Is uvicorn running on port 8001?"}

def api_delete(endpoint):
    try:
        r = requests.delete(f"{API_URL}{endpoint}", headers=hdrs(), timeout=10)
        return r.ok
    except: return False

def do_logout():
    if st.session_state.token:
        try: requests.post(f"{API_URL}/auth/logout", headers=hdrs(), timeout=5)
        except: pass
    for k, v in defaults.items():
        st.session_state[k] = v
    st.rerun()

def get_docs():
    r = api_get("/documents")
    return r if isinstance(r, list) else []

def get_history(doc_id):
    r = api_get(f"/qa/history/{doc_id}")
    return r if isinstance(r, list) else []


# ════════════════════════════════════════════════════════════
#  AUTH PAGE
# ════════════════════════════════════════════════════════════
def show_auth_page():
    st.markdown('<div class="hero-title">🧠 DocuMind</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-sub">AI-Driven Intelligent Knowledge Extraction</div>', unsafe_allow_html=True)

    _, col, _ = st.columns([1.5, 3, 1.5])
    with col:
        tab_login, tab_reg = st.tabs(["🔐  Login", "📝  Register"])

        # ── LOGIN ───────────────────────────────────────────
        with tab_login:
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown("#### Welcome back!")
            st.caption("Enter your email and password to continue.")

            with st.form("login_form"):
                email    = st.text_input("📧 Email Address", placeholder="your@email.com")
                password = st.text_input("🔒 Password", type="password", placeholder="Enter your password")
                login_btn = st.form_submit_button("🔐 Login", use_container_width=True)

            if login_btn:
                if not email or not password:
                    st.error("Please fill in both fields.")
                else:
                    with st.spinner("Logging in..."):
                        result = api_post("/auth/login",
                                          {"email": email, "password": password},
                                          auth=False)
                    if "error" in result:
                        st.error(f"❌ {result['error']}")
                    else:
                        st.session_state.token     = result["token"]
                        st.session_state.full_name = result["full_name"]
                        st.session_state.email     = result["email"]
                        st.session_state.is_admin  = result["is_admin"]
                        st.success(result["message"])
                        st.rerun()

        # ── REGISTER ────────────────────────────────────────
        with tab_reg:
            st.markdown("<br>", unsafe_allow_html=True)
            st.markdown("#### Create your free account")
            st.caption("Your documents are private to your account only.")

            with st.form("reg_form"):
                full_name  = st.text_input("👤 Full Name",      placeholder="e.g. Reshma Nagle")
                reg_email  = st.text_input("📧 Email Address",  placeholder="your@email.com")
                reg_pass   = st.text_input("🔒 Password",       type="password", placeholder="Min 6 characters")
                reg_pass2  = st.text_input("🔒 Confirm Password", type="password", placeholder="Repeat password")
                reg_btn    = st.form_submit_button("📝 Create Account", use_container_width=True)

            if reg_btn:
                if not all([full_name, reg_email, reg_pass, reg_pass2]):
                    st.error("Please fill in all fields.")
                elif reg_pass != reg_pass2:
                    st.error("❌ Passwords do not match!")
                elif len(reg_pass) < 6:
                    st.error("❌ Password must be at least 6 characters.")
                elif "@" not in reg_email:
                    st.error("❌ Please enter a valid email address.")
                else:
                    with st.spinner("Creating account..."):
                        result = api_post("/auth/register",
                                          {"full_name": full_name, "email": reg_email, "password": reg_pass},
                                          auth=False)
                    if "error" in result:
                        st.error(f"❌ {result['error']}")
                    else:
                        st.success(f"✅ {result['message']} Please login now!")

    # Feature preview
    st.markdown("<br>", unsafe_allow_html=True)
    st.markdown("---")
    c1, c2, c3, c4 = st.columns(4)
    for col, icon, title, desc in [
        (c1, "🔐", "Secure Login",    "JWT auth. Password hashed. Your data is private."),
        (c2, "📄", "Private Docs",    "Each account has its own separate document space."),
        (c3, "💬", "AI Q&A",          "Ask questions powered by Groq LLaMA 3.3 AI."),
        (c4, "📋", "Smart Summaries", "3 styles: concise, detailed, bullet points."),
    ]:
       with col:
            st.markdown(
                f"""
                <div style="background:rgba(255,255,255,0.04);
                            border:1px solid rgba(102,126,234,0.2);
                            border-radius:14px;
                            padding:1.2rem;
                            text-align:center;">
                    
                    <div style="font-size:2rem">{icon}</div>
                    
                    <div style="color:#e6edf3;
                                font-weight:600;
                                font-size:0.9rem;
                                margin:0.4rem 0">
                        {title}
                    </div>
                    
                    <div style="color:#8b949e;font-size:0.8rem">
                        {desc}
                    </div>

                </div>
                """,
                unsafe_allow_html=True
            )

# ════════════════════════════════════════════════════════════
#  MAIN APP
# ════════════════════════════════════════════════════════════
def show_main_app():

    # ── SIDEBAR ────────────────────────────────────────────
    with st.sidebar:
        # Profile card
        st.markdown(f"""
            <div class="profile-card">
            <div style="font-size:2rem;text-align:center">{'⭐' if st.session_state.is_admin else '👤'}</div>
            <div style="text-align:center;color:#a5b4fc;font-weight:700">{st.session_state.full_name}</div>
            <div style="text-align:center;color:#8b949e;font-size:0.8rem">{st.session_state.email}</div>
            {'<div style="text-align:center;margin-top:0.3rem"><span style="background:rgba(240,147,251,0.2);color:#f093fb;font-size:0.75rem;padding:0.2rem 0.6rem;border-radius:10px;font-weight:600">ADMIN</span></div>' if st.session_state.is_admin else ""}
        </div>""", unsafe_allow_html=True)

        col1, col2 = st.columns(2)
        with col1:
            if st.session_state.is_admin:
                if st.button("⭐ Admin", use_container_width=True):
                    st.session_state.page = "admin"
                    st.rerun()
        with col2:
            if st.button("🚪 Logout", use_container_width=True):
                do_logout()

        st.markdown("---")

        # Upload
        st.markdown("### 📂 Upload Document")
        st.caption("PDF, DOCX, TXT")
        uploaded = st.file_uploader("f", type=["pdf","docx","txt"], label_visibility="collapsed")

        if uploaded:
            if st.button("⬆️ Upload & Process", use_container_width=True):
                with st.spinner("Uploading..."):
                    files  = {"file": (uploaded.name, uploaded.getvalue(), uploaded.type)}
                    result = api_post("/upload", files=files)
                if "error" in result:
                    st.error(result["error"])
                else:
                    st.success(f"✅ {result['word_count']:,} words saved!")
                    st.session_state.selected_doc_id   = result["doc_id"]
                    st.session_state.selected_doc_name = result["filename"]
                    st.session_state.last_summary      = ""
                    st.session_state.last_keywords     = []
                    st.rerun()

        st.markdown("---")
        st.markdown("### 📋 My Documents")

        docs = get_docs()
        if not docs:
            st.info("No documents yet.\nUpload one above!")
        else:
            for doc in docs:
                short     = doc["filename"][:20] + ("..." if len(doc["filename"]) > 20 else "")
                is_active = doc["id"] == st.session_state.selected_doc_id
                ca, cb = st.columns([5,1])
                with ca:
                    if st.button(f"{'▶ ' if is_active else '📄 '}{short}", key=f"s_{doc['id']}", use_container_width=True):
                        st.session_state.selected_doc_id   = doc["id"]
                        st.session_state.selected_doc_name = doc["filename"]
                        st.session_state.last_summary      = ""
                        st.session_state.last_keywords     = []
                        st.rerun()
                with cb:
                    if st.button("🗑", key=f"d_{doc['id']}"):
                        api_delete(f"/documents/{doc['id']}")
                        if st.session_state.selected_doc_id == doc["id"]:
                            st.session_state.selected_doc_id = None
                        st.rerun()

        st.markdown("---")
        st.markdown(f"<small style='color:#555;text-align:center;display:block'>DocuMind v3.0</small>", unsafe_allow_html=True)

    # ── MAIN CONTENT ───────────────────────────────────────
    st.markdown('<div class="hero-title">🧠 DocuMind</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-sub">AI-Driven Intelligent Knowledge Extraction</div>', unsafe_allow_html=True)

    if not st.session_state.selected_doc_id:
        # Stats
        stats = api_get("/stats")
        if stats:
            c1, c2, c3 = st.columns(3)
            for col, num, lbl in [
                (c1, stats.get("total_documents",0), "Your Documents"),
                (c2, stats.get("total_questions",0), "Questions Asked"),
                (c3, stats.get("total_summaries",0), "Summaries Made"),
            ]:
                with col:
                    st.markdown(f'<div class="stat-card"><div class="stat-num">{num}</div><div class="stat-lbl">{lbl}</div></div>', unsafe_allow_html=True)
            st.markdown("<br>", unsafe_allow_html=True)

        st.markdown(f"<div style='text-align:center;color:#8b949e;font-size:1.05rem'>👋 Welcome, <b style='color:#a5b4fc'>{st.session_state.full_name}</b>! Upload a document from the sidebar to begin.</div>", unsafe_allow_html=True)

    else:
        doc_id   = st.session_state.selected_doc_id
        doc_name = st.session_state.selected_doc_name

        st.markdown(f"""<div class="active-doc-card">
            <span style="font-size:1.5rem">📄</span>
            <span style="color:#a5b4fc;font-weight:600;font-size:1rem;margin-left:0.8rem">{doc_name}</span>
            <span style="color:#8b949e;font-size:0.8rem;margin-left:0.5rem">— Active Document</span>
        </div>""", unsafe_allow_html=True)

        tab_qa, tab_sum, tab_kw, tab_hist = st.tabs(["💬  Q&A Chat","📋  Summarize","🏷️  Keywords","📜  History"])

        with tab_qa:
            st.markdown("#### 💬 Ask Anything About Your Document")
            history = get_history(doc_id)
            for e in history:
                st.markdown(f'<div class="q-bubble">🙋 <b>You:</b> {e["question"]}</div>', unsafe_allow_html=True)
                st.markdown(f'<div class="a-box">🤖 <b>DocuMind:</b> {e["answer"]}</div>', unsafe_allow_html=True)

            with st.form("qa_form", clear_on_submit=True):
                question  = st.text_input("Q", placeholder="e.g. What is this document about?", label_visibility="collapsed")
                submitted = st.form_submit_button("Ask DocuMind ➤", use_container_width=True)

            if submitted and question.strip():
                with st.spinner("Thinking..."):
                    result = api_post("/qa", {"doc_id": doc_id, "question": question.strip()})
                if "error" in result:
                    st.error(result["error"])
                else:
                    st.rerun()

            if not history:
                st.markdown('<div style="color:#8b949e;text-align:center;padding:2rem">💡 Try: "What is this about?" | "List key points" | "What are the conclusions?"</div>', unsafe_allow_html=True)

        with tab_sum:
            st.markdown("#### 📋 Generate Summary")
            c1, c2 = st.columns([2,1])
            with c1:
                style = st.selectbox("Style", ["concise","detailed","bullet"],
                    format_func=lambda x:{"concise":"⚡ Concise","detailed":"📖 Detailed","bullet":"• Bullet Points"}[x])
            with c2:
                st.markdown("<br>", unsafe_allow_html=True)
                if st.button("Generate ✨", use_container_width=True):
                    with st.spinner("Summarizing..."):
                        result = api_post("/summarize", {"doc_id": doc_id, "style": style})
                    if "error" in result:
                        st.error(result["error"])
                    else:
                        st.session_state.last_summary = result["summary"]

            if st.session_state.last_summary:
                st.markdown(f'<div class="sum-box">{st.session_state.last_summary}</div>', unsafe_allow_html=True)
                st.download_button("💾 Download", data=st.session_state.last_summary,
                                   file_name=f"summary_{doc_name}.txt", use_container_width=True)

        with tab_kw:
            st.markdown("#### 🏷️ Extract Keywords")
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
                st.download_button("💾 Download", data="\n".join(st.session_state.last_keywords),
                                   file_name=f"keywords_{doc_name}.txt", use_container_width=True)

        with tab_hist:
            st.markdown("#### 📜 Q&A History")
            history = get_history(doc_id)
            if history:
                st.success(f"✅ {len(history)} question(s) saved in database")
                for i, e in enumerate(history, 1):
                    with st.expander(f"Q{i}: {e['question'][:55]}..."):
                        st.markdown(f"**🕐 Asked:** {e['created_at']}")
                        st.markdown(f"**🙋 Question:** {e['question']}")
                        st.markdown(f"**🤖 Answer:** {e['answer']}")
            else:
                st.info("No history yet. Ask some questions!")


# ════════════════════════════════════════════════════════════
#  ADMIN PANEL — See ALL users' data
# ════════════════════════════════════════════════════════════
def show_admin_panel():
    st.markdown('<div class="hero-title">⭐ Admin Panel</div>', unsafe_allow_html=True)
    st.markdown('<div class="hero-sub">Full visibility into all users and their data</div>', unsafe_allow_html=True)

    if st.button("← Back to App", use_container_width=False):
        st.session_state.page = "app"
        st.rerun()

    st.markdown("---")

    # Global stats
    stats = api_get("/admin/stats")
    if stats:
        c1, c2, c3, c4 = st.columns(4)
        for col, num, lbl in [
            (c1, stats["total_users"],     "Total Users"),
            (c2, stats["total_documents"], "Total Documents"),
            (c3, stats["total_questions"], "Total Q&A"),
            (c4, stats["total_summaries"], "Total Summaries"),
        ]:
            with col:
                st.markdown(f'<div class="admin-stat"><div class="admin-num">{num}</div><div style="color:#8b949e;font-size:0.8rem">{lbl}</div></div>', unsafe_allow_html=True)

    st.markdown("<br>", unsafe_allow_html=True)

    tab_users, tab_docs, tab_qa = st.tabs(["👥  All Users", "📄  All Documents", "💬  All Q&A"])

    # ── ALL USERS ──────────────────────────────────────────
    with tab_users:
        st.markdown("#### 👥 Registered Users")
        users = api_get("/admin/users")
        if users:
            for u in users:
                badge = "⭐ ADMIN" if u["is_admin"] else "👤 User"
                with st.expander(f"{badge} — {u['full_name']} | {u['email']}"):
                    c1, c2, c3 = st.columns(3)
                    c1.metric("Documents", u["doc_count"])
                    c2.metric("Questions",  u["qa_count"])
                    c3.markdown(f"**Joined:** {u['created_at'][:10]}")
        else:
            st.info("No users found.")

    # ── ALL DOCUMENTS ──────────────────────────────────────
    with tab_docs:
        st.markdown("#### 📄 All Documents (All Users)")
        docs = api_get("/admin/documents")
        if docs:
            for doc in docs:
                with st.expander(f"📄 {doc['filename']} — by {doc['full_name']} ({doc['email']})"):
                    c1, c2 = st.columns(2)
                    c1.markdown(f"**Words:** {doc['word_count']:,}")
                    c2.markdown(f"**Uploaded:** {doc['uploaded_at'][:16]}")
        else:
            st.info("No documents found.")

    # ── ALL Q&A ────────────────────────────────────────────
    with tab_qa:
        st.markdown("#### 💬 Recent Q&A (All Users)")
        qa_list = api_get("/admin/qa")
        if qa_list:
            for i, item in enumerate(qa_list, 1):
                with st.expander(f"Q{i}: {item['question'][:55]}... — {item['full_name']}"):
                    st.markdown(f"**👤 User:** {item['full_name']} ({item['email']})")
                    st.markdown(f"**📄 Document:** {item['filename']}")
                    st.markdown(f"**🕐 Time:** {item['created_at'][:16]}")
                    st.markdown(f"**🙋 Question:** {item['question']}")
                    st.markdown(f"**🤖 Answer:** {item['answer']}")
        else:
            st.info("No Q&A found.")


# ════════════════════════════════════════════════════════════
#  ROUTER
# ════════════════════════════════════════════════════════════
if not st.session_state.token:
    show_auth_page()
elif st.session_state.page == "admin" and st.session_state.is_admin:
    show_admin_panel()
else:
    show_main_app()

# Run: streamlit run app.py
