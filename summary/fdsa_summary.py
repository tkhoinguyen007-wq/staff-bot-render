#!/usr/bin/env python3
"""Tong ket diem danh + KPI FDSA (server thu ba, tach biet STAFF/TAXI).

Bo chot 29/12/2026: roster tu anh danh sach (rank None=0, loai rank>=6),
diem danh 2 anh check ngay goc phai truoc, >=45 phut = co lam viec +1 KPI.
collect tai anh danh sach + don diem danh + don nghi phep (chi can co don,
khong can duyet, Bo doi luat 31/12/2026), in manifest.
Worker doc anh danh sach (roster) va anh diem danh (date-first), ghi times JSON:
  {"_roster":[{"name":"Minh Viet","rank":3},...],
   "<message_id>":{"start":"HH:MM","end":"HH:MM"} hoac {"note":"...","name":"..."}}
finalize tinh phut, dang bang tong ket + bang KPI, cong KPI fdsa_kpi_state.json.
"""
import argparse, difflib, hashlib, json, os, re, sys, unicodedata, urllib.request
from datetime import datetime, timedelta, timezone
sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")
import discord_api
BASE = os.path.dirname(os.path.abspath(__file__))
VN = timezone(timedelta(hours=7))
GUILD = "1272588433428185200"
CH_ROSTER = "1465594322668884043"
CH_ATTENDANCE = "1272837544521896038"
CH_SUMMARY = "1569264754374082641"
CH_KPI = "1569257691581259836"
CH_LEAVE = "1568865735483068526"
CH_SYSTEM_AI = "1587515660206874744"
CH_PROMOTION = "1272829289955459177"
def _mech():
    try:
        return json.load(open(os.path.join(BASE, "mechanism_config.json"), encoding="utf-8"))
    except Exception:
        return {}
_MECH = _mech()
MIN_MINUTES = int(_MECH.get("fdsa_min_minutes") or 45)
MAX_RANK_EXCLUSIVE = int(_MECH.get("fdsa_max_rank_exclusive") or 6)
UNIT_ROLES = {"AIR": "1569065301776007408", "EMS": "1569065104664690768",
              "GD": "1569065201205252166"}
BASELINE = [  # den het 28/12/2026, Bo dua 29/12/2026
    ("Foster Gost", "AIR", 12), ("Minh Viet", "AIR", 3),
    ("Maji Fushiana", "EMS", 7),
    ("Huu Huynh", "GD", 7), ("Gia Bin", "GD", 8), ("LeThanh Hao", "GD", 2),
    ("LeHoai Thanh", "GD", 2), ("Mark Smathhung", "GD", 9),
    ("Sebastian Thanh", "GD", 7), ("Le Thuy An", "GD", 6),
    ("Ngoc Anh", "GD", 1), ("Hoang Ngoc Thao", "GD", 3),
    ("Nguyen Be Bangz", "GD", 3), ("Yardrat Luxury", "GD", 3),
]
KPI_STATE = os.path.join(BASE, "fdsa_kpi_state.json")
LOG_STATE = os.path.join(BASE, "fdsa_log_state.json")

def norm(name):
    s = unicodedata.normalize("NFD", name or "")
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]", "", s.lower())

def match_person(name, people):
    n = norm(name)
    for p in people:
        if norm(p["name"]) == n: return p
    best, br, sr = None, 0.0, 0.0
    for p in people:
        r = difflib.SequenceMatcher(None, n, norm(p["name"])).ratio()
        if r > br: best, sr, br = p, br, r
        elif r > sr: sr = r
    return best if best and br >= 0.80 and br - sr >= 0.05 else None

def fetch(channel, limit=100, before=None):
    path = f"/channels/{channel}/messages?limit={limit}" + (f"&before={before}" if before else "")
    st, msgs = discord_api.call("GET", path)
    if st != 200: raise RuntimeError(f"GET {channel} -> {st}")
    return msgs

def msg_date(m):
    return datetime.fromisoformat(m["timestamp"].replace("Z", "+00:00")).astimezone(VN).date()

def parse_field(content, labels):
    for lab in labels:
        m = re.search(rf"{lab}\s*:\s*(.+)", content or "", re.IGNORECASE)
        if m: return m.group(1).strip().strip("*").strip()
    return None

def download(url, path):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    data = urllib.request.urlopen(req, timeout=60).read()
    open(path, "wb").write(data)
    return hashlib.sha256(data).hexdigest()

def load_json(path, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f: return json.load(f)
    return default

def save_json(path, data):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)

def init_kpi():
    state = load_json(KPI_STATE, None)
    if state is None:
        state = {"people": [{"name": n, "unit": u, "days": d} for n, u, d in BASELINE],
                 "last_applied_date": "28/12/2026"}
        save_json(KPI_STATE, state)
    return state

def parse_leave(target):
    """Chi can co don nghi phep la tinh co phep, khong can duyet
    (Bo doi luat 31/12/2026); bao phu [nghi, quay lai).
    Don moi nhat cua moi nguoi thang don cu. excused_overrides
    (lanh dao bao o system-ai) xu ly rieng o quy trinh 00:00, giu nguyen."""
    msgs = list(reversed(fetch(CH_LEAVE, 100)))
    latest = {}
    for m in msgs:
        c = m.get("content") or ""
        if "Đơn Xin Nghỉ Phép" not in c:
            continue
        name = parse_field(c, [r"-?\s*Tên"])
        start = parse_field(c, [r"Thời Gian Nghỉ"])
        back = parse_field(c, [r"Thời Gian Quay Lại"])
        def pd(s):
            mm = re.search(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", s or "")
            if not mm: return None
            y = int(mm.group(3)) if mm.group(3) else target.year
            return datetime(y, int(mm.group(2)), int(mm.group(1))).date()
        p = {"name": re.sub(r"<@!?\d+>", "", name or "").strip(),
             "from": pd(start), "back": pd(back)}
        if p["name"]:
            latest[norm(p["name"])] = p
    out = []
    for p in latest.values():
        if p["from"] and p["from"] <= target and (p["back"] is None or target < p["back"]):
            out.append({"name": p["name"], "from": str(p["from"]),
                        "back": str(p["back"]) if p["back"] else None})
    return out

def fetch_promotions(target):
    """Thang chuc trong ngay tong ket: len rank thi reset KPI ve 0
    (chi dao system-ai FDSA 01/01/2027), ngay hom do du diem danh
    thi +1 cho rank moi. Tra [{name, unit, rank}]."""
    out = []
    try:
        st, roles = discord_api.call("GET", f"/guilds/{GUILD}/roles")
        role_name = {r["id"]: r["name"] for r in roles} if st == 200 else {}
    except Exception:
        role_name = {}
    unit_by_role = {v: k for k, v in UNIT_ROLES.items()}
    for m in fetch(CH_PROMOTION, 50):
        if msg_date(m) != target:
            continue
        c = m.get("content") or ""
        if "Thăng Chức" not in c and "Thăng chức" not in c:
            continue
        name_line = parse_field(c, [r"\*\*Tên\*\*", r"Tên"]) or ""
        for uid in re.findall(r"<@!?(\d+)>", name_line):
            st, mem = discord_api.call("GET", f"/guilds/{GUILD}/members/{uid}")
            if st != 200:
                continue
            nick = mem.get("nick") or (mem.get("user") or {}).get("global_name") or ""
            name = re.sub(r"^\[[^\]]*\]\s*", "", nick).strip()
            unit, rank = None, None
            for rid in mem.get("roles", []):
                if rid in unit_by_role:
                    unit = unit_by_role[rid]
                mm = re.match(r"\[\s*(\d+)\s*\]", role_name.get(rid, ""))
                if mm:
                    rank = int(mm.group(1))
            if name and not any(norm(o["name"]) == norm(name) for o in out):
                out.append({"name": name, "unit": unit, "rank": rank})
    return out

def cmd_collect(args):
    target = (datetime.now(VN).date() - timedelta(days=1)) if not args.date \
        else datetime.strptime(args.date, "%d/%m/%Y").date()
    outdir = f"/tmp/fdsa_forms/{target.isoformat()}"
    os.makedirs(outdir, exist_ok=True)
    init_kpi()
    roster_image = None
    for m in fetch(CH_ROSTER, 5):
        atts = [a for a in m.get("attachments", []) if (a.get("content_type") or "").startswith("image")]
        if atts:
            roster_image = os.path.join(outdir, "roster_status.png")
            download(atts[0]["url"], roster_image)
            break
    forms, before = [], None
    while True:
        batch = fetch(CH_ATTENDANCE, 100, before)
        if not batch: break
        for m in batch:
            if msg_date(m) != target: continue
            content = m.get("content") or ""
            if "Đơn Điểm Danh" not in content: continue
            atts = [a for a in m.get("attachments", []) if (a.get("content_type") or "").startswith("image")]
            name = parse_field(content, [r"-?\s*Tên"])
            unit_raw = (parse_field(content, [r"Đơn Vị \(Div\)", r"Đơn Vị"]) or "").upper().replace(".", "")
            unit = unit_raw if unit_raw in UNIT_ROLES else None
            entry = {"message_id": m["id"],
                     "author": (m.get("author") or {}).get("global_name") or (m.get("author") or {}).get("username"),
                     "form_name": re.sub(r"<@!?\d+>", "", name or "").strip(),
                     "unit": unit, "content": content, "images": []}
            for i, a in enumerate(atts):
                path = os.path.join(outdir, f"attendance_{m['id']}_{i}.png")
                try: sha = download(a["url"], path)
                except Exception as e:
                    entry["images"].append({"path": None, "error": str(e)}); continue
                entry["images"].append({"path": path, "sha256": sha})
            forms.append(entry)
        if msg_date(batch[-1]) < target: break
        before = batch[-1]["id"]
    forms.reverse()
    manifest = {"date": target.strftime("%d/%m/%Y"), "roster_image": roster_image,
                "leave": parse_leave(target), "forms": forms}
    mpath = os.path.join(outdir, "manifest.json")
    save_json(mpath, manifest)
    print(json.dumps({"manifest": mpath, "date": manifest["date"],
                      "roster_image": roster_image, "leave": manifest["leave"],
                      "forms": [{"form_name": f["form_name"], "unit": f["unit"],
                                 "images": [i["path"] for i in f["images"]]} for f in forms]},
                     ensure_ascii=False, indent=2))

def minutes_between(start, end):
    def t(s):
        h, m = s.split(":"); return int(h) * 60 + int(m)
    d = t(end) - t(start)
    return d + 1440 if d < 0 else d

def build_attendance_board(date_str, worked, not_worked, leave):
    dd, mm, yyyy = date_str.split("/")
    def block(names): return "\n".join(f"- {n}" for n in names) if names else "- None"
    return ("# TỔNG KẾT LÀM VIỆC \n"
            f"                **< {dd} | {mm} | {yyyy} >**\n"
            " ━━━━━━━━━━━━━━━━━━━━━━━\n"
            "              **CÓ LÀM VIỆC**\n"
            f"{block(worked)}\n"
            "━━━━━━━━━━━━━━━━━━━━━━━\n"
            "            **KHÔNG LÀM VIỆC ** \n\n"
            f"{block(not_worked)}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━\n"
            "                 **VẮNG CÓ PHÉP**\n\n"
            f"{block(leave)}\n\n"
            "━━━━━━━━━━━━━━━━━━━━━━━")

def build_kpi_board(state, date_str, achieved=None):
    achieved = {norm(n) for n in (achieved or [])}
    lines = ["# KPI #", "", "**"]
    for unit in ["AIR", "EMS", "GD"]:
        lines.append(f"<@&{UNIT_ROLES[unit]}>")
        lines.append("")
        for p in state["people"]:
            if p.get("unit") == unit:
                suffix = " ( + 1 )" if norm(p["name"]) in achieved else ""
                lines.append(f"- {p['name']}: {p['days']} ngày{suffix}")
        lines.append("")
    lines[-1] = lines[-1]  # keep trailing blank like existing board
    body = "\n".join(lines).rstrip()
    # dong cuoi nhom GD gan ** nhu bang 28/12
    body = body + "**"
    return body + f"\n\n***Ngày {date_str}***"

def post_board(channel, content, date_str, marker):
    for m in fetch(channel, 20):
        if (m.get("author") or {}).get("id") == "1572692030079893544" \
                and marker in (m.get("content") or "") and date_str in (m.get("content") or ""):
            return {"already_posted": True, "message_id": m["id"]}
    st, resp = discord_api.call("POST", f"/channels/{channel}/messages", {"content": content})
    if st not in (200, 201): raise RuntimeError(f"POST {channel} -> {st}: {resp}")
    return {"posted": True, "message_id": resp["id"]}

def cmd_finalize(args):
    manifest = load_json(args.manifest, None)
    times = load_json(args.times, {})
    date_str = manifest["date"]
    roster_raw = times.pop("_roster", []) if isinstance(times, dict) else []
    roster, excluded = [], []
    for p in roster_raw:
        rank = p.get("rank")
        rank = 0 if rank in (None, "None", "none") else int(rank)
        name = str(p["name"]).replace("_", " ").strip()
        (excluded if rank >= MAX_RANK_EXCLUSIVE else roster).append({"name": name, "rank": rank})
    kpi = init_kpi()
    log = load_json(LOG_STATE, {"days": {}})
    per_person, flags, notes = {}, [], {}
    def add_note(name, note):
        if note:
            e = notes.setdefault(norm(name), {"name": name, "notes": []})
            if note not in e["notes"]: e["notes"].append(note)
    seen = {}
    for day, rec in log["days"].items():
        for sha in rec.get("image_hashes", []): seen[sha] = day
    today_hashes, unit_by_key = [], {}
    for form in manifest["forms"]:
        t = times.get(form["message_id"])
        for img in form["images"]:
            if img.get("sha256"):
                today_hashes.append(img["sha256"])
                if img["sha256"] in seen:
                    flags.append(f"Ảnh trùng ngày {seen[img['sha256']]}: {form['form_name']}")
        disp = (t or {}).get("name") or form["form_name"]
        if form.get("unit"): unit_by_key[norm(disp)] = form["unit"]
        if not t or not t.get("start") or not t.get("end"):
            flags.append(f"Không đọc được giờ: {form['form_name']}")
            add_note(disp, (t or {}).get("note") or "Ảnh không đọc được giờ, không hợp lệ")
            continue
        mins = minutes_between(t["start"], t["end"])
        rec = per_person.setdefault(norm(disp), {"form_name": disp, "minutes": 0})
        rec["minutes"] += mins
        add_note(disp, t.get("note"))
    for rec in per_person.values():
        if 0 < rec["minutes"] < MIN_MINUTES:
            add_note(rec["form_name"], f"{rec['minutes']} phút, chưa đủ {MIN_MINUTES} phút")
    def disp_name(name):
        e = notes.get(norm(name))
        return f"{name} ({'; '.join(e['notes'])})" if e else name
    worked, worked_keys = [], set()
    for rec in per_person.values():
        if rec["minutes"] >= MIN_MINUTES:
            p = match_person(rec["form_name"], roster)
            if p:
                worked.append(p["name"]); worked_keys.add(norm(p["name"]))
            else:
                flags.append(f"Có làm việc nhưng không trong roster dưới rank {MAX_RANK_EXCLUSIVE}: {rec['form_name']}")
    leave_people = [match_person(l["name"], roster) or {"name": l["name"]} for l in manifest["leave"]]
    not_worked, leave_names = [], []
    for p in roster:
        if norm(p["name"]) in worked_keys: continue
        if any(norm(lp["name"]) == norm(p["name"]) for lp in leave_people):
            leave_names.append(p["name"])
        else:
            not_worked.append(p["name"])
    shown = {norm(n) for n in worked + not_worked + leave_names}
    for key, e in notes.items():
        if key in shown: continue
        if len(key) >= 3 and any(s.startswith(key) or key.startswith(s) for s in shown): continue
        if match_person(e["name"], excluded): continue
        not_worked.append(e["name"]); shown.add(key)
    result = {"date": date_str, "worked": worked, "not_worked": not_worked,
              "leave": leave_names, "excluded_rank_ge_6": [p["name"] for p in excluded],
              "flags": flags,
              "minutes": {r["form_name"]: r["minutes"] for r in per_person.values()}}
    try:
        promotions = fetch_promotions(datetime.strptime(date_str, "%d/%m/%Y").date())
    except Exception as e:
        promotions = []
        flags.append(f"Không đọc được kênh thăng chức: {e}")
    result["promotions"] = promotions
    if args.dry_run:
        result["attendance_board"] = build_attendance_board(
            date_str, worked, [disp_name(n) for n in not_worked], leave_names)
        result["kpi_board_preview"] = build_kpi_board(kpi, date_str, worked)
        print(json.dumps(result, ensure_ascii=False, indent=2)); return
    result["attendance"] = post_board(CH_SUMMARY, build_attendance_board(
        date_str, worked, [disp_name(n) for n in not_worked], leave_names),
        date_str.replace("/", " | "), "TỔNG KẾT LÀM VIỆC")
    if kpi.get("last_applied_date") != date_str:
        for promo in promotions:
            p = match_person(promo["name"], kpi["people"])
            if p:
                flags.append(f"Lên rank, reset KPI: {p['name']} {p['days']} -> 0"
                             + (f", nhóm {p.get('unit')} -> {promo['unit']}" if promo.get("unit") and promo["unit"] != p.get("unit") else ""))
                p["days"] = 0
                if promo.get("unit"): p["unit"] = promo["unit"]
            else:
                kpi["people"].append({"name": promo["name"], "unit": promo.get("unit") or "GD", "days": 0})
                flags.append(f"Lên rank, thêm KPI 0 ngày: {promo['name']}")
        for name in worked:
            p = match_person(name, kpi["people"])
            unit = unit_by_key.get(norm(name))
            if p:
                p["days"] += 1
                if unit: p["unit"] = unit
            else:
                kpi["people"].append({"name": name, "unit": unit or "GD", "days": 1})
                flags.append(f"Thêm mới vào KPI: {name} ({unit or 'GD, chưa rõ nhóm'})")
        # nguoi trong roster chua co KPI: them 0 ngay theo nhom don/default GD
        for p in roster:
            if not match_person(p["name"], kpi["people"]):
                unit = unit_by_key.get(norm(p["name"]))
                kpi["people"].append({"name": p["name"], "unit": unit or "GD", "days": 0})
                flags.append(f"Thêm vào KPI 0 ngày: {p['name']} ({unit or 'GD, chưa rõ nhóm'})")
        kpi["last_applied_date"] = date_str
        save_json(KPI_STATE, kpi)
    result["kpi"] = post_board(CH_KPI, build_kpi_board(kpi, date_str, worked), date_str, "# KPI #")
    log["days"][date_str] = {"worked": worked, "not_worked": not_worked,
                             "leave": leave_names, "flags": flags,
                             "image_hashes": today_hashes}
    save_json(LOG_STATE, log)
    print(json.dumps(result, ensure_ascii=False, indent=2))

def main():
    ap = argparse.ArgumentParser()
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("collect"); c.add_argument("--date")
    f = sub.add_parser("finalize")
    f.add_argument("--manifest", required=True); f.add_argument("--times", required=True)
    f.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()
    cmd_collect(args) if args.cmd == "collect" else cmd_finalize(args)

if __name__ == "__main__":
    main()
