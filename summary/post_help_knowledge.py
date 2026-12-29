#!/usr/bin/env python3
"""Dang so Help thang + Help tich luy cua STAFF TEAM vao kenh
cap-nhat-kien-thuc-ai de bot AI STAFF tiep thu (Bo yeu cau 15/12/2026).

Chay trong luot tong ket 00:00, sau khi da tong ket don + KPI.
So Help la help thuan ghi trong don tong ket (chua gom ho tro), lay tu
help_log_state.json. Tich luy = baseline den het thang da dong so
(help_cumulative.json) + help cua thang dang chay. Thanh vien da nghi
viec (khong con trong help_log_state) tu dong khong xuat hien.
"""
import argparse
import json
import os
import sys
from datetime import date, timedelta

sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")
import discord_api  # noqa: E402

BASE = "/home/hatch/workspace/discord-help-bot"
HELP_LOG_PATH = os.path.join(BASE, "help_log_state.json")
KPI_STATE_PATH = os.path.join(BASE, "kpi_state.json")
CUMULATIVE_PATH = os.path.join(BASE, "help_cumulative.json")
CHANNEL_ID = "1572937441453539338"  # cap-nhat-kien-thuc-ai
KNOWLEDGE_BOT_ID = "931889228764315708"  # GTA-AE.PRO, bot AI cua Bo (Bo chot 16/12/2026, khong phai AI STAFF)
STAFF_BOT_ID = "1572692030079893544"
GROUP_LABEL = {
    "Advisors": "Advisors",
    "Support": "Support",
    "Helper": "Helper",
    "Helper IS": "Helper IS",
}


def month_key(d):
    return f"{d.month:02d}/{d.year}"


def month_tuple(mk):
    m, y = mk.split("/")
    return (int(y), int(m))


def load_cumulative():
    if os.path.exists(CUMULATIVE_PATH):
        return json.load(open(CUMULATIVE_PATH))
    return {"baseline_through": "11/2026", "baseline": {}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", help="dd/mm/yyyy, mac dinh la hom qua gio VN")
    ap.add_argument("--force", action="store_true", help="dang lai ke ca da co bai ngay nay")
    ap.add_argument("--dry-run", action="store_true", help="chi in noi dung, khong dang")
    args = ap.parse_args()

    if args.date:
        dd, mm, yyyy = args.date.split("/")
        target = date(int(yyyy), int(mm), int(dd))
    else:
        # Luot chay luc 00:00 gio VN: ngay tong ket la hom qua.
        from zoneinfo import ZoneInfo
        from datetime import datetime
        target = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date() - timedelta(days=1)
    date_str = target.strftime("%d/%m/%Y")
    cur_month = month_key(target)

    help_log = json.load(open(HELP_LOG_PATH))
    kpi = json.load(open(KPI_STATE_PATH))
    cum = load_cumulative()
    baseline = dict(cum.get("baseline", {}))
    baseline_through = cum.get("baseline_through", "11/2026")

    # Dong so cac thang da ket thuc nam trong help_log vao baseline.
    folded = []
    for day_str, amounts in help_log["days"].items():
        mk = day_str[3:]  # mm/yyyy
        if month_tuple(baseline_through) < month_tuple(mk) < month_tuple(cur_month):
            for key, val in amounts.items():
                baseline[key] = baseline.get(key, 0) + val
            if mk not in folded:
                folded.append(mk)
    if folded:
        baseline_through = max(folded, key=month_tuple)

    # Help thang dang chay.
    month_help = {key: 0 for key in help_log["names"]}
    for day_str, amounts in help_log["days"].items():
        if day_str[3:] == cur_month:
            for key, val in amounts.items():
                if key in month_help:
                    month_help[key] += val

    rows = []
    for key, name in help_log["names"].items():
        group = kpi["people"].get(key, {}).get("group", "")
        cumulative = baseline.get(key, 0) + month_help.get(key, 0)
        rows.append({
            "key": key,
            "name": name,
            "group": group,
            "month_help": month_help.get(key, 0),
            "cumulative": cumulative,
        })
    rows.sort(key=lambda r: -r["cumulative"])

    lines = [
        f"<@{KNOWLEDGE_BOT_ID}> cập nhật số Help của đội ngũ STAFF TEAM đến hết {date_str}:"
    ]
    for r in rows:
        label = GROUP_LABEL.get(r["group"], r["group"])
        lines.append(
            f"- {r['name']} ({label}): Help tháng {cur_month} là {r['month_help']}, "
            f"Help tích lũy từ trước đến nay là {r['cumulative']}."
        )
    content = "\n".join(lines)

    result = {
        "date": date_str,
        "month": cur_month,
        "rows": rows,
        "content": content,
        "posted": False,
        "already_posted": False,
    }

    if args.dry_run:
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    # Chong dang trung: da co bai cua ngay nay do STAFF BOT dang thi bo qua.
    status, msgs = discord_api.call(
        "GET", f"/channels/{CHANNEL_ID}/messages?limit=10")
    if status == 200 and not args.force:
        for m in msgs:
            if (m.get("author", {}).get("id") == STAFF_BOT_ID
                    and f"đến hết {date_str}" in (m.get("content") or "")):
                result["already_posted"] = True
                print(json.dumps(result, ensure_ascii=False, indent=2))
                return

    status, data = discord_api.call(
        "POST", f"/channels/{CHANNEL_ID}/messages", {"content": content})
    if status not in (200, 201):
        result["error"] = f"HTTP {status}: {str(data)[:300]}"
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1)
    result["posted"] = True
    result["message_id"] = data.get("id")

    # Luu baseline da dong so (chi khi dang thanh cong).
    cum["baseline"] = baseline
    cum["baseline_through"] = baseline_through
    json.dump(cum, open(CUMULATIVE_PATH, "w"), ensure_ascii=False, indent=2)

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
