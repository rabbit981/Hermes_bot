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
MORNING_WAIT_MIN = 45          # 45 min wait after wake-up for paani + exercise
EXTEND_STEP_MIN = 20           # default +20 min extension when task not finished
MOVIE_PAUSE_MIN = 120          # 2 hours
WORRY_MIN = 15
MEAL_HOUR = 16                 # 4:00 PM
RESET_HOUR = 18                # 6:00 PM
WIND_DOWN_HM = (0, 45)         # 12:45 AM
DAY_WRAP_HM = (23, 55)         # 11:55 PM: "aaj ka time khatam — kitna kiya, kitna skip kiya"
COUNTDOWN_MILESTONES = (
    ("cd_10h", "14:00", 10),   # 10 hours left till 12 AM
    ("cd_2h", "22:00", 2),     # 2 hours left till 12 AM
)

# Fixed important days (India & UPPSC-relevant + major fixed holidays)
FIXED_IMPORTANT_DAYS = {
    (1, 1): ["🎉 New Year's Day"],
    (1, 4): ["World Braille Day"],
    (1, 9): ["Pravasi Bharatiya Diwas"],
    (1, 10): ["World Hindi Day (Vishwa Hindi Diwas)"],
    (1, 12): ["National Youth Day (Swami Vivekananda Jayanti)"],
    (1, 14): ["🌾 Makar Sankranti / Pongal (approx)"],
    (1, 15): ["Indian Army Day"],
    (1, 23): ["Parakram Diwas (Netaji Subhas Chandra Bose Jayanti)"],
    (1, 24): ["Uttar Pradesh Diwas & National Girl Child Day"],
    (1, 25): ["National Voters' Day & National Tourism Day"],
    (1, 26): ["🇮🇳 Republic Day (National Holiday)"],
    (1, 30): ["Martyrs' Day (Shaheed Diwas)"],
    (2, 2): ["World Wetlands Day"],
    (2, 4): ["World Cancer Day"],
    (2, 13): ["National Women's Day & World Radio Day"],
    (2, 21): ["International Mother Language Day"],
    (2, 28): ["National Science Day"],
    (3, 8): ["International Women's Day"],
    (3, 15): ["World Consumer Rights Day"],
    (3, 20): ["World Sparrow Day"],
    (3, 21): ["World Forestry Day"],
    (3, 22): ["World Water Day & Bihar Diwas"],
    (3, 23): ["Shaheed Diwas (Bhagat Singh, Rajguru, Sukhdev)"],
    (3, 24): ["World Tuberculosis (TB) Day"],
    (4, 7): ["World Health Day"],
    (4, 14): ["🙏 Dr. B.R. Ambedkar Jayanti (Holiday)"],
    (4, 18): ["World Heritage Day"],
    (4, 21): ["National Civil Services Day"],
    (4, 22): ["Earth Day"],
    (4, 24): ["National Panchayati Raj Day"],
    (5, 1): ["International Labour Day / May Day"],
    (5, 3): ["World Press Freedom Day"],
    (5, 8): ["World Red Cross Day"],
    (5, 11): ["National Technology Day"],
    (5, 12): ["International Nurses Day"],
    (5, 21): ["Anti-Terrorism Day"],
    (5, 22): ["International Biodiversity Day"],
    (5, 31): ["World No Tobacco Day"],
    (6, 5): ["World Environment Day"],
    (6, 8): ["World Oceans Day"],
    (6, 12): ["World Day Against Child Labour"],
    (6, 14): ["World Blood Donor Day"],
    (6, 21): ["🧘 International Yoga Day"],
    (6, 29): ["National Statistics Day"],
    (7, 1): ["National Doctors' Day & GST Day"],
    (7, 11): ["World Population Day"],
    (7, 26): ["Kargil Vijay Diwas"],
    (7, 29): ["International Tiger Day"],
    (8, 6): ["Hiroshima Day"],
    (8, 7): ["National Handloom Day & Javelin Day"],
    (8, 9): ["Quit India Day & World Tribal Day"],
    (8, 12): ["International Youth Day"],
    (8, 15): ["🇮🇳 Independence Day (National Holiday)"],
    (8, 20): ["Sadbhavna Diwas"],
    (8, 23): ["National Space Day"],
    (8, 29): ["National Sports Day (Major Dhyan Chand Jayanti)"],
    (9, 5): ["Teachers' Day (Dr. S. Radhakrishnan Jayanti)"],
    (9, 8): ["International Literacy Day"],
    (9, 14): ["Hindi Diwas"],
    (9, 15): ["Engineers' Day"],
    (9, 16): ["World Ozone Day"],
    (9, 21): ["International Day of Peace"],
    (9, 27): ["World Tourism Day"],
    (10, 2): ["🇮🇳 Gandhi Jayanti & Shastri Jayanti (National Holiday)"],
    (10, 8): ["Indian Air Force Day"],
    (10, 11): ["International Girl Child Day"],
    (10, 15): ["World Students' Day (APJ Abdul Kalam Jayanti)"],
    (10, 16): ["World Food Day"],
    (10, 24): ["United Nations Day"],
    (10, 31): ["National Unity Day (Rashtriya Ekta Diwas)"],
    (11, 7): ["National Cancer Awareness Day"],
    (11, 9): ["Uttarakhand Foundation Day"],
    (11, 11): ["National Education Day"],
    (11, 14): ["Children's Day (Bal Diwas)"],
    (11, 15): ["Janjatiya Gaurav Diwas (Birsa Munda Jayanti)"],
    (11, 26): ["Constitution Day (Samvidhan Diwas) & National Milk Day"],
    (12, 1): ["World AIDS Day"],
    (12, 2): ["National Pollution Control Day"],
    (12, 4): ["Indian Navy Day"],
    (12, 7): ["Armed Forces Flag Day"],
    (12, 10): ["Human Rights Day"],
    (12, 14): ["National Energy Conservation Day"],
    (12, 16): ["Vijay Diwas"],
    (12, 22): ["National Mathematics Day"],
    (12, 23): ["Kisan Diwas (Chaudhary Charan Singh Jayanti)"],
    (12, 24): ["National Consumer Day"],
    (12, 25): ["🎄 Christmas Day (Holiday) & Good Governance Day"],
}

# Verified movable major Indian festivals & holidays (2027; moon-sighting dates marked tentative)
MOVABLE_FESTIVALS = {
    "2027-03-06": ["🔱 Maha Shivratri (Festival)"],
    "2027-03-10": ["🌙 Eid-ul-Fitr (Tentative, Moon Sighting)"],
    "2027-03-21": ["🔥 Holika Dahan"],
    "2027-03-22": ["🎨 Holi / Dhulandi (Major Festival & Holiday)"],
    "2027-04-15": ["🙏 Ram Navami (Gazetted Holiday)"],
    "2027-05-17": ["🌙 Eid-ul-Adha / Bakrid (Tentative, Moon Sighting)"],
    "2027-06-16": ["🕌 Muharram (Tentative)"],
    "2027-08-15": ["🌙 Eid-e-Milad (Tentative)"],
    "2027-08-17": ["🧵 Raksha Bandhan (Festival)"],
    "2027-08-25": ["🦚 Janmashtami (Gazetted Holiday)"],
    "2027-09-04": ["🐘 Ganesh Chaturthi (Festival)"],
    "2027-09-30": ["🪔 Sharad Navratri Begins"],
    "2027-10-07": ["🙏 Durga Ashtami"],
    "2027-10-08": ["🙏 Maha Navami"],
    "2027-10-09": ["🏹 Dussehra / Vijayadashami (Major Festival & Holiday)"],
    "2027-10-27": ["✨ Dhanteras"],
    "2027-10-28": ["🪔 Chhoti Diwali / Naraka Chaturdasi"],
    "2027-10-29": ["🪔 Diwali / Lakshmi Puja (Major Festival & Holiday)"],
    "2027-10-30": ["🐄 Govardhan Puja"],
    "2027-10-31": ["❤️ Bhai Dooj"],
    "2027-11-04": ["🌅 Chhath Puja (Major Festival)"],
    "2027-11-14": ["🙏 Guru Nanak Jayanti (Gazetted Holiday)"],
}

WEEKDAY_ALIASES = {
    "monday": 0, "mon": 0, "somwar": 0, "somvar": 0,
    "tuesday": 1, "tue": 1, "tues": 1, "mangalwar": 1, "mangalvar": 1,
    "wednesday": 2, "wed": 2, "budhwar": 2, "budhvar": 2,
    "thursday": 3, "thu": 3, "thur": 3, "thurs": 3, "guruwar": 3, "guruvar": 3, "brihaspatiwar": 3,
    "friday": 4, "fri": 4, "shukrawar": 4, "shukravar": 4,
    "saturday": 5, "sat": 5, "shaniwar": 5, "shanivar": 5,
    "sunday": 6, "sun": 6, "raviwar": 6, "ravivar": 6, "itwar": 6,
}

MONTH_ALIASES = {
    "jan": 1, "january": 1,
    "feb": 2, "february": 2,
    "mar": 3, "march": 3,
    "apr": 4, "april": 4,
    "may": 5,
    "jun": 6, "june": 6,
    "jul": 7, "july": 7,
    "aug": 8, "august": 8,
    "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10,
    "nov": 11, "november": 11,
    "dec": 12, "december": 12,
}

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
    "🎯 Protect your focus — skip the scroll, do one small block.",
    "⚡ Less noise, more output. Keep your mind clean!",
    "🧠 One distraction costs an hour. Stay locked in!",
]

WATER_SNACK_LINES = [
    "💧 1 glass <b>paani piyo</b>! Body & dimag dono charge honge.",
    "💧 Paani piya ya bhool gaye? Abhi 1 glass pi lo.",
    "🥜 Thoda halka <b>snacks / fruit / dry fruits</b> kha lo aur paani piyo.",
    "💧 Break lo: paani piyo, aankhein door dekho, seedhe baitho.",
    "🍎 Halka snack time? Khaali pet mat padho — paani + kuch healthy le lo.",
    "💧 Quick hydration check! Drink a glass of water and stretch for 30 sec.",
    "👀 20-20-20 eye break + drink some water. Your brain needs fuel!",
    "🪑 Posture check: sit straight, sip water, relax your shoulders.",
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
    tz_name = "Asia/Kolkata"
    try:
        tz_name = state.get("tz_name") or "Asia/Kolkata"
        tz = pytz.timezone(tz_name)
    except Exception:
        tz = IST
    return datetime.datetime.now(tz)

ANTI_IGNORE_POOL = [
    # Hinglish (strict-friendly)
    "👀 Gayab kahan ho? Reply tak nahi! Phone side rakho — ek chhota step lo.",
    "🧠 Sach batao, Reels/Shorts to nahi chala rahe? Apna RAM mat jalao!",
    "⚡ Kar kya rahe ho bhai? Time chal raha hai — abhi check-in do.",
    "🚫 Faltu behas ya scroll se dur raho — apna kaam pehle!",
    "📵 Ek Reel se poora ghanta jaata hai. Phone neeche rakho, seat par wapas aao!",
    "🔥 Shant dimag + deep kaam = jeet. Chhota 25-45 min sprint maaro!",
    "🎯 Silent rehne se target nahi nikalta — status batao ya /list dabao.",
    "💧 Paani piya kya? Seedhe baitho, 2 gahri saans lo, phir start karo.",
    "⏱️ Abhi bistar pe phone ya study table pe? Jo hai seedha batao!",
    "🚀 Perfection mat dhoondo — bas start karo, momentum khud ban jayega.",
    "📌 Ek chhota task tick karo, dimag khud halka hoga.",
    "🧘 Aankhein door dekho, paani piyo, aur wapas apni jagah par!",
    # Simple English (mix)
    "👋 Quick check-in: what are you working on right now?",
    "🎯 Small progress beats zero progress. Pick one task and hit start!",
    "📵 Put the phone face down for 45 minutes — your future self will thank you.",
    "⏳ Time is quietly moving. Want to knock out just one short block?",
    "🧠 Protect your mental RAM — skip random videos and come back to your desk.",
    "✨ You don't need motivation, just start the first 5 minutes.",
    "📋 Tap /list anytime to tick off what's done and see what's left.",
    "💪 Calm mind, steady pace. Let's do one solid session right now!",
    # Light random check-ins
    "☕ Chai/paani break hua ya abhi bhi soch rahe ho start karne ka?",
    "🎲 Random check: phone screen time zyada ho raha hai ya padhai?",
    "🌱 Slow day bhi chalta hai — bas 1 chhota tick karke streak zinda rakho.",
    "🔔 Knock knock! Still on track, or need a short break (`break 2`)?",
]

def shuffle_pick(bag_name, pool):
    """Persistent ShuffleBag: never repeats until pool exhausted and never back-to-back."""
    if not pool:
        return ""
    if len(pool) == 1:
        return pool[0]
    with LOCK:
        bags = state.setdefault("shuffle_bags", {})
        b = bags.get(bag_name)
        if not isinstance(b, dict):
            b = {"order": [], "last": None}
        order = [i for i in b.get("order", []) if isinstance(i, int) and 0 <= i < len(pool)]
        last_idx = b.get("last")
        if not order:
            order = list(range(len(pool)))
            random.shuffle(order)
            if last_idx is not None and len(order) > 1 and order[0] == last_idx:
                order[0], order[-1] = order[-1], order[0]
        pick_idx = order.pop(0)
        bags[bag_name] = {"order": order, "last": pick_idx}
        save_state()
        return pool[pick_idx]

def record_user_note(text, max_items=40):
    """Save short natural user messages for Sunday's 'kya kya bola tha' report."""
    cleaned = str(text or "").strip()
    if not cleaned or cleaned.startswith("/"):
        return
    if len(cleaned) < 3:
        return
    stamp = now_ist().strftime("%H:%M")
    entry = f"[{stamp}] {cleaned[:180]}"
    with LOCK:
        arr = state.setdefault("said_today", [])
        if arr and arr[-1].endswith(cleaned[:180]):
            return
        arr.append(entry)
        state["said_today"] = arr[-max_items:]
        save_state()

def record_study_minutes(label, minutes, done=True, start_ts=None, task_id=None, replace_task_time=False):
    """Logs study minutes without double-counting per task_id."""
    mins = max(1, int(round(minutes or 0)))
    end_dt = now_ist()
    if start_ts:
        try:
            start_dt = datetime.datetime.fromtimestamp(start_ts, tz=end_dt.tzinfo)
        except Exception:
            start_dt = end_dt - datetime.timedelta(minutes=mins)
    else:
        start_dt = end_dt - datetime.timedelta(minutes=mins)
    with LOCK:
        tmap = state.setdefault("task_minutes_today", {})
        if task_id:
            prev = int(tmap.get(task_id, 0) or 0)
            if prev > 0 and not replace_task_time:
                return 0
            delta = mins - prev
            tmap[task_id] = mins
        else:
            delta = mins

        state["study_minutes_today"] = max(0, int(state.get("study_minutes_today", 0) or 0) + delta)
        state["total_study_minutes"] = max(0, int(state.get("total_study_minutes", 0) or 0) + delta)
        sessions = state.setdefault("sessions_today", [])
        if task_id and replace_task_time:
            updated = False
            for s in reversed(sessions):
                if s.get("task_id") == task_id:
                    s["min"] = mins
                    s["label"] = str(label)[:80]
                    s["done"] = bool(done)
                    s["end_hhmm"] = end_dt.strftime("%H:%M")
                    updated = True
                    break
            if not updated:
                sessions.append({
                    "label": str(label)[:80],
                    "min": mins,
                    "done": bool(done),
                    "task_id": task_id,
                    "start_hhmm": start_dt.strftime("%H:%M"),
                    "end_hhmm": end_dt.strftime("%H:%M"),
                })
        else:
            sessions.append({
                "label": str(label)[:80],
                "min": mins,
                "done": bool(done),
                "task_id": task_id or "",
                "start_hhmm": start_dt.strftime("%H:%M"),
                "end_hhmm": end_dt.strftime("%H:%M"),
            })
        state["sessions_today"] = sessions[-40:]
        save_state()
    return delta

def remove_task_study_minutes(task_id):
    """Removes auto-recorded study time when a user unchecks a task."""
    with LOCK:
        tmap = state.setdefault("task_minutes_today", {})
        prev = int(tmap.pop(task_id, 0) or 0)
        if prev > 0:
            state["study_minutes_today"] = max(0, int(state.get("study_minutes_today", 0) or 0) - prev)
            state["total_study_minutes"] = max(0, int(state.get("total_study_minutes", 0) or 0) - prev)
            sessions = state.get("sessions_today", [])
            for i in range(len(sessions) - 1, -1, -1):
                if sessions[i].get("task_id") == task_id:
                    sessions.pop(i)
                    break
            save_state()
    return prev

def is_study_task_id(tid):
    with LOCK:
        task = next((t for t in state.get("tasks", DEFAULT_TASKS) if t["id"] == tid), None)
    if not task:
        return False
    return get_task_slot(task) in ("day", "night")

def backfill_ticked_study_minutes():
    """One-time migration: gives 45m to already-ticked study tasks if today's time is still 0."""
    with LOCK:
        tmap = state.setdefault("task_minutes_today", {})
        if tmap or int(state.get("study_minutes_today", 0) or 0) > 0:
            return 0
        done_map = state.get("daily_done", {})
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        added = 0
        for t in tasks:
            if done_map.get(t["id"]) and get_task_slot(t) in ("day", "night"):
                tmap[t["id"]] = DEFAULT_SESSION_MIN
                state["sessions_today"].append({
                    "label": t["label"][:80],
                    "min": DEFAULT_SESSION_MIN,
                    "done": True,
                    "task_id": t["id"],
                    "start_hhmm": "",
                    "end_hhmm": now_ist().strftime("%H:%M"),
                })
                added += DEFAULT_SESSION_MIN
        if added > 0:
            state["study_minutes_today"] = added
            state["total_study_minutes"] = int(state.get("total_study_minutes", 0) or 0) + added
            save_state()
        return added

def main_reply_kb():
    """Always-handy inline keyboard with List, Report, Reset Day, Break."""
    return make_kb([
        [("📋 List / Status", "show:list"), ("⏱️ 45m Focus", "sess:start45")],
        [("☕ Break 2h", "brk:120"), ("☕ Break 3h", "brk:180"), ("🔄 Reset Day 1", "day:reset")],
    ])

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

def fmt_duration(minutes):
    m = max(0, int(round(minutes or 0)))
    h, rem = divmod(m, 60)
    if h and rem:
        return f"{h}h {rem}m"
    if h:
        return f"{h}h"
    return f"{rem}m"

def fmt_date_full(d):
    if isinstance(d, datetime.datetime):
        d = d.date()
    return d.strftime("%A, %d %b %Y")

def get_special_days(d):
    if isinstance(d, datetime.datetime):
        d = d.date()
    items = []
    iso = d.isoformat()
    for name in MOVABLE_FESTIVALS.get(iso, []):
        if name not in items:
            items.append(name)
    for name in FIXED_IMPORTANT_DAYS.get((d.month, d.day), []):
        if name not in items:
            items.append(name)
    return items

def special_days_line(d):
    items = get_special_days(d)
    if not items:
        return ""
    return "🎊 <b>Aaj ka Special Din:</b> " + " | ".join(esc(x) for x in items)

def time_left_today(dt=None):
    """Exact time remaining until midnight (12:00 AM IST)."""
    dt = dt or now_ist()
    secs_left = max(0, 86400 - (dt.hour * 3600 + dt.minute * 60 + dt.second))
    total_min = (secs_left + 59) // 60 if secs_left else 0
    if total_min > 1440:
        total_min = 1440
    h, m = divmod(total_min, 60)
    if h and m:
        label = f"{h} ghante {m} min"
    elif h:
        label = f"{h} ghante"
    else:
        label = f"{m} min"
    return h, m, label

def countdown_line(dt=None):
    dt = dt or now_ist()
    h, m, label = time_left_today(dt)
    if h >= 10:
        return f"⏳ Aaj ke <b>{label}</b> bache hain — aaram se ek-ek karke karo."
    if h >= 4:
        return f"⏳ Raat 12 bajne mein <b>{label}</b> bache hain — bacha kaam focus se niptao."
    if h >= 1:
        return f"⏳ Bas <b>{label}</b> bache hain aaj ke — jitna ho sake aaram se karo, tension mat lo."
    return f"⏳ Aaj ka aakhiri <b>{label}</b> — wrap up karo, kal fresh start."

def ensure_day_counter_start(dt=None):
    dt = dt or now_ist()
    with LOCK:
        raw = state.get("day_counter_start") or ""
        try:
            if raw:
                datetime.date.fromisoformat(raw)
                return raw
        except Exception:
            pass
        val = today_key(dt)
        state["day_counter_start"] = val
        return val

def day_number(dt=None):
    d = dt.date() if isinstance(dt, datetime.datetime) else (dt or routine_date())
    start_s = ensure_day_counter_start()
    try:
        sd = datetime.date.fromisoformat(start_s)
        return max(1, (d - sd).days + 1)
    except Exception:
        return 1

def reset_day_counter(dt=None):
    dt = dt or now_ist()
    with LOCK:
        state["day_counter_start"] = today_key(dt)
        save_state()
    return 1

def fmt_hours_only(minutes):
    return fmt_duration(minutes)

# ================= 4. STATE (file + optional Upstash cloud) =================
DEFAULT_STATE = {
    "alerts_active": True,
    "city": "Delhi",
    "exam_date": None,
    "exam_name": "UPPSC",
    "last_heartbeat": None,
    "tasks": copy.deepcopy(DEFAULT_TASKS),
    "current_day": "",
    "day_counter_start": "",   # YYYY-MM-DD for Day 1 (e.g., today Tuesday -> Day 1)
    "daily_done": {},          # {task_id: True}
    "task_minutes_today": {},  # {task_id: int_minutes} -> 45m default per study task, prevents double counting
    "study_minutes_today": 0,  # total study minutes logged today
    "total_study_minutes": 0,  # running cumulative study minutes across all days
    "sessions_today": [],      # [{"label": str, "min": int, "done": bool, "start_hhmm": str, "end_hhmm": str}]
    "history": {},             # {day_key: {"done": [...], "total": int, "missed": [...], "logs": [...], "sessions": [...], "study_minutes": int, "day_num": int, "low_mode": bool}}
    "missed_yesterday": [],    # list of task labels carried forward
    "awake_today": False,      # True once user says "uth gaya" or clicks Wake button
    "last_wake_ping": 0,       # repeats wake ping until user wakes up (even if late!)
    "morning_ready": False,    # True once paani + exercise done & Reasoning started
    "morning_shown_ts": 0,
    "morning_wait_until": 0,   # 45 min after wake-up wait timer (extendable +20m/+10m)
    "morning_wait_total_min": 0,
    "morning_wait_notified": False,
    "tz_name": "Asia/Kolkata", # custom timezone via /settz
    "shuffle_bags": {},        # persistent anti-repeat message pools
    "said_today": [],          # short messages/notes user sent today ("kya kya bola tha")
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
        if not state.get("day_counter_start"):
            state["day_counter_start"] = today_key()
        if not isinstance(state.get("task_minutes_today"), dict):
            state["task_minutes_today"] = {}
        backfill_ticked_study_minutes()
        if not state.get("total_study_minutes") and isinstance(state.get("history"), dict):
            hist_mins = sum(int(h.get("study_minutes", 0) or 0) for h in state["history"].values())
            state["total_study_minutes"] = hist_mins + int(state.get("study_minutes_today", 0) or 0)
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
            prev_mins = int(state.get("study_minutes_today", 0) or 0)
            prev_sessions = list(state.get("sessions_today", []))
            prev_day_num = day_number(prev_dt)
            rem_done = [n["text"] for n in state.get("notes", []) if n.get("done_on") == prev]
            rem_created = [n["text"] for n in state.get("notes", []) if n.get("created_on") == prev]
            # On Sunday, missed items aren't stacked onto Monday regular list
            if prev_dt.weekday() == 6:
                done_ids = [k for k, v in done_map.items() if v]
                state["history"][prev] = {
                    "done": done_ids,
                    "total": len(done_ids),
                    "missed": [],
                    "logs": list(state.get("daily_logs", [])),
                    "said": list(state.get("said_today", [])),
                    "sessions": prev_sessions,
                    "study_minutes": prev_mins,
                    "day_num": prev_day_num,
                    "reminders_done": rem_done,
                    "reminders_created": rem_created,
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
                    "said": list(state.get("said_today", [])),
                    "sessions": prev_sessions,
                    "study_minutes": prev_mins,
                    "day_num": prev_day_num,
                    "reminders_done": rem_done,
                    "reminders_created": rem_created,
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
        ensure_day_counter_start(dt)
        state["daily_done"] = {}
        state["task_minutes_today"] = {}
        state["study_minutes_today"] = 0
        state["sessions_today"] = []
        state["said_today"] = []
        state["awake_today"] = False
        state["last_wake_ping"] = 0
        state["morning_ready"] = False
        state["morning_shown_ts"] = 0
        state["morning_wait_until"] = 0
        state["morning_wait_total_min"] = 0
        state["morning_wait_notified"] = False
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
    d_now = now_ist()
    d_num = day_number(d_now)
    study_today = int(state.get("study_minutes_today", 0) or 0)
    study_total = int(state.get("total_study_minutes", 0) or 0)
    lines = [header or f"📋 <b>AAJ KA TASK CHECKLIST — Day {d_num}</b>"]
    lines.append(f"📅 {esc(fmt_date_full(d_now))}")
    sp_line = special_days_line(d_now)
    if sp_line:
        lines.append(sp_line)
    ex_line = exam_countdown_line()
    if ex_line:
        lines.append(ex_line)
    if low:
        lines.append("🛟 <i>Rescue Mode ON (minimum targets)</i>")
    lines.append(f"Progress: <b>{done_cnt}/{len(tasks)} Done</b> | Streak: 🔥 {streak} din")
    lines.append(f"⏱️ Aaj: <b>{fmt_duration(study_today)}</b> | Total: <b>{fmt_duration(study_total)}</b>")
    lines.append(countdown_line(d_now))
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
        lines.append("\n🎉 <b>Zabardast! Aaj ke saare tasks complete!</b>\n" + shuffle_pick("ram", RAM_LINES))
    else:
        lines.append("\n<i>Tick karte hi uska reminder band ho jayega.</i>\n" + shuffle_pick("ram", RAM_LINES))

    rows.append([("⏱️ 45m Focus Start", "sess:start45"), ("📋 List / Report", "show:list")])
    rows.append([("🔄 Reset Task", "task:reset"), ("🔄 Reset Day 1", "day:reset")])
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
    d_now = now_ist()
    d_num = day_number(d_now)
    sp_line = special_days_line(d_now)
    extra = f"\n{sp_line}" if sp_line else ""
    return (
        f"🌅 <b>Good Morning! (Day {d_num})</b>\n"
        f"📅 {esc(fmt_date_full(d_now))}{extra}\n\n"
        "Jab tak uthke nahi bologe, tab tak yaad dilata rahunga — padhai ka koi tension nahi, pehle utho!\n"
        "<i>Uth jao toh button dabao ya likho \"uth gaya\".</i>",
        make_kb([[("✅ Uth gaya!", "am:awake")]]),
    )

def build_morning_msg():
    roll_day()
    d_now = now_ist()
    d_num = day_number(d_now)
    with LOCK:
        wait_until = state.get("morning_wait_until", 0)
        wait_total = int(state.get("morning_wait_total_min", 0) or MORNING_WAIT_MIN)
        m_ready = state.get("morning_ready", False)

    lines = [
        f"🙌 <b>Uth gaye! Shabash! — Day {d_num}</b>",
        f"📅 <b>{esc(fmt_date_full(d_now))}</b>",
    ]
    sp_line = special_days_line(d_now)
    if sp_line:
        lines.append(sp_line)
    lines.append(countdown_line(d_now))
    lines.append("─────────────────────")
    lines.append(
        "Ab seedha sab kuch mat socho — <b>pehle ye 3 step karo:</b>\n\n"
        "1️⃣ <b>Paani piyo</b> (1–2 glass)\n"
        "2️⃣ <b>Exercise / thoda stretch</b> karo\n"
        "3️⃣ <b>🚫 NO Reels / Shorts</b> (RAM jaayega! Faltu behas bhi mat karna)"
    )
    if not m_ready:
        if wait_until and time.time() < wait_until:
            rem_min = max(1, int((wait_until - time.time()) // 60) + 1)
            lines.append(f"\n⏳ <b>{rem_min} min wait chal raha hai</b> (total {wait_total}m) — jab tak Paani & Exercise tick na karo, koi study task nahi dunga!")
        else:
            lines.append(f"\n⏳ <b>{MORNING_WAIT_MIN} min wait</b> — jab tak Paani & Exercise tick na karo, koi study task nahi dunga!")
    lines.append("\nUske baad <b>🧩 Reasoning</b> se start karo (45m ya zaroorat ho to +20m/+10m badha sakte ho).")

    ex_line = exam_countdown_line(d_now)
    if ex_line:
        lines.append("\n" + ex_line)

    rows = [
        [("✅ Paani & Exercise Done → Reasoning", "am:ready")],
        [("⏳ +20 min aur", "am:plus20"), ("⏱️ +10 min aur", "am:plus10")],
        [("🧩 45m Reasoning Start", "am:reason45")],
        [("📋 List", "show:list"), ("🔄 Reset Day 1", "day:reset")],
    ]
    with LOCK:
        missed = list(state.get("missed_yesterday", []))
    if missed:
        lines.append(f"\n📌 <i>Kal {len(missed)} kaam miss hua tha — pehle aaj ka paani, exercise & Reasoning nipatao, baaki yaad dila dunga.</i>")

    notes = due_notes(d_now)
    if notes:
        lines.append("\n📝 <b>Aaj ke Reminders / Notes:</b>")
        for n in notes[:6]:
            t_tag = f" <i>({esc(n['due_time'])})</i>" if n.get("due_time") else ""
            lines.append(f"• {esc(n['text'])}{t_tag}")
            rows.append([(f"✅ Reminder Done: {n['text'][:24]}", f"note:{n['id']}")])

    revs = due_revisions(d_now)
    if revs:
        lines.append(f"\n🔁 <i>Aaj {len(revs)} topic revision due hai — Reasoning ke baad bataunga.</i>")

    if is_sunday(d_now):
        lines.append("\n🗓️ <i>Aaj Sunday hai = ONLY Revision Day + Weekly Report!</i>")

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
                + shuffle_pick("ram", RAM_LINES)
            )
            return txt, make_kb([[("⏱️ 45m Extra Focus", "sess:start45")]])
        txt = (
            f"{header or '🎉 <b>LEGEND!</b>'}\n"
            "Aaj ke saare subjects complete ho gaye!\n"
            "11:55 PM par final report aayegi. " + shuffle_pick("ram", RAM_LINES)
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
        f"<i>Day {day_number(dt)}</i> | {countdown_line(dt)}",
        slot_note + f"<b>{esc(task['label'])}</b> — hua ya nahi?",
    ]
    if ex_line:
        lines.append(ex_line)
    if not dynamic:
        lines.append("\n<i>Ek-ek karke nipatate hain, tension mat lo.</i>\n" + shuffle_pick("ram", RAM_LINES))
    kb = make_kb([
        [("✅ Ho gaya", f"qdone:{task['id']}"), ("⏱️ 45m Abhi Kar Raha", f"qgo:{task['id']}")],
        [("⏭️ Skip / Baad Me", f"qskip:{task['id']}"), ("📋 List", "show:list")],
    ])
    return "\n".join(lines), kb

def build_today_report(dt=None):
    """Anytime snapshot for 'report' or 'list' button/keyword."""
    dt = dt or now_ist()
    roll_day(dt)
    d_num = day_number(dt)
    with LOCK:
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        study_today = int(state.get("study_minutes_today", 0) or 0)
        study_total = int(state.get("total_study_minutes", 0) or 0)
        sessions = list(state.get("sessions_today", []))
        logs = list(state.get("daily_logs", []))
        said = list(state.get("said_today", []))
        streak = state.get("streak", 0)
        sess = state.get("active_session")
        m_ready = state.get("morning_ready", False)
        awake = state.get("awake_today", False)
        wait_until = state.get("morning_wait_until", 0)
        all_notes = [n for n in state.get("notes", []) if not n.get("done")]

    done_list = [t["label"] for t in tasks if done_map.get(t["id"])]
    pending_list = [t["label"] for t in tasks if not done_map.get(t["id"])]
    today_s = today_key(dt)
    due_n = [n for n in all_notes if n.get("due_day", "") <= today_s]
    up_n = [n for n in all_notes if n.get("due_day", "") > today_s]

    lines = [
        f"📋 <b>AAJ KI LIST & REPORT — Day {d_num}</b>",
        f"📅 <b>{esc(fmt_date_full(dt))}</b>",
    ]
    sp_line = special_days_line(dt)
    if sp_line:
        lines.append(sp_line)
    lines.append(countdown_line(dt))
    lines.append("─────────────────────")
    lines.append(f"⏱️ Aaj Padha: <b>{fmt_duration(study_today)}</b>")
    lines.append(f"📈 Grand Total (Running): <b>{fmt_duration(study_total)}</b>")
    lines.append(f"📊 Tasks: <b>{len(done_list)}/{len(tasks)} Done</b> | Streak: 🔥 {streak} din")

    # Active session / Break / Morning gate status
    now_ts = time.time()
    if sess and now_ts < sess.get("end_ts", 0):
        left = max(1, int((sess["end_ts"] - now_ts) // 60) + 1)
        kind = sess.get("kind")
        if kind == "break":
            lines.append(f"☕ <b>Break Mode ON</b> ({left} min bache — NO messages)")
        elif kind == "nap":
            lines.append(f"😴 <b>Power Nap ON</b> ({left} min bache — NO messages)")
        elif kind == "mute":
            lines.append(f"🤫 <b>Quiet Mode ON</b> ({left} min bache)")
        else:
            lines.append(f"▶️ Active: <b>{esc(sess.get('label', 'Session'))}</b> ({left} min bache)")
    elif awake and not m_ready:
        if wait_until and now_ts < wait_until:
            left = max(1, int((wait_until - now_ts) // 60) + 1)
            lines.append(f"🌅 Morning Gate: Paani & Exercise pending ({left} min bache)")
        else:
            lines.append("🌅 Morning Gate: Paani & Exercise tick pending")

    if done_list:
        lines.append("\n<b>✅ Pura Ho Gaya:</b>")
        tmap = state.get("task_minutes_today", {})
        for t in tasks:
            if done_map.get(t["id"]):
                tm = f" ({fmt_duration(tmap[t['id']])})" if tmap.get(t["id"]) else ""
                lines.append(f"• {esc(t['label'])}{tm}")
    if pending_list and not is_sunday(dt):
        lines.append("\n<b>⬜ Bacha Hua (Pending):</b>\n" + "\n".join(f"• {esc(x)}" for x in pending_list))
    if sessions:
        lines.append("\n<b>⏱️ Aaj ke Sessions:</b>")
        for s in sessions[-8:]:
            st = "✅" if s.get("done") else "⏳"
            lines.append(f"• {st} {esc(s.get('label', 'Study'))} — {fmt_duration(s.get('min', 0))} ({s.get('start_hhmm', '')}–{s.get('end_hhmm', '')})")
    if due_n:
        lines.append("\n<b>📌 Aaj ke Reminders:</b>")
        for n in due_n[:6]:
            t_tag = f" ({esc(n['due_time'])})" if n.get("due_time") else ""
            lines.append(f"• {esc(n['text'])}{t_tag}")
    if up_n:
        lines.append("\n<b>🗓️ Upcoming Reminders:</b>")
        for n in sorted(up_n, key=lambda x: x.get("due_day", ""))[:6]:
            t_tag = f" {esc(n['due_time'])}" if n.get("due_time") else ""
            lines.append(f"• ({n['due_day']}{t_tag}) {esc(n['text'])}")
    if logs:
        lines.append("\n<b>🧾 Aaj Kya Kiya (Logs):</b>\n" + "\n".join(f"• {esc(x)}" for x in logs[-8:]))
    elif said:
        lines.append("\n<b>💬 Aaj Kya Bola Tha:</b>\n" + "\n".join(f"• {esc(x)}" for x in said[-6:]))

    lines.append("\n<i>Neeche se ek saath 2-3 tasks tick/uncheck kar sakte ho (har study task = 45m, ya likho \"code 1 hour\").</i>")

    # Full 1-tap tick buttons for every task right inside /list (in-place refresh via lt:)
    kb_rows = []
    if not is_sunday(dt):
        tmap = state.get("task_minutes_today", {})
        for t in tasks:
            ok = bool(done_map.get(t["id"]))
            tm = f" ({fmt_duration(tmap[t['id']])})" if ok and tmap.get(t["id"]) else ""
            btn_txt = f"{'✅' if ok else '⬜'} {t['label']}{tm}"
            kb_rows.append([(btn_txt[:44], f"lt:{t['id']}")])
    kb_rows.append([("📋 Tasks Checklist", "show:tasks"), ("📊 Weekly Report", "show:week")])
    kb_rows.append([("☕ Break 2h", "brk:120"), ("☕ Break 3h", "brk:180")])
    kb_rows.append([("🔄 Reset Task", "task:reset"), ("🔄 Reset Day 1", "day:reset")])
    return "\n".join(lines), make_kb(kb_rows)

def build_day_wrap_msg():
    dt = now_ist()
    day = today_key(dt)
    d_num = day_number(dt)
    with LOCK:
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        logs = list(state.get("daily_logs", []))
        sessions = list(state.get("sessions_today", []))
        study_today = int(state.get("study_minutes_today", 0) or 0)
        study_total = int(state.get("total_study_minutes", 0) or 0)
        streak = state.get("streak", 0)
        tmrw = tomorrow_key(dt)
        tmrw_notes = [n for n in state.get("notes", []) if not n.get("done") and n.get("due_day") == tmrw]
        state["awaiting_wrap_log"] = True
        state["wrap_target_day"] = day
        save_state()

    study_tasks = [t for t in tasks if get_task_slot(t) in ("day", "night")]
    done_list = [t["label"] for t in tasks if done_map.get(t["id"])]
    skip_list = [t["label"] for t in tasks if not done_map.get(t["id"])]
    study_done = sum(1 for t in study_tasks if done_map.get(t["id"]))

    lines = [
        f"⏰ <b>11:55 PM — Day {d_num} KHATAM! (Night Report)</b>",
        f"📅 {esc(fmt_date_full(dt))}",
        f"⏱️ Aaj Total Padha: <b>{fmt_duration(study_today)}</b> | Grand Total: <b>{fmt_duration(study_total)}</b>",
    ]
    if is_sunday(dt):
        lines.append("Sunday Revision Day khatam! Kal fresh Mon–Sat week shuru.")
    else:
        lines.append(
            f"Tasks: <b>{len(done_list)}/{len(tasks)} Pura</b> | <b>{len(skip_list)} Bacha</b>\n"
            f"Subjects: <b>{study_done}/{len(study_tasks)} Done</b> | Streak: 🔥 {streak} din"
        )
        if done_list:
            lines.append("\n<b>✅ Aaj Pura Kiya:</b>\n" + "\n".join(f"• {esc(x)}" for x in done_list))
        if skip_list:
            lines.append("\n<b>⬜ Jo Bacha Raha (kal subah yaad dilaunga):</b>\n"
                         + "\n".join(f"• {esc(x)}" for x in skip_list))
    if sessions:
        lines.append("\n<b>⏱️ Study Sessions:</b>\n" + "\n".join(
            f"• {'✅' if s.get('done') else '⏳'} {esc(s.get('label', 'Study'))} ({fmt_duration(s.get('min', 0))})"
            for s in sessions[-10:]
        ))
    if logs:
        lines.append("\n<b>🧾 Aaj ke Study Logs:</b>\n" + "\n".join(f"• {esc(x)}" for x in logs[-10:]))
    if tmrw_notes:
        lines.append("\n<b>📌 Kal ke Saved Reminders:</b>\n" + "\n".join(f"• {esc(n['text'])}" for n in tmrw_notes[:6]))

    lines.append(
        "\n✍️ <b>Aur kuch kiya aaj?</b> 1 line me likh do, main log kar lunga.\n"
        "<i>(Kal/kisi tarikh ka yaad rakhna ho toh likho: \"kal yaad dilana ...\" ya \"5 Jan recharge yaad dilana\")</i>"
    )
    return "\n".join(lines)

def build_week_report(dt=None):
    """Sunday Weekly Report: Mon–Sat (6 days), or Day 1 start -> Sat on Week 1 (e.g. Tue-Sat = 5d)."""
    dt = dt or now_ist()
    today_d = dt.date() if isinstance(dt, datetime.datetime) else dt
    start_iso = ensure_day_counter_start(dt)
    try:
        start_d = datetime.date.fromisoformat(start_iso)
    except Exception:
        start_d = today_d

    if today_d.weekday() == 6:  # Sunday -> report for just-finished Mon..Sat
        week_end = today_d - datetime.timedelta(days=1)
        week_mon = today_d - datetime.timedelta(days=6)
    else:  # Mid-week check -> Mon..today
        week_mon = today_d - datetime.timedelta(days=today_d.weekday())
        week_end = today_d

    range_start = max(week_mon, start_d) if start_d <= week_end else week_mon
    range_days = (week_end - range_start).days + 1

    lines = [
        "📊 <b>WEEKLY FINAL REPORT</b>",
        f"📅 Range: <b>{range_start.strftime('%d %b (%a)')}</b> se <b>{week_end.strftime('%d %b (%a)')}</b> — <b>{range_days} din</b>",
        f"🗓️ Aaj: <b>Day {day_number(dt)}</b> ({today_d.strftime('%A, %d %b %Y')})",
        "─────────────────────",
    ]

    total_done = total_all = 0
    week_study_min = 0
    miss_counts = {}
    all_logs = []
    all_said = []
    all_sessions = []
    all_rem_done = []
    all_rem_created = []

    with LOCK:
        hist = dict(state.get("history", {}))
        tasks = list(state.get("tasks", DEFAULT_TASKS))
        done_map = dict(state.get("daily_done", {}))
        today_logs = list(state.get("daily_logs", []))
        today_said = list(state.get("said_today", []))
        today_sessions = list(state.get("sessions_today", []))
        today_mins = int(state.get("study_minutes_today", 0) or 0)
        grand_total_mins = int(state.get("total_study_minutes", 0) or 0)
        streak = state.get("streak", 0)
        topics_week = [
            tp for tp in state.get("topics", [])
            if range_start.isoformat() <= tp.get("studied_on", "") <= today_d.isoformat()
        ]
        pending_rems = [n for n in state.get("notes", []) if not n.get("done")]
        done_rems_week = [
            n for n in state.get("notes", [])
            if n.get("done") and range_start.isoformat() <= n.get("done_on", "") <= today_d.isoformat()
        ]

    cur = range_start
    while cur <= week_end:
        d = cur.isoformat()
        wd = cur.strftime("%a %d %b")
        dn = max(1, (cur - start_d).days + 1)
        if cur == today_d:
            dc = sum(1 for t in tasks if done_map.get(t["id"]))
            lines.append(f"• Day {dn} ({wd} aaj): <b>{fmt_duration(today_mins)}</b> | {dc}/{len(tasks)} done")
            total_done += dc
            total_all += len(tasks)
            week_study_min += today_mins
            all_logs.extend(today_logs)
            all_said.extend(today_said)
            all_sessions.extend(today_sessions)
        else:
            h = hist.get(d)
            if h:
                dm = int(h.get("study_minutes", 0) or 0)
                dc = len(h.get("done", []))
                tot = h.get("total", len(tasks))
                lines.append(f"• Day {dn} ({wd}): <b>{fmt_duration(dm)}</b> | {dc}/{tot} done")
                total_done += dc
                total_all += tot
                week_study_min += dm
                for m in h.get("missed", []):
                    miss_counts[m] = miss_counts.get(m, 0) + 1
                all_logs.extend(h.get("logs", []))
                all_said.extend(h.get("said", []))
                all_sessions.extend(h.get("sessions", []))
                all_rem_done.extend(h.get("reminders_done", []))
                all_rem_created.extend(h.get("reminders_created", []))
            else:
                lines.append(f"• Day {dn} ({wd}): koi record nahi")
        cur += datetime.timedelta(days=1)

    # On Sunday, include bonus Sunday study if any
    if today_d.weekday() == 6 and (today_mins > 0 or today_logs or today_sessions):
        lines.append(f"• Bonus Sun ({today_d.strftime('%d %b')}): <b>{fmt_duration(today_mins)}</b> (Revision Day)")
        week_study_min += today_mins
        all_logs.extend(today_logs)
        all_said.extend(today_said)
        all_sessions.extend(today_sessions)

    avg_min = week_study_min // max(1, range_days)
    pct = (total_done / total_all * 100) if total_all else 0

    lines.append("─────────────────────")
    lines.append(f"⏱️ <b>Is Hafte Total Padhai ({range_days} din): {fmt_duration(week_study_min)}</b> (avg {fmt_duration(avg_min)}/din)")
    lines.append(f"📈 <b>Grand Total (Always Running): {fmt_duration(grand_total_mins)}</b>")
    lines.append(f"📊 Task Completion: <b>{pct:.0f}%</b> ({total_done}/{total_all}) | Streak: 🔥 {streak} din")

    if topics_week:
        t_names = ", ".join(esc(tp["name"]) for tp in topics_week[:12])
        lines.append(f"\n📚 <b>Kya-kya Padha ({len(topics_week)} topics):</b>\n{t_names}")
    elif all_sessions:
        s_names = ", ".join(esc(s.get("label", "Study")) for s in all_sessions[:10])
        lines.append(f"\n📚 <b>Study Sessions:</b>\n{s_names}")

    if all_logs:
        lines.append("\n🧾 <b>Kya-kya Kiya (Logs):</b>\n" + "\n".join(f"• {esc(x)}" for x in all_logs[-10:]))
    if all_said:
        lines.append("\n💬 <b>Kya-kya Bola Tha (Notes):</b>\n" + "\n".join(f"• {esc(x)}" for x in all_said[-8:]))

    if done_rems_week or all_rem_done or pending_rems:
        lines.append("\n📌 <b>Reminders & Kaam:</b>")
        done_texts = []
        for n in done_rems_week:
            if n["text"] not in done_texts:
                done_texts.append(n["text"])
        for x in all_rem_done:
            if x not in done_texts:
                done_texts.append(x)
        if done_texts:
            lines.append("✅ Done: " + ", ".join(esc(x) for x in done_texts[:8]))
        if pending_rems:
            lines.append("⬜ Pending: " + ", ".join(f"{esc(n['text'])} ({n['due_day']})" for n in pending_rems[:6]))

    if miss_counts:
        worst = sorted(miss_counts.items(), key=lambda x: x[1], reverse=True)[:3]
        lines.append("\n⚠️ <b>Sabse zyada miss hua:</b> " + ", ".join(f"{esc(k)} ({v}x)" for k, v in worst))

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
    """Anti-repeat Hinglish + English nudge via persistent ShuffleBag (+ fresh Groq nudge 40% of the time)."""
    if GROQ_API_KEY and random.random() < 0.40:
        lang = random.choice(["simple Hinglish", "short crisp English", "playful Hinglish + English mix"])
        t_hint = f" Current pending task: {task_label}." if task_label else ""
        prompt = (
            f"Write ONE fresh, unpredictable, witty-but-calm 1-2 line check-in message in {lang} "
            "for a student who hasn't replied in a while. Vary the tone randomly (friendly, playful, "
            "calm, or lightly strict). Never repeat clichés verbatim, keep it short and natural. "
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
    return shuffle_pick("anti_ignore", ANTI_IGNORE_POOL)

def build_phone_check_msg():
    nxt = next_single_task()
    p_txt = f"\n\n<b>Abhi sirf ye ek kaam:</b> {esc(nxt['label'])}" if nxt else ""
    msg = build_dynamic_nudge(nxt["label"] if nxt else None) + "\n" + countdown_line() + p_txt
    kb = make_kb([
        [("📚 Padh raha hoon", "phone:ok"), ("📱 Sorry, rakh raha", "phone:caught")],
        [("☕ Break 2h", "brk:120"), ("📋 List", "show:list")],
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
    d_now = now_ist()
    pending = [t["label"] for t in pending_tasks()]
    revs = [r["topic"]["name"] for r in due_revisions()[:5]]
    sp = get_special_days(d_now)
    _, _, left_lbl = time_left_today(d_now)
    study_today = fmt_duration(state.get("study_minutes_today", 0))
    return (
        "You are Hermes, the user's personal daily discipline, UPPSC & coding study coach on Telegram. "
        "Keep ALL talk practical, work/study/life-management focused, and concise in simple Hinglish. "
        "Remind the user gently-but-firmly about protecting mental RAM ('RAM mat jalao'): no reels/shorts, "
        "no pointless arguments (faltu behas), drink water, exercise, and finish tasks first. "
        "Help with UPPSC topics, Maths/Reasoning, PYQs, coding doubts, and planning. "
        "Never talk about stock market trading or paper trading. "
        "Do NOT invent live weather/news; tell user to use /weather or /news. "
        f"Day {day_number(d_now)} | {d_now.strftime('%A, %d %b %Y, %H:%M')} ({state.get('tz_name', 'Asia/Kolkata')}) | "
        f"Midnight countdown: {left_lbl} left | Studied today: {study_today} | "
        f"Special day: {', '.join(sp) if sp else 'None'} | "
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
def start_session(kind, label, duration_min, add_topic_on_done=False, prior_min=0):
    now_ts = time.time()
    with LOCK:
        state["active_session"] = {
            "kind": kind,
            "label": label[:100],
            "start_ts": now_ts,
            "end_ts": now_ts + duration_min * 60,
            "min": int(duration_min),
            "prior_min": int(prior_min),
            "add_topic": bool(add_topic_on_done),
        }
        save_state()

def start_break_mode(duration_min):
    duration_min = max(15, min(720, int(duration_min)))
    now_dt = now_ist()
    end_dt = now_dt + datetime.timedelta(minutes=duration_min)
    start_session("break", f"Break ({fmt_duration(duration_min)})", duration_min, add_topic_on_done=False)
    with LOCK:
        state["daily_logs"].append(f"Break: {fmt_duration(duration_min)} ({now_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')})")
        save_state()
    return now_dt, end_dt

def start_power_nap(duration_min=30):
    duration_min = max(5, min(180, int(duration_min)))
    now_dt = now_ist()
    end_dt = now_dt + datetime.timedelta(minutes=duration_min)
    start_session("nap", f"Power Nap ({fmt_duration(duration_min)})", duration_min, add_topic_on_done=False)
    with LOCK:
        state["daily_logs"].append(f"Power Nap: {fmt_duration(duration_min)} ({now_dt.strftime('%H:%M')}–{end_dt.strftime('%H:%M')})")
        save_state()
    return now_dt, end_dt

def is_power_nap_intent(t):
    if re.search(r"\b(power\s*nap|nap|jhapki)\b", t):
        return True
    if re.search(r"\b(neend\s+aa\s+rahi|thoda\s+so\s+raha|so\s+raha\s+h[ou]+n|sone\s+ja\s+raha|sone\s+jaa\s+raha)\b", t):
        # Avoid hijacking the 1-2 AM Sleep Gate
        if now_ist().hour not in (1, 2):
            return True
    return False

def extend_active_or_morning(extra_min=EXTEND_STEP_MIN):
    """Extends running study session, recently expired study session, or 45-min morning gate."""
    extra_min = max(5, min(180, int(extra_min)))
    now_ts = time.time()
    with LOCK:
        sess = state.get("active_session")
        if sess and sess.get("kind") == "study" and now_ts < sess.get("end_ts", 0):
            sess["end_ts"] = float(sess["end_ts"]) + extra_min * 60
            sess["min"] = int(sess.get("min", 0)) + extra_min
            total_m = int(sess.get("prior_min", 0)) + sess["min"]
            lbl = sess.get("label", "Study")
            save_state()
            return f"⏳ Theek hai! <b>{esc(lbl)}</b> mein <b>+{extra_min} min</b> badha diya (Total session: <b>{fmt_duration(total_m)}</b>)."
        last_s = state.get("last_ended_session")
        if last_s:
            lbl = last_s.get("label", "Study Session")
            prior = int(last_s.get("total_min", last_s.get("min", 0)) or 0)
            add_flag = bool(last_s.get("add_topic"))
            state["last_ended_session"] = None
            save_state()
            start_session("study", lbl, extra_min, add_topic_on_done=add_flag, prior_min=prior)
            return f"⏳ Theek hai! <b>{esc(lbl)}</b> ke liye <b>+{extra_min} min</b> aur (Total: <b>{fmt_duration(prior + extra_min)}</b>) — shaant rahunga!"
        if state.get("awake_today") and not state.get("morning_ready"):
            base_ts = max(now_ts, float(state.get("morning_wait_until", 0) or 0))
            state["morning_wait_until"] = base_ts + extra_min * 60
            state["morning_wait_total_min"] = int(state.get("morning_wait_total_min", MORNING_WAIT_MIN) or MORNING_WAIT_MIN) + extra_min
            state["morning_wait_notified"] = False
            save_state()
            rem = max(1, int((state["morning_wait_until"] - now_ts) // 60) + 1)
            return f"⏳ Koi jaldi nahi! Morning wait <b>+{extra_min} min</b> badha diya (ab <b>{rem} min</b> wait — total {state['morning_wait_total_min']}m). Tick karne tak koi task nahi dunga."
    return None

def extract_duration_min(text, default_min=DEFAULT_SESSION_MIN):
    t = text.lower()
    m = re.search(r"(\d+(?:\.\d+)?)\s*(?:ghante|ghanta|hour|hours|hr|hrs)\b", t)
    if m:
        return max(5, min(720, int(round(float(m.group(1)) * 60))))
    m = re.search(r"(\d+)\s*(?:min|mins|minute|minutes|m)\b", t)
    if m:
        return max(5, min(720, int(m.group(1))))
    return default_min

def extract_break_minutes(text):
    t = text.lower().strip()
    m = re.search(r"(\d+)\s*(?:ghante|ghanta|hour|hours|hr|hrs|h)\b", t)
    if m:
        return max(15, min(720, int(m.group(1)) * 60))
    m = re.search(r"(\d+)\s*(?:min|mins|minute|minutes|m)\b", t)
    if m:
        return max(15, min(720, int(m.group(1))))
    m = re.search(r"\b(?:break|brek)\s+(\d+)\b", t)
    if m:
        n = int(m.group(1))
        return max(15, min(720, n * 60 if n <= 12 else n))
    return None

def extract_time_hhmm(text):
    """Extracts optional time like '5 baje', '5:30 pm', '17:00', 'subah 8 baje'."""
    t = text.lower()
    m = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*(am|pm)\b", t)
    if m:
        h = int(m.group(1))
        mi = int(m.group(2) or 0)
        ap = m.group(3)
        if 1 <= h <= 12 and 0 <= mi <= 59:
            if ap == "pm" and h != 12:
                h += 12
            elif ap == "am" and h == 12:
                h = 0
            return f"{h:02d}:{mi:02d}"
    m2 = re.search(r"\b(\d{1,2})(?::(\d{2}))?\s*baje\b", t)
    if m2:
        h = int(m2.group(1))
        mi = int(m2.group(2) or 0)
        if 1 <= h <= 23 and 0 <= mi <= 59:
            if "subah" in t or "morning" in t:
                if h == 12:
                    h = 0
            elif "shaam" in t or "sham" in t or "raat" in t or "dopahar" in t or "evening" in t or "night" in t:
                if 1 <= h <= 11:
                    h += 12
            elif 1 <= h <= 7:
                # '5 baje market jaa ke book lana' usually means 5 PM
                h += 12
            return f"{h:02d}:{mi:02d}"
    return None

def add_reminder_item(text, due_day, due_time=None):
    item = {
        "id": uuid.uuid4().hex[:6],
        "text": text.strip()[:250],
        "due_day": due_day,
        "due_time": due_time or "",
        "time_pinged": False,
        "created_on": today_key(),
        "done": False,
        "done_on": "",
    }
    with LOCK:
        state["notes"].append(item)
        save_state()
    return item

def parse_reminder_intent(text, dt=None):
    """Returns (due_day_iso, due_time_hhmm_or_None, clean_text) or None."""
    dt = dt or now_ist()
    today_d = dt.date()
    raw = text.strip()
    low = raw.lower()
    has_explicit_rem = bool(re.search(r"\b(yaad\s+dila(?:na|dena|do|o)?|yaad\s+dila\s+dena|yaad\s+dila\s+do|yaad\s+dilna|yaad\s+rakh(?:na)?|remind(?:\s+me)?|reminder|mat\s+bhul(?:na)?)\b", low))
    has_bata_rem = bool(re.search(r"\b(bata\s+dena|bata\s+do|bata\s+dijiye|batana)\b", low))
    is_info_query = bool(re.search(r"\b(weather|mausam|news|khabar|samachar|report|status|timer|time|list|uptime|kitna|kitne|kya|kaise|kyu|kab|kahan|kaun)\b", low))
    has_date_or_slot = bool(re.search(
        r"\b(kal|parso|parson|tomorrow|aaj|today|raat|night|shaam|sham|evening|dopahar|subah|morning|tarikh|tareekh|tareek|tarekh|baje|am|pm)\b"
        r"|\b\d{1,2}[/-]\d{1,2}\b|\b20\d{2}-\d{2}-\d{2}\b"
        r"|\b(" + "|".join(WEEKDAY_ALIASES.keys()) + r")\b"
        r"|\b(" + "|".join(MONTH_ALIASES.keys()) + r")\b",
        low,
    ))
    has_rem_word = has_explicit_rem or (has_bata_rem and not is_info_query and has_date_or_slot)

    due_d = None
    matched_span = None

    # 1. Explicit ISO YYYY-MM-DD
    m = re.search(r"\b(20\d{2})-(\d{2})-(\d{2})\b", low)
    if m and has_rem_word:
        try:
            due_d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            matched_span = m.group(0)
        except Exception:
            pass

    # 2. DD/MM or DD-MM or DD/MM/YYYY
    if not due_d and has_rem_word:
        m = re.search(r"\b(\d{1,2})[/-](\d{1,2})(?:[/-](\d{2,4}))?\b", low)
        if m:
            dd, mm = int(m.group(1)), int(m.group(2))
            yy = int(m.group(3)) if m.group(3) else today_d.year
            if yy < 100:
                yy += 2000
            try:
                cand = datetime.date(yy, mm, dd)
                if not m.group(3) and cand < today_d:
                    cand = datetime.date(yy + 1, mm, dd)
                due_d = cand
                matched_span = m.group(0)
            except Exception:
                pass

    # 3. DD Month / Month DD (e.g. '5 Jan', '15 January', 'Jan 5')
    if not due_d and has_rem_word:
        mon_pat = "|".join(sorted(MONTH_ALIASES.keys(), key=len, reverse=True))
        m = re.search(rf"\b(\d{{1,2}})\s*({mon_pat})(?:\s+(20\d{{2}}))?\b", low)
        if m:
            dd = int(m.group(1))
            mm = MONTH_ALIASES[m.group(2)]
            yy = int(m.group(3)) if m.group(3) else today_d.year
            try:
                cand = datetime.date(yy, mm, dd)
                if not m.group(3) and cand < today_d:
                    cand = datetime.date(yy + 1, mm, dd)
                due_d = cand
                matched_span = m.group(0)
            except Exception:
                pass
        else:
            m2 = re.search(rf"\b({mon_pat})\s*(\d{{1,2}})(?:\s*,?\s*(20\d{{2}}))?\b", low)
            if m2:
                mm = MONTH_ALIASES[m2.group(1)]
                dd = int(m2.group(2))
                yy = int(m2.group(3)) if m2.group(3) else today_d.year
                try:
                    cand = datetime.date(yy, mm, dd)
                    if not m2.group(3) and cand < today_d:
                        cand = datetime.date(yy + 1, mm, dd)
                    due_d = cand
                    matched_span = m2.group(0)
                except Exception:
                    pass

    # 4. '5 tarikh' / '15 tareekh'
    if not due_d and has_rem_word:
        m = re.search(r"\b(\d{1,2})\s*(?:tarikh|tareekh|tareek|tarekh)\b", low)
        if m:
            dd = int(m.group(1))
            if 1 <= dd <= 31:
                for add_m in (0, 1, 2):
                    yy = today_d.year + (today_d.month - 1 + add_m) // 12
                    mm = (today_d.month - 1 + add_m) % 12 + 1
                    try:
                        cand = datetime.date(yy, mm, dd)
                        if cand >= today_d:
                            due_d = cand
                            matched_span = m.group(0)
                            break
                    except Exception:
                        continue

    # 5. 'parso' / 'parson'
    if not due_d and has_rem_word and re.search(r"\b(parso|parson)\b", low):
        due_d = today_d + datetime.timedelta(days=2)
        matched_span = "parso"

    # 6. 'kal' / 'tomorrow' / 'agle din'
    if not due_d and (has_rem_word or re.match(r"^(?:kal|agle din|next day|tomorrow)\b", low)):
        if re.search(r"\b(kal|agle din|next day|tomorrow)\b", low) and has_rem_word:
            due_d = today_d + datetime.timedelta(days=1)
            matched_span = "kal"

    # 7. Weekday (Monday/Somwar ... Sunday/Raviwar)
    if not due_d and has_rem_word:
        wd_pat = "|".join(sorted(WEEKDAY_ALIASES.keys(), key=len, reverse=True))
        m = re.search(rf"\b(?:next\s+|agle\s+)?({wd_pat})\b", low)
        if m:
            target_wd = WEEKDAY_ALIASES[m.group(1)]
            diff = (target_wd - today_d.weekday()) % 7
            if diff == 0:
                diff = 7
            due_d = today_d + datetime.timedelta(days=diff)
            matched_span = m.group(0)

    # 8. Reminder phrase with NO explicit date -> today (or tomorrow if after 10 PM)
    if not due_d and has_rem_word:
        due_d = today_d if dt.hour < 22 else (today_d + datetime.timedelta(days=1))

    if not due_d:
        return None

    due_time = extract_time_hhmm(raw)
    if not due_time:
        if re.search(r"\b(raat|night)\b", low):
            due_time = "21:00"
        elif re.search(r"\b(shaam|sham|evening)\b", low):
            due_time = "18:00"
        elif re.search(r"\b(dopahar|afternoon)\b", low):
            due_time = "14:00"
    clean = raw
    if matched_span:
        clean = re.sub(re.escape(matched_span), " ", clean, flags=re.IGNORECASE)
    clean = re.sub(
        r"\b(?:mujhe|ko|mai|mein|me|subah|shaam|sham|raat|dopahar|morning|evening|afternoon|night|"
        r"yaad\s+dila\s+dena|yaad\s+dila\s+do|yaad\s+dila(?:na|dena|do|o)?|yaad\s+dilna|yaad\s+rakh(?:na)?|"
        r"bata\s+dena|bata\s+do|bata\s+dijiye|batana|remind(?:\s+me)?|reminder|mat\s+bhul(?:na)?|"
        r"dena|ka|ki|ke|hai|please|plz)\b",
        " ",
        clean,
        flags=re.IGNORECASE,
    )
    clean = re.sub(r"\b\d{1,2}(?::\d{2})?\s*(?:am|pm|baje)\b", " ", clean, flags=re.IGNORECASE)
    clean = re.sub(r"\s+", " ", clean).strip(" ,.-:!?")
    if len(clean) < 2:
        clean = raw
    return due_d.isoformat(), due_time, clean[:220]

def parse_note_text(text):
    res = parse_reminder_intent(text)
    return res[2] if res else None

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

def parse_worry_text(text):
    m = re.match(r"^(?:worry|tension|overthink|chinta|thought)\s*[:\-]\s*(.+)$", text.strip(), flags=re.IGNORECASE)
    return m.group(1).strip() if m else None

def is_mute_intent(t):
    mute_words = ("mat bol", "chup", "shaant", "shant", "disturb mat", "msg mat", "message mat", "ping mat", "mute")
    return any(w in t for w in mute_words)

def is_movie_intent(t):
    ent_words = ["movie", "film", "cinema", "web series", "webseries", "series", "netflix",
                 "youtube", "game", "gaming", "bgmi", "cricket match", "match dekh"]
    go_words = ["dekh", "khel", "lagane", "chala", "watch", "start", "jaa", "ja raha", "ja rha", "baith"]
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

    if awaiting_wrap and not parse_reminder_intent(text) and not t.startswith("/") and not re.match(r"^(?:list|report|reset|rest|timer|break|resume|nap|power\s*nap|movie)\b", t):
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

    # 0. Reset Task vs Reset Day 1
    if re.match(r"^(?:reset|rest)\s+tasks?$", t):
        with LOCK:
            state["daily_done"] = {}
            state["skipped_today"] = []
            save_state()
        send(
            cid,
            "🔄 <b>Aaj ke pending tasks reset kar diye!</b>\n"
            f"Study hours bilkul safe hain (<b>{fmt_duration(state.get('study_minutes_today', 0))}</b> aaj, <b>{fmt_duration(state.get('total_study_minutes', 0))}</b> grand total).",
            html=True,
            reply_markup=main_reply_kb(),
        )
        return True

    if re.match(r"^(?:rest|reset|reset\s+day|day\s*1|aaj\s+se\s+day\s*1)$", t):
        kb = make_kb([
            [("✅ Haan, aaj se Day 1 karo", "day:reset_yes"), ("❌ Cancel", "day:cancel")],
        ])
        send(
            cid,
            f"🔄 <b>Aaj ({esc(fmt_date_full(now_ist()))}) se Day 1 set karna hai?</b>\n"
            f"<i>Abhi Day {day_number()} chal raha hai. History aur Grand Total ({fmt_duration(state.get('total_study_minutes', 0))}) safe rahenge.</i>",
            html=True,
            reply_markup=kb,
        )
        return True

    # 0b. Instant 'list' / 'report' / 'sunday report' / 'timer'
    if re.match(r"^(?:list|📋\s*list|report|aaj\s+ki\s+report|aaj\s+report|day\s+report|daily\s+report|kitna\s+padha|kitne\s+hours)$", t):
        msg, kb = build_today_report()
        send(cid, msg, html=True, reply_markup=kb)
        return True

    if re.match(r"^(?:sunday\s+report|week\s+report|weekly\s+report|hafte\s+ki\s+report|total\s+hours)$", t):
        send(cid, build_week_report(), html=True, reply_markup=make_kb([[("🔄 Reset Day 1", "day:reset"), ("📋 List", "show:list")]]))
        return True

    if re.search(r"\b(kitna\s+time\s+bacha|kitne\s+hours?\s+bache|12\s+bajne|raat\s+12|time\s+left)\b", t) or t == "timer":
        d_now = now_ist()
        pend = len(pending_tasks())
        send(
            cid,
            f"🗓️ <b>Day {day_number(d_now)}</b> — {esc(fmt_date_full(d_now))}\n"
            f"{countdown_line(d_now)}\n"
            f"⏱️ Aaj Padha: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>\n"
            f"⬜ Pending Tasks: <b>{pend}</b>",
            html=True,
            reply_markup=main_reply_kb(),
        )
        return True

    # 0c. Resume from break / power nap / mute early
    if re.match(r"^(?:resume|break\s+khatam|break\s+off|wapas\s+aa\s+gaya|nap\s+khatam)$", t):
        with LOCK:
            sess = state.get("active_session")
            if sess and sess.get("kind") in ("break", "mute", "nap"):
                was_kind = sess.get("kind")
                state["active_session"] = None
                save_state()
                was_break = True
            else:
                was_kind = ""
                was_break = False
        if was_break:
            lbl = "Power Nap" if was_kind == "nap" else "Break"
            send(cid, f"▶️ <b>{lbl} khatam!</b> Reminders wapas active hain.", html=True, reply_markup=main_reply_kb())
            return True

    # 0c2. Power Nap ("power nap", "20 min nap", "30 min so raha", "neend aa rahi hai")
    if is_power_nap_intent(t):
        has_num = bool(re.search(r"\d+\s*(?:min|mins|minute|minutes|m|ghante|ghanta|hour|hours|hr|hrs)\b", t))
        if has_num:
            dur = max(5, min(180, extract_duration_min(text, 30)))
            _, end_dt = start_power_nap(dur)
            send(
                cid,
                f"😴 <b>Power Nap ON — {fmt_duration(dur)}</b>\n"
                f"<b>{end_dt.strftime('%H:%M')}</b> tak bilkul <b>NO messages</b> — uske baad pyaar se jaga dunga!",
                html=True,
            )
            return True
        kb = make_kb([
            [("😴 20 min Nap", "nap:20"), ("😴 30 min Nap", "nap:30")],
            [("😴 45 min Nap", "nap:45"), ("😴 1 hr Nap", "nap:60")],
        ])
        send(cid, "😴 <b>Kitne min ka Power Nap?</b>\nBeech mein bilkul koi message nahi aayega.", html=True, reply_markup=kb)
        return True

    # 0d. Break mode ("break", "break 2", "break 3 hours", "padhne ka maan nahi")
    if re.search(r"\b(break|brek|padhne\s+ka\s+ma+n\s+nahi|ma+n\s+nahi\s+hai|no\s+study)\b", t):
        dur = extract_break_minutes(text)
        if dur:
            _, end_dt = start_break_mode(dur)
            send(
                cid,
                f"☕ <b>Break Mode ON — {fmt_duration(dur)}</b>\n"
                f"Abhi se <b>{end_dt.strftime('%H:%M')}</b> tak bilkul <b>NO messages</b>.\n"
                "<i>Pehle wapas aao toh likho <code>resume</code>.</i>",
                html=True,
            )
            return True
        kb = make_kb([
            [("☕ 1 hr Break", "brk:60"), ("☕ 2 hr Break", "brk:120"), ("☕ 3 hr Break", "brk:180")],
            [("🔄 Reset Day 1", "day:reset")],
        ])
        send(cid, "☕ <b>Kitne hours ka break chahiye?</b>\nBreak ke beech bilkul koi message nahi aayega.", html=True, reply_markup=kb)
        return True

    # 0e. Extend running study session or 45m morning gate ("20 min or lagega", "+20 min", "time badhao")
    if re.search(r"(?:\+\s*\d+\s*(?:min|m)|or\s+lagega|aur\s+lagega|time\s+badha|\d+\s*min\s*(?:aur|or))", t):
        dur = extract_duration_min(text, EXTEND_STEP_MIN)
        ext_msg = extend_active_or_morning(dur)
        if ext_msg:
            send(cid, ext_msg, html=True)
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

    # 2. Smart Reminder (today, kal, parso, specific date '5 Jan'/'5 tarikh', weekday 'friday'/'somwar', optional time '5 baje')
    rem = parse_reminder_intent(text)
    if rem:
        due_day, due_time, rem_txt = rem
        add_reminder_item(rem_txt, due_day, due_time)
        t_part = f" at <b>{esc(due_time)}</b>" if due_time else ""
        when_lbl = "Aaj" if due_day == today_key() else ("Kal" if due_day == tomorrow_key() else due_day)
        send(
            cid,
            f"📌 Reminder save kar liya!\n• <b>{esc(rem_txt)}</b>\n🗓️ <b>{when_lbl} ({due_day})</b>{t_part} ko yaad dilaunga.",
            html=True,
        )
        return True

    # 2b. Log completed study time ("polity 1 hour", "code 1.5 hours", "2 ghante polity padha", "45 min reasoning kiya")
    has_dur = bool(re.search(r"\b(\d+(?:\.\d+)?\s*(?:ghante|ghanta|hour|hours|hr|hrs|min|mins|minute|minutes))\b", t))
    has_past = bool(re.search(r"\b(padha|padh\s+liya|kiya|complete|done|khatam|nipata|solved)\b", t))
    matched_subj_tid = match_task_id_from_label(t)
    is_future_or_other = bool(re.search(r"\b(ja\s+raha|jaa\s+raha|start|shuru|baith|lagega|yaad|kal|parso|nap|break|movie)\b", t))
    if has_dur and not is_future_or_other and (has_past or matched_subj_tid):
        mins = extract_duration_min(text, 0)
        if 5 <= mins <= 720:
            if matched_subj_tid and is_study_task_id(matched_subj_tid):
                with LOCK:
                    t_label = next((tk["label"] for tk in state["tasks"] if tk["id"] == matched_subj_tid), text[:60])
                    prev_m = int(state.get("task_minutes_today", {}).get(matched_subj_tid, 0) or 0)
                    state["daily_done"][matched_subj_tid] = True
                    state["daily_logs"].append(f"{t_label}: {fmt_duration(mins)} ({text[:80]})")
                    save_state()
                delta = record_study_minutes(t_label, mins, done=True, task_id=matched_subj_tid, replace_task_time=True)
                adj_note = f" (pehle {fmt_duration(prev_m)} tha → ab {fmt_duration(mins)})" if prev_m > 0 else f" (+{fmt_duration(delta)})"
                send(
                    cid,
                    f"✅ <b>{esc(t_label)}</b> — <b>{fmt_duration(mins)}</b> set{adj_note}!\n"
                    f"⏱️ Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
                    html=True,
                )
            else:
                record_study_minutes(text[:80], mins, done=True)
                with LOCK:
                    state["daily_logs"].append(text[:200])
                    save_state()
                send(
                    cid,
                    f"⏱️ Save! <b>+{fmt_duration(mins)}</b> add ho gaya.\n"
                    f"Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
                    html=True,
                )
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
                state["morning_wait_until"] = time.time() + MORNING_WAIT_MIN * 60
                state["morning_wait_total_min"] = MORNING_WAIT_MIN
                state["morning_wait_notified"] = False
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

    # Save ordinary user message as a daily note for Sunday's 'kya kya bola tha' report
    record_user_note(text)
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
        total_min = int(s.get("prior_min", 0)) + int(s.get("min", DEFAULT_SESSION_MIN))
        with LOCK:
            state["last_ended_session"] = {
                "label": label[:100],
                "add_topic": bool(s.get("add_topic")),
                "total_min": total_min,
                "min": int(s.get("min", DEFAULT_SESSION_MIN)),
                "start_ts": s.get("start_ts"),
            }
            save_state()
        kb = make_kb([
            [("✅ Ho gaya", "sres:done")],
            [("⏳ +20 min aur", "sres:more20"), ("⏳ +15 min aur", "sres:more15")],
            [("❌ Nahi hua", "sres:fail")],
        ])
        notify(
            f"⏰ <b>{s.get('min', 45)} min ho gaye!</b> (Total: <b>{fmt_duration(total_min)}</b>)\n"
            f"<b>{esc(label)}</b> — hua ya nahi?\n"
            f"{countdown_line()}\n\n"
            "🧘 <i>5 min utho, aankhein door dekho (20-20-20), seedhe baitho, paani piyo.</i>",
            reply_markup=kb,
        )
    elif kind == "movie":
        pending = pending_tasks()
        pt = ("Pehla pending task: <b>" + esc(pending[0]["label"]) + "</b>") if pending else "Relax done!"
        kb = make_kb([[("⏱️ 45 min Focus Start", "sess:start45"), ("📋 List", "show:list")]])
        notify(f"🎬 <b>2 ghante ho gaye!</b> Entertainment khatam — wapas track par aao.\n{pt}\n\n{shuffle_pick('ram', RAM_LINES)}", reply_markup=kb)
    elif kind == "worry":
        notify("🧠 <b>15 min Worry Time khatam!</b>\nJo sochna tha soch liya — ab dimag reset karo aur wapas fresh mind se kaam par!\n" + shuffle_pick("ram", RAM_LINES))
    elif kind == "break":
        notify("☕ <b>Break khatam!</b> Koi jaldi nahi — jab ready ho toh batao ya 📋 List dekho.\n" + countdown_line(),
               reply_markup=make_kb([[("⏱️ 45 min Focus Start", "sess:start45"), ("📋 List", "show:list")]]))
    elif kind == "nap":
        notify(
            f"⏰ <b>Power Nap ({s.get('min', 30)} min) khatam!</b>\n"
            "Uttho, 1 glass paani piyo, aankhon par paani maaro — fresh mind se wapas!\n"
            + countdown_line(),
            reply_markup=make_kb([
                [("✅ Uth gaya! 45m Focus", "sess:start45"), ("😴 +15 min aur", "nap:15")],
                [("📋 List", "show:list")],
            ]),
        )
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

            # Active user session / movie / worry / break / mute
            in_session = session_active(now_ts)
            with LOCK:
                cur_sess = state.get("active_session") or {}
                silent_break = bool(in_session and cur_sess.get("kind") in ("break", "mute", "nap"))

            # Strict NO-MESSAGE mode during 2h/3h Break or Mute!
            if silent_break:
                time.sleep(25)
                continue

            # ---- 9:00 AM+ Wake Gate (repeats every 25 min until user says "uth gaya"!) ----
            with LOCK:
                awake = state.get("awake_today", False)
                last_wp = state.get("last_wake_ping", 0)
                m_ready = state.get("morning_ready", False)
                m_wait_until = float(state.get("morning_wait_until", 0) or 0)
                m_wait_notified = bool(state.get("morning_wait_notified", False))
                m_wait_total = int(state.get("morning_wait_total_min", MORNING_WAIT_MIN) or MORNING_WAIT_MIN)

            if not awake:
                if now.hour >= WAKE_HOUR and now.hour < 23:
                    if now_ts - last_wp >= 25 * 60:
                        with LOCK:
                            state["last_wake_ping"] = now_ts
                            save_state()
                        w_msg, w_kb = build_wake_ping_msg()
                        notify(w_msg, reply_markup=w_kb)
                # While user hasn't woken up, keep everything else silent
                time.sleep(25)
                continue

            # ---- Timed Reminders due today at a specific HH:MM ----
            today_s = today_key(now)
            now_hm = now.strftime("%H:%M")
            with LOCK:
                due_timed = [
                    n for n in state.get("notes", [])
                    if not n.get("done") and n.get("due_day") == today_s and n.get("due_time") and not n.get("time_pinged") and n.get("due_time") <= now_hm
                ]
                for n in due_timed:
                    n["time_pinged"] = True
                if due_timed:
                    save_state()
            for n in due_timed:
                notify(
                    f"⏰ <b>REMINDER ({esc(n['due_time'])}):</b>\n• {esc(n['text'])}",
                    reply_markup=make_kb([[(f"✅ Done: {n['text'][:24]}", f"note:{n['id']}")]]),
                )

            # ---- 45-Min Morning Gate (Paani & Exercise tick hone tak study task nahi!) ----
            if not m_ready and not in_session:
                if m_wait_until and now_ts >= m_wait_until and not m_wait_notified:
                    with LOCK:
                        state["morning_wait_notified"] = True
                        save_state()
                    kb = make_kb([
                        [("✅ Ho gaya → Reasoning Start", "am:ready")],
                        [("⏳ +20 min aur", "am:plus20"), ("⏱️ +10 min aur", "am:plus10")],
                    ])
                    notify(
                        f"⏰ <b>{m_wait_total} min ho gaye!</b>\n"
                        "Paani & Exercise ho gaya kya? Jab tak tick nahi karoge, Reasoning / koi task start nahi karunga.\n"
                        + countdown_line(now),
                        reply_markup=kb,
                    )

            # ---- Random Subah & Shaam News (fixed time nahi!) ----
            with LOCK:
                ensure_news_schedule(today_key(now))
                ns = dict(state["news_schedule"])
            run_job_once("news_am", ns["morning"], lambda: send_news(label="☀️ SUBAH KI NEWS (Random Digest)", summary_only=True), window_min=15)
            run_job_once("news_pm", ns["evening"], lambda: send_news(label="🌆 SHAAM KI NEWS (Random Digest)", summary_only=True), window_min=15)

            # ---- Calm Midnight Countdown Milestones (10h left @ 2 PM, 2h left @ 10 PM) ----
            if m_ready and not in_session:
                for jname, hhmm, hrs_left in COUNTDOWN_MILESTONES:
                    def _cd_job(h=hrs_left):
                        pend = len(pending_tasks())
                        if h == 10:
                            msg = (
                                f"⏳ <b>Aaj ke {h} hours bache hain (raat 12 AM tak)</b>\n"
                                f"Abhi <b>{pend}</b> kaam bache hain — aaram se ek-ek karke karo.\n"
                                f"Aaj Padha: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b>"
                            )
                        else:
                            msg = (
                                f"⏳ <b>Aaj ke bas {h} hours bache hain!</b>\n"
                                f"Jo bacha kaam hai ({pend}) jitna ho sake aaram se karo — koi stress nahi.\n"
                                f"Aaj Padha: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b>"
                            )
                        notify(msg, reply_markup=make_kb([[("📋 List / Report", "show:list")]]))
                    run_job_once(jname, hhmm, _cd_job, window_min=20)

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
                    "sirf abhi 15 min soch lo ya mujhe likh do. Baaki poora din dimag sirf kaam par!\n"
                    + countdown_line(now)
                    + w_txt,
                    reply_markup=kb,
                )

            run_job_once("reset_6pm", "18:00", reset_6pm_job, window_min=20)

            # ---- 7:00 PM Catch-Up (6–9 PM slot for any missed day task, incl. UPPSC Chapterwise!) ----
            def catchup_7pm_job():
                if is_sunday(now) or in_session or not m_ready:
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
                    + shuffle_pick("ram", RAM_LINES),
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
                    notify(shuffle_pick("water", WATER_SNACK_LINES))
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
        f"🟢 <b>HERMES ONLINE HAI ✅ — Day {day_number()}</b>",
        "─────────────────────",
        f"📅 {esc(fmt_date_full(now_ist()))}",
        f"⏱️ Uptime: {up} (~{hrs:.1f} ghante)",
        f"🕒 Abhi ({esc(state.get('tz_name', 'Asia/Kolkata'))}): {now_ist().strftime('%d-%b %H:%M:%S')}",
        countdown_line(),
        f"🔔 Auto Reminders: {'🟢 Active' if ALERTS_ACTIVE else '🔴 Paused'}",
        f"📋 Aaj: <b>{done_cnt}/{len(tasks)} Done</b> | Streak: 🔥 {streak} din",
        f"⏱️ Study Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
        f"⏱️ Active Session: {esc(sess_txt)}",
        f"🔁 Revision Due: {revs_cnt} | 📌 Pending Reminders: {notes_cnt}",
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
            # Toggle task (t: refreshes /today, lt: refreshes /list — both auto-count 45m/study task!)
            if data.startswith("t:") or data.startswith("lt:"):
                is_list_view = data.startswith("lt:")
                tid = data[3:] if is_list_view else data[2:]
                time_note = ""
                with LOCK:
                    cur = bool(state["daily_done"].get(tid))
                    new_val = not cur
                    state["daily_done"][tid] = new_val
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                    if new_val:
                        state["daily_logs"].append(f"Done: {t_label}")
                    save_state()
                if is_study_task_id(tid):
                    if new_val:
                        added = record_study_minutes(t_label, DEFAULT_SESSION_MIN, done=True, task_id=tid, replace_task_time=False)
                        if added > 0:
                            time_note = f" (+{fmt_duration(added)})"
                    else:
                        removed = remove_task_study_minutes(tid)
                        if removed > 0:
                            time_note = f" (-{fmt_duration(removed)})"
                bot.answer_callback_query(call.id, f"{'✅ Done!' if new_val else '⬜ Unchecked'}: {t_label}{time_note}")
                msg, kb = build_today_report() if is_list_view else build_checklist_msg()
                try:
                    bot.edit_message_text(msg, cid, call.message.message_id, parse_mode="HTML", reply_markup=kb)
                except Exception:
                    pass

            # Wake-up button (even if waking up late!) -> starts 45m morning gate
            elif data == "am:awake":
                with LOCK:
                    state["awake_today"] = True
                    state["morning_shown_ts"] = time.time()
                    state["morning_wait_until"] = time.time() + MORNING_WAIT_MIN * 60
                    state["morning_wait_total_min"] = MORNING_WAIT_MIN
                    state["morning_wait_notified"] = False
                    save_state()
                bot.answer_callback_query(call.id, f"🙌 Uth gaye! Day {day_number()} | 45m gate shuru")
                edit_markup(call, None)
                msg, kb = build_morning_msg()
                send(cid, msg, html=True, reply_markup=kb)

            elif data in ("am:plus20", "am:plus10"):
                extra = 20 if data == "am:plus20" else 10
                with LOCK:
                    base_ts = max(time.time(), float(state.get("morning_wait_until", 0) or 0))
                    state["morning_wait_until"] = base_ts + extra * 60
                    state["morning_wait_total_min"] = int(state.get("morning_wait_total_min", MORNING_WAIT_MIN) or MORNING_WAIT_MIN) + extra
                    state["morning_wait_notified"] = False
                    tot_w = state["morning_wait_total_min"]
                    save_state()
                bot.answer_callback_query(call.id, f"⏳ +{extra} min badha diya!")
                edit_markup(call, None)
                send(
                    cid,
                    f"⏳ Theek hai! Morning wait <b>+{extra} min</b> badha diya (total {tot_w}m).\n"
                    "Jab tak Paani & Exercise tick nahi karoge, Reasoning / koi task nahi dunga.",
                    html=True,
                    reply_markup=make_kb([
                        [("✅ Paani & Exercise Done → Reasoning", "am:ready")],
                        [("⏳ +20 min aur", "am:plus20"), ("⏱️ +10 min aur", "am:plus10")],
                    ]),
                )

            # Morning paani & exercise done -> asks ONLY Reasoning first (no scary list!)
            elif data == "am:ready":
                with LOCK:
                    state["awake_today"] = True
                    state["morning_ready"] = True
                    state["morning_wait_until"] = 0
                    state["morning_wait_notified"] = True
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
                    state["morning_wait_until"] = 0
                    state["morning_wait_notified"] = True
                    state["daily_done"]["water_am"] = True
                    state["daily_done"]["exercise"] = True
                    schedule_next_water()
                    schedule_next_phone()
                    save_state()
                start_session("study", "🧩 Reasoning", DEFAULT_SESSION_MIN, add_topic_on_done=True)
                bot.answer_callback_query(call.id, "⏱️ 45m Reasoning SHURU!")
                edit_markup(call, None)
                send(cid, "⏱️ <b>45 min Reasoning SHURU!</b>\nBeech me bilkul shaant rahunga — phone side rakho, <b>RAM bachao!</b>\n<i>(Agar time kam pade toh likhna: <code>20 min or lagega</code>)</i>", html=True)

            # One-by-one quick prompt buttons
            elif data.startswith("qdone:"):
                tid = data[6:]
                elapsed_note = ""
                with LOCK:
                    state["daily_done"][tid] = True
                    t_label = next((t["label"] for t in state["tasks"] if t["id"] == tid), tid)
                    state["daily_logs"].append(f"Done: {t_label}")
                    if tid in state.get("skipped_today", []):
                        state["skipped_today"].remove(tid)
                    # If a study session is actively running for this task, close & count elapsed time
                    sess = state.get("active_session")
                    close_s = None
                    if sess and sess.get("kind") == "study" and (
                        match_task_id_from_label(sess.get("label", "")) == tid or sess.get("label") == t_label
                    ):
                        close_s = sess
                        state["active_session"] = None
                    save_state()
                if close_s:
                    el = int(close_s.get("prior_min", 0)) + max(1, int((time.time() - close_s.get("start_ts", time.time())) // 60))
                    mins_to_log = max(DEFAULT_SESSION_MIN, el) if el < 10 else el
                    if is_study_task_id(tid):
                        delta = record_study_minutes(t_label, mins_to_log, done=True, start_ts=close_s.get("start_ts"), task_id=tid, replace_task_time=True)
                    else:
                        delta = record_study_minutes(t_label, mins_to_log, done=True, start_ts=close_s.get("start_ts"))
                    elapsed_note = f" (+{fmt_duration(delta)})" if delta > 0 else f" ({fmt_duration(mins_to_log)})"
                elif is_study_task_id(tid):
                    delta = record_study_minutes(t_label, DEFAULT_SESSION_MIN, done=True, task_id=tid, replace_task_time=False)
                    if delta > 0:
                        elapsed_note = f" (+{fmt_duration(delta)})"
                bot.answer_callback_query(call.id, f"✅ Done: {t_label}{elapsed_note}")
                edit_markup(call, None)
                msg, kb = build_one_task_msg(f"✅ <b>{esc(t_label)} DONE{elapsed_note}!</b> Ab next:")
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

            # Next-day / scheduled reminder done
            elif data.startswith("note:"):
                nid = data[5:]
                ntxt = ""
                with LOCK:
                    for n in state["notes"]:
                        if n["id"] == nid:
                            n["done"] = True
                            n["done_on"] = today_key()
                            ntxt = n.get("text", "")
                            state["daily_logs"].append(f"Reminder Done: {ntxt}")
                            break
                    save_state()
                bot.answer_callback_query(call.id, "✅ Reminder done!")
                edit_markup(call, None)
                if ntxt:
                    send(cid, f"✅ Reminder complete: <b>{esc(ntxt)}</b>", html=True)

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
                    total_min = int(last_s.get("total_min", last_s.get("min", DEFAULT_SESSION_MIN)) or DEFAULT_SESSION_MIN)
                    s_start_ts = last_s.get("start_ts")
                if action == "done":
                    matched_tid = match_task_id_from_label(label)
                    if matched_tid and is_study_task_id(matched_tid):
                        record_study_minutes(label, total_min, done=True, start_ts=s_start_ts, task_id=matched_tid, replace_task_time=True)
                    else:
                        record_study_minutes(label, total_min, done=True, start_ts=s_start_ts)
                    with LOCK:
                        state["daily_logs"].append(f"Session Done: {label} ({fmt_duration(total_min)})")
                        if matched_tid:
                            state["daily_done"][matched_tid] = True
                        state["last_ended_session"] = None
                        save_state()
                    if add_flag:
                        add_topic(label)
                    bot.answer_callback_query(call.id, f"✅ Shabash! +{fmt_duration(total_min)} logged!")
                    edit_markup(call, None)
                    extra = "\n🔁 <b>1-3-7 din revision list</b> me add kar diya!" if add_flag else ""
                    send(
                        cid,
                        f"✅ Zabardast! <b>{esc(label)}</b> complete (<b>+{fmt_duration(total_min)}</b>)!{extra}\n"
                        f"⏱️ Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
                        html=True,
                    )
                    # Ask ONLY the next single pending task after finishing!
                    if not is_sunday():
                        nxt_msg, nxt_kb = build_one_task_msg("👉 <b>AB NEXT KAAM:</b>")
                        send(cid, nxt_msg, html=True, reply_markup=nxt_kb)
                elif action in ("more", "more15", "more20"):
                    extra_m = 20 if action == "more20" else 15
                    with LOCK:
                        state["last_ended_session"] = None
                        save_state()
                    start_session("study", label, extra_m, add_topic_on_done=add_flag, prior_min=total_min)
                    bot.answer_callback_query(call.id, f"⏳ +{extra_m} min silent!")
                    edit_markup(call, None)
                    send(cid, f"⏳ Theek hai, <b>{esc(label)}</b> ke liye <b>+{extra_m} min</b> aur (Total: <b>{fmt_duration(total_min + extra_m)}</b>) — shaant rahunga!", html=True)
                else:
                    record_study_minutes(label, total_min, done=False, start_ts=s_start_ts)
                    with LOCK:
                        state["daily_logs"].append(f"Session Partial: {label} ({fmt_duration(total_min)})")
                        state["last_ended_session"] = None
                        save_state()
                    bot.answer_callback_query(call.id, f"Counted {fmt_duration(total_min)} (task pending)")
                    edit_markup(call, None)
                    send(
                        cid,
                        f"Koi baat nahi — <b>{fmt_duration(total_min)}</b> study time count ho gaya (topic pending hai).\n"
                        f"Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Rest lo, <b>RAM mat jalao!</b>",
                        html=True,
                    )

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

            elif data == "show:list":
                bot.answer_callback_query(call.id, "📋 List & Report")
                msg, kb = build_today_report()
                send(cid, msg, html=True, reply_markup=kb)

            elif data == "show:week":
                bot.answer_callback_query(call.id, "📊 Weekly Report")
                send(cid, build_week_report(), html=True, reply_markup=make_kb([[("🔄 Reset Day 1", "day:reset"), ("📋 List", "show:list")]]))

            elif data.startswith("brk:"):
                mins = int(data.split(":", 1)[1])
                _, end_dt = start_break_mode(mins)
                bot.answer_callback_query(call.id, f"☕ {fmt_duration(mins)} break ON (no msg)")
                edit_markup(call, None)
                send(
                    cid,
                    f"☕ <b>Break Mode ON — {fmt_duration(mins)}</b>\n"
                    f"Abhi se <b>{end_dt.strftime('%H:%M')}</b> tak bilkul <b>NO messages</b>.\n"
                    "<i>Pehle wapas aao toh likho <code>resume</code>.</i>",
                    html=True,
                )

            elif data.startswith("nap:"):
                mins = int(data.split(":", 1)[1])
                _, end_dt = start_power_nap(mins)
                bot.answer_callback_query(call.id, f"😴 {fmt_duration(mins)} nap ON (no msg)")
                edit_markup(call, None)
                send(
                    cid,
                    f"😴 <b>Power Nap ON — {fmt_duration(mins)}</b>\n"
                    f"<b>{end_dt.strftime('%H:%M')}</b> tak bilkul <b>NO messages</b> — uske baad pyaar se jaga dunga!\n"
                    "<i>Pehle utho toh likho <code>resume</code>.</i>",
                    html=True,
                )

            elif data == "task:reset":
                with LOCK:
                    state["daily_done"] = {}
                    state["skipped_today"] = []
                    save_state()
                bot.answer_callback_query(call.id, "🔄 Tasks reset (hours safe!)")
                send(
                    cid,
                    "🔄 <b>Aaj ke pending tasks reset kar diye!</b>\n"
                    f"Study hours bilkul safe hain (<b>{fmt_duration(state.get('study_minutes_today', 0))}</b> aaj, <b>{fmt_duration(state.get('total_study_minutes', 0))}</b> grand total).",
                    html=True,
                    reply_markup=main_reply_kb(),
                )

            elif data == "day:reset":
                bot.answer_callback_query(call.id, "Confirm Day 1 reset")
                kb = make_kb([[("✅ Haan, aaj se Day 1 karo", "day:reset_yes"), ("❌ Cancel", "day:cancel")]])
                send(
                    cid,
                    f"🔄 <b>Aaj ({esc(fmt_date_full(now_ist()))}) se Day 1 set karna hai?</b>\n"
                    f"<i>Abhi Day {day_number()} chal raha hai. History aur Grand Total ({fmt_duration(state.get('total_study_minutes', 0))}) safe rahenge.</i>",
                    html=True,
                    reply_markup=kb,
                )

            elif data == "day:reset_yes":
                reset_day_counter()
                bot.answer_callback_query(call.id, "✅ Aaj se Day 1 set!")
                edit_markup(call, None)
                send(
                    cid,
                    f"✅ <b>Done! Aaj ({esc(fmt_date_full(now_ist()))}) se Day 1 start ho gaya!</b>\n"
                    f"Grand Total safe hai: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
                    html=True,
                    reply_markup=main_reply_kb(),
                )

            elif data == "day:cancel":
                bot.answer_callback_query(call.id, "Cancel")
                edit_markup(call, None)

        except Exception as e:
            print(f"Callback error: {e}")

    @bot.message_handler(commands=['myid'])
    def my_id(message):
        bot.reply_to(message, f"Aapka Chat ID: {message.chat.id}\nIsko Render mein TELEGRAM_CHAT_ID ki tarah daal dein.")

    @bot.message_handler(commands=['start', 'help'])
    @owner_only
    def send_welcome(message):
        bot.reply_to(message, (
            f"⚡ <b>Hermes — Personal Routine & Study Coach (Day {day_number()})</b>\n"
            f"📅 {esc(fmt_date_full(now_ist()))}\n"
            f"{countdown_line()}\n\n"
            "<b>🗣️ Seedha likho (commands ki zaroorat nahi):</b>\n"
            "• <i>\"list\"</i> / <i>\"report\"</i> → aaj ke hours, total, done, bache kaam & reminders\n"
            "• <i>\"break 2\"</i> / <i>\"break 3\"</i> → 2–3 ghante NO messages\n"
            "• <i>\"20 min or lagega\"</i> → morning wait / active session extend\n"
            "• <i>\"kal 5 baje market jaa ke book lana yaad dilana\"</i>\n"
            "• <i>\"5 Jan phone recharge karna hai yaad dilana\"</i>\n"
            "• <i>\"2 ghante polity padha\"</i> → study hours add\n"
            "• <i>\"reset task\"</i> → tasks clear (hours safe) | <i>\"reset\"</i> → aaj se Day 1\n"
            "• <i>\"pyq mixed paper karne jaa raha\"</i> → 45m silent + auto check\n\n"
            "<b>📋 Commands:</b>\n"
            "<code>/list</code>, <code>/report</code>, <code>/today</code>, <code>/week</code>\n"
            "<code>/break [hrs]</code>, <code>/resume</code>, <code>/extend [min]</code>, <code>/time</code>\n"
            "<code>/remind [date/din] text</code>, <code>/notes</code>, <code>/addtime [min] [topic]</code>\n"
            "<code>/resettask</code>, <code>/resetday</code>, <code>/setstart YYYY-MM-DD</code>, <code>/settz Asia/Kolkata</code>\n"
            "<code>/focus [min] [topic]</code>, <code>/topic naam</code>, <code>/revise</code>, <code>/log [text]</code>\n"
            "<code>/addtask text</code>, <code>/deltask num</code>, <code>/setexam YYYY-MM-DD UPPSC</code>\n"
            "<code>/news</code>, <code>/summary</code>, <code>/weather city</code>, <code>/status</code>, <code>/pause</code>, <code>/resume</code>"
        ), parse_mode="HTML", reply_markup=main_reply_kb())

    @bot.message_handler(commands=['list', 'report'])
    @owner_only
    def report_cmd(message):
        msg, kb = build_today_report()
        send(message.chat.id, msg, html=True, reply_markup=kb)

    @bot.message_handler(commands=['time', 'timer'])
    @owner_only
    def time_cmd(message):
        d_now = now_ist()
        send(
            message.chat.id,
            f"🗓️ <b>Day {day_number(d_now)}</b> — {esc(fmt_date_full(d_now))}\n"
            f"{countdown_line(d_now)}\n"
            f"⏱️ Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
            html=True,
            reply_markup=main_reply_kb(),
        )

    @bot.message_handler(commands=['nap'])
    @owner_only
    def nap_cmd(message):
        a = arg_of(message)
        if not a:
            kb = make_kb([
                [("😴 20 min Nap", "nap:20"), ("😴 30 min Nap", "nap:30")],
                [("😴 45 min Nap", "nap:45"), ("😴 1 hr Nap", "nap:60")],
            ])
            send(message.chat.id, "😴 <b>Kitne min ka Power Nap?</b>", html=True, reply_markup=kb)
            return
        dur = max(5, min(180, int(a) if a.isdigit() else extract_duration_min(a, 30)))
        _, end_dt = start_power_nap(dur)
        send(message.chat.id, f"😴 <b>Power Nap ON — {fmt_duration(dur)}</b> ({end_dt.strftime('%H:%M')} tak NO messages).", html=True)

    @bot.message_handler(commands=['break'])
    @owner_only
    def break_cmd(message):
        a = arg_of(message)
        if not a:
            kb = make_kb([[("☕ 1 hr Break", "brk:60"), ("☕ 2 hr Break", "brk:120"), ("☕ 3 hr Break", "brk:180")]])
            send(message.chat.id, "☕ <b>Kitne hours ka break chahiye?</b>", html=True, reply_markup=kb)
            return
        dur = extract_break_minutes(f"break {a}") or 120
        _, end_dt = start_break_mode(dur)
        send(message.chat.id, f"☕ <b>Break Mode ON — {fmt_duration(dur)}</b> ({end_dt.strftime('%H:%M')} tak NO messages).", html=True)

    @bot.message_handler(commands=['extend'])
    @owner_only
    def extend_cmd(message):
        a = arg_of(message)
        extra = int(a) if a.isdigit() else EXTEND_STEP_MIN
        res = extend_active_or_morning(extra)
        if res:
            send(message.chat.id, res, html=True)
        else:
            bot.reply_to(message, "Abhi koi active study session ya morning timer nahi chal raha.")

    @bot.message_handler(commands=['addtime'])
    @owner_only
    def addtime_cmd(message):
        a = arg_of(message)
        parts = a.split(maxsplit=1) if a else []
        if not parts or not parts[0].isdigit():
            bot.reply_to(message, "Use: /addtime 60 Polity revision  (minutes me)")
            return
        mins = max(1, min(720, int(parts[0])))
        lbl = parts[1] if len(parts) > 1 else "Manual Study"
        record_study_minutes(lbl, mins, done=True)
        with LOCK:
            state["daily_logs"].append(f"Study: {lbl} ({fmt_duration(mins)})")
            save_state()
        send(
            message.chat.id,
            f"⏱️ <b>+{fmt_duration(mins)}</b> add ho gaya ({esc(lbl)})!\n"
            f"Aaj: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> | Grand Total: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
            html=True,
        )

    @bot.message_handler(commands=['resetday'])
    @owner_only
    def resetday_cmd(message):
        reset_day_counter()
        send(
            message.chat.id,
            f"✅ <b>Aaj ({esc(fmt_date_full(now_ist()))}) se Day 1 set kar diya!</b>\n"
            f"Grand Total safe hai: <b>{fmt_duration(state.get('total_study_minutes', 0))}</b>",
            html=True,
            reply_markup=main_reply_kb(),
        )

    @bot.message_handler(commands=['resettask'])
    @owner_only
    def resettask_cmd(message):
        with LOCK:
            state["daily_done"] = {}
            state["skipped_today"] = []
            save_state()
        send(
            message.chat.id,
            "🔄 <b>Aaj ke pending tasks reset!</b>\n"
            f"Study hours safe hain: <b>{fmt_duration(state.get('study_minutes_today', 0))}</b> aaj | <b>{fmt_duration(state.get('total_study_minutes', 0))}</b> total.",
            html=True,
            reply_markup=main_reply_kb(),
        )

    @bot.message_handler(commands=['setstart'])
    @owner_only
    def setstart_cmd(message):
        a = arg_of(message)
        try:
            d = datetime.date.fromisoformat(a)
        except Exception:
            bot.reply_to(message, "Use: /setstart 2026-12-29")
            return
        with LOCK:
            state["day_counter_start"] = d.isoformat()
            save_state()
        send(
            message.chat.id,
            f"✅ Day 1 start date set: <b>{d.isoformat()}</b>\nAaj: <b>Day {day_number()}</b>",
            html=True,
        )

    @bot.message_handler(commands=['settz'])
    @owner_only
    def settz_cmd(message):
        a = arg_of(message)
        try:
            pytz.timezone(a)
        except Exception:
            bot.reply_to(message, "Galat timezone. Example: /settz Asia/Kolkata")
            return
        with LOCK:
            state["tz_name"] = a
            save_state()
        send(message.chat.id, f"✅ Timezone set: <b>{esc(a)}</b>\nAbhi: {now_ist().strftime('%A, %d %b %Y %H:%M')}", html=True)

    @bot.message_handler(commands=['remind'])
    @owner_only
    def remind_cmd(message):
        a = arg_of(message)
        if not a:
            bot.reply_to(message, "Use: /remind kal 5 baje market jaa ke book lana  OR  /remind 5 Jan phone recharge")
            return
        rem = parse_reminder_intent(f"yaad dilana {a}")
        if rem:
            due_day, due_time, txt = rem
        else:
            due_day, due_time, txt = tomorrow_key(), None, a
        add_reminder_item(txt, due_day, due_time)
        t_part = f" at <b>{esc(due_time)}</b>" if due_time else ""
        send(message.chat.id, f"📌 Reminder save!\n• <b>{esc(txt)}</b>\n🗓️ {due_day}{t_part}", html=True)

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
        rem = parse_reminder_intent(f"yaad dilana {a}")
        due_day = rem[0] if rem else tomorrow_key()
        due_time = rem[1] if rem else None
        txt = rem[2] if rem else a[:250]
        add_reminder_item(txt, due_day, due_time)
        t_part = f" ({due_time})" if due_time else ""
        bot.reply_to(message, f"📌 Reminder save ({due_day}{t_part}): {txt}")

    @bot.message_handler(commands=['notes'])
    @owner_only
    def notes_cmd(message):
        with LOCK:
            ns = [n for n in state.get("notes", []) if not n.get("done")]
        if not ns:
            bot.reply_to(message, "Koi pending reminder/note nahi hai.")
            return
        lines = ["📌 <b>Pending Reminders:</b>"]
        rows = []
        for n in sorted(ns, key=lambda x: x.get("due_day", ""))[:12]:
            t_tag = f" {n['due_time']}" if n.get("due_time") else ""
            lines.append(f"• ({n['due_day']}{t_tag}) {esc(n['text'])}")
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
        with LOCK:
            sess = state.get("active_session")
            if sess and sess.get("kind") in ("break", "mute", "nap"):
                state["active_session"] = None
            save_state()
        bot.reply_to(message, "▶️ Auto reminders resume (break/nap bhi clear).", reply_markup=main_reply_kb())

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
