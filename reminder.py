import os
import sys
import time
from datetime import datetime, timedelta

# Always run from the project folder so smartstudy.db is found,
# even when started by Windows Task Scheduler.
os.chdir(os.path.dirname(os.path.abspath(__file__)))

if sys.stdout is not None:
    try:
        sys.stdout.reconfigure(errors="replace")
    except Exception:
        pass

from database import (
    init_db,
    ensure_progress_column,
    get_tasks,
    get_setting,
    set_setting,
    load_available_hours,
)
from scheduler import generate_schedule
from notifier import build_daily_message, send_discord

DEFAULT_START = "19:00"
DEFAULT_LEAD = 15

# Statuses that are not worth writing to the log file
QUIET = {"disabled", "already sent today", "not in window"}


def log(text):
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with open("reminder.log", "a", encoding="utf-8") as f:
        f.write(f"[{stamp}] {text}\n")


def _today_schedule():
    tasks = get_tasks()
    if not tasks:
        return None, None
    return generate_schedule(tasks, load_available_hours())


def check_and_send():
    """Send today's reminder once, inside the reminder window."""
    init_db()
    ensure_progress_column()

    now = datetime.now()
    today = str(now.date())

    if get_setting("reminder_enabled", "1") != "1":
        return "disabled"
    if get_setting("last_reminder_date") == today:
        return "already sent today"

    start_text = get_setting("study_start_time", DEFAULT_START)
    try:
        lead = int(get_setting("reminder_lead_minutes", DEFAULT_LEAD))
        hour, minute = map(int, start_text.split(":"))
    except ValueError:
        return "bad settings"

    start_dt = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
    remind_dt = start_dt - timedelta(minutes=lead)

    if not (remind_dt <= now < start_dt):
        return "not in window"

    schedule, warnings = _today_schedule()
    if schedule is None:
        return "no tasks"

    today_items = [s for s in schedule if s["日期"] == today]
    if not today_items:
        return "nothing scheduled today"

    minutes_left = max(1, int((start_dt - now).total_seconds() // 60))
    message = (
        f"⏰ 還有約 {minutes_left} 分鐘（{start_text}）開始讀書！\n\n"
        + build_daily_message(schedule, warnings)
    )

    ok, info = send_discord(message)
    if ok:
        set_setting("last_reminder_date", today)
        return "sent ok"
    return "failed: " + info


def send_now():
    """Send a test reminder immediately, ignoring the time window."""
    init_db()
    ensure_progress_column()

    schedule, warnings = _today_schedule()
    if schedule is None:
        return "no tasks"

    message = "⏰ 測試提醒\n\n" + build_daily_message(schedule, warnings)
    ok, info = send_discord(message)
    return "sent ok" if ok else "failed: " + info


if __name__ == "__main__":
    if "--now" in sys.argv:
        print(send_now())
    elif "--reset" in sys.argv:
        init_db()
        set_setting("last_reminder_date", "")
        print("last_reminder_date cleared")
    elif "--loop" in sys.argv:
        print("Reminder loop started. Press Ctrl+C to stop.")
        while True:
            status = check_and_send()
            print(datetime.now().strftime("%H:%M:%S"), status)
            if status not in QUIET:
                log(status)
            time.sleep(60)
    else:
        status = check_and_send()
        print(status)
        if status not in QUIET:
            log(status)