import os
from datetime import date

import requests
from dotenv import load_dotenv

load_dotenv()


def build_daily_message(schedule, warnings, today=None):
    """Build the reminder text for today from the schedule."""
    today_str = str(today or date.today())

    lines = [f"📚 SmartStudy Planner 今日讀書提醒（{today_str}）"]

    today_items = [s for s in schedule if s["日期"] == today_str]

    if today_items:
        total = sum(s["安排時數"] for s in today_items)
        lines.append(f"今天共安排 {total:g} 小時：")
        for s in today_items:
            lines.append(
                f"・{s['任務名稱']}：{s['安排時數']:g} 小時"
                f"（重要程度 {s['重要程度']}）"
            )
    else:
        lines.append("今天沒有安排讀書任務。")

    if warnings:
        lines.append("")
        lines.append("⚠️ 時間不足警示：")
        for w in warnings:
            lines.append(f"・{w}")

    return "\n".join(lines)


def send_discord(message):
    """Send a message to Discord. Returns (ok, info)."""
    url = os.getenv("DISCORD_WEBHOOK_URL", "").strip()

    if not url:
        return False, "尚未設定 DISCORD_WEBHOOK_URL，請檢查 .env"

    try:
        resp = requests.post(
            url,
            json={"content": message[:1900]},
            timeout=10
        )
    except requests.RequestException as e:
        return False, f"連線失敗：{e}"

    if resp.status_code in (200, 204):
        return True, "已傳送到 Discord！"

    return False, f"Discord 回應錯誤（代碼 {resp.status_code}）"