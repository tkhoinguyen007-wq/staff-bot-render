#!/usr/bin/env python3
"""Sinh data.json rút gọn cho STAFF BOT trên Render trả lời số liệu thật.
Ba server tách biệt: staff / taxi / fdsa. Chạy sau lượt tổng kết 00:00."""
import json, os
from datetime import datetime

BASE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(BASE, "data.json")

def load(name, default):
    try:
        return json.load(open(os.path.join(BASE, name)))
    except Exception:
        return default

def main():
    kpi = load("kpi_state.json", {"people": {}})
    sup = load("support_state.json", {"people": {}})
    help_log = load("help_log_state.json", {"days": {}})
    month = datetime.now().strftime("%m/%Y")
    month_help = {}
    for date, day in help_log.get("days", {}).items():
        if date.endswith(month):
            for key, val in day.items():
                month_help[key] = month_help.get(key, 0) + val
    staff_people = []
    for key, p in kpi.get("people", {}).items():
        staff_people.append({
            "name": p.get("name", key), "group": p.get("group"),
            "kpi": p.get("kpi", 0),
            "help_month": month_help.get(key, 0),
            "support_total": sup.get("people", {}).get(key, {}).get("total", 0),
        })
    staff_people.sort(key=lambda x: -x["kpi"])

    taxi_kpi = load("taxi_kpi_state.json", {"people": []})
    taxi_log = load("taxi_log_state.json", {"days": {}})
    days = taxi_log.get("days", {})
    last_day = max(days, key=lambda d: datetime.strptime(d, "%d/%m/%Y")) if days else None
    last = days.get(last_day, {}) if last_day else {}

    fdsa_kpi = load("fdsa_kpi_state.json", {"people": []})
    fdsa_warn = load("warn_leave_state_fdsa.json", {"recorded_dates": {}})
    fdsa_people = [{
        "name": p.get("name"), "unit": p.get("unit"),
        "kpi_days": p.get("days", 0),
    } for p in fdsa_kpi.get("people", [])]
    fdsa_people.sort(key=lambda x: (x["unit"] or "", -x["kpi_days"]))
    fdsa_dates = fdsa_warn.get("recorded_dates", {})
    fdsa_last_day = (max(fdsa_dates, key=lambda d: datetime.strptime(d, "%d/%m/%Y"))
                     if fdsa_dates else None)
    fdsa_last = fdsa_dates.get(fdsa_last_day, {}) if fdsa_last_day else {}
    fdsa_absent = set(fdsa_last.get("safe", [])) | set(fdsa_last.get("warning", []))

    data = {
        "staff": {
            "server": "STAFF COMMUNITY",
            "data_through": kpi.get("last_applied_date"),
            "people": staff_people,
        },
        "taxi": {
            "server": "TAXI COMPANY",
            "data_through": taxi_kpi.get("last_applied_date"),
            "people": sorted(taxi_kpi.get("people", []),
                             key=lambda x: (-x["rank"], -x["days"])),
            "last_attendance": {
                "date": last_day,
                "worked": last.get("worked", []),
                "not_worked": last.get("not_worked", []),
                "leave": last.get("leave", []),
            },
        },
        "fdsa": {
            "server": "FDSA",
            "data_through": fdsa_kpi.get("last_applied_date"),
            "people": fdsa_people,
            "last_attendance": {
                "date": fdsa_last_day,
                "worked": [p["name"] for p in fdsa_people
                           if p["name"] not in fdsa_absent] if fdsa_last_day else [],
                "not_worked": fdsa_last.get("warning", []),
                "leave": fdsa_last.get("safe", []),
            },
        },
    }
    with open(OUT, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps({"written": OUT,
                      "staff_through": data["staff"]["data_through"],
                      "taxi_through": data["taxi"]["data_through"],
                      "fdsa_through": data["fdsa"]["data_through"]},
                     ensure_ascii=False))

if __name__ == "__main__":
    main()
