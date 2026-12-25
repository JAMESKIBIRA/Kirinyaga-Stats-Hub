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
import urllib.parse
from contextlib import closing
from datetime import datetime, timezone, timedelta

# =====================================================================
# 1. CONFIG
# =====================================================================
st.set_page_config(
    page_title="Kirinyaga Stats Hub",
    page_icon="🎄",
    layout="wide",
    initial_sidebar_state="expanded",
)

EAT = timezone(timedelta(hours=3))
MAX_UPLOAD_MB = 15
PIN_ITERATIONS = 600_000
POST_COOLDOWN_SEC = 5

# =====================================================================
# 2. SAFE HELPERS (defined BEFORE any use)
# =====================================================================
def safe(text):
    return html.escape(str(text)).replace("\n", "<br>")

def render_markdown_clean(text):
    t = html.escape(str(text)).replace("\n", "<br>")
    t = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", t)
    return t

def hash_pin(pin, salt_hex, iterations=PIN_ITERATIONS):
    return hashlib.pbkdf2_hmac("sha256", pin.encode(), bytes.fromhex(salt_hex), iterations).hex()

def verify_pin(pin, salt_hex, stored_hash):
    if hmac.compare_digest(hash_pin(pin, salt_hex, PIN_ITERATIONS), stored_hash):
        return True, False
    if hmac.compare_digest(hash_pin(pin, salt_hex, 100_000), stored_hash):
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
        st.info("🎓 Sign in from the sidebar with your reg number and PIN.")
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
        st.markdown(
            f'<iframe src="data:application/pdf;base64,{b64}" width="100%" height="500" '
            f'style="border:1px solid #444; border-radius:8px;" type="application/pdf"></iframe>',
            unsafe_allow_html=True,
        )
    else:
        st.caption("Preview available for PDF files only — use Download for DOCX.")

def wa_share_link(text):
    return "https://wa.me/?text=" + urllib.parse.quote(text)

def norm_unit(s):
    s = re.sub(r"\s+", "", s.strip().upper())
    m = re.match(r"^([A-Z]{2,4})(\d{3,4})$", s)
    return f"{m.group(1)} {m.group(2)}" if m else s

# =====================================================================
# 3. THEME + CHRISTMAS STATE
# =====================================================================
if "dark_mode" not in st.session_state:
    st.session_state.dark_mode = False
if "christmas_mode" not in st.session_state:
    st.session_state.christmas_mode = True
if "show_verse" not in st.session_state:
    st.session_state.show_verse = True

dark_mode = st.sidebar.toggle("🌙 Dark Mode", value=st.session_state.dark_mode, key="dark_mode_toggle")
st.session_state.dark_mode = dark_mode

christmas_mode = st.sidebar.toggle("🎄 Christmas Mode", value=st.session_state.christmas_mode, key="christmas_toggle")
st.session_state.christmas_mode = christmas_mode

show_verse = st.sidebar.toggle("📖 Daily Bible Verse", value=st.session_state.show_verse, key="verse_toggle")
st.session_state.show_verse = show_verse

# =====================================================================
# 4. MOBILE SIDEBAR + CHRISTMAS BANNER
# =====================================================================
st.markdown("""
<style>
    [data-testid="collapsedControl"] {
        top: 22px !important; left: 18px !important; z-index: 99999 !important;
        background: rgba(74, 144, 226, 0.95) !important; border-radius: 50% !important;
        padding: 10px !important; border: 2px solid white !important;
        box-shadow: 0 4px 12px rgba(0,0,0,0.35) !important;
    }
    [data-testid="collapsedControl"] svg {
        color: white !important; fill: white !important;
        width: 22px !important; height: 22px !important;
    }
    @media (max-width: 640px) {
        [data-testid="collapsedControl"] {
            top: 16px !important; left: 12px !important; padding: 12px !important;
        }
    }
</style>
""", unsafe_allow_html=True)

if christmas_mode:
    st.markdown("""
    <style>
        .snowflake { position: fixed; top: -10px; color: white; font-size: 1.2em; pointer-events: none; z-index: 9999; animation: fall linear infinite; }
        @keyframes fall { to { transform: translateY(105vh); } }
        .xmas-banner { background: linear-gradient(90deg, #b91c1c 0%, #15803d 50%, #b91c1c 100%); color: #fff !important; text-align: center; padding: 10px 15px; border-radius: 12px; font-weight: 800; font-size: 16px; letter-spacing: 0.5px; box-shadow: 0 4px 14px rgba(0,0,0,0.25); margin-bottom: 14px; border: 2px solid #fde047; }
    </style>
    <div class="xmas-banner">
        🎄✨ Merry Christmas from Kirinyaga Stats Hub! ✨🎄<br>
        <span style="font-size:13px; font-weight:500;">Wishing you and your family joy, peace & provision this festive season 🎅🎁</span>
    </div>
    <div id="snow-container"></div>
    <script>
    (function() {
        const container = document.getElementById("snow-container");
        if (!container) return;
        for (let i = 0; i < 35; i++) {
            const flake = document.createElement("div");
            flake.className = "snowflake";
            flake.innerHTML = "❄";
            flake.style.left = Math.random() * 100 + "vw";
            flake.style.animationDuration = (Math.random() * 5 + 5) + "s";
            flake.style.opacity = Math.random() * 0.7 + 0.3;
            flake.style.fontSize = (Math.random() * 14 + 10) + "px";
            container.appendChild(flake);
        }
    })();
    </script>
    """, unsafe_allow_html=True)

# =====================================================================
# 5. THEME CSS
# =====================================================================
if dark_mode:
    st.markdown("""
    <style>
        .stApp { background-color: #0E1117; color: #FAFAFA; }
        label { color: #FAFAFA !important; font-weight: 500 !important; }
        input, textarea { background-color: #262730 !important; color: #FAFAFA !important; border: 1px solid #4A90E2 !important; border-radius: 8px !important; }
        input::placeholder, textarea::placeholder { color: #a0aec0 !important; }
        .stButton>button, .stDownloadButton>button { background-color: #262730 !important; color: #FAFAFA !important; border: 1px solid #4A90E2 !important; border-radius: 12px; font-weight: 600; }
        [data-testid="stSidebar"] .stButton>button { width: 100%; border-radius: 8px; text-align: left; padding: 10px 15px; margin-bottom: 5px; background-color: #262730 !important; color: #FAFAFA !important; }
        button[kind="primaryFormSubmit"], button[kind="secondaryFormSubmit"] { background-color: #4A90E2 !important; color: white !important; border: none !important; border-radius: 8px !important; font-weight: 600 !important; padding: 8px 16px !important; }
        [data-testid="stMetricValue"], [data-testid="stMetricLabel"] { color: #FAFAFA !important; }
        [data-testid="stFileUploader"] { background-color: #262730 !important; border: 1px solid #4A90E2 !important; border-radius: 10px; }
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
        #MainMenu {visibility: hidden;} footer {visibility: hidden;}
        [data-testid="stSidebar"] { background-color: #0E1117 !important; border-right: 1px solid #262730 !important; }
        [data-testid="stSidebar"] > div { background-color: #0E1117 !important; }
        [data-testid="stSidebar"] * { color: #FAFAFA !important; }
        [data-testid="stSidebar"] [data-testid="stExpander"] { background-color: #161B22 !important; border: 1px solid #30363D !important; border-radius: 10px !important; }
        [data-testid="stSidebar"] [data-testid="stExpander"] summary { color: #FAFAFA !important; font-weight: 600 !important; }
        [data-testid="stSidebar"] [data-testid="stExpander"] p,
        [data-testid="stSidebar"] [data-testid="stExpander"] label,
        [data-testid="stSidebar"] [data-testid="stExpander"] small,
        [data-testid="stSidebar"] [data-testid="stExpander"] span { color: #FAFAFA !important; }
        [data-testid="stSidebar"] [data-testid="stCaptionContainer"] *,
        [data-testid="stSidebar"] small { color: #9CA3AF !important; }
        [data-testid="stSidebar"] input { background-color: #0D1117 !important; color: #FAFAFA !important; border: 1px solid #30363D !important; }
        [data-testid="stAlert"] { border-radius: 10px !important; border-width: 1px !important; border-style: solid !important; }
        [data-testid="stAlert"]:has(svg[title="Info"]), [data-testid="stAlert"][kind="info"] { background-color: #161B22 !important; border-color: #30363D !important; }
        [data-testid="stAlert"]:has(svg[title="Success"]), [data-testid="stAlert"][kind="success"] { background-color: #0F2419 !important; border-color: #166534 !important; }
        [data-testid="stAlert"]:has(svg[title="Success"]) *, [data-testid="stAlert"][kind="success"] * { color: #86EFAC !important; fill: #86EFAC !important; }
        [data-testid="stAlert"]:has(svg[title="Warning"]), [data-testid="stAlert"][kind="warning"] { background-color: #2D2305 !important; border-color: #854D0E !important; }
        [data-testid="stAlert"]:has(svg[title="Warning"]) *, [data-testid="stAlert"][kind="warning"] * { color: #FDE68A !important; fill: #FDE68A !important; }
        [data-testid="stAlert"]:has(svg[title="Error"]), [data-testid="stAlert"][kind="error"] { background-color: #2D1215 !important; border-color: #991B1B !important; }
        [data-testid="stAlert"]:has(svg[title="Error"]) *, [data-testid="stAlert"][kind="error"] * { color: #FCA5A5 !important; fill: #FCA5A5 !important; }
        [data-testid="stAlert"] *, [data-testid="stAlert"] p, [data-testid="stAlert"] span, [data-testid="stAlert"] div, [data-testid="stAlert"] svg { color: #93C5FD !important; fill: #93C5FD !important; }
        .user-badge-dark { background-color: #161B22; color: #FAFAFA !important; border: 1px solid #30363D; border-radius: 10px; padding: 12px 15px; margin-bottom: 8px; font-weight: 600; font-size: 15px; }
        .pm-notif-card { background: #1E293B; border-left: 5px solid #4A90E2; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; }
        .pm-notif-msg { background: #0F172A; color: #FAFAFA !important; padding: 10px 14px; border-radius: 8px; margin-top: 8px; font-size: 15px; }
        .broadcast-card { background: #1E293B; border-left: 5px solid #F59E0B; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; }
        .verse-card { background: #1E293B; border-left: 5px solid #FBBF24; border-radius: 12px; padding: 14px 18px; margin-bottom: 14px; color: #FAFAFA !important; }
        .verse-text { font-size: 16px; font-weight: 500; line-height: 1.6; }
        .verse-ref { color: #FBBF24 !important; font-weight: 700; margin-top: 6px; }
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
        #MainMenu {visibility: hidden;} footer {visibility: hidden;}
        .user-badge-light { background-color: #ecfdf5; color: #065f46 !important; border: 1px solid #a7f3d0; border-radius: 10px; padding: 12px 15px; margin-bottom: 8px; font-weight: 600; font-size: 15px; }
        .pm-notif-card { background: #f0f7ff; border-left: 5px solid #4A90E2; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; }
        .pm-notif-msg { background: #ffffff; color: #1e293b !important; padding: 10px 14px; border-radius: 8px; margin-top: 8px; font-size: 15px; border: 1px solid #dbeafe; }
        .broadcast-card { background: #fff7ed; border-left: 5px solid #F59E0B; border-radius: 12px; padding: 14px 16px; margin-bottom: 10px; }
        .verse-card { background: #fffdf5; border-left: 5px solid #FBBF24; border-radius: 12px; padding: 14px 18px; margin-bottom: 14px; box-shadow: 0 4px 12px rgba(0,0,0,0.05); }
        .verse-text { font-size: 16px; font-weight: 500; line-height: 1.6; color: #1e293b; }
        .verse-ref { color: #b45309; font-weight: 700; margin-top: 6px; }
    </style>
    """, unsafe_allow_html=True)

# =====================================================================
# 6. DAILY BIBLE VERSE
# =====================================================================
BIBLE_VERSES = [
    ("For I know the plans I have for you, declares the Lord, plans to prosper you and not to harm you, plans to give you hope and a future.", "Jeremiah 29:11"),
    ("I can do all things through Christ who strengthens me.", "Philippians 4:13"),
    ("Trust in the Lord with all your heart and lean not on your own understanding.", "Proverbs 3:5"),
    ("The Lord is my shepherd; I shall not want.", "Psalm 23:1"),
    ("Be strong and courageous. Do not be afraid; do not be discouraged, for the Lord your God will be with you wherever you go.", "Joshua 1:9"),
    ("Cast all your anxiety on him because he cares for you.", "1 Peter 5:7"),
    ("Delight yourself in the Lord, and he will give you the desires of your heart.", "Psalm 37:4"),
    ("The joy of the Lord is your strength.", "Nehemiah 8:10"),
    ("Ask and it will be given to you; seek and you will find; knock and the door will be opened to you.", "Matthew 7:7"),
    ("But those who hope in the Lord will renew their strength. They will soar on wings like eagles.", "Isaiah 40:31"),
    ("God is our refuge and strength, an ever-present help in trouble.", "Psalm 46:1"),
    ("Commit to the Lord whatever you do, and he will establish your plans.", "Proverbs 16:3"),
    ("Be still, and know that I am God.", "Psalm 46:10"),
    ("The Lord your God is with you, the Mighty Warrior who saves.", "Zephaniah 3:17"),
    ("Let all that you do be done in love.", "1 Corinthians 16:14"),
    ("Your word is a lamp to my feet and a light to my path.", "Psalm 119:105"),
    ("Do not be anxious about anything, but in every situation, by prayer and petition, with thanksgiving, present your requests to God.", "Philippians 4:6"),
    ("For with God nothing shall be impossible.", "Luke 1:37"),
    ("The steadfast love of the Lord never ceases; his mercies never come to an end; they are new every morning.", "Lamentations 3:22-23"),
    ("Fear not, for I am with you; be not dismayed, for I am your God; I will strengthen you, I will help you.", "Isaiah 41:10"),
]

def get_daily_verse():
    day_of_year = datetime.now(EAT).timetuple().tm_yday
    return BIBLE_VERSES[day_of_year % len(BIBLE_VERSES)]

if st.session_state.show_verse:
    v_text, v_ref = get_daily_verse()
    st.markdown(f"""
    <div class='verse-card'>
        <div style='font-size:13px; color:#FBBF24; font-weight:700; margin-bottom:6px;'>📖 Verse of the Day</div>
        <div class='verse-text'>"{safe(v_text)}"</div>
        <div class='verse-ref'>— {safe(v_ref)}</div>
    </div>
    """, unsafe_allow_html=True)

# =====================================================================
# 7. DATABASE CONNECTION + QUERY HELPERS
# =====================================================================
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
                st.error("⚠️ Database waking up. Refresh in a few seconds.")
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

# =====================================================================
# 8. INIT DATABASE SCHEMA
# =====================================================================
def init_db():
    with closing(db()) as conn:
        with conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS notices (id SERIAL PRIMARY KEY, message TEXT, posted_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS resources (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, file_name TEXT, file_data BYTEA, uploader TEXT, uploaded_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS questions (id SERIAL PRIMARY KEY, name TEXT, question TEXT, reg_number TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS replies (id SERIAL PRIMARY KEY, question_id INTEGER, reply_name TEXT, reply TEXT, reg_number TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS students (id SERIAL PRIMARY KEY, name TEXT, reg_number TEXT UNIQUE, pin_hash TEXT, pin_salt TEXT, phone TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS chat (id SERIAL PRIMARY KEY, name TEXT, reg_number TEXT, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS study_groups (id SERIAL PRIMARY KEY, unit_code TEXT, creator_name TEXT, creator_reg TEXT, meeting_spot TEXT, description TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS confessions (id SERIAL PRIMARY KEY, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS notifications (id SERIAL PRIMARY KEY, user_reg TEXT, message TEXT, is_read BOOLEAN DEFAULT FALSE, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP, pm_id INTEGER, reply_to_text TEXT, is_broadcast BOOLEAN DEFAULT FALSE)")
            cur.execute("CREATE TABLE IF NOT EXISTS private_messages (id SERIAL PRIMARY KEY, sender_name TEXT, sender_reg TEXT, receiver_name TEXT, receiver_reg TEXT, message TEXT, audio_data BYTEA, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS lecture_bps (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, file_name TEXT, file_data BYTEA, is_image BOOLEAN DEFAULT FALSE, uploader TEXT, uploaded_at TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS attendance (id SERIAL PRIMARY KEY, reg_number TEXT, lecture_code TEXT, date TEXT, UNIQUE(reg_number, lecture_code, date))")
            cur.execute("CREATE TABLE IF NOT EXISTS saved_resources (id SERIAL PRIMARY KEY, user_reg TEXT, resource_type TEXT, resource_id INTEGER, saved_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP, UNIQUE(user_reg, resource_type, resource_id))")
            cur.execute("CREATE TABLE IF NOT EXISTS group_chat (id SERIAL PRIMARY KEY, group_id INTEGER, name TEXT, reg_number TEXT, message TEXT, date TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS timetable_lectures (id SERIAL PRIMARY KEY, day_name TEXT, time_str TEXT, unit_code TEXT, unit_name TEXT, venue TEXT, start_h INTEGER, start_m INTEGER)")
            cur.execute("CREATE TABLE IF NOT EXISTS personal_notes (id SERIAL PRIMARY KEY, reg_number TEXT, unit_code TEXT, title TEXT, note_text TEXT, is_done BOOLEAN DEFAULT FALSE, created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS exams (id SERIAL PRIMARY KEY, unit_code TEXT, title TEXT, exam_date TIMESTAMP, location TEXT, created_by TEXT)")
            cur.execute("CREATE TABLE IF NOT EXISTS student_profiles (id SERIAL PRIMARY KEY, reg_number TEXT UNIQUE, bio TEXT, github TEXT, linkedin TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS course_progress (id SERIAL PRIMARY KEY, unit_code TEXT, week_number INTEGER, topic TEXT, updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP)")
            cur.execute("CREATE TABLE IF NOT EXISTS notif_prefs (id SERIAL PRIMARY KEY, reg_number TEXT UNIQUE, pm_enabled BOOLEAN DEFAULT TRUE, forum_enabled BOOLEAN DEFAULT TRUE, broadcast_enabled BOOLEAN DEFAULT TRUE)")
            for alter in [
                "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS pm_id INTEGER",
                "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS reply_to_text TEXT",
                "ALTER TABLE notifications ADD COLUMN IF NOT EXISTS is_broadcast BOOLEAN DEFAULT FALSE",
                "ALTER TABLE private_messages ADD COLUMN IF NOT EXISTS audio_data BYTEA",
                "ALTER TABLE students ADD COLUMN IF NOT EXISTS phone TEXT",
            ]:
                try:
                    cur.execute(alter)
                except Exception:
                    pass
            cur.execute("CREATE INDEX IF NOT EXISTS idx_students_reg ON students(reg_number)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_questions_reg ON questions(reg_number)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_replies_qid ON replies(question_id)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_notifications_reg ON notifications(user_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_pm_sender ON private_messages(sender_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_pm_receiver ON private_messages(receiver_reg)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_attendance_date ON attendance(date)")
            cur.execute("CREATE INDEX IF NOT EXISTS idx_saved_reg ON saved_resources(user_reg)")
        conn.commit()

init_db()

# =====================================================================
# 9. TIMETABLE + LECTURE ALARM
# =====================================================================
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
    for time_str, code, name, venue, start_h, start_m in tt.get(today_name, []):
        start_dt = now.replace(hour=start_h, minute=start_m, second=0, microsecond=0)
        diff = start_dt - now
        if timedelta(0) < diff <= timedelta(hours=1):
            mins, secs = divmod(int(diff.total_seconds()), 60)
            return {"code": code, "name": name, "venue": venue, "time_str": time_str, "mins": mins, "secs": secs}
    return None

def auto_alarm_component():
    st.components.v1.html("""
    <script>
    if ("Notification" in window && Notification.permission !== "granted") {
        Notification.requestPermission();
    }
    const timetable = {
        0: [], 1: [],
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
    function beepAlarm() {
        try {
            const ctx = new (window.AudioContext || window.webkitAudioContext)();
            let count = 0;
            const interval = setInterval(() => {
                const osc = ctx.createOscillator();
                const gain = ctx.createGain();
                osc.type = 'sawtooth';
                osc.frequency.value = 880;
                gain.gain.value = 0.35;
                osc.connect(gain);
                gain.connect(ctx.destination);
                osc.start();
                osc.stop(ctx.currentTime + 0.3);
                count++;
                if (count >= 6) clearInterval(interval);
            }, 350);
        } catch(e) {}
    }
    let lastAlertMin = -1;
    function autoCheck() {
        const nowUtc = new Date();
        const nowEat = new Date(nowUtc.getTime() + (nowUtc.getTimezoneOffset() * 60000) + (3 * 3600000));
        const slots = timetable[nowEat.getDay()] || [];
        for (const s of slots) {
            const start = new Date(nowEat);
            start.setHours(s.h, s.m, 0, 0);
            const diffMin = Math.round((start - nowEat) / 60000);
            if (diffMin > 0 && diffMin <= 60 && diffMin !== lastAlertMin) {
                lastAlertMin = diffMin;
                const msg = `🚨 ${s.code} · ${s.name} starts in ${diffMin} min at ${s.venue}`;
                if ("Notification" in window && Notification.permission === "granted") {
                    new Notification("Kirinyaga Stats Hub — Lecture Alarm", { body: msg });
                }
                beepAlarm();
                return;
            }
        }
    }
    autoCheck();
    setInterval(autoCheck, 30000);
    </script>
    """, height=0)

# =====================================================================
# 10. SESSION + SIDEBAR
# =====================================================================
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
    "🎓 GPA / CGPA Calculator", "📝 My Notes", "📅 Exams",
    notif_label, "⚡ Live Chat", "🖼️ My Profile",
    "🏆 Leaderboard", "🧮 Timetable Editor", "🧹 Admin Cleanup",
    "📊 Admin Analytics", "📋 Attendance Report", "🔍 Search Results"
]

with st.sidebar:
    title_color = "#FAFAFA" if dark_mode else "#1E293B"
    xmas_title = "🎄✨ Stats Hub ✨🎄" if christmas_mode else "✨ Stats Hub ✨"
    st.markdown(f"<h1 style='text-align: center; color:{title_color};'>{xmas_title}</h1>", unsafe_allow_html=True)

    if me:
        badge_cls = "user-badge-dark" if dark_mode else "user-badge-light"
        santa = "🎅 " if christmas_mode else "🎓 "
        st.markdown(f"<div class='{badge_cls}'>{santa}{safe(me['name'])}</div>", unsafe_allow_html=True)
        if st.button("Sign out", key="btn_signout"):
            st.session_state.student = None
            st.rerun()
    else:
        with st.expander("🎓 Student sign-in", expanded=True):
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
                st.warning("Admin disabled. Add ADMIN_PASSWORD to secrets.")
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
    st.caption("🔍 **Quick Search**")
    global_search = st.text_input("Search everything", placeholder="STA 2240, CAT, notes...", key="global_search", label_visibility="collapsed")
    if global_search.strip():
        st.session_state.page = "🔍 Search Results"
        st.session_state["search_term"] = global_search.strip()
    st.divider()

    for p in PAGES:
        if p == "🔍 Search Results":
            continue
        if "Notifications" in p:
            if st.button(p, use_container_width=True, key="nav_notifications"):
                go("🔔 Notifications")
        else:
            if st.button(p, use_container_width=True, key=f"nav_{p}"):
                go(p)

page = st.session_state.page
is_admin = st.session_state.is_admin

auto_alarm_component()

if page in ("🏠 Home", "📅 Timetable"):
    alarm = check_upcoming_lecture_alarm()
    if alarm:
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

# =====================================================================
# 11. PAGES
# =====================================================================

# ---------- HOME ----------
if page == "🏠 Home":
    greeting = "🎄 Merry Christmas, Kirinyaga Stats Hub! 🎅" if christmas_mode else "Welcome to the Kirinyaga Stats Hub! 📊"
    st.markdown(f"<h1 style='text-align: center;'>{greeting}</h1>", unsafe_allow_html=True)
    st.markdown("<p style='text-align: center; font-size: 18px;'>One place for BSc Statistics students at Kirinyaga University: timetable, notes, notices and class discussion.</p>", unsafe_allow_html=True)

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
        st.success("🎉 CAT completed! Keep pushing for the next one! 💪")

    st.divider()
    latest = q("SELECT message, posted_at FROM notices ORDER BY id DESC LIMIT 1")
    if latest:
        st.info(f"📌 Latest notice: {latest[0]['message']}")
    else:
        st.info("👋 Welcome! Check the timetable or ask a question in the forum.")

    upcoming = q("SELECT unit_code, title, exam_date, location FROM exams WHERE exam_date > NOW() ORDER BY exam_date ASC LIMIT 3")
    st.subheader("📅 Upcoming Exams & CATs")
    if not upcoming:
        st.caption("No upcoming exams added yet.")
    else:
        for e in upcoming:
            edt = e["exam_date"].astimezone(EAT)
            st.markdown(f"**{e['unit_code']}** · {e['title']} — 📅 {edt.strftime('%d %b %Y, %I:%M %p')} 📍 {e['location'] or 'TBC'}")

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

# ---------- GLOBAL SEARCH ----------
elif page == "🔍 Search Results":
    term = st.session_state.get("search_term", "")
    st.title(f"🔍 Search results for: **{term}**")
    if not term.strip():
        st.info("Type something in Quick Search.")
        st.stop()
    like = f"%{term}%"

    st.subheader("📌 Notices")
    res = q("SELECT message, posted_at FROM notices WHERE message LIKE ? ORDER BY id DESC LIMIT 10", (like,))
    if not res: st.caption("No matching notices.")
    for n in res: st.success(n["message"]); st.caption(n["posted_at"])

    st.subheader("📚 Resource Vault")
    res = q("SELECT id, unit_code, title, uploader FROM resources WHERE unit_code LIKE ? OR title LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res: st.caption("No matching resources.")
    for r in res: st.markdown(f"- **{r['unit_code']}** · {r['title']} (by {r['uploader'] or 'Unknown'})")

    st.subheader("📄 Lectures / BPs")
    res = q("SELECT id, unit_code, title, uploader FROM lecture_bps WHERE unit_code LIKE ? OR title LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res: st.caption("No matching lectures/BPs.")
    for bp in res: st.markdown(f"- **{bp['unit_code']}** · {bp['title']} (by {bp['uploader'] or 'Unknown'})")

    st.subheader("💬 Class Forum")
    res = q("SELECT name, question FROM questions WHERE question LIKE ? OR name LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res: st.caption("No matching forum questions.")
    for qu in res: st.markdown(f"- **{qu['name']}** asked: {qu['question']}")

    st.subheader("📖 Study Groups")
    res = q("SELECT unit_code, meeting_spot, description FROM study_groups WHERE unit_code LIKE ? OR description LIKE ? ORDER BY id DESC LIMIT 10", (like, like))
    if not res: st.caption("No matching study groups.")
    for g in res: st.markdown(f"- **{g['unit_code']}** · {g['meeting_spot']} — {g['description'] or ''}")

# ---------- TIMETABLE ----------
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

# ---------- LECTURES ----------
elif page == "📄 Lectures":
    st.title("📄 Lectures — BPs & Wallpapers")
    st.write("Upload permits of **BPs (wallpapers)** and lecture materials shared by the class.")
    with st.expander("➕ Upload a BP / Wallpaper / Lecture Permit"):
        if require_student():
            with st.form("upload_bp", clear_on_submit=True):
                unit_code = st.text_input("Unit code / Title tag", placeholder="STA 2344 or General")
                title = st.text_input("Title", placeholder="CAT 1 Wallpaper / Notes BP")
                up = st.file_uploader("File (Images or PDF/DOCX)", type=["png", "jpg", "jpeg", "pdf", "docx"])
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
    if unit_filter != "All units": sql += " AND unit_code = ?"; params.append(unit_filter)
    if text_filter.strip(): sql += " AND title LIKE ?"; params.append(f"%{text_filter.strip()}%")
    bps = q(sql + " ORDER BY id DESC", tuple(params))
    if not bps: st.info("No BPs or wallpapers here yet.")
    for bp in bps:
        with st.container(border=True):
            st.markdown(f"**{bp['unit_code']}** · {bp['title']}")
            st.caption(f"Shared by {bp['uploader'] or 'Unknown'} on {bp['uploaded_at']}")
            blob = bytes(q("SELECT file_data FROM lecture_bps WHERE id=?", (bp["id"],))[0]["file_data"])
            if bp["is_image"]:
                st.image(blob, caption=bp["title"], use_container_width=True)
                dcol, acol = st.columns([2, 1])
                with dcol:
                    st.download_button("⬇️ Download Wallpaper", data=blob, file_name=bp["file_name"],
                                       mime="image/jpeg" if bp["file_name"].lower().endswith((".jpg", ".jpeg")) else "image/png",
                                       key=f"dl_bp_{bp['id']}")
                with acol:
                    if is_admin and st.button("🗑️ Delete Wallpaper", key=f"del_bp_{bp['id']}"):
                        ex("DELETE FROM lecture_bps WHERE id=?", (bp["id"],))
                        st.rerun()
            else:
                a, b, c = st.columns([2, 1, 1])
                with a:
                    mime = "application/pdf" if bp["file_name"].lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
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

# ---------- CLASS REGISTER ----------
elif page == "👥 Class Register":
    st.title("👥 Class Register")
    st.write("Official list of students in the BSc Statistics class.")
    with st.expander("➕ Add yourself to the register"):
        with st.form("self_register", clear_on_submit=True):
            n = st.text_input("Full name")
            r = st.text_input("Registration number", placeholder="PA100/G/28530/25")
            ph = st.text_input("Phone number (optional)", placeholder="+2547XXXXXXXX")
            p = st.text_input("Choose a PIN (4-6 digits)", type="password")
            if st.form_submit_button("Join the register"):
                reg = norm_reg(r)
                if not (n.strip() and reg):
                    st.error("Enter your name and reg number.")
                elif not re.match(r"^[A-Z0-9]+/[A-Z]/\d+/\d{2}$", reg):
                    st.error("Reg number format looks wrong.")
                elif not valid_pin(p):
                    st.error("PIN must be 4 to 6 digits.")
                else:
                    salt = os.urandom(8).hex()
                    try:
                        ex("INSERT INTO students (name, reg_number, pin_hash, pin_salt, phone) VALUES (?,?,?,?,?)",
                           (n.strip().upper()[:80], reg, hash_pin(p, salt), salt, ph.strip()[:20]))
                        st.success("You're in! Sign in from the sidebar.")
                    except psycopg2.IntegrityError:
                        st.error("That reg number is already registered.")

    total = q("SELECT COUNT(*) AS n FROM students")[0]["n"]
    st.markdown(f"### 🎓 Total registered students: **{total}**")
    search = st.text_input("🔍 Search by name or reg number:", key="search_student")
    if search:
        like = f"%{search.strip()}%"
        students = q("SELECT id, name, reg_number, phone FROM students WHERE name LIKE ? OR reg_number LIKE ? ORDER BY name", (like, like))
    else:
        students = q("SELECT id, name, reg_number, phone FROM students ORDER BY name")
    st.divider()
    for s in students:
        if is_admin:
            c1, c2, c3, c4 = st.columns([4, 4, 1, 1])
            c1.write(s["name"]); c2.write(s["reg_number"])
            if c3.button("🔑", key=f"pin_{s['id']}", help="Reset PIN"):
                ex("UPDATE students SET pin_hash=NULL, pin_salt=NULL WHERE id=?", (s["id"],))
                st.toast("PIN reset.")
            if c4.button("🗑️", key=f"del_student_{s['id']}", help="Remove student"):
                ex("DELETE FROM students WHERE id=?", (s["id"],))
                st.rerun()
        else:
            call_btn = f" · 📞 [Call {s['phone']}](tel:{s['phone']})" if s.get("phone") else ""
            st.markdown(f"{s['name']} · {mask_reg(s['reg_number'])}{call_btn}")

# ---------- NOTICE BOARD ----------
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
        st.divider()
    notices = q("SELECT id, message, posted_at FROM notices ORDER BY id DESC")
    if not notices: st.info("No notices yet.")
    for n in notices:
        c1, c2 = st.columns([6, 1]) if is_admin else (st.container(), None)
        with c1:
            st.success(n["message"])
            if n["posted_at"]: st.caption(n["posted_at"])
            st.markdown(f"[📱 Share on WhatsApp]({wa_share_link(n['message'])})", unsafe_allow_html=True)
        if is_admin and c2.button("🗑️", key=f"del_notice_{n['id']}"):
            ex("DELETE FROM notices WHERE id=?", (n["id"],))
            st.rerun()

# ---------- RESOURCE VAULT ----------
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
                        st.error("Fill in every field.")
                    else:
                        data = up.read()
                        if len(data) > MAX_UPLOAD_MB * 1024 * 1024:
                            st.error(f"File too large (max {MAX_UPLOAD_MB} MB).")
                        else:
                            ex("INSERT INTO resources (unit_code, title, file_name, file_data, uploader, uploaded_at) VALUES (?,?,?,?,?,?)",
                               (norm_unit(unit_code), title.strip()[:120], up.name, data, me["name"], datetime.now(EAT).strftime("%d %b %Y")))
                            st.success("Saved to vault 🎉")
                            st.rerun()
    st.divider()
    units = [r["unit_code"] for r in q("SELECT DISTINCT unit_code FROM resources ORDER BY unit_code")]
    f1, f2 = st.columns(2)
    unit_filter = f1.selectbox("Unit", ["All units"] + units)
    text_filter = f2.text_input("Search title")
    sql = "SELECT id, unit_code, title, file_name, uploader, uploaded_at FROM resources WHERE 1=1"
    params = []
    if unit_filter != "All units": sql += " AND unit_code = ?"; params.append(unit_filter)
    if text_filter.strip(): sql += " AND title LIKE ?"; params.append(f"%{text_filter.strip()}%")
    resources = q(sql + " ORDER BY id DESC", tuple(params))
    if not resources: st.info("Nothing here yet.")
    for r in resources:
        with st.container(border=True):
            st.markdown(f"**{r['unit_code']}** · {r['title']}")
            st.caption(f"Shared by {r['uploader'] or 'Unknown'}")
            a, b, c = st.columns([2, 1, 1])
            blob = bytes(q("SELECT file_data FROM resources WHERE id=?", (r["id"],))[0]["file_data"])
            with a:
                mime = "application/pdf" if r["file_name"].lower().endswith(".pdf") else "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
                st.download_button("⬇️ Download", data=blob, file_name=r["file_name"], mime=mime, key=f"dl_{r['id']}")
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
            if st.session_state.get(f"show_res_{r['id']}"):
                render_pdf_preview(blob, r["file_name"])
            if is_admin and st.button("🗑️ Delete", key=f"del_res_{r['id']}"):
                ex("DELETE FROM resources WHERE id=?", (r["id"],))
                st.rerun()

# ---------- CLASS FORUM ----------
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
    st.divider()
    for ques in q("SELECT id, name, question, date FROM questions ORDER BY id DESC LIMIT 15"):
        st.markdown(f"<div class='forum-card'>🗣️ <b>{safe(ques['name'])}</b> asked:<br>{safe(ques['question'])}<div class='meta'>{str(ques['date'])[:10]}</div></div>", unsafe_allow_html=True)
        for rep in q("SELECT reply_name, reply FROM replies WHERE question_id=? ORDER BY id", (ques["id"],)):
            st.markdown(f"<div class='reply-text'>↳ 💬 <b>{safe(rep['reply_name'])}</b>: {safe(rep['reply'])}</div>", unsafe_allow_html=True)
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
                                ex("INSERT INTO notifications (user_reg, message) VALUES (?, ?)", (q_owner[0]['reg_number'], notif_msg))
                            st.rerun()
            if is_admin and st.button("🗑️ Delete question", key=f"del_q_{ques['id']}"):
                ex("DELETE FROM replies WHERE question_id=?", (ques["id"],))
                ex("DELETE FROM questions WHERE id=?", (ques["id"],))
                st.rerun()

# ---------- STUDY GROUPS ----------
elif page == "📖 Study Groups":
    st.title("📖 Study Group Finder")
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
    st.divider()
    groups = q("SELECT id, unit_code, creator_name, meeting_spot, description, date FROM study_groups ORDER BY id DESC")
    if not groups: st.info("No study groups yet.")
    for g in groups:
        with st.container(border=True):
            st.markdown(f"### {g['unit_code']}")
            st.write(f"**Where:** {g['meeting_spot']}")
            if g['description']: st.write(f"**Details:** {g['description']}")
            st.caption(f"Created by {g['creator_name']} on {str(g['date'])[:10]}")
            room_name = urllib.parse.quote(f"KirinyagaStatsHub-{g['unit_code']}".replace(" ", "-"))
            st.markdown(f"📹 **[Join Group Video Call for {g['unit_code']}](https://meet.jit.si/{room_name})**", unsafe_allow_html=True)
            if is_admin and st.button("🗑️ Delete Group", key=f"del_group_{g['id']}"):
                ex("DELETE FROM study_groups WHERE id=?", (g['id'],))
                st.rerun()
            with st.expander("💬 Group Mini Chat"):
                chats = q("SELECT name, message, date FROM group_chat WHERE group_id=? ORDER BY id ASC", (g['id'],))
                for ch in chats:
                    st.markdown(f"<div class='reply-text'><b>{safe(ch['name'])}</b>: {safe(ch['message'])} <span class='meta'>{format_eat_time(ch['date'])}</span></div>", unsafe_allow_html=True)
                if me:
                    with st.form(f"grp_chat_{g['id']}", clear_on_submit=True):
                        gmsg = st.text_input("Message group", key=f"gmsg_{g['id']}")
                        if st.form_submit_button("Send 💬"):
                            if gmsg.strip():
                                ex("INSERT INTO group_chat (group_id, name, reg_number, message, date) VALUES (?,?,?,?,?)",
                                   (g['id'], me['name'], me['reg'], gmsg.strip()[:500], datetime.now(EAT)))
                                st.rerun()

# ---------- CONFESSIONS ----------
elif page == "🕵️ Confessions":
    st.title("🕵️ Anonymous Confessions")
    if require_student():
        with st.form("post_confession", clear_on_submit=True):
            text = st.text_area("What's on your mind?")
            if st.form_submit_button("Post Anonymously 🚀"):
                if text.strip() and check_cooldown():
                    ex("INSERT INTO confessions (message) VALUES (?)", (text.strip()[:1000],))
                    st.success("Posted anonymously!")
                    st.rerun()
    st.divider()
    for c in q("SELECT id, message, date FROM confessions ORDER BY id DESC"):
        with st.container(border=True):
            st.markdown("🤫 **Anonymous**")
            st.write(c['message'])
            st.caption(f"Posted on {str(c['date'])[:10]}")
            if is_admin and st.button("🗑️ Delete", key=f"del_conf_{c['id']}"):
                ex("DELETE FROM confessions WHERE id=?", (c['id'],))
                st.rerun()

# ---------- GPA / CGPA ----------
elif page == "🎓 GPA / CGPA Calculator":
    st.title("🎓 Automatic GPA / CGPA Calculator")
    st.info("🔒 100% Private — only you see your grades. Units are pre-set; just choose your grade.")
    SEMESTER_UNITS = [
        ("STA 2243", "Fundamentals of Computer Interactive Stats", 3),
        ("SPM 2302", "Linear Algebra II", 3),
        ("SPM 2321", "Numerical Analysis I", 3),
        ("STA 2344", "Intro to Epidemiological Methods", 3),
        ("STA 2342", "Calculus for Statistics III", 3),
        ("STA 2240", "Probability and Statistics II", 3),
    ]
    GRADE_POINTS = {"A": 4.0, "B": 3.0, "C": 2.0, "D": 1.0, "E": 0.0}
    total_points = 0.0
    total_credits = 0
    for i, (code, name, credits) in enumerate(SEMESTER_UNITS):
        cols = st.columns([3, 4, 2])
        cols[0].markdown(f"**{code}**")
        cols[1].markdown(name)
        grade = cols[2].selectbox(f"Grade ({code})", ["A", "B", "C", "D", "E"], key=f"sem_grade_{i}", label_visibility="collapsed")
        gp = GRADE_POINTS[grade]
        total_points += gp * credits
        total_credits += credits
    if total_credits > 0:
        gpa = total_points / total_credits
        st.success(f"### Your Semester GPA: **{gpa:.2f}** ({total_credits} credits)")
    st.divider()
    st.subheader("Cumulative CGPA (add previous semesters)")
    prev_credits = st.number_input("Previous total credits completed", min_value=0, value=0, step=1)
    prev_points = st.number_input("Previous total grade points (Credits × GP sum)", min_value=0.0, value=0.0, step=0.1)
    if prev_credits + total_credits > 0:
        cgpa = (prev_points + total_points) / (prev_credits + total_credits)
        st.info(f"### Your CGPA: **{cgpa:.2f}** (total credits: {prev_credits + total_credits})")

# ---------- PERSONAL NOTES ----------
elif page == "📝 My Notes":
    if not me:
        st.warning("Please sign in to view your private notes.")
        st.stop()
    st.title("📝 My Personal Study Notes & To-Do")
    st.caption("🔒 Only you can see your notes.")
    with st.form("add_note", clear_on_submit=True):
        col1, col2, col3 = st.columns([2, 3, 2])
        n_unit = col1.text_input("Unit code", placeholder="STA 2240")
        n_title = col2.text_input("Title", placeholder="Revise Chapter 3")
        n_text = col3.text_input("Details", placeholder="Read pages 45-60")
        if st.form_submit_button("Save Note 💾"):
            if n_unit.strip() and n_title.strip() and n_text.strip():
                ex("INSERT INTO personal_notes (reg_number, unit_code, title, note_text) VALUES (?,?,?,?)",
                   (me['reg'], norm_unit(n_unit), n_title.strip()[:120], n_text.strip()[:500]))
                st.success("Note saved!")
                st.rerun()
    st.divider()
    notes = q("SELECT id, unit_code, title, note_text, is_done, created_at FROM personal_notes WHERE reg_number=? ORDER BY id DESC", (me['reg'],))
    if not notes:
        st.info("You have no notes yet.")
    for note in notes:
        c1, c2, c3 = st.columns([5, 1, 1])
        status = "✅" if note["is_done"] else "⬜"
        c1.markdown(f"{status} **{note['unit_code']}** · {note['title']} — {note['note_text']}")
        c1.caption(f"Added {note['created_at'].strftime('%d %b %Y %I:%M %p')}")
        if c2.button("✔️" if not note["is_done"] else "↩️", key=f"toggle_note_{note['id']}"):
            ex("UPDATE personal_notes SET is_done = NOT is_done WHERE id=?", (note['id'],))
            st.rerun()
        if c3.button("🗑️", key=f"del_note_{note['id']}"):
            ex("DELETE FROM personal_notes WHERE id=?", (note['id'],))
            st.rerun()

# ---------- EXAMS ----------
elif page == "📅 Exams":
    st.title("📅 Exams & CATs")
    if is_admin:
        with st.form("add_exam", clear_on_submit=True):
            st.subheader("➕ Add Exam / CAT")
            e_unit = st.text_input("Unit code", placeholder="STA 2240")
            e_title = st.text_input("Title", placeholder="CAT 2")
            e_date = st.date_input("Exam date")
            e_time = st.time_input("Exam time")
            e_loc = st.text_input("Location", placeholder="JSM 101")
            if st.form_submit_button("Add Exam 📅"):
                if e_unit.strip() and e_title.strip():
                    dt = datetime.combine(e_date, e_time).replace(tzinfo=EAT)
                    ex("INSERT INTO exams (unit_code, title, exam_date, location, created_by) VALUES (?,?,?,?,?)",
                       (norm_unit(e_unit), e_title.strip(), dt, e_loc.strip(), "Admin"))
                    st.success("Exam added!")
                    st.rerun()
        st.divider()
    exams = q("SELECT id, unit_code, title, exam_date, location FROM exams ORDER BY exam_date ASC")
    if not exams: st.info("No exams yet.")
    for e in exams:
        edt = e['exam_date'].astimezone(EAT) if e['exam_date'].tzinfo else e['exam_date']
        st.markdown(f"**{e['unit_code']}** · {e['title']} — 📅 {edt.strftime('%d %b %Y, %I:%M %p')} 📍 {e['location'] or 'TBC'}")
        if is_admin and st.button("🗑️", key=f"del_exam_{e['id']}"):
            ex("DELETE FROM exams WHERE id=?", (e['id'],))
            st.rerun()

# ---------- NOTIFICATIONS ----------
elif page == "🔔 Notifications":
    st.title("🔔 Notifications")
    st.write("Your recent activity alerts and private messages.")
    if not me:
        st.warning("Please sign in to view your notifications.")
        st.stop()
    my_notifs = q("SELECT id, message, date, is_read, pm_id, reply_to_text, is_broadcast FROM notifications WHERE user_reg = ? ORDER BY id DESC", (me['reg'],))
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
            is_pm_related = ("private message" in msg.lower())

            pm = None
            if pm_id:
                rows = q("SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, audio_data, date FROM private_messages WHERE id = ?", (pm_id,))
                if rows: pm = rows[0]

            if not pm and is_pm_related:
                if "replied to your private message" in msg.lower():
                    replier = msg.split(" replied")[0].strip()
                    rows = q("SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, audio_data, date FROM private_messages WHERE receiver_reg = ? AND sender_name = ? ORDER BY id DESC LIMIT 1", (me['reg'], replier))
                    if rows: pm = rows[0]
                else:
                    sender_part = msg.split(" sent you")[0].strip()
                    rows = q("SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, audio_data, date FROM private_messages WHERE receiver_reg = ? AND sender_name = ? ORDER BY id DESC LIMIT 1", (me['reg'], sender_part))
                    if rows: pm = rows[0]

            if pm:
                p = pm
                pm_time = format_eat_time(p['date'])
                reply_html = f"<div class='meta' style='margin-top:4px;'>↳ Replying to: <i>\"{safe(reply_to_text[:80])}\"</i></div>" if reply_to_text else ""
                card_html = (
                    f"<div class='pm-notif-card'>"
                    f"<div>{unread_dot} <b>🔒 Private Message</b></div>"
                    f"<div class='meta' style='margin-top:4px;'>👤 <b>From:</b> {safe(p['sender_name'])} &nbsp;➡️&nbsp; <b>To:</b> {safe(p['receiver_name'])}</div>"
                    f"{reply_html}"
                    f"<div class='pm-notif-msg'>{safe(p['message'])}</div>"
                    f"<div class='meta'>🕒 {pm_time}</div>"
                    f"</div>"
                )
                st.markdown(card_html, unsafe_allow_html=True)
                if p.get('audio_data'):
                    st.audio(bytes(p['audio_data']), format="audio/wav")
                other_name = p['sender_name'] if p['receiver_reg'] == me['reg'] else p['receiver_name']
                other_reg = p['sender_reg'] if p['receiver_reg'] == me['reg'] else p['receiver_reg']
                with st.form(f"notif_reply_{n['id']}", clear_on_submit=True):
                    st.caption(f"↳ Replying to **{other_name}** (From: You → To: {other_name})")
                    reply_text = st.text_input("Reply privately", placeholder=f"Reply to {other_name}...", key=f"nr_{n['id']}")
                    if st.form_submit_button("Send Reply 🔒"):
                        if reply_text.strip() and check_cooldown():
                            ex("INSERT INTO private_messages (sender_name, sender_reg, receiver_name, receiver_reg, message, date) VALUES (?,?,?,?,?,?)",
                               (me["name"], me["reg"], other_name, other_reg, reply_text.strip()[:500], datetime.now(EAT)))
                            new_pm = q("SELECT id FROM private_messages WHERE sender_reg=? AND receiver_reg=? ORDER BY id DESC LIMIT 1", (me["reg"], other_reg))
                            new_pm_id = new_pm[0]['id'] if new_pm else None
                            ex("INSERT INTO notifications (user_reg, message, date, pm_id, reply_to_text) VALUES (?,?,?,?,?)",
                               (other_reg, f"{me['name']} replied to your private message.", datetime.now(EAT), new_pm_id, p['message'][:200]))
                            st.rerun()
            else:
                clean_msg = render_markdown_clean(msg)
                if is_pm_related:
                    st.markdown(f"<div class='pm-notif-card'><div>{unread_dot} <b>{clean_msg}</b></div><div class='meta'>🕒 {n['date'].strftime('%Y-%m-%d %I:%M %p')}</div></div>", unsafe_allow_html=True)
                else:
                    st.markdown(f"<div class='broadcast-card'><div>{unread_dot} {clean_msg}</div><div class='meta' style='margin-top:6px;'>Received on {n['date'].strftime('%Y-%m-%d %I:%M %p')}</div></div>", unsafe_allow_html=True)

# ---------- LIVE CHAT ----------
elif page == "⚡ Live Chat":
    st.title("⚡ Live Chat Room")
    if is_admin and st.button("🗑️ Clear AM chat history", type="primary", key="btn_clear_chat"):
        ex("DELETE FROM chat"); st.rerun()
    st.divider()
    tab_am, tab_pm = st.tabs(["📢 AM (All Members)", "🔒 PM (Private Messages)"])
    with tab_am:
        st.subheader("📢 All Members Chat (AM)")
        rows = q("SELECT name, message, date FROM (SELECT * FROM chat ORDER BY id DESC LIMIT 50) AS t ORDER BY id")
        for m in rows:
            st.markdown(f"<div class='reply-text'><b>{safe(m['name'])}</b>: {safe(m['message'])}<div class='meta'>{format_eat_time(m['date'])}</div></div>", unsafe_allow_html=True)
        if me:
            with st.form("send_chat", clear_on_submit=True):
                msg = st.text_input("Message to everyone", placeholder="Type a message...")
                if st.form_submit_button("Send 🚀"):
                    if msg.strip() and check_cooldown():
                        ex("INSERT INTO chat (name, reg_number, message, date) VALUES (?,?,?,?)",
                           (me["name"], me["reg"], msg.strip()[:500], datetime.now(EAT)))
                        st.rerun()
    with tab_pm:
        st.subheader("🔒 Private Messages (PM) — Text or Voice Note")
        if not me and not is_admin:
            st.info("Sign in to send PMs.")
        else:
            sender = me if me else {"name": "Admin", "reg": "ADMIN"}
            students = q("SELECT name, reg_number FROM students WHERE reg_number != ? ORDER BY name", (sender["reg"],))
            if students:
                options = [f"{s['name']} ({s['reg_number']})" for s in students]
                choice = st.selectbox("Message who?", options, key="pm_recipient")
                idx = options.index(choice)
                target_name = students[idx]["name"]
                target_reg = students[idx]["reg_number"]
                pm_rows = q("SELECT id, sender_name, sender_reg, receiver_name, receiver_reg, message, audio_data, date FROM private_messages WHERE (sender_reg = ? AND receiver_reg = ?) OR (sender_reg = ? AND receiver_reg = ?) ORDER BY id ASC",
                            (sender["reg"], target_reg, target_reg, sender["reg"]))
                for pm in pm_rows:
                    mine = pm["sender_reg"] == sender["reg"]
                    who = "🟢 You" if mine else f"🔵 {safe(pm['sender_name'])}"
                    st.markdown(f"<div class='reply-text'><b>{who}</b> → {safe(pm['receiver_name'])}: {safe(pm['message'])}<div class='meta'>{format_eat_time(pm['date'])}</div></div>", unsafe_allow_html=True)
                    if pm.get('audio_data'):
                        st.audio(bytes(pm['audio_data']), format="audio/wav")
                with st.form("send_pm", clear_on_submit=True):
                    pm_text = st.text_input("Private message", placeholder=f"Message {target_name} privately...")
                    audio_up = st.file_uploader("🎙️ Or attach a voice note (WAV/MP3)", type=["wav", "mp3"], key="pm_audio")
                    if st.form_submit_button("Send PM 🔒"):
                        audio_bytes = audio_up.read() if audio_up else None
                        if (pm_text.strip() or audio_bytes) and check_cooldown():
                            ex("INSERT INTO private_messages (sender_name, sender_reg, receiver_name, receiver_reg, message, audio_data, date) VALUES (?,?,?,?,?,?,?)",
                               (sender["name"], sender["reg"], target_name, target_reg, pm_text.strip()[:500] or "[Voice Note]", audio_bytes, datetime.now(EAT)))
                            new_pm = q("SELECT id FROM private_messages WHERE sender_reg=? AND receiver_reg=? ORDER BY id DESC LIMIT 1", (sender["reg"], target_reg))
                            new_pm_id = new_pm[0]['id'] if new_pm else None
                            ex("INSERT INTO notifications (user_reg, message, date, pm_id) VALUES (?, ?, ?, ?)",
                               (target_reg, f"{sender['name']} sent you a private message.", datetime.now(EAT), new_pm_id))
                            st.rerun()

# ---------- STUDENT DASHBOARD ----------
elif page == "🎓 My Dashboard":
    if not me:
        st.warning("Please sign in from the sidebar.")
        st.stop()
    st.markdown(f"<h1>Welcome back, {me['name'].split()[0]}! 👋</h1>", unsafe_allow_html=True)
    my_questions = q("SELECT COUNT(*) as c FROM questions WHERE reg_number = ?", (me['reg'],))[0]['c']
    my_groups = q("SELECT COUNT(*) as c FROM study_groups WHERE creator_reg = ?", (me['reg'],))[0]['c']
    my_resources = q("SELECT COUNT(*) as c FROM resources WHERE uploader = ?", (me['name'],))[0]['c']
    col1, col2, col3 = st.columns(3)
    col1.metric("Questions Asked", my_questions)
    col2.metric("Study Groups Created", my_groups)
    col3.metric("Resources Uploaded", my_resources)

# ---------- STUDENT PROFILE ----------
elif page == "🖼️ My Profile":
    if not me:
        st.warning("Please sign in to manage your profile.")
        st.stop()
    st.title("🖼️ My Profile")
    prof = q("SELECT bio, github, linkedin FROM student_profiles WHERE reg_number = ?", (me['reg'],))
    bio = prof[0]['bio'] if prof else ""
    github = prof[0]['github'] if prof else ""
    linkedin = prof[0]['linkedin'] if prof else ""
    with st.form("profile_form"):
        new_bio = st.text_area("Short bio", value=bio, placeholder="BSc Statistics student, passionate about data...")
        new_github = st.text_input("GitHub username or URL", value=github)
        new_linkedin = st.text_input("LinkedIn URL", value=linkedin)
        if st.form_submit_button("Save Profile 💾"):
            if prof:
                ex("UPDATE student_profiles SET bio=?, github=?, linkedin=?, updated_at=NOW() WHERE reg_number=?",
                   (new_bio.strip(), new_github.strip(), new_linkedin.strip(), me['reg']))
            else:
                ex("INSERT INTO student_profiles (reg_number, bio, github, linkedin) VALUES (?,?,?,?)",
                   (me['reg'], new_bio.strip(), new_github.strip(), new_linkedin.strip()))
            st.success("Profile saved!")
            st.rerun()
    st.divider()
    st.subheader("📋 Class Profiles")
    profiles = q("SELECT s.name, s.reg_number, p.bio, p.github, p.linkedin FROM students s LEFT JOIN student_profiles p ON s.reg_number = p.reg_number ORDER BY s.name")
    for p in profiles:
        with st.container(border=True):
            st.markdown(f"**{p['name']}** · `{mask_reg(p['reg_number'])}`")
            if p['bio']: st.caption(p['bio'])
            links = []
            if p['github']: links.append(f"[GitHub]({p['github']})")
            if p['linkedin']: links.append(f"[LinkedIn]({p['linkedin']})")
            if links: st.markdown(" · ".join(links))

# ---------- LEADERBOARD ----------
elif page == "🏆 Leaderboard":
    st.title("🏆 Contribution Leaderboard")
    st.write("Celebrating classmates who help the squad learn! 🤝")
    rows = q("""
        SELECT name, COUNT(*) as pts FROM (
            SELECT name FROM questions
            UNION ALL SELECT reply_name AS name FROM replies
            UNION ALL SELECT uploader AS name FROM resources
            UNION ALL SELECT uploader AS name FROM lecture_bps
            UNION ALL SELECT creator_name AS name FROM study_groups
        ) t WHERE name IS NOT NULL GROUP BY name ORDER BY pts DESC LIMIT 20
    """)
    if not rows:
        st.info("No contributions yet.")
    else:
        for i, r in enumerate(rows, 1):
            emoji = "🥇" if i == 1 else "🥈" if i == 2 else "🥉" if i == 3 else "🏅"
            st.markdown(f"{emoji} **{r['name']}** — {r['pts']} points")

# ---------- TIMETABLE EDITOR ----------
elif page == "🧮 Timetable Editor":
    if not is_admin:
        st.error("⛔ Admin only.")
        st.stop()
    st.title("🧮 Timetable Editor")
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
    st.divider()
    for r in q("SELECT id, day_name, time_str, unit_code, unit_name, venue FROM timetable_lectures ORDER BY day_name, start_h, start_m"):
        c1, c2 = st.columns([5, 1])
        c1.markdown(f"**{r['day_name']}** · {r['time_str']} — **{r['unit_code']}** · {r['unit_name']} @ {r['venue'] or 'TBC'}")
        if c2.button("🗑️", key=f"del_tt_{r['id']}"):
            ex("DELETE FROM timetable_lectures WHERE id=?", (r['id'],))
            st.rerun()

# ---------- ADMIN CLEANUP ----------
elif page == "🧹 Admin Cleanup":
    if not is_admin:
        st.error("⛔ Admin only.")
        st.stop()
    st.title("🧹 Admin Cleanup Tools")
    with st.form("cleanup_form"):
        days = st.number_input("Delete records older than X days", min_value=1, max_value=365, value=30)
        table = st.selectbox("Which table?", ["chat", "confessions", "private_messages", "replies"])
        confirm = st.checkbox("I understand this is permanent")
        if st.form_submit_button("Delete Old Records 🗑️"):
            if not confirm:
                st.warning("Please confirm first.")
            else:
                cutoff = (datetime.now(EAT) - timedelta(days=int(days))).isoformat()
                ex(f"DELETE FROM {table} WHERE date < ?", (cutoff,))
                st.success(f"Deleted old records from {table}.")
                st.rerun()

# ---------- ADMIN ANALYTICS ----------
elif page == "📊 Admin Analytics":
    if not is_admin:
        st.error("⛔ Access Denied.")
        st.stop()
    st.title("📊 Admin Analytics Dashboard")
    col1, col2, col3, col4 = st.columns(4)
    col1.metric("Students", q("SELECT COUNT(*) as c FROM students")[0]['c'])
    col2.metric("Questions", q("SELECT COUNT(*) as c FROM questions")[0]['c'])
    col3.metric("Replies", q("SELECT COUNT(*) as c FROM replies")[0]['c'])
    col4.metric("Resources", q("SELECT COUNT(*) as c FROM resources")[0]['c'])
    st.divider()
    st.subheader("📣 Broadcast a Notification")
    with st.form("broadcast_form", clear_on_submit=True):
        target = st.text_input("Target reg number (blank = ALL)")
        broadcast_msg = st.text_area("Broadcast message")
        if st.form_submit_button("Send Broadcast 📢"):
            if broadcast_msg.strip():
                if target.strip():
                    ex("INSERT INTO notifications (user_reg, message, is_broadcast) VALUES (?, ?, TRUE)",
                       (norm_reg(target), broadcast_msg.strip()[:1000]))
                else:
                    for r in q("SELECT reg_number FROM students"):
                        ex("INSERT INTO notifications (user_reg, message, is_broadcast) VALUES (?, ?, TRUE)",
                           (r['reg_number'], broadcast_msg.strip()[:1000]))
                st.success("Broadcast sent.")
                st.rerun()
    st.divider()
    st.subheader("🗂️ Broadcast History & Management")
    broadcasts = q("SELECT id, user_reg, message, date, is_read FROM notifications WHERE is_broadcast = TRUE ORDER BY id DESC LIMIT 50")
    if not broadcasts:
        st.info("No broadcasts sent yet.")
    for b in broadcasts:
        c1, c2 = st.columns([6, 1])
        with c1:
            status = "🟢 Read" if b['is_read'] else "🔵 Unread"
            st.markdown(f"<div class='broadcast-card'><div>{render_markdown_clean(b['message'])}</div><div class='meta'>📤 To: <b>{safe(b['user_reg'])}</b> · {status} · 🕒 {b['date'].strftime('%Y-%m-%d %I:%M %p')}</div></div>", unsafe_allow_html=True)
        with c2:
            if st.button("🗑️ Delete", key=f"del_broadcast_{b['id']}"):
                ex("DELETE FROM notifications WHERE id=?", (b['id'],))
                st.rerun()

# ---------- ATTENDANCE REPORT (ADMIN) ----------
elif page == "📋 Attendance Report":
    if not is_admin:
        st.error("⛔ Admin only.")
        st.stop()
    st.title("📋 Attendance Report")
    all_dates = [r['date'] for r in q("SELECT DISTINCT date FROM attendance ORDER BY date DESC")]
    if not all_dates:
        st.info("No attendance data recorded yet.")
    else:
        sel_date = st.selectbox("Filter by date", ["All dates"] + all_dates)
        if sel_date == "All dates":
            rows = q("""
                SELECT a.reg_number, s.name, a.lecture_code, a.date
                FROM attendance a LEFT JOIN students s ON a.reg_number = s.reg_number
                ORDER BY a.date DESC, a.lecture_code
            """)
        else:
            rows = q("""
                SELECT a.reg_number, s.name, a.lecture_code, a.date
                FROM attendance a LEFT JOIN students s ON a.reg_number = s.reg_number
                WHERE a.date = ? ORDER BY a.lecture_code
            """, (sel_date,))
        if not rows:
            st.warning("No attendance records for this filter.")
        else:
            st.success(f"Total attendance records: {len(rows)}")
            summary = {}
            for r in rows:
                summary.setdefault(r['lecture_code'], []).append(f"{r['name'] or r['reg_number']} ({r['reg_number']})")
            for code, names in summary.items():
                with st.container(border=True):
                    st.markdown(f"### {code} — {len(names)} student(s)")
                    for n in names:
                        st.markdown(f"- {n}")
            buf = io.StringIO()
            writer = csv.writer(buf)
            writer.writerow(["reg_number", "name", "lecture_code", "date"])
            for r in rows:
                writer.writerow([r['reg_number'], r['name'] or "", r['lecture_code'], r['date']])
            st.download_button("⬇️ Download Attendance CSV", data=buf.getvalue().encode("utf-8"),
                               file_name="attendance_report.csv", mime="text/csv")
