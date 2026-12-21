import streamlit as st
import psycopg2
from psycopg2.extras import RealDictCursor
import html
import re
import hmac
import hashlib
import os
import time
from contextlib import closing
from datetime import datetime, timezone, timedelta

# ---------------------------------------------------------------- 1. CONFIG
st.set_page_config(page_title="Kirinyaga Stats Hub", page_icon="✨",
                   layout="wide", initial_sidebar_state="auto")

EAT = timezone(timedelta(hours=3))  # Kenya time, no daylight saving
MAX_UPLOAD_MB = 15

# --- Theme State ---
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False

dark_mode = st.sidebar.toggle("🌙 Dark Mode", value=st.session_state.dark_mode, key="dark_mode_toggle")
st.session_state.dark_mode = dark_mode

# --- Inject CSS based on Theme ---
if dark_mode:
    st.markdown("""
    <style>
        /* Force Main App Background */
        .stApp { background-color: #0E1117; color: #FAFAFA; }
        
        /* Force Labels */
        label { color: #FAFAFA !important; font-weight: 500 !important; }
        
        /* Force Inputs */
        input, textarea {
            background-color: #262730 !important;
            color: #FAFAFA !important;
            border: 1px solid #4A90E2 !important;
            border-radius: 8px !important;
        }
        input::placeholder, textarea::placeholder { color: #a0aec0 !important; }

        /* Force Buttons */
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

        /* Force Form Buttons */
        button[kind="primaryFormSubmit"], button[kind="secondaryFormSubmit"] {
            background-color: #4A90E2 !important;
            color: white !important;
            border: none !important;
            border-radius: 8px !important;
            font-weight: 600 !important;
            padding: 8px 16px !important;
        }
        
        /* Metrics */
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] { color: #FAFAFA !important; }

        /* File Uploader */
        [data-testid="stFileUploader"] {
            background-color: #262730 !important;
            border: 1px solid #4A90E2 !important;
            border-radius: 10px;
        }
        [data-testid="stFileUploaderDropzone"] { background-color: #1E1E1E !important; }
        [data-testid="stFileUploaderDropzone"] button { color: white !important; background-color: #4A90E2 !important; }
        [data-testid="stFileUploader"] span, [data-testid="stFileUploader"] small, [data-testid="stFileUploader"] p, [data-testid="stFileUploader"] div { color: #FAFAFA !important; }

        /* Custom Cards */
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

        /* --- Dark Mode Sidebar & Login Labels --- */
        [data-testid="stSidebar"] {
            background-color: #0E1117 !important;
            border-right: 1px solid #262730 !important;
        }
        [data-testid="stSidebar"] > div {
            background-color: #0E1117 !important;
        }
        [data-testid="stSidebar"] * {
            color: #FAFAFA !important;
        }
        [data-testid="stSidebar"] [data-testid="stExpander"] {
            background-color: #161B22 !important;
            border: 1px solid #30363D !important;
            border-radius: 10px !important;
        }
        [data-testid="stSidebar"] [data-testid="stExpander"] summary {
            color: #FAFAFA !important;
            font-weight: 600 !important;
        }
        [data-testid="stSidebar"] [data-testid="stExpander"] p,
        [data-testid="stSidebar"] [data-testid="stExpander"] label,
        [data-testid="stSidebar"] [data-testid="stExpander"] small,
        [data-testid="stSidebar"] [data-testid="stExpander"] span {
            color: #FAFAFA !important;
        }
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
        [data-testid="stSidebar"] small {
            color: #9CA3AF !important;
        }
        [data-testid="stSidebar"] input {
            background-color: #0D1117 !important;
            color: #FAFAFA !important;
            border: 1px solid #30363D !important;
        }

        /* --- FIX: Info Alert Boxes in Dark Mode --- */
        [data-testid="stAlert"] {
            background-color: #161B22 !important;
            border: 1px solid #30363D !important;
            border-radius: 10px !important;
        }
        [data-testid="stAlert"] *,
        [data-testid="stAlert"] p,
        [data-testid="stAlert"] span,
        [data-testid="stAlert"] div,
        [data-testid="stAlert"] svg {
            color: #93C5FD !important;
            fill: #93C5FD !important;
        }

        /* --- Custom identity badges --- */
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
    </style>
    """, unsafe_allow_html=True)

# ------------------------------------------------------------- 2. DATABASE
def db():
    try:
        url = st.secrets["DATABASE_URL"]
    except Exception:
        st.error("DATABASE_URL is missing from Streamlit Secrets.")
        st.stop()
    return psycopg2.connect(url, connect_timeout=10)


def _fix(sql):
    return sql.replace("?", "%s").replace(" LIKE ", " ILIKE ")


def q(sql, params=()):
    with closing(db()) as conn:
        with conn.cursor(cursor_factory=RealDictCursor) as cur:
            cur.execute(_fix(sql), params)
            return cur.fetchall()


def ex(sql, params=()):
    with closing(db()) as conn:
        with conn.cursor() as cur:
            cur.execute(_fix(sql), params)
        conn.commit()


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
        conn.commit()


init_db()


# ------------------------------------------------------------- 3. HELPERS
def safe(text):
    return html.escape(str(text)).replace("\n", "<br>")


def hash_pin(pin, salt_hex):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt_hex), 100_000).hex()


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
    """Return time formatted as H:MM AM/PM in Kenya time (EAT)."""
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


# --- TIMETABLE DATA & POINT 4: 1-HOUR PRE-LECTURE ALARM ---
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


def check_upcoming_lecture_alarm():
    """Check if any lecture starts within the next 60 minutes (1 hour) in EAT."""
    now = datetime.now(EAT)
    today_name = now.strftime("%A")
    slots = TIMETABLE.get(today_name, [])
    for time_str, code, name, venue, start_h, start_m in slots:
        start_dt = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        diff = start_dt - now
        if timedelta(0) < diff <= timedelta(hours=1):
            mins, secs = divmod(int(diff.total_seconds()), 60)
            return {
                "code": code,
                "name": name,
                "venue": venue,
                "time_str": time_str,
                "mins": mins,
                "secs": secs,
                "start_h": start_h,
                "start_m": start_m,
            }
    return None


def render_alarm_banner():
    """Show the 1-hour pre-lecture countdown banner + browser alarm button."""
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
                     ("admin_fails", 0), ("admin_locked_until", 0.0), ("pin_fails", 0)]:
    if key not in st.session_state:
        st.session_state[key] = default

try:
    ADMIN_PASSWORD = st.secrets.get("ADMIN_PASSWORD", None)
except Exception:
    ADMIN_PASSWORD = None

# --- Build the PAGES list with Notification Count ---
me = st.session_state.student
unread_count = 0
if me:
    unread_count = q("SELECT COUNT(*) as c FROM notifications WHERE user_reg = ? AND is_read = FALSE", (me['reg'],))[0]['c']

notif_label = f"🔔 Notifications ({unread_count})" if unread_count > 0 else "🔔 Notifications"

PAGES = [
    "🏠 Home", "🎓 My Dashboard", "📅 Timetable", "📄 Lectures",
    "👥 Class Register", "📌 Notice Board", "📚 Resource Vault",
    "💬 Class Forum", "📖 Study Groups", "🕵️ Confessions",
    notif_label, "⚡ Live Chat", "📊 Admin Analytics"
]

with st.sidebar:
    title_color = "#FAFAFA" if dark_mode else "#1E293B"
    st.markdown(
        f"<h1 style='text-align: center; color:{title_color};'>✨ Stats Hub ✨</h1>",
        unsafe_allow_html=True
    )

    # ---- Student sign-in
    if me:
        badge_cls = "user-badge-dark" if dark_mode else "user-badge-light"
        st.markdown(
            f"<div class='{badge_cls}'>🎓 {safe(me['name'])}</div>",
            unsafe_allow_html=True
        )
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
                    elif hmac.compare_digest(hash_pin(si_pin, s["pin_salt"]), s["pin_hash"]):
                        st.session_state.student = {"name": s["name"], "reg": s["reg_number"]}
                        st.session_state.pin_fails = 0
                        st.rerun()
                    else:
                        st.session_state.pin_fails += 1
                        st.error("Wrong PIN.")

    # ---- Admin login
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
        st.markdown(
            f"<div class='{badge_cls}'>👑 Admin mode</div>",
            unsafe_allow_html=True
        )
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

# --- Render 1-hour pre-lecture alarm on Home & Timetable ---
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
        st.markdown("""
        <div class='home-card-1'>
            <h3>📅 Timetable</h3>
            <p>Daily classes, venues and times, with today highlighted.</p>
        </div>
        """, unsafe_allow_html=True)
        st.button("Open timetable", use_container_width=True, key="h1", on_click=go, args=("📅 Timetable",))
        
    with c2:
        st.markdown("""
        <div class='home-card-2'>
            <h3>📚 Resource Vault</h3>
            <p>Download past papers, notes and modules shared by the class.</p>
        </div>
        """, unsafe_allow_html=True)
        st.button("Open vault", use_container_width=True, key="h2", on_click=go, args=("📚 Resource Vault",))
        
    with c3:
        st.markdown("""
        <div class='home-card-3'>
            <h3>💬 Class Forum</h3>
            <p>Ask questions and help classmates with answers.</p>
        </div>
        """, unsafe_allow_html=True)
        st.button("Open forum", use_container_width=True, key="h3", on_click=go, args=("💬 Class Forum",))

    st.divider()
    st.subheader("🔗 Share the app")
    st.code("https://kirinyaga-stats-james.streamlit.app", language="text")

# ------------------------------------------------------------- TIMETABLE
elif page == "📅 Timetable":
    st.title("📅 Class Timetable")
    st.write("**Stage: Y2.S1 (August - December 2026/2027)**")

    today = datetime.now(EAT).strftime("%A")

    for day, slots in TIMETABLE.items():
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

# ------------------------------------------------------------- LECTURES (POINT 3 UPGRADE)
elif page == "📄 Lectures":
    st.title("📄 Lectures — BPs & Wallpapers")
    st.write("Upload permits of **BPs (wallpapers)** and lecture materials shared by the class.")

    with st.expander("➕ Upload a BP / Wallpaper / Lecture Permit"):
        if require_student():
            with st.form("upload_bp", clear_on_submit=True):
                unit_code = st.text_input("Unit code / Title tag", placeholder="STA 2344 or General")
                title = st.text_input("Title", placeholder="CAT 1 Wallpaper / Notes BP")
                up = st.file_uploader(
                    "File (Images for Wallpapers, or PDF/DOCX for BP permits)",
                    type=["png", "jpg", "jpeg", "pdf", "docx"],
                )
                if st.form_submit_button("Save BP 💾"):
                    if not (unit_code.strip() and title.strip() and up):
                        st.error("Fill in every field and choose a file.")
                    else:
                        data = up.read()
                        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                            st.error(f"File is too large. The limit is {MAX_UPLOAD_MB} MB.")
                        else:
                            is_img = up.name.lower().endswith((".png", ".jpg", ".jpeg"))
                            ex(
                                "INSERT INTO lecture_bps (unit_code, title, file_name, file_data, is_image, uploader, uploaded_at) "
                                "VALUES (?,?,?,?,?,?,?)",
                                (
                                    norm_unit(unit_code),
                                    title.strip()[:120],
                                    up.name,
                                    data,
                                    is_img,
                                    me["name"],
                                    datetime.now(EAT).strftime("%d %b %Y %I:%M %p"),
                                ),
                            )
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
        sql += " AND unit_code = ?"
        params.append(unit_filter)
    if text_filter.strip():
        sql += " AND title LIKE ?"
        params.append(f"%{text_filter.strip()}%")
    bps = q(sql + " ORDER BY id DESC", tuple(params))

    if not bps:
        st.info("No BPs or wallpapers here yet. Upload the first one.")
    for bp in bps:
        with st.container(border=True):
            st.markdown(f"**{bp['unit_code']}** · {bp['title']}")
            by = bp["uploader"] or "Unknown"
            st.caption(f"Shared by {by} on {bp['uploaded_at']}")
            blob = bytes(q("SELECT file_data FROM lecture_bps WHERE id=?", (bp["id"],))[0]["file_data"])
            if bp["is_image"]:
                st.image(blob, caption=bp["title"], use_container_width=True)
                st.download_button(
                    "⬇️ Download Wallpaper",
                    data=blob,
                    file_name=bp["file_name"],
                    mime="image/jpeg" if bp["file_name"].lower().endswith((".jpg", ".jpeg")) else "image/png",
                    key=f"dl_bp_{bp['id']}",
                )
            else:
                a, b = st.columns([2, 1])
                with a:
                    mime = (
                        "application/pdf"
                        if bp["file_name"].lower().endswith(".pdf")
                        else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                    )
                    st.download_button(
                        "⬇️ Download BP Permit",
                        data=blob,
                        file_name=bp["file_name"],
                        mime=mime,
                        key=f"dl_bp_{bp['id']}",
                    )
                with b:
                    if is_admin and st.button("🗑️", key=f"del_bp_{bp['id']}"):
                        ex("DELETE FROM lecture_bps WHERE id=?", (bp["id"],))
                        st.rerun()
            if bp["is_image"] and is_admin and st.button("🗑️ Delete Wallpaper", key=f"del_bp_img_{bp['id']}"):
                ex("DELETE FROM lecture_bps WHERE id=?", (bp["id"],))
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
        students = q("SELECT id, name, reg_number FROM students WHERE name LIKE ? OR reg_number LIKE ? ORDER BY name",
                     (like, like))
    else:
        students = q("SELECT id, name, reg_number FROM students ORDER BY name")

    st.divider()
    if not students:
        st.warning(f"No student matches '{search}'.") if search else st.info("The register is empty. Be the first to join.")
    for s in students:
        if is_admin:
            c1, c2, c3, c4 = st.columns([4, 4, 1, 1])
            c1.write(s["name"])
            c2.write(s["reg_number"])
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
                            ex("INSERT INTO resources (unit_code, title, file_name, file_data, uploader, uploaded_at) "
                               "VALUES (?,?,?,?,?,?)",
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
        sql += " AND unit_code = ?"
        params.append(unit_filter)
    if text_filter.strip():
        sql += " AND title LIKE ?"
        params.append(f"%{text_filter.strip()}%")
    resources = q(sql + " ORDER BY id DESC", tuple(params))

    if not resources:
        st.info("Nothing here yet. Upload the first resource.")
    for r in resources:
        with st.container(border=True):
            st.markdown(f"**{r['unit_code']}** · {r['title']}")
            by = r["uploader"] or "Unknown"
            st.caption(f"Shared by {by}" + (f" on {r['uploaded_at']}" if r["uploaded_at"] else ""))
            a, b = st.columns([2, 1])
            with a:
                if st.session_state.get(f"prep_{r['id']}"):
                    blob = bytes(q("SELECT file_data FROM resources WHERE id=?", (r["id"],))[0]["file_data"])
                    mime = ("application/pdf" if r["file_name"].lower().endswith(".pdf")
                            else "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
                    st.download_button("⬇️ Download", data=blob, file_name=r["file_name"],
                                       mime=mime, key=f"dl_{r['id']}")
                elif st.button("📄 Get file", key=f"get_{r['id']}"):
                    st.session_state[f"prep_{r['id']}"] = True
                    st.rerun()
            with b:
                if is_admin and st.button("🗑️", key=f"del_res_{r['id']}"):
                    ex("DELETE FROM resources WHERE id=?", (r["id"],))
                    st.rerun()

# ------------------------------------------------------------ CLASS FORUM
elif page == "💬 Class Forum":
    st.title("💬 Class Q&A Forum")
    st.write("Ask questions, share answers, and help the squad out. 🤝")

    if is_admin:
        confirm = st.checkbox("I want to delete ALL questions and replies", key="confirm_clear")
        if st.button("🗑️ Clear all", key="btn_clear_all", disabled=not confirm):
            ex("DELETE FROM replies")
            ex("DELETE FROM questions")
            st.rerun()

    st.divider()
    if require_student():
        with st.form("post_q", clear_on_submit=True):
            q_text = st.text_area("What's your question?", placeholder="Type here...")
            if st.form_submit_button("Post question 🚀"):
                if q_text.strip():
                    ex("INSERT INTO questions (name, question, reg_number) VALUES (?,?,?)",
                       (me["name"], q_text.strip()[:2000], me["reg"]))
                    st.rerun()
                else:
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
                        if r_text.strip():
                            ex("INSERT INTO replies (question_id, reply_name, reply, reg_number) VALUES (?,?,?,?)",
                               (ques["id"], me["name"], r_text.strip()[:2000], me["reg"]))
                            
                            q_owner = q("SELECT reg_number FROM questions WHERE id=?", (ques["id"],))
                            if q_owner and q_owner[0]['reg_number'] != me['reg']:
                                notif_msg = f"{me['name']} replied to your question: '{ques['question'][:30]}...'"
                                ex("INSERT INTO notifications (user_reg, message) VALUES (?, ?)", 
                                   (q_owner[0]['reg_number'], notif_msg))
                            
                            st.rerun()
                        else:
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

# ---------------------------------------------------- ANONYMOUS CONFESSIONS
elif page == "🕵️ Confessions":
    st.title("🕵️ Anonymous Confessions")
    st.write("A safe space to ask sensitive questions, vent, or share advice. No names, no judgment. 🤫")

    if require_student():
        with st.form("post_confession", clear_on_submit=True):
            text = st.text_area("What's on your mind?")
            if st.form_submit_button("Post Anonymously 🚀"):
                if text.strip():
                    ex("INSERT INTO confessions (message) VALUES (?)", (text.strip()[:1000],))
                    st.success("Posted anonymously!")
                    st.rerun()
                else:
                    st.warning("Write something first.")

    st.divider()
    confs = q("SELECT id, message, date FROM confessions ORDER BY id DESC")

    if not confs:
        st.info("No confessions yet. The room is silent... 👀")
    
    for c in confs:
        with st.container(border=True):
            st.markdown(f"🤫 **Anonymous**")
            st.write(c['message'])
            st.caption(f"Posted on {str(c['date'])[:10]}")
            
            if is_admin:
                if st.button("🗑️ Delete", key=f"del_conf_{c['id']}"):
                    ex("DELETE FROM confessions WHERE id=?", (c['id'],))
                    st.rerun()

# ------------------------------------------------------- NOTIFICATIONS
elif page == "🔔 Notifications":
    st.title("🔔 Notifications")
    st.write("Your recent activity alerts.")

    if not me:
        st.warning("Please sign in to view your notifications.")
        st.stop()

    my_notifs = q("SELECT id, message, date, is_read FROM notifications WHERE user_reg = ? ORDER BY id DESC", (me['reg'],))
    
    if not my_notifs:
        st.info("You have no notifications yet.")
    else:
        if st.button("Mark all as read ✅"):
            ex("UPDATE notifications SET is_read = TRUE WHERE user_reg = ?", (me['reg'],))
            st.rerun()

        for n in my_notifs:
            with st.container(border=True):
                if not n['is_read']:
                    st.markdown(f"🔵 **{n['message']}**")
                else:
                    st.write(f"⚪ {n['message']}")
                
                formatted_time = n['date'].strftime('%Y-%m-%d %I:%M %p')
                st.caption(f"Received on {formatted_time}")

# -------------------------------------------------------------- LIVE CHAT (POINT 5: RESTRICTED FOR STUDENTS)
elif page == "⚡ Live Chat":
    st.title("⚡ Live Chat Room")
    st.write("Chat with the class (AM) or send private messages (PM).")

    if is_admin and st.button("🗑️ Clear AM chat history", type="primary", key="btn_clear_chat"):
        ex("DELETE FROM chat")
        st.rerun()

    st.divider()

    tab_am, tab_pm = st.tabs(["📢 AM (All Members)", "🔒 PM (Private Messages)"])

    # ---------------- AM: ALL MEMBERS ----------------
    with tab_am:
        st.subheader("📢 All Members Chat (AM)")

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

        if is_admin:
            with st.form("send_chat", clear_on_submit=True):
                msg = st.text_input("Message to everyone", placeholder="Type a message...")
                if st.form_submit_button("Send 🚀"):
                    if msg.strip():
                        ex("INSERT INTO chat (name, reg_number, message, date) VALUES (?,?,?,?)",
                           (me["name"], me["reg"], msg.strip()[:500], datetime.now(EAT)))
                        st.rerun()
                    else:
                        st.warning("Type a message first.")
        else:
            st.info("🔒 Students can chat on the **Class Forum**, **Study Groups**, or **Confessions** — Live Chat is read-only / Admin only.")

    # ---------------- PM: PRIVATE MESSAGES ----------------
    with tab_pm:
        st.subheader("🔒 Private Messages (PM)")
        if not is_admin:
            st.info("🔒 Private Messages (PM) are restricted to Admin. Students can interact on the **Class Forum**, **Study Groups**, and **Confessions**.")
        else:
            students = q("SELECT name, reg_number FROM students ORDER BY name")
            if not students:
                st.info("No students registered yet.")
            else:
                options = ["Select a student..."] + [f"{s['name']} ({s['reg_number']})" for s in students]
                choice = st.selectbox("Message who?", options, key="pm_recipient")
                if choice != "Select a student...":
                    idx = options.index(choice) - 1
                    target_name = students[idx]["name"]
                    target_reg = students[idx]["reg_number"]

                    pm_rows = q(
                        "SELECT sender_name, sender_reg, receiver_name, receiver_reg, message, date "
                        "FROM private_messages "
                        "WHERE (sender_reg = ? AND receiver_reg = ?) "
                        "   OR (sender_reg = ? AND receiver_reg = ?) "
                        "ORDER BY id ASC",
                        (me["reg"], target_reg, target_reg, me["reg"]),
                    )
                    if not pm_rows:
                        st.info("No private messages with this student yet.")
                    for pm in pm_rows:
                        mine = pm["sender_reg"] == me["reg"]
                        who = "🟢 You" if mine else f"🔵 {safe(pm['sender_name'])}"
                        st.markdown(
                            f"<div class='reply-text'><b>{who}</b>: {safe(pm['message'])}"
                            f"<div class='meta'>{format_eat_time(pm['date'])}</div></div>",
                            unsafe_allow_html=True,
                        )

                    with st.form("send_pm", clear_on_submit=True):
                        pm_text = st.text_input("Private message", placeholder=f"Message {target_name} privately...")
                        if st.form_submit_button("Send PM 🔒"):
                            if pm_text.strip():
                                ex(
                                    "INSERT INTO private_messages (sender_name, sender_reg, receiver_name, receiver_reg, message, date) "
                                    "VALUES (?,?,?,?,?,?)",
                                    (me["name"], me["reg"], target_name, target_reg, pm_text.strip()[:500], datetime.now(EAT)),
                                )
                                notif_msg = f"{me['name']} sent you a private message."
                                ex("INSERT INTO notifications (user_reg, message, date) VALUES (?, ?, ?)",
                                   (target_reg, notif_msg, datetime.now(EAT)))
                                st.rerun()
                            else:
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
    
    st.divider()
    col1, col2, col3 = st.columns(3)
    col1.metric("Questions Asked", my_questions)
    col2.metric("Study Groups Created", my_groups)
    col3.metric("Resources Uploaded", my_resources)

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

    st.subheader("📖 Your Study Groups")
    my_g_list = q("SELECT unit_code, meeting_spot, date FROM study_groups WHERE creator_reg = ? ORDER BY id DESC", (me['reg'],))
    
    if not my_g_list:
        st.info("You haven't created any study groups yet. Check out the Study Groups page.")
    else:
        for g_item in my_g_list:
            with st.container(border=True):
                st.markdown(f"**{g_item['unit_code']}**")
                st.write(f"📍 {g_item['meeting_spot']}")
                st.caption(f"Created on {str(g_item['date'])[:10]}")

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
