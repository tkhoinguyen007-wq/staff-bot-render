#!/usr/bin/env python3
"""Ghi nhan Warning (nghi khong phep) va gioi han nghi 12 buoi/thang cho STAFF TEAM.

Bo yeu cau 28/12/2026: thanh vien STAFF bi Warning trong tong ket diem danh
thi danh dau/ghi nhan bang mot tin dang vao kenh system-ai STAFF
(cap-nhat-kien-thuc-ai, id 1572937441453539338); moi thanh vien STAFF nghi
co phep khong qua 12 buoi/thang (Bo lam ro 28/12/2026: 12 ngay la nghi co
phep; nghi khong phep ghi nhan rieng de xu phat rieng, khong tinh vao 12).
Chi ghi nhan/canh bao: khong doi phan loai Safe/Warning, KPI hay luong.

Mo rong TAXI COMPANY (Bo yeu cau 28/12/2026, --server taxi): dem nghi phep
va khong lam viec/nghi khong phep theo thang, dang tin ghi nhan vao system-ai
TAXI (id 1584226450159046787) khi co nguoi khong lam viec. TAXI chua chot gioi
han 12 ngay nen khong co/flag gioi han nao, chi hien so dem. State rieng
warn_leave_state_taxi.json, hai server tach biet hoan toan. Ban Lanh Dao TAXI
mien diem danh nen khong bao gio nam trong danh sach truyen vao (truong
leave/not_worked cua taxi_summary.py finalize da loai ho).

Dem theo thang lich, rieng tung nguoi: nghi co phep (Safe, tinh vao gioi han
12) va nghi khong phep (Warning, dem rieng). Bat dau dem tu ngay tong ket
28/12/2026; thang 12/2026 chi
tinh tu 28/12 (partial), khong hoi to cac ngay truoc do.

Chay trong luot tong ket 00:00, sau khi bang diem danh STAFF (buoc 1) da dang:
  python3 warn_leave.py --date dd/mm/yyyy --safe "Ten A;Ten B" --warning "Ten C"
--safe/--warning la danh sach ten hien thi (truong safe/missing cua JSON buoc 1),
ngan cach bang dau ; (rong thi de "" hoac bo qua).

Idempotent theo ngay tong ket: ngay da ghi trong warn_leave_state.json thi tra
already_done=true, khong cong lai, khong dang lai. Chi luu state sau khi dang
tin thanh cong (neu can dang); dang loi thi state khong doi de dem sau chay lai.
Khong co Warning va khong ai dat/vuot 12 buoi thi khong dang gi them.
"""
import argparse
import copy
import json
import os
import shutil
import sys
from datetime import date

sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")

BASE = "/home/hatch/workspace/discord-help-bot"
CHANNEL_ID = "1572937441453539338"  # system-ai STAFF (cap-nhat-kien-thuc-ai)
LIMIT_PER_MONTH = 12
START_DATE = date(2026, 12, 28)  # ngay tong ket dau tien duoc dem

SERVERS = {
    "staff": {
        "channel_id": CHANNEL_ID,
        "state_path": os.path.join(BASE, "warn_leave_state.json"),
        "limit_per_month": LIMIT_PER_MONTH,  # chi tinh nghi co phep
        "start_date": date(2026, 12, 28),
    },
    "taxi": {
        "channel_id": "1584226450159046787",  # system-ai TAXI COMPANY
        "state_path": os.path.join(BASE, "warn_leave_state_taxi.json"),
        "limit_per_month": None,  # TAXI chua chot gioi han, chi ghi nhan so dem
        "start_date": date(2026, 12, 28),
    },
    "fdsa": {
        "channel_id": "1587515660206874744",  # system-ai FDSA
        "state_path": os.path.join(BASE, "warn_leave_state_fdsa.json"),
        "limit_per_month": None,  # FDSA chua chot gioi han, chi ghi nhan so dem
        "start_date": date(2026, 12, 29),
    },
}


def default_state(server="staff"):
    cfg = SERVERS[server]
    if server == "fdsa":
        note = ("Dem nghi phep va khong lam viec/nghi khong phep (ghi nhan rieng de xu "
                "phat) cua FDSA theo thang lich; chua co gioi han 12 ngay. Bat dau tu "
                "ngay tong ket 29/12/2026; thang 12/2026 chi tinh tu 29/12/2026 "
                "(partial), khong hoi to. Dang moi dem ke ca khong ai khong lam viec.")
    elif server == "taxi":
        note = ("Dem nghi phep va khong lam viec/nghi khong phep (ghi nhan rieng de xu "
                "phat) cua TAXI COMPANY theo thang lich; chua co gioi han 12 ngay. Bat "
                "dau tu ngay tong ket 28/12/2026; thang 12/2026 chi tinh tu 28/12/2026 "
                "(partial), khong hoi to. Ban Lanh Dao mien diem danh, khong dem.")
    else:
        note = ("Dem nghi co phep (Safe, gioi han 12 buoi/thang/nguoi) va nghi khong phep "
                "(Warning, ghi nhan rieng de xu phat, khong tinh vao 12) cua STAFF TEAM "
                "theo thang lich. Bat dau tu ngay tong ket "
                "28/12/2026; thang 12/2026 chi tinh tu 28/12/2026 (partial), khong hoi to.")
    return {
        "note": note,
        "server": server,
        "limit_per_month": cfg["limit_per_month"],
        "channel_id": cfg["channel_id"],
        "months": {},
        "recorded_dates": {},
    }


def load_state(path, server="staff"):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default_state(server)


def save_state(path, state):
    if os.path.exists(path):
        backup_dir = os.path.join(os.path.dirname(os.path.abspath(path)), "backups")
        os.makedirs(backup_dir, exist_ok=True)
        stamp = date.today().strftime("%Y%m%d")
        shutil.copy2(path, os.path.join(
            backup_dir, f"{os.path.basename(path)}.{stamp}.bak"))
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, path)


def parse_names(raw):
    if not raw:
        return []
    return [n.strip() for n in raw.split(";") if n.strip()]


def build_message(date_str, month_key, warning, counts, flagged, server="staff"):
    if server == "fdsa":
        lines = ["⚠️ **Ghi nhận không làm việc / nghỉ không phép — FDSA**",
                 f"• Ngày tổng kết: {date_str}"]
        lines.append("🔴 **Không làm việc:**" if warning
                     else "🔴 **Không làm việc:** Không có ai")
        for name in warning:
            c = counts[name]
            lines.append(
                f"• {name}: nghỉ không phép {c['warning']} buổi trong tháng {month_key} "
                f"(ghi nhận xử phạt riêng); nghỉ phép {c['safe']} buổi trong tháng."
            )
        if month_key == "12/2026":
            lines.append("(Số liệu tháng 12/2026 tính từ ngày tổng kết 29/12/2026.)")
        return "\n".join(lines)
    if server == "taxi":
        lines = ["⚠️ **Ghi nhận không làm việc / nghỉ không phép — TAXI COMPANY**",
                 f"• Ngày tổng kết: {date_str}"]
        for name in warning:
            c = counts[name]
            lines.append(
                f"• {name}: nghỉ không phép {c['warning']} buổi trong tháng {month_key} "
                f"(ghi nhận xử phạt riêng); nghỉ phép {c['safe']} buổi trong tháng."
            )
        if month_key == "12/2026":
            lines.append("(Số liệu tháng 12/2026 tính từ ngày tổng kết 28/12/2026.)")
        return "\n".join(lines)
    lines = []
    if warning or not flagged:
        lines.append("⚠️ **Ghi nhận không làm việc / nghỉ không phép — STAFF TEAM**")
    else:
        lines.append("🚨 **Cảnh báo giới hạn nghỉ phép — STAFF TEAM**")
    lines.append(f"• Ngày tổng kết: {date_str}")
    if warning:
        lines.append("🔴 **Không làm việc:**")
    elif not flagged:
        lines.append("🔴 **Không làm việc:** Không có ai")
    for name in warning:
        c = counts[name]
        lines.append(
            f"• {name}: nghỉ không phép {c['warning']} buổi trong tháng {month_key} "
            f"(ghi nhận xử phạt riêng, không tính vào giới hạn nghỉ phép); "
            f"nghỉ có phép {c['safe']}/{LIMIT_PER_MONTH} buổi."
        )
    if flagged:
        lines.append(f"🚨 **Đạt/vượt giới hạn {LIMIT_PER_MONTH} buổi nghỉ có phép/tháng:**")
        for name in flagged:
            c = counts[name]
            lines.append(
                f"• {name}: nghỉ có phép {c['safe']}/{LIMIT_PER_MONTH} buổi "
                f"trong tháng {month_key}; nghỉ không phép {c['warning']} buổi "
                f"(ghi nhận xử phạt riêng)."
            )
    if month_key == "12/2026":
        lines.append("(Số liệu tháng 12/2026 tính từ ngày tổng kết 28/12/2026.)")
    return "\n".join(lines)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", required=True, help="ngay tong ket dd/mm/yyyy")
    ap.add_argument("--server", choices=["staff", "taxi", "fdsa"], default="staff",
                    help="staff (mac dinh), taxi hoac fdsa; state va kenh rieng tung server")
    ap.add_argument("--safe", default="", help="ten nghi co phep/nghi phep, ngan cach bang ;")
    ap.add_argument("--warning", default="",
                    help="ten bi Warning (STAFF) / khong lam viec (TAXI), ngan cach bang ;")
    ap.add_argument("--state", default=None,
                    help="duong dan file state (mac dinh theo --server)")
    ap.add_argument("--dry-run", action="store_true",
                    help="chi tinh va in ket qua, khong luu state, khong dang Discord")
    args = ap.parse_args()
    cfg = SERVERS[args.server]
    state_path = args.state or cfg["state_path"]

    dd, mm, yyyy = args.date.split("/")
    target = date(int(yyyy), int(mm), int(dd))
    date_str = target.strftime("%d/%m/%Y")
    month_key = target.strftime("%m/%Y")
    safe = parse_names(args.safe)
    warning = parse_names(args.warning)

    result = {
        "server": args.server,
        "date": date_str,
        "month": month_key,
        "safe": safe,
        "warning": warning,
        "already_done": False,
        "should_post": False,
        "posted": False,
        "message_id": None,
        "flagged": [],
        "counts": {},
        "message": None,
    }

    start_date = cfg.get("start_date", START_DATE)
    if target < start_date:
        result["error"] = (f"Ngay tong ket truoc {start_date.strftime('%d/%m/%Y')}: "
                           "tinh nang bat dau dem tu ngay do, khong hoi to.")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        sys.exit(1)

    state = load_state(state_path, args.server)
    if date_str in state.get("recorded_dates", {}):
        rec = state["recorded_dates"][date_str]
        result["already_done"] = True
        result["posted"] = bool(rec.get("posted"))
        result["message_id"] = rec.get("message_id")
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    new_state = copy.deepcopy(state)
    month = new_state.setdefault("months", {}).setdefault(month_key, {})
    for name in safe:
        month.setdefault(name, {"safe": 0, "warning": 0})["safe"] += 1
    for name in warning:
        month.setdefault(name, {"safe": 0, "warning": 0})["warning"] += 1

    counts = {}
    for name in safe + warning:
        c = month[name]
        counts[name] = {"safe": c["safe"], "warning": c["warning"],
                        "total": c["safe"] + c["warning"]}
    # STAFF: gioi han 12 chi tinh nghi co phep (Safe); Warning dem rieng de xu phat.
    # TAXI: chua chot gioi han nen khong flagged bao gio, chi dang khi co khong lam viec.
    if args.server == "staff":
        flagged = [name for name in safe + warning
                   if counts[name]["safe"] >= LIMIT_PER_MONTH]
    else:
        flagged = []
    result["counts"] = counts
    result["flagged"] = flagged
    # STAFF: dang moi dem ke ca khong ai khong lam viec (Bo yeu cau 29/12/2026).
    result["should_post"] = bool(args.server in ("staff", "fdsa") or warning or flagged)
    if result["should_post"]:
        result["message"] = build_message(date_str, month_key, warning, counts,
                                          flagged, args.server)

    if args.dry_run:
        result["dry_run"] = True
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    if result["should_post"]:
        import discord_api  # chi import khi that su dang
        status, data = discord_api.call(
            "POST", f"/channels/{cfg['channel_id']}/messages",
            {"content": result["message"]})
        if status not in (200, 201):
            result["error"] = f"HTTP {status}: {str(data)[:300]}"
            print(json.dumps(result, ensure_ascii=False, indent=2))
            sys.exit(1)
        result["posted"] = True
        result["message_id"] = data.get("id")

    new_state.setdefault("recorded_dates", {})[date_str] = {
        "safe": safe,
        "warning": warning,
        "flagged": flagged,
        "posted": result["posted"],
        "message_id": result["message_id"],
    }
    save_state(state_path, new_state)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
