#!/usr/bin/env python3
"""Tong ket diem danh + KPI TAXI COMPANY (server thu hai), chay trong luot 00:00.

Hai buoc:
  collect  : doc don diem danh / tang ca / nghi phep cua ngay tong ket,
             tai anh bat dau + ket thuc ve /tmp, in manifest JSON.
             Agent doc anh, ghi gio vao file times JSON.
  finalize : nhan times JSON, tinh phut lam viec (>=35 phut = co lam viec),
             dang bang diem danh kem banner, cong 1 ngay KPI cho nguoi co
             lam viec, dang bang KPI kem banner.

Trang thai: taxi_kpi_state.json (so ngay KPI tich luy theo rank),
taxi_log_state.json (lich su tung ngay, chong dang trung).
"""
import argparse
import difflib
import hashlib
import json
import os
import re
import sys
import unicodedata
import urllib.request
from datetime import datetime, timedelta, timezone

sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")
import discord_api

BASE = os.path.dirname(os.path.abspath(__file__))
VN = timezone(timedelta(hours=7))
GUILD = "1279343270790565898"
CH_ATTENDANCE = "1581270855680532532"   # diem-danh-lam-viec
CH_OVERTIME = "1583659326583873738"     # diem-danh-tang-ca
CH_LEAVE = "1581281597775155293"        # don-xin-nghi-phep
CH_ROSTER = "1581213459268374718"       # danh-sach-nhan-vien
CH_KPI = "1581279140961587380"          # kpi-taxi
CH_RESIGN = "1581281807171719301"       # don-xin-nghi-viec
BANNER = os.path.join(BASE, "assets", "taxi_banner.png")
KPI_STATE = os.path.join(BASE, "taxi_kpi_state.json")
LOG_STATE = os.path.join(BASE, "taxi_log_state.json")
PENDING_KPI = os.path.join(BASE, "taxi_pending_kpi.json")
KPI_EXCLUSIONS = os.path.join(BASE, "taxi_kpi_exclusions.json")
MECHANISM_CONFIG_PATH = os.path.join(BASE, "mechanism_config.json")


def _load_mechanism_config():
    """Co che TAXI tu mechanism_config.json (bot ghi qua system-ai, luot
    00:00 keo config.json tu GitHub ve); chua co file/loi thi mac dinh
    35 phut, chu ky BOT TAXI."""
    min_minutes, signature = 35, "BOT TAXI"
    try:
        with open(MECHANISM_CONFIG_PATH, encoding="utf-8") as f:
            raw = json.load(f) or {}
        value = raw.get("taxi_min_minutes")
        if isinstance(value, int) and 1 <= value <= 1440:
            min_minutes = value
        sig = raw.get("taxi_signature")
        if isinstance(sig, str) and sig.strip() and len(sig) <= 50:
            signature = sig.strip()
    except (OSError, ValueError, AttributeError):
        pass
    return min_minutes, signature


MIN_MINUTES, TAXI_SIGNATURE = _load_mechanism_config()

RANK_ROLES = {
    "1539656889762324480": 10, "1379132933918425228": 9,
    "1379132833104138376": 8, "1279365043904839720": 7,
    "1379132772555292852": 6, "1279365239820783626": 5,
    "1279365386252587089": 4, "1581236501105213520": 3,
    "1279369830247567381": 2, "1581185182361190410": 1,
    "1581235489304739980": 0,
}


def norm(name):
    s = unicodedata.normalize("NFD", name or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())


def match_person(name, people):
    """people: list of dicts with 'name'. Tra ve dict khop nhat hoac None."""
    n = norm(name)
    for p in people:
        if norm(p["name"]) == n:
            return p
    best, best_r, second_r = None, 0.0, 0.0
    for p in people:
        r = difflib.SequenceMatcher(None, n, norm(p["name"])).ratio()
        if r > best_r:
            best, second_r, best_r = p, best_r, r
        elif r > second_r:
            second_r = r
    if best and best_r >= 0.80 and best_r - second_r >= 0.05:
        return best
    return None


def fetch_messages(channel, limit=100):
    st, msgs = discord_api.call("GET", f"/channels/{channel}/messages?limit={limit}")
    if st != 200:
        raise RuntimeError(f"GET messages {channel} -> {st}")
    return msgs


def msg_date_vn(m):
    return datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).astimezone(VN).date()


def parse_field(content, labels):
    for lab in labels:
        m = re.search(rf"{lab}\s*:\s*(.+)", content or "", re.IGNORECASE)
        if m:
            return m.group(1).strip().strip("*").strip()
    return None


def parse_roster():
    msgs = fetch_messages(CH_ROSTER, 5)
    for m in msgs:
        if "DANH SÁCH THÀNH VIÊN" in (m.get("content") or ""):
            people, rank = [], None
            for line in m["content"].splitlines():
                line = line.strip()
                rm = re.search(r"<@&(\d+)>", line)
                if rm and rm.group(1) in RANK_ROLES:
                    rank = RANK_ROLES[rm.group(1)]
                    continue
                if rank is not None and line and not line.startswith(("**", "TỔNG", "SỐ LƯỢNG", "KÝ TÊN")):
                    name = line[2:].strip() if line.startswith("- ") else line
                    if name and norm(name) != "note" and "<@&" not in name:
                        people.append({"name": name, "rank": rank})
            return people
    return []


def parse_leave(target):
    out = []
    for m in fetch_messages(CH_LEAVE, 50):
        c = m.get("content") or ""
        if "nghỉ phép" not in c.lower() or "Tên" not in c:
            continue
        name = parse_field(c, [r"-?\s*Tên"])
        start = parse_field(c, [r"Ngày bắt đầu nghỉ", r"Thời gian bắt đầu nghỉ"])
        back = parse_field(c, [r"Ngày làm việc lại", r"Ngày dự kiến trở lại làm việc",
                               r"Ngày trở lại làm", r"Ngày quay lại làm"])
        def pd(s):
            mm = re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", s or "")
            if not mm:
                return None
            year = int(mm.group(3)) if mm.group(3) else target.year
            return datetime(year, int(mm.group(2)), int(mm.group(1))).date()
        s, b = pd(start), pd(back)
        if name and s and s <= target and (b is None or target < b):
            out.append({"name": name, "from": str(s), "back": str(b) if b else None})
    try:
        manual = json.load(open(os.path.join(BASE, "taxi_manual_leave.json")))
    except Exception:
        manual = []
    cancelled = set()
    for e in manual:
        if e.get("cancel_from"):
            cf = datetime.strptime(e["cancel_from"], "%Y-%m-%d").date()
            if cf <= target:
                cancelled.add(norm(e["name"]))
            continue
        s = datetime.strptime(e["from"], "%Y-%m-%d").date()
        b = datetime.strptime(e["back"], "%Y-%m-%d").date() if e.get("back") else None
        if s <= target and (b is None or target < b):
            out.append({"name": e["name"], "from": str(s), "back": str(b) if b else None})
    if cancelled:
        out = [e for e in out if norm(e["name"]) not in cancelled]
    return out


def parse_resignations():
    """Don nghi viec da co tin duyet sau don. Tra ve [{name, approved_date}]."""
    msgs = fetch_messages(CH_RESIGN, 50)
    msgs = list(reversed(msgs))  # cu -> moi
    out, pending = [], None
    for m in msgs:
        c = m.get("content") or ""
        if "nghỉ việc" in c.lower() and ("Tên" in c):
            name = parse_field(c, [r"Tên Taxi", r"-?\s*Tên"])
            clean = re.sub(r"<@!?\d+>", "", name or "").strip()
            if clean:
                pending = clean
            continue
        if pending and "duyệt" in c.lower():
            out.append({"name": pending, "approved_date": str(msg_date_vn(m))})
            pending = None
    return out


def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=60).read()
    with open(path, "wb") as f:
        f.write(data)
    return hashlib.sha256(data).hexdigest()


def fetch_until(channel, target):
    msgs, before = [], None
    while True:
        path = f"/channels/{channel}/messages?limit=100" + (f"&before={before}" if before else "")
        st, batch = discord_api.call("GET", path)
        if st != 200 or not batch:
            break
        msgs += batch
        if msg_date_vn(batch[-1]) < target:
            break
        before = batch[-1]["id"]
    return msgs


def collect_forms(channel, target, kind, outdir):
    forms = []
    for m in fetch_until(channel, target):
        if msg_date_vn(m) != target:
            continue
        atts = [a for a in m.get("attachments", [])
                if (a.get("content_type") or "").startswith("image")]
        content = m.get("content") or ""
        # Bo qua bang tong ket (cua STAFF BOT hoac bang tay nhu ban 18/12 cua Son):
        # bang co anh banner nen neu khong loc se bi doc thanh don diem danh gia.
        if (m.get("author") or {}).get("id") == "1572692030079893544":
            continue
        if "Tổng kết điểm danh" in content and "Có làm việc" in content:
            continue
        name = parse_field(content, [r"-?\s*Tên"])
        if not atts:
            continue  # mau don / tin khong anh thi bo qua
        author_name = (m.get("author") or {}).get("global_name") or (m.get("author") or {}).get("username")
        clean = re.sub(r"<@!?(\d+)>", "", name or "").strip()
        if not clean:
            clean = author_name
        entry = {
            "kind": kind, "message_id": m["id"],
            "author": (m.get("author") or {}).get("global_name") or (m.get("author") or {}).get("username"),
            "form_name": clean,
            "content": content, "images": [],
        }
        for i, a in enumerate(atts):
            path = os.path.join(outdir, f"{kind}_{m['id']}_{i}.png")
            try:
                sha = download(a["url"], path)
            except Exception as e:
                entry["images"].append({"path": None, "error": str(e)})
                continue
            entry["images"].append({"path": path, "sha256": sha})
        forms.append(entry)
    forms.reverse()  # cu -> moi
    return forms


def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    return default


def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


BAN_LANH_DAO_ROLE = "1581241128244478073"

def exempt_names():
    """Bo 20/12/2026: nguoi co role Ban Lanh Dao khong liet ke diem danh."""
    try:
        st, members = discord_api.call("GET", f"/guilds/{GUILD}/members?limit=1000")
        out = []
        for m in members:
            if BAN_LANH_DAO_ROLE in m.get("roles", []):
                nick = m.get("nick") or m["user"]["username"]
                nick = re.sub(r"^[^A-Za-z]*\[[^\]]*\]\s*", "", nick).strip()
                out.append(nick)
        return out
    except Exception:
        return []


def cmd_collect(args):
    target = (datetime.now(VN).date() - timedelta(days=1)) if not args.date \
        else datetime.strptime(args.date, "%d/%m/%Y").date()
    outdir = f"/tmp/taxi_forms/{target.isoformat()}"
    os.makedirs(outdir, exist_ok=True)
    manifest = {
        "date": target.strftime("%d/%m/%Y"),
        "roster": parse_roster(),
        "leave": parse_leave(target),
        "resignations": parse_resignations(),
        "exempt": exempt_names(),
        "forms": collect_forms(CH_ATTENDANCE, target, "attendance", outdir)
                 + collect_forms(CH_OVERTIME, target, "overtime", outdir),
    }
    mpath = os.path.join(outdir, "manifest.json")
    save_json(mpath, manifest)
    print(json.dumps({"manifest": mpath, "date": manifest["date"],
                      "roster": len(manifest["roster"]),
                      "leave": manifest["leave"],
                      "forms": [{"kind": f["kind"], "form_name": f["form_name"],
                                 "images": [i["path"] for i in f["images"]]}
                                for f in manifest["forms"]]},
                     ensure_ascii=False, indent=2))


def minutes_between(start, end):
    """start/end 'HH:MM' -> phut, qua nua dem thi cong 24h."""
    def t(s):
        h, m = s.split(":")
        return int(h) * 60 + int(m)
    d = t(end) - t(start)
    return d + 1440 if d < 0 else d


def build_attendance_board(date_str, worked, not_worked, leave):
    def block(names):
        return "\n".join(names) if names else ""
    return ("**Tổng kết điểm danh\n"
            "🟢 Có làm việc:\n\n"
            f"{block(worked)}\n\n"
            "🔴 Không làm việc:\n\n"
            f"{block(not_worked)}\n\n"
            "🟡 Nghỉ phép:\n\n"
            f"{block(leave)}\n\n"
            f"• Tổng kết làm việc ngày: {date_str}\n"
            f"• Ký tên: {TAXI_SIGNATURE} **")


def build_kpi_board(state, date_str):
    lines = ["DANH SÁCH THÀNH VIÊN KPI", ""]
    people = state["people"]
    for rank in range(10, -1, -1):
        header = "[ Rank 10 >> cao nhất ]" if rank == 10 else f"[ Rank {rank} >> Rank {rank + 1} ]"
        lines.append(header)
        lines.append("")
        members = [p for p in people if p["rank"] == rank]
        if members:
            for p in members:
                lines.append(f"{p['name']}: {p['days']} Ngày")
        else:
            lines.append("note")
        lines.append("")
    lines.append(f"TỔNG KẾT: {date_str}")
    lines.append(f"KÝ TÊN: {TAXI_SIGNATURE}")
    return "\n".join(lines)


def post_board(channel, content, date_str, marker):
    for m in fetch_messages(channel, 20):
        if (m.get("author") or {}).get("id") == "1572692030079893544" \
                and marker in (m.get("content") or "") and date_str in (m.get("content") or ""):
            return {"already_posted": True, "message_id": m["id"]}
    st, resp = discord_api.call_with_file(
        f"/channels/{channel}/messages", {"content": content}, BANNER,
        filename="taxi_banner.png")
    if st not in (200, 201):
        raise RuntimeError(f"POST {channel} -> {st}: {resp}")
    return {"posted": True, "message_id": resp["id"]}


def cmd_finalize(args):
    manifest = load_json(args.manifest, None)
    times = load_json(args.times, {})  # message_id -> {"start":"HH:MM","end":"HH:MM"} hoac null
    date_str = manifest["date"]
    roster = manifest["roster"]
    log = load_json(LOG_STATE, {"days": {}})
    kpi = load_json(KPI_STATE, {"people": [], "last_applied_date": None})

    # tinh phut tung nguoi (don diem danh + tang ca cong don)
    per_person, flags, notes = {}, [], {}
    def add_note(name, note):
        if note:
            entry = notes.setdefault(norm(name), {"name": name, "notes": []})
            if note not in entry["notes"]:
                entry["notes"].append(note)
    seen_hashes = {}
    for day, rec in log["days"].items():
        for sha in rec.get("image_hashes", []):
            seen_hashes[sha] = day
    today_hashes = []
    for form in manifest["forms"]:
        t = times.get(form["message_id"])
        for img in form["images"]:
            if img.get("sha256"):
                today_hashes.append(img["sha256"])
                if img["sha256"] in seen_hashes:
                    flags.append(f"Ảnh trùng ngày {seen_hashes[img['sha256']]}: {form['form_name']}")
        if t and t.get("force_worked"):
            disp = t.get("name") or form["form_name"]
            key = norm(disp)
            rec = per_person.setdefault(key, {"form_name": disp, "minutes": 0, "spans": []})
            rec["forced"] = True
            add_note(disp, t.get("note"))
            continue
        if not t or not t.get("start") or not t.get("end"):
            flags.append(f"Không đọc được giờ ({form['kind']}): {form['form_name']}")
            disp = (t or {}).get("name") or form["form_name"]
            add_note(disp, (t or {}).get("note") or "Ảnh không đọc được giờ, không hợp lệ")
            continue
        mins = minutes_between(t["start"], t["end"])
        disp = t.get("name") or form["form_name"]
        key = norm(disp)
        rec = per_person.setdefault(key, {"form_name": disp, "minutes": 0, "spans": []})
        rec["minutes"] += mins
        rec["spans"].append(f"{form['kind']} {t['start']}-{t['end']} ({mins} phut)")
        add_note(disp, t.get("note"))

    # nghi viec da duyet truoc ngay tong ket -> xoa khoi KPI va bang diem danh
    target_date = datetime.strptime(date_str, "%d/%m/%Y").date()
    resigned = [r for r in manifest.get("resignations", [])
                if datetime.strptime(r["approved_date"], "%Y-%m-%d").date() < target_date]
    resigned_keys = set()
    for r in resigned:
        # Nguoi con tren bang danh sach nhan vien hien tai thi don nghi viec cu
        # khong con hieu luc (vd Lanh Vy nghi 23/12 roi quay lai danh sach 28/12).
        if match_person(r["name"], roster):
            continue
        p = match_person(r["name"], kpi["people"])
        resigned_keys.add(norm(p["name"]) if p else norm(r["name"]))
    roster = [p for p in roster if norm(p["name"]) not in resigned_keys]
    # 20/12/2026 (system-ai TAXI): bo dieu kien rank 5 tro xuong;
    # chi mien diem danh nguoi co role Ban Lanh Dao (exempt ben duoi)
    exempt_keys = set()
    for n in manifest.get("exempt", []):
        ep = match_person(n, roster)
        exempt_keys.add(norm(ep["name"]) if ep else norm(n))
    roster = [p for p in roster if norm(p["name"]) not in exempt_keys]

    for rec in per_person.values():
        if 0 < rec["minutes"] < MIN_MINUTES:
            add_note(rec["form_name"], f"{rec['minutes']} phút, chưa đủ {MIN_MINUTES} phút")
    def disp_name(name):
        entry = notes.get(norm(name))
        return f"{name} ({'; '.join(entry['notes'])})" if entry else name

    worked, not_worked, leave_names = [], [], []
    leave_people = [match_person(l["name"], roster) or {"name": l["name"]} for l in manifest["leave"]]
    worked_keys = set()
    for rec in per_person.values():
        if norm(rec["form_name"]) in exempt_keys:
            continue
        if rec["minutes"] >= MIN_MINUTES or rec.get("forced"):
            worked.append(rec["form_name"])
            p = match_person(rec["form_name"], roster)
            if p:
                worked_keys.add(norm(p["name"]))
            else:
                flags.append(f"Có làm việc nhưng không có trong danh sách nhân viên: {rec['form_name']}")
    for p in roster:
        if norm(p["name"]) in worked_keys:
            continue
        if any(norm(lp["name"]) == norm(p["name"]) for lp in leave_people):
            leave_names.append(p["name"])
        else:
            not_worked.append(p["name"])

    # Chi dao system-ai "khong tinh KPI ngay X": van xet diem danh binh
    # thuong, chi khong cong +1 ngay KPI cho dung ngay do.
    kpi_excluded_keys = set()
    for e in load_json(KPI_EXCLUSIONS, []):
        if e.get("date") == date_str and e.get("name"):
            ep = match_person(e["name"], roster) or match_person(e["name"], kpi["people"])
            kpi_excluded_keys.add(norm(ep["name"]) if ep else norm(e["name"]))
            add_note(ep["name"] if ep else e["name"], "Không tính KPI")
    if kpi_excluded_keys:
        flags.append("Không tính KPI ngày " + date_str + ": " +
                     ", ".join(sorted(kpi_excluded_keys)))

    # nguoi co ghi chu sai sot nhung khong co trong danh sach nhan vien van hien tren bang,
    # tru nguoi mien diem danh (Ban Lanh Dao) va tru ten trung mot phan
    # voi nguoi da hien tren bang (vd ghi chu "Son" trung "Son Martin").
    shown = {norm(n) for n in worked + not_worked + leave_names}
    for key, entry in notes.items():
        if key in shown:
            continue
        if key in exempt_keys:
            continue
        if len(key) >= 3 and any(s.startswith(key) or key.startswith(s) for s in shown):
            continue
        not_worked.append(entry["name"])
        shown.add(key)

    result = {"date": date_str, "worked": worked, "not_worked": not_worked,
              "leave": leave_names, "flags": flags,
              "minutes": {r["form_name"]: r["minutes"] for r in per_person.values()}}

    if args.dry_run:
        result["attendance_board"] = build_attendance_board(
            date_str, [disp_name(n) for n in worked],
            [disp_name(n) for n in not_worked], leave_names)
        result["kpi_board_preview"] = build_kpi_board(kpi, date_str)
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return

    result["attendance"] = post_board(
        CH_ATTENDANCE, build_attendance_board(
            date_str, [disp_name(n) for n in worked],
            [disp_name(n) for n in not_worked], leave_names),
        date_str, "Tổng kết điểm danh")

    removed = []
    if not args.dry_run:
        kept = []
        for p in kpi["people"]:
            if norm(p["name"]) in resigned_keys:
                removed.append(f"{p['name']} ({p['days']} ngay)")
            else:
                kept.append(p)
        if removed:
            kpi["people"] = kept
            flags.append("Đã xoá khỏi KPI do nghỉ việc: " + ", ".join(removed))
            save_json(KPI_STATE, kpi)
    else:
        removed = [p["name"] for p in kpi["people"] if norm(p["name"]) in resigned_keys]
        if removed:
            flags.append("Sẽ xoá khỏi KPI do nghỉ việc: " + ", ".join(removed))

    if kpi.get("last_applied_date") != date_str:
        # Ban Lanh Dao mien diem danh va moi ngay +1 KPI (Luon Dung chi dao
        # trong system-ai TAXI rạng sang 21/12/2026).
        for n in manifest.get("exempt", []):
            if norm(n) in kpi_excluded_keys:
                continue
            p = match_person(n, kpi["people"])
            if p:
                p["days"] += 1
        for name in worked:
            if norm(name) in kpi_excluded_keys:
                continue
            p = match_person(name, kpi["people"])
            if p:
                p["days"] += 1
            else:
                r = match_person(name, roster)
                kpi["people"].append({"name": name, "rank": r["rank"] if r else 0, "days": 1})
                flags.append(f"Thêm mới vào KPI: {name} (rank {r['rank'] if r else 0})")
        # Cong KPI theo chi dao system-ai da hen truoc (taxi_pending_kpi.json):
        # chi ap dung dung ngay apply_for_date, mot lan duy nhat.
        pending = load_json(PENDING_KPI, [])
        pending_changed = False
        for entry in pending:
            if entry.get("applied") or entry.get("apply_for_date") != date_str:
                continue
            for pname, amount in (entry.get("amounts") or {}).items():
                p = match_person(pname, kpi["people"])
                if p:
                    p["days"] += int(amount)
                    flags.append(f"Cộng KPI theo chỉ đạo system-ai: {p['name']} +{int(amount)}")
                else:
                    flags.append(f"Không tìm thấy người để cộng KPI theo chỉ đạo: {pname} +{amount}")
            entry["applied"] = True
            pending_changed = True
        if pending_changed:
            save_json(PENDING_KPI, pending)
        kpi["last_applied_date"] = date_str
        save_json(KPI_STATE, kpi)
    result["kpi"] = post_board(CH_KPI, build_kpi_board(kpi, date_str), date_str, "DANH SÁCH THÀNH VIÊN KPI")

    log["days"][date_str] = {"worked": worked, "not_worked": not_worked,
                             "leave": leave_names, "flags": flags,
                             "image_hashes": today_hashes}
    save_json(LOG_STATE, log)
    print(json.dumps(result, ensure_ascii=False, indent=2))


def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect")
    c.add_argument("--date")
    f = sub.add_parser("finalize")
    f.add_argument("--manifest", required=True)
    f.add_argument("--times", required=True)
    f.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cmd_collect(args) if args.cmd == "collect" else cmd_finalize(args)


if __name__ == "__main__":
    main()
