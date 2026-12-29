#!/usr/bin/env python3
"""Sinh data.json rút gọn cho STAFF BOT trên Render trả lời số liệu thật.
Hai server tách biệt: staff / taxi. Chạy sau lượt tổng kết 00:00."""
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
    }
    with open(OUT, "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps({"written": OUT,
                      "staff_through": data["staff"]["data_through"],
                      "taxi_through": data["taxi"]["data_through"]},
                     ensure_ascii=False))

if __name__ == "__main__":
    main()
