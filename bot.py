import os
import re
import json
import time
import copy
import uuid
import random
import html as htmllib
import datetime
import threading
import functools
import pytz
import telebot
from telebot import types
import requests
import feedparser
from flask import Flask

# =====================================================================
#  HERMES PERSONAL ROUTINE & STUDY COACH
#  UPPSC + Coding | 9 AM–1 AM | Anti-Reel & "RAM Mat Jalao"
#  45-Min Sessions | Movie Gate | 1-3-7 Revision | Sunday Revision Day
#  Random Subah/Shaam News | 4 PM Khana | 6 PM Exercise + Worry Time
# =====================================================================

# ================= 1. CONFIGURATION =================
BOT_TOKEN = os.environ.get("TELEGRAM_BOT_TOKEN")
GROQ_API_KEY = os.environ.get("LLM_API_KEY")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-20b")
PORT = int(os.environ.get("PORT", 8080))
RENDER_URL = os.environ.get("RENDER_EXTERNAL_URL")
UPSTASH_URL = os.environ.get("UPSTASH_REDIS_REST_URL")      # optional cloud persistence
UPSTASH_TOKEN = os.environ.get("UPSTASH_REDIS_REST_TOKEN")  # optional
REMOTE_KEY = os.environ.get("STATE_KEY", "hermes_state_v1")
STATE_FILE = "hermes_state.json"

IST = pytz.timezone("Asia/Kolkata")
START_TIME = datetime.datetime.now(IST)
LOCK = threading.RLock()

# Schedule boundaries (IST)
DAY_ROLLOVER_HOUR = 0          # 12:00 AM–12:00 AM exact midnight-to-midnight day calculation
WAKE_HOUR = 9                  # 9:00 AM: no auto messages before this
SLEEP_GATE_HOUR = 1            # 1:00 AM: sleep gate starts
CHECKIN_HOURS = (12, 15, 21)   # 12 PM & 3 PM (day 5 by 6 PM), 7 PM catch-up (6-9 PM), 9 PM (Maths & Code)
CATCHUP_HOUR = 19              # 7:00 PM: reminds about any missed day task + 45m follow-up
DEFAULT_SESSION_MIN = 45
MOVIE_PAUSE_MIN = 120          # 2 hours
WORRY_MIN = 15
MEAL_HOUR = 16                 # 4:00 PM
RESET_HOUR = 18                # 6:00 PM
WIND_DOWN_HM = (0, 45)         # 12:45 AM
DAY_WRAP_HM = (23, 55)         # 11:55 PM: "aaj ka time khatam — kitna kiya, kitna skip kiya"

# Day (9 AM–6 PM): Reasoning -> PYQ Mixed -> Current Affairs -> UPPSC Special -> UPPSC Chapterwise
# Missed day task? 6–9 PM catch-up (7 PM + 45m follow-up)
# Night (9 PM+): Maths -> Code Study
DEFAULT_TASKS = [
    {"id": "reasoning", "label": "🧩 Reasoning", "slot": "day"},
    {"id": "pyq", "label": "📝 PYQ Mixed", "slot": "day"},
    {"id": "ca", "label": "📰 Current Affairs", "slot": "day"},
    {"id": "uppsc", "label": "📚 UPPSC Special", "slot": "day"},
    {"id": "uppsc_ch", "label": "📖 UPPSC Chapterwise", "slot": "day"},
    {"id": "maths", "label": "📐 Maths", "slot": "night"},
    {"id": "code", "label": "💻 Code Study", "slot": "night"},
    {"id": "water_am", "label": "💧 Subah Paani & No Reels", "slot": "habit"},
    {"id": "exercise", "label": "🏃 Exercise / Bahar Walk", "slot": "habit"},
]

TASK_MATCH_KEYWORDS = {
    "uppsc_ch": ("chapterwise", "chapter wise", "ch-", "ch ", "polity", "history", "geography", "economy", "science", "chapter"),
    "uppsc": ("uppsc special", "up special", "uppsc", "special"),
    "reasoning": ("reasoning", "reason", "puzzle", "syllogism", "coding decoding"),
    "pyq": ("pyq", "mixed paper", "previous year", "mock"),
    "ca": ("current affair", "current affairs", "ca ", "news revise"),
    "maths": ("maths", "math", "quant", "percentage", "ratio", "number system"),
    "code": ("code", "coding", "python", "js", "script", "project", "dsa", "program"),
}

RAM_LINES = [
    "🧠 Reel/Shorts mat dekhna — <b>RAM jaayega!</b>",
    "🚫 Faltu kisi se behas mat karna — <b>RAM jaayega!</b>",
    "⚡ Apna kaam karo, apna <b>RAM mat jalao!</b>",
    "📵 Phone side rakho — ek Reel nahi, seedha focus!",
    "🔥 Shant dimag + deep kaam = jeet. <b>RAM bachao!</b>",
]

WATER_SNACK_LINES = [
    "💧 1 glass <b>paani piyo</b>! Body & dimag dono charge honge.",
    "💧 Paani piya ya bhool gaye? Abhi 1 glass pi lo.",
    "🥜 Thoda halka <b>snacks / fruit / dry fruits</b> kha lo aur paani piyo.",
    "💧 Break lo: paani piyo, aankhein door dekho, seedhe baitho.",
    "🍎 Halka snack time? Khaali pet mat padho — paani + kuch healthy le lo.",
]

LOW_MODE_TARGETS = (
    "🛟 <b>NO-ZERO-DAY (Rescue Mode)</b>\n"
    "Aaj heavy mat lo — bas ye minimum karke streak bachao:\n"
    "• 💻 15 min Code\n"
    "• 📝 10 PYQ\n"
    "• 🔁 1 topic revise\n"
    "• 💧 Paani + 🚫 No Reels (RAM bachao!)"
)

NEWS_FEEDS = {
    "🇮🇳 India Top": "https://news.google.com/rss/headlines/section/topic/NATION?hl=en-IN&gl=IN&ceid=IN:en",
    "🌍 World": "https://news.google.com/rss/headlines/section/topic/WORLD?hl=en-IN&gl=IN&ceid=IN:en",
    "💻 Tech & AI": "https://news.google.com/rss/headlines/section/topic/TECHNOLOGY?hl=en-IN&gl=IN&ceid=IN:en",
    "📰 Current Affairs": "https://news.google.com/rss/search?q=India+current+affairs+UPPSC+government+policy&hl=en-IN&gl=IN&ceid=IN:en",
}

# Only instantiate TeleBot when token is present (allows importing for syntax/unit checks)
bot = telebot.TeleBot(BOT_TOKEN, threaded=True) if BOT_TOKEN else None

# ================= 2. FLASK SERVER + KEEP ALIVE =================
server = Flask(__name__)

@server.route("/")
def home():
    return "Hermes Study & Routine Coach is Running 24/7!"

@server.route("/health")
def health():
    return {"status": "healthy", "time": now_ist().strftime("%H:%M:%S")}

def run_web_server():
    server.run(host="0.0.0.0", port=PORT)

def keep_alive_loop():
    """Render free tier so na jaye isliye khud ko ping karta hai."""
    while True:
        time.sleep(600)
        if RENDER_URL:
            try:
                requests.get(RENDER_URL + "/health", timeout=15)
            except Exception:
                pass

# ================= 3. TIME HELPERS =================
def now_ist():
    return datetime.datetime.now(IST)

def esc(x):
    return htmllib.escape(str(x), quote=False)

def routine_date(dt=None):
    """Exact midnight-to-midnight day (12:00 AM–11:59 PM IST)."""
    dt = dt or now_ist()
    return dt.date()

def today_key(dt=None):
    return routine_date(dt).isoformat()

def tomorrow_key(dt=None):
    return (routine_date(dt) + datetime.timedelta(days=1)).isoformat()

def is_sunday(dt=None):
    return routine_date(dt).weekday() == 6

def is_quiet_hours(dt=None):
    """Quiet hours: 1:00 AM to 8:59 AM IST (Sleep Gate itself runs at 1:00 AM until YES)."""
    dt = dt or now_ist()
    return SLEEP_GATE_HOUR <= dt.hour < WAKE_HOUR

def fmt_uptime():
    secs = int((now_ist() - START_TIME).total_seconds())
    d, r = divmod(secs, 86400)
    h, r = divmod(r, 3600)
    m = r // 60
    txt = (f"{d} din " if d else "") + f"{h} ghante {m} minute"
    return txt, secs / 3600

def rand_time_hm(h1, m1, h2, m2):
    a = h1 * 60 + m1
    b = h2 * 60 + m2
    pick = random.randint(a, b)
    return f"{pick // 60:02d}:{pick % 60:02d}"

def minutes_since_midnight(dt=None):
    dt = dt or now_ist()
    return dt.hour * 60 + dt.minute

# ================= 4. STATE (file + optional Upstash cloud) =================
DEFAULT_STATE = {
    "alerts_active": True,
    "city": "Delhi",
    "exam_date": None,
    "exam_name": "UPPSC",
    "last_heartbeat": None,
    "tasks": copy.deepcopy(DEFAULT_TASKS),
    "current_day": "",
    "daily_done": {},          # {task_id: True}
    "history": {},             # {day_key: {"done": [...], "total": int, "missed": [...], "logs": [...], "sessions": [...], "low_mode": bool}}
    "missed_yesterday": [],    # list of task labels carried forward
    "awake_today": False,      # True once user says "uth gaya" or clicks Wake button
    "last_wake_ping": 0,       # repeats wake ping until user wakes up (even if late!)
    "morning_ready": False,    # True once paani + exercise done & Reasoning started
    "morning_shown_ts": 0,
    "low_mode": False,
    "sleeping_day": "",        # day_key for which user confirmed YES at 1 AM sleep gate
    "sleep_snooze_until": 0,
    "last_sleep_ping": 0,
    "meal_done": False,
    "meal_snooze_until": 0,
    "meal_last_ping": 0,
    "meal_pings": 0,
    "reset_done": False,
    "active_session": None,    # {"kind": "study"|"movie"|"worry"|"break", "label": str, "start_ts": float, "end_ts": float, "min": int, "add_topic": bool}
    "last_ended_session": None,  # stores last expired study session so callback_data stays tiny
    "pending_movie": None,     # label awaiting confirmation
    "topics": [],              # [{"id": str, "name": str, "studied_on": "YYYY-MM-DD", "done_stages": [1,3,7]}]
    "notes": [],               # [{"id": str, "text": str, "due_day": "YYYY-MM-DD", "done": False}]
    "worries": [],             # [{"id": str, "text": str, "day": "YYYY-MM-DD", "ts": float}]
    "daily_logs": [],          # ["text", ...]
    "wrap_target_day": "",     # day_key for which 11:55 PM log reply should be saved
    "awaiting_wrap_log": False,
    "awaiting_worry_text": False,
    "skipped_today": [],       # task_ids deferred during one-by-one check-ins
    "jobs_done": {},           # {job_name: day_key}
    "news_schedule": {"day": "", "morning": "10:15", "evening": "18:45"},
    "next_water_ts": 0,
    "next_phone_ts": 0,
    "session_prompt_after": 0,
    "streak": 0,
}

state = copy.deepcopy(DEFAULT_STATE)
PERSIST_MODE = "Local file (Render restart pe reset ho sakta hai)"
_DIRTY = threading.Event()
ALERTS_ACTIVE = True

def merge_defaults(loaded, default):
    for k, v in default.items():
        if k not in loaded:
            loaded[k] = copy.deepcopy(v)
        elif isinstance(v, dict) and isinstance(loaded[k], dict):
            merge_defaults(loaded[k], v)
    return loaded

def remote_cmd(cmd):
    r = requests.post(
        UPSTASH_URL,
        headers={"Authorization": f"Bearer {UPSTASH_TOKEN}"},
        json=cmd,
        timeout=10,
    )
    return r.json()

def load_state():
    global state, ALERTS_ACTIVE, PERSIST_MODE
    loaded = None
    if UPSTASH_URL and UPSTASH_TOKEN:
        try:
            res = remote_cmd(["GET", REMOTE_KEY])
            if res.get("result"):
                loaded = json.loads(res["result"])
            PERSIST_MODE = "Cloud (Upstash) ✅ restart pe data safe"
        except Exception as e:
            print(f"Cloud load error: {e}")
            PERSIST_MODE = "Cloud connect nahi hua ⚠️ (local file use ho rahi hai)"
    if loaded is None:
        try:
            if os.path.exists(STATE_FILE):
                with open(STATE_FILE, encoding="utf-8") as f:
                    loaded = json.load(f)
        except Exception as e:
            print(f"State load error: {e}")
    if isinstance(loaded, dict):
        state = merge_defaults(loaded, DEFAULT_STATE)
        # Migrate cleanly from old state / older task schema while preserving custom c_* tasks
        existing = state.get("tasks") if isinstance(state.get("tasks"), list) else []
        if not existing or not any(t.get("id") == "uppsc_ch" for t in existing):
            custom = [t for t in existing if str(t.get("id", "")).startswith("c_")]
            state["tasks"] = copy.deepcopy(DEFAULT_TASKS) + custom
    ALERTS_ACTIVE = state.get("alerts_active", True)

def save_state():
    try:
        with LOCK:
            state["alerts_active"] = ALERTS_ACTIVE
            with open(STATE_FILE, "w", encoding="utf-8") as f:
                json.dump(state, f, ensure_ascii=False)
        _DIRTY.set()
    except Exception as e:
        print(f"State save error: {e}")

def remote_sync_loop():
    if not (UPSTASH_URL and UPSTASH_TOKEN):
        return
    while True:
        time.sleep(20)
        if _DIRTY.is_set():
            _DIRTY.clear()
            try:
                with LOCK:
                    snap = json.dumps(state, ensure_ascii=False)
                remote_cmd(["SET", REMOTE_KEY, snap])
            except Exception as e:
                print(f"Cloud save error: {e}")
                _DIRTY.set()

DOWNTIME_NOTE = ""

def heartbeat_loop():
    while True:
        with LOCK:
            state["last_heartbeat"] = now_ist().isoformat()
        save_state()
        time.sleep(60)

# ================= 5. TELEGRAM SEND HELPERS =================
def chunk_text(text, limit=3800):
    chunks, cur = [], ""
    for line in str(text).split("\n"):
        while len(line) > limit:
            if cur:
                chunks.append(cur)
                cur = ""
            chunks.append(line[:limit])
            line = line[limit:]
        if len(cur) + len(line) + 1 > limit:
            chunks.append(cur)
            cur = ""
        cur += line + "\n"
    if cur.strip():
        chunks.append(cur)
    chunks = [c.rstrip("\n") for c in chunks if c.strip()]
    return chunks or [""]

def send(chat_id, text, html=False, reply_markup=None):
    if not bot:
        print(f"[SEND -> {chat_id}] {text}")
        return
    parts = chunk_text(text)
    for i, p in enumerate(parts):
        kb = reply_markup if i == len(parts) - 1 else None
        try:
            bot.send_message(chat_id, p, parse_mode="HTML" if html else None, reply_markup=kb)
        except Exception as e:
            print(f"Send error: {e}")
            if html:
                try:
                    plain = htmllib.unescape(re.sub(r"<[^>]+>", "", p))
                    bot.send_message(chat_id, plain, reply_markup=kb)
                except Exception as e2:
                    print(f"Plain send error: {e2}")

def notify(text, html=True, reply_markup=None):
    if CHAT_ID and ALERTS_ACTIVE:
        send(CHAT_ID, text, html=html, reply_markup=reply_markup)

def edit_markup(call, new_markup=None):
    if not bot:
        return
    try:
        bot.edit_message_reply_markup(call.message.chat.id, call.message.message_id, reply_markup=new_markup)
    except Exception:
        pass

def is_owner(message):
    if not CHAT_ID:
        return True
    return str(message.chat.id) == str(CHAT_ID)

def is_owner_call(call):
    if not CHAT_ID:
        return True
    return str(call.message.chat.id) == str(CHAT_ID)

def make_kb(rows):
    """rows: list of list of (text, callback_data)."""
    kb = types.InlineKeyboardMarkup()
    for row in rows:
        kb.row(*[types.InlineKeyboardButton(text, callback_data=data) for text, data in row])
    return kb

# ================= 6. DAY ROLLOVER, TASKS, REVISIONS =================
def ensure_news_schedule(day):
    ns = state.get("news_schedule", {})
    if ns.get("day") != day:
        state["news_schedule"] = {
            "day": day,
            "morning": rand_time_hm(9, 15, 11, 30),
            "evening": rand_time_hm(17, 30, 20, 0),
        }

def schedule_next_water(from_ts=None):
    base = from_ts or time.time()
    state["next_water_ts"] = base + random.randint(75, 135) * 60

def schedule_next_phone(from_ts=None):
    base = from_ts or time.time()
    state["next_phone_ts"] = base + random.randint(95, 165) * 60

def roll_day(dt=None):
    """Finalizes previous day (records missed tasks & streak) and resets for the new day."""
    dt = dt or now_ist()
    day = today_key(dt)
    with LOCK:
        prev = state.get("current_day", "")
        if prev == day:
            ensure_news_schedule(day)
            return False
        if prev:
            prev_dt = datetime.date.fromisoformat(prev)
            tasks = list(state.get("tasks", DEFAULT_TASKS))
            done_map = state.get("daily_done", {})
            # On Sunday, missed items aren't stacked onto Monday regular list
            if prev_dt.weekday() == 6:
                done_ids = [k for k, v in done_map.items() if v]
                state["history"][prev] = {
                    "done": done_ids,
                    "total": len(done_ids),
                    "missed": [],
                    "logs": list(state.get("daily_logs", [])),
                    "sunday": True,
                    "low_mode": bool(state.get("low_mode")),
                }
                state["missed_yesterday"] = []
            else:
                done_labels = [t["label"] for t in tasks if done_map.get(t["id"])]
                missed_labels = [t["label"] for t in tasks if not done_map.get(t["id"])]
                state["history"][prev] = {
                    "done": done_labels,
                    "total": len(tasks),
                    "missed": missed_labels,
                    "logs": list(state.get("daily_logs", [])),
                    "sunday": False,
                    "low_mode": bool(state.get("low_mode")),
                }
                state["missed_yesterday"] = missed_labels
                if len(done_labels) >= max(1, len(tasks) // 2) or state.get("low_mode") and done_labels:
                    state["streak"] = state.get("streak", 0) + 1
                else:
                    state["streak"] = 0
            # Keep last 30 days of history
            if len(state["history"]) > 30:
                for old_k in sorted(state["history"].keys())[:-30]:
                    state["history"].pop(old_k, None)

        state["current_day"] = day
        state["daily_done"] = {}
        state["awake_today"] = False
        state["last_wake_ping"] = 0
        state["morning_ready"] = False
        state["morning_shown_ts"] = 0
        state["low_mode"] = False
        state["meal_done"] = False
        state["meal_snooze_until"] = 0
        state["meal_last_ping"] = 0
        state["meal_pings"] = 0
        state["reset_done"] = False
        state["active_session"] = None
        state["pending_movie"] = None
        state["daily_logs"] = []
        state["skipped_today"] = []
        # Keep awaiting_wrap_log alive just after 11:55 PM -> midnight rollover
        if not state.get("awaiting_wrap_log"):
            state["wrap_target_day"] = ""
        state["awaiting_worry_text"] = False
        # Clear worries older than 2 days
        cutoff = (routine_date(dt) - datetime.timedelta(days=2)).isoformat()
        state["worries"] = [w for w in state.get("worries", []) if w.get("day", "") >= cutoff]
        # Prune topics older than 30 days that completed all 3 stages
        t_cut = (routine_date(dt) - datetime.timedelta(days=30)).isoformat()
        state["topics"] = [
            tp for tp in state.get("topics", [])
            if tp.get("studied_on", "") >= t_cut or len(tp.get("done_stages", [])) < 3
        ]
        # Prune completed notes older than 7 days
        n_cut = (routine_date(dt) - datetime.timedelta(days=7)).isoformat()
        state["notes"] = [
            n for n in state.get("notes", [])
            if not n.get("done") or n.get("due_day", "") >= n_cut
        ]
        ensure_news_schedule(day)
        schedule_next_water()
        schedule_next_phone()
        save_state()
        return True

def add_topic(name, dt=None):
    name = name.strip()
    if not name:
        return None
    day = today_key(dt)
    with LOCK:
        # Avoid exact duplicate on same day
        for tp in state["topics"]:
            if tp["name"].lower() == name.lower() and tp["studied_on"] == day:
                return tp
        item = {
            "id": uuid.uuid4().hex[:6],
            "name": name[:120],
            "studied_on": day,
            "done_stages": [],
        }
        state["topics"].append(item)
        state["topics"] = state["topics"][-150:]
        save_state()
        return item

def due_revisions(dt=None):
    """Returns topics due for 1/3/7 day spaced revision on routine_date(dt)."""
    today_d = routine_date(dt)
    due = []
    with LOCK:
        for tp in state.get("topics", []):
            try:
                sd = datetime.date.fromisoformat(tp["studied_on"])
            except Exception:
                continue
            age = (today_d - sd).days
            done = tp.get("done_stages", [])
            for stage in (1, 3, 7):
                if age >= stage and stage not in done:
                    due.append({"topic": tp, "stage": stage, "age": age})
                    break
    return due

def sunday_revision_items(dt=None):
    """All topics studied in the last 7 days + missed tasks from last 6 days."""
    today_d = routine_date(dt)
    week_ago = (today_d - datetime.timedelta(days=7)).isoformat()
    with LOCK:
        topics = [tp for tp in state.get("topics", []) if tp.get("studied_on", "") >= week_ago]
        missed_set = []
        seen = set()
        for k in sorted(state.get("history", {}).keys()):
            if k >= week_ago:
                for m in state["history"][k].get("missed", []):
                    if m not in seen:
                        seen.add(m)
                        missed_set.append(m)
    return topics, missed_set

def due_notes(dt=None):
    day = today_key(dt)
    with LOCK:
        return [n for n in state.get("notes", []) if not n.get("done") and n.get("due_day", "") <= day]

def pending_tasks():
    with LOCK:
        if is_sunday():
            return []
        done = state.get("daily_done", {})
        return [t for t in state.get("tasks", DEFAULT_TASKS) if not done.get(t["id"])]

def done_tasks():
    with LOCK:
        done = state.get("daily_done", {})
        return [t for t in state.get("tasks", DEFAULT_TASKS) if done.get(t["id"])]

def exam_countdown_line(dt=None):
    with LOCK:
        ed = state.get("exam_date")
        ename = state.get("exam_name", "UPPSC")
    if not ed:
        return ""
    try:
        target = datetime.date.fromisoformat(ed)
        days = (target - routine_date(dt)).days
        if days > 0:
            return f"🎯 <b>{esc(ename)}</b> tak <b>{days} din</b> bache hain"
        if days == 0:
            return f"🎯 <b>Aaj {esc(ename)} ka din hai! All the best!</b>"
    except Exception:
        pass
    return ""

# ================= 7. MESSAGE BUILDERS =================
def build_checklist_msg(header=None):
    roll_day()
    if is_sunday():
        return build_sunday_msg(header or "🔁 <b>SUNDAY = ONLY REVISION DAY</b>")

    with LOCK:
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        streak = state.get("streak", 0)
        low = state.get("low_mode", False)

    done_cnt = sum(1 for t in tasks if done_map.get(t["id"]))
    lines = [header or "📋 <b>AAJ KA TASK CHECKLIST</b>"]
    ex_line = exam_countdown_line()
    if ex_line:
        lines.append(ex_line)
    if low:
        lines.append("🛟 <i>Rescue Mode ON (minimum targets)</i>")
    lines.append(f"Progress: <b>{done_cnt}/{len(tasks)} Done</b> | Streak: 🔥 {streak} din")
    lines.append("─────────────────────")
    rows = []
    for t in tasks:
        ok = bool(done_map.get(t["id"]))
        mark = "✅" if ok else "⬜"
        lines.append(f"{mark} {esc(t['label'])}")
        btn_txt = f"{'✅' if ok else '⬜'} {t['label']}"
        rows.append([(btn_txt[:42], f"t:{t['id']}")])

    revs = due_revisions()
    if revs:
        lines.append("\n🔁 <b>Aaj Revision Due (1-3-7 din):</b>")
        for r in revs[:6]:
            tp = r["topic"]
            lines.append(f"• {esc(tp['name'])} ({r['age']} din pehle)")
            rows.append([(f"🔁 Revised: {tp['name'][:28]}", f"rev:{tp['id']}:{r['stage']}")])

    if done_cnt == len(tasks):
        lines.append("\n🎉 <b>Zabardast! Aaj ke saare tasks complete!</b>\n" + random.choice(RAM_LINES))
    else:
        lines.append("\n<i>Tick karte hi uska reminder band ho jayega.</i>\n" + random.choice(RAM_LINES))

    rows.append([("⏱️ 45m Focus Start", "sess:start45")])
    return "\n".join(lines), make_kb(rows)

def build_sunday_msg(header="🔁 <b>SUNDAY = ONLY REVISION DAY</b>"):
    topics, missed = sunday_revision_items()
    revs = due_revisions()
    lines = [
        header,
        "Aaj koi naya chapter ya heavy load nahi — <b>sirf pure hafte ka revision!</b>",
        "─────────────────────",
    ]
    rows = []
    if topics:
        lines.append("<b>📚 Is hafte padhe Topics / PYQs:</b>")
        for tp in topics[:12]:
            lines.append(f"• {esc(tp['name'])} ({tp['studied_on']})")
        for r in revs[:6]:
            tp = r["topic"]
            rows.append([(f"🔁 Revised: {tp['name'][:28]}", f"rev:{tp['id']}:{r['stage']}")])
    else:
        lines.append("• Is hafte koi specific topic log nahi hua — apne notes & PYQs revise karo!")
    if missed:
        lines.append("\n<b>⚠️ Is hafte jo tasks miss hue:</b>")
        for m in missed[:8]:
            lines.append(f"• {esc(m)}")
    lines.append("\n💧 Paani piyo, 🏃 Exercise karo, 🚫 No Reels — RAM bachao!")
    rows.append([("⏱️ 45m Revision Start", "sess:start45")])
    return "\n".join(lines), make_kb(rows)

def build_wake_ping_msg():
    return (
        "🌅 <b>Good Morning! Uth gaye kya?</b>\n"
        "Jab tak uthke nahi bologe, tab tak yaad dilata rahunga — padhai ka koi tension nahi, pehle utho!\n\n"
        "<i>Uth jao toh button dabao ya likho \"uth gaya\".</i>",
        make_kb([[("✅ Uth gaya!", "am:awake")]]),
    )

def build_morning_msg():
    roll_day()
    lines = [
        "🙌 <b>Uth gaye! Shabash!</b>",
        "Ab seedha sab kuch mat socho — <b>bas ye 3 step se shuru karo:</b>\n",
        "1️⃣ <b>Paani piyo</b> (1–2 glass)",
        "2️⃣ <b>Exercise / thoda stretch</b> karo",
        "3️⃣ <b>🚫 NO Reels / Shorts</b> (RAM jaayega! Faltu behas bhi mat karna)",
        "\nUske baad <b>🧩 Reasoning</b> se start karo! Baaki kaam main <b>ek-ek karke karne ke baad</b> yaad dilaunga.",
    ]
    ex_line = exam_countdown_line()
    if ex_line:
        lines.append("\n" + ex_line)

    rows = [
        [("✅ Paani & Exercise Done → Reasoning", "am:ready")],
        [("⏱️ 45m Reasoning Start", "am:reason45")],
    ]
    with LOCK:
        missed = list(state.get("missed_yesterday", []))
    if missed:
        lines.append(f"\n📌 <i>Kal {len(missed)} kaam miss hua tha — pehle aaj ka paani, exercise & Reasoning nipatao, baaki yaad dila dunga.</i>")

    notes = due_notes()
    if notes:
        lines.append("\n📝 <b>Kal ke Notes:</b>")
        for n in notes[:4]:
            lines.append(f"• {esc(n['text'])}")
            rows.append([(f"✅ Note Done: {n['text'][:28]}", f"note:{n['id']}")])

    revs = due_revisions()
    if revs:
        lines.append(f"\n🔁 <i>Aaj {len(revs)} topic revision due hai — Reasoning ke baad bataunga.</i>")

    if is_sunday():
        lines.append("\n🗓️ <i>Aaj Sunday hai = ONLY Revision Day!</i>")

    return "\n".join(lines), make_kb(rows)

def match_task_id_from_label(label):
    low = str(label or "").lower()
    for tid, kws in TASK_MATCH_KEYWORDS.items():
        if any(k in low for k in kws):
            return tid
    return None

def get_task_slot(task):
    if task.get("slot"):
        return task["slot"]
    if task.get("id") in ("reasoning", "pyq", "ca", "uppsc", "uppsc_ch"):
        return "day"
    if task.get("id") in ("maths", "code"):
        return "night"
    return "day"

def next_single_task(dt=None, respect_skipped=True):
    """Returns ONE pending task in calm order without dumping the whole list.
    Day (9 AM–8:59 PM): Reasoning -> PYQ Mixed -> Current Affairs -> UPPSC Special
    Night (9 PM–11:54 PM): Maths -> Code Study (then any remaining day tasks)
    """
    dt = dt or now_ist()
    if is_sunday(dt):
        return None
    with LOCK:
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done = state.get("daily_done", {})
        skipped = set(state.get("skipped_today", [])) if respect_skipped else set()

    def pick(pool):
        for t in pool:
            if not done.get(t["id"]) and t["id"] not in skipped:
                return t
        return None

    day_pool = [t for t in tasks if get_task_slot(t) == "day"]
    night_pool = [t for t in tasks if get_task_slot(t) == "night"]
    if dt.hour >= 21:
        return pick(night_pool) or pick(day_pool)
    return pick(day_pool)

def build_one_task_msg(header=None, dt=None, respect_skipped=True, dynamic=False):
    """Gentle one-task-at-a-time prompt so the user never feels overwhelmed."""
    dt = dt or now_ist()
    roll_day(dt)
    if is_sunday(dt):
        return build_sunday_msg(header or "🔁 <b>SUNDAY = ONLY REVISION DAY</b>")

    task = next_single_task(dt, respect_skipped=respect_skipped)
    if not task and respect_skipped:
        task = next_single_task(dt, respect_skipped=False)

    if not task:
        if dt.hour < 21:
            txt = (
                f"{header or '✅ <b>SHABASH!</b>'}\n"
                "Din ke saare 5 subjects ho gaye! 🎉\n"
                "Ab paani piyo, fresh ho — raat <b>9:00 PM</b> ke baad <b>Maths & Code</b> karenge.\n\n"
                + random.choice(RAM_LINES)
            )
            return txt, make_kb([[("⏱️ 45m Extra Focus", "sess:start45")]])
        txt = (
            f"{header or '🎉 <b>LEGEND!</b>'}\n"
            "Aaj ke saare subjects complete ho gaye!\n"
            "11:55 PM par final report aayegi. " + random.choice(RAM_LINES)
        )
        return txt, None

    ex_line = exam_countdown_line(dt)
    if dt.hour >= 21 and get_task_slot(task) == "night":
        slot_note = "🌙 <i>Raat 9+ block (Maths & Code)</i>\n"
    elif dt.hour < 18 and get_task_slot(task) == "day":
        slot_note = "🎯 <i>6:00 PM tak din ke 5 nipatane hain (warna 6–9 PM me jayega)</i>\n"
    elif 18 <= dt.hour < 21 and get_task_slot(task) == "day":
        slot_note = "🕖 <i>6–9 PM Catch-up slot (din ka pending)</i>\n"
    else:
        slot_note = ""
    head = build_dynamic_nudge(task["label"]) if dynamic else (header or "🎯 <b>ABHI SIRF YE EK KAAM:</b>")
    lines = [
        head,
        slot_note + f"<b>{esc(task['label'])}</b> — hua ya nahi?",
    ]
    if ex_line:
        lines.append(ex_line)
    if not dynamic:
        lines.append("\n<i>Ek-ek karke nipatate hain, tension mat lo.</i>\n" + random.choice(RAM_LINES))
    kb = make_kb([
        [("✅ Ho gaya", f"qdone:{task['id']}"), ("⏱️ 45m Abhi Kar Raha", f"qgo:{task['id']}")],
        [("⏭️ Skip / Baad Me", f"qskip:{task['id']}")],
    ])
    return "\n".join(lines), kb

def build_day_wrap_msg():
    dt = now_ist()
    day = today_key(dt)
    with LOCK:
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        logs = list(state.get("daily_logs", []))
        streak = state.get("streak", 0)
        state["awaiting_wrap_log"] = True
        state["wrap_target_day"] = day
        save_state()

    study_tasks = [t for t in tasks if get_task_slot(t) in ("day", "night")]
    done_list = [t["label"] for t in tasks if done_map.get(t["id"])]
    skip_list = [t["label"] for t in tasks if not done_map.get(t["id"])]
    study_done = sum(1 for t in study_tasks if done_map.get(t["id"]))

    lines = ["⏰ <b>11:55 PM — AAJ KA TIME KHATAM! (12 AM – 12 AM Report)</b>"]
    if is_sunday(dt):
        lines.append("Sunday Revision Day khatam! Kal fresh week shuru.")
    else:
        lines.append(
            f"Total: <b>{len(done_list)}/{len(tasks)} Kiya</b> | <b>{len(skip_list)} Skip Kiya</b>\n"
            f"Subjects: <b>{study_done}/{len(study_tasks)} Done</b> | Streak: 🔥 {streak} din"
        )
        if done_list:
            lines.append("\n<b>✅ Aaj Kitna Kiya:</b>\n" + "\n".join(f"• {esc(x)}" for x in done_list))
        if skip_list:
            lines.append("\n<b>⏭️ Aaj Kitna Skip Kiya (kal subah yaad dilaunga):</b>\n"
                         + "\n".join(f"• {esc(x)}" for x in skip_list))
    if logs:
        lines.append("\n<b>🧾 Aaj ke Study Logs:</b>\n" + "\n".join(f"• {esc(x)}" for x in logs[-10:]))

    lines.append(
        "\n✍️ <b>Aur kuch kiya aaj?</b> 1 line me likh do, main log kar lunga.\n"
        "<i>(Kal kuch yaad rakhna ho toh likho: \"kal yaad dilana ...\")</i>"
    )
    return "\n".join(lines)

def build_week_report():
    today_d = routine_date()
    lines = ["📊 <b>WEEKLY HONEST REPORT (Pichhle 7 Din)</b>", "─────────────────────"]
    total_done = total_all = 0
    miss_counts = {}
    days_seen = 0
    with LOCK:
        hist = dict(state.get("history", {}))
        # Include today live
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        today_logs = list(state.get("daily_logs", []))
        streak = state.get("streak", 0)
        topics_week = [
            tp for tp in state.get("topics", [])
            if tp.get("studied_on", "") >= (today_d - datetime.timedelta(days=6)).isoformat()
        ]

    for i in range(6, -1, -1):
        d = (today_d - datetime.timedelta(days=i)).isoformat()
        wd = (today_d - datetime.timedelta(days=i)).strftime("%a")
        if i == 0:
            if is_sunday():
                lines.append(f"• {wd} (aaj): Sunday Revision Day ({len(today_logs)} logs)")
            else:
                dc = sum(1 for t in tasks if done_map.get(t["id"]))
                lines.append(f"• {wd} (aaj): {dc}/{len(tasks)} done")
                total_done += dc
                total_all += len(tasks)
                days_seen += 1
            continue
        h = hist.get(d)
        if not h:
            continue
        if h.get("sunday"):
            lines.append(f"• {wd} ({d[5:]}): Sunday Revision")
            continue
        dc = len(h.get("done", []))
        tot = h.get("total", len(tasks))
        lines.append(f"• {wd} ({d[5:]}): {dc}/{tot} done")
        total_done += dc
        total_all += tot
        days_seen += 1
        for m in h.get("missed", []):
            miss_counts[m] = miss_counts.get(m, 0) + 1

    pct = (total_done / total_all * 100) if total_all else 0
    lines.append("─────────────────────")
    lines.append(f"Completion: <b>{pct:.0f}%</b> ({total_done}/{total_all}) | Streak: 🔥 {streak} din")
    lines.append(f"Topics/PYQs logged (7 din): <b>{len(topics_week)}</b>")
    if miss_counts:
        worst = sorted(miss_counts.items(), key=lambda x: x[1], reverse=True)[:3]
        lines.append("⚠️ <b>Sabse zyada miss hua:</b> " + ", ".join(f"{esc(k)} ({v}x)" for k, v in worst))
    lines.append("\nApna kaam karo, apna <b>RAM mat jalao!</b>")
    return "\n".join(lines)

def build_sleep_gate_msg():
    return (
        "🌙 <b>1 baj gaye hain — SO JAO BHAI!</b>\n"
        "Phone rakh do, dimag aur aankhon ko rest do. Subah 9 baje tak shaant rahunga.\n\n"
        "<b>Sone ja rahe ho?</b>",
        make_kb([[("✅ YES, so raha hoon", "sleep:yes"), ("⏰ 15 min aur", "sleep:snooze")]]),
    )

def build_dynamic_nudge(task_label=None):
    """Unpredictable, never-repetitive Hinglish nudge (Groq temp=0.95 + rich randomized fallback)."""
    angles = [
        "gayab kahan ho? reply tak nahi!",
        "sach batao, phone to nahi chala rahe?",
        "kahi Reels dekh ke apna RAM toh nahi jala rahe?",
        "kar kya rahe ho bhai? time waste ho raha hai!",
        "kisi se faltu behas me RAM toh nahi ja raha?",
        "apna kaam chhod ke kis chakkar me pade ho?",
        "silent rehne se exam clear nahi hota — kya status hai?",
        "ek reel se poora ghanta gaya — abhi check-in do!",
        "dimag ki battery bachi hai ya scroll karke khatam kar di?",
        "abhi seat par ho ya bistar me phone chala rahe ho?",
    ]
    if GROQ_API_KEY:
        t_hint = f" Current pending task: {task_label}." if task_label else ""
        prompt = (
            "Write ONE fresh, unpredictable, witty-strict 1-2 line Hinglish check-in message "
            "for a student who hasn't replied in a while. Mix ideas randomly like: "
            "'gayab kahan ho?', 'kar kya rahe ho?', 'phone/reels to nahi chala rahe?', "
            "'apna RAM mat jalao', 'faltu behas ya time waste?'. "
            "Never repeat clichés verbatim, keep it short, punchy, friendly-strict like an elder brother. "
            "No markdown quotes, no hashtags." + t_hint
        )
        try:
            r = requests.post(
                "https://api.groq.com/openai/v1/chat/completions",
                headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
                json={
                    "model": GROQ_MODEL,
                    "messages": [{"role": "user", "content": prompt}],
                    "temperature": 0.95,
                    "max_tokens": 90,
                },
                timeout=15,
            )
            data = r.json()
            if data.get("choices"):
                txt = data["choices"][0]["message"]["content"].strip().strip('"')
                if txt:
                    return esc(txt)
        except Exception:
            pass
    opener = random.choice(angles)
    tail = random.choice(RAM_LINES)
    return f"👀 <b>{esc(opener)}</b>\n{tail}"

def build_phone_check_msg():
    nxt = next_single_task()
    p_txt = f"\n\n<b>Abhi sirf ye ek kaam:</b> {esc(nxt['label'])}" if nxt else ""
    msg = build_dynamic_nudge(nxt["label"] if nxt else None) + p_txt
    kb = make_kb([
        [("📚 Padh raha hoon", "phone:ok"), ("📱 Sorry, rakh raha", "phone:caught")],
        [("☕ 10 min Break", "phone:break")],
    ])
    return msg, kb

# ================= 8. WEATHER & NEWS =================
WMO = {
    0: "☀️ Saaf aasmaan", 1: "🌤️ Mostly saaf", 2: "⛅ Partly cloudy", 3: "☁️ Badal",
    45: "🌫️ Kohra", 48: "🌫️ Kohra", 51: "🌦️ Halki phuhar", 53: "🌦️ Phuhar", 55: "🌧️ Tez phuhar",
    61: "🌧️ Halki barish", 63: "🌧️ Barish", 65: "🌧️ Tez barish", 71: "❄️ Halki barfbari",
    73: "❄️ Barfbari", 75: "❄️ Tez barfbari", 80: "🌦️ Baarish ke jhonke", 81: "🌧️ Tez jhonke",
    82: "⛈️ Bahut tez barish", 95: "⛈️ Aandhi-toofan", 96: "⛈️ Toofan + ole", 99: "⛈️ Toofan + ole",
}

def get_weather(city):
    try:
        g = requests.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": city, "count": 1, "language": "en"}, timeout=12,
        ).json()
        if not g.get("results"):
            return f"❌ '{esc(city)}' shehar nahi mila. Spelling check karein."
        loc = g["results"][0]
        f = requests.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": loc["latitude"], "longitude": loc["longitude"],
                "current": "temperature_2m,relative_humidity_2m,apparent_temperature,wind_speed_10m,weather_code",
                "daily": "temperature_2m_max,temperature_2m_min,precipitation_probability_max,weather_code",
                "timezone": "auto", "forecast_days": 3,
            },
            timeout=12,
        ).json()
        c, dly = f["current"], f["daily"]
        lines = [
            f"🌍 <b>{esc(loc['name'])}, {esc(loc.get('country', ''))}</b>",
            f"{WMO.get(c['weather_code'], '🌡️')} | 🌡️ {c['temperature_2m']}°C (feels {c['apparent_temperature']}°C)",
            f"💧 Humidity: {c['relative_humidity_2m']}% | 💨 Hawa: {c['wind_speed_10m']} km/h",
            "─────────────────────", "<b>Agle 3 din:</b>",
        ]
        for i in range(len(dly["time"])):
            lines.append(
                f"• {dly['time'][i]}: {dly['temperature_2m_min'][i]}°–{dly['temperature_2m_max'][i]}°C, "
                f"barish {dly['precipitation_probability_max'][i]}% {WMO.get(dly['weather_code'][i], '')}"
            )
        return "\n".join(lines)
    except Exception as e:
        return f"⚠️ Weather error: {esc(e)}"

WEATHER_STOP = set("""weather mausam ka ki ke ko aaj kal today tomorrow kaisa kaisi kaise hai hain me mein in of the
batao bata do de dena temperature barish rain forecast kya hoga hogi kitna kitni abhi ab please plz city bhai
yaar tell me what is whats how garmi sardi""".split())

def extract_city(text):
    words = [w for w in re.findall(r"[A-Za-z]+", text) if w.lower() not in WEATHER_STOP]
    if words:
        return " ".join(words[:3])
    with LOCK:
        return state.get("city", "Delhi")

def fetch_news(count=4):
    sections, raw = [], []
    for category, url in NEWS_FEEDS.items():
        try:
            feed = feedparser.parse(url)
            if not feed.entries:
                continue
            lines = [f"<b>{esc(category)}</b>"]
            for i, e in enumerate(feed.entries[:count], start=1):
                title = e.title.split(" - ")[0].strip()
                lines.append(f"{i}. {esc(title)}")
                raw.append(f"[{category}] {title}")
            sections.append("\n".join(lines))
        except Exception:
            continue
    return sections, raw

def send_news(chat_id=None, label="NEWS UPDATE", summary_only=False):
    target = chat_id or CHAT_ID
    if not target:
        return
    sections, raw = fetch_news(4)
    if not raw:
        send(target, "📰 News abhi fetch nahi hui.")
        return
    if summary_only and GROQ_API_KEY:
        prompt = (
            "In India, World, Tech/AI aur Current Affairs headlines ka bahut crisp Hinglish mein "
            "6-7 bullet summary do (UPPSC current affairs ke angle se kaam ki baat highlight karo). "
            "Stock/share market ki baat bilkul mat karo:\n" + "\n".join(raw[:16])
        )
        ans = ask_groq(target, prompt, remember=False)
        send(target, f"📰 <b>{esc(label)}</b>\n\n{esc(ans)}\n\n<i>Apna kaam karo, scroll mat karo!</i>", html=True)
    else:
        send(target, f"📰 <b>{esc(label)}</b>\n\n" + "\n\n".join(sections), html=True)

# ================= 9. GROQ AI (WORK / STUDY COACH) =================
chat_memory = {}

def system_prompt():
    pending = [t["label"] for t in pending_tasks()]
    revs = [r["topic"]["name"] for r in due_revisions()[:5]]
    return (
        "You are Hermes, the user's personal daily discipline, UPPSC & coding study coach on Telegram. "
        "Keep ALL talk practical, work/study/life-management focused, and concise in simple Hinglish. "
        "Remind the user gently-but-firmly about protecting mental RAM ('RAM mat jalao'): no reels/shorts, "
        "no pointless arguments (faltu behas), drink water, exercise, and finish tasks first. "
        "Help with UPPSC topics, Maths/Reasoning, PYQs, coding doubts, and planning. "
        "Never talk about stock market trading or paper trading. "
        "Do NOT invent live weather/news; tell user to use /weather or /news. "
        f"Current IST: {now_ist().strftime('%d %b %Y, %H:%M')} | "
        f"Pending tasks: {', '.join(pending) if pending else 'Sab complete/Sunday'} | "
        f"Due revisions: {', '.join(revs) if revs else 'None'}."
    )

def ask_groq(chat_id, user_prompt, remember=True):
    if not GROQ_API_KEY:
        return "⚠️ AI key (LLM_API_KEY) set nahi hai."
    hist = chat_memory.get(chat_id, [])[-10:] if remember else []
    messages = [{"role": "system", "content": system_prompt()}] + hist + [{"role": "user", "content": user_prompt}]
    try:
        r = requests.post(
            "https://api.groq.com/openai/v1/chat/completions",
            headers={"Authorization": f"Bearer {GROQ_API_KEY}", "Content-Type": "application/json"},
            json={"model": GROQ_MODEL, "messages": messages, "temperature": 0.45},
            timeout=40,
        )
        data = r.json()
        if "choices" in data and data["choices"]:
            reply = data["choices"][0]["message"]["content"]
            if remember:
                h = chat_memory.setdefault(chat_id, [])
                h.append({"role": "user", "content": user_prompt})
                h.append({"role": "assistant", "content": reply})
                chat_memory[chat_id] = h[-20:]
            return reply
        return f"⚠️ AI Error: {data.get('error', data)}"
    except Exception as e:
        return f"⚠️ Request failed: {e}"

# ================= 10. SESSION, MOVIE GATE, NATURAL INTENT PARSING =================
def start_session(kind, label, duration_min, add_topic_on_done=False):
    now_ts = time.time()
    with LOCK:
        state["active_session"] = {
            "kind": kind,
            "label": label[:100],
            "start_ts": now_ts,
            "end_ts": now_ts + duration_min * 60,
            "min": duration_min,
            "add_topic": bool(add_topic_on_done),
        }
        save_state()

def extract_duration_min(text, default_min=DEFAULT_SESSION_MIN):
    t = text.lower()
    m = re.search(r"(\d+)\s*(?:ghante|ghanta|hour|hours|hr|hrs)\b", t)
    if m:
        return max(5, min(240, int(m.group(1)) * 60))
    m = re.search(r"(\d+)\s*(?:min|mins|minute|minutes|m)\b", t)
    if m:
        return max(5, min(240, int(m.group(1))))
    return default_min

def clean_activity_label(text):
    s = text.strip()
    patterns = [
        r"\b(karne|padhne|dekhne|sikhn[ae]|likhne|banana|banane|solve karne|revise karne)\s+(ja|jaa|jara)\s*(raha|rahi|rha|rhi)?\s*(hoon|hu|hun)?\b.*",
        r"\b(kar|padh|solve|revise|code)\s+(raha|rahi|rha|rhi)\s*(hoon|hu|hun)?\b.*",
        r"\b(ja|jaa)\s*(raha|rahi|rha|rhi)\s*(hoon|hu|hun)?\b.*",
        r"\b(\d+\s*(?:min|mins|minute|minutes|ghante|ghanta|hour|hours|hr|hrs))\b",
        r"\b(bhai|yaar|abhi|main|mai|mein|aaj|thoda)\b",
    ]
    for p in patterns:
        s = re.sub(p, " ", s, flags=re.IGNORECASE)
    s = re.sub(r"\s+", " ", s).strip(" ,.-:!?")
    return s[:80] if len(s) >= 2 else "Study Session"

def session_active(now_ts=None):
    now_ts = now_ts or time.time()
    with LOCK:
        s = state.get("active_session")
        return bool(s and now_ts < s.get("end_ts", 0))

def is_sleep_confirmed(dt=None):
    with LOCK:
        return state.get("sleeping_day") == today_key(dt)

def parse_note_text(text):
    m = re.match(
        r"^(?:kal|agle din|next day|tomorrow)\s+(?:subah\s+)?(?:mujhe\s+)?(?:yaad\s+dila(?:na|dena|do|o)?|bata(?:na|dena|do)?|remind(?:\s+me)?)\s*[:\-]?\s*(.+)$",
        text.strip(),
        flags=re.IGNORECASE,
    )
    if m:
        return m.group(1).strip()
    m2 = re.search(r"kal\s+yaad\s+dila(?:na|dena|do|o)?\s*[:\-]?\s*(.+)$", text.strip(), flags=re.IGNORECASE)
    if m2:
        return m2.group(1).strip()
    return None

def parse_worry_text(text):
    m = re.match(r"^(?:worry|tension|overthink|chinta|thought)\s*[:\-]\s*(.+)$", text.strip(), flags=re.IGNORECASE)
    return m.group(1).strip() if m else None

def is_mute_intent(t):
    mute_words = ("mat bol", "chup", "shaant", "shant", "disturb mat", "msg mat", "message mat", "ping mat", "mute")
    return any(w in t for w in mute_words)

def is_movie_intent(t):
    ent_words = ["movie", "film", "cinema", "web series", "webseries", "series", "netflix",
                 "youtube", "game", "gaming", "bgmi", "cricket match", "match dekh"]
    go_words = ["dekh", "khel", "lagane", "chala", "watch", "start", "jaa", "ja raha", "ja rha"]
    return any(w in t for w in ent_words) and any(g in t for g in go_words)

def is_study_session_intent(t):
    go_phrases = [
        "karne ja", "karne jaa", "padhne ja", "padhne jaa", "padhne baith", "solve karne",
        "revise karne", "likhne ja", "kar raha", "kar rha", "padh raha", "padh rha",
        "start kar raha", "shuru kar raha", "baith raha", "baithne ja", "practice karne",
    ]
    topic_words = [
        "pyq", "paper", "mock", "uppsc", "polity", "history", "geography", "economy",
        "science", "chapter", "ch-", "ch ", "code", "coding", "python", "js", "maths",
        "math", "reasoning", "current affairs", "ca", "revision", "revise", "study",
        "padhai", "padh", "question", "topic", "notes", "mcq", "test", "essay",
    ]
    return any(p in t for p in go_phrases) and any(w in t for w in topic_words)

def send_movie_gate(cid, label):
    nxt = next_single_task(respect_skipped=False)
    with LOCK:
        state["pending_movie"] = label[:80]
        save_state()
    if nxt:
        text = (
            f"🎬 <b>Ruk bhai!</b> ({esc(label)})\n"
            f"Abhi ek main kaam baki hai: <b>{esc(nxt['label'])}</b>\n\n"
            "<b>Pakka dekhna chahte ho?</b>\n"
            "<i>Haan bologe toh 2 ghante shaant rahunga, phir wapas yaad dilaunga.</i>"
        )
    else:
        text = (
            f"🎬 <b>{esc(label)}</b> — badhiya, abhi ka main task done hai!\n"
            "2 ghante baad reminder chahiye?"
        )
    kb = make_kb([
        [("🎬 Haan, 2 ghante baad yaad dilana", "movie:yes")],
        [("📚 Nahi, pehle 45 min padh loon", "movie:no")],
    ])
    send(cid, text, html=True, reply_markup=kb)

def route_intent(message):
    text = message.text.strip()
    t = text.lower()
    cid = message.chat.id
    roll_day()

    # If user is replying to 12:30 AM "aaj kya-kya kiya?" prompt
    with LOCK:
        awaiting_wrap = state.get("awaiting_wrap_log", False)
        awaiting_worry = state.get("awaiting_worry_text", False)

    if awaiting_worry:
        with LOCK:
            state["worries"].append({"id": uuid.uuid4().hex[:6], "text": text[:300], "day": today_key(), "ts": time.time()})
            state["awaiting_worry_text"] = False
            save_state()
        send(cid, "🧠 Samajh gaya, Worry Time me rakh liya. Ab halka feel karo — 15 min baad yaad dila dunga!")
        return True

    if awaiting_wrap and not parse_note_text(text) and not t.startswith("/"):
        with LOCK:
            wday = state.get("wrap_target_day") or today_key()
            if wday == today_key():
                state["daily_logs"].append(text[:300])
            elif wday in state.get("history", {}):
                state["history"][wday].setdefault("logs", []).append(text[:300])
            state["awaiting_wrap_log"] = False
            state["wrap_target_day"] = ""
            save_state()
        send(cid, f"🧾 Log save kar liya: <i>{esc(text[:200])}</i>\nAb 1 baje sone ki taiyari karo — RAM bachao!", html=True)
        return True

    # 1. Sleep Gate YES reply
    if now_ist().hour in (1, 2) and not is_sleep_confirmed():
        if re.search(r"\b(yes|haan|han|ha|so raha|sone ja|good night|gn|ok bye)\b", t):
            with LOCK:
                state["sleeping_day"] = today_key()
                state["active_session"] = None
                save_state()
            send(cid, "😴 Good night bhai! Aaj ke saare reminders band. Subah 9 baje milenge!")
            return True

    # 2. Next-day note ("kal yaad dilana ...")
    note_txt = parse_note_text(text)
    if note_txt:
        due = tomorrow_key()
        with LOCK:
            state["notes"].append({"id": uuid.uuid4().hex[:6], "text": note_txt[:250], "due_day": due, "done": False})
            save_state()
        send(cid, f"📌 Save kar liya! Kal subah 9:00 AM par sabse pehle yaad dilaunga:\n• <b>{esc(note_txt)}</b>", html=True)
        return True

    # 3. Park worry / tension for 6 PM Worry Time
    worry_txt = parse_worry_text(text)
    if worry_txt:
        with LOCK:
            state["worries"].append({"id": uuid.uuid4().hex[:6], "text": worry_txt[:300], "day": today_key(), "ts": time.time()})
            save_state()
        send(cid, "🧠 <b>6:00 PM Worry Time</b> ke liye park kar diya!\nAbhi faltu <b>RAM mat jalao</b> — wapas kaam par lag jao.", html=True)
        return True

    # 3b. Custom Silent / Mute ("1 ghante mat bolna", "30 min chup rehna", "disturb mat karna")
    if is_mute_intent(t):
        dur = extract_duration_min(text, 30)
        start_session("mute", "Quiet Mode", dur)
        send(cid, f"🤐 Theek hai, <b>{dur} min</b> bilkul chup rahunga! Koi msg nahi aayega.", html=True)
        return True

    # 4. Movie / Entertainment Gate
    if is_movie_intent(t):
        send_movie_gate(cid, text[:60])
        return True

    # 5. Study / PYQ / Coding active session ("bata ke jaana")
    if is_study_session_intent(t):
        dur = extract_duration_min(text, DEFAULT_SESSION_MIN)
        label = clean_activity_label(text)
        start_session("study", label, dur, add_topic_on_done=True)
        send(
            cid,
            f"⏱️ Done! <b>{esc(label)}</b> — <b>{dur} min</b> bilkul shaant rahunga.\n"
            f"{dur} min baad khud puchunga: <i>hua ya nahi?</i>\n"
            "📵 Phone side rakh do — <b>RAM bachao!</b>",
            html=True,
        )
        return True

    # 6. Wake-up message ("uth gaya" / "good morning" / "gm") — works EVEN if waking up LATE!
    if re.search(r"^(hi|hii|hello|hey|good morning|gm|uth gaya|uth gya|uth gayi|utha hu|utha hoon|jag gaya|jag gya)\b", t) and now_ist().hour >= WAKE_HOUR:
        with LOCK:
            awake = state.get("awake_today", False)
            ready = state.get("morning_ready", False)
        if not awake:
            with LOCK:
                state["awake_today"] = True
                state["morning_shown_ts"] = time.time()
                save_state()
            msg, kb = build_morning_msg()
            send(cid, msg, html=True, reply_markup=kb)
            return True
        if not ready:
            msg, kb = build_morning_msg()
            send(cid, msg, html=True, reply_markup=kb)
            return True
        msg, kb = build_one_task_msg()
        send(cid, msg, html=True, reply_markup=kb)
        return True

    # 7. Bot status / uptime
    if "uptime" in t or (any(w in t for w in ("bot", "hermes")) and any(w in t for w in ("chal", "online", "alive", "zinda", "status", "on hai"))):
        send(cid, status_text(), html=True)
        return True

    # 8. Weather
    if any(w in t for w in ("weather", "mausam", "barish", "temperature", "garmi", "sardi")):
        send(cid, get_weather(extract_city(text)), html=True)
        return True

    # 9. News
    if any(w in t for w in ("news", "khabar", "samachar", "headline")):
        send_news(cid, label="NEWS SUMMARY", summary_only=("summary" in t or "short" in t))
        return True

    # 10. Today's tasks / checklist
    if any(w in t for w in ("aaj ka task", "aaj ke task", "todo", "checklist", "kya kya baki", "kya baki")):
        msg, kb = build_checklist_msg()
        send(cid, msg, html=True, reply_markup=kb)
        return True

    # 11. Revision due
    if any(w in t for w in ("aaj revise", "revision due", "kya revise", "revise karna")):
        send_revisions(cid)
        return True

    return False

def send_revisions(cid):
    revs = due_revisions()
    if not revs:
        send(cid, "🔁 Abhi koi 1-3-7 din revision due nahi hai! Topic add karne ke liye likho: <code>/topic Polity FR</code>", html=True)
        return
    lines = ["🔁 <b>AAJ KA REVISION (1-3-7 Din Rule)</b>", "─────────────────────"]
    rows = []
    for r in revs[:10]:
        tp = r["topic"]
        lines.append(f"• <b>{esc(tp['name'])}</b> ({r['age']} din pehle — Stage {r['stage']}d)")
        rows.append([(f"✅ Revised: {tp['name'][:28]}", f"rev:{tp['id']}:{r['stage']}")])
    send(cid, "\n".join(lines), html=True, reply_markup=make_kb(rows))

# ================= 11. SCHEDULER LOOP =================
def run_job_once(name, hhmm, fn, window_min=20):
    now = now_ist()
    day = today_key(now)
    h, m = map(int, hhmm.split(":"))
    base_d = now.date()
    sched = now.replace(year=base_d.year, month=base_d.month, day=base_d.day, hour=h, minute=m, second=0, microsecond=0)
    delta = (now - sched).total_seconds() / 60
    with LOCK:
        done = state["jobs_done"].get(name) == day
    if 0 <= delta <= window_min and not done:
        with LOCK:
            state["jobs_done"][name] = day
            save_state()
        fn()

def handle_session_expiry(now_ts):
    with LOCK:
        s = state.get("active_session")
        if not s or now_ts < s.get("end_ts", 0):
            return
        state["active_session"] = None
        save_state()

    kind = s.get("kind")
    label = s.get("label", "Session")
    if kind == "study":
        with LOCK:
            state["last_ended_session"] = {
                "label": label[:100],
                "add_topic": bool(s.get("add_topic")),
            }
            save_state()
        kb = make_kb([
            [("✅ Ho gaya", "sres:done")],
            [("⏳ +15 min aur", "sres:more"), ("❌ Nahi hua", "sres:fail")],
        ])
        notify(
            f"⏰ <b>{s.get('min', 45)} min ho gaye!</b>\n"
            f"<b>{esc(label)}</b> — hua ya nahi?\n\n"
            "🧘 <i>5 min utho, aankhein door dekho (20-20-20), seedhe baitho, paani piyo.</i>",
            reply_markup=kb,
        )
    elif kind == "movie":
        pending = pending_tasks()
        pt = ("Pehla pending task: <b>" + esc(pending[0]["label"]) + "</b>") if pending else "Relax done!"
        kb = make_kb([[("⏱️ 45 min Focus Start", "sess:start45"), ("📋 Tasks Dikhao", "show:tasks")]])
        notify(f"🎬 <b>2 ghante ho gaye!</b> Entertainment khatam — wapas track par aao.\n{pt}\n\n{random.choice(RAM_LINES)}", reply_markup=kb)
    elif kind == "worry":
        notify("🧠 <b>15 min Worry Time khatam!</b>\nJo sochna tha soch liya — ab dimag reset karo aur wapas fresh mind se kaam par!\n" + random.choice(RAM_LINES))
    elif kind == "break":
        notify("☕ <b>10 min break khatam!</b> Wapas kaam par — phone rakh do.\n" + random.choice(RAM_LINES),
               reply_markup=make_kb([[("⏱️ 45 min Focus Start", "sess:start45")]]))
    elif kind == "mute":
        # Gentle quiet-end ping, no nagging
        notify("🤫 Quiet time khatam ho gaya! Jab ready ho bata dena.")

def scheduler_loop():
    time.sleep(10)
    while True:
        try:
            now = now_ist()
            now_ts = time.time()
            roll_day(now)

            # Session expiry fires immediately even close to midnight/1 AM (unless sleeping)
            if ALERTS_ACTIVE and not is_sleep_confirmed(now):
                handle_session_expiry(now_ts)

            if not ALERTS_ACTIVE:
                time.sleep(25)
                continue

            # 1:00 AM – 2:30 AM Sleep Gate (repeats every 15 min until YES!)
            if now.hour == 1 or (now.hour == 2 and now.minute <= 30):
                if not is_sleep_confirmed(now):
                    with LOCK:
                        snooze = state.get("sleep_snooze_until", 0)
                        last_p = state.get("last_sleep_ping", 0)
                    if now_ts >= snooze and now_ts - last_p >= 15 * 60:
                        with LOCK:
                            state["last_sleep_ping"] = now_ts
                            save_state()
                        msg, kb = build_sleep_gate_msg()
                        notify(msg, reply_markup=kb)
                time.sleep(25)
                continue

            # Quiet hours: 2:31 AM – 8:59 AM strictly silent
            if is_quiet_hours(now):
                time.sleep(30)
                continue

            # Active user session / movie / worry / break => stay SILENT (except 12:30 wrap / 12:45 wind-down)
            in_session = session_active(now_ts)

            # ---- 9:00 AM+ Wake Gate (repeats every 25 min until user says "uth gaya"!) ----
            with LOCK:
                awake = state.get("awake_today", False)
                last_wp = state.get("last_wake_ping", 0)
                m_ready = state.get("morning_ready", False)

            if not awake:
                if now.hour >= WAKE_HOUR and now.hour < 23:
                    if now_ts - last_wp >= 25 * 60:
                        with LOCK:
                            state["last_wake_ping"] = now_ts
                            save_state()
                        w_msg, w_kb = build_wake_ping_msg()
                        notify(w_msg, reply_markup=w_kb)
                # While user hasn't woken up, keep everything else silent (only keep news scheduled for later)
                time.sleep(25)
                continue

            # ---- Random Subah & Shaam News (fixed time nahi!) ----
            with LOCK:
                ensure_news_schedule(today_key(now))
                ns = dict(state["news_schedule"])
            run_job_once("news_am", ns["morning"], lambda: send_news(label="☀️ SUBAH KI NEWS (Random Digest)", summary_only=True), window_min=15)
            run_job_once("news_pm", ns["evening"], lambda: send_news(label="🌆 SHAAM KI NEWS (Random Digest)", summary_only=True), window_min=15)

            # ---- Every 3 Hours One-by-One Check-In: 12:00, 15:00, 21:00 (only after morning start) ----
            if m_ready:
                for hh in CHECKIN_HOURS:
                    if not in_session:
                        label = "🕛 12 PM CHECK" if hh == 12 else (
                            "🕒 3 PM CHECK" if hh == 15 else
                            "🌙 9 PM — MATHS & CODE TIME!"
                        )
                        run_job_once(f"chk_{hh}", f"{hh:02d}:00", lambda lb=label: send_checkin(lb), window_min=20)

            # ---- 4:00 PM Khana Reminder ----
            def meal_job():
                with LOCK:
                    if state.get("meal_done"):
                        return
                    state["meal_last_ping"] = time.time()
                    state["meal_pings"] = state.get("meal_pings", 0) + 1
                    save_state()
                kb = make_kb([[("✅ Kha liya", "meal:done"), ("⏳ Abhi khane ja raha", "meal:eating")]])
                notify("🍽️ <b>4 baj gaye — khana khaya ya nahi?</b>\nKhaali pet dimag ka RAM down hota hai!", reply_markup=kb)

            run_job_once("meal_4pm", "16:00", meal_job, window_min=20)

            # Meal follow-up if not confirmed (max 3 pings)
            with LOCK:
                m_done = state.get("meal_done", False)
                m_pings = state.get("meal_pings", 0)
                m_last = state.get("meal_last_ping", 0)
                m_snooze = state.get("meal_snooze_until", 0)
            if 16 <= now.hour < 18 and not m_done and 0 < m_pings < 3 and now_ts >= m_snooze and now_ts - m_last >= 20 * 60:
                meal_job()

            # ---- 6:00 PM Evening Reset + 15-Min Worry Time ----
            def reset_6pm_job():
                with LOCK:
                    worries = [w["text"] for w in state.get("worries", []) if w.get("day") == today_key(now)]
                    state["reset_done"] = True
                    save_state()
                start_session("worry", "15 min Worry Time", WORRY_MIN)
                w_txt = ""
                if worries:
                    w_txt = "\n\n<b>📌 Din bhar ke parked thoughts:</b>\n" + "\n".join(f"• {esc(x)}" for x in worries)
                kb = make_kb([
                    [("✅ Bahar + Exercise Ho Gaya", "t:exercise")],
                    [("🧠 Worry Likhna Hai", "worry:write")],
                ])
                notify(
                    "🌆 <b>6 BAJ GAYE — EVENING RESET!</b>\n"
                    "Kitaab band karo! <b>Bahar jao, thoda exercise/walk karo, paani piyo.</b>\n\n"
                    "🧠 <b>15 min Worry Time SHURU</b> — jo bhi tension ya overthinking hai, "
                    "sirf abhi 15 min soch lo ya mujhe likh do. Baaki poora din dimag sirf kaam par!"
                    + w_txt,
                    reply_markup=kb,
                )

            run_job_once("reset_6pm", "18:00", reset_6pm_job, window_min=20)

            # ---- 7:00 PM Catch-Up (6–9 PM slot for any missed day task, incl. UPPSC Chapterwise!) ----
            def catchup_7pm_job():
                if is_sunday(now) or in_session:
                    return
                with LOCK:
                    tasks = list(state.get("tasks", DEFAULT_TASKS))
                    done = state.get("daily_done", {})
                missed_day = [t for t in tasks if get_task_slot(t) == "day" and not done.get(t["id"])]
                if not missed_day:
                    notify("🎉 <b>7 PM Check:</b> Din ke saare 5 subjects done! Ab relax karo — raat 9 baje Maths & Code.")
                    return
                pick = missed_day[0]
                start_session("study", pick["label"], DEFAULT_SESSION_MIN, add_topic_on_done=True)
                kb = make_kb([
                    [("✅ Ho gaya", f"qdone:{pick['id']}"), ("⏭️ Skip / Baad Me", f"qskip:{pick['id']}")],
                ])
                notify(
                    f"🕖 <b>7 BAJ GAYE — 6–9 PM CATCH-UP!</b>\n"
                    f"Pichhe ka <b>{esc(pick['label'])}</b> abhi baki hai.\n"
                    "Abhi <b>45 min</b> deke nipata lo — 45 min baad phir puchunga: <i>hua ya nahi?</i>\n"
                    + random.choice(RAM_LINES),
                    reply_markup=kb,
                )

            run_job_once("catchup_7pm", f"{CATCHUP_HOUR:02d}:00", catchup_7pm_job, window_min=20)

            # ---- Sunday Night Weekly Report (11:30 PM) ----
            if is_sunday(now):
                run_job_once("week_report", "23:30", lambda: notify(build_week_report()), window_min=20)

            # ---- 11:55 PM Day End Report (12 AM – 12 AM total calculation) ----
            run_job_once("day_wrap", f"{DAY_WRAP_HM[0]:02d}:{DAY_WRAP_HM[1]:02d}",
                         lambda: notify(build_day_wrap_msg()), window_min=4)

            # ---- 12:45 AM Wind-Down Warning ----
            run_job_once("wind_down", f"{WIND_DOWN_HM[0]:02d}:{WIND_DOWN_HM[1]:02d}",
                         lambda: notify("🌙 <b>12:45 AM — Wind-Down!</b>\n15 min me Sleep Gate aayega. Phone side rakhne aur sone ki taiyari karo — <b>RAM bachao!</b>"),
                         window_min=10)

            # ---- Random Water / Snack & Random Phone Check (only 9:20 AM–11:50 PM, no session) ----
            mins = minutes_since_midnight(now)
            allow_random = (9 * 60 + 20 <= mins <= 23 * 60 + 50) and not in_session and m_ready
            if allow_random:
                with LOCK:
                    nw = state.get("next_water_ts", 0)
                    np_ = state.get("next_phone_ts", 0)
                if nw and now_ts >= nw:
                    with LOCK:
                        schedule_next_water(now_ts)
                        save_state()
                    notify(random.choice(WATER_SNACK_LINES))
                elif np_ and now_ts >= np_:
                    with LOCK:
                        schedule_next_phone(now_ts)
                        save_state()
                    msg, kb = build_phone_check_msg()
                    notify(msg, reply_markup=kb)

        except Exception as e:
            print(f"Scheduler error: {e}")
        time.sleep(25)

def send_checkin(label):
    if is_sunday():
        msg, kb = build_sunday_msg(label)
        notify(msg, reply_markup=kb)
        return
    # Use fresh unpredictable Groq/randomized check-in message every time!
    msg, kb = build_one_task_msg(label, respect_skipped=False, dynamic=True)
    notify(msg, reply_markup=kb)

# ================= 12. STATUS TEXT =================
def status_text():
    up, hrs = fmt_uptime()
    roll_day()
    with LOCK:
        tasks = state.get("tasks", DEFAULT_TASKS)
        done_cnt = sum(1 for t in tasks if state.get("daily_done", {}).get(t["id"]))
        ns = dict(state.get("news_schedule", {}))
        sess = state.get("active_session")
        streak = state.get("streak", 0)
        notes_cnt = len(due_notes())
        revs_cnt = len(due_revisions())
    sess_txt = "Koi nahi"
    if sess and time.time() < sess.get("end_ts", 0):
        left = int((sess["end_ts"] - time.time()) // 60) + 1
        sess_txt = f"{sess['label']} ({left} min baki)"
    lines = [
        "🟢 <b>HERMES ONLINE HAI ✅</b>",
        "─────────────────────",
        f"⏱️ Uptime: {up} (~{hrs:.1f} ghante)",
        f"🕒 Abhi IST: {now_ist().strftime('%d-%b %H:%M:%S')}",
        f"🔔 Auto Reminders: {'🟢 Active' if ALERTS_ACTIVE else '🔴 Paused'}",
        f"📋 Aaj: <b>{done_cnt}/{len(tasks)} Done</b> | Streak: 🔥 {streak} din",
        f"⏱️ Active Session: {esc(sess_txt)}",
        f"🔁 Revision Due: {revs_cnt} | 📌 Pending Notes: {notes_cnt}",
        f"📰 Aaj ki Random News: Subah {ns.get('morning', '?')} | Shaam {ns.get('evening', '?')}",
        f"🧠 AI: {esc(GROQ_MODEL)} ({'set ✅' if GROQ_API_KEY else 'missing ❌'})",
        f"💾 Save: {esc(PERSIST_MODE)}",
    ]
    if DOWNTIME_NOTE:
        lines.append(esc(DOWNTIME_NOTE))
    return "\n".join(lines)

# ================= 13. TELEGRAM CALLBACKS & COMMANDS =================
def owner_only(func):
    @functools.wraps(func)
    def wrapper(message):
        if not is_owner(message):
            bot.reply_to(message, "⛔ Ye private bot hai.")
            return
        try:
            return func(message)
        except Exception as e:
            print(f"Handler error in {func.__name__}: {e}")
            try:
                bot.reply_to(message, f"⚠️ Gadbad hui: {e}")
            except Exception:
                pass
    return wrapper

def arg_of(message):
    parts = message.text.split(maxsplit=1)
    return parts[1].strip() if len(parts) > 1 else ""

if bot:
    @bot.callback_query_handler(func=lambda call: True)
    def on_callback(call):
        if not is_owner_call(call):
            bot.answer_callback_query(call.id, "⛔ Private bot")
            return
        data = call.data or ""
        cid = call.message.chat.id
        roll_day()

        try:
            # Toggle task
            if data.startswith("t:"):
                tid = data[2:]
                with LOCK:
                    cur = bool(state["daily_done"].get(tid))
                    state["daily_done"][tid] = not cur
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                    if not cur:
                        state["daily_logs"].append(f"Done: {t_label}")
                    save_state()
                bot.answer_callback_query(call.id, f"{'✅ Done!' if not cur else '⬜ Unchecked'}: {t_label}")
                msg, kb = build_checklist_msg()
                try:
                    bot.edit_message_text(msg, cid, call.message.message_id, parse_mode="HTML", reply_markup=kb)
                except Exception:
                    pass

            # Wake-up button (even if waking up late!)
            elif data == "am:awake":
                with LOCK:
                    state["awake_today"] = True
                    state["morning_shown_ts"] = time.time()
                    save_state()
                bot.answer_callback_query(call.id, "🙌 Uth gaye! Paani → Exercise → Reasoning")
                edit_markup(call, None)
                msg, kb = build_morning_msg()
                send(cid, msg, html=True, reply_markup=kb)

            # Morning paani & exercise done -> asks ONLY Reasoning first (no scary list!)
            elif data == "am:ready":
                with LOCK:
                    state["awake_today"] = True
                    state["morning_ready"] = True
                    state["daily_done"]["water_am"] = True
                    state["daily_done"]["exercise"] = True
                    schedule_next_water()
                    schedule_next_phone()
                    save_state()
                bot.answer_callback_query(call.id, "✅ Paani & Exercise done! Ab Reasoning")
                edit_markup(call, None)
                msg, kb = build_one_task_msg("🚀 <b>BADHIYA! AB START:</b>")
                send(cid, msg, html=True, reply_markup=kb)

            elif data == "am:reason45":
                with LOCK:
                    state["awake_today"] = True
                    state["morning_ready"] = True
                    state["daily_done"]["water_am"] = True
                    state["daily_done"]["exercise"] = True
                    schedule_next_water()
                    schedule_next_phone()
                    save_state()
                start_session("study", "🧩 Reasoning", DEFAULT_SESSION_MIN, add_topic_on_done=True)
                bot.answer_callback_query(call.id, "⏱️ 45m Reasoning SHURU!")
                edit_markup(call, None)
                send(cid, "⏱️ <b>45 min Reasoning SHURU!</b>\nBeech me bilkul shaant rahunga — phone side rakho, <b>RAM bachao!</b>", html=True)

            # One-by-one quick prompt buttons
            elif data.startswith("qdone:"):
                tid = data[6:]
                with LOCK:
                    state["daily_done"][tid] = True
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                    state["daily_logs"].append(f"Done: {t_label}")
                    if tid in state.get("skipped_today", []):
                        state["skipped_today"].remove(tid)
                    save_state()
                bot.answer_callback_query(call.id, f"✅ Done: {t_label}")
                edit_markup(call, None)
                msg, kb = build_one_task_msg(f"✅ <b>{esc(t_label)} DONE!</b> Ab next:")
                send(cid, msg, html=True, reply_markup=kb)

            elif data.startswith("qgo:"):
                tid = data[4:]
                with LOCK:
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                start_session("study", t_label, DEFAULT_SESSION_MIN, add_topic_on_done=True)
                bot.answer_callback_query(call.id, "⏱️ 45 min silent!")
                edit_markup(call, None)
                send(cid, f"⏱️ Done! <b>{esc(t_label)}</b> — <b>45 min</b> bilkul shaant rahunga. Phone side rakho — <b>RAM bachao!</b>", html=True)

            elif data.startswith("qskip:"):
                tid = data[6:]
                with LOCK:
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                    if tid not in state["skipped_today"]:
                        state["skipped_today"].append(tid)
                    save_state()
                bot.answer_callback_query(call.id, "⏭️ Baad me puchunga")
                edit_markup(call, None)
                msg, kb = build_one_task_msg(f"👍 {esc(t_label)} abhi skip — next:")
                send(cid, msg, html=True, reply_markup=kb)

            elif data == "am:wait":
                with LOCK:
                    state["morning_shown_ts"] = time.time()
                    save_state()
                bot.answer_callback_query(call.id, "⏳ 20 min me checklist bhejunga")
                send(cid, "👍 20 min fresh ho lo, paani piyo — <b>Reels mat kholna!</b>", html=True)

            # Spaced revision done
            elif data.startswith("rev:"):
                _, tid, stage_s = data.split(":", 2)
                stage = int(stage_s)
                name = tid
                with LOCK:
                    for tp in state["topics"]:
                        if tp["id"] == tid:
                            if stage not in tp["done_stages"]:
                                tp["done_stages"].append(stage)
                            name = tp["name"]
                            state["daily_logs"].append(f"Revised ({stage}d): {name}")
                            break
                    save_state()
                bot.answer_callback_query(call.id, f"🔁 Revised: {name}")
                msg, kb = build_checklist_msg()
                try:
                    bot.edit_message_text(msg, cid, call.message.message_id, parse_mode="HTML", reply_markup=kb)
                except Exception:
                    pass

            # Next-day note done
            elif data.startswith("note:"):
                nid = data[5:]
                with LOCK:
                    for n in state["notes"]:
                        if n["id"] == nid:
                            n["done"] = True
                            break
                    save_state()
                bot.answer_callback_query(call.id, "✅ Note done!")
                edit_markup(call, None)

            # Start 45-min focus timer
            elif data == "sess:start45":
                start_session("study", "45m Focus Session", DEFAULT_SESSION_MIN, add_topic_on_done=False)
                bot.answer_callback_query(call.id, "⏱️ 45 min Focus SHURU!")
                send(cid, "⏱️ <b>45 min Focus SHURU!</b>\nBeech me bilkul shaant rahunga. Phone side rakh do — <b>RAM bachao!</b>", html=True)

            # Study session result
            elif data.startswith("sres:"):
                action = data.split(":", 1)[1]
                with LOCK:
                    last_s = state.get("last_ended_session") or {}
                    label = last_s.get("label", "Study Session")
                    add_flag = bool(last_s.get("add_topic"))
                if action == "done":
                    matched_tid = match_task_id_from_label(label)
                    with LOCK:
                        state["daily_logs"].append(f"Session Done: {label}")
                        if matched_tid:
                            state["daily_done"][matched_tid] = True
                        state["last_ended_session"] = None
                        save_state()
                    if add_flag:
                        add_topic(label)
                    bot.answer_callback_query(call.id, "✅ Shabash! Log + Revision queue me saved!")
                    edit_markup(call, None)
                    extra = "\n🔁 <b>1-3-7 din revision list</b> me add kar diya!" if add_flag else ""
                    send(cid, f"✅ Zabardast! <b>{esc(label)}</b> complete!{extra}", html=True)
                    # Ask ONLY the next single pending task after finishing!
                    if not is_sunday():
                        nxt_msg, nxt_kb = build_one_task_msg("👉 <b>AB NEXT KAAM:</b>")
                        send(cid, nxt_msg, html=True, reply_markup=nxt_kb)
                elif action == "more":
                    start_session("study", label, 15, add_topic_on_done=add_flag)
                    bot.answer_callback_query(call.id, "⏳ +15 min silent!")
                    edit_markup(call, None)
                    send(cid, f"⏳ Theek hai, <b>{esc(label)}</b> ke liye 15 min aur shaant rahunga!", html=True)
                else:
                    with LOCK:
                        state["last_ended_session"] = None
                        save_state()
                    bot.answer_callback_query(call.id, "❌ Koi nahi, pending me hai")
                    edit_markup(call, None)
                    send(cid, "Koi baat nahi — rest lo aur 10 min baad wapas hit karo. <b>RAM mat jalao!</b>", html=True)

            # Movie gate buttons
            elif data == "movie:yes":
                with LOCK:
                    label = state.get("pending_movie") or "Movie / Entertainment"
                    state["pending_movie"] = None
                    save_state()
                start_session("movie", label, MOVIE_PAUSE_MIN)
                bot.answer_callback_query(call.id, "🎬 2 ghante silent!")
                edit_markup(call, None)
                send(cid, f"🎬 Enjoy karo (<b>{esc(label)}</b>). <b>2 ghante baad</b> wapas yaad dilaunga — uske baad seedha kaam!", html=True)

            elif data == "movie:no":
                with LOCK:
                    state["pending_movie"] = None
                    save_state()
                start_session("study", "45m Focus Session", DEFAULT_SESSION_MIN)
                bot.answer_callback_query(call.id, "🔥 Legend! 45m Focus Start!")
                edit_markup(call, None)
                send(cid, "🔥 <b>Ye hui na baat!</b> 45 min Focus shuru — movie baad me, pehle kaam!", html=True)

            # Meal 4 PM buttons
            elif data == "meal:done":
                with LOCK:
                    state["meal_done"] = True
                    save_state()
                bot.answer_callback_query(call.id, "✅ Badhiya! Kha liya")
                edit_markup(call, None)
                send(cid, "👍 Badhiya! Ab paani piyo aur wapas focus par.", html=True)

            elif data == "meal:eating":
                with LOCK:
                    state["meal_snooze_until"] = time.time() + 25 * 60
                    save_state()
                bot.answer_callback_query(call.id, "⏳ 25 min baad puchunga")
                edit_markup(call, None)
                send(cid, "🍽️ Aaram se khao — phone side rakho. 25 min baad puch lunga!", html=True)

            # Phone check buttons
            elif data == "phone:ok":
                bot.answer_callback_query(call.id, "💪 Laga reh bhai!")
                edit_markup(call, None)
            elif data == "phone:caught":
                bot.answer_callback_query(call.id, "📵 Pakda gaya!")
                edit_markup(call, None)
                send(cid, "📵 Chalo sahi hai, rakh diya! <b>Ab 45 min focus start karein?</b>",
                     html=True, reply_markup=make_kb([[("⏱️ 45 min Focus Start", "sess:start45")]]))
            elif data == "phone:break":
                start_session("break", "10 min Break", 10)
                bot.answer_callback_query(call.id, "☕ 10 min break")
                edit_markup(call, None)
                send(cid, "☕ 10 min break — paani piyo, <b>Reels mat dekhna!</b> 10 min baad ping karunga.", html=True)

            # Worry time text prompt
            elif data == "worry:write":
                with LOCK:
                    state["awaiting_worry_text"] = True
                    save_state()
                bot.answer_callback_query(call.id, "🧠 Likh do...")
                send(cid, "🧠 Jo tension/vivaad/overthinking chal rahi hai, 1 message me likh do — main sunke park kar dunga.")

            # Sleep gate buttons
            elif data == "sleep:yes":
                with LOCK:
                    state["sleeping_day"] = today_key()
                    state["active_session"] = None
                    save_state()
                bot.answer_callback_query(call.id, "😴 Good night!")
                edit_markup(call, None)
                send(cid, "😴 <b>Good night!</b> Aaj ke saare reminders band. Subah 9:00 AM par hi milenge!")

            elif data == "sleep:snooze":
                with LOCK:
                    state["sleep_snooze_until"] = time.time() + 15 * 60
                    save_state()
                bot.answer_callback_query(call.id, "⏰ 15 min baad phir puchunga")
                edit_markup(call, None)
                send(cid, "⏰ Theek hai, 15 min baad phir bolunga sone ko. Jaldi khatam karo!")

            elif data == "show:tasks":
                bot.answer_callback_query(call.id, "📋 Tasks")
                msg, kb = build_checklist_msg()
                send(cid, msg, html=True, reply_markup=kb)

        except Exception as e:
            print(f"Callback error: {e}")

    @bot.message_handler(commands=['myid'])
    def my_id(message):
        bot.reply_to(message, f"Aapka Chat ID: {message.chat.id}\nIsko Render mein TELEGRAM_CHAT_ID ki tarah daal dein.")

    @bot.message_handler(commands=['start', 'help'])
    @owner_only
    def send_welcome(message):
        bot.reply_to(message, (
            "⚡ <b>Hermes — Personal Routine & Study Coach</b>\n"
            "<i>9:00 AM – 1:00 AM | RAM Mat Jalao!</i>\n\n"
            "<b>🗣️ Seedha likho (commands ki zaroorat nahi):</b>\n"
            "• <i>\"pyq mixed paper karne jaa raha\"</i> → 45m silent + auto check\n"
            "• <i>\"movie dekhunga\"</i> → tasks yaad dilayega + 2h baad reminder\n"
            "• <i>\"kal yaad dilana mock test\"</i> → kal subah 9 baje top par\n"
            "• <i>\"tension: ...\"</i> → 6 PM Worry Time ke liye park\n\n"
            "<b>📋 Tasks & Study:</b>\n"
            "<code>/today</code>, <code>/addtask text</code>, <code>/deltask num</code>\n"
            "<code>/focus [min] [topic]</code> (default 45m)\n"
            "<code>/topic naam</code> (1-3-7 rev), <code>/revise</code>\n"
            "<code>/low</code> (Rescue mode), <code>/week</code> (7-din report)\n"
            "<code>/note text</code>, <code>/notes</code>, <code>/worry text</code>, <code>/log [text]</code>\n"
            "<code>/setexam YYYY-MM-DD UPPSC</code>\n\n"
            "<b>📰 Extra:</b> <code>/news</code>, <code>/summary</code>, <code>/weather city</code>, <code>/setcity city</code>\n"
            "<b>⚙️ System:</b> <code>/status</code>, <code>/pause</code>, <code>/resume</code>, <code>/clear</code>"
        ), parse_mode="HTML")

    @bot.message_handler(commands=['today', 'tasks'])
    @owner_only
    def today_cmd(message):
        msg, kb = build_checklist_msg()
        send(message.chat.id, msg, html=True, reply_markup=kb)

    @bot.message_handler(commands=['addtask'])
    @owner_only
    def addtask_cmd(message):
        label = arg_of(message)
        if not label:
            bot.reply_to(message, "Use: /addtask Current Affairs MCQ")
            return
        tid = "c_" + uuid.uuid4().hex[:5]
        with LOCK:
            state["tasks"].append({"id": tid, "label": label[:45]})
            save_state()
        bot.reply_to(message, f"✅ Task add ho gaya: {label}")

    @bot.message_handler(commands=['deltask'])
    @owner_only
    def deltask_cmd(message):
        a = arg_of(message)
        with LOCK:
            tasks = state["tasks"]
            if not a.isdigit():
                lines = ["Hataane ke liye number do: <code>/deltask 1</code>"]
                lines += [f"{i}. {esc(t['label'])}" for i, t in enumerate(tasks, 1)]
                send(message.chat.id, "\n".join(lines), html=True)
                return
            idx = int(a) - 1
            if 0 <= idx < len(tasks):
                removed = tasks.pop(idx)
                state["daily_done"].pop(removed["id"], None)
                save_state()
                bot.reply_to(message, f"🗑️ Hata diya: {removed['label']}")
            else:
                bot.reply_to(message, "Galat number.")

    @bot.message_handler(commands=['focus'])
    @owner_only
    def focus_cmd(message):
        a = arg_of(message)
        dur = DEFAULT_SESSION_MIN
        label = "Focus Session"
        if a:
            parts = a.split(maxsplit=1)
            if parts[0].isdigit():
                dur = max(5, min(240, int(parts[0])))
                label = parts[1] if len(parts) > 1 else f"{dur}m Focus Session"
            else:
                label = a
        start_session("study", label, dur, add_topic_on_done=(label != "Focus Session" and label != f"{dur}m Focus Session"))
        bot.reply_to(
            message,
            f"⏱️ <b>{esc(label)}</b> — <b>{dur} min</b> bilkul shaant rahunga!\nPhone side rakh do — <b>RAM bachao!</b>",
            parse_mode="HTML",
        )

    @bot.message_handler(commands=['topic'])
    @owner_only
    def topic_cmd(message):
        a = arg_of(message)
        if not a:
            bot.reply_to(message, "Use: /topic Polity Fundamental Rights")
            return
        add_topic(a)
        bot.reply_to(message, f"🔁 Topic save: <b>{esc(a)}</b>\n1, 3, aur 7 din baad yaad dilaunga!", parse_mode="HTML")

    @bot.message_handler(commands=['revise'])
    @owner_only
    def revise_cmd(message):
        send_revisions(message.chat.id)

    @bot.message_handler(commands=['note'])
    @owner_only
    def note_cmd(message):
        a = arg_of(message)
        if not a:
            bot.reply_to(message, "Use: /note Kal subah mock test dena hai")
            return
        with LOCK:
            state["notes"].append({"id": uuid.uuid4().hex[:6], "text": a[:250], "due_day": tomorrow_key(), "done": False})
            save_state()
        bot.reply_to(message, f"📌 Kal subah 9:00 AM par yaad dilaunga: {a}")

    @bot.message_handler(commands=['notes'])
    @owner_only
    def notes_cmd(message):
        with LOCK:
            ns = [n for n in state.get("notes", []) if not n.get("done")]
        if not ns:
            bot.reply_to(message, "Koi pending note nahi hai.")
            return
        lines = ["📌 <b>Pending Notes:</b>"]
        rows = []
        for n in ns[:10]:
            lines.append(f"• ({n['due_day']}) {esc(n['text'])}")
            rows.append([(f"✅ Done: {n['text'][:28]}", f"note:{n['id']}")])
        send(message.chat.id, "\n".join(lines), html=True, reply_markup=make_kb(rows))

    @bot.message_handler(commands=['worry'])
    @owner_only
    def worry_cmd(message):
        a = arg_of(message)
        if not a:
            bot.reply_to(message, "Use: /worry tension ka reason (6 PM Worry Time me dikhega)")
            return
        with LOCK:
            state["worries"].append({"id": uuid.uuid4().hex[:6], "text": a[:300], "day": today_key(), "ts": time.time()})
            save_state()
        bot.reply_to(message, "🧠 6 PM Worry Time ke liye park kar diya. Abhi RAM mat jalao!")

    @bot.message_handler(commands=['log'])
    @owner_only
    def log_cmd(message):
        a = arg_of(message)
        roll_day()
        if a:
            with LOCK:
                state["daily_logs"].append(a[:300])
                save_state()
            bot.reply_to(message, f"🧾 Log added: {a}")
            return
        with LOCK:
            logs = list(state.get("daily_logs", []))
        if not logs:
            bot.reply_to(message, "Aaj abhi koi log nahi hai. Likhne ke liye: /log 2hr polity kiya")
            return
        send(message.chat.id, "🧾 <b>Aaj ke Logs:</b>\n" + "\n".join(f"• {esc(x)}" for x in logs[-20:]), html=True)

    @bot.message_handler(commands=['week', 'progress'])
    @owner_only
    def week_cmd(message):
        send(message.chat.id, build_week_report(), html=True)

    @bot.message_handler(commands=['low'])
    @owner_only
    def low_cmd(message):
        with LOCK:
            state["low_mode"] = True
            save_state()
        send(message.chat.id, LOW_MODE_TARGETS, html=True)

    @bot.message_handler(commands=['setexam'])
    @owner_only
    def setexam_cmd(message):
        parts = arg_of(message).split(maxsplit=1)
        if not parts:
            bot.reply_to(message, "Use: /setexam 2027-06-13 UPPSC Pre")
            return
        try:
            datetime.date.fromisoformat(parts[0])
        except Exception:
            bot.reply_to(message, "Format galat hai. Use: YYYY-MM-DD (e.g. 2027-06-13)")
            return
        with LOCK:
            state["exam_date"] = parts[0]
            if len(parts) > 1:
                state["exam_name"] = parts[1][:40]
            save_state()
        bot.reply_to(message, f"🎯 Set! {exam_countdown_line()}", parse_mode="HTML")

    @bot.message_handler(commands=['news'])
    @owner_only
    def news_cmd(message):
        bot.send_chat_action(message.chat.id, 'typing')
        send_news(message.chat.id, label="TAAZA NEWS", summary_only=False)

    @bot.message_handler(commands=['summary'])
    @owner_only
    def summary_cmd(message):
        bot.send_chat_action(message.chat.id, 'typing')
        send_news(message.chat.id, label="NEWS SUMMARY", summary_only=True)

    @bot.message_handler(commands=['weather'])
    @owner_only
    def weather_cmd(message):
        bot.send_chat_action(message.chat.id, 'typing')
        city = arg_of(message) or state.get("city", "Delhi")
        send(message.chat.id, get_weather(city), html=True)

    @bot.message_handler(commands=['setcity'])
    @owner_only
    def setcity_cmd(message):
        a = arg_of(message)
        if not a:
            bot.reply_to(message, "Use: /setcity Lucknow")
            return
        with LOCK:
            state["city"] = a
            save_state()
        bot.reply_to(message, f"✅ Default city: {a}")

    @bot.message_handler(commands=['ping', 'status', 'uptime'])
    @owner_only
    def status_cmd(message):
        bot.reply_to(message, status_text(), parse_mode="HTML")

    @bot.message_handler(commands=['pause'])
    @owner_only
    def pause_cmd(message):
        global ALERTS_ACTIVE
        ALERTS_ACTIVE = False
        save_state()
        bot.reply_to(message, "⏸️ Auto reminders pause.")

    @bot.message_handler(commands=['resume'])
    @owner_only
    def resume_cmd(message):
        global ALERTS_ACTIVE
        ALERTS_ACTIVE = True
        save_state()
        bot.reply_to(message, "▶️ Auto reminders resume.")

    @bot.message_handler(commands=['clear'])
    @owner_only
    def clear_cmd(message):
        chat_memory.pop(message.chat.id, None)
        bot.reply_to(message, "🧹 Chat memory clear ho gayi.")

    @bot.message_handler(func=lambda m: True)
    @owner_only
    def handle_chat(message):
        if not message.text:
            return
        bot.send_chat_action(message.chat.id, 'typing')
        try:
            if route_intent(message):
                return
        except Exception as e:
            print(f"Route error: {e}")
        send(message.chat.id, ask_groq(message.chat.id, message.text))

# ================= 14. STARTUP =================
def start_background():
    for target in (run_web_server, keep_alive_loop, remote_sync_loop, heartbeat_loop, scheduler_loop):
        threading.Thread(target=target, daemon=True).start()

if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit("TELEGRAM_BOT_TOKEN set nahi hai. Render Environment mein add karein.")
    load_state()
    roll_day()
    try:
        _ph = state.get("last_heartbeat")
        if _ph:
            _gap = (now_ist() - datetime.datetime.fromisoformat(_ph)).total_seconds()
            if _gap > 240:
                DOWNTIME_NOTE = f"⚠️ Bot pichli baar ~{int(_gap // 3600)}h {int(_gap % 3600 // 60)}m band raha."
    except Exception:
        pass
    print("Hermes Routine & Study Coach Started...")
    start_background()
    if CHAT_ID:
        send(
            CHAT_ID,
            "🚀 <b>Hermes Routine & Study Coach ONLINE ✅</b>\n"
            f"Start: {START_TIME.strftime('%d-%b-%Y %H:%M')} IST\n"
            + (esc(DOWNTIME_NOTE) + "\n" if DOWNTIME_NOTE else "")
            + f"Save: {esc(PERSIST_MODE)}\n\n"
            "Help ke liye /help | Apna kaam karo, <b>RAM mat jalao!</b>",
            html=True,
        )
    while True:
        try:
            bot.infinity_polling(skip_pending=True, timeout=60, long_polling_timeout=30)
        except Exception as err:
            print(f"Polling error: {err}")
            time.sleep(5)
