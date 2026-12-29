#!/usr/bin/env python3
"""Tong ket Help 1 ngay tu kenh tong-ket-hang-ngay, qua connector custom.discord-bot.

Doc cac "[ Don Tong Ket ]" trong kenh, lay dong "So Help ...: N", doi chieu
roster theo 6 role trong config.json, dung bang tong ket va (neu --post) dang
vao chinh kenh do bang STAFF BOT.

Chay:
  python3 daily_summary.py                 # xem truoc tong ket hom qua, khong dang
  python3 daily_summary.py --post          # dang tong ket hom qua
  python3 daily_summary.py --date 18/11/2026 [--post]

Quy tac:
  - Ngay tinh theo gio Asia/Ho_Chi_Minh, cua so [00:00, 24:00) cua ngay can tong ket.
  - Moi nguoi nhieu don trong ngay: lay don moi nhat.
  - Nguoi trong roster gui tin co chu "Tong Ket" nhung khong doc duoc so: liet rieng
    vao muc "khong doc duoc", khong tinh la da bao, cung khong liet vao "chua tong ket".
  - Nguoi ngoai roster co don hop le: liet rieng, khong cong vao tong chinh.
  - Nguoi vang mat: neu co don nghi phep trong kenh don-nghi-phep bao phu ngay
    do (tu "Ngay bat dau nghi" den truoc "Ngay lam viec lai", khop theo truong
    Ten trong don) thi xep vao muc Safe, khong thi tag vao Warning.
  - Chong dang trung: neu STAFF BOT da dang tong ket cho ngay do roi thi khong dang lai.
  - Luat moi (Bo chot 21/11/2026): 1 lan ho tro = 1 help tong ket hang ngay
    doi voi Helper va Support (so hien tren bang diem danh va so dung de xet
    KPI la help + ho tro); Helper IS va Advisors chi tinh help thuan.
    Bang TONG KET HO TRO chi ghi Helper va Support (khong co muc Helper IS).
"""
import argparse
import copy
import difflib
import json
import os
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

sys.path.insert(0, "/home/hatch/workspace/custom-connectors/custom.discord-bot/bin")
import discord_api  # noqa: E402

TZ = ZoneInfo("Asia/Ho_Chi_Minh")
CONFIG_PATH = "/home/hatch/workspace/discord-help-bot/config.json"
BOT_ID = "1572692030079893544"
SO_HELP_RE = re.compile(r"Số Help[^:\n]*:\s*(\d+)", re.IGNORECASE)
STAFF_TEAM_ROLE_ID = "983031132100644964"  # 🎓 STAFF TEAM

# Phan muc theo mau Bo chot 19/11/2026: (tieu de muc, [(role_id, tien to dong)])
SECTIONS = [
    ("Advisors STAFF", [
        ("839069014054666253", "Advisors"),   # Community Advisors
        ("851098647285202974", "Senior"),    # Senior Advisors
        ("851098867399524363", "Chief"),     # Chief Advisors
    ]),
    ("Support STAFF", [
        ("1058733516990459934", "Support"),  # Support - STAFF
    ]),
    ("Helper STAFF", [
        ("839069306284146728", "Helper"),    # Helper - STAFF
        ("965106785088315463", "Helper IS"),  # Thuc Tap - STAFF
    ]),
]


def clean_name(display_name):
    """Bo phan trang tri trong nick, vi du '⑫ Helper▮Vo Tien' -> 'Vo Tien'."""
    if "▮" in display_name:
        return display_name.rsplit("▮", 1)[-1].strip()
    s = display_name.strip()
    # Bo ky tu trang tri o dau nick (Bo sua 04/12/2026): nick dang
    # "⑫ Helper IS | Jamal Musiala" lam regex chuc vu o duoi khong khop vi
    # chuoi bat dau bang "⑫ " thay vi "Helper IS", tao khoa ban trong state.
    s = re.sub(r"^[^A-Za-zÀ-ỹ]+(?=[A-Za-zÀ-ỹ])", "", s)
    # Nick dang "Helper IS | Louis Phat" (Bo bao 22/11/2026): bo tien to chuc
    # vu truoc dau "|" vi bang da in tien to rieng, tranh lap hai lan.
    m = re.match(r"^(Helper IS|Helper|Support|Advisors|Senior|Chief)\s*\|\s*(.+)$", s)
    if m:
        return m.group(2).strip()
    return s


def norm_name(name):
    """Chuan hoa ten de khop giua don nghi phep va roster: bo dau, '_' -> ' ',
    thuong, gon khoang trang. Vi du 'Erliing_Haaland' ~ 'Erliing Haaland'."""
    s = unicodedata.normalize("NFD", name.replace("_", " "))
    s = "".join(c for c in s if unicodedata.category(c) != "Mn")
    return re.sub(r"\s+", " ", s).strip().lower()


LEAVE_START_RE = re.compile(r"Ngày bắt đầu nghỉ\s*:\s*(\d{1,2})/(\d{1,2})/(\d{4})")
LEAVE_RETURN_RE = re.compile(r"Ngày làm việc lại\s*:\s*(\d{1,2})/(\d{1,2})/(\d{4})")
LEAVE_NAME_RE = re.compile(r"-\s*Tên\s*:\s*(.+)")

# KPI doi ngu (Bo chot 19/11/2026): moi ngay, dat nguong help theo nhom thi +1
# KPI, khong thi +0; toi da 1 KPI/ngay, vuot nguong bao nhieu cung chi tinh 1.
KPI_STATE_PATH = "/home/hatch/workspace/discord-help-bot/kpi_state.json"
KPI_BANNER_PATH = "/home/hatch/workspace/discord-help-bot/assets/kpi_banner.png"
MECHANISM_CONFIG_PATH = "/home/hatch/workspace/discord-help-bot/mechanism_config.json"


def _load_kpi_thresholds():
    """Nguong KPI tu mechanism_config.json (bot ghi qua system-ai, luot
    00:00 keo config.json tu GitHub ve); chua co file/loi thi mac dinh
    Advisors 10, Support 8, Helper 9, Helper IS 7."""
    thresholds = {"Advisors": 10, "Support": 8, "Helper": 9, "Helper IS": 7}
    try:
        with open(MECHANISM_CONFIG_PATH, encoding="utf-8") as f:
            raw = (json.load(f) or {}).get("staff_thresholds") or {}
        for cfg_key, group in (("advisors", "Advisors"), ("support", "Support"),
                               ("helper", "Helper"), ("helper_is", "Helper IS")):
            value = raw.get(cfg_key)
            if isinstance(value, int) and 0 <= value <= 100:
                thresholds[group] = value
    except (OSError, ValueError, AttributeError):
        pass
    return thresholds


KPI_THRESHOLDS = _load_kpi_thresholds()
KPI_GROUPS = ["Advisors", "Support", "Helper", "Helper IS"]
# Bang KPI khong con muc Advisors (Bo bo 19/11/2026).
KPI_BOARD_GROUPS = ["Support", "Helper", "Helper IS"]
# Bang ho tro khong con muc Helper IS (Bo chot 21/11/2026): ho tro chi tinh
# cho Helper va Support; Helper IS khong duoc ghi trong bang nay.
SUPPORT_BOARD_GROUPS = ["Advisors", "Support", "Helper"]
# Nhom duoc gop ho tro vao help tong ket hang ngay (Bo chot 21/11/2026):
# 1 lan ho tro = 1 help doi voi Helper va Support; Helper IS va Advisors
# chi tinh help thuan.
MERGE_GROUPS = ("Helper", "Support")
PREFIX_TO_KPI_GROUP = {"Advisors": "Advisors", "Senior": "Advisors",
                       "Chief": "Advisors", "Support": "Support",
                       "Helper": "Helper", "Helper IS": "Helper IS"}
ROLE_ID_TO_GROUP = {}
for _sec, _roles in SECTIONS:
    for _rid, _pfx in _roles:
        ROLE_ID_TO_GROUP[_rid] = PREFIX_TO_KPI_GROUP[_pfx]

# Kenh thang chuc (Bo yeu cau 22/11/2026): moi luot tong ket doc kenh
# 《👔》thang-chuc, ai duoc thang chuc thi doi nhom KPI trong state sang
# nhom moi (xet nguong va len bang theo nhom moi). Dinh dang tin trong kenh:
# nhieu dong "Name: X" roi mot dong "Thang Chuc : <@&role_id>".
PROMO_STATE_PATH = "/home/hatch/workspace/discord-help-bot/promotions_state.json"
PROMO_NAME_RE = re.compile(r"Name\s*:\s*(.+)")
PROMO_ROLE_RE = re.compile(r"Thăng Chức\s*:\s*<@&(\d+)>", re.IGNORECASE)

# Doi ten do Bo cap nhat: ten chuan hoa cu -> ten hien thi moi.
# Johnny Khang doi thanh Louis Khang (Bo bao 19/11/2026; don tong ket cua
# anh ay von ghi Ten: Louis Khang, nick Discord thi chua doi).
NAME_ALIASES = {"johnny khang": "Louis Khang",
                # BuiKhoi Nguyen doi ten thanh Patrick Jane (Bo bao 23/11/2026);
                # hai muc KPI cua cung mot nguoi da duoc gop thanh mot.
                "buikhoi nguyen": "Patrick Jane",
                # Louis Phat doi ten thanh Jamal Musiala (Bo bao 24/11/2026).
                "louis phat": "Jamal Musiala",
                # Tuong Dao doi ten thanh Wiliam Tuong (Bo bao 29/11/2026).
                "tuong dao": "Wiliam Tuong",
                # Erliing Haaland doi ten thanh Tuan Cuon (don 15/12/2026,
                # Khoi duyet cung ngay), roi doi ve Erliing Haaland
                # (don 16/12/2026, Khoi duyet 17/12/2026).
                "tuan cuon": "Erliing Haaland",
                # Vo Tien doi ten thanh Vo Quang Tien (don 22/12/2026,
                # Khoi duyet 23/12/2026); hai muc du lieu da duoc gop.
                "vo tien": "Vo Quang Tien"}


def canon_key(name):
    """Khoa ten chuan de khop du lieu: doi ten cu thanh ten moi neu co alias."""
    n = norm_name(name)
    return norm_name(NAME_ALIASES[n]) if n in NAME_ALIASES else n


def person_candidate_map(extra_keys=()):
    """Ban do {khoa co the ghi trong don: khoa chuan} de khop ten: gom cac
    khoa chuan duoc truyen vao (identity) cong cac alias da biet."""
    m = {k: k for k in extra_keys}
    for alias_key, disp in NAME_ALIASES.items():
        m.setdefault(alias_key, norm_name(disp))
    return m


def fuzzy_resolve_key(key, candidate_map):
    """Khop mo ten ghi gan dung (Bo chot 04/12/2026): ten trong don ghi
    thieu/du/sai mot vai chu van tinh cho dung nguoi do, khong can hoi lai.
    Chi khop khi ti le giong nhau >= 0.80 va ung vien tot nhat hon han ung
    vien thu hai (>= 0.05), tranh nham giua cac ten gan nhau nhu
    Louis Khang / Louis Phat (Jamal Musiala), William Minh / Wiliam Tuong.
    Khong du do gan thi giu nguyen khoa (don se bi bo qua nhu cu)."""
    if key in candidate_map:
        return candidate_map[key]
    scored = sorted(((difflib.SequenceMatcher(None, key, c).ratio(), c)
                     for c in candidate_map), reverse=True)
    if not scored:
        return key
    best_ratio, best = scored[0]
    second = scored[1][0] if len(scored) > 1 else 0.0
    if best_ratio >= 0.80 and best_ratio - second >= 0.05:
        return candidate_map[best]
    return key


def remap_amounts_fuzzy(amounts, candidate_map):
    """Doi cac khoa ten trong bang so luot (don ho tro) qua khop mo."""
    out = {}
    for k, v in amounts.items():
        rk = fuzzy_resolve_key(k, candidate_map)
        out[rk] = out.get(rk, 0) + v
    return out


HELP_LOG_PATH = "/home/hatch/workspace/discord-help-bot/help_log_state.json"


def load_help_log():
    if os.path.exists(HELP_LOG_PATH):
        return json.load(open(HELP_LOG_PATH))
    return {"days": {}, "names": {}}


def save_help_log(state):
    tmp = HELP_LOG_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, HELP_LOG_PATH)


MANUAL_LEAVE_PATH = "/home/hatch/workspace/discord-help-bot/manual_leave_state.json"


def load_manual_leave():
    """Nghi phep Bo bao rieng ngoai kenh don (vd nhan qua chat): bang
    {ngay dd/mm/yyyy: [ten, ...]}, chi ap dung dung ngay ghi trong bang."""
    if os.path.exists(MANUAL_LEAVE_PATH):
        return json.load(open(MANUAL_LEAVE_PATH))
    return {}


SUPPORT_STATE_PATH = "/home/hatch/workspace/discord-help-bot/support_state.json"


def compute_day_support_amounts(msgs, start, end):
    """Tong luot ho tro trong ngay theo ten chuan hoa: cong tat ca don ho tro
    trong kenh tong-ket-ho-tro cua ngay do (khop theo truong Ten trong don)."""
    amounts = {}
    for m in msgs:
        ts = datetime.fromisoformat(m["timestamp"]).astimezone(TZ)
        if not (start <= ts < end):
            continue
        author = m["author"]
        if author.get("bot"):
            continue
        content = m.get("content") or ""
        mt = SO_HELP_RE.search(content)
        if not mt or "Tổng Kết" not in content:
            continue
        nm = LEAVE_NAME_RE.search(content)
        disp = (nm.group(1).strip().strip("*") if nm
                else author.get("global_name") or author.get("username", ""))
        k = canon_key(disp)
        amounts[k] = amounts.get(k, 0) + int(mt.group(1))
    return amounts


def load_support_state():
    if os.path.exists(SUPPORT_STATE_PATH):
        return json.load(open(SUPPORT_STATE_PATH))
    return {"last_applied_date": None, "last_amounts": {}, "people": {}}


def save_support_state(state):
    tmp = SUPPORT_STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, SUPPORT_STATE_PATH)


def apply_support(state, roster, amounts, date_str, day):
    """Cong luot ho tro cua ngay date_str vao tong tich luy (neu chua cong) va
    dung bang TONG KET HO TRO. amounts: {canon_key: so luot ngay do} tinh bang
    cach CONG tat ca don ho tro trong kenh tong-ket-ho-tro cua ngay do (da kiem
    chung khop 100% voi so nen thang 11/2026 Bo cap)."""
    for uid, r in roster.items():
        key = canon_key(r["clean_name"])
        # Nhom trong state (da cap nhat theo kenh thang chuc) duoc uu tien
        # hon tien to role Discord, phong khi role chua kip doi.
        grp = (state["people"].get(key, {}).get("group")
               or PREFIX_TO_KPI_GROUP.get(r["prefix"], "Helper"))
        if grp == "Helper IS":
            continue  # Bo chot 21/11/2026: Helper IS khong ghi trong bang ho tro
        if key not in state["people"]:
            state["people"][key] = {
                "name": r["clean_name"],
                "group": grp,
                "total": 0,
            }
    if state.get("last_applied_date") == date_str:
        used = state.get("last_amounts", {})
        applied = False
    else:
        used = dict(amounts)
        for key, amt in used.items():
            if key in state["people"] and amt:
                state["people"][key]["total"] += amt
        state["last_applied_date"] = date_str
        state["last_amounts"] = used
        applied = True

    lines = ["# TỔNG KẾT HỖ TRỢ #", ""]
    for g in SUPPORT_BOARD_GROUPS:
        lines.append("**<Advisors>**" if g == "Advisors" else f"**< {g} >**")
        lines.append("")
        members = [(k, p) for k, p in state["people"].items() if p["group"] == g]
        members.sort(key=lambda kv: (-kv[1]["total"], kv[1]["name"].lower()))
        if members:
            for k, p in members:
                line = f"{p['name']}: {p['total']}"
                if used.get(k):
                    # Bo chot 22/11/2026: duoi ngan gon " ( +N )".
                    line += f" ( +{used[k]} )"
                lines.append(line)
        else:
            lines.append("(chưa có ai)")
        lines.append("")
    lines.append(f"**UPDATE HỖ TRỢ {day.strftime('%d')}/{day.strftime('%m')} / {day.year}**")
    info = {"applied": applied,
            "amounts": {state["people"][k]["name"]: v
                        for k, v in used.items() if v and k in state["people"]}}
    return "\n".join(lines), info


def load_promo_state():
    if os.path.exists(PROMO_STATE_PATH):
        return json.load(open(PROMO_STATE_PATH))
    return {"applied_ids": [], "history": []}


def save_promo_state(state):
    tmp = PROMO_STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, PROMO_STATE_PATH)


def parse_promotions(messages):
    """Doc tin kenh thang chuc, tra ve list {id, date, ts, key, name, group}
    sap xep cu -> moi. Mot tin co the thang chuc nhieu nguoi (nhieu dong
    'Name:') len cung mot role ghi o dong 'Thang Chuc : <@&role_id>'."""
    out = []
    for m in messages:
        content = m.get("content") or ""
        role_m = PROMO_ROLE_RE.search(content)
        if not role_m:
            continue
        group = ROLE_ID_TO_GROUP.get(role_m.group(1))
        if not group:
            continue
        ts = datetime.fromisoformat(m["timestamp"]).astimezone(TZ)
        for nm in PROMO_NAME_RE.findall(content):
            name = nm.strip().strip("*").strip()
            if name:
                out.append({"id": m["id"], "date": ts.date(), "ts": ts,
                            "key": canon_key(name), "name": name,
                            "group": group})
    out.sort(key=lambda p: (p["ts"], p["id"]))
    return out


def apply_promotions(people, promos, upto_date, promo_state):
    """Gan nhom moi theo thong bao thang chuc MOI (chua co trong
    promo_state.applied_ids) co ngay <= upto_date, theo thu tu cu -> moi.
    Thong bao da xu ly khong ap dung lai: nhom trong state co the da duoc
    doi bang tay sau do (vi du Luon Dung len Community Advisors 15/12/2026
    ma kenh thang-chuc chua co thong bao Advisors) va khong duoc bi thong
    bao cu keo nguoc ve. Tra ve list thay doi {name, from, to}."""
    applied = set(promo_state.get("applied_ids", []))
    cmap = person_candidate_map(people.keys())
    changes = []
    for pr in promos:
        if pr["date"] > upto_date or pr["id"] in applied:
            continue
        applied.add(pr["id"])
        promo_state.setdefault("history", []).append(
            {"id": pr["id"], "date": pr["date"].isoformat(),
             "name": pr["name"], "group": pr["group"]})
        # Ten trong thong bao ghi gan dung van khop ve dung nguoi
        # (luat khop mo cua Bo, 04/12/2026).
        key = fuzzy_resolve_key(pr["key"], cmap)
        if key in people and people[key]["group"] != pr["group"]:
            changes.append({"name": people[key]["name"],
                            "from": people[key]["group"],
                            "to": pr["group"]})
            people[key]["group"] = pr["group"]
            if pr["group"] == "Support":
                # Dau thi thang chuc Helper -> Support: reset KPI, bat dau
                # chu ky dem 40 KPI de du dieu kien thi len Advisors.
                people[key]["kpi"] = 0
                people[key]["support_cycle"] = True
                people[key]["notified_40"] = False
                people[key]["notified_60"] = False
    promo_state["applied_ids"] = sorted(applied)
    return changes


LONG_LEAVE_PATH = "/home/hatch/workspace/discord-help-bot/long_leave_state.json"


def load_long_leave():
    if os.path.exists(LONG_LEAVE_PATH):
        return json.load(open(LONG_LEAVE_PATH))
    return {"members": {}}


def save_long_leave(state):
    tmp = LONG_LEAVE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, LONG_LEAVE_PATH)


def load_kpi_state():
    if os.path.exists(KPI_STATE_PATH):
        return json.load(open(KPI_STATE_PATH))
    return {"last_applied_date": None, "last_results": {}, "people": {}}


def save_kpi_state(state):
    tmp = KPI_STATE_PATH + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f, ensure_ascii=False, indent=2)
    os.replace(tmp, KPI_STATE_PATH)


# Moc thang chuc theo KPI tich luy (Bo chot 30/11/2026, sua 21/12/2026):
# - Helper IS dat 10 KPI -> tu dong len Helper (len han, khong thi).
# - Helper dat 60 KPI -> du dieu kien thi thang chuc len Support, KHONG
#   tu dong len: chi bao (promotion_eligible), cho thong bao dau thi o
#   kenh thang-chuc moi gan nhom Support va reset KPI ve 0.
# - Support dat them 40 KPI sau reset -> du dieu kien thi len Community
#   Advisors, chi bao, cho thong bao dau thi moi gan nhom Advisors.
PROMO_IS_TO_HELPER = 10
PROMO_HELPER_TO_SUPPORT = 60
PROMO_SUPPORT_NEXT = 40


def apply_milestones(state):
    """Ap cac moc thang chuc tu dong theo KPI tich luy len state KPI.
    Tra ve (auto_promotions, promotion_eligible): auto_promotions la cac
    thay doi nhom vua ap dung [{name, from, to, reset}]; promotion_eligible
    la ten cac Support sau reset vua dat them 40 KPI (chi bao Bo)."""
    auto, eligible = [], []
    for key, p in state["people"].items():
        grp = p["group"]
        if grp == "Helper IS" and p["kpi"] >= PROMO_IS_TO_HELPER:
            p["group"] = "Helper"
            auto.append({"name": p["name"], "from": "Helper IS",
                         "to": "Helper", "reset": False})
            grp = "Helper"
        if (grp == "Helper" and p["kpi"] >= PROMO_HELPER_TO_SUPPORT
                and not p.get("notified_60")):
            p["notified_60"] = True
            eligible.append(p["name"])
        if (grp == "Support" and p.get("support_cycle")
                and p["kpi"] >= PROMO_SUPPORT_NEXT
                and not p.get("notified_40")):
            p["notified_40"] = True
            eligible.append(p["name"])
    return auto, eligible


def apply_kpi(state, roster, today_help, date_str, day):
    """Cong KPI cho ngay date_str (neu chua cong) va dung bang KPI DOI NGU.
    Tra ve (board_text, info). Khong tu ghi file; caller quyet dinh persist."""
    for uid, r in roster.items():
        key = norm_name(r["clean_name"])
        if key not in state["people"]:
            state["people"][key] = {
                "name": r["clean_name"],
                "group": PREFIX_TO_KPI_GROUP.get(r["prefix"], "Helper"),
                "kpi": 0,
            }
    if state.get("last_applied_date") == date_str:
        results = state.get("last_results", {})
        applied = False
    else:
        results = {}
        for key, p in state["people"].items():
            amt = today_help.get(key)
            ok = amt is not None and amt >= KPI_THRESHOLDS[p["group"]]
            results[key] = bool(ok)
            if ok:
                p["kpi"] += 1
        state["last_applied_date"] = date_str
        state["last_results"] = results
        applied = True

    # Moc thang chuc tu dong theo KPI tich luy (Bo chot 30/11/2026): ap
    # dung tren tong KPI sau khi cong hom nay, truoc khi dung bang, de
    # bang hien ngay nhom moi / so da reset.
    auto_promotions, promotion_eligible = apply_milestones(state)

    lines = ["# KPI ĐỘI NGŨ #", ""]
    for g in KPI_BOARD_GROUPS:
        lines.append(f"**< {g} >**")
        lines.append("")
        members = [(k, p) for k, p in state["people"].items() if p["group"] == g]
        members.sort(key=lambda kv: (-kv[1]["kpi"], kv[1]["name"].lower()))
        if members:
            for k, p in members:
                # Bo chot 22/11/2026: duoi ngan gon - dat thi ghi " ( +1 )",
                # khong dat thi khong ghi gi.
                tag = " ( +1 )" if results.get(k) else ""
                lines.append(f"{p['name']}: {p['kpi']}{tag}")
        else:
            lines.append("(chưa có ai)")
        lines.append("")
    lines.append(f"**Update KPI {day.strftime('%d')}/{day.strftime('%m')}/{day.year}**")
    info = {"applied": applied,
            "achieved": [state["people"][k]["name"] for k, v in results.items() if v],
            "results": {state["people"][k]["name"]: bool(v) for k, v in results.items()},
            "auto_promotions": auto_promotions,
            "promotion_eligible": promotion_eligible}
    return "\n".join(lines), info


def fetch_all_members(guild_id):
    status, data = discord_api.call("GET", f"/guilds/{guild_id}/members?limit=1000")
    if status != 200:
        raise RuntimeError(f"members loi {status}: {data}")
    return data


def build_roster(members, role_ids):
    roster = {}
    for m in members:
        u = m["user"]
        if u.get("bot"):
            continue
        held = set(m.get("roles", []))
        if not (held & role_ids):
            continue
        section, prefix = None, ""
        for sec_name, sec_roles in SECTIONS:
            for rid, pfx in sec_roles:
                if rid in held:
                    section, prefix = sec_name, pfx
                    break
            if section:
                break
        raw_name = m.get("nick") or u.get("global_name") or u.get("username", "")
        clean = clean_name(raw_name)
        if norm_name(clean) in NAME_ALIASES:
            clean = NAME_ALIASES[norm_name(clean)]
        roster[u["id"]] = {
            "discord_id": u["id"],
            "display_name": raw_name,
            "clean_name": clean,
            "username": u.get("username", ""),
            "section": section,
            "prefix": prefix,
        }
    return roster


def fetch_messages(channel_id, max_pages=5):
    msgs, before = [], None
    for _ in range(max_pages):
        q = "limit=100" + (f"&before={before}" if before else "")
        status, data = discord_api.call("GET", f"/channels/{channel_id}/messages?{q}")
        if status != 200:
            raise RuntimeError(f"messages loi {status}: {data}")
        if not data:
            break
        msgs.extend(data)
        if len(data) < 100:
            break
        before = data[-1]["id"]
    return msgs


def fetch_leave_coverage(leave_channel_id, target_date):
    """Doc kenh don nghi phep, tra ve set ten da chuan hoa co don bao phu ngay
    target_date. Don ghi: bat dau nghi tu ngay X, lam viec lai tu ngay Y, nen
    ngay nghi la [X, Y). Nguoi lam don khong nhat thiet la tac gia tin nhan
    (co nguoi nop ho), nen khop theo truong 'Ten:' trong don."""
    covered = set()
    for m in fetch_messages(leave_channel_id, max_pages=10):
        content = m.get("content") or ""
        if "Đơn Nghỉ Phép" not in content:
            continue
        name_m = LEAVE_NAME_RE.search(content)
        start_m = LEAVE_START_RE.search(content)
        if not name_m or not start_m:
            continue
        try:
            d1 = datetime(int(start_m.group(3)), int(start_m.group(2)),
                          int(start_m.group(1))).date()
            ret_m = LEAVE_RETURN_RE.search(content)
            if ret_m:
                d2 = datetime(int(ret_m.group(3)), int(ret_m.group(2)),
                              int(ret_m.group(1))).date()
            else:
                d2 = d1 + timedelta(days=1)
        except ValueError:
            continue  # don ghi ngay khong ton tai (vi du 31/02): bo qua don nay
        if d1 <= target_date < d2:
            covered.add(canon_key(name_m.group(1).strip().strip("*")))
    return covered


def summarize(date_str, post=False, replace=False, skip_kpi=False, kpi_only=False,
              skip_support=False, support_only=False):
    cfg = json.load(open(CONFIG_PATH))
    guild_id, channel_id = cfg["guild_id"], cfg["summary_channel_id"]
    role_ids = set(cfg["roster_roles"].values())

    day = datetime.strptime(date_str, "%d/%m/%Y").replace(tzinfo=TZ)
    start, end = day, day + timedelta(days=1)
    leave_covered = fetch_leave_coverage(cfg["leave_channel_id"], day.date())

    roster = build_roster(fetch_all_members(guild_id), role_ids)
    messages = fetch_messages(channel_id)

    # Luot ho tro trong ngay, doc som de gop vao bang diem danh va KPI
    # (luat Bo chot 21/11/2026: 1 lan ho tro = 1 help doi voi Helper va
    # Support; Helper IS va Advisors chi tinh help thuan). Tin nhan kenh
    # ho tro duoc dung lai o buoc tong ket ho tro ben duoi.
    support_msgs = fetch_messages(cfg["support_channel_id"], max_pages=5)
    day_amounts = compute_day_support_amounts(support_msgs, start, end)

    # Khop mo ten ghi gan dung trong don (Bo chot 04/12/2026): ten o don ho
    # tro va don nghi phep ghi thieu/du/sai mot vai chu (vd "nguyen akashi",
    # "Wiliiam Minh") van tinh cho dung nguoi trong roster, khong hoi lai.
    roster_keys = {canon_key(r["clean_name"]) for r in roster.values()}
    cmap = person_candidate_map(roster_keys)
    day_amounts = remap_amounts_fuzzy(day_amounts, cmap)
    leave_covered = {fuzzy_resolve_key(k, cmap) for k in leave_covered}
    # Nghi phep Bo bao rieng (khong co don trong kenh nghi phep): chi tinh
    # Safe cho dung ngay Bo bao, cac ngay khac khong anh huong.
    for raw_name in load_manual_leave().get(date_str, []):
        leave_covered.add(fuzzy_resolve_key(canon_key(raw_name), cmap))
    # Bo huy nghi phep tu mot ngay (di lam lai som): tu ngay do don nghi
    # phep cu khong con xep Safe nua.
    for raw_name, from_str in load_manual_leave().get("cancelled_from", {}).items():
        try:
            from_day = datetime.strptime(from_str, "%d/%m/%Y").date()
        except ValueError:
            continue
        if day.date() >= from_day:
            leave_covered.discard(fuzzy_resolve_key(canon_key(raw_name), cmap))

    # Chong dang trung: bang theo mau co dong tieu de "< dd | mm | yyyy >"
    title_marker = f"< {day.strftime('%d')} | {day.strftime('%m')} | {day.year} >"
    already_msgs = [m for m in messages
                    if m["author"]["id"] == BOT_ID
                    and title_marker in (m.get("content") or "")]
    already = bool(already_msgs)
    replaced = []
    if post and replace and already_msgs:
        # Bo yeu cau gui lai: xoa bang cu cua STAFF BOT cho ngay do roi dang lai.
        for m in already_msgs:
            st, _d = discord_api.call(
                "DELETE", f"/channels/{channel_id}/messages/{m['id']}")
            if st in (200, 204):
                replaced.append(m["id"])
        if replaced:
            already = False

    in_day = []
    for m in messages:
        ts = datetime.fromisoformat(m["timestamp"]).astimezone(TZ)
        if start <= ts < end:
            in_day.append((ts, m))
    in_day.sort(key=lambda x: x[0])  # cu -> moi, don moi nhat ghi de

    reported, unreadable, extra = {}, {}, {}
    for ts, m in in_day:
        author = m["author"]
        if author.get("bot"):
            continue
        content = m.get("content") or ""
        match = SO_HELP_RE.search(content)
        is_form = "Tổng Kết" in content
        if match:
            entry = {"amount": int(match.group(1)), "at": ts.isoformat()}
            if author["id"] in roster:
                reported[author["id"]] = entry
            else:
                name_m = LEAVE_NAME_RE.search(content)
                disp = (name_m.group(1).strip().strip("*") if name_m
                        else author.get("global_name") or author.get("username", ""))
                if norm_name(disp) in NAME_ALIASES:
                    disp = NAME_ALIASES[norm_name(disp)]
                extra[author["id"]] = {
                    "amount": int(match.group(1)),
                    "display_name": disp,
                }
        elif is_form and author["id"] in roster:
            unreadable[author["id"]] = True

    # So hieu dung trong ngay cua tung nguoi (theo ten chuan hoa) de tinh KPI
    # va hien thi tren bang diem danh: help + luot ho tro neu nhom la Helper
    # hoac Support; Helper IS va Advisors chi tinh help thuan. Gom ca nguoi
    # ngoai roster (khop theo truong Ten trong don; nhom cua ho lay tu state
    # KPI neu co, khong co thi khong gop).
    kpi_state = load_kpi_state()
    if not post or skip_kpi or support_only:
        kpi_state = copy.deepcopy(kpi_state)

    # Thang chuc (Bo yeu cau 22/11/2026): moi luot tong ket doc kenh
    # thang-chuc va gan nhom KPI moi vao state; nguoi duoc thang chuc se
    # xet nguong va len bang theo nhom moi ngay trong luot nay.
    promo_state = load_promo_state()
    promos = parse_promotions(
        fetch_messages(cfg["promotion_channel_id"], max_pages=2))
    promotions = apply_promotions(kpi_state["people"], promos,
                                  day.date(), promo_state)

    def effective_amount(key, raw, group):
        if group in MERGE_GROUPS:
            return raw + day_amounts.get(key, 0)
        return raw

    def person_group(key, uid):
        # Nhom trong state KPI (da cap nhat theo thang chuc) uu tien hon
        # tien to role Discord.
        return (kpi_state["people"].get(key, {}).get("group")
                or PREFIX_TO_KPI_GROUP.get(roster[uid]["prefix"], "Helper"))

    today_help = {}
    for uid, e in reported.items():
        key = canon_key(roster[uid]["clean_name"])
        today_help[key] = effective_amount(key, e["amount"],
                                           person_group(key, uid))
    for e in extra.values():
        key = canon_key(e["display_name"])
        grp = kpi_state["people"].get(key, {}).get("group")
        today_help[key] = effective_amount(key, e["amount"], grp)

    # So hien thi tren bang diem danh (da gop ho tro theo luat moi).
    display_amounts = {}
    for uid, e in reported.items():
        key = canon_key(roster[uid]["clean_name"])
        display_amounts[uid] = effective_amount(key, e["amount"],
                                                person_group(key, uid))

    reported_list = sorted(
        ({"name": f"{roster[k]['prefix']} - {roster[k]['clean_name']}",
          "amount": display_amounts[k]} for k in reported),
        key=lambda x: -x["amount"])
    absent = [r for uid, r in roster.items() if uid not in reported and uid not in unreadable]
    safe = [r for r in absent if canon_key(r["clean_name"]) in leave_covered]
    missing = [r for r in absent if canon_key(r["clean_name"]) not in leave_covered]

    # Nghi dai han (Bo bao 26/11/2026, truong hop Kiser Maxter nghi xay nha,
    # don ghi "sau khi xay nha xong" nen khong co ngay lam lai cu the):
    # nguoi trong long_leave_state luon vao Safe khi khong nop don; khi ho
    # nop don tong ket lai thi coi nhu di lam lai binh thuong (bo khoi danh
    # sach, tu do khong nop don se Warning nhu thuong le).
    long_leave = load_long_leave()
    ll_members = long_leave.setdefault("members", {})

    def ll_active(key):
        # Chi ap dung tu ngay bat dau nghi (since) tro di: chay lai tong ket
        # cua ngay truoc khi nghi khong duoc xoa trang thai nghi dai han.
        since = (ll_members.get(key) or {}).get("since")
        if not since:
            return True
        try:
            return day.date() >= datetime.strptime(since, "%d/%m/%Y").date()
        except ValueError:
            return True

    long_leave_returned = []
    for uid in reported:
        key = canon_key(roster[uid]["clean_name"])
        if key in ll_members and ll_active(key):
            del ll_members[key]
            long_leave_returned.append(roster[uid]["clean_name"])
    long_leave_safe = [r["clean_name"] for r in absent
                       if canon_key(r["clean_name"]) in ll_members
                       and ll_active(canon_key(r["clean_name"]))]
    if long_leave_safe:
        safe_keys = {canon_key(r["clean_name"]) for r in safe}
        for r in absent:
            key = canon_key(r["clean_name"])
            if key in ll_members and ll_active(key) and key not in safe_keys:
                safe.append(r)
        missing = [r for r in missing
                   if not (canon_key(r["clean_name"]) in ll_members
                           and ll_active(canon_key(r["clean_name"])))]
    if post:
        save_long_leave(long_leave)
    total = sum(display_amounts.values())

    # Du lieu help thuan tung thanh vien (Bo yeu cau 04/12/2026): ghi so help
    # trong ngay (so ghi trong don, chua gop ho tro) cua ngay tong ket vao
    # help_log_state.json, khoa theo ngay nen chay lai cung ngay khong nhan
    # doi; tu do tinh tong help tu dau thang den ngay tong ket de bao cao.
    help_log = load_help_log()
    help_log.setdefault("days", {})
    help_log.setdefault("names", {})
    raw_day = {}
    for r in roster.values():
        help_log["names"][canon_key(r["clean_name"])] = r["clean_name"]
    for uid, e in reported.items():
        key = canon_key(roster[uid]["clean_name"])
        raw_day[key] = e["amount"]
    help_log["days"][date_str] = raw_day
    if post:
        save_help_log(help_log)
    month_totals = {}
    for dstr, amounts in help_log["days"].items():
        try:
            d = datetime.strptime(dstr, "%d/%m/%Y")
        except ValueError:
            continue
        if (d.month, d.year) == (day.month, day.year):
            for k, v in amounts.items():
                month_totals[k] = month_totals.get(k, 0) + v
    roster_keys = {canon_key(r["clean_name"]) for r in roster.values()}
    for k in roster_keys:
        month_totals.setdefault(k, 0)
    log_names = help_log["names"]
    help_data = {
        "day": {log_names.get(k, k): raw_day.get(k, 0)
                for k in sorted(roster_keys,
                                key=lambda k: -raw_day.get(k, 0))},
        "month": {log_names.get(k, k): v for k, v in
                  sorted(month_totals.items(), key=lambda kv: -kv[1])},
    }

    # Bang theo mau Bo chot: tag role STAFF TEAM, tieu de ngay, 3 muc theo nhom
    # role, muc Warning tag nhung nguoi khong nop don.
    lines = [f"<@&{STAFF_TEAM_ROLE_ID}> ",
             f"                **< {day.strftime('%d')} | {day.strftime('%m')} | {day.year} >**",
             " ━━━━━━━━━━━━━━━━━━━━━━━"]
    for sec_name, _roles in SECTIONS:
        lines.append(f"           **< {sec_name} >**")
        lines.append("")
        sec_ids = [uid for uid in reported if roster[uid]["section"] == sec_name]
        sec_ids.sort(key=lambda uid: -display_amounts[uid])
        if sec_ids:
            for uid in sec_ids:
                r = roster[uid]
                lines.append(f"{r['prefix']} - {r['clean_name']}: {display_amounts[uid]}")
        else:
            lines.append("(chưa có ai tổng kết)")
        lines.append("━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append("                  ⚠ **Warning**")
    lines.append("")
    warn_ids = [r["discord_id"] for r in missing] + list(unreadable.keys())
    if warn_ids:
        lines += [f"<@{uid}>" for uid in warn_ids]
    else:
        lines.append("(không có)")
    lines.append("━━━━━━━━━━━━━━━━━━━━━━━")
    lines.append(" ")
    lines.append("                     **☻Safe**")
    lines.append("")
    if safe:
        sec_order = {name: i for i, (name, _r) in enumerate(SECTIONS)}
        safe_sorted = sorted(safe, key=lambda r: (sec_order.get(r["section"], 9),
                                                  r["clean_name"].lower()))
        lines += [f"{r['prefix']} - {r['clean_name']}" for r in safe_sorted]
    else:
        lines.append("(không có)")
    if extra:
        lines += ["", "Ngoài danh sách role hiện tại:"]
        lines += [f"- {v['display_name']}: {v['amount']}" for v in extra.values()]

    text = "\n".join(lines)
    result = {"date": date_str, "total": total, "reported": reported_list,
              "safe": [r["clean_name"] for r in safe],
              "missing": [r["clean_name"] for r in missing],
              "unreadable": [roster[k]["clean_name"] for k in unreadable],
              "extra": list(extra.values()), "already_posted": already,
              "replaced": replaced, "promotions": promotions,
              "long_leave_safe": long_leave_safe,
              "long_leave_returned": long_leave_returned,
              "help_data": help_data,
              "posted": False, "text": text}

    # KPI doi ngu: kpi_state da load o tren (chay thu thi tinh tren ban sao,
    # khong ghi state); today_help o tren da gop ho tro theo luat moi.
    kpi_text, kpi_info = apply_kpi(kpi_state, roster, today_help, date_str, day)
    kpi_marker = f"Update KPI {day.strftime('%d')}/{day.strftime('%m')}/{day.year}"
    kpi_channel_id = cfg["kpi_channel_id"]
    kpi_msgs = [m for m in fetch_messages(kpi_channel_id, max_pages=2)
                if m["author"]["id"] == BOT_ID
                and "KPI ĐỘI NGŨ" in (m.get("content") or "")
                and kpi_marker in (m.get("content") or "")]
    kpi_already = bool(kpi_msgs)
    kpi_replaced = []
    if post and replace and kpi_msgs:
        for m in kpi_msgs:
            st, _d = discord_api.call(
                "DELETE", f"/channels/{kpi_channel_id}/messages/{m['id']}")
            if st in (200, 204):
                kpi_replaced.append(m["id"])
        if kpi_replaced:
            kpi_already = False
    if post and not skip_kpi and not support_only:
        save_kpi_state(kpi_state)
        save_promo_state(promo_state)
    result["kpi"] = {**kpi_info, "already_posted": kpi_already,
                     "replaced": kpi_replaced, "posted": False,
                     "skipped": skip_kpi or support_only, "text": kpi_text}

    if post and not already and not kpi_only and not support_only:
        status, data = discord_api.call(
            "POST", f"/channels/{channel_id}/messages", {"content": text})
        if status not in (200, 201):
            raise RuntimeError(f"send loi {status}: {data}")
        result["posted"] = True
        result["message_id"] = data.get("id")

    if post and not kpi_already and not skip_kpi and not support_only:
        status, data = discord_api.call_with_file(
            f"/channels/{kpi_channel_id}/messages", {"content": kpi_text},
            KPI_BANNER_PATH, filename="kpi_banner.png")
        if status not in (200, 201):
            raise RuntimeError(f"send KPI loi {status}: {data}")
        result["kpi"]["posted"] = True
        result["kpi"]["message_id"] = data.get("id")

    # Tong ket ho tro: doc don trong kenh tong-ket-ho-tro, cong luot theo ngay.
    support_active = not skip_support and not kpi_only
    if not support_active:
        result["support"] = {"skipped": True}
    else:
        support_channel_id = cfg["support_channel_id"]
        # day_amounts va support_msgs da lay tu dau summarize() de gop vao
        # bang diem danh/KPI; dung lai o day, khong doc kenh lan nua.

        sup_state = load_support_state()
        if not post:
            sup_state = copy.deepcopy(sup_state)
        # Gan nhom moi theo thang chuc cho bang ho tro (thay doi da bao o
        # buoc KPI; o day chi cap nhat nhom, khong bao lai).
        apply_promotions(sup_state["people"], promos, day.date(), promo_state)
        # Dong bo nhom tu state KPI (gom ca thang chuc tu dong theo moc
        # KPI tich luy o buoc KPI): nguoi vua len Helper/Support thi duoc
        # ghi trong bang ho tro ngay, ke ca khi role Discord chua doi.
        for key, p in kpi_state["people"].items():
            if key in sup_state["people"]:
                sup_state["people"][key]["group"] = p["group"]
            elif p["group"] in ("Advisors", "Support", "Helper"):
                sup_state["people"][key] = {"name": p["name"],
                                            "group": p["group"], "total": 0}
        sup_text, sup_info = apply_support(
            sup_state, roster, day_amounts, date_str, day)
        sup_marker = (f"UPDATE HỖ TRỢ {day.strftime('%d')}/{day.strftime('%m')}"
                      f" / {day.year}")
        sup_old = [m for m in support_msgs
                   if m["author"]["id"] == BOT_ID
                   and "TỔNG KẾT HỖ TRỢ" in (m.get("content") or "")
                   and sup_marker in (m.get("content") or "")]
        sup_already = bool(sup_old)
        sup_replaced = []
        if post and replace and sup_old:
            for m in sup_old:
                st, _d = discord_api.call(
                    "DELETE", f"/channels/{support_channel_id}/messages/{m['id']}")
                if st in (200, 204):
                    sup_replaced.append(m["id"])
            if sup_replaced:
                sup_already = False
        if post:
            save_support_state(sup_state)
            save_promo_state(promo_state)
        result["support"] = {**sup_info, "already_posted": sup_already,
                             "replaced": sup_replaced, "posted": False,
                             "text": sup_text}
        if post and not sup_already:
            status, data = discord_api.call(
                "POST", f"/channels/{support_channel_id}/messages",
                {"content": sup_text})
            if status not in (200, 201):
                raise RuntimeError(f"send ho tro loi {status}: {data}")
            result["support"]["posted"] = True
            result["support"]["message_id"] = data.get("id")
    return result


def seconds_to_wait_past_midnight(now):
    """Neu now nam trong 10 phut cuoi ngay (23:50-24:00) thi tra so giay can
    cho den 00:00:05 ngay hom sau, nguoc lai tra 0. Phong truong hop lich bi
    kich hoat som truoc 00:00 khien ngay tong ket bi tinh nham sang ngay chua
    ket thuc (da xay ra dem 20/11/2026; Bo duyet them buoc cho nay)."""
    if now.hour == 23 and now.minute >= 50:
        target = (now + timedelta(days=1)).replace(
            hour=0, minute=0, second=5, microsecond=0)
        return max(0.0, (target - now).total_seconds())
    return 0.0


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--date", default="", help="dd/MM/yyyy, mac dinh hom qua")
    p.add_argument("--post", action="store_true")
    p.add_argument("--replace", action="store_true",
                   help="neu ngay do da co bang cua STAFF BOT thi xoa bang cu va dang lai")
    p.add_argument("--skip-kpi", action="store_true",
                   help="chi lam bang diem danh, khong tinh/khong dang KPI")
    p.add_argument("--kpi-only", action="store_true",
                   help="chi tinh va dang KPI, khong dang bang diem danh")
    p.add_argument("--skip-support", action="store_true",
                   help="khong tinh/khong dang bang ho tro")
    p.add_argument("--support-only", action="store_true",
                   help="chi tinh va dang bang ho tro")
    args = p.parse_args()
    if args.post and not args.date:
        wait = seconds_to_wait_past_midnight(datetime.now(TZ))
        if wait > 0:
            print(f"Bi kich hoat som truoc 00:00, cho {wait:.0f} giay qua "
                  f"00:00 roi moi tinh ngay...", file=sys.stderr)
            time.sleep(wait)
    date_str = args.date or (datetime.now(TZ) - timedelta(days=1)).strftime("%d/%m/%Y")
    result = summarize(date_str, post=args.post, replace=args.replace,
                       skip_kpi=args.skip_kpi, kpi_only=args.kpi_only,
                       skip_support=args.skip_support,
                       support_only=args.support_only)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
