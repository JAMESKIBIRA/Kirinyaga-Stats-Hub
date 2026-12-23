import streamlit as st
import psycopg2
from psycopg2.extras import RealDictCursor
import html
import re
import hmac
import hashlib
import os
import io
import csv
import base64
import time
from contextlib import closing
from datetime import datetime, timezone, timedelta

# ---------------------------------------------------------------- 1. CONFIG
st.set_page_config(page_title="Kirinyaga Stats Hub", page_icon="✨",
                   layout="wide", initial_sidebar_state="auto")

EAT = timezone(timedelta(hours=3))
MAX_UPLOAD_MB = 15
PIN_ITERATIONS = 600_000
POST_COOLDOWN_SEC = 5

# --- Theme State ---
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False

dark_mode = st.sidebar.toggle("🌙 Dark Mode", value=st.session_state.dark_mode, key="dark_mode_toggle")
st.session_state.dark_mode = dark_mode

# --- Inject CSS based on Theme ---
if dark_mode:
    st.markdown("""
    <style>
        .stApp { background-color: #0E1117; color: #FAFAFA; }
        label { color: #FAFAFA !important; font-weight: 500 !important; }
        input, textarea {
            background-color: #262730 !important;
            color: #FAFAFA !important;
            border: 1px solid #4A90E2 !important;
            border-radius: 8px !important;
        }
        input::placeholder, textarea::placeholder { color: #a0aec0 !important; }
        .stButton>button, .stDownloadButton>button { 
            background-color: #262730 !important; 
            color: #FAFAFA !important; 
            border: 1px solid #4A90E2 !important; 
            border-radius: 12px; font-weight: 600; 
        }
        [data-testid="stSidebar"] .stButton>button { 
            width: 100%; border-radius: 8px; text-align: left; 
            padding: 10px 15px; margin-bottom: 5px; 
            background-color: #262730 !important; 
            color: #FAFAFA !important; 
        }
        button[kind="primaryFormSubmit"], button[kind="secondaryFormSubmit"] {
            background-color: #4A90E2 !important;
            color: white !important;
            border: none !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            padding: 8px 16px !important;
        }
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] { color: #FAFAFA !important; }
        [data-testid="stFileUploader"] {
            background-color: #262730 !important;
            border: 1px solid #4A90E2 !important;
            border-radius: 10px;
        }
        [data-testid="stFileUploaderDropzone"] { background-color: #1E1E1E !important; }
        [data-testid="stFileUploaderDropzone"] button { color: white !important; background-color: #4A90E2 !important; }
        [data-testid="stFileUploader"] span, [data-testid="stFileUploader"] small, [data-testid="stFileUploader"] p, [data-testid="stFileUploader"] div { color: #FAFAFA !important; }
        .forum-card { background: #262730; color: white; padding: 18px; border-radius: 16px; margin-bottom: 10px; border-left: 5px solid #4A90E2; }
        .reply-text { background: #1E1E1E; color: #FAFAFA; padding: 10px 15px; border-radius: 10px; margin-top: 8px; font-size: 14px; }
        .meta { color: #a0aec0; font-size: 12px; }
        .tt-card { background: #262730; color: white; border-radius: 14px; padding: 14px 16px; margin-bottom: 12px; border-left: 5px solid #cbd5e1; }
        .tt-today { border-left-color: #4A90E2; background: #1e3a8a; }
        .tt-day { font-weight: 700; font-size: 17px; margin-bottom: 4px; }
        .tt-slot { padding: 8px 0; border-top: 1px solid #4A5568; font-size: 15px; }
        .tt-time { color: #90cdf4; font-weight: 600; font-size: 13px; }
        .tt-off { color: #a0aec0; padding-top: 4px; }
        .tt-badge { background: #4A90E2; color: white; border-radius: 8px; padding: 1px 8px; font-size: 12px; margin-left: 8px; font-weight: 600; }
        .home-card-1 { background: linear-gradient(135deg, #1e3a8a 0%, #1e40af 100%); color: white; border-left: 5px solid #60a5fa; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        .home-card-2 { background: linear-gradient(135deg, #14532d 0%, #166534 100%); color: white; border-left: 5px solid #4ade80; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        .home-card-3 { background: linear-gradient(135deg, #831843 0%, #9d174d 100%); color: white; border-left: 5px solid #f472b6; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}

        [data-testid="stSidebar"] {
            background-color: #0E1117 !important;
            border-right: 1px solid #262730 !important;
        }
        [data-testid="stSidebar"] > div { background-color: #0E1117 !important; }
        [data-testid="stSidebar"] * { color: #FAFAFA !important; }
        [data-testid="stSidebar"] [data-testid="stExpander"] {
            background-color: #161B22 !important;
            border: 1px solid #30363D !important;
            border-radius: 10px !important;
        }
        [data-testid="stSidebar"] [data-testid="stExpander"] summary { color: #FAFAFA !important; font-weight: 600 !important; }
        [data-testid="stSidebar"] [data-testid="stExpander"] p,
        [data-testid="stSidebar"] [data-testid="stExpander"] label,
        [data-testid="stSidebar"] [data-testid="stExpander"] small,
        [data-testid="stSidebar"] [data-testid="stExpander"] span { color: #FAFAFA !important; }
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
        [data-testid="stSidebar"] small { color: #9CA3AF !important; }
        [data-testid="stSidebar"] input {
            background-color: #0D1117 !important;
            color: #FAFAFA !important;
            border: 1px solid #30363D !important;
        }

        /* --- DARK MODE ALERTS --- */
        [data-testid="stAlert"] {
            border-radius: 10px !important;
            border-width: 1px !important;
            border-style: solid !important;
        }
        [data-testid="stAlert"]:has(svg[title="Info"]),
        [data-testid="stAlert"][kind="info"] {
            background-color: #161B22 !important;
            border-color: #30363D !important;
        }
        [data-testid="stAlert"]:has(svg[title="Success"]),
        [data-testid="stAlert"][kind="success"] {
            background-color: #0F2419 !important;
            border-color: #166534 !important;
        }
        [data-testid="stAlert"]:has(svg[title="Success"]) *,
        [data-testid="stAlert"][kind="success"] * {
            color: #86EFAC !important;
            fill: #86EFAC !important;
        }
        [data-testid="stAlert"]:has(svg[title="Warning"]),
        [data-testid="stAlert"][kind="warning"] {
            background-color: #2D2305 !important;
            border-color: #854D0E !important;
        }
        [data-testid="stAlert"]:has(svg[title="Warning"]) *,
        [data-testid="stAlert"][kind="warning"] * {
            color: #FDE68A !important;
            fill: #FDE68A !important;
        }
        [data-testid="stAlert"]:has(svg[title="Error"]),
        [data-testid="stAlert"][kind="error"] {
            background-color: #2D1215 !important;
            border-color: #991B1B !important;
        }
        [data-testid="stAlert"]:has(svg[title="Error"]) *,
        [data-testid="stAlert"][kind="error"] * {
            color: #FCA5A5 !important;
            fill: #FCA5A5 !important;
        }
        [data-testid="stAlert"] *,
        [data-testid="stAlert"] p,
        [data-testid="stAlert"] span,
        [data-testid="stAlert"] div,
        [data-testid="stAlert"] svg {
            color: #93C5FD !important;
            fill: #93C5FD !important;
        }

        .user-badge-dark {
            background-color: #161B22;
            color: #FAFAFA !important;
            border: 1px solid #30363D;
            border-radius: 10px;
            padding: 12px 15px;
            margin-bottom: 8px;
            font-weight: 600;
            font-size: 15px;
        }
        .pm-notif-card {
            background: #1E293B;
            border-left: 5px solid #4A90E2;
            border-radius: 12px;
            padding: 14px 16px;
            margin-bottom: 10px;
        }
        .pm-notif-msg {
            background: #0F172A;
            color: #FAFAFA !important;
            padding: 10px 14px;
            border-radius: 8px;
            margin-top: 8px;
            font-size: 15px;
        }
    </style>
    """, unsafe_allow_html=True)
else:
    st.markdown("""
    <style>
        .stApp { background-color: #f8f9fa; }
        .stButton>button, .stDownloadButton>button { border-radius: 12px; font-weight: 600; border: 1px solid #e0e0e0; }
        [data-testid="stSidebar"] .stButton>button { width: 100%; border-radius: 8px; text-align: left; padding: 10px 15px; margin-bottom: 5px; background-color: white; }
        .forum-card { background: white; padding: 18px; border-radius: 16px; box-shadow: 0 4px 6px rgba(0,0,0,0.05); margin-bottom: 10px; border-left: 5px solid #4A90E2; }
        .reply-text { background: #f1f3f5; padding: 10px 15px; border-radius: 10px; margin-top: 8px; font-size: 14px; }
        .meta { color: #868e96; font-size: 12px; }
        .tt-card { background: white; border-radius: 14px; padding: 14px 16px; margin-bottom: 12px; border-left: 5px solid #cbd5e1; }
        .tt-today { border-left-color: #4A90E2; background: #eef5ff; }
        .tt-day { font-weight: 700; font-size: 17px; margin-bottom: 4px; }
        .tt-slot { padding: 8px 0; border-top: 1px solid #eef0f2; font-size: 15px; }
        .tt-time { color: #2f6fba; font-weight: 600; font-size: 13px; }
        .tt-off { color: #868e96; padding-top: 4px; }
        .tt-badge { background: #4A90E2; color: white; border-radius: 8px; padding: 1px 8px; font-size: 12px; margin-left: 8px; font-weight: 600; }
        .home-card-1 { background: linear-gradient(135deg, #e0f2fe 0%, #bae6fd 100%); border-left: 5px solid #0284c7; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        .home-card-2 { background: linear-gradient(135deg, #dcfce7 0%, #bbf7d0 100%); border-left: 5px solid #16a34a; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        .home-card-3 { background: linear-gradient(135deg, #fce7f3 0%, #fbcfe8 100%); border-left: 5px solid #db2777; padding: 20px; border-radius: 16px; margin-bottom: 15px; }
        #MainMenu {visibility: hidden;}
        footer {visibility: hidden;}
        .user-badge-light {
            background-color: #ecfdf5;
            color: #065f46 !important;
            border: 1px solid #a7f3d0;
            border-radius: 10px;
            padding: 12px 15px;
            margin-bottom: 8px;
            font-weight: 600;
            font-size: 15px;
        }
        .pm-notif-card {
            background: #f0f7ff;
            border-left: 5px solid #4A90E2;
            border-radius: 12px;
            padding: 14px 16px;
            margin-bottom: 10px;
        }
        .pm-notif-msg {
            background: #ffffff;
            color: #1e293b !important;
            padding: 10px 14px;
            border-radius: 8px;
            margin-top: 8px;
            font-size: 15px;
            border: 1px solid #dbeafe;
        }
    </style>
    """, unsafe_allow_html=True)

# ------------------------------------------------------------- 2. DATABASE
def db():
    try:
        url = st.secrets["DATABASE_URL"]
    except Exception:
        st.error("DATABASE_URL is missing from Streamlit Secrets.")
        st.stop()
    for attempt in range(3):
        try:
            return psycopg2.connect(url, connect_timeout=10)
        except psycopg2.OperationalError:
            if attempt == 2:
                st.error("⚠️ Database is waking up or temporarily unavailable. Please refresh in a few seconds.")
                st.stop()
            time.sleep(2)


def _fix(sql):
    return sql.replace("?", "%s").replace(" LIKE ", " ILIKE ")


def q(sql, params=()):
    try:
        with closing(db()) as conn:
            with conn.cursor(cursor_factory=RealDictCursor) as cur:
                cur.execute(_fix(sql), params)
                return cur.fetchall()
    except psycopg2.Error as e:
        st.error(f"Database read error: {e}")
        return []


def ex(sql, params=()):
    try:
        with closing(db()) as conn:
            with conn.cursor() as cur:
                cur.execute(_fix(sql), params)
            conn.commit()
        return True
    except psycopg2.Error as e:
        st.error(f"Database write error: {e}")
        return False


def norm_unit(s):
    s = re.sub(r"\s+", "", s.strip().upper())
    m = re.match(r"^([A-Z]{2,4})(\d{3,4})$", s)
    return f"{m.group(1)} {m.group(2)}" if m else s


def init_db():
    with closing(db()) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS notices (id SERIAL PRIMARY KEY, message TEXT, posted_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS resources (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, file_name TEXT, file_data BYTEA, uploader TEXT, uploaded_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS questions (id SERIAL PRIMARY KEY, name TEXT, question TEXT, reg_number TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS replies (id SERIAL PRIMARY KEY, question_id INTEGER, reply_name TEXT, reply TEXT, reg_number TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS students (id SERIAL PRIMARY KEY, name TEXT, reg_number TEXT UNIQUE, pin_hash TEXT, pin_salt TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat (id SERIAL PRIMARY KEY, name TEXT, reg_number TEXT, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS study_groups (id SERIAL PRIMARY KEY, unit_code TEXT, creator_name TEXT, creator_reg TEXT, meeting_spot TEXT, description TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS confessions (id SERIAL PRIMARY KEY, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS notifications (id SERIAL PRIMARY KEY, user_reg TEXT, message TEXT, is_read BOOLEAN DEFAULT FALSE, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS private_messages (id SERIAL PRIMARY KEY, sender_name TEXT, sender_reg TEXT, receiver_name TEXT, receiver_reg TEXT, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS lecture_bps (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, file_name TEXT, file_data BYTEA, is_image BOOLEAN DEFAULT FALSE, uploader TEXT, uploaded_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS attendance (id SERIAL PRIMARY KEY, reg_number TEXT, lecture_code TEXT, date TEXT, UNIQUE(reg_number, lecture_code, date))")
            cur.execute("CREATE TABLE IF NOT EXISTS saved_resources (id SERIAL PRIMARY KEY, user_reg TEXT, resource_type TEXT, resource_id INTEGER, saved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_reg, resource_type, resource_id))")
            cur.execute("CREATE TABLE IF NOT EXISTS student_profiles (id SERIAL PRIMARY KEY, reg_number TEXT UNIQUE, bio TEXT, github TEXT, linkedin TEXT, phone TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS personal_notes (id SERIAL PRIMARY KEY, reg_number TEXT, unit_code TEXT, title TEXT, note_text TEXT, is_done BOOLEAN DEFAULT FALSE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS exams (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, exam_date TIMESTAMP, location TEXT, created_by TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS course_progress (id SERIAL PRIMARY KEY, unit_code TEXT, week_number INTEGER, topic TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS group_chat (id SERIAL PRIMARY KEY, group_id INTEGER, name TEXT, reg_number TEXT, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS notif_prefs (id SERIAL PRIMARY KEY, reg_number TEXT UNIQUE, pm_enabled BOOLEAN DEFAULT TRUE, forum_enabled BOOLEAN DEFAULT TRUE, broadcast_enabled BOOLEAN DEFAULT TRUE)")
            cur.execute("CREATE TABLE IF NOT EXISTS timetable_lectures (id SERIAL PRIMARY KEY, day_name TEXT, time_str TEXT, unit_code TEXT, unit_name TEXT, venue TEXT, start_h INTEGER, start_m INTEGER)")
            # Indexes
            cur.execute("CREATE INDEX IF NOT EXISTS idx_students_reg ON students(reg_number)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_questions_reg ON questions(reg_number)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_replies_qid ON replies(question_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_reg ON notifications(user_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_pm_sender ON private_messages(sender_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_pm_receiver ON private_messages(receiver_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_saved_reg ON saved_resources(user_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notes_reg ON personal_notes(reg_number)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_group_chat_gid ON group_chat(group_id)")
        conn.commit()


init_db()


# ------------------------------------------------------------- 3. HELPERS
def safe(text):
    return html.escape(str(text)).replace("\n", "<br>")


def hash_pin(pin, salt_hex, iterations=PIN_ITERATIONS):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt_hex), iterations).hex()


def verify_pin(pin, salt_hex, stored_hash):
    new_hash = hash_pin(pin, salt_hex, PIN_ITERATIONS)
    if hmac.compare_digest(new_hash, stored_hash):
        return True, False
    old_hash = hash_pin(pin, salt_hex, 100_000)
    if hmac.compare_digest(old_hash, stored_hash):
        return True, True
    return False, False


def valid_pin(pin):
    return pin.isdigit() and 4 <= len(pin) <= 6


def norm_reg(s):
    return re.sub(r"\s+", "", s.strip().upper())


def mask_reg(reg):
    parts = reg.split("/")
    if len(parts) == 4:
        return f"{parts[0]}/{parts[1]}/•••••/{parts[3]}"
    return reg


def require_student():
    me = st.session_state.student
    if not me:
        st.info("🎓 Sign in from the sidebar (the » arrow, top-left) with your reg number and PIN.")
    return me


def go(page_name):
    st.session_state.page = page_name


def format_eat_time(dt_val):
    if dt_val is None:
        return ""
    if isinstance(dt_val, str):
        try:
            dt_val = datetime.fromisoformat(dt_val)
        except Exception:
            return dt_val
    if dt_val.tzinfo is None:
        dt_val = dt_val.replace(tzinfo=timezone.utc).astimezone(EAT)
    else:
        dt_val = dt_val.astimezone(EAT)
    return dt_val.strftime("%I:%M %p").lstrip("0")


def check_cooldown():
    last = st.session_state.get("last_post_ts", 0)
    if time.time() - last < POST_COOLDOWN_SEC:
        remaining = int(POST_COOLDOWN_SEC - (time.time() - last))
        st.warning(f"⏳ Slow down! Try again in {remaining}s.")
        return False
    st.session_state["last_post_ts"] = time.time()
    return True


def render_pdf_preview(file_bytes, file_name):
    if file_name.lower().endswith(".pdf"):
        b64 = base64.b64encode(file_bytes).decode("utf-8")
        pdf_display = f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="500" style="border:1px solid #444; border-radius:8px;" type="application/pdf"></iframe>'
        st.markdown(pdf_display, unsafe_allow_html=True)
    else:
        st.caption("Preview available for PDF files only — use Download for DOCX.")


TIMETABLE = {
    "Monday": [],
    "Tuesday": [
        ("7:00am - 10:00am", "STA 2243", "Fundamentals of Computer Interactive Stats", "LAB 1", 7, 0),
        ("10:00am - 1:00pm", "SPM 2302", "Linear Algebra II", "JSM 105", 10, 0),
    ],
    "Wednesday": [
        ("10:00am - 1:00pm", "SPM 2321", "Numerical Analysis I", "JSM 001", 10, 0),
        ("1:00pm - 4:00pm", "STA 2344", "Intro to Epidemiological Methods", "LH 19", 13, 0),
        ("4:00pm - 7:00pm", "STA 2342", "Calculus for Statistics III", "-", 16, 0),
    ],
    "Thursday": [],
    "Friday": [
        ("10:00am - 1:00pm", "STA 2240", "Probability and Statistics II", "JSM 101", 10, 0),
    ],
}


def get_timetable():
    rows = q("SELECT day_name, time_str, unit_code, unit_name, venue, start_h, start_m FROM timetable_lectures")
    if not rows:
        return TIMETABLE
    tt = {}
    for r in rows:
        tt.setdefault(r["day_name"], []).append(
            (r["time_str"], r["unit_code"], r["unit_name"], r["venue"], r["start_h"], r["start_m"])
        )
    return tt


def check_upcoming_lecture_alarm():
    now = datetime.now(EAT)
    today_name = now.strftime("%A")
    tt = get_timetable()
    slots = tt.get(today_name, [])
    for time_str, code, name, venue, start_h, start_m in slots:
        start_dt = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        diff = start_dt - now
        if timedelta(0) < diff <= timedelta(hours=1):
            mins, secs = divmod(int(diff.total_seconds()), 60)
            return {"code": code, "name": name, "venue": venue, "time_str": time_str, "mins": mins, "secs": secs}
    return None


def render_alarm_banner():
    alarm = check_upcoming_lecture_alarm()
    if not alarm:
        return
    venue_txt = alarm["venue"] if alarm["venue"] != "-" else "Venue TBC"
    st.markdown(f"""
    <div style='background: linear-gradient(135deg, #b91c1c 0%, #ef4444 100%);
                padding: 16px; border-radius: 14px; color: white; text-align: center;
                margin-bottom: 18px; border: 2px solid #fecaca;'>
        <h3>🚨 LECTURE STARTS IN {alarm['mins']} MIN {alarm['secs']} SEC!</h3>
        <p style='font-size: 17px; margin: 4px 0;'>
            <b>{alarm['code']}</b> · {alarm['name']} <br>
            🕒 {alarm['time_str']} &nbsp;|&nbsp; 📍 {venue_txt}
        </p>
    </div>
    """, unsafe_allow_html=True)
    st.components.v1.html("""
    <button onclick="playAlarm()" style="
        width: 100%; padding: 12px; background: #dc2626; color: white;
        border: none; border-radius: 10px; font-weight: 700; font-size: 16px;
        cursor: pointer; margin-bottom: 15px;">
        🔔 CLICK TO SOUND AUTO-ALARM
    </button>
    <script>
    function playAlarm() {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        let count = 0;
        const interval = setInterval(() => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = 'sawtooth';
            osc.frequency.value = 880;
            gain.gain.value = 0.3;
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.25);
            count++;
            if (count >= 6) clearInterval(interval);
        }, 350);
    }
    </script>
    """, height=60)


# --------------------------------------------------- 4. SESSION + SIDEBAR
for key, default in [("is_admin", False), ("student", None), ("page", "🏠 Home"),
                     ("admin_fails", 0), ("admin_locked_until", 0.0), ("pin_fails", 0),
                     ("last_post_ts", 0.0), ("search_term", "")]:
    if key not in st.session_state:
        st.session_state[key] = default

try:
    ADMIN_PASSWORD = st.secrets.get("ADMIN_PASSWORD", None)
except Exception:
    ADMIN_PASSWORD = None

me = st.session_state.student
unread_count = 0
if me:
    unread_count = q("SELECT COUNT(*) as c FROM notifications WHERE user_reg = ? AND is_read = FALSE", (me['reg'],))[0]['c']

notif_label = f"🔔 Notifications ({unread_count})" if unread_count > 0 else "🔔 Notifications"

PAGES = [
    "🏠 Home", "🎓 My Dashboard", "📅 Timetable", "📄 Lectures",
    "👥 Class Register", "📌 Notice Board", "📚 Resource Vault",
    "💬 Class Forum", "📖 Study Groups", "🕵️ Confessions",
    "🎓 GPA / CGPA Calculator", "📝 My Notes",
    notif_label, "⚡ Live Chat", "📊 Admin Analytics",
    "🧮 Timetable Editor", "🧹 Admin Cleanup"
]

with st.sidebar:
    title_color = "#FAFAFA" if dark_mode else "#1E293B"
    st.markdown(f"<h1 style='text-align: center; color:{title_color};'>✨ Stats Hub ✨</h1>", unsafe_allow_html=True)

    st.markdown("---")
    st.caption("🔍 **Quick Search**")
    global_search = st.text_input("Search everything", placeholder="STA 2240, CAT, notes...", key="global_search", label_visibility="collapsed")
    if global_search.strip():
        st.session_state.page = "🔍 Search Results"
        st.session_state["search_term"] = global_search.strip()
    st.markdown("---")

    if me:
        badge_cls = "user-badge-dark" if dark_mode else "user-badge-light"
        st.markdown(f"<div class='{badge_cls}'>🎓 {safe(me['name'])}</div>", unsafe_allow_html=True)
        if st.button("Sign out", key="btn_signout"):
            st.session_state.student = None
            st.rerun()
    else:
        with st.expander("🎓 Student sign-in"):
            si_reg = st.text_input("Registration Number", key="si_reg", placeholder="PA100/G/28530/25")
            si_pin = st.text_input("PIN (4-6 digits)", type="password", key="si_pin")
            st.caption("First time? Register on the Class Register page.")
            if st.button("Sign in", key="btn_signin"):
                row = q("SELECT * FROM students WHERE reg_number = ?", (norm_reg(si_reg),))
                if st.session_state.pin_fails >= 8:
                    st.error("Too many attempts. Reload later.")
                elif not row:
                    st.error("Reg number not in the register.")
                else:
                    s = row[0]
                    if not valid_pin(si_pin):
                        st.error("PIN must be 4 to 6 digits.")
                    elif not s["pin_hash"]:
                        salt = os.urandom(8).hex()
                        ex("UPDATE students SET pin_hash=?, pin_salt=? WHERE id=?",
                           (hash_pin(si_pin, salt), salt, s["id"]))
                        st.session_state.student = {"name": s["name"], "reg": s["reg_number"]}
                        st.rerun()
                    else:
                        ok, upgraded = verify_pin(si_pin, s["pin_salt"], s["pin_hash"])
                        if ok:
                            if upgraded:
                                ex("UPDATE students SET pin_hash=? WHERE id=?",
                                   (hash_pin(si_pin, s["pin_salt"]), s["id"]))
                            st.session_state.student = {"name": s["name"], "reg": s["reg_number"]}
                            st.session_state.pin_fails = 0
                            st.rerun()
                        else:
                            st.session_state.pin_fails += 1
                            st.error("Wrong PIN.")

    if not st.session_state.is_admin:
        with st.expander("🔐 Admin login"):
            if not ADMIN_PASSWORD:
                st.warning("Admin is disabled. Add ADMIN_PASSWORD to secrets.")
            else:
                password = st.text_input("Admin Password", type="password", key="admin_pw")
                if st.button("Login", key="btn_admin_login"):
                    if time.time() < st.session_state.admin_locked_until:
                        st.error("Locked for a few minutes.")
                    elif hmac.compare_digest(password.encode(), str(ADMIN_PASSWORD).encode()):
                        st.session_state.is_admin = True
                        st.session_state.admin_fails = 0
                        st.rerun()
                    else:
                        st.session_state.admin_fails += 1
                        if st.session_state.admin_fails >= 5:
                            st.session_state.admin_locked_until = time.time() + 300
                            st.session_state.admin_fails = 0
                        st.error("Incorrect password.")
    else:
        badge_cls = "user-badge-dark" if dark_mode else "user-badge-light"
        st.markdown(f"<div class='{badge_cls}'>👑 Admin mode</div>", unsafe_allow_html=True)
        if st.button("Logout", key="btn_admin_logout"):
            st.session_state.is_admin = False
            st.rerun()

    st.divider()
    for p in PAGES:
        if "Notifications" in p:
            if st.button(p, use_container_width=True, key="nav_notifications"):
                go("🔔 Notifications")
        else:
            if st.button(p, use_container_width=True, key=f"nav_{p}"):
                go(p)

page = st.session_state.page
is_admin = st.session_state.is_admin

if page in ("🏠 Home", "📅 Timetable"):
    render_alarm_banner()

# ------------------------------------------------------------------ HOME
if page == "🏠 Home":
    st.markdown("<h1 style='text-align: center;'>Welcome to the Kirinyaga Stats Hub! 📊</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; font-size: 18px;'>One place for BSc Statistics students at Kirinyaga University: timetable, notes, notices and class discussion. No more scrolling through WhatsApp.</p>", unsafe_allow_html=True)

    exam_date = datetime(2026, 12, 18, 8, 0, tzinfo=EAT)
    now = datetime.now(EAT)
    if exam_date > now:
        time_left = exam_date - now
        days = time_left.days
        hours, remainder = divmod(time_left.seconds, 3600)
        minutes, _ = divmod(remainder, 60)
        st.markdown(f"""
        <div style='background: linear-gradient(135deg, #dc2626 0%, #991b1b 100%); padding: 15px; border-radius: 12px; color: white; text-align: center; margin-bottom: 20px;'>
            <h3>⏳ Time left until Probability & Statistics II CAT:</h3>
            <h2>{days} Days, {hours} Hours, {minutes} Minutes</h2>
        </div>
        """, unsafe_allow_html=True)
    else:
        st.success("🎉 The CAT is here! Good luck!")

    # Next 3 upcoming exams
    st.subheader("📅 Upcoming Exams & CATs")
    upcoming = q("SELECT unit_code, title, exam_date, location FROM exams WHERE exam_date > NOW() ORDER BY exam_date ASC LIMIT 3")
    if not upcoming:
        st.info("No upcoming exams added yet. Admin can add them from Admin Analytics.")
    else:
        for e in upcoming:
            edt = e["exam_date"].astimezone(EAT) if e["exam_date"].tzinfo is None else e["exam_date"].astimezone(EAT)
            st.markdown(f"**{e['unit_code']}** · {e['title']} — 📅 {edt.strftime('%d %b %Y, %I:%M %p')} 📍 {e['location'] or 'TBC'}")

    st.divider()
    latest = q("SELECT message, posted_at FROM notices ORDER BY id DESC LIMIT 1")
    if latest:
        st.info(f"📌 Latest notice: {latest[0]['message']}")
    elif is_admin:
        st.success("👑 Welcome back, Admin.")
    else:
        st.info("👋 Welcome! Check the timetable or ask a question in the forum.")

    c1, c2, c3 = st.columns(3)
    with c1:
        st.markdown("<div class='home-card-1'><h3>📅 Timetable</h3><p>Daily classes, venues and times, with today highlighted.</p></div>", unsafe_allow_html=True)
        st.button("Open timetable", use_container_width=True, key="h1", on_click=go, args=("📅 Timetable",))
    with c2:
        st.markdown("<div class='home-card-2'><h3>📚 Resource Vault</h3><p>Download past papers, notes and modules shared by the class.</p></div>", unsafe_allow_html=True)
        st.button("Open vault", use_container_width=True, key="h2", on_click=go, args=("📚 Resource Vault",))
    with c3:
        st.markdown("<div class='home-card-3'><h3>💬 Class Forum</h3><p>Ask questions and help classmates with answers.</p></div>", unsafe_allow_html=True)
        st.button("Open forum", use_container_width=True, key="h3", on_click=go, args=("💬 Class Forum",))

    st.divider()
    st.subheader("🔗 Share the app")
    st.code("https://kirinyaga-stats-james.streamlit.app", language="text")

# ------------------------------------------------------------- GLOBAL SEARCH RESULTS
elif page == "🔍 Search Results":
    term = st.session_state.get("search_term", "")
    st.title(f"🔍 Search results for: **{term}**")
    if not term.strip():
        st.info("Type something in the Quick Search box on the sidebar.")
        st.stop()
    like = f"%{term}%"

    st.subheader("📌 Notices")
    res = q("SELECT message, posted_at FROM notices WHERE message LIKE ? ORDER BY id DESC LIMIT 10", (like,))
    if not res:
        st.caption("No matching notices.")
    for n in res:
        st.success(n["message"]); st.caption(n["posted_at"])

    st.subheader("📚 Resource Vault")
    res = q("SELECT id, unit_code, title, uploader FROM resources WHERE unit_code LIKE ? OR title LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res:
        st.caption("No matching resources.")
    for r in res:
        st.markdown(f"- **{r['unit_code']}** · {r['title']} (by {r['uploader'] or 'Unknown'})")

    st.subheader("📄 Lectures / BPs")
    res = q("SELECT id, unit_code, title, uploader, uploaded_at FROM lecture_bps WHERE unit_code LIKE ? OR title LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res:
        st.caption("No matching lectures/BPs.")
    for bp in res:
        st.markdown(f"- **{bp['unit_code']}** · {bp['title']} (by {bp['uploader'] or 'Unknown'})")

    st.subheader("💬 Class Forum")
    res = q("SELECT name, question, date FROM questions WHERE question LIKE ? OR name LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res:
        st.caption("No matching forum questions.")
    for qu in res:
        st.markdown(f"- **{qu['name']}** asked: {qu['question']}")

    st.subheader("📖 Study Groups")
    res = q("SELECT unit_code, meeting_spot, description FROM study_groups WHERE unit_code LIKE ? OR description LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res:
        st.caption("No matching study groups.")
    for g in res:
        st.markdown(f"- **{g['unit_code']}** · {g['meeting_spot']} — {g['description'] or ''}")

# ------------------------------------------------------------- TIMETABLE
elif page == "📅 Timetable":
    st.title("📅 Class Timetable")
    st.write("**Stage: Y2.S1 (August - December 2026/2027)**")
    today = datetime.now(EAT).strftime("%A")
    today_date = datetime.now(EAT).strftime("%Y-%m-%d")
    tt = get_timetable()

    for day, slots in tt.items():
        cls = "tt-card tt-today" if day == today else "tt-card"
        badge = "<span class='tt-badge'>Today</span>" if day == today else ""
        parts = [f"<div class='{cls}'><div class='tt-day'>{day}{badge}</div>"]
        if not slots:
            parts.append("<div class='tt-off'>No lectures 😴</div>")
        for slot in slots:
            time_str, code, name, venue = slot[0], slot[1], slot[2], slot[3]
            venue_txt = venue if venue != "-" else "Venue to be confirmed"
            parts.append(
                f"<div class='tt-slot'><div class='tt-time'>{time_str}</div>"
                f"<b>{code}</b> · {name}<br><span class='meta'>📍 {venue_txt}</span></div>"
            )
        parts.append("</div>")
        st.markdown("".join(parts), unsafe_allow_html=True)

        if day == today and slots and me:
            st.markdown("#### ✅ Attendance check for today")
            for slot in slots:
                code = slot[1]
                already = q("SELECT id FROM attendance WHERE reg_number=? AND lecture_code=? AND date=?",
                            (me['reg'], code, today_date))
                if already:
                    st.success(f"You marked attendance for **{code}** today ✅")
                else:
                    if st.button(f"🙋 I'm attending {code}", key=f"att_{code}"):
                        ex("INSERT INTO attendance (reg_number, lecture_code, date) VALUES (?,?,?)",
                           (me['reg'], code, today_date))
                        st.rerun()
                count = q("SELECT COUNT(*) as c FROM attendance WHERE lecture_code=? AND date=?", (code, today_date))[0]['c']
                st.caption(f"👥 {count} classmate(s) marked attending {code} today")

    st.divider()
    st.subheader("🔔 Automatic Background Lecture Alarm")
    st.caption("Turn this on so your browser notifies and beeps you 1 hour before any lecture, even while this tab is in the background.")
    st.components.v1.html("""
    <button id="notifBtn" style="
        width: 100%; padding: 12px; background: #2563eb; color: white;
        border: none; border-radius: 10px; font-weight: 700; font-size: 16px;
        cursor: pointer; margin-bottom: 10px;">
        🔔 Enable Background Alarm + Browser Notifications
    </button>
    <div id="notifStatus" style="color: #9CA3AF; font-size: 13px;"></div>
    <script>
    const timetable = {
        0: [],
        1: [],
        2: [
            { code: "STA 2243", name: "Fundamentals of Computer Interactive Stats", venue: "LAB 1", h: 7, m: 0 },
            { code: "SPM 2302", name: "Linear Algebra II", venue: "JSM 105", h: 10, m: 0 }
        ],
        3: [
            { code: "SPM 2321", name: "Numerical Analysis I", venue: "JSM 001", h: 10, m: 0 },
            { code: "STA 2344", name: "Intro to Epidemiological Methods", venue: "LH 19", h: 13, m: 0 },
            { code: "STA 2342", name: "Calculus for Statistics III", venue: "TBC", h: 16, m: 0 }
        ],
        4: [],
        5: [
            { code: "STA 2240", name: "Probability and Statistics II", venue: "JSM 101", h: 10, m: 0 }
        ],
        6: []
    };

    function beep() {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        let count = 0;
        const interval = setInterval(() => {
            const osc = ctx.createOscillator();
            const gain = ctx.createGain();
            osc.type = 'sawtooth';
            osc.frequency.value = 880;
            gain.gain.value = 0.3;
            osc.connect(gain);
            gain.connect(ctx.destination);
            osc.start();
            osc.stop(ctx.currentTime + 0.25);
            count++;
            if (count >= 6) clearInterval(interval);
        }, 350);
    }

    function checkAlarm() {
        const now = new Date();
        const day = now.getDay();
        const slots = timetable[day] || [];
        for (const s of slots) {
            const start = new Date(now);
            start.setHours(s.h, s.m, 0, 0);
            const diffMin = (start - now) / 60000;
            if (diffMin > 0 && diffMin <= 60) {
                const msg = `🚨 ${s.code} · ${s.name} starts in ${Math.round(diffMin)} min at ${s.venue}`;
                if (Notification.permission === "granted") {
                    new Notification("Kirinyaga Stats Hub — Lecture Alarm", { body: msg });
                }
                beep();
                document.getElementById("notifStatus").innerText = msg;
                return;
            }
        }
        document.getElementById("notifStatus").innerText = "No lecture within the next 60 minutes.";
    }

    document.getElementById("notifBtn").onclick = function() {
        if ("Notification" in window) {
            Notification.requestPermission().then(perm => {
                document.getElementById("notifStatus").innerText = "Notifications: " + perm + ". Background alarm active while this tab stays open.";
                if (perm === "granted") {
                    beep();
                    checkAlarm();
                }
            });
        } else {
            document.getElementById("notifStatus").innerText = "Browser does not support notifications — sound alarm will still work while tab is open.";
        }
        setInterval(checkAlarm, 60000);
    };
    </script>
    """, height=160)

    # Course Progress Tracker
    st.divider()
    st.subheader("🎯 Course Progress Tracker")
    prog = q("SELECT unit_code, week_number, topic, updated_at FROM course_progress ORDER BY unit_code, week_number")
    if not prog:
        st.info("No progress recorded yet.")
    else:
        for p in prog:
            st.markdown(f"- **{p['unit_code']}** — Week {p['week_number']}: {p['topic']} *(updated {p['updated_at'].strftime('%d %b %Y')})*")

# ------------------------------------------------------------- LECTURES
elif page == "📄 Lectures":
    st.title("📄 Lectures — BPs & Wallpapers")
    st.write("Upload permits of **BPs (wallpapers)** and lecture materials shared by the class.")

    with st.expander("➕ Upload a BP / Wallpaper / Lecture Permit"):
        if require_student():
            with st.form("upload_bp", clear_on_submit=True):
                unit_code = st.text_input("Unit code / Title tag", placeholder="STA 2344 or General")
                title = st.text_input("Title", placeholder="CAT 1 Wallpaper / Notes BP")
                up = st.file_uploader("File (Images for Wallpapers, or PDF/DOCX for BP permits)",
                                      type=["png", "jpg", "jpeg", "pdf", "docx"])
                if st.form_submit_button("Save BP 💾"):
                    if not (unit_code.strip() and title.strip() and up):
                        st.error("Fill in every field and choose a file.")
                    else:
                        data = up.read()
                        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                            st.error(f"File is too large. The limit is {MAX_UPLOAD_MB} MB.")
                        else:
                            is_img = up.name.lower().endswith((".png", ".jpg", ".jpeg"))
                            ex("INSERT INTO lecture_bps (unit_code, title, file_name, file_data, is_image, uploader, uploaded_at) VALUES (?,?,?,?,?,?,?)",
                               (norm_unit(unit_code), title.strip()[:120], up.name, data, is_img,
                                me["name"], datetime.now(EAT).strftime("%d %b %Y %I:%M %p")))
                            st.success("BP saved successfully 🎉")
                            st.rerun()

    st.divider()
    units = [r["unit_code"] for r in q("SELECT DISTINCT unit_code FROM lecture_bps ORDER BY unit_code")]
    f1, f2 = st.columns(2)
    unit_filter = f1.selectbox("Unit", ["All units"] + units, key="bp_unit_filter")
    text_filter = f2.text_input("Search title", key="bp_text_filter")

    sql = "SELECT id, unit_code, title, file_name, is_image, uploader, uploaded_at FROM lecture_bps WHERE 1=1"
    params = []
    if unit_filter != "All units":
        sql += " AND unit_code = ?"; params.append(unit_filter)
    if text_filter.strip():
        sql += " AND title LIKE ?"; params.append(f"%{text_filter.strip()}%")
    bps = q(sql + " ORDER BY id DESC", tuple(params))

    if not bps:
        st.info("No BPs or wallpapers here yet. Upload the first one.")
    for bp in bps:
        with st.container(border=True):
            st.markdown(f"**{bp['unit_code']}** · {bp['title']}")
            st.caption(f"Shared by {bp['uploader'] or 'Unknown'} on {bp['uploaded_at']}")
            blob = bytes(q("SELECT file_data FROM lecture_bps WHERE id=?", (bp["id"],))[0]["file_data"])
            if bp["is_image"]:
                st.image(blob, caption=bp["title"], use_container_width=True)
                dcol, acol = st.columns([2, 1])
                with dcol:
                    st.download_button(
                        "⬇️ Download Wallpaper",
                        data=blob,
                        file_name=bp["file_name"],
                        mime="image/jpeg" if bp["file_name"].lower().endswith((".jpg", ".jpeg")) else "image/png",
                        key=f"dl_bp_{bp['id']}",
                    )
                with acol:
                    if is_admin and st.button("🗑️ Delete Wallpaper", key=f"del_bp_{bp['id']}"):
                        ex("DELETE FROM lecture_bps WHERE id=?", (bp["id"],))
                        st.rerun()
            else:
                a, b, c = st.columns([2, 1, 1])
                with a:
                    mime = ("application/pdf" if bp["file_name"].lower().endswith(".pdf")
                            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                    st.download_button("⬇️ Download BP Permit", data=blob, file_name=bp["file_name"], mime=mime, key=f"dl_bp_{bp['id']}")
                with b:
                    if st.button("👁️ Preview", key=f"prev_bp_{bp['id']}"):
                        st.session_state[f"show_bp_{bp['id']}"] = not st.session_state.get(f"show_bp_{bp['id']}", False)
                with c:
                    if is_admin and st.button("🗑️ Delete BP", key=f"del_bp_{bp['id']}"):
                        ex("DELETE FROM lecture_bps WHERE id=?", (bp["id"],))
                        st.rerun()
                if st.session_state.get(f"show_bp_{bp['id']}"):
                    render_pdf_preview(blob, bp["file_name"])
            if me:
                saved = q("SELECT id FROM saved_resources WHERE user_reg=? AND resource_type='lecture_bp' AND resource_id=?",
                          (me['reg'], bp['id']))
                if saved:
                    if st.button("⭐ Saved", key=f"unsave_bp_{bp['id']}"):
                        ex("DELETE FROM saved_resources WHERE user_reg=? AND resource_type='lecture_bp' AND resource_id=?",
                           (me['reg'], bp['id']))
                        st.rerun()
                else:
                    if st.button("☆ Save", key=f"save_bp_{bp['id']}"):
                        ex("INSERT INTO saved_resources (user_reg, resource_type, resource_id) VALUES (?,?,?)",
                           (me['reg'], 'lecture_bp', bp['id']))
                        st.rerun()

# -------------------------------------------------------- CLASS REGISTER
elif page == "👥 Class Register":
    st.title("👥 Class Register")
    st.write("Official list of students in the BSc Statistics class.")

    with st.expander("➕ Add yourself to the register"):
        with st.form("self_register", clear_on_submit=True):
            n = st.text_input("Full name")
            r = st.text_input("Registration number", placeholder="PA100/G/28530/25")
            p = st.text_input("Choose a PIN (4-6 digits)", type="password",
                              help="You will use it to sign in and post. Keep it private.")
            if st.form_submit_button("Join the register"):
                reg = norm_reg(r)
                if not (n.strip() and reg):
                    st.error("Enter your name and reg number.")
                elif not re.match(r"^[A-Z0-9]+/[A-Z]/\d+/\d{2}$", reg):
                    st.error("Reg number format looks wrong. Example: PA100/G/28530/25")
                elif not valid_pin(p):
                    st.error("PIN must be 4 to 6 digits.")
                else:
                    salt = os.urandom(8).hex()
                    try:
                        ex("INSERT INTO students (name, reg_number, pin_hash, pin_salt) VALUES (?,?,?,?)",
                           (n.strip().upper()[:80], reg, hash_pin(p, salt), salt))
                        st.success("You're in! Sign in from the sidebar to post.")
                    except psycopg2.IntegrityError:
                        st.error("That reg number is already registered.")

    total = q("SELECT COUNT(*) AS n FROM students")[0]["n"]
    st.markdown(f"### 🎓 Total registered students: **{total}**")
    search = st.text_input("🔍 Search by name or reg number:", key="search_student")
    if search:
        like = f"%{search.strip()}%"
        students = q("SELECT id, name, reg_number FROM students WHERE name LIKE ? OR reg_number LIKE ? ORDER BY name", (like, like))
    else:
        students = q("SELECT id, name, reg_number FROM students ORDER BY name")

    st.divider()
    if not students:
        st.warning(f"No student matches '{search}'.") if search else st.info("The register is empty. Be the first to join.")
    for s in students:
        if is_admin:
            c1, c2, c3, c4 = st.columns([4, 4, 1, 1])
            c1.write(s["name"]); c2.write(s["reg_number"])
            if c3.button("🔑", key=f"pin_{s['id']}", help="Reset PIN"):
                ex("UPDATE students SET pin_hash=NULL, pin_salt=NULL WHERE id=?", (s["id"],))
                st.toast("PIN reset. The student sets a new one on next sign-in.")
            if c4.button("🗑️", key=f"del_student_{s['id']}", help="Remove student"):
                ex("DELETE FROM students WHERE id=?", (s["id"],))
                st.rerun()
        else:
            st.write(f"{s['name']} · {mask_reg(s['reg_number'])}")

# ----------------------------------------------------------- NOTICE BOARD
elif page == "📌 Notice Board":
    st.title("📌 Notice Board")
    if is_admin:
        with st.form("post_notice", clear_on_submit=True):
            text = st.text_area("Post a notice 📢")
            if st.form_submit_button("Post notice 🚀"):
                if text.strip():
                    ex("INSERT INTO notices (message, posted_at) VALUES (?, ?)",
                       (text.strip()[:1000], datetime.now(EAT).strftime("%d %b %Y")))
                    st.rerun()
                else:
                    st.warning("Write something first.")
        st.divider()

    notices = q("SELECT id, message, posted_at FROM notices ORDER BY id DESC")
    if not notices:
        st.info("No notices yet.")
    for n in notices:
        c1, c2 = st.columns([6, 1]) if is_admin else (st.container(), None)
        with c1:
            st.success(n["message"])
            if n["posted_at"]:
                st.caption(n["posted_at"])
        if is_admin and c2.button("🗑️", key=f"del_notice_{n['id']}"):
            ex("DELETE FROM notices WHERE id=?", (n["id"],))
            st.rerun()

# --------------------------------------------------------- RESOURCE VAULT
elif page == "📚 Resource Vault":
    st.title("📚 Resource Vault")
    st.write("Past papers, notes and modules shared by the class.")

    with st.expander("➕ Upload a resource"):
        if require_student():
            with st.form("upload_res", clear_on_submit=True):
                unit_code = st.text_input("Unit code", placeholder="STA 2344")
                title = st.text_input("Title", placeholder="CAT 1 2026")
                up = st.file_uploader("File (PDF or DOCX)", type=["pdf", "docx"])
                if st.form_submit_button("Save to vault 💾"):
                    if not (unit_code.strip() and title.strip() and up):
                        st.error("Fill in every field and choose a file.")
                    else:
                        data = up.read()
                        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                            st.error(f"File is too large. The limit is {MAX_UPLOAD_MB} MB.")
                        else:
                            ex("INSERT INTO resources (unit_code, title, file_name, file_data, uploader, uploaded_at) VALUES (?,?,?,?,?,?)",
                               (norm_unit(unit_code), title.strip()[:120], up.name, data,
                                me["name"], datetime.now(EAT).strftime("%d %b %Y")))
                            st.success("Saved to the vault 🎉")
                            st.rerun()

    st.divider()
    units = [r["unit_code"] for r in q("SELECT DISTINCT unit_code FROM resources ORDER BY unit_code")]
    f1, f2 = st.columns(2)
    unit_filter = f1.selectbox("Unit", ["All units"] + units)
    text_filter = f2.text_input("Search title")

    sql = "SELECT id, unit_code, title, file_name, uploader, uploaded_at FROM resources WHERE 1=1"
    params = []
    if unit_filter != "All units":
        sql += " AND unit_code = ?"; params.append(unit_filter)
    if text_filter.strip():
        sql += " AND title LIKE ?"; params.append(f"%{text_filter.strip()}%")
    resources = q(sql + " ORDER BY id DESC", tuple(params))

    if not resources:
        st.info("Nothing here yet. Upload the first resource.")
    for r in resources:
        with st.container(border=True):
            st.markdown(f"**{r['unit_code']}** · {r['title']}")
            st.caption(f"Shared by {r['uploader'] or 'Unknown'}" + (f" on {r['uploaded_at']}" if r['uploaded_at'] else ""))
            a, b, c = st.columns([2, 1, 1])
            blob = None
            if st.session_state.get(f"prep_{r['id']}") or st.session_state.get(f"show_res_{r['id']}"):
                blob = bytes(q("SELECT file_data FROM resources WHERE id=?", (r["id"],))[0]["file_data"])
            with a:
                if blob:
                    mime = ("application/pdf" if r["file_name"].lower().endswith(".pdf")
                            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                    st.download_button("⬇️ Download", data=blob, file_name=r["file_name"], mime=mime, key=f"dl_{r['id']}")
                elif st.button("📄 Get file", key=f"get_{r['id']}"):
                    st.session_state[f"prep_{r['id']}"] = True
                    st.rerun()
            with b:
                if st.button("👁️ Preview", key=f"prev_res_{r['id']}"):
                    st.session_state[f"show_res_{r['id']}"] = not st.session_state.get(f"show_res_{r['id']}", False)
                    st.rerun()
            with c:
                if me:
                    saved = q("SELECT id FROM saved_resources WHERE user_reg=? AND resource_type='resource' AND resource_id=?",
                              (me['reg'], r['id']))
                    if saved:
                        if st.button("⭐ Saved", key=f"unsave_res_{r['id']}"):
                            ex("DELETE FROM saved_resources WHERE user_reg=? AND resource_type='resource' AND resource_id=?",
                               (me['reg'], r['id']))
                            st.rerun()
                    else:
                        if st.button("☆ Save", key=f"save_res_{r['id']}"):
                            ex("INSERT INTO saved_resources (user_reg, resource_type, resource_id) VALUES (?,?,?)",
                               (me['reg'], 'resource', r['id']))
                            st.rerun()
            if st.session_state.get(f"show_res_{r['id']}") and blob:
                render_pdf_preview(blob, r["file_name"])
            if is_admin and st.button("🗑️ Delete", key=f"del_res_{r['id']}"):
                ex("DELETE FROM resources WHERE id=?", (r["id"],))
                st.rerun()

# ------------------------------------------------------------ CLASS FORUM
elif page == "💬 Class Forum":
    st.title("💬 Class Q&A Forum")
    st.write("Ask questions, share answers, and help the squad out. 🤝")

    if is_admin:
        confirm = st.checkbox("I want to delete ALL questions and replies", key="confirm_clear")
        if st.button("🗑️ Clear all", key="btn_clear_all", disabled=not confirm):
            ex("DELETE FROM replies"); ex("DELETE FROM questions"); st.rerun()

    st.divider()
    if require_student():
        with st.form("post_q", clear_on_submit=True):
            q_text = st.text_area("What's your question?", placeholder="Type here...")
            if st.form_submit_button("Post question 🚀"):
                if q_text.strip() and check_cooldown():
                    ex("INSERT INTO questions (name, question, reg_number) VALUES (?,?,?)",
                       (me["name"], q_text.strip()[:2000], me["reg"]))
                    st.rerun()
                elif not q_text.strip():
                    st.warning("Write your question first.")

    st.divider()
    limit = st.session_state.get("q_limit", 15)
    questions = q("SELECT id, name, question, date FROM questions ORDER BY id DESC LIMIT ?", (limit + 1,))
    has_more = len(questions) > limit
    if not questions:
        st.info("No questions yet. Ask the first one! 👀")

    for ques in questions[:limit]:
        st.markdown(
            f"<div class='forum-card'>🗣️ <b>{safe(ques['name'])}</b> asked:"
            f"<br>{safe(ques['question'])}"
            f"<div class='meta'>{str(ques['date'])[:10]}</div></div>",
            unsafe_allow_html=True)
        for rep in q("SELECT reply_name, reply FROM replies WHERE question_id=? ORDER BY id", (ques["id"],)):
            st.markdown(f"<div class='reply-text'>↳ 💬 <b>{safe(rep['reply_name'])}</b>: {safe(rep['reply'])}</div>",
                        unsafe_allow_html=True)

        with st.expander("Reply 👇"):
            if me:
                with st.form(f"reply_form_{ques['id']}", clear_on_submit=True):
                    r_text = st.text_area("Your reply", key=f"r_text_{ques['id']}")
                    if st.form_submit_button("Reply 💬"):
                        if r_text.strip() and check_cooldown():
                            ex("INSERT INTO replies (question_id, reply_name, reply, reg_number) VALUES (?,?,?,?)",
                               (ques["id"], me["name"], r_text.strip()[:2000], me["reg"]))
                            q_owner = q("SELECT reg_number FROM questions WHERE id=?", (ques["id"],))
                            if q_owner and q_owner[0]['reg_number'] != me['reg']:
                                notif_msg = f"{me['name']} replied to your question: '{ques['question'][:30]}...'"
                                ex("INSERT INTO notifications (user_reg, message) VALUES (?, ?)",
                                   (q_owner[0]['reg_number'], notif_msg))
                            st.rerun()
                        elif not r_text.strip():
                            st.warning("Write a reply first.")
            else:
                st.caption("Sign in from the sidebar to reply.")
            if is_admin and st.button("🗑️ Delete question", key=f"del_q_{ques['id']}"):
                ex("DELETE FROM replies WHERE question_id=?", (ques["id"],))
                ex("DELETE FROM questions WHERE id=?", (ques["id"],))
                st.rerun()

    if has_more and st.button("Load more", key="q_more"):
        st.session_state.q_limit = limit + 15
        st.rerun()

# --------------------------------------------------------- STUDY GROUPS
elif page == "📖 Study Groups":
    st.title("📖 Study Group Finder")
    st.write("Find classmates to study with, or create your own group!")
    if require_student():
        with st.expander("➕ Create a Study Group"):
            with st.form("create_group", clear_on_submit=True):
                unit = st.text_input("Unit Code (e.g., STA 2344)")
                spot = st.text_input("Meeting Spot (e.g., Library 2nd Floor)")
                desc = st.text_area("What are you studying?")
                if st.form_submit_button("Post Group 🚀"):
                    if unit.strip() and spot.strip():
                        ex("INSERT INTO study_groups (unit_code, creator_name, creator_reg, meeting_spot, description) VALUES (?,?,?,?,?)",
                           (norm_unit(unit), me["name"], me["reg"], spot.strip()[:100], desc.strip()[:200]))
                        st.success("Study group posted!")
                        st.rerun()
                    else:
                        st.error("Unit code and meeting spot are required.")

    st.divider()
    groups = q("SELECT id, unit_code, creator_name, meeting_spot, description, date FROM study_groups ORDER BY id DESC")
    if not groups:
        st.info("No study groups yet. Be the first to create one!")
    for g in groups:
        with st.container(border=True):
            st.markdown(f"### {g['unit_code']}")
            st.write(f"**Where:** {g['meeting_spot']}")
            if g['description']:
                st.write(f"**Details:** {g['description']}")
            st.caption(f"Created by {g['creator_name']} on {str(g['date'])[:10]}")
            if is_admin:
                if st.button("🗑️ Delete Group", key=f"del_group_{g['id']}"):
                    ex("DELETE FROM study_groups WHERE id=?", (g['id'],))
                    st.rerun()

            # Mini Chat per group
            with st.expander("💬 Group Mini Chat"):
                chats = q("SELECT name, message, date FROM group_chat WHERE group_id=? ORDER BY id ASC", (g['id'],))
                if not chats:
                    st.caption("No messages in this group yet.")
                for ch in chats:
                    st.markdown(f"<div class='reply-text'><b>{safe(ch['name'])}</b>: {safe(ch['message'])} <span class='meta'>{format_eat_time(ch['date'])}</span></div>",
                                unsafe_allow_html=True)
                if me:
                    with st.form(f"grp_chat_{g['id']}", clear_on_submit=True):
                        gmsg = st.text_input("Message group", placeholder="Say something...", key=f"gmsg_{g['id']}")
                        if st.form_submit_button("Send 💬"):
                            if gmsg.strip():
                                ex("INSERT INTO group_chat (group_id, name, reg_number, message, date) VALUES (?,?,?,?,?)",
                                   (g['id'], me['name'], me['reg'], gmsg.strip()[:500], datetime.now(EAT)))
                                st.rerun()
                else:
                    st.caption("Sign in to chat in this group.")

# ---------------------------------------------------- ANONYMOUS CONFESSIONS
elif page == "🕵️ Confessions":
    st.title("🕵️ Anonymous Confessions")
    st.write("A safe space to ask sensitive questions, vent, or share advice. No names, no judgment. 🤫")
    if require_student():
        with st.form("post_confession", clear_on_submit=True):
            text = st.text_area("What's on your mind?")
            if st.form_submit_button("Post Anonymously 🚀"):
                if text.strip() and check_cooldown():
                    ex("INSERT INTO confessions (message) VALUES (?)", (text.strip()[:1000],))
                    st.success("Posted anonymously!")
                    st.rerun()
                elif not text.strip():
                    st.warning("Write something first.")
    st.divider()
    confs = q("SELECT id, message, date FROM confessions ORDER BY id DESC")
    if not confs:
        st.info("No confessions yet. The room is silent... 👀")
    for c in confs:
        with st.container(border=True):
            st.markdown("🤫 **Anonymous**")
            st.write(c['message'])
            st.caption(f"Posted on {str(c['date'])[:10]}")
            if is_admin and st.button("🗑️ Delete", key=f"del_conf_{c['id']}"):
                ex("DELETE FROM confessions WHERE id=?", (c['id'],))
                st.rerun()

# ---------------------------------------------------- GPA / CGPA CALCULATOR
elif page == "🎓 GPA / CGPA Calculator":
    st.title("🎓 Anonymous GPA / CGPA Calculator")
    st.info("🔒 100% Private — nothing is saved to the database. Only you see your GPA/CGPA.")
    st.caption("Grade points: A = 4.0, B = 3.0, C = 2.0, D = 1.0, E = 0.0")

    if "gpa_rows" not in st.session_state:
        st.session_state.gpa_rows = [{"code": "", "credits": 3, "grade": "A"}]

    st.subheader("Current Semester Courses")
    total_points = 0.0
    total_credits = 0

    for i, row in enumerate(st.session_state.gpa_rows):
        cols = st.columns([3, 2, 2])
        code = cols[0].text_input(f"Course {i+1} code", value=row["code"], key=f"gpa_code_{i}")
        credits = cols[1].number_input(f"Credits {i+1}", min_value=1, max_value=10, value=row["credits"], key=f"gpa_cred_{i}")
        grade = cols[2].selectbox(f"Grade {i+1}", ["A", "B", "C", "D", "E"], index=["A", "B", "C", "D", "E"].index(row["grade"]), key=f"gpa_grade_{i}")

        st.session_state.gpa_rows[i] = {"code": code, "credits": credits, "grade": grade}
        gp = {"A": 4.0, "B": 3.0, "C": 2.0, "D": 1.0, "E": 0.0}[grade]
        total_points += gp * credits
        total_credits += credits

    if st.button("➕ Add another course"):
        st.session_state.gpa_rows.append({"code": "", "credits": 3, "grade": "A"})
        st.rerun()

    if total_credits > 0:
        gpa = total_points / total_credits
        st.success(f"### Your Semester GPA: **{gpa:.2f}** ({total_credits} credits)")

    st.divider()
    st.subheader("Cumulative CGPA (Optional)")
    prev_credits = st.number_input("Previous total credits completed", min_value=0, value=0, step=1)
    prev_points = st.number_input("Previous total grade points (Credits × GP sum)", min_value=0.0, value=0.0, step=0.1)
    if st.button("Compute CGPA"):
        if prev_credits + total_credits > 0:
            cgpa = (prev_points + total_points) / (prev_credits + total_credits)
            st.success(f"### Your CGPA: **{cgpa:.2f}** (total credits: {prev_credits + total_credits})")
        else:
            st.warning("Enter previous credits or add current courses first.")

    if st.button("🔄 Reset Calculator", key="gpa_reset"):
        st.session_state.gpa_rows = [{"code": "", "credits": 3, "grade": "A"}]
        st.rerun()

# ---------------------------------------------------- PERSONAL NOTES / TO-DO
elif page == "📝 My Notes":
    if not me:
        st.warning("Please sign in to view your private notes.")
        st.stop()
    st.title("📝 My Personal Study Notes & To-Do")
    st.caption("🔒 Only you can see your notes. They are tied to your reg number.")

    with st.form("add_note", clear_on_submit=True):
        col1, col2, col3 = st.columns([2, 3, 2])
        n_unit = col1.text_input("Unit code", placeholder="STA 2240")
        n_title = col2.text_input("Title", placeholder="Revise Chapter 3")
        n_text = col3.text_input("Details / Note", placeholder="Read pages 45-60")
        if st.form_submit_button("Save Note 💾"):
            if n_unit.strip() and n_title.strip() and n_text.strip():
                ex("INSERT INTO personal_notes (reg_number, unit_code, title, note_text) VALUES (?,?,?,?)",
                   (me['reg'], norm_unit(n_unit), n_title.strip()[:120], n_text.strip()[:500]))
                st.success("Note saved!")
                st.rerun()
            else:
                st.warning("Fill in all fields.")

    st.divider()
    notes = q("SELECT id, unit_code, title, note_text, is_done, created_at FROM personal_notes WHERE reg_number=? ORDER BY id DESC", (me['reg'],))
    if not notes:
        st.info("You have no notes yet. Add your first one above!")
    for note in notes:
        c1, c2 = st.columns([5, 1])
        status = "✅" if note["is_done"] else "⬜"
        c1.markdown(f"{status} **{note['unit_code']}** · {note['title']} — {note['note_text']}")
        c1.caption(f"Added {note['created_at'].strftime('%d %b %Y %I:%M %p')}")
        if c2.button("✔️" if not note["is_done"] else "↩️", key=f"toggle_note_{note['id']}"):
            ex("UPDATE personal_notes SET is_done = NOT is_done WHERE id=?", (note['id'],))
            st.rerun()
        if c2.button("🗑️", key=f"del_note_{note['id']}"):
            ex("DELETE FROM personal_notes WHERE id=?", (note['id'],))
            st.rerun()

# ------------------------------------------------------- NOTIFICATIONS
elif page == "🔔 Notifications":
    st.title("🔔 Notifications")
    st.write("Your recent activity alerts and private messages.")
    if not me:
        st.warning("Please sign in to view your notifications.")
        st.stop()

    my_notifs = q("SELECT id, message, date, is_read, pm_id, reply_to_text FROM notifications WHERE user_reg = ? ORDER BY id DESC", (me['reg'],))
    if not my_notifs:
        st.info("You have no notifications yet.")
    else:
        if st.button("Mark all as read ✅"):
            ex("UPDATE notifications SET is_read = TRUE WHERE user_reg = ?", (me['reg'],))
            st.rerun()

        for n in my_notifs:
            msg = n['message'] or ""
            unread_dot = "🔵" if not n['is_read'] else "⚪"
            pm_id = n.get('pm_id')
            reply_to_text = n.get('reply_to_text') or ""

            if pm_id:
                pm = q("SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, date FROM private_messages WHERE id = ?", (pm_id,))
                if pm:
                    p = pm[0]
                    is_received = p['receiver_reg'] == me['reg']
                    other_name = p['sender_name'] if is_received else p['receiver_name']
                    other_reg = p['sender_reg'] if is_received else p['receiver_reg']
                    pm_time = format_eat_time(p['date'])

                    if reply_to_text:
                        st.markdown(f"""
                        <div class='pm-notif-card'>
                            <div>{unread_dot} <b>💬 {safe(other_name)} replied to you</b></div>
                            <div class='meta' style='margin-top:4px;'>↳ Replying to: <i>"{safe(reply_to_text[:80])}"</i></div>
                            <div class='pm-notif-msg'>{safe(p['message'])}</div>
                            <div class='meta'>🕒 {pm_time}</div>
                        </div>
                        """, unsafe_allow_html=True)
                    else:
                        st.markdown(f"""
                        <div class='pm-notif-card'>
                            <div>{unread_dot} <b>🔒 Private Message from {safe(p['sender_name'])}</b></div>
                            <div class='pm-notif-msg'>{safe(p['message'])}</div>
                            <div class='meta'>🕒 {pm_time}</div>
                        </div>
                        """, unsafe_allow_html=True)

                    context_preview = p['message'][:70] + ("..." if len(p['message']) > 70 else "")
                    with st.form(f"notif_reply_{n['id']}", clear_on_submit=True):
                        st.caption(f"↳ Replying to **{other_name}**: \"{context_preview}\"")
                        reply_text = st.text_input("Reply privately", placeholder=f"Reply to {other_name}...", key=f"nr_{n['id']}")
                        if st.form_submit_button("Send Reply 🔒"):
                            if reply_text.strip() and check_cooldown():
                                ex(
                                    "INSERT INTO private_messages (sender_name, sender_reg, receiver_name, receiver_reg, message, date) "
                                    "VALUES (?,?,?,?,?,?)",
                                    (me["name"], me["reg"], other_name, other_reg, reply_text.strip()[:500], datetime.now(EAT)),
                                )
                                new_pm = q("SELECT id FROM private_messages WHERE sender_reg=? AND receiver_reg=? ORDER BY id DESC LIMIT 1",
                                           (me["reg"], other_reg))
                                new_pm_id = new_pm[0]['id'] if new_pm else None
                                ex(
                                    "INSERT INTO notifications (user_reg, message, date, pm_id, reply_to_text) VALUES (?,?,?,?,?)",
                                    (other_reg, f"{me['name']} replied to your private message.", datetime.now(EAT), new_pm_id, p['message'][:200]),
                                )
                                st.rerun()
                            elif not reply_text.strip():
                                st.warning("Write a reply first.")
                else:
                    with st.container(border=True):
                        st.write(f"{unread_dot} **{msg}**")
                        st.caption("Original message no longer available.")
            else:
                with st.container(border=True):
                    if not n['is_read']:
                        st.markdown(f"🔵 **{msg}**")
                    else:
                        st.write(f"⚪ {msg}")
                    st.caption(f"Received on {n['date'].strftime('%Y-%m-%d %I:%M %p')}")

# -------------------------------------------------------------- LIVE CHAT
elif page == "⚡ Live Chat":
    st.title("⚡ Live Chat Room")
    st.write("Chat with the class (AM) or send private messages (PM).")
    if is_admin and st.button("🗑️ Clear AM chat history", type="primary", key="btn_clear_chat"):
        ex("DELETE FROM chat")
        st.rerun()
    st.divider()
    tab_am, tab_pm = st.tabs(["📢 AM (All Members)", "🔒 PM (Private Messages)"])

    with tab_am:
        st.subheader("📢 All Members Chat (AM)")
        try:
            @st.fragment(run_every="5s")
            def show_messages():
                rows = q("SELECT name, reg_number, message, date FROM (SELECT * FROM chat ORDER BY id DESC LIMIT 50) AS t ORDER BY id")
                if not rows:
                    st.info("No messages yet. Say hi 👋")
                for m in rows:
                    st.markdown(
                        f"<div class='reply-text'><b>{safe(m['name'])}</b>: {safe(m['message'])}"
                        f"<div class='meta'>{format_eat_time(m['date'])}</div></div>",
                        unsafe_allow_html=True)
            show_messages()
        except Exception:
            rows = q("SELECT name, reg_number, message, date FROM (SELECT * FROM chat ORDER BY id DESC LIMIT 50) AS t ORDER BY id")
            if not rows:
                st.info("No messages yet. Say hi 👋")
            for m in rows:
                st.markdown(
                    f"<div class='reply-text'><b>{safe(m['name'])}</b>: {safe(m['message'])}"
                    f"<div class='meta'>{format_eat_time(m['date'])}</div></div>",
                    unsafe_allow_html=True)
            st.caption("🔄 Refresh to see new messages.")

        if me:
            with st.form("send_chat", clear_on_submit=True):
                msg = st.text_input("Message to everyone", placeholder="Type a message...")
                if st.form_submit_button("Send 🚀"):
                    if msg.strip() and check_cooldown():
                        ex("INSERT INTO chat (name, reg_number, message, date) VALUES (?,?,?,?)",
                           (me["name"], me["reg"], msg.strip()[:500], datetime.now(EAT)))
                        st.rerun()
                    elif not msg.strip():
                        st.warning("Type a message first.")
        elif is_admin:
            with st.form("send_chat_admin", clear_on_submit=True):
                msg = st.text_input("Message to everyone (Admin)", placeholder="Type a message...")
                if st.form_submit_button("Send 🚀"):
                    if msg.strip() and check_cooldown():
                        ex("INSERT INTO chat (name, reg_number, message, date) VALUES (?,?,?,?)",
                           ("ADMIN", "ADMIN", msg.strip()[:500], datetime.now(EAT)))
                        st.rerun()
                    elif not msg.strip():
                        st.warning("Type a message first.")
        else:
            st.info("Sign in from the sidebar to join the class chat.")

    with tab_pm:
        st.subheader("🔒 Private Messages (PM)")
        if not me and not is_admin:
            st.info("Sign in from the sidebar to send and view private messages.")
        else:
            sender = me if me else {"name": "Admin", "reg": "ADMIN"}
            students = q("SELECT name, reg_number FROM students WHERE reg_number != ? ORDER BY name", (sender["reg"],))
            if not students:
                st.info("No other students registered yet.")
            else:
                options = [f"{s['name']} ({s['reg_number']})" for s in students]
                choice = st.selectbox("Message who?", options, key="pm_recipient")
                idx = options.index(choice)
                target_name = students[idx]["name"]
                target_reg = students[idx]["reg_number"]
                pm_rows = q(
                    "SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, date "
                    "FROM private_messages "
                    "WHERE (sender_reg = ? AND receiver_reg = ?) OR (sender_reg = ? AND receiver_reg = ?) "
                    "ORDER BY id ASC",
                    (sender["reg"], target_reg, target_reg, sender["reg"]),
                )
                if not pm_rows:
                    st.info("No private messages with this student yet. Start the conversation 👇")
                for pm in pm_rows:
                    mine = pm["sender_reg"] == sender["reg"]
                    who = "🟢 You" if mine else f"🔵 {safe(pm['sender_name'])}"
                    st.markdown(
                        f"<div class='reply-text'><b>{who}</b>: {safe(pm['message'])}"
                        f"<div class='meta'>{format_eat_time(pm['date'])}</div></div>",
                        unsafe_allow_html=True,
                    )
                with st.form("send_pm", clear_on_submit=True):
                    pm_text = st.text_input("Private message", placeholder=f"Message {target_name} privately...")
                    if st.form_submit_button("Send PM 🔒"):
                        if pm_text.strip() and check_cooldown():
                            ex("INSERT INTO private_messages (sender_name, sender_reg, receiver_name, receiver_reg, message, date) VALUES (?,?,?,?,?,?)",
                               (sender["name"], sender["reg"], target_name, target_reg, pm_text.strip()[:500], datetime.now(EAT)))
                            new_pm = q("SELECT id FROM private_messages WHERE sender_reg=? AND receiver_reg=? ORDER BY id DESC LIMIT 1",
                                       (sender["reg"], target_reg))
                            new_pm_id = new_pm[0]['id'] if new_pm else None
                            ex("INSERT INTO notifications (user_reg, message, date, pm_id) VALUES (?, ?, ?, ?)",
                               (target_reg, f"{sender['name']} sent you a private message.", datetime.now(EAT), new_pm_id))
                            ex("INSERT INTO notifications (user_reg, message, date, pm_id) VALUES (?, ?, ?, ?)",
                               (sender["reg"], f"You sent a private message to {target_name}.", datetime.now(EAT), new_pm_id))
                            st.rerun()
                        elif not pm_text.strip():
                            st.warning("Type a message first.")

# ------------------------------------------------------- STUDENT DASHBOARD
elif page == "🎓 My Dashboard":
    if not me:
        st.warning("Please sign in from the sidebar to view your dashboard.")
        st.stop()
    st.markdown(f"<h1>Welcome back, {me['name'].split()[0]}! 👋</h1>", unsafe_allow_html=True)
    st.write("Here is a summary of your activity on the Stats Hub.")

    my_questions = q("SELECT COUNT(*) as c FROM questions WHERE reg_number = ?", (me['reg'],))[0]['c']
    my_groups = q("SELECT COUNT(*) as c FROM study_groups WHERE creator_reg = ?", (me['reg'],))[0]['c']
    my_resources = q("SELECT COUNT(*) as c FROM resources WHERE uploader = ?", (me['name'],))[0]['c']
    saved_count = q("SELECT COUNT(*) as c FROM saved_resources WHERE user_reg = ?", (me['reg'],))[0]['c']

    st.divider()
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Questions Asked", my_questions)
    col2.metric("Study Groups Created", my_groups)
    col3.metric("Resources Uploaded", my_resources)
    col4.metric("Saved Resources ⭐", saved_count)
    st.divider()

    st.subheader("📝 Your Recent Questions")
    my_q_list = q("SELECT id, question, date FROM questions WHERE reg_number = ? ORDER BY id DESC LIMIT 3", (me['reg'],))
    if not my_q_list:
        st.info("You haven't asked any questions yet. Go to the Class Forum to ask your first one!")
    else:
        for q_item in my_q_list:
            st.markdown(f"**You asked:** {q_item['question']}")
            st.caption(f"On {str(q_item['date'])[:10]}")
            replies = q("SELECT COUNT(*) as c FROM replies WHERE question_id = ?", (q_item['id'],))[0]['c']
            if replies > 0:
                st.success(f"💬 You have {replies} reply/replies on this question!")
            else:
                st.warning("No replies yet. Hang tight!")

    st.divider()
    st.subheader("⭐ Your Saved Resources")
    saved = q("SELECT resource_type, resource_id FROM saved_resources WHERE user_reg = ? ORDER BY id DESC", (me['reg'],))
    if not saved:
        st.info("You haven't saved any resources yet. Click ☆ Save on any resource or BP.")
    for s in saved:
        if s["resource_type"] == "resource":
            item = q("SELECT unit_code, title FROM resources WHERE id = ?", (s["resource_id"],))
            if item:
                st.markdown(f"- 📚 **{item[0]['unit_code']}** · {item[0]['title']} *(Resource Vault)*")
        elif s["resource_type"] == "lecture_bp":
            item = q("SELECT unit_code, title FROM lecture_bps WHERE id = ?", (s["resource_id"],))
            if item:
                st.markdown(f"- 📄 **{item[0]['unit_code']}** · {item[0]['title']} *(Lectures / BPs)*")

# ------------------------------------------------------- ADMIN ANALYTICS
elif page == "📊 Admin Analytics":
    if not is_admin:
        st.error("⛔ Access Denied. You must be an Admin to view this page.")
        st.stop()

    st.title("📊 Admin Analytics Dashboard")
    st.write("Welcome, Admin. Here is the current health of the Kirinyaga Stats Hub.")

    total_students = q("SELECT COUNT(*) as c FROM students")[0]['c']
    total_questions = q("SELECT COUNT(*) as c FROM questions")[0]['c']
    total_replies = q("SELECT COUNT(*) as c FROM replies")[0]['c']
    total_resources = q("SELECT COUNT(*) as c FROM resources")[0]['c']
    total_groups = q("SELECT COUNT(*) as c FROM study_groups")[0]['c']
    total_messages = q("SELECT COUNT(*) as c FROM chat")[0]['c']

    col1, col2, col3 = st.columns(3)
    col1.metric("Total Registered Students", total_students)
    col2.metric("Total Forum Questions", total_questions)
    col3.metric("Total Forum Replies", total_replies)
    col4, col5, col6 = st.columns(3)
    col4.metric("Total Resources Uploaded", total_resources)
    col5.metric("Active Study Groups", total_groups)
    col6.metric("Total Chat Messages", total_messages)

    st.divider()
    st.subheader("📣 Broadcast a Notification")
    with st.form("broadcast_form", clear_on_submit=True):
        target = st.text_input("Target reg number (blank = send to ALL students)")
        broadcast_msg = st.text_area("Broadcast message", placeholder="CAT 1 for STA 2240 is on Friday at 10am in JSM 101")
        if st.form_submit_button("Send Broadcast 📢"):
            if not broadcast_msg.strip():
                st.error("Broadcast message cannot be empty.")
            else:
                if target.strip():
                    ex("INSERT INTO notifications (user_reg, message) VALUES (?, ?)",
                       (norm_reg(target), broadcast_msg.strip()[:500]))
                    st.success(f"Notification sent to {norm_reg(target)}.")
                else:
                    regs = q("SELECT reg_number FROM students")
                    for r in regs:
                        ex("INSERT INTO notifications (user_reg, message) VALUES (?, ?)",
                           (r['reg_number'], broadcast_msg.strip()[:500]))
                    st.success(f"Broadcast sent to {len(regs)} students.")
                st.rerun()

    st.divider()
    st.subheader("📥 Export Data as CSV")
    csv_exports = [
        ("Students", "students", ["id", "name", "reg_number"]),
        ("Questions", "questions", ["id", "name", "question", "reg_number", "date"]),
        ("Replies", "replies", ["id", "question_id", "reply_name", "reply", "reg_number", "date"]),
        ("Notices", "notices", ["id", "message", "posted_at"]),
        ("Study Groups", "study_groups", ["id", "unit_code", "creator_name", "creator_reg", "meeting_spot", "description", "date"]),
    ]
    cols_csv = st.columns(len(csv_exports))
    for col, (label, tbl, cols) in zip(cols_csv, csv_exports):
        rows = q(f"SELECT {', '.join(cols)} FROM {tbl} ORDER BY id DESC")
        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(cols)
        for row in rows:
            writer.writerow([row.get(c, "") for c in cols])
        col.download_button(
            f"⬇️ {label}.csv",
            data=buf.getvalue().encode("utf-8"),
            file_name=f"kirinyaga_{tbl}.csv",
            mime="text/csv",
            key=f"csv_{tbl}",
        )

    st.divider()
    st.subheader("Recent Activity")
    st.write("**Latest Question:**")
    latest_q = q("SELECT name, question FROM questions ORDER BY id DESC LIMIT 1")
    if latest_q:
        st.info(f"{latest_q[0]['name']} asked: {latest_q[0]['question']}")
    else:
        st.write("No questions yet.")
    st.write("**Latest Resource:**")
    latest_res = q("SELECT title, uploader FROM resources ORDER BY id DESC LIMIT 1")
    if latest_res:
        st.info(f"{latest_res[0]['uploader']} uploaded: {latest_res[0]['title']}")
    else:
        st.write("No resources yet.")

# ------------------------------------------------------- TIMETABLE EDITOR
elif page == "🧮 Timetable Editor":
    if not is_admin:
        st.error("⛔ Access Denied. Admin only.")
        st.stop()
    st.title("🧮 Timetable Editor")
    st.write("Add, edit, or remove lectures directly from the app.")

    with st.form("add_lecture", clear_on_submit=True):
        day = st.selectbox("Day", ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"])
        time_str = st.text_input("Time (e.g., 7:00am - 10:00am)")
        code = st.text_input("Unit code", placeholder="STA 2240")
        name = st.text_input("Unit name")
        venue = st.text_input("Venue", placeholder="JSM 101")
        start_h = st.number_input("Start hour (24h)", min_value=0, max_value=23, value=7)
        start_m = st.number_input("Start minute", min_value=0, max_value=59, value=0)
        if st.form_submit_button("Add Lecture ➕"):
            if time_str.strip() and code.strip() and name.strip():
                ex("INSERT INTO timetable_lectures (day_name, time_str, unit_code, unit_name, venue, start_h, start_m) VALUES (?,?,?,?,?,?,?)",
                   (day, time_str.strip(), norm_unit(code), name.strip(), venue.strip(), int(start_h), int(start_m)))
                st.success("Lecture added!")
                st.rerun()
            else:
                st.error("Time, code and name are required.")

    st.divider()
    rows = q("SELECT id, day_name, time_str, unit_code, unit_name, venue FROM timetable_lectures ORDER BY day_name, start_h, start_m")
    if not rows:
        st.info("No custom lectures added yet. Default timetable is being used.")
    for r in rows:
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{r['day_name']}** · {r['time_str']} — **{r['unit_code']}** · {r['unit_name']} @ {r['venue'] or 'TBC'}")
        if c2.button("🗑️", key=f"del_tt_{r['id']}"):
            ex("DELETE FROM timetable_lectures WHERE id=?", (r['id'],))
            st.rerun()

# ------------------------------------------------------- ADMIN CLEANUP
elif page == "🧹 Admin Cleanup":
    if not is_admin:
        st.error("⛔ Access Denied. Admin only.")
        st.stop()
    st.title("🧹 Admin Cleanup Tools")
    st.write("Bulk-delete old data to keep your Supabase DB healthy.")

    with st.form("cleanup_form"):
        days = st.number_input("Delete records older than X days", min_value=1, max_value=365, value=30)
        table = st.selectbox("Which table?", ["chat", "confessions", "private_messages", "questions", "replies", "notices"])
        confirm = st.checkbox("I understand this is permanent")
        if st.form_submit_button("Delete Old Records 🗑️"):
            if not confirm:
                st.warning("Please confirm first.")
            else:
                cutoff = (datetime.now(EAT) - timedelta(days=int(days))).isoformat()
                if table in ("confessions", "notices"):
                    ex(f"DELETE FROM {table} WHERE date < ?", (cutoff,))
                elif table == "notices":
                    ex(f"DELETE FROM {table} WHERE posted_at < ?", (cutoff,))
                elif table == "questions":
                    old_qs = q("SELECT id FROM questions WHERE date < ?", (cutoff,))
                    for oq in old_qs:
                        ex("DELETE FROM replies WHERE question_id=?", (oq['id'],))
                        ex("DELETE FROM questions WHERE id=?", (oq['id'],))
                elif table == "replies":
                    ex("DELETE FROM replies WHERE date < ?", (cutoff,))
                else:
                    ex(f"DELETE FROM {table} WHERE date < ?", (cutoff,))
                st.success(f"Deleted old records from {table}.")
                st.rerun()
