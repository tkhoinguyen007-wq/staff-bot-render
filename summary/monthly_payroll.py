#!/usr/bin/env python3
"""Bang luong thang STAFF TEAM (Bo chot 15/12/2026).

Chay dau thang sau (sau luot tong ket 00:00 cuoi thang) de so lieu du ca
thang. Nguoi da nghi viec khong co trong help_log_state nen tu dong bi loai.
Xuat file Excel cong thuc song + JSON tom tat.

Luat luong:
- Co ban theo role: Thuc Tap 200k, Helper 600k, Support 1.200k,
  Community Advisors 1.500k, Senior Advisors 1.600k, Chief Advisors 1.700k.
- Guong Mau +300k: giu role + lam du ngay cua thang + khong nghi phep +
  khong vi pham trong thang.
- Huan Chuong +450k: giu role + 3 thang lien tiep (thang nay va 2 thang
  truoc) khong vi pham.
- Thuong nang suat: ngay cong >= 20 thi (ngay cong / so ngay cua thang)
  x 200.000.
- Khau tru: 1 Kiem Diem -500k, 1 Canh Cao -200k (luat thang 11/2026).
Ngay cong dem tu don tong ket trong help_log_state.json.
Vi pham doc tu kenh xu-phat-helper-advisor; nghi phep tu kenh don-nghi-phep.
"""
import argparse
import calendar
import json
import os
import re
import sys
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, "/home/hatch/workspace/discord-help-bot")
sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")
import daily_summary as ds  # noqa: E402
import discord_api  # noqa: E402

BASE = "/home/hatch/workspace/discord-help-bot"
OUT_DIR = "/home/hatch/workspace/goals/discord-goods-entry-bot/files"
GUILD_ID = "839068579558457354"
LEAVE_CHANNEL = "885480523084996668"
PUNISH_CHANNEL = "1362969928856109171"

# role id -> (ten chuc vu, luong co ban), uu tien tu cao xuong thap
TIERS = [
    ("851098867399524363", "Chief Advisors", 1700000),
    ("851098647285202974", "Senior Advisors", 1600000),
    ("839069014054666253", "Community Advisors", 1500000),
    ("1058733516990459934", "Support", 1200000),
    ("839069306284146728", "Helper", 600000),
    ("965106785088315463", "Thực Tập", 200000),
]
# Thang chuc giua thang: thang thang chuc tinh bac cu, bac moi tu thang sau
# (Bo chot 31/12/2026). Khoa theo thang luong MM/YYYY -> ten -> (bac cu, luong).
PROMOTION_OVERRIDES = {
    "12/2026": {
        "BuiKhoi Nguyen": ("Helper", 600000),
        "Vo Quang Tien": ("Helper", 600000),
        "Wiliam Tuong": ("Helper", 600000),
        "Luon Dung": ("Support", 1200000),
    },
}
GUONG_MAU_ROLE = "1248626559674224702"
HUAN_CHUONG_ROLE = "1248626679237185597"
PENALTY_ROLES = {
    "884710130413895711": ("Kiểm Điểm", 500000),
    "938413914423693313": ("Cảnh Cáo", 200000),
    "1251580062449402017": ("Kỷ Luật STAFF", 0),
}


def month_range(month, year):
    first = date(year, month, 1)
    last = date(year, month, calendar.monthrange(year, month)[1])
    return first, last


def shift_month(month, year, delta):
    idx = (year * 12 + (month - 1)) + delta
    return idx % 12 + 1, idx // 12


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--month", help="MM/YYYY, mac dinh thang truoc gio VN")
    ap.add_argument("--out", help="duong dan file xlsx")
    args = ap.parse_args()

    if args.month:
        mm, yyyy = args.month.split("/")
        month, year = int(mm), int(yyyy)
    else:
        today = datetime.now(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        month, year = shift_month(today.month, today.year, -1)
    first, last = month_range(month, year)
    days_in_month = last.day
    month_str = f"{month:02d}/{year}"

    help_log = json.load(open(os.path.join(BASE, "help_log_state.json")))
    kpi = json.load(open(os.path.join(BASE, "kpi_state.json")))
    names = help_log["names"]  # key -> ten day du, chi doi hien tai
    cmap = {k: k for k in names}
    for alias, real in ds.NAME_ALIASES.items():
        cmap[alias] = ds.canon_key(real)

    # --- Thanh vien Discord: role luong + danh hieu, khop theo nick ---
    status, members = discord_api.call(
        "GET", f"/guilds/{GUILD_ID}/members?limit=1000")
    if status != 200:
        raise RuntimeError(f"members loi {status}")
    member_by_key = {}
    member_key_by_uid = {}
    for m in members:
        nick = m.get("nick") or m["user"].get("global_name") or m["user"]["username"]
        clean_key = ds.canon_key(ds.clean_name(nick))
        nick_key = ds.canon_key(nick)
        for key in names:
            if key == clean_key or key in nick_key:
                member_by_key[key] = m
                member_key_by_uid[m["user"]["id"]] = key
                break

    # --- Ngay cong tu don tong ket ---
    workdays = {k: 0 for k in names}
    for day_str, amounts in help_log["days"].items():
        if day_str[3:] == month_str:
            for key in amounts:
                if key in workdays:
                    workdays[key] += 1

    # --- Ngay nghi phep trong thang ---
    leave_days = {k: set() for k in names}
    for m in ds.fetch_messages(LEAVE_CHANNEL, max_pages=10):
        content = m.get("content") or ""
        if "Đơn Nghỉ Phép" not in content:
            continue
        name_m = ds.LEAVE_NAME_RE.search(content)
        start_m = ds.LEAVE_START_RE.search(content)
        if not name_m or not start_m:
            continue
        try:
            d1 = date(int(start_m.group(3)), int(start_m.group(2)),
                      int(start_m.group(1)))
            ret_m = ds.LEAVE_RETURN_RE.search(content)
            d2 = (date(int(ret_m.group(3)), int(ret_m.group(2)),
                       int(ret_m.group(1))) if ret_m
                  else d1 + timedelta(days=1))
        except ValueError:
            continue
        key = ds.fuzzy_resolve_key(
            ds.canon_key(name_m.group(1).strip().strip("*")), cmap)
        if key not in leave_days:
            continue
        d = max(d1, first)
        while d < min(d2, last + timedelta(days=1)):
            leave_days[key].add(d)
            d += timedelta(days=1)
    manual = ds.load_manual_leave()
    for day_str, who in manual.items():
        if day_str[3:] == month_str:
            for raw in who:
                key = ds.fuzzy_resolve_key(ds.canon_key(raw), cmap)
                if key in leave_days:
                    dd, mm2, yy = day_str.split("/")
                    leave_days[key].add(date(int(yy), int(mm2), int(dd)))

    # --- Vi pham: thang nay + 2 thang truoc (dieu kien Huan Chuong) ---
    win_first = month_range(*shift_month(month, year, -2))[0]
    violations = {k: [] for k in names}  # (ngay, loai, khau tru)
    unknown_violations = []
    for m in ds.fetch_messages(PUNISH_CHANNEL, max_pages=10):
        content = m.get("content") or ""
        if "Thông Báo Xử Phạt" not in content:
            continue
        ts = datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00"))
        vday = ts.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).date()
        if not (win_first <= vday <= last):
            continue
        uid_m = re.search(r"Tên:\s*<@!?(\d+)>", content)
        pen_m = re.search(r"Hình [Pp]hạt\s*:\s*<@&(\d+)>", content)
        pen_name, pen_amount = PENALTY_ROLES.get(
            pen_m.group(1) if pen_m else "", ("Không rõ hình phạt", 0))
        key = member_key_by_uid.get(uid_m.group(1)) if uid_m else None
        entry = (vday, pen_name, pen_amount)
        if key in violations:
            violations[key].append(entry)
        elif vday >= first:
            # Chi bao vi pham thang nay khong khop nguoi (anh huong khau tru);
            # thang truoc cua nguoi da nghi viec thi bo qua.
            unknown_violations.append(
                {"date": vday.strftime("%d/%m/%Y"), "penalty": pen_name,
                 "user_id": uid_m.group(1) if uid_m else None})

    # --- Tinh luong tung nguoi ---
    rows = []
    flags = []
    for key, name in names.items():
        member = member_by_key.get(key)
        roles = set(member.get("roles", [])) if member else set()
        tier_name, base_salary = "Không rõ role", 0
        for role_id, tname, amount in TIERS:
            if role_id in roles:
                tier_name, base_salary = tname, amount
                break
        if not member:
            flags.append(f"{name}: không khớp được tài khoản Discord để đọc role.")
        elif base_salary == 0:
            flags.append(f"{name}: không giữ role STAFF nào, lương cơ bản để 0.")

        wd = workdays[key]
        lv = len(leave_days[key])
        v_month = [v for v in violations[key] if v[0] >= first]
        kd = sum(1 for v in v_month if v[1] == "Kiểm Điểm")
        cc = sum(1 for v in v_month if v[1] == "Cảnh Cáo")
        other_pen = [v for v in v_month if v[1] not in ("Kiểm Điểm", "Cảnh Cáo")]
        for v in other_pen:
            flags.append(
                f"{name}: {v[1]} ngày {v[0].strftime('%d/%m/%Y')} "
                f"chưa có mức khấu trừ, đang để 0.")

        notes = []
        override = PROMOTION_OVERRIDES.get(month_str, {}).get(name)
        if override:
            notes.append(
                f"Thăng chức giữa tháng {month_str}: lương cơ bản tính bậc cũ "
                f"{override[0]} {override[1]:,} theo chốt của Bo, "
                f"bậc mới {tier_name} áp dụng từ tháng sau.")
            tier_name, base_salary = override
        # Guong Mau
        gm_bonus = 0
        gm_ok = (wd == days_in_month and lv == 0 and not v_month)
        if GUONG_MAU_ROLE in roles:
            if gm_ok:
                gm_bonus = 300000
            else:
                reasons = []
                if wd != days_in_month:
                    reasons.append(f"làm {wd}/{days_in_month} ngày")
                if lv:
                    reasons.append(f"nghỉ phép {lv} ngày")
                if v_month:
                    reasons.append("có vi phạm trong tháng")
                notes.append("Giữ role Gương Mẫu nhưng chưa đủ điều kiện: "
                             + ", ".join(reasons) + ".")
        elif gm_ok:
            notes.append("Đủ điều kiện xét Gương Mẫu tháng này nhưng chưa giữ role.")

        # Huan Chuong
        hc_bonus = 0
        clean_3m = not violations[key]
        if HUAN_CHUONG_ROLE in roles:
            if clean_3m:
                hc_bonus = 450000
            else:
                vtxt = "; ".join(
                    f"{v[1]} {v[0].strftime('%d/%m/%Y')}" for v in violations[key])
                notes.append(f"Giữ role Huân Chương nhưng có vi phạm trong 3 tháng: {vtxt}.")
        elif clean_3m and tier_name in ("Support", "Helper"):
            notes.append("Không vi phạm 3 tháng, đủ điều kiện xét Huân Chương nhưng chưa giữ role.")

        if (gm_bonus or hc_bonus) and tier_name not in ("Support", "Helper"):
            notes.append("Danh hiệu theo văn bản chỉ áp dụng Support/Helper; "
                         "vẫn cộng như các tháng trước, Bo kiểm tra lại.")

        productivity = round(wd / days_in_month * 200000) if wd >= 20 else 0
        deduction = kd * 500000 + cc * 200000
        net = base_salary + gm_bonus + hc_bonus + productivity - deduction
        rows.append({
            "key": key, "name": name, "tier": tier_name,
            "base": base_salary, "guong_mau": gm_bonus,
            "huan_chuong": hc_bonus, "workdays": wd, "leave_days": lv,
            "productivity": productivity, "kiem_diem": kd, "canh_cao": cc,
            "deduction": deduction, "net": net, "note": " ".join(notes),
        })

    tier_order = {t[1]: i for i, t in enumerate(TIERS)}
    rows.sort(key=lambda r: (tier_order.get(r["tier"], 99), -r["net"]))
    total = sum(r["net"] for r in rows)
    if unknown_violations:
        flags.append(f"Có {len(unknown_violations)} thông báo xử phạt trong "
                     f"3 tháng không khớp người trong đội hiện tại "
                     f"(có thể đã nghỉ việc): {unknown_violations}")

    # --- Excel cong thuc song ---
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    ws = wb.active
    ws.title = f"Lương {month:02d}-{year}"
    ws.merge_cells("A1:M1")
    ws["A1"] = f"BẢNG LƯƠNG STAFF TEAM — THÁNG {month_str}"
    ws["A1"].font = Font(bold=True, size=14)
    ws["A1"].alignment = Alignment(horizontal="center")
    ws.merge_cells("A2:M2")
    ws["A2"] = (f"Ngày công đếm từ đơn tổng kết; thưởng năng suất khi ngày công "
                f">= 20: (ngày công/{days_in_month}) x 200.000; "
                f"Kiểm Điểm -500.000, Cảnh Cáo -200.000.")
    ws["A2"].alignment = Alignment(horizontal="center")

    headers = ["STT", "Tên", "Chức vụ", "Lương cơ bản", "Gương Mẫu",
               "Huân Chương", "Ngày công", "Thưởng năng suất", "Kiểm Điểm",
               "Cảnh Cáo", "Khấu trừ", "Thực lĩnh", "Ghi chú"]
    thin = Side(style="thin", color="B0B0B0")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)
    for col, h in enumerate(headers, 1):
        c = ws.cell(row=3, column=col, value=h)
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="4472C4")
        c.alignment = Alignment(horizontal="center", wrap_text=True)
        c.border = border

    money = '#,##0'
    r0 = 4
    for i, r in enumerate(rows):
        row = r0 + i
        ws.cell(row=row, column=1, value=i + 1)
        ws.cell(row=row, column=2, value=r["name"])
        ws.cell(row=row, column=3, value=r["tier"])
        ws.cell(row=row, column=4, value=r["base"])
        ws.cell(row=row, column=5, value=r["guong_mau"])
        ws.cell(row=row, column=6, value=r["huan_chuong"])
        ws.cell(row=row, column=7, value=r["workdays"])
        ws.cell(row=row, column=8,
                value=f"=IF(G{row}>=20,ROUND(G{row}/{days_in_month}*200000,0),0)")
        ws.cell(row=row, column=9, value=r["kiem_diem"])
        ws.cell(row=row, column=10, value=r["canh_cao"])
        ws.cell(row=row, column=11, value=f"=I{row}*500000+J{row}*200000")
        ws.cell(row=row, column=12,
                value=f"=D{row}+E{row}+F{row}+H{row}-K{row}")
        ws.cell(row=row, column=13, value=r["note"])
        for col in range(1, 14):
            c = ws.cell(row=row, column=col)
            c.border = border
            if col in (4, 5, 6, 8, 11, 12):
                c.number_format = money
            if col in (1, 7, 9, 10):
                c.alignment = Alignment(horizontal="center")
            if col == 13:
                c.alignment = Alignment(wrap_text=True, vertical="top")

    trow = r0 + len(rows)
    ws.cell(row=trow, column=2, value="TỔNG").font = Font(bold=True)
    for col in (4, 5, 6, 8, 11, 12):
        letter = get_column_letter(col)
        c = ws.cell(row=trow, column=col,
                    value=f"=SUM({letter}{r0}:{letter}{trow - 1})")
        c.font = Font(bold=True)
        c.number_format = money
        c.border = border

    widths = [5, 20, 19, 14, 12, 13, 10, 16, 10, 10, 12, 14, 52]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    for i in range(len(rows)):
        ws.row_dimensions[r0 + i].height = 30

    note_row = trow + 2
    ws.cell(row=note_row, column=2,
            value="Điểm cần Bo kiểm tra:").font = Font(bold=True)
    for f in flags:
        note_row += 1
        ws.merge_cells(start_row=note_row, start_column=2,
                       end_row=note_row, end_column=13)
        c = ws.cell(row=note_row, column=2, value="- " + f)
        c.alignment = Alignment(wrap_text=True, vertical="top")
        ws.row_dimensions[note_row].height = 28

    out = args.out or os.path.join(
        OUT_DIR, f"Bang-luong-STAFF-thang-{month:02d}-{year}.xlsx")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    wb.save(out)

    print(json.dumps({
        "month": month_str, "days_in_month": days_in_month, "file": out,
        "total_net": total, "rows": rows, "flags": flags,
    }, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
