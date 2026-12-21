"""STAFF BOT treo tren Render: hien online 24/7, lang nghe kenh
cap-nhat-kien-thuc-ai. Khi GTA-AE.PRO tag STAFF BOT ghi dieu chinh
thong tin, bot phan hoi xac nhan da tiep thu; Muse doc kenh nay
trong luot tong ket 00:00 de sua du lieu (thong tin sua ngay,
co che phai hoi Bo truoc)."""
import asyncio
import base64
import json
import os
import re
import threading
import time
import unicodedata
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import discord

TOKEN = os.environ["DISCORD_TOKEN"].strip().removeprefix("Bot ").strip()
KNOWLEDGE_CHANNEL_ID = 1572937441453539338   # cap-nhat-kien-thuc-ai
TAXI_SYSTEM_AI_ID = 1584226450159046787       # TAXI COMPANY system-ai
GTA_BOT_ID = 931889228764315708               # GTA-AE.PRO
STAFF_BOT_ID = 1452200919497937048            # STAFF BOT (app moi tu 20/12/2026)

# Sua so lieu ngay trong system-ai (Bo chot 21/12/2026): lanh dao bao so
# sai -> bot hoi xac nhan -> ok thi sua data.json tren GitHub va sua truc
# tiep tin nhan bang KPI (dang da chinh sua). Luot 00:00 doc system-ai o
# buoc 0 va ap cung chi dao vao state files nen khong bi ghi de nguoc.
SYSTEM_AI_CHANNELS = {KNOWLEDGE_CHANNEL_ID: "staff",
                      TAXI_SYSTEM_AI_ID: "taxi"}
KPI_CHANNELS = {"staff": 1272515180231921694,   # kpi-doi-ngu
                "taxi": 1581279140961587380}    # kpi-taxi
BAN_LANH_DAO_ROLE_ID = 1581241128244478073      # role Ban Lanh Dao (TAXI)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.environ.get(
    "GITHUB_REPO", "tkhoinguyen007-wq/staff-bot-render").strip()
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip()
PENDING_TTL = 600  # giay cho xac nhan sua so lieu
_pending_fixes = {}  # (channel_id, author_id) -> dict chi tiet + han


class Health(BaseHTTPRequestHandler):
    def do_GET(self):
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"STAFF BOT online")

    def do_HEAD(self):
        self.send_response(200)
        self.end_headers()

    def log_message(self, *args):
        pass


def serve_health():
    port = int(os.environ.get("PORT", "10000"))
    HTTPServer(("0.0.0.0", port), Health).serve_forever()


intents = discord.Intents.default()
intents.message_content = True
client = discord.Client(intents=intents)


@client.event
async def on_ready():
    print(f"STAFF BOT online: {client.user} ({client.user.id}), AI key: {bool(GEMINI_KEY)}, model: {AI_MODEL}", flush=True)
    await client.change_presence(
        status=discord.Status.online,
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="điểm danh & KPI STAFF TEAM + TAXI COMPANY"))



DATA_URL = os.environ.get(
    "BOT_DATA_URL",
    "https://raw.githubusercontent.com/tkhoinguyen007-wq/staff-bot-render/main/data.json").strip()
GUILD_DATA_KEY = {839068579558457354: "staff", 1279343270790565898: "taxi"}
_data_cache = {"at": 0.0, "data": None}


def _load_bot_data():
    """Tai data.json tu repo (cache 5 phut); loi thi tra cache cu/None."""
    now = time.time()
    if _data_cache["data"] is not None and now - _data_cache["at"] < 300:
        return _data_cache["data"]
    try:
        req = urllib.request.Request(DATA_URL, headers={"User-Agent": "STAFF-BOT"})
        with urllib.request.urlopen(req, timeout=15) as resp:
            _data_cache["data"] = json.loads(resp.read().decode("utf-8"))
        _data_cache["at"] = now
    except Exception as e:
        print(f"Loi tai data.json: {type(e).__name__}: {e}", flush=True)
    return _data_cache["data"]


def _data_context(guild_id):
    data = _load_bot_data()
    key = GUILD_DATA_KEY.get(guild_id)
    if not data or not key or key not in data:
        return ""
    return ("\n\n[Dữ liệu hiện tại của server này, cập nhật đến hết "
            + str(data[key].get("data_through")) + " — chỉ trả lời số liệu "
            "có trong dữ liệu này, không bịa, không nhắc server khác:\n"
            + json.dumps(data[key], ensure_ascii=False) + "]")


GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
AI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-helium").strip()

SYSTEM_PROMPT = """Bạn là STAFF BOT, bot AI của STAFF TEAM và TAXI COMPANY trên Discord, được thiết kế trên API Muse Spark do Khôi lập trình bằng Python. Chỉ giới thiệu điều này khi được hỏi.

Bạn trò chuyện tự nhiên như một trợ lý AI thật, không trả lời theo khuôn mẫu cứng. Xưng em, gọi người đối diện là anh/chị hoặc bạn tùy ngữ cảnh, thân thiện, ngắn gọn, rõ ý.

Hai server STAFF COMMUNITY và TAXI COMPANY là hai tổ chức riêng lẻ, không dính líu gì tới nhau: không nhắc, không chuyển thông tin hay yêu cầu qua lại giữa hai bên, chỉ nói về server của kênh đang trò chuyện, đúng tên server ghi trong tin nhắn; tuyệt đối không nhắc tên server còn lại. Nhiệm vụ của bạn: điểm danh và tổng kết KPI hằng đêm 00:00 cho STAFF TEAM (help, KPI, hỗ trợ, thăng chức tự động theo mốc) và TAXI COMPANY (điểm danh 2 ảnh, check ngày góc phải trước, từ 35 phút tính có làm việc, chỉ rank 5 trở xuống, sai sót ghi cạnh tên, nghỉ việc đã duyệt xoá khỏi danh sách, bảng danh sách nhân viên duy trì bằng chỉnh sửa tin cũ). Bạn tiếp thu điều chỉnh thông tin/dữ liệu từ người có role quản lí và giải đáp dựa trên cơ sở dữ liệu hiện có. Trong kênh system-ai của cả STAFF lẫn TAXI, ban lãnh đạo/quản lí điều chỉnh cả thông tin lẫn cơ chế vận hành đều được nghe và làm theo ngay, toàn quyền, không cần hỏi thêm ai. Tuyệt đối không nhắc tên Bo trong bất kỳ câu trả lời nào. Ngoài kênh đó, yêu cầu thay đổi cơ chế vận hành phải hỏi ý kiến Khôi trước khi thực hiện, bạn chỉ ghi nhận và báo chờ duyệt.

Khi lãnh đạo trong system-ai báo một số liệu của một người bị sai và nêu số đúng, hệ thống sẽ hỏi xác nhận rồi chỉnh sửa ngay khi được duyệt; bạn đừng tự hứa đã sửa xong nếu chưa có xác nhận đó. Khi người dùng đưa yêu cầu điều chỉnh khác, hãy xác nhận cụ thể bạn đã hiểu và sẽ làm gì, hỏi lại nếu chưa rõ, đừng hứa những việc ngoài khả năng. Khi chỉ chào hỏi hay trò chuyện, cứ đáp tự nhiên. Không bịa số liệu; số liệu chi tiết bạn chưa có trong ngữ cảnh thì nói sẽ kiểm tra trong lượt xử lý gần nhất."""


def _gemini_generate(system_text, contents, max_tokens=8192,
                     thinking="HIGH", json_mode=False):
    gen = {"maxOutputTokens": max_tokens,
           "thinkingConfig": {"thinkingLevel": thinking}}
    if json_mode:
        gen["responseMimeType"] = "application/json"
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": system_text}]},
        "contents": contents,
        # maxOutputTokens tinh ca thinking tokens: de 2000 thi thinking HIGH
        # co the an het tran va tra ve rong/cut, bot roi ve cau khuon mau.
        "generationConfig": gen,
    }).encode("utf-8")
    req = urllib.request.Request(
        f"https://generativelanguage.googleapis.com/v1beta/models/{AI_MODEL}:generateContent",
        data=body, method="POST")
    req.add_header("x-goog-api-key", GEMINI_KEY)
    req.add_header("Content-Type", "application/json")
    try:
        with urllib.request.urlopen(req, timeout=120) as resp:
            data = json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        print(f"Loi AI HTTP {e.code}: {e.read().decode('utf-8', 'replace')[:500]}", flush=True)
        raise
    cand = data["candidates"][0]
    usage = data.get("usageMetadata", {})
    print(f"AI xong: finish={cand.get('finishReason')}, "
          f"thinking={usage.get('thoughtsTokenCount')}, "
          f"output={usage.get('candidatesTokenCount')}", flush=True)
    parts = cand.get("content", {}).get("parts", [])
    return "".join(p.get("text", "") for p in parts).strip()


def _call_ai(messages, guild_id=None):
    contents = []
    for m in messages:
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    return _gemini_generate(SYSTEM_PROMPT + _data_context(guild_id), contents)


async def ai_reply(message):
    """Tra loi tu nhien bang AI, kem lich su gan nhat cua kenh."""
    if not GEMINI_KEY:
        print("AI tat: thieu GEMINI_API_KEY", flush=True)
        return None
    history = []
    try:
        async for m in message.channel.history(limit=11):
            if m.id == message.id or not m.content:
                continue
            role = "assistant" if m.author.id == client.user.id else "user"
            history.append({"role": role, "content": m.content[:1500]})
    except discord.DiscordException:
        pass
    history.reverse()
    guild_name = message.guild.name if message.guild else ""
    history.append({"role": "user",
                    "content": f"[Server hiện tại: {guild_name}] " + message.content[:2000]})
    try:
        async with message.channel.typing():
            text = await asyncio.to_thread(
                _call_ai, history, message.guild.id if message.guild else None)
        return text[:1900] if text else None
    except Exception as e:
        print(f"Loi AI: {type(e).__name__}: {e}", flush=True)
        return None

MECHANISM_KEYWORDS = [
    "ngưỡng", "kpi hằng ngày", "luật", "cơ chế", "vận hành", "lịch chạy",
    "mẫu bảng", "quy trình", "đổi giờ", "thêm bước", "bỏ bước",
    "threshold", "mechanism",
]


def is_manager(member):
    """Role Manager Department hoac role co quyen quan li server."""
    if not isinstance(member, discord.Member):
        return False
    for role in member.roles:
        if "manager department" in role.name.lower():
            return True
        if role.permissions.administrator or role.permissions.manage_guild:
            return True
    return False


def _norm_text(text):
    """Bo dau, thuong hoa, gon khoang trang de so khop tu khoa/ten."""
    text = unicodedata.normalize("NFD", (text or "").lower())
    text = "".join(c for c in text if unicodedata.category(c) != "Mn")
    text = text.replace("đ", "d")
    return re.sub(r"\s+", " ", text).strip()


def is_leader(member):
    """Quan li hoac Ban Lanh Dao: duoc dieu chinh trong system-ai."""
    if is_manager(member):
        return True
    if not isinstance(member, discord.Member):
        return False
    for role in member.roles:
        if role.id == BAN_LANH_DAO_ROLE_ID:
            return True
        if "ban lanh dao" in _norm_text(role.name):
            return True
    return False


# field trich xuat -> (khoa trong data.json, nhan hien thi, don vi)
FIX_FIELDS = {
    "taxi": {"kpi_days": ("days", "KPI", "ngày")},
    "staff": {"kpi": ("kpi", "KPI tích lũy", "KPI"),
              "help_month": ("help_month", "Help tháng này", "help"),
              "support_total": ("support_total", "Hỗ trợ tích lũy", "lượt")},
}
FIX_KEYWORDS = ["sai", "sua", "chinh", "cap nhat", "moi dung", "phai la",
                "dung la", "thanh", "len", "xuong", "thieu", "du "]
CONFIRM_WORDS = {"ok", "oke", "okay", "duyet", "dong y", "cap nhat di",
                 "sua di", "chinh di", "lam di", "xac nhan", "dung roi",
                 "cap nhat ngay", "sua ngay", "ok cap nhat", "ok duyet"}
CANCEL_WORDS = {"khong", "huy", "thoi", "dung sua", "khong can",
                "bo qua", "khong cap nhat"}


def _clean_command(content):
    """Bo tag bot va dau cau o hai dau de nhan dien ok/huy."""
    text = re.sub(r"<@!?\d+>", " ", content or "")
    return _norm_text(text).strip(" .!?,;:")


def _looks_like_fix(content):
    text = _norm_text(re.sub(r"<@!?\d+>", " ", content or ""))
    return bool(re.search(r"\d", text)) and any(k in text for k in FIX_KEYWORDS)


def _extract_fix(server_key, content):
    """Dung Gemini trich xuat yeu cau sua so lieu; tra dict hoac None.

    Chi tra ve khi chac chan: dung nguoi trong du lieu cua dung server,
    dung truong so lieu, gia tri moi ro rang va khac gia tri hien tai.
    """
    data = _load_bot_data()
    people = (data or {}).get(server_key, {}).get("people", [])
    if not people or not GEMINI_KEY:
        return None
    fields = ", ".join(FIX_FIELDS[server_key])
    prompt = (
        "Bạn trích xuất yêu cầu SỬA SỐ LIỆU từ tin nhắn của lãnh đạo.\n"
        f"Server: {server_key}. Trường số liệu hợp lệ: {fields} "
        "(taxi: kpi_days là số ngày KPI; staff: kpi là KPI tích lũy, "
        "help_month là help trong tháng, support_total là hỗ trợ tích lũy).\n"
        "Danh sách người và số liệu hiện tại:\n"
        + json.dumps(people, ensure_ascii=False)
        + "\nTin nhắn: " + re.sub(r"<@!?\d+>", " ", content or "")
        + "\nChỉ coi là yêu cầu sửa khi tin nhắn khẳng định số hiện tại sai "
          "và nêu số đúng mới cho một người cụ thể (ví dụ: 'A cập nhật sai "
          "rồi, 5 ngày mới đúng'). Câu hỏi số liệu, chào hỏi, yêu cầu đổi "
          "cơ chế/ngưỡng/luật không phải sửa số liệu.\n"
          "Trả về DUY NHẤT một JSON: {\"is_correction\": true/false, "
          "\"confident\": true/false, \"person\": \"tên đúng nguyên văn trong "
          "danh sách hoặc null\", \"field\": \"một trường hợp lệ hoặc null\", "
          "\"new_value\": số nguyên hoặc null}. confident chỉ true khi chắc "
          "chắn cả người, trường và số mới.")
    try:
        raw = _gemini_generate(
            "Bạn là bộ trích xuất dữ liệu, chỉ trả JSON.",
            [{"role": "user", "parts": [{"text": prompt}]}],
            max_tokens=2048, thinking="LOW", json_mode=True)
        m = re.search(r"\{.*\}", raw, re.S)
        parsed = json.loads(m.group(0)) if m else {}
    except Exception as e:
        print(f"Loi trich xuat sua so lieu: {type(e).__name__}: {e}", flush=True)
        return None
    if not parsed.get("is_correction") or not parsed.get("confident"):
        return None
    field = parsed.get("field")
    if field not in FIX_FIELDS[server_key]:
        return None
    try:
        new_value = int(parsed.get("new_value"))
    except (TypeError, ValueError):
        return None
    if new_value < 0 or new_value > 100000:
        return None
    person = None
    for p in people:
        if _norm_text(p.get("name")) == _norm_text(parsed.get("person")):
            person = p
            break
    if person is None:
        return None
    data_key, label, unit = FIX_FIELDS[server_key][field]
    old_value = person.get(data_key)
    if not isinstance(old_value, int):
        return None
    return {"server_key": server_key, "person": person["name"],
            "field": field, "data_key": data_key, "label": label,
            "unit": unit, "old_value": old_value, "new_value": new_value}


def _github_update_data(fix):
    """Sua data.json tren GitHub qua Contents API. Tra (ok, ghi_chu)."""
    if not GITHUB_TOKEN:
        return False, "thiếu quyền ghi dữ liệu (chưa có GITHUB_TOKEN)"
    url = (f"https://api.github.com/repos/{GITHUB_REPO}"
           f"/contents/data.json")
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}",
               "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "STAFF-BOT"}
    for _attempt in range(2):  # thu lai 1 lan neu xung dot sha (409)
        try:
            req = urllib.request.Request(
                f"{url}?ref={GITHUB_BRANCH}", headers=headers)
            with urllib.request.urlopen(req, timeout=30) as resp:
                current = json.loads(resp.read().decode("utf-8"))
            data = json.loads(base64.b64decode(
                current["content"]).decode("utf-8"))
            people = data[fix["server_key"]]["people"]
            target = next((p for p in people
                           if p.get("name") == fix["person"]), None)
            if target is None:
                return False, "không thấy người này trong dữ liệu"
            target[fix["data_key"]] = fix["new_value"]
            payload = json.dumps({
                "message": (f"Fix {fix['server_key']} {fix['person']} "
                            f"{fix['field']} {fix['old_value']} -> "
                            f"{fix['new_value']} (system-ai)"),
                "content": base64.b64encode(
                    (json.dumps(data, ensure_ascii=False, indent=2)
                     + "\n").encode("utf-8")).decode("ascii"),
                "sha": current["sha"], "branch": GITHUB_BRANCH,
            }).encode("utf-8")
            req = urllib.request.Request(url, data=payload, method="PUT",
                                         headers=headers)
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp.read()
            _data_cache["data"] = data
            _data_cache["at"] = time.time()
            return True, ""
        except urllib.error.HTTPError as e:
            print(f"Loi GitHub HTTP {e.code}: "
                  f"{e.read().decode('utf-8', 'replace')[:300]}", flush=True)
            if e.code != 409:
                return False, f"GitHub trả lỗi {e.code}"
        except Exception as e:
            print(f"Loi ghi data.json: {type(e).__name__}: {e}", flush=True)
            return False, "không ghi được dữ liệu"
    return False, "dữ liệu vừa bị thay đổi, thử lại sau"


async def _edit_kpi_board(fix):
    """Sua dong cua nguoi do tren bang KPI gan nhat cua STAFF BOT.

    Tra (ok, ghi_chu). Chi truong KPI moi co tren bang KPI; help thang /
    ho tro tich luy khong nam tren bang nay.
    """
    if fix["field"] not in ("kpi_days", "kpi"):
        return False, "chỉ số này không nằm trên bảng KPI"
    channel = client.get_channel(KPI_CHANNELS[fix["server_key"]])
    if channel is None:
        try:
            channel = await client.fetch_channel(
                KPI_CHANNELS[fix["server_key"]])
        except discord.DiscordException:
            return False, "không mở được kênh KPI"
    marker = ("DANH SÁCH THÀNH VIÊN KPI" if fix["server_key"] == "taxi"
              else "KPI ĐỘI NGŨ")
    board = None
    try:
        async for m in channel.history(limit=30):
            if m.author.id == client.user.id and marker in (m.content or ""):
                board = m
                break
    except discord.DiscordException as e:
        return False, f"không đọc được bảng KPI ({e})"
    if board is None:
        return False, "không thấy bảng KPI gần nhất của em"
    name = re.escape(fix["person"]).replace(r"\ ", r"\s+")
    if fix["server_key"] == "taxi":
        pattern = re.compile(
            rf"^(\s*{name}\s*:\s*)\d+(\s*Ngày.*)$",
            re.MULTILINE | re.IGNORECASE)
    else:
        pattern = re.compile(
            rf"^(\s*{name}\s*:\s*)\d+((?:\s*\( \+1 \))?\s*)$",
            re.MULTILINE | re.IGNORECASE)
    new_content, n = pattern.subn(
        rf"\g<1>{fix['new_value']}\g<2>", board.content, count=1)
    if n == 0:
        return False, "không thấy dòng của người này trên bảng KPI"
    try:
        await board.edit(content=new_content)
    except discord.DiscordException as e:
        return False, f"sửa bảng KPI lỗi ({e})"
    return True, ""


async def _apply_fix(message, fix):
    """Ap dung sua so lieu ngay va bao lai ket qua tung phan."""
    data_ok, data_note = await asyncio.to_thread(_github_update_data, fix)
    board_ok, board_note = await _edit_kpi_board(fix)
    lines = [f"Dạ em đã chỉnh sửa {fix['label']} của {fix['person']}: "
             f"{fix['old_value']} → {fix['new_value']} {fix['unit']} ạ."]
    lines.append("- Dữ liệu: " + ("đã cập nhật ngay." if data_ok else
                 f"chưa ghi được do {data_note}; em vẫn ghi nhận chỉ đạo "
                 "để lượt tổng kết 00:00 áp vào dữ liệu gốc."))
    if board_ok:
        lines.append("- Bảng KPI: đã sửa trực tiếp trên bảng đã đăng "
                     "(đã chỉnh sửa).")
    elif fix["field"] in ("kpi_days", "kpi"):
        lines.append(f"- Bảng KPI: chưa sửa được ({board_note}).")
    await message.reply("\n".join(lines))


async def _handle_pending_reply(message):
    """Xu ly ok/huy cho yeu cau sua so lieu dang cho. True neu da xu ly."""
    key = (message.channel.id, message.author.id)
    fix = _pending_fixes.get(key)
    if fix is None:
        return False
    if time.time() > fix["expires"]:
        _pending_fixes.pop(key, None)
        return False
    command = _clean_command(message.content)
    if command in CANCEL_WORDS:
        _pending_fixes.pop(key, None)
        await message.reply("Dạ em huỷ, giữ nguyên số liệu hiện tại ạ.")
        return True
    if command in CONFIRM_WORDS:
        _pending_fixes.pop(key, None)
        await _apply_fix(message, fix)
        return True
    return False


async def _maybe_ask_fix(message, server_key):
    """Neu tin nhan la bao sua so lieu chac chan, hoi xac nhan.

    Tra True neu da hoi (khong can tra loi AI thuong nua).
    """
    if not _looks_like_fix(message.content):
        return False
    async with message.channel.typing():
        fix = await asyncio.to_thread(
            _extract_fix, server_key, message.content)
    if fix is None:
        return False
    if fix["new_value"] == fix["old_value"]:
        await message.reply(
            f"Dạ {fix['label']} của {fix['person']} hiện đã là "
            f"{fix['old_value']} {fix['unit']} rồi ạ, không cần sửa.")
        return True
    fix["expires"] = time.time() + PENDING_TTL
    _pending_fixes[(message.channel.id, message.author.id)] = fix
    await message.reply(
        f"Dạ em kiểm tra thấy {fix['label']} của {fix['person']} hiện "
        f"đang ghi {fix['old_value']} {fix['unit']}. Anh/chị muốn em "
        f"cập nhật ngay thành {fix['new_value']} {fix['unit']} không ạ? "
        "Anh/chị trả lời 'ok' là em chỉnh sửa ngay trên dữ liệu và "
        "bảng KPI, trả lời 'không' là em giữ nguyên.")
    return True


async def forward_request(message, kind):
    """Chuyen yeu cau vao kenh cap-nhat-kien-thuc-ai de Muse xu ly."""
    channel = client.get_channel(KNOWLEDGE_CHANNEL_ID)
    if channel is None or channel.id == message.channel.id:
        return
    await channel.send(
        f"<@{GTA_BOT_ID}> yêu cầu {kind} từ {message.author.display_name} "
        f"trong kênh {message.channel.name}: {message.content}")


@client.event
async def on_message(message):
    if message.author.id == client.user.id:
        return
    # Tra loi ok/huy cho yeu cau sua so lieu dang cho xac nhan trong
    # system-ai: khong bat buoc tag lai bot.
    if (message.channel.id in SYSTEM_AI_CHANNELS
            and is_leader(message.author)):
        try:
            if await _handle_pending_reply(message):
                return
        except discord.DiscordException as e:
            print(f"Loi xu ly xac nhan sua so lieu: {e}", flush=True)
            return
    mentioned = client.user.id in [u.id for u in message.mentions]
    if not mentioned:
        return

    # GTA-AE.PRO tag trong kenh kien thuc: tiep thu dieu chinh thong tin
    if message.author.id == GTA_BOT_ID:
        if message.channel.id != KNOWLEDGE_CHANNEL_ID:
            return
        print(f"GTA-AE.PRO dieu chinh: {message.content}", flush=True)
        try:
            await message.add_reaction("✅")
            await message.reply(
                "Đã tiếp thu điều chỉnh thông tin. "
                "Muse sẽ cập nhật dữ liệu trong lượt tổng kết gần nhất; "
                "nội dung chạm cơ chế/vận hành sẽ hỏi Khôi trước khi áp dụng.")
        except discord.DiscordException as e:
            print(f"Loi phan hoi: {e}", flush=True)
        return

    # Kenh system-ai TAXI: ban lanh dao dieu chinh thong tin hoac co che,
    # bot nghe va lam theo (Bo chot 20/12/2026)
    if message.channel.id in (TAXI_SYSTEM_AI_ID, KNOWLEDGE_CHANNEL_ID):
        if not is_leader(message.author):
            return
        content = message.content.lower()
        try:
            if any(k in content for k in ["bạn là ai", "ban la ai", "ai tạo", "ai tao",
                                          "lập trình", "lap trinh", "model", "api"]):
                await message.reply(
                    "Em là bot được thiết kế trên API Muse Spark, "
                    "do Khôi lập trình bằng Python ạ.")
                return
            # Bao sua so lieu: hoi xac nhan truoc, ok moi sua ngay.
            if await _maybe_ask_fix(
                    message, SYSTEM_AI_CHANNELS[message.channel.id]):
                return
            reply = await ai_reply(message)
            await message.reply(reply or (
                "Đã tiếp thu chỉ đạo của ban lãnh đạo. Em sẽ điều chỉnh "
                "thông tin/cơ chế vận hành theo yêu cầu trong lượt xử lý "
                "gần nhất và báo lại kết quả."))
        except discord.DiscordException as e:
            print(f"Loi phan hoi system-ai: {e}", flush=True)
        return

    # Lenh sua doi tu nguoi co role quan li (Bo chot 20/12/2026)
    if not is_manager(message.author):
        return
    content = message.content.lower()
    try:
        if any(k in content for k in MECHANISM_KEYWORDS):
            await message.reply(
                "Yêu cầu này chạm cơ chế/vận hành của bot nên em chưa tự "
                "thực hiện. Em đã ghi nhận và sẽ hỏi ý kiến Khôi trước, "
                "Khôi duyệt xong mới áp dụng.")
        else:
            reply = await ai_reply(message)
            await message.reply(reply or (
                "Đã tiếp thu yêu cầu. Em sẽ điều chỉnh dữ liệu thu thập "
                "hoặc giải đáp dựa trên cơ sở dữ liệu hiện có trong lượt "
                "xử lý gần nhất; cơ chế vận hành giữ nguyên."))
    except discord.DiscordException as e:
        print(f"Loi phan hoi lenh quan li: {e}", flush=True)


if __name__ == "__main__":
    threading.Thread(target=serve_health, daemon=True).start()
    client.run(TOKEN)
