import streamlit as st
import pandas as pd
from datetime import date, time as dtime

from database import (
    init_db,
    ensure_progress_column,
    add_task,
    get_tasks,
    delete_task,
    update_progress,
    get_setting,
    set_setting,
    load_available_hours,
    save_available_hours
)
from scheduler import generate_schedule
from notifier import build_daily_message, send_discord

st.set_page_config(
    page_title="SmartStudy Planner",
    page_icon="📚",
    layout="wide"
)

init_db()
ensure_progress_column()

st.title("📚 SmartStudy Planner")
st.subheader("智慧課業排程系統")

# ---------------------------------------------------------
# 新增任務
# ---------------------------------------------------------
st.header("➕ 新增任務")

with st.form("task_form"):
    task_name = st.text_input("任務名稱")

    deadline = st.date_input(
        "截止日期",
        min_value=date.today()
    )

    hours = st.number_input(
        "預估所需時間（小時）",
        min_value=0.5,
        value=2.0,
        step=0.5
    )

    priority = st.slider(
        "重要程度",
        min_value=1,
        max_value=5,
        value=3
    )

    submitted = st.form_submit_button("新增任務")

if submitted:
    if task_name.strip():
        add_task(
            task_name.strip(),
            deadline,
            hours,
            priority
        )
        st.session_state.pop("last_schedule", None)
        st.session_state.pop("last_warnings", None)
        st.success("任務已成功儲存！")
    else:
        st.warning("請輸入任務名稱！")

# ---------------------------------------------------------
# 任務清單、進度、刪除
# ---------------------------------------------------------
st.header("📋 目前任務清單")

tasks = get_tasks()

if tasks:
    df = pd.DataFrame(
        tasks,
        columns=[
            "ID",
            "任務名稱",
            "截止日期",
            "預估工時",
            "重要程度",
            "已完成工時"
        ]
    )

    st.dataframe(df, use_container_width=True)

    st.subheader("📈 任務進度")

    for task in tasks:
        total = float(task[3])
        done = float(task[5] or 0)
        remaining = max(0.0, total - done)
        ratio = min(done / total, 1.0) if total > 0 else 0.0
        st.write(
            f"**{task[1]}**　已完成 {done:g} / {total:g} 小時，"
            f"剩餘 {remaining:g} 小時"
        )
        st.progress(ratio)

    st.subheader("✏️ 更新完成進度")

    progress_options = {f"{t[0]} - {t[1]}": t for t in tasks}

    selected_progress = st.selectbox(
        "選擇要更新的任務",
        options=list(progress_options.keys()),
        key="progress_select"
    )

    chosen = progress_options[selected_progress]

    new_done = st.number_input(
        "累計已完成工時（小時）",
        min_value=0.0,
        max_value=float(chosen[3]),
        value=min(float(chosen[5] or 0), float(chosen[3])),
        step=0.5,
        key=f"progress_input_{chosen[0]}"
    )

    if st.button("更新進度"):
        update_progress(chosen[0], new_done)
        st.session_state.pop("last_schedule", None)
        st.session_state.pop("last_warnings", None)
        st.rerun()

    st.subheader("🗑️ 刪除任務")

    options = {
        f"{task[0]} - {task[1]}": task[0]
        for task in tasks
    }

    selected = st.selectbox(
        "選擇要刪除的任務",
        options=list(options.keys())
    )

    if st.button("刪除選取任務"):
        delete_task(options[selected])
        st.session_state.pop("last_schedule", None)
        st.session_state.pop("last_warnings", None)
        st.rerun()

else:
    st.info("目前還沒有任務，請先新增一筆。")

# ---------------------------------------------------------
# 智慧讀書排程
# ---------------------------------------------------------
st.divider()

st.header("📅 智慧讀書排程")

st.subheader("設定每天可用的讀書時間")

weekdays = [
    "星期一", "星期二", "星期三",
    "星期四", "星期五", "星期六", "星期日"
]

saved_hours = load_available_hours()
available_hours = []

cols = st.columns(7)

for i, day in enumerate(weekdays):
    with cols[i]:
        h = st.number_input(
            day,
            min_value=0.0,
            max_value=24.0,
            value=saved_hours[i],
            step=0.5,
            key=f"hours_{i}"
        )
        available_hours.append(h)

if st.button("💾 儲存每日可用時間"):
    save_available_hours(available_hours)
    st.success("已儲存，自動提醒也會使用這組時間。")

if st.button("🚀 自動產生讀書計畫"):

    tasks = get_tasks()

    if not tasks:
        st.warning("請先新增至少一項任務！")
    else:
        schedule, warnings = generate_schedule(
            tasks,
            available_hours
        )

        # 記住排程結果，讓後續按鈕（例如傳送 Discord）也能使用
        st.session_state["last_schedule"] = schedule
        st.session_state["last_warnings"] = warnings

# 只要有排程結果就顯示（不受其他按鈕影響）
if "last_schedule" in st.session_state:
    schedule = st.session_state["last_schedule"]
    warnings = st.session_state["last_warnings"]

    st.subheader("你的讀書計畫")

    if schedule:
        df_schedule = pd.DataFrame(schedule)
        st.dataframe(
            df_schedule,
            use_container_width=True,
            hide_index=True
        )
    else:
        st.info("目前沒有可安排的任務時數。")

    if warnings:
        st.error("⚠️ 部分任務無法如期安排")

        for warning in warnings:
            st.write(warning)
    else:
        st.success("所有剩餘任務工時皆已安排完成！")

# ---------------------------------------------------------
# 自動提醒設定
# ---------------------------------------------------------
st.divider()

st.header("⏰ 自動提醒設定")

try:
    start_hour, start_minute = map(
        int, get_setting("study_start_time", "19:00").split(":")
    )
except ValueError:
    start_hour, start_minute = 19, 0

try:
    saved_lead = int(get_setting("reminder_lead_minutes", "15"))
except ValueError:
    saved_lead = 15

reminder_enabled = st.checkbox(
    "啟用自動提醒",
    value=get_setting("reminder_enabled", "1") == "1"
)

study_start = st.time_input(
    "每天開始讀書的時間",
    value=dtime(start_hour, start_minute),
    step=300
)

lead_minutes = st.number_input(
    "提前幾分鐘提醒",
    min_value=1,
    max_value=180,
    value=saved_lead,
    step=5
)

if st.button("💾 儲存提醒設定"):
    set_setting("reminder_enabled", "1" if reminder_enabled else "0")
    set_setting("study_start_time", study_start.strftime("%H:%M"))
    set_setting("reminder_lead_minutes", int(lead_minutes))
    set_setting("last_reminder_date", "")
    st.success("提醒設定已儲存！")

st.caption(
    "提醒由背景程式 reminder.py 傳送，網站不需要開著。"
    "電腦要開機並登入，且已設定工作排程器。"
)

# ---------------------------------------------------------
# Discord 提醒（手動傳送）
# ---------------------------------------------------------
st.divider()

st.header("🔔 Discord 提醒")

if "last_schedule" in st.session_state:
    preview = build_daily_message(
        st.session_state["last_schedule"],
        st.session_state["last_warnings"]
    )

    st.text(preview)

    if st.button("📨 傳送到 Discord"):
        ok, info = send_discord(preview)
        if ok:
            st.success(info)
        else:
            st.error(info)
else:
    st.info("請先按上方「自動產生讀書計畫」，再傳送提醒。")