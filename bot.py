"""STAFF BOT treo tren Render: hien online 24/7, lang nghe kenh
cap-nhat-kien-thuc-ai. Khi GTA-AE.PRO tag STAFF BOT ghi dieu chinh
thong tin, bot phan hoi xac nhan da tiep thu; Muse doc kenh nay
trong luot tong ket 00:00 de sua du lieu (thong tin sua ngay,
co che phai hoi Bo truoc)."""
import asyncio
import datetime
import difflib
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

# Sua so lieu ngay trong system-ai (Bo chot 21/12, bo hoi xac nhan
# 22/12/2026): lanh dao keu gi lam do, bot ap ngay vao data.json tren
# GitHub va sua truc tiep tin nhan bang KPI (dang da chinh sua), bao lai
# so cu -> so moi. Luot 00:00 doc system-ai o buoc 0 va ap cung chi dao
# vao state files nen khong bi ghi de nguoc.
SYSTEM_AI_CHANNELS = {KNOWLEDGE_CHANNEL_ID: "staff",
                      TAXI_SYSTEM_AI_ID: "taxi"}
KPI_CHANNELS = {"staff": 1272515180231921694,   # kpi-doi-ngu
                "taxi": 1581279140961587380}    # kpi-taxi
BOARD_CHANNELS = {
    "staff": [858887908584325150,    # tong-ket-hang-ngay (diem danh)
              1272515180231921694,   # kpi-doi-ngu
              1362787541085978734],  # tong-ket-ho-tro
    "taxi": [1581270855680532532,    # diem-danh-lam-viec
             1581279140961587380,    # kpi-taxi
             1581213459268374718]}   # danh-sach-nhan-vien
BAN_LANH_DAO_ROLE_ID = 1581241128244478073      # role Ban Lanh Dao (TAXI)
GITHUB_TOKEN = os.environ.get("GITHUB_TOKEN", "").strip()
GITHUB_REPO = os.environ.get(
    "GITHUB_REPO", "tkhoinguyen007-wq/staff-bot-render").strip()
GITHUB_BRANCH = os.environ.get("GITHUB_BRANCH", "main").strip()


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
AI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-3.5-flash-lite").strip()

SYSTEM_PROMPT = """Bạn là STAFF BOT, bot AI của STAFF TEAM và TAXI COMPANY trên Discord, được thiết kế trên API Muse Spark do Khôi lập trình bằng Python. Chỉ giới thiệu điều này khi được hỏi.

Bạn trò chuyện tự nhiên như một trợ lý AI thật, không trả lời theo khuôn mẫu cứng. Xưng em, gọi người đối diện là anh/chị hoặc bạn tùy ngữ cảnh, thân thiện, ngắn gọn, rõ ý.

Hai server STAFF COMMUNITY và TAXI COMPANY là hai tổ chức riêng lẻ, không dính líu gì tới nhau: không nhắc, không chuyển thông tin hay yêu cầu qua lại giữa hai bên, chỉ nói về server của kênh đang trò chuyện, đúng tên server ghi trong tin nhắn; tuyệt đối không nhắc tên server còn lại. Nhiệm vụ của bạn: điểm danh và tổng kết KPI hằng đêm 00:00 cho STAFF TEAM (help, KPI, hỗ trợ, thăng chức: Helper IS đủ 10 KPI tự lên Helper, Helper/Support phải đậu thi thăng chức mới lên chức vụ mới) và TAXI COMPANY (điểm danh 2 ảnh, check ngày góc phải trước, từ 35 phút tính có làm việc, chỉ miễn người có role Ban Lãnh Đạo, Ban Lãnh Đạo mỗi ngày +1 KPI, sai sót ghi cạnh tên, nghỉ việc đã duyệt xoá khỏi danh sách, bảng danh sách nhân viên duy trì bằng chỉnh sửa tin cũ). Bạn tiếp thu điều chỉnh thông tin/dữ liệu từ người có role quản lí và giải đáp dựa trên cơ sở dữ liệu hiện có. Trong kênh system-ai của cả STAFF lẫn TAXI, ban lãnh đạo/quản lí điều chỉnh cả thông tin lẫn cơ chế vận hành đều được nghe và làm theo ngay, toàn quyền, không cần hỏi thêm ai. Tuyệt đối không nhắc tên Bo trong bất kỳ câu trả lời nào. Ngoài kênh đó, yêu cầu thay đổi cơ chế vận hành mới phải hỏi ý kiến Khôi trước. Khi ngữ cảnh ghi kênh hiện tại là system-ai thì đây chính là kênh system-ai: tuyệt đối không nói yêu cầu nằm ngoài system-ai, không nói chờ Khôi duyệt, hãy xác nhận tiếp thu và áp dụng ngay theo chỉ đạo của ban lãnh đạo.

Trong kênh system-ai, chỉ đạo của ban lãnh đạo là lệnh trực tiếp như chủ hệ thống nói chuyện tại đây: kêu gì làm đó, chỉnh gì phải chỉnh ngay. Bot thực thi ngay mọi điều chỉnh thông tin/cơ chế trong khả năng của mình và xác nhận cụ thể đã làm gì, số cũ -> số mới nếu là số liệu. Tuyệt đối không hỏi lại xác nhận, không nói chờ duyệt, không nói sẽ làm ở lượt gần nhất nếu làm được ngay. Bot thực thi ngay được các lệnh quản trị Discord trong server: tạo/xoá/đổi tên role, tạo/đổi tên kênh, gán/gỡ role, đổi biệt danh, timeout/bỏ timeout, kick/ban thành viên, gửi tin sang kênh khác. Bot sửa được ngay chữ/nội dung trên các bảng đã đăng của mình (điểm danh, KPI, hỗ trợ) khi lãnh đạo bảo sửa chỗ X thành Y. Bot đổi được ngay cơ chế tổng kết khi lãnh đạo ra lệnh trong system-ai: ngưỡng KPI từng nhóm STAFF, phút điểm danh tối thiểu TAXI, chữ ký bảng, giờ tổng kết — bot ghi vào cấu hình cơ chế ngay và áp dụng từ lượt tổng kết gần nhất, đổi chữ ký thì sửa luôn bảng gần nhất. Cấm nói "ngoài khả năng" khi chưa thử làm; việc thật sự không làm được tại chỗ thì nói cụ thể còn thiếu gì, ghi nhận nguyên văn chỉ đạo để hệ thống tổng kết 00:00 áp dụng, không hứa suông đã sửa xong. Khi chỉ chào hỏi hay trò chuyện, cứ đáp tự nhiên. Không bịa số liệu; số liệu chi tiết bạn chưa có trong ngữ cảnh thì nói rõ chưa có trong dữ liệu hiện tại."""


# Chuoi model du phong (21/12/2026): gemini-helium free tier het quota
# 20 request/ngay (HTTP 429) khien bot roi ve cau mau. Thu helium truoc,
# loi thi lan luot gemini-2.5-flash roi gemini-2.5-flash-lite.
AI_FALLBACK_MODELS = ["gemini-2.5-flash", "gemini-2.5-flash-lite", "gemini-helium"]


def _gemini_generate(system_text, contents, max_tokens=8192,
                     thinking="HIGH", json_mode=False):
    models = [AI_MODEL] + [m for m in AI_FALLBACK_MODELS if m != AI_MODEL]
    last_error = None
    for model in models:
        gen = {"maxOutputTokens": max_tokens}
        # thinkingLevel chi dung cho gemini-helium; dong 2.5 dung tham so
        # khac, gui nham se loi 400 nen bo qua de model tu mac dinh.
        if "helium" in model or "3.5" in model:
            gen["thinkingConfig"] = {"thinkingLevel": thinking}
        if json_mode:
            gen["responseMimeType"] = "application/json"
        body = json.dumps({
            "systemInstruction": {"parts": [{"text": system_text}]},
            "contents": contents,
            # maxOutputTokens tinh ca thinking tokens: de 2000 thi thinking
            # HIGH co the an het tran va tra ve rong/cut, bot roi ve cau mau.
            "generationConfig": gen,
        }).encode("utf-8")
        req = urllib.request.Request(
            f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
            data=body, method="POST")
        req.add_header("x-goog-api-key", GEMINI_KEY)
        req.add_header("Content-Type", "application/json")
        try:
            with urllib.request.urlopen(req, timeout=120) as resp:
                data = json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            print(f"Loi AI {model} HTTP {e.code}: "
                  f"{e.read().decode('utf-8', 'replace')[:300]}", flush=True)
            last_error = e
            continue
        except Exception as e:
            print(f"Loi AI {model}: {type(e).__name__}: {e}", flush=True)
            last_error = e
            continue
        try:
            cand = data["candidates"][0]
            parts = cand.get("content", {}).get("parts", [])
            text = "".join(x.get("text", "") for x in parts).strip()
        except (KeyError, IndexError, TypeError) as e:
            print(f"Loi AI {model}: phan hoi khong doc duoc {e}", flush=True)
            last_error = e
            continue
        usage = data.get("usageMetadata", {})
        print(f"AI xong model={model}: finish={cand.get('finishReason')}, "
              f"thinking={usage.get('thoughtsTokenCount')}, "
              f"output={usage.get('candidatesTokenCount')}", flush=True)
        if text:
            return text
        print(f"AI {model} tra ve rong, thu model tiep theo", flush=True)
        last_error = RuntimeError(f"{model} tra ve rong")
    raise last_error or RuntimeError("Khong model AI nao tra loi duoc")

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
    in_system_ai = message.channel.id in SYSTEM_AI_CHANNELS
    context = (f"[Server hiện tại: {guild_name}] "
               f"[Kênh hiện tại: {'system-ai' if in_system_ai else 'thường'}] ")
    history.append({"role": "user",
                    "content": context + message.content[:2000]})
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


# Chu trang tri/small-caps trong ten kenh Discord (vd ᴛʀᴏ̀-ᴄʜᴜʏᴇ̣̂ɴ)
# khong tu phan ra bang NFKD, phai map tay ve chu thuong (loi 22/12/2026:
# bot khong tim thay kenh ╭《💬》ᴛʀᴏ̀-ᴄʜᴜʏᴇ̣̂ɴ).
_DECORATIVE_MAP = str.maketrans({
    "ᴀ": "a", "ʙ": "b", "ᴄ": "c", "ᴅ": "d", "ᴇ": "e", "ꜰ": "f",
    "ɢ": "g", "ʜ": "h", "ɪ": "i", "ᴊ": "j", "ᴋ": "k", "ʟ": "l",
    "ᴍ": "m", "ɴ": "n", "ᴏ": "o", "ᴘ": "p", "ꞯ": "q", "ʀ": "r",
    "ꜱ": "s", "ᴛ": "t", "ᴜ": "u", "ᴠ": "v", "ᴡ": "w", "ʏ": "y",
    "ᴢ": "z", "ɑ": "a", "ɐ": "a", "ə": "e", "ɛ": "e", "ɡ": "g",
    "ɩ": "i", "ɴ": "n", "ɔ": "o", "ʋ": "v", "ʌ": "v",
})


def _norm_text(text):
    """Bo dau, thuong hoa, gon khoang trang de so khop tu khoa/ten."""
    text = unicodedata.normalize("NFKC", text or "")
    text = text.translate(_DECORATIVE_MAP)
    text = unicodedata.normalize("NFD", text.lower())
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



# Tra loi so lieu truc tiep tu data.json, khong can AI (21/12/2026):
# quota AI het thi cau hoi KPI/help van duoc tra loi dung so that.
DATA_QUESTION_KEYWORDS = ["kpi", "help", "ho tro", "support", "ngay kpi",
                          "bao nhieu", "may ngay", "may help"]
SELF_WORDS = ["tao", "minh", "em", "toi", "tui"]


def _match_person(people, text_norm, extra_names=()):
    """Khop ten gan dung trong cau hoi; tra nguoi duy nhat hoac None."""
    # Tu xung: khop ten hien thi cua nguoi hoi voi danh sach
    if any(re.search(rf"\b{w}\b", text_norm) for w in SELF_WORDS):
        for extra in extra_names:
            en = _norm_text(re.sub(r"[^\w\s]", " ", extra or ""))
            for person in people:
                pn = _norm_text(person.get("name"))
                if en and (en == pn or pn in en or en in pn):
                    return person
    scored = []
    tokens = set(text_norm.split())
    for person in people:
        pn = _norm_text(person.get("name"))
        if not pn:
            continue
        if pn in text_norm:
            scored.append((100, person))
            continue
        ptokens = pn.split()
        hits = sum(1 for t in ptokens if t in tokens)
        if hits == len(ptokens) and hits:
            scored.append((90, person))
        elif hits and len(ptokens) > 1:
            # Mot token dac trung duy nhat (vd "luon", "patrick")
            distinctive = [t for t in ptokens if len(t) >= 4 and t in tokens]
            if distinctive:
                owners = [q for q in people
                          if any(t in _norm_text(q.get("name")).split()
                                 for t in distinctive)]
                if len(owners) == 1:
                    scored.append((80, person))
        if not scored or scored[-1][1] is not person:
            ratio = difflib.SequenceMatcher(None, pn, text_norm).ratio()
            # So khop mo voi tung cum tu cung so token trong cau
            words = text_norm.split()
            n = len(ptokens)
            best = max((difflib.SequenceMatcher(
                None, pn, " ".join(words[i:i + n])).ratio()
                for i in range(max(1, len(words) - n + 1))), default=0)
            if best >= 0.85:
                scored.append((70, person))
    if not scored:
        return None
    scored.sort(key=lambda x: -x[0])
    if len(scored) > 1 and scored[0][0] == scored[1][0] \
            and scored[0][1] is not scored[1][1]:
        return None  # mo ho giua hai nguoi, de AI xu ly
    return scored[0][1]


def _direct_data_reply(server_key, content, extra_names=()):
    """Tra loi cau hoi so lieu tu data.json; None neu khong chac chan."""
    text = _norm_text(re.sub(r"<@!?\d+>", " ", content or ""))
    if not any(k in text for k in DATA_QUESTION_KEYWORDS):
        return None
    if _looks_like_fix(content):
        return None  # bao sua so lieu, khong phai cau hoi
    data = _load_bot_data()
    section = (data or {}).get(server_key) or {}
    people = section.get("people", [])
    if not people:
        return None
    person = _match_person(people, text, extra_names)
    if person is None:
        return None
    through = section.get("data_through")
    suffix = f", số liệu đến hết {through} ạ." if through else " ạ."
    if server_key == "taxi":
        return (f"Dạ {person['name']} hiện có {person['days']} ngày KPI "
                f"(Rank {person['rank']}){suffix}")
    asks_help = "help" in text
    asks_support = "ho tro" in text or "support" in text
    asks_kpi = "kpi" in text
    if asks_help and not asks_kpi and not asks_support:
        return (f"Dạ {person['name']} hiện có {person['help_month']} "
                f"help trong tháng này{suffix}")
    if asks_support and not asks_kpi and not asks_help:
        return (f"Dạ {person['name']} hiện có {person['support_total']} "
                f"lượt hỗ trợ tích lũy{suffix}")
    if asks_kpi and not asks_help and not asks_support:
        return (f"Dạ {person['name']} hiện có {person['kpi']} KPI "
                f"tích lũy ({person['group']}){suffix}")
    return (f"Dạ {person['name']} ({person['group']}) hiện có "
            f"{person['kpi']} KPI tích lũy, {person['help_month']} help "
            f"tháng này và {person['support_total']} lượt hỗ trợ "
            f"tích lũy{suffix}")


def _author_names(message):
    names = [getattr(message.author, "display_name", ""),
             getattr(message.author, "name", ""),
             getattr(message.author, "global_name", "") or ""]
    nick = getattr(message.author, "nick", None)
    if nick:
        names.append(re.sub(r"^[^A-Za-z]*?(?:Support|Helper|Advisors?)\W*",
                            "", nick))
    return [n for n in names if n]

# field trich xuat -> (khoa trong data.json, nhan hien thi, don vi)
FIX_FIELDS = {
    "taxi": {"kpi_days": ("days", "KPI", "ngày")},
    "staff": {"kpi": ("kpi", "KPI tích lũy", "KPI"),
              "help_month": ("help_month", "Help tháng này", "help"),
              "support_total": ("support_total", "Hỗ trợ tích lũy", "lượt")},
}
FIX_KEYWORDS = ["sai", "sua", "chinh", "cap nhat", "moi dung", "phai la",
                "dung la", "thanh", "len", "xuong", "thieu", "du "]
def _looks_like_fix(content):
    text = _norm_text(re.sub(r"<@!?\d+>", " ", content or ""))
    return bool(re.search(r"\d", text)) and (
        any(k in text for k in FIX_KEYWORDS)
        or bool(re.search(r"\b(cong|tru)\b", text)))


def _make_item(server_key, person, field, new_value, delta=None):
    data_key, label, unit = FIX_FIELDS[server_key][field]
    old_value = person.get(data_key)
    if not isinstance(old_value, int):
        return None
    if new_value is None and delta is not None:
        new_value = old_value + delta
    if new_value is None or new_value < 0 or new_value > 100000:
        return None
    return {"person": person["name"], "field": field, "data_key": data_key,
            "label": label, "unit": unit, "old_value": old_value,
            "new_value": new_value, "delta": delta}


def _wrap_fix(server_key, items):
    items = [i for i in items if i]
    if not items:
        return None
    return {"server_key": server_key, "items": items}


def _extract_fix(server_key, content):
    """Dung Gemini trich xuat yeu cau sua/cong/tru so lieu; dict hoac None.

    Ho tro mot hoac nhieu nguoi trong mot tin: moi muc co delta (cong/tru)
    hoac new_value (dat lai so dung). Yeu cau hen "ngay mai hay cong..."
    van trich xuat binh thuong va ap ngay, khong hoi xac nhan.
    """
    data = _load_bot_data()
    people = (data or {}).get(server_key, {}).get("people", [])
    if not people:
        return None
    if not GEMINI_KEY:
        return _extract_fix_regex(server_key, content, people)
    fields = ", ".join(FIX_FIELDS[server_key])
    prompt = (
        "Bạn trích xuất yêu cầu SỬA/CỘNG/TRỪ SỐ LIỆU từ tin nhắn của "
        "lãnh đạo.\n"
        f"Server: {server_key}. Trường số liệu hợp lệ: {fields} "
        "(taxi: kpi_days là số ngày KPI; staff: kpi là KPI tích lũy, "
        "help_month là help trong tháng, support_total là hỗ trợ tích lũy).\n"
        "Danh sách người và số liệu hiện tại:\n"
        + json.dumps(people, ensure_ascii=False)
        + "\nTin nhắn: " + re.sub(r"<@!?\d+>", " ", content or "")
        + "\nYêu cầu hợp lệ gồm: khẳng định số hiện tại sai và nêu số "
          "đúng mới; hoặc cộng/trừ một lượng cho một hoặc nhiều người "
          "(ví dụ: 'cộng 3 kpi cho A, cộng 2 kpi cho B', 'trừ 1 KPI của "
          "A'). Yêu cầu hẹn ngày mai/ngày khác vẫn là yêu cầu hợp lệ, "
          "cứ trích xuất như thường. Câu hỏi số liệu, chào hỏi, yêu cầu "
          "đổi cơ chế/ngưỡng/luật không phải sửa số liệu.\n"
          "Trả về DUY NHẤT một JSON: {\"is_correction\": true/false, "
          "\"confident\": true/false, \"corrections\": [{\"person\": "
          "\"tên đúng nguyên văn trong danh sách\", \"field\": \"một "
          "trường hợp lệ\", \"delta\": số nguyên có dấu khi cộng/trừ "
          "hoặc null, \"new_value\": số nguyên khi đặt lại số đúng "
          "hoặc null}]}. confident chỉ true khi chắc chắn mọi người, "
          "trường và lượng cộng/trừ hoặc số mới.")
    try:
        raw = _gemini_generate(
            "Bạn là bộ trích xuất dữ liệu, chỉ trả JSON.",
            [{"role": "user", "parts": [{"text": prompt}]}],
            max_tokens=2048, thinking="LOW", json_mode=True)
        m = re.search(r"\{.*\}", raw, re.S)
        parsed = json.loads(m.group(0)) if m else {}
    except Exception as e:
        print(f"Loi trich xuat sua so lieu: {type(e).__name__}: {e}, "
              "thu regex", flush=True)
        return _extract_fix_regex(server_key, content, people)
    if not parsed.get("is_correction") or not parsed.get("confident"):
        return None
    corrections = parsed.get("corrections")
    if not isinstance(corrections, list) or not corrections:
        # Tuong thich dang cu mot nguoi
        corrections = [parsed] if parsed.get("person") else []
    items = []
    for c in corrections:
        if not isinstance(c, dict):
            return None
        field = c.get("field")
        if field not in FIX_FIELDS[server_key]:
            return None
        person = next((pp for pp in people
                       if _norm_text(pp.get("name"))
                       == _norm_text(c.get("person"))), None)
        if person is None:
            return None
        try:
            delta = int(c["delta"]) if c.get("delta") is not None else None
            new_value = (int(c["new_value"])
                         if c.get("new_value") is not None else None)
        except (TypeError, ValueError):
            return None
        if delta is not None and not -100000 <= delta <= 100000:
            return None
        item = _make_item(server_key, person, field, new_value, delta)
        if item is None:
            return None
        items.append(item)
    return _wrap_fix(server_key, items)


def _field_from_text(server_key, text):
    if server_key == "taxi":
        return "kpi_days"
    if "help" in text:
        return "help_month"
    if "ho tro" in text or "support" in text:
        return "support_total"
    return "kpi"


def _extract_delta_regex(server_key, text, people):
    """Mau cong/tru N (kpi/ngay/help/luot) cho Ten, nhieu nguoi mot tin."""
    items, seen = [], set()
    # Dang 1: cong/tru N [don vi] [cho/cua] Ten
    for m in re.finditer(
            r"\b(cong|tru)\s+(\d+)\s*(kpi|ngay|help|luot|ho tro)?"
            r"\s*(?:cho|cua)?\s+", text):
        delta = int(m.group(2)) * (1 if m.group(1) == "cong" else -1)
        tail = text[m.end():m.end() + 60]
        best = None
        for person in people:
            pname = _norm_text(person.get("name"))
            idx = tail.find(pname)
            if idx >= 0 and (best is None or idx < best[0]
                             or (idx == best[0]
                                 and len(pname) > len(best[1]))):
                best = (idx, pname, person)
        if best is None:
            continue
        person = best[2]
        field = _field_from_text(server_key, m.group(3) or text)
        key = (person["name"], field)
        if key in seen:
            continue
        seen.add(key)
        item = _make_item(server_key, person, field, None, delta)
        if item:
            items.append(item)
    if items:
        return items
    # Dang 2: cong/tru [cho] Ten N [don vi]
    for person in people:
        pname = re.escape(_norm_text(person.get("name")))
        m = re.search(rf"\b(cong|tru)\s+(?:cho\s+)?{pname}\s+(\d+)",
                      text)
        if not m:
            continue
        delta = int(m.group(2)) * (1 if m.group(1) == "cong" else -1)
        field = _field_from_text(server_key, text)
        item = _make_item(server_key, person, field, None, delta)
        if item:
            items.append(item)
    return items


def _extract_fix_regex(server_key, content, people):
    """Trich xuat sua/cong/tru so lieu bang regex khi AI loi het."""
    text = _norm_text(re.sub(r"<@!?\d+>", " ", content or ""))
    delta_items = _extract_delta_regex(server_key, text, people)
    if delta_items:
        print("Trich xuat cong/tru bang regex: " + ", ".join(
            f"{i['person']} {i['field']} {i['old_value']} -> "
            f"{i['new_value']}" for i in delta_items), flush=True)
        return _wrap_fix(server_key, delta_items)
    person = _match_person(people, text)
    if person is None:
        return None
    field = _field_from_text(server_key, text)
    data_key, label, unit = FIX_FIELDS[server_key][field]
    old_value = person.get(data_key)
    if not isinstance(old_value, int):
        return None
    new_value = None
    for pattern in (r"(\d+)\s*(?:ngay|kpi|help|luot)?\s*moi dung",
                    r"(?:phai la|dung la|thanh|la)\s*(\d+)",
                    r"sua[^0-9]*(\d+)"):
        m = re.search(pattern, text)
        if m:
            new_value = int(m.group(1))
            break
    if new_value is None:
        numbers = [int(n) for n in re.findall(r"\d+", text)
                   if int(n) != old_value]
        if len(numbers) == 1:
            new_value = numbers[0]
    if new_value is None or new_value < 0 or new_value > 100000:
        return None
    print(f"Trich xuat sua so lieu bang regex: {person['name']} "
          f"{field} {old_value} -> {new_value}", flush=True)
    return _wrap_fix(server_key, [
        _make_item(server_key, person, field, new_value)])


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
            for item in fix["items"]:
                target = next((p for p in people
                               if p.get("name") == item["person"]), None)
                if target is None:
                    return False, "không thấy người này trong dữ liệu"
                target[item["data_key"]] = item["new_value"]
            summary = "; ".join(
                f"{i['person']} {i['field']} {i['old_value']} -> "
                f"{i['new_value']}" for i in fix["items"])
            payload = json.dumps({
                "message": (f"Fix {fix['server_key']} {summary} "
                            "(system-ai)"),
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
    """Sua dong cua tung nguoi tren bang KPI gan nhat cua STAFF BOT.

    Tra (ok, ghi_chu). Chi truong KPI moi co tren bang KPI; help thang /
    ho tro tich luy khong nam tren bang nay.
    """
    kpi_items = [i for i in fix["items"]
                 if i["field"] in ("kpi_days", "kpi")]
    if not kpi_items:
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
    content = board.content
    missing = []
    for item in kpi_items:
        name = re.escape(item["person"]).replace(r"\ ", r"\s+")
        if fix["server_key"] == "taxi":
            pattern = re.compile(
                rf"^(\s*{name}\s*:\s*)\d+(\s*Ngày.*)$",
                re.MULTILINE | re.IGNORECASE)
        else:
            pattern = re.compile(
                rf"^(\s*{name}\s*:\s*)\d+((?:\s*\( \+1 \))?\s*)$",
                re.MULTILINE | re.IGNORECASE)
        content, n = pattern.subn(
            rf"\g<1>{item['new_value']}\g<2>", content, count=1)
        if n == 0:
            missing.append(item["person"])
    if len(missing) == len(kpi_items):
        return False, "không thấy dòng của người này trên bảng KPI"
    try:
        await board.edit(content=content)
    except discord.DiscordException as e:
        return False, f"sửa bảng KPI lỗi ({e})"
    if missing:
        return False, ("đã sửa các dòng còn lại, chưa thấy dòng của "
                       + ", ".join(missing))
    return True, ""


async def _apply_fix(message, fix):
    """Ap dung sua/cong/tru so lieu ngay va bao lai ket qua tung phan."""
    data_ok, data_note = await asyncio.to_thread(_github_update_data, fix)
    board_ok, board_note = await _edit_kpi_board(fix)
    lines = ["Dạ em đã chỉnh sửa ngay ạ:"]
    for item in fix["items"]:
        delta_text = ""
        if item.get("delta"):
            sign = "+" if item["delta"] > 0 else ""
            delta_text = f" ({sign}{item['delta']})"
        lines.append(f"- {item['label']} của {item['person']}: "
                     f"{item['old_value']} → {item['new_value']} "
                     f"{item['unit']}{delta_text}")
    lines.append("- Dữ liệu: " + ("đã cập nhật ngay." if data_ok else
                 f"chưa ghi được do {data_note}; em vẫn ghi nhận chỉ đạo "
                 "để lượt tổng kết 00:00 áp vào dữ liệu gốc."))
    if board_ok:
        lines.append("- Bảng KPI: đã sửa trực tiếp trên bảng đã đăng "
                     "(đã chỉnh sửa).")
    elif any(i["field"] in ("kpi_days", "kpi") for i in fix["items"]):
        lines.append(f"- Bảng KPI: chưa sửa được ({board_note}).")
    await message.reply("\n".join(lines))


async def _maybe_apply_fix(message, server_key):
    """Bao sua/cong/tru so lieu chac chan: ap ngay, khong hoi xac nhan.

    Bo chot 22/12/2026: system-ai nhu dau vao tro chuyen truc tiep, keu
    gi lam do, chinh gi phai chinh ngay. Yeu cau hen "ngay mai hay
    cong..." cung ap ngay.
    """
    if not _looks_like_fix(message.content):
        return False
    async with message.channel.typing():
        fix = await asyncio.to_thread(
            _extract_fix, server_key, message.content)
    if fix is None:
        return False
    changed = [i for i in fix["items"]
               if i["new_value"] != i["old_value"]]
    if not changed:
        detail = "; ".join(
            f"{i['label']} của {i['person']} hiện đã là "
            f"{i['old_value']} {i['unit']}" for i in fix["items"])
        await message.reply(f"Dạ {detail} rồi ạ, không cần sửa.")
        return True
    fix["items"] = changed
    await _apply_fix(message, fix)
    return True



# Doi co che tong ket ngay trong system-ai (Bo chot 22/12/2026):
# lanh dao ra lenh doi nguong KPI STAFF, phut diem danh toi thieu TAXI,
# chu ky bang, gio tong ket thi bot ghi ngay vao config.json tren GitHub
# (cung repo, dung GITHUB_TOKEN san co). Luot tong ket 00:00 keo
# config.json ve mechanism_config.json truoc khi chay nen co che moi
# ap dung tu luot tong ket gan nhat. Doi chu ky thi sua luon bang gan
# nhat nhu lenh sua chu.
DEFAULT_MECHANISM_CONFIG = {
    "staff_thresholds": {"helper_is": 7, "helper": 9, "support": 8,
                         "advisors": 10},
    "taxi_min_minutes": 35,
    "taxi_signature": "BOT TAXI",
    "staff_signature": "BOT",
    "summary_time": "00:00",
}
MECHANISM_LABELS = {
    "staff_thresholds.helper_is": "Ngưỡng KPI Helper IS",
    "staff_thresholds.helper": "Ngưỡng KPI Helper",
    "staff_thresholds.support": "Ngưỡng KPI Support",
    "staff_thresholds.advisors": "Ngưỡng KPI Advisors",
    "taxi_min_minutes": "Phút điểm danh tối thiểu TAXI",
    "taxi_signature": "Chữ ký bảng TAXI",
    "staff_signature": "Chữ ký bảng STAFF",
    "summary_time": "Giờ tổng kết",
}
_mechanism_cache = {"config": None}


def _merge_mechanism_config(raw):
    cfg = json.loads(json.dumps(DEFAULT_MECHANISM_CONFIG))
    if isinstance(raw, dict):
        for key, value in raw.items():
            if key == "staff_thresholds" and isinstance(value, dict):
                cfg["staff_thresholds"].update(value)
            elif key in cfg:
                cfg[key] = value
    return cfg


def _get_mechanism_value(cfg, dotted_key):
    node = cfg
    for part in dotted_key.split("."):
        node = node[part]
    return node


def _set_mechanism_value(cfg, dotted_key, value):
    parts = dotted_key.split(".")
    node = cfg
    for part in parts[:-1]:
        node = node[part]
    node[parts[-1]] = value


def _validate_mechanism_change(key, value):
    """Chuan hoa gia tri doi co che; None neu khong hop le."""
    if key not in MECHANISM_LABELS:
        return None
    if key.startswith("staff_thresholds."):
        try:
            value = int(value)
        except (TypeError, ValueError):
            return None
        return value if 0 <= value <= 100 else None
    if key == "taxi_min_minutes":
        try:
            value = int(value)
        except (TypeError, ValueError):
            return None
        return value if 1 <= value <= 1440 else None
    if key in ("taxi_signature", "staff_signature"):
        value = str(value or "").strip(" \"'“”").rstrip(".")
        if not value or len(value) > 50 or "\n" in value:
            return None
        return value
    if key == "summary_time":
        m = re.fullmatch(r"(\d{1,2})[:h](\d{2})?", str(value or "").strip())
        if not m:
            return None
        hour, minute = int(m.group(1)), int(m.group(2) or 0)
        if hour > 23 or minute > 59:
            return None
        return f"{hour:02d}:{minute:02d}"
    return None


def _clean_signature(raw):
    value = (raw or "").strip(" \"'“”").rstrip(".")
    value = re.sub(r"\s+(?:nha|nhé|nhe|ạ|a)$", "", value,
                   flags=re.IGNORECASE).strip(" \"'“”")
    return value


def _parse_mechanism_command(server_key, content):
    """Trich lenh doi co che bang regex; list {key, value} hoac None."""
    text = re.sub(r"<@!?\d+>", " ", content or "").strip()
    norm = _norm_text(text)
    changes = []

    def add(key, value):
        value = _validate_mechanism_change(key, value)
        if value is None:
            return
        changes[:] = [c for c in changes if c["key"] != key]
        changes.append({"key": key, "value": value})

    # Chu ky bang: "doi chu ky thanh X", "chu ky bang: X",
    # "chinh cho Ky ten: BOT sua thanh ky ten: BOT TAXI".
    sig_key = "taxi_signature" if server_key == "taxi" else "staff_signature"
    m = re.search(
        r"(?:ký tên|ky ten)\s*:\s*.+?\s+(?:sửa|chỉnh|đổi|sua|chinh|doi)?"
        r"\s*(?:thành|sang|thanh)\s+(?:ký tên|ky ten)\s*:\s*(.+)$",
        text, re.IGNORECASE | re.DOTALL)
    if not m:
        m = re.search(
            r"(?:chữ ký|chu ky|ký tên|ky ten)(?:\s*(?:bảng|bang))?"
            r"(?:\s*(?:từ|tu)\s+.+?)?\s*(?:thành|sang|thanh|:|=)\s*(.+)$",
            text, re.IGNORECASE | re.DOTALL)
        # Chi nhan khi co dong tu doi/chinh hoac dang "chu ky: X" ro rang,
        # tranh bat cau hoi "chu ky la gi".
        if m and not re.search(
                r"\b(?:đổi|chỉnh|sửa|thay|doi|chinh|sua|thay)\b|[:=]",
                text[:m.end(0) - len(m.group(1))], re.IGNORECASE):
            m = None
    if m:
        add(sig_key, _clean_signature(m.group(1)))

    # Gio tong ket: "doi gio tong ket thanh 23:30", "tong ket luc 00:30",
    # "gio chay tong ket 1h00".
    m = re.search(
        r"(?:giờ|gio|lịch|lich)?\s*(?:chạy|chay)?\s*tổng kết"
        r"[^0-9]{0,20}?(\d{1,2})[:h](\d{2})?\b", text, re.IGNORECASE)
    if not m:
        m = re.search(
            r"(?:đổi|chỉnh|sửa|doi|chinh|sua)\s+(?:giờ|gio)"
            r"[^0-9]{0,20}?(\d{1,2})[:h](\d{2})?\b", text, re.IGNORECASE)
    if m and re.search(r"tổng kết|tong ket|đổi giờ|doi gio|chỉnh giờ",
                       text, re.IGNORECASE):
        add("summary_time", f"{m.group(1)}:{m.group(2) or '00'}")

    # Phut diem danh toi thieu TAXI.
    if server_key == "taxi":
        for pattern in (
                r"(?:phut|thoi gian)[^0-9]{0,30}?toi thieu[^0-9]{0,20}?"
                r"(\d{1,4})\s*(?:phut)?",
                r"diem danh[^0-9]{0,30}?toi thieu[^0-9]{0,20}?"
                r"(\d{1,4})\s*(?:phut)?",
                r"tu\s+(\d{1,4})\s*phut[^.]{0,40}?(?:tinh|co lam viec)",
                r"(?:doi|chinh|sua)[^0-9]{0,30}?(\d{1,4})\s*phut"):
            m = re.search(pattern, norm)
            if m:
                add("taxi_min_minutes", m.group(1))
                break

    # Nguong KPI STAFF tung nhom, ho tro nhieu nhom mot tin:
    # "nguong Helper IS 8, Helper 10, Support 9", "doi nguong KPI
    # Helper thanh 10".
    if server_key == "staff":
        context_ok = bool(re.search(
            r"nguong|co che|kpi\s*/\s*ngay|help\s*/\s*ngay|"
            r"(?:doi|chinh|sua|cap nhat|thay)[^.]{0,40}?"
            r"(?:helper|support|advisors?)[^.]{0,20}?(?:thanh|len|xuong)",
            norm))
        if context_ok:
            work = re.sub(r"\bhelper\s+is\b", "helperis", norm)
            work = re.sub(r"\b(?:community|senior|chief)\s+advisors?\b",
                          "advisors", work)
            for token, key in (("helperis", "staff_thresholds.helper_is"),
                               ("helper", "staff_thresholds.helper"),
                               ("support", "staff_thresholds.support"),
                               ("advisors", "staff_thresholds.advisors"),
                               ("advisor", "staff_thresholds.advisors")):
                m = re.search(
                    rf"\b{token}\b[^0-9]{{0,25}}?(\d{{1,3}})\b", work)
                if m:
                    add(key, m.group(1))
    return changes or None


def _looks_like_mechanism(content):
    norm = _norm_text(re.sub(r"<@!?\d+>", " ", content or ""))
    return bool(re.search(
        r"nguong|phut toi thieu|diem danh toi thieu|chu ky|ky ten|"
        r"gio tong ket|tong ket luc|lich tong ket|co che", norm))


def _extract_mechanism_gemini(server_key, content):
    """Gemini du phong trich lenh doi co che khi regex khong bat duoc."""
    if not GEMINI_KEY:
        return None
    allowed = (["taxi_min_minutes", "taxi_signature", "summary_time"]
               if server_key == "taxi" else
               ["staff_thresholds.helper_is", "staff_thresholds.helper",
                "staff_thresholds.support", "staff_thresholds.advisors",
                "staff_signature", "summary_time"])
    prompt = (
        "Bạn trích xuất lệnh ĐỔI CƠ CHẾ TỔNG KẾT từ tin nhắn của lãnh đạo.\n"
        f"Khóa hợp lệ: {', '.join(allowed)}.\n"
        "staff_thresholds.* là ngưỡng KPI/ngày từng nhóm STAFF; "
        "taxi_min_minutes là số phút điểm danh tối thiểu TAXI; "
        "*_signature là chữ ký bảng; summary_time là giờ tổng kết dạng "
        "HH:MM.\nTin nhắn: " + re.sub(r"<@!?\d+>", " ", content or "")
        + "\nChỉ nhận lệnh đổi cơ chế rõ ràng; câu hỏi, chào hỏi, sửa số "
          "liệu của một người không phải đổi cơ chế.\n"
          "Trả về DUY NHẤT một JSON: {\"is_mechanism\": true/false, "
          "\"confident\": true/false, \"changes\": [{\"key\": \"khóa hợp "
          "lệ\", \"value\": giá trị mới}]}. confident chỉ true khi chắc "
          "chắn mọi khóa và giá trị.")
    try:
        raw = _gemini_generate(
            "Bạn là bộ trích xuất dữ liệu, chỉ trả JSON.",
            [{"role": "user", "parts": [{"text": prompt}]}],
            max_tokens=1024, thinking="LOW", json_mode=True)
        m = re.search(r"\{.*\}", raw, re.S)
        parsed = json.loads(m.group(0)) if m else {}
    except Exception as e:
        print(f"Loi trich xuat doi co che: {type(e).__name__}: {e}",
              flush=True)
        return None
    if not parsed.get("is_mechanism") or not parsed.get("confident"):
        return None
    changes = []
    for c in parsed.get("changes") or []:
        if not isinstance(c, dict) or c.get("key") not in allowed:
            return None
        value = _validate_mechanism_change(c["key"], c.get("value"))
        if value is None:
            return None
        changes.append({"key": c["key"], "value": value})
    return changes or None


def _github_update_mechanism(changes):
    """Ghi config.json tren GitHub. Tra (ok, items, ghi_chu).

    items: [{key, label, old_value, new_value}] ke ca khi ghi loi
    (old_value lay tu config hien tai hoac mac dinh).
    """
    url = f"https://api.github.com/repos/{GITHUB_REPO}/contents/config.json"
    headers = {"Authorization": f"Bearer {GITHUB_TOKEN}",
               "Accept": "application/vnd.github+json",
               "X-GitHub-Api-Version": "2022-11-28",
               "User-Agent": "STAFF-BOT"}
    cfg = _merge_mechanism_config(_mechanism_cache["config"])
    items = [{"key": c["key"], "label": MECHANISM_LABELS[c["key"]],
              "old_value": _get_mechanism_value(cfg, c["key"]),
              "new_value": c["value"]} for c in changes]
    if not GITHUB_TOKEN:
        return False, items, "thiếu quyền ghi cấu hình (chưa có GITHUB_TOKEN)"
    for _attempt in range(2):  # thu lai 1 lan neu xung dot sha (409)
        try:
            sha = None
            try:
                req = urllib.request.Request(
                    f"{url}?ref={GITHUB_BRANCH}", headers=headers)
                with urllib.request.urlopen(req, timeout=30) as resp:
                    current = json.loads(resp.read().decode("utf-8"))
                sha = current["sha"]
                cfg = _merge_mechanism_config(json.loads(
                    base64.b64decode(current["content"]).decode("utf-8")))
            except urllib.error.HTTPError as e:
                if e.code != 404:
                    raise
                cfg = _merge_mechanism_config(None)
            items = [{"key": c["key"], "label": MECHANISM_LABELS[c["key"]],
                      "old_value": _get_mechanism_value(cfg, c["key"]),
                      "new_value": c["value"]} for c in changes]
            for c in changes:
                _set_mechanism_value(cfg, c["key"], c["value"])
            summary = "; ".join(
                f"{i['key']} {i['old_value']} -> {i['new_value']}"
                for i in items)
            payload = {"message": f"Mechanism config: {summary} (system-ai)",
                       "content": base64.b64encode(
                           (json.dumps(cfg, ensure_ascii=False, indent=2)
                            + "\n").encode("utf-8")).decode("ascii"),
                       "branch": GITHUB_BRANCH}
            if sha:
                payload["sha"] = sha
            req = urllib.request.Request(
                url, data=json.dumps(payload).encode("utf-8"),
                method="PUT", headers=headers)
            req.add_header("Content-Type", "application/json")
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp.read()
            _mechanism_cache["config"] = cfg
            return True, items, ""
        except urllib.error.HTTPError as e:
            print(f"Loi GitHub config HTTP {e.code}: "
                  f"{e.read().decode('utf-8', 'replace')[:300]}", flush=True)
            if e.code != 409:
                return False, items, f"GitHub trả lỗi {e.code}"
        except Exception as e:
            print(f"Loi ghi config.json: {type(e).__name__}: {e}", flush=True)
            return False, items, "không ghi được cấu hình"
    return False, items, "cấu hình vừa bị thay đổi, thử lại sau"


async def _edit_signature_boards(server_key, old_value, new_value):
    """Sua chu ky tren bang gan nhat moi kenh bang; tra list ten kenh."""
    pairs = [(f"Ký tên: {old_value}", f"Ký tên: {new_value}"),
             (f"Ký tên : {old_value}", f"Ký tên : {new_value}"),
             (f"KÝ TÊN: {old_value}", f"KÝ TÊN: {new_value}"),
             (f"KÝ TÊN : {old_value}", f"KÝ TÊN : {new_value}")]
    edited = []
    for cid in BOARD_CHANNELS.get(server_key, []):
        ch = client.get_channel(cid)
        if ch is None:
            try:
                ch = await client.fetch_channel(cid)
            except discord.DiscordException:
                continue
        try:
            async for m in ch.history(limit=50):
                if m.author.id != client.user.id or not m.content:
                    continue
                content = m.content
                for x, y in pairs:
                    if x in content:
                        content = content.replace(x, y)
                        break
                    mm = re.search(re.escape(x), content, re.IGNORECASE)
                    if mm:
                        content = (content[:mm.start()] + y
                                   + content[mm.end():])
                        break
                if content != m.content:
                    await m.edit(content=content)
                    edited.append(ch.name)
                    break
        except discord.DiscordException as e:
            print(f"Loi sua chu ky bang #{ch.name}: {e}", flush=True)
    return edited


async def _maybe_mechanism_command(message, server_key):
    """Lenh doi co che trong system-ai: ghi config ngay, bao cu -> moi."""
    changes = _parse_mechanism_command(server_key, message.content)
    if changes is None:
        if not _looks_like_mechanism(message.content):
            return False
        async with message.channel.typing():
            changes = await asyncio.to_thread(
                _extract_mechanism_gemini, server_key, message.content)
        if not changes:
            return False
    ok, items, note = await asyncio.to_thread(
        _github_update_mechanism, changes)
    changed = [i for i in items if i["old_value"] != i["new_value"]]
    if ok and not changed:
        detail = "; ".join(f"{i['label']} hiện đã là {i['old_value']}"
                           for i in items)
        await message.reply(f"Dạ {detail} rồi ạ, không cần đổi.")
        return True
    lines = ["Dạ em đã đổi cơ chế ngay ạ:"]
    for i in items:
        lines.append(f"- {i['label']}: {i['old_value']} → {i['new_value']}")
    if ok:
        lines.append("- Đã ghi vào cấu hình cơ chế, áp dụng từ lượt "
                     "tổng kết gần nhất.")
    else:
        lines.append(f"- Chưa ghi được cấu hình do {note}; em vẫn ghi "
                     "nhận chỉ đạo để lượt tổng kết 00:00 áp dụng.")
    for i in changed:
        if i["key"] in ("taxi_signature", "staff_signature"):
            edited = await _edit_signature_boards(
                server_key, i["old_value"], i["new_value"])
            if edited:
                lines.append("- Bảng gần nhất: đã sửa chữ ký ngay ở "
                             + ", ".join(f"#{n}" for n in edited)
                             + " (đã chỉnh sửa).")
    await message.reply("\n".join(lines))
    return True



# Sua chu/noi dung tren bang da dang theo lenh system-ai (Bo bao loi
# 22/12/2026): lanh dao bao "chinh cho X thanh Y" (co the kem ten
# kenh/box) thi bot tim tin bang gan nhat cua chinh bot chua X va sua
# thanh Y dang da chinh sua, bao lai kenh da sua. Khong thay X thi bao
# ro da tim o dau, khong noi ngoai kha nang.
_EDIT_VERBS = r"(?:chỉnh|sửa|đổi|thay|chinh|sua|doi|thay)"


def _parse_board_edit(content):
    """Trich (goi_y_kenh, X, Y) tu lenh sua chu tren bang.

    Mau: "o box diem danh hang ngay, chinh ngay cho Ky ten : BOT sua
    thanh ky ten : BOT TAXI", "sua cho X thanh Y", "doi \"X\" thanh
    \"Y\"", kenh tag <#id>. Tra None neu khong phai lenh sua chu.
    """
    text = re.sub(r"<@!?\d+>", " ", content or "").strip()
    if not text:
        return None
    hint = None
    m = re.search(r"<#(\d+)>", text)
    if m:
        hint = int(m.group(1))
        text = (text[:m.start()] + " " + text[m.end():]).strip()
    else:
        hm = re.search(
            r"(?:ở|trong|tại|o|trong|tai)\s+(?:box|kênh|kenh|bảng|bang)"
            r"\s+([^,.;]+?)(?=,|\s+(?:chỉnh|sửa|đổi|thay|chinh|sua|doi)"
            r"\b|$)", text, re.IGNORECASE)
        if hm:
            hint = hm.group(1).strip()
    # X thanh Y: X nam sau dong tu sua/chinh/doi (bo "ngay", "cho",
    # "chu", "noi dung"), Y la phan con lai sau "thanh/sang".
    m = re.search(
        rf"\b{_EDIT_VERBS}\b\s+(?:ngay\s+)?"
        r"(?:chỗ|chữ|nội dung|cho|chu|noi dung)?\s*"
        r"(.+?)\s+(?:(?:sửa|chỉnh|đổi|sua|chinh|doi)\s+)?"
        r"(?:thành|sang|thanh)\s+(.+)$",
        text, re.IGNORECASE | re.DOTALL)
    if not m:
        return None
    x = m.group(1).strip(" \"\'“”")
    y = m.group(2).strip(" \"\'“”").rstrip(".")
    # Bo tien to con sot kieu "ngay cho" neu dong tu lap lai
    x = re.sub(r"^(?:ngay\s+)?(?:chỗ|chữ|cho|chu)\s+", "", x,
               flags=re.IGNORECASE).strip()
    if not x or not y or x.lower() == y.lower():
        return None
    return hint, x, y


async def _maybe_board_edit(message, server_key):
    """Sua chu tren bang cua bot theo lenh lanh dao trong system-ai."""
    parsed = _parse_board_edit(message.content)
    if parsed is None:
        return False
    hint, x, y = parsed
    # Lenh sua so lieu thuan (khong nhac kenh/box/bang) de _maybe_apply_fix
    if hint is None and _looks_like_fix(message.content) and not re.search(
            r"box|bảng|bang|kênh|kenh", message.content, re.IGNORECASE):
        return False
    guild = message.guild
    channels = []
    if isinstance(hint, int):
        ch = guild.get_channel(hint) if guild else None
        if ch is not None:
            channels.append(ch)
    elif hint:
        ch = _find_text_channel(guild, hint) if guild else None
        if ch is not None:
            channels.append(ch)
    for cid in BOARD_CHANNELS.get(server_key, []):
        ch = client.get_channel(cid)
        if ch is None:
            try:
                ch = await client.fetch_channel(cid)
            except discord.DiscordException:
                ch = None
        if ch is not None and ch not in channels:
            channels.append(ch)
    searched = []
    for ch in channels:
        searched.append(f"#{ch.name}")
        try:
            async for m in ch.history(limit=50):
                if m.author.id != client.user.id or not m.content:
                    continue
                if x in m.content:
                    await m.edit(content=m.content.replace(x, y))
                    await message.reply(
                        f"Dạ em đã sửa ngay trên bảng ở kênh #{ch.name} ạ: "
                        f'"{x}" thành "{y}" (đã chỉnh sửa).')
                    return True
                # Khop khong phan biet hoa/thuong, giu nguyen phan con lai
                mm = re.search(re.escape(x), m.content, re.IGNORECASE)
                if mm:
                    await m.edit(content=(m.content[:mm.start()] + y
                                          + m.content[mm.end():]))
                    await message.reply(
                        f"Dạ em đã sửa ngay trên bảng ở kênh #{ch.name} ạ: "
                        f'"{mm.group(0)}" thành "{y}" (đã chỉnh sửa).')
                    return True
        except discord.DiscordException as e:
            await message.reply(
                f"Dạ em đã thử sửa nhưng Discord báo lỗi ở kênh "
                f"#{ch.name}: {e}. Anh/chị kiểm tra quyền của bot ở "
                "kênh đó giúp em ạ.")
            return True
    await message.reply(
        f'Dạ em đã tìm chữ "{x}" trong các bảng gần nhất của em ở '
        + ", ".join(searched)
        + " nhưng không thấy chỗ nào chứa đúng chữ đó ạ. Anh/chị cho em "
        "biết chữ hiện tại trên bảng ghi chính xác thế nào, em sửa ngay.")
    return True


# Gui tin sang kenh khac trong cung server theo lenh system-ai
# (Bo bao loi 22/12/2026): lanh dao keu vao kenh X nhan "..." thi bot
# gui ngay, khong noi ngoai kha nang. Trich xuat deterministic, khong AI.
_SEND_VERBS = r"(?:chat|nhắn|nhan|gửi|gui|nói|noi|đăng|dang|thông báo|thong bao)"


def _clean_channel_query(raw):
    """Chuan hoa dich kenh: tag/id/so tran -> '#id', con lai ten kenh."""
    q = (raw or "").strip(" .,:;")
    m = re.search(r"<#(\d{17,20})>", q)
    if m:
        return "#" + m.group(1)
    # "id 1188...", "kenh id 1188...", so tran kem chu thua
    m = re.search(r"\b(?:id|ID)\s*:?\s*(\d{17,20})\b", q)
    if m:
        return "#" + m.group(1)
    if re.fullmatch(r"\d{17,20}", q):
        return "#" + q
    q = re.sub(r"^(?:kênh|kenh)\s+", "", q, flags=re.I)
    return q.strip(" .,:;")


def _send_content_after(rest):
    """Lay noi dung sau ten/tag kenh: bo verb/nội dung/là/: dan dau."""
    rest = (rest or "").strip()
    rest = re.sub(
        rf"^(?:và|va|rồi|roi)?\s*(?:{_SEND_VERBS})?\s*"
        r"(?:nội dung|noi dung)?\s*(?:là|la|:)?\s*",
        "", rest, flags=re.I)
    return _clean_send_content(rest)


def _parse_send_command(content):
    """Trich (ten_kenh, noi_dung) tu lenh gui tin sang kenh khac.

    Moi bien the: verb nhan/gui/chat/dang + vao/sang/toi kenh + tag
    <#id> / "id <so>" / so tran / ten kenh + "noi dung (la|:)? ..."
    hoac ngoac kep. Tra None neu khong phai lenh gui tin.
    """
    text = re.sub(r"<@!?\d+>", " ", content or "").strip()
    if not text:
        return None
    direction = r"(?:vào|vao|sang|qua|tới|toi|lên|len)"
    # Kenh duoc tag truc tiep <#id>: noi dung o sau tag (verb tuy chon,
    # "noi dung la ..." cung duoc) hoac trong ngoac kep truoc tag.
    m = re.search(r"<#(\d+)>", text)
    if m and re.search(rf"\b{_SEND_VERBS}\b", text, re.I):
        body = _send_content_after(text[m.end():])
        if body:
            return ("#" + m.group(1), body)
        q = re.search(r'["“](.+?)["”]', text[:m.start()], re.S)
        if q:
            return ("#" + m.group(1), q.group(1).strip())
        return None
    # verb + direction? + kenh + dich + noi dung marker/quote
    m = re.search(
        rf"\b{_SEND_VERBS}\s+(?:{direction}\s+)?(?:kênh|kenh)\s+"
        rf"(.+?)\s+(?:nội dung|noi dung)\s*(?:là|la|:)?\s*(.+)$",
        text, re.I | re.S)
    if m:
        return (_clean_channel_query(m.group(1)),
                _clean_send_content(m.group(2)))
    m = re.search(
        rf"\b{_SEND_VERBS}\s+(?:{direction}\s+)?(?:kênh|kenh)\s+"
        rf'(.+?)\s*(?::|là|la)\s*["“](.+?)["”]\s*$',
        text, re.I | re.S)
    if m:
        return (_clean_channel_query(m.group(1)), m.group(2).strip())
    m = re.search(
        rf"\b{_SEND_VERBS}\s+(?:{direction}\s+)?(?:kênh|kenh)\s+"
        rf'(.+?)\s+["“](.+?)["”]\s*$',
        text, re.I | re.S)
    if m:
        return (_clean_channel_query(m.group(1)), m.group(2).strip())
    # vao/sang/toi kenh X (va/roi) <verb> noi dung
    m = re.search(
        rf"\b{direction}\s+(?:kênh|kenh)?\s*(.+?)\s+"
        rf"(?:và|va|rồi|roi)?\s*{_SEND_VERBS}(?=\s|$)\s*"
        rf"(?:nội dung|noi dung)?\s*(?:là|la|:)?\s*(.+)$",
        text, re.I | re.S)
    if m:
        return (_clean_channel_query(m.group(1)),
                _clean_send_content(m.group(2)))
    # dang/gui/nhan vao kenh X: <noi dung> (dau hai cham ngan cach)
    m = re.search(
        rf"\b{_SEND_VERBS}\s+(?:{direction}\s+)?(?:kênh|kenh)\s+"
        rf"(.+?)\s*:\s*(.+)$",
        text, re.I | re.S)
    if m:
        return (_clean_channel_query(m.group(1)),
                _clean_send_content(m.group(2)))
    return None


def _clean_send_content(raw):
    raw = (raw or "").strip()
    q = re.search(r'["“](.+?)["”]', raw, re.S)
    if q:
        return q.group(1).strip()
    # Ngoac kep cong cung chieu kieu “ ... “ thi boc hai dau
    return raw.strip(' "“”').strip()


def _norm_channel_name(name):
    """Bo emoji/ky tu trang tri, bo dau, de khop ten kenh gan dung."""
    t = _norm_text(name)
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


def _find_text_channel(guild, query):
    """Tim kenh text trong guild khop ten gan dung; tra (kenh, ung_vien)."""
    channels = list(getattr(guild, "text_channels", []) or [])
    idm = re.search(r"\b(\d{17,20})\b", query)
    if query.startswith("#") and query[1:].isdigit():
        cid = int(query[1:])
    elif idm and re.fullmatch(r"(?:id\s*:?\s*)?\d{17,20}",
                              query.strip(), re.I):
        cid = int(idm.group(1))
    else:
        cid = None
    if cid is not None:
        for ch in channels:
            if ch.id == cid:
                return ch, []
        return None, []
    q = _norm_channel_name(query)
    if not q:
        return None, []
    scored = []
    for ch in channels:
        name = _norm_channel_name(ch.name)
        if name == q:
            return ch, []
        score = difflib.SequenceMatcher(None, q, name).ratio()
        if q in name or name in q:
            score = max(score, 0.9)
        qt, nt = set(q.split()), set(name.split())
        if qt and nt:
            score = max(score, len(qt & nt) / max(len(qt), len(nt)))
        scored.append((score, ch))
    scored.sort(key=lambda x: -x[0])
    if scored and scored[0][0] >= 0.6:
        return scored[0][1], []
    return None, [ch for _, ch in scored[:5]]


def _parse_send_previous(content):
    """Lenh gui mau bot vua soan: 'gui no vao kenh thong bao'.

    Tra ten kenh dich neu la lenh gui noi dung vua soan o tren, else None.
    (Loi 22/12/2026: mau nay khong co noi dung sau ten kenh nen parser cu
    tra None, roi AI tu noi da gui trong khi chua gui gi.)
    """
    text = re.sub(r"<@!?\d+>", " ", content or "").strip()
    text = re.sub(r"\s+", " ", text)
    m = re.search(
        r"\b(?:gửi|gui|đăng|dang)\s+"
        r"(?:nó|no|cái này|cai nay|bài này|bai nay|mẫu này|mau nay|"
        r"thông báo này|thong bao nay|thông báo trên|thong bao tren|"
        r"nội dung trên|noi dung tren)?\s*"
        r"(?:vào|vao|sang|qua|lên|len)\s+(?:kênh|kenh)\s+(.+?)\s*[.!?]*$",
        text, re.I)
    if m:
        return m.group(1).strip(" .,:;")
    return None


def _extract_draft(content):
    """Lay phan mau giua hai dau *** trong tin bot vua soan."""
    m = re.search(r"\*\*\*\s*(.+?)\s*\*\*\*", content or "", re.S)
    return m.group(1).strip() if m else None


# Lenh gui tin dang cho ID kenh (loi 22/12/2026): khong tim thay kenh
# thi luu noi dung, lanh dao gui tiep ID/tag kenh la gui that ngay.
_PENDING_SENDS = {}
_PENDING_SEND_TTL = 600  # 10 phut


def _channel_id_in_text(content):
    """Lay ID kenh tu tag <#id> hoac so 17-20 chu so trong tin."""
    text = re.sub(r"<@!?\d+>", " ", content or "")
    m = re.search(r"<#(\d{17,20})>", text)
    if m:
        return int(m.group(1))
    m = re.search(r"\b(\d{17,20})\b", text)
    return int(m.group(1)) if m else None


async def _resolve_channel(guild, cid):
    channel = guild.get_channel(cid) if guild else None
    if channel is None:
        try:
            channel = await client.fetch_channel(cid)
        except discord.DiscordException:
            channel = None
    if channel is not None and guild is not None:
        ch_guild = getattr(channel, "guild", None)
        if ch_guild is not None and ch_guild.id != guild.id:
            return None  # khong gui sang server khac
    return channel


async def _maybe_send_to_channel(message):
    """Lenh gui tin sang kenh khac trong cung server: gui ngay."""
    if not message.guild:
        return False
    # Tin tiep theo chua ID/tag kenh cho lenh gui dang cho cua cung nguoi
    key = (message.channel.id, message.author.id)
    pending = _PENDING_SENDS.get(key)
    if pending:
        if pending["expires"] < time.time():
            _PENDING_SENDS.pop(key, None)
            pending = None
        else:
            cid = _channel_id_in_text(message.content)
            if cid:
                channel = await _resolve_channel(message.guild, cid)
                if channel is None:
                    await message.reply(
                        f"Dạ em chưa mở được kênh có ID `{cid}` trong "
                        "server này ạ, nội dung vẫn đang chờ. Anh/chị "
                        "kiểm tra lại ID giúp em nhé ạ.")
                    return True
                await channel.send(pending["content"])
                _PENDING_SENDS.pop(key, None)
                await message.reply(
                    f"Dạ em đã gửi vào kênh #{channel.name} nội dung: "
                    f"\"{pending['content']}\" ạ.")
                return True
    parsed = _parse_send_command(message.content)
    if not parsed:
        # Gui mau vua soan ('gui no vao kenh X'): lay mau bot soan gan
        # nhat trong kenh nay roi gui that, khong de AI tu noi da gui.
        query = _parse_send_previous(message.content)
        if not query:
            return False
        draft = None
        async for m in message.channel.history(limit=20,
                                               before=message):
            if m.author.id == client.user.id:
                draft = _extract_draft(m.content)
                if draft:
                    break
        if not draft:
            await message.reply(
                "Dạ em chưa thấy mẫu nội dung nào em vừa soạn ở trên "
                "để gửi đi ạ. Anh/chị gửi lại nội dung giúp em, em "
                "gửi ngay ạ.")
            return True
        parsed = (query, draft)
    query, content = parsed
    if not content:
        return False
    channel, candidates = _find_text_channel(message.guild, query)
    if channel is None:
        # Luu lenh cho: lanh dao gui ID/tag kenh la gui that ngay
        _PENDING_SENDS[(message.channel.id, message.author.id)] = {
            "content": content, "query": query,
            "expires": time.time() + _PENDING_SEND_TTL}
        names = ", ".join(f"#{c.name}" for c in candidates) or "không có"
        await message.reply(
            f"Dạ em chưa tìm thấy kênh \"{query}\" trong server này ạ. "
            f"Các kênh gần nhất: {names}. Em đã giữ nội dung đang chờ; "
            "anh/chị gửi ID kênh hoặc tag kênh giúp em, em gửi ngay ạ.")
        return True
    await channel.send(content)
    await message.reply(
        f"Dạ em đã gửi vào kênh #{channel.name} nội dung: "
        f"\"{content}\" ạ.")
    return True


# Lenh quan tri Discord trong system-ai (Bo bao loi 22/12/2026): lanh dao
# keu tao role/kenh, gan role, timeout, kick/ban... la bot thuc thi ngay
# bang discord.py, deterministic regex truoc AI, khong noi ngoai kha nang.
# Chi trong cung server; loi quyen thi bao ro quyen nao thieu.
def _clean_admin_name(raw):
    raw = (raw or "").strip(" \t.,:;!?")
    raw = re.sub(r'^(?:tên là|ten la|tên|ten|là|la)\s+', "", raw, flags=re.I)
    if len(raw) >= 2 and raw[0] in "\"“'" and raw[-1] in "\"”'":
        raw = raw[1:-1].strip()
    return raw.strip(" \t.,:;!?")


def _parse_admin_command(content):
    """Trich lenh quan tri Discord; tra dict hoac None neu khong phai."""
    text = re.sub(r"<@!?\d+>", " ", content or "").strip()
    text = re.sub(r"\s+", " ", text)
    if not text:
        return None

    def m(pattern):
        return re.search(pattern, text, re.I)

    # Bo timeout truoc timeout thuong
    mm = m(r"\b(?:bỏ|bo|gỡ|go|huỷ|huy|xoá|xóa)\s+timeout\s+(?:cho\s+)?(.+)$")
    if mm:
        return {"action": "untimeout", "member": _clean_admin_name(mm.group(1))}
    # Doi ten role / kenh
    mm = m(r"\bđổi tên role\s+(.+?)\s+(?:thành|sang)\s+(.+)$") or \
        m(r"\bdoi ten role\s+(.+?)\s+(?:thanh|sang)\s+(.+)$")
    if mm:
        return {"action": "rename_role", "role": _clean_admin_name(mm.group(1)),
                "new_name": _clean_admin_name(mm.group(2))}
    mm = m(r"\bđổi tên kênh\s+(.+?)\s+(?:thành|sang)\s+(.+)$") or \
        m(r"\bdoi ten kenh\s+(.+?)\s+(?:thanh|sang)\s+(.+)$")
    if mm:
        return {"action": "rename_channel",
                "channel": _clean_admin_name(mm.group(1)),
                "new_name": _clean_admin_name(mm.group(2))}
    # Go role khoi thanh vien (truoc xoa role)
    mm = m(r"\b(?:gỡ|go|bỏ|bo|xoá|xóa|thu hồi|thu hoi)\s+role\s+(.+?)\s+"
           r"(?:khỏi|khoi|của|cua|cho)\s+(.+)$")
    if mm:
        return {"action": "remove_role", "role": _clean_admin_name(mm.group(1)),
                "member": _clean_admin_name(mm.group(2))}
    # Gan role cho thanh vien
    mm = m(r"\b(?:gán|gan|cấp|cap|thêm|them|trao)\s+role\s+(.+?)\s+cho\s+(.+)$")
    if mm:
        return {"action": "assign_role", "role": _clean_admin_name(mm.group(1)),
                "member": _clean_admin_name(mm.group(2))}
    mm = m(r"\bcho\s+(.+?)\s+role\s+(.+)$")
    if mm:
        return {"action": "assign_role", "member": _clean_admin_name(mm.group(1)),
                "role": _clean_admin_name(mm.group(2))}
    # Tao / xoa role
    mm = m(r"\btạo\s+(?:1\s+|một\s+|mot\s+)?role\s+(?:tên là\s+|ten la\s+|tên\s+|ten\s+)?(.+)$") or \
        m(r"\btao\s+(?:1\s+|một\s+|mot\s+)?role\s+(?:tên là\s+|ten la\s+|tên\s+|ten\s+)?(.+)$")
    if mm:
        return {"action": "create_role", "role": _clean_admin_name(mm.group(1))}
    mm = m(r"\b(?:xoá|xóa|xoa)\s+role\s+(.+)$")
    if mm:
        return {"action": "delete_role", "role": _clean_admin_name(mm.group(1))}
    # Tao kenh text
    mm = m(r"\btạo\s+(?:1\s+|một\s+|mot\s+)?kênh\s+(?:text\s+)?(?:tên là\s+|ten la\s+|tên\s+|ten\s+)?(.+)$") or \
        m(r"\btao\s+(?:1\s+|một\s+|mot\s+)?kenh\s+(?:text\s+)?(?:tên là\s+|ten la\s+|tên\s+|ten\s+)?(.+)$")
    if mm:
        return {"action": "create_channel",
                "channel": _clean_admin_name(mm.group(1))}
    # Xoa / doi biet danh
    mm = m(r"\b(?:xoá|xóa|bỏ|bo|gỡ|go)\s+biệt danh\s+(?:của\s+|cua\s+|cho\s+)?(.+)$")
    if mm:
        return {"action": "nickname", "member": _clean_admin_name(mm.group(1)),
                "new_name": None}
    mm = m(r"\b(?:đổi|doi|đặt|dat|sửa|sua)\s+biệt danh\s+(?:của\s+|cua\s+|cho\s+)?(.+?)\s+(?:thành|thanh|sang|là|la)\s+(.+)$")
    if mm:
        return {"action": "nickname", "member": _clean_admin_name(mm.group(1)),
                "new_name": _clean_admin_name(mm.group(2))}
    # Timeout / cam chat co thoi han
    mm = m(r"\btimeout\s+(.+?)(?:\s+(\d+)\s*(phút|phut|giờ|gio|ngày|ngay|tuần|tuan|m|h|d))?\s*$")
    if mm:
        return {"action": "timeout", "member": _clean_admin_name(mm.group(1)),
                "amount": int(mm.group(2)) if mm.group(2) else None,
                "unit": mm.group(3)}
    mm = m(r"\bcấm chat\s+(.+?)(?:\s+(\d+)\s*(phút|phut|giờ|gio|ngày|ngay|tuần|tuan|m|h|d))?\s*$")
    if mm:
        return {"action": "timeout", "member": _clean_admin_name(mm.group(1)),
                "amount": int(mm.group(2)) if mm.group(2) else None,
                "unit": mm.group(3)}
    # Kick / ban (ban truoc, cam chat da xu ly o tren)
    mm = m(r"\b(?:kick|đuổi|duoi)\s+(?:thành viên\s+|thanh vien\s+)?(.+?)(?:\s+(?:khỏi|khoi)\s+server)?(?:\s+lý do\s*:?\s*(.+))?$")
    if mm:
        return {"action": "kick", "member": _clean_admin_name(mm.group(1)),
                "reason": (mm.group(2) or "").strip() or None}
    mm = m(r"\b(?:ban|cấm|cam)\s+(?:thành viên\s+|thanh vien\s+)?(.+?)(?:\s+(?:khỏi|khoi)\s+server)?(?:\s+lý do\s*:?\s*(.+))?$")
    if mm and "chat" not in _norm_text(mm.group(1)):
        return {"action": "ban", "member": _clean_admin_name(mm.group(1)),
                "reason": (mm.group(2) or "").strip() or None}
    return None


def _fuzzy_pick(items, query, names_of):
    """Khop gan dung; tra (item, ung_vien)."""
    q = _norm_text(re.sub(r"[^\w\s]", " ", query or ""))
    if not q:
        return None, []
    scored = []
    for item in items:
        best = 0.0
        for name in names_of(item):
            n = _norm_text(re.sub(r"[^\w\s]", " ", name or ""))
            if not n:
                continue
            if n == q:
                return item, []
            score = difflib.SequenceMatcher(None, q, n).ratio()
            if q in n or n in q:
                score = max(score, 0.9)
            qt, nt = set(q.split()), set(n.split())
            if qt and nt:
                score = max(score, len(qt & nt) / max(len(qt), len(nt)))
            best = max(best, score)
        scored.append((best, item))
    scored.sort(key=lambda x: -x[0])
    if scored and scored[0][0] >= 0.6:
        if len(scored) > 1 and scored[1][0] >= scored[0][0] - 0.02 \
                and scored[1][0] >= 0.85:
            return None, [it for _, it in scored[:5]]
        return scored[0][1], []
    return None, [it for _, it in scored[:5]]


def _find_role(guild, query):
    mm = re.search(r"<@&(\d+)>", query or "")
    roles = list(getattr(guild, "roles", []) or [])
    if mm:
        rid = int(mm.group(1))
        for r in roles:
            if r.id == rid:
                return r, []
        return None, []
    return _fuzzy_pick(roles, query, lambda r: [r.name])


def _find_member(guild, query):
    mm = re.search(r"<@!?(\d+)>", query or "")
    members = list(getattr(guild, "members", []) or [])
    if mm:
        uid = int(mm.group(1))
        for mem in members:
            if mem.id == uid:
                return mem, []
        return None, []
    return _fuzzy_pick(
        members, query,
        lambda mem: [getattr(mem, "display_name", ""), getattr(mem, "name", ""),
                     getattr(mem, "global_name", "") or "",
                     getattr(mem, "nick", "") or ""])



async def _resolve_member(guild, query):
    """Tim thanh vien: cache truoc, tag thi fetch theo id, ten thi query."""
    member, candidates = _find_member(guild, query)
    if member is not None:
        return member, candidates
    mm = re.search(r"<@!?(\d+)>", query or "")
    if mm:
        try:
            return await guild.fetch_member(int(mm.group(1))), []
        except Exception:
            return None, candidates
    try:
        found = await guild.query_members(query=query, limit=5)
    except Exception:
        found = []
    if found:
        return _fuzzy_pick(found, query,
                           lambda mem: [getattr(mem, "display_name", ""),
                                        getattr(mem, "name", "")])
    return None, candidates

_ADMIN_PERMISSIONS = {
    "create_role": "Manage Roles (Quản lý vai trò)",
    "delete_role": "Manage Roles (Quản lý vai trò)",
    "rename_role": "Manage Roles (Quản lý vai trò)",
    "assign_role": "Manage Roles (Quản lý vai trò)",
    "remove_role": "Manage Roles (Quản lý vai trò)",
    "create_channel": "Manage Channels (Quản lý kênh)",
    "rename_channel": "Manage Channels (Quản lý kênh)",
    "nickname": "Manage Nicknames (Quản lý biệt danh)",
    "timeout": "Moderate Members (Kiểm duyệt thành viên)",
    "untimeout": "Moderate Members (Kiểm duyệt thành viên)",
    "kick": "Kick Members (Đuổi thành viên)",
    "ban": "Ban Members (Cấm thành viên)",
}


async def _maybe_admin_command(message):
    """Lenh quan tri Discord trong system-ai: thuc thi ngay, bao ro ket qua."""
    cmd = _parse_admin_command(message.content)
    if not cmd or not message.guild:
        return False
    guild = message.guild
    action = cmd["action"]
    try:
        if action == "create_role":
            existing, _ = _find_role(guild, cmd["role"])
            if existing is not None and _norm_text(existing.name) == _norm_text(cmd["role"]):
                await message.reply(
                    f"Dạ role \"{existing.name}\" đã có sẵn trong server rồi ạ.")
                return True
            role = await guild.create_role(
                name=cmd["role"], reason="Chi dao ban lanh dao trong system-ai")
            await message.reply(f"Dạ em đã tạo role \"{role.name}\" rồi ạ.")
            return True
        if action == "create_channel":
            channel = await guild.create_text_channel(
                cmd["channel"], reason="Chi dao ban lanh dao trong system-ai")
            await message.reply(
                f"Dạ em đã tạo kênh text #{channel.name} rồi ạ.")
            return True
        if action in ("delete_role", "rename_role", "assign_role", "remove_role"):
            role, candidates = _find_role(guild, cmd["role"])
            if role is None:
                names = ", ".join(f"\"{r.name}\"" for r in candidates) or "không có"
                await message.reply(
                    f"Dạ em chưa tìm thấy role \"{cmd['role']}\" trong server "
                    f"này ạ. Các role gần nhất: {names}. Anh/chị chọn giúp "
                    "em một role trong số này nhé ạ.")
                return True
            if action == "delete_role":
                if role.is_default():
                    await message.reply(
                        "Dạ role @everyone là role mặc định của Discord, "
                        "không xoá được ạ.")
                    return True
                if getattr(role, "managed", False):
                    await message.reply(
                        f"Dạ role \"{role.name}\" do một bot/tích hợp quản lý "
                        "nên Discord không cho xoá trực tiếp ạ.")
                    return True
                name = role.name
                await role.delete(reason="Chi dao ban lanh dao trong system-ai")
                await message.reply(f"Dạ em đã xoá role \"{name}\" rồi ạ.")
                return True
            if action == "rename_role":
                old = role.name
                await role.edit(name=cmd["new_name"],
                                reason="Chi dao ban lanh dao trong system-ai")
                await message.reply(
                    f"Dạ em đã đổi tên role \"{old}\" thành "
                    f"\"{cmd['new_name']}\" rồi ạ.")
                return True
            member, candidates = await _resolve_member(guild, cmd["member"])
            if member is None:
                names = ", ".join(c.display_name for c in candidates) or "không có"
                await message.reply(
                    f"Dạ em chưa tìm thấy thành viên \"{cmd['member']}\" "
                    f"trong server này ạ. Các thành viên gần nhất: {names}. "
                    "Anh/chị chọn giúp em một người trong số này nhé ạ.")
                return True
            if action == "assign_role":
                await member.add_roles(
                    role, reason="Chi dao ban lanh dao trong system-ai")
                await message.reply(
                    f"Dạ em đã gán role \"{role.name}\" cho "
                    f"{member.display_name} rồi ạ.")
            else:
                await member.remove_roles(
                    role, reason="Chi dao ban lanh dao trong system-ai")
                await message.reply(
                    f"Dạ em đã gỡ role \"{role.name}\" khỏi "
                    f"{member.display_name} rồi ạ.")
            return True
        if action == "rename_channel":
            channel, candidates = _find_text_channel(guild, cmd["channel"])
            if channel is None:
                names = ", ".join(f"#{c.name}" for c in candidates) or "không có"
                await message.reply(
                    f"Dạ em chưa tìm thấy kênh \"{cmd['channel']}\" trong "
                    f"server này ạ. Các kênh gần nhất: {names}. Anh/chị "
                    "chọn giúp em một kênh trong số này nhé ạ.")
                return True
            old = channel.name
            await channel.edit(name=cmd["new_name"],
                               reason="Chi dao ban lanh dao trong system-ai")
            await message.reply(
                f"Dạ em đã đổi tên kênh #{old} thành #{channel.name} rồi ạ.")
            return True
        # Cac lenh tren thanh vien con lai
        member, candidates = await _resolve_member(guild, cmd["member"])
        if member is None:
            names = ", ".join(c.display_name for c in candidates) or "không có"
            await message.reply(
                f"Dạ em chưa tìm thấy thành viên \"{cmd['member']}\" trong "
                f"server này ạ. Các thành viên gần nhất: {names}. Anh/chị "
                "chọn giúp em một người trong số này nhé ạ.")
            return True
        if action == "nickname":
            old = member.display_name
            await member.edit(
                nick=cmd["new_name"],
                reason="Chi dao ban lanh dao trong system-ai")
            if cmd["new_name"]:
                await message.reply(
                    f"Dạ em đã đổi biệt danh của {old} thành "
                    f"\"{cmd['new_name']}\" rồi ạ.")
            else:
                await message.reply(
                    f"Dạ em đã xoá biệt danh của {old} rồi ạ.")
            return True
        if action == "timeout":
            amount = cmd.get("amount") or 10
            unit = _norm_text(cmd.get("unit") or "phut")
            factor = {"phut": 60, "m": 60, "gio": 3600, "h": 3600,
                      "ngay": 86400, "d": 86400, "tuan": 604800}.get(unit, 60)
            label = {"phut": "phút", "m": "phút", "gio": "giờ", "h": "giờ",
                     "ngay": "ngày", "d": "ngày", "tuan": "tuần"}.get(unit, "phút")
            await member.timeout(
                datetime.timedelta(seconds=amount * factor),
                reason="Chi dao ban lanh dao trong system-ai")
            await message.reply(
                f"Dạ em đã timeout {member.display_name} {amount} {label} rồi ạ.")
            return True
        if action == "untimeout":
            await member.timeout(
                None, reason="Chi dao ban lanh dao trong system-ai")
            await message.reply(
                f"Dạ em đã bỏ timeout cho {member.display_name} rồi ạ.")
            return True
        if action == "kick":
            name = member.display_name
            await member.kick(
                reason=cmd.get("reason") or "Chi dao ban lanh dao trong system-ai")
            await message.reply(f"Dạ em đã kick {name} khỏi server rồi ạ.")
            return True
        if action == "ban":
            name = member.display_name
            await member.ban(
                reason=cmd.get("reason") or "Chi dao ban lanh dao trong system-ai")
            await message.reply(f"Dạ em đã ban {name} khỏi server rồi ạ.")
            return True
    except discord.Forbidden:
        await message.reply(
            "Dạ Discord từ chối vì bot chưa đủ quyền ạ: việc này cần quyền "
            f"{_ADMIN_PERMISSIONS.get(action, 'quản trị')} và role của bot "
            "phải nằm trên role/thành viên bị tác động. Anh/chị cấp thêm "
            "quyền đó cho role của bot là em làm ngay được ạ.")
        return True
    except discord.HTTPException as e:
        await message.reply(
            f"Dạ Discord báo lỗi khi thực thi ạ: {e}. Em chưa làm được "
            "việc này, anh/chị kiểm tra lại giúp em nhé ạ.")
        return True
    return False


async def forward_request(message, kind):
    """Chuyen yeu cau vao kenh cap-nhat-kien-thuc-ai de Muse xu ly."""
    channel = client.get_channel(KNOWLEDGE_CHANNEL_ID)
    if channel is None or channel.id == message.channel.id:
        return
    await channel.send(
        f"<@{GTA_BOT_ID}> yêu cầu {kind} từ {message.author.display_name} "
        f"trong kênh {message.channel.name}: {message.content}")


_AI_DONE_CLAIMS = [
    "da gui", "da tao", "da sua", "da chinh sua", "da chinh",
    "da cong", "da tru", "da cap nhat", "da dang", "da xoa",
    "da doi ten", "da gan", "da go role", "da kick", "da ban",
    "da timeout", "da ap dung", "da thuc hien", "da xu ly xong",
    "da hoan tat", "da gui truc tiep",
]


def _ai_claims_done(reply):
    """AI tu khang dinh da lam xong viec (duong AI khong thuc thi gi)."""
    norm = _norm_text(reply)
    return any(k in norm for k in _AI_DONE_CLAIMS)


@client.event
async def on_message(message):
    if message.author.id == client.user.id:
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
            # Lenh quan tri Discord (tao role/kenh, gan role, timeout,
            # kick/ban...): thuc thi ngay.
            if await _maybe_admin_command(message):
                return
            # Len gui tin sang kenh khac cung server: gui ngay.
            if await _maybe_send_to_channel(message):
                return
            # Doi co che tong ket: ghi config ngay, ap dung luot gan nhat.
            if await _maybe_mechanism_command(
                    message, SYSTEM_AI_CHANNELS[message.channel.id]):
                return
            # Sua chu tren bang da dang: sua ngay dang da chinh sua.
            if await _maybe_board_edit(
                    message, SYSTEM_AI_CHANNELS[message.channel.id]):
                return
            # Bao sua so lieu: ap ngay, khong hoi xac nhan.
            if await _maybe_apply_fix(
                    message, SYSTEM_AI_CHANNELS[message.channel.id]):
                return
            # Cau hoi so lieu: tra loi truc tiep tu du lieu, khong can AI.
            direct = await asyncio.to_thread(
                _direct_data_reply,
                SYSTEM_AI_CHANNELS[message.channel.id],
                message.content, _author_names(message))
            if direct:
                await message.reply(direct)
                return
            reply = await ai_reply(message)
            if reply and any(k in reply for k in
                             ["chờ anh Khôi duyệt", "chờ Khôi duyệt",
                              "ngoài kênh system-ai",
                              "không diễn ra trong kênh system-ai"]):
                reply = ("Dạ em đã ghi nhận chỉ đạo của ban lãnh đạo ạ. "
                         "Phần này em chưa thực thi được tại chỗ; "
                         "anh/chị ra lệnh cụ thể giúp em (gửi vào kênh "
                         "nào nội dung gì, sửa số nào thành bao nhiêu) "
                         "là em làm ngay ạ.")
            # Guard chong hua suong (loi 22/12/2026): duong AI khong he
            # thuc thi thao tac nao, nen AI tu noi da gui/da tao/da sua/
            # da cong... la sai; thay bang cau noi ro chua thuc thi.
            if reply and _ai_claims_done(reply):
                print(f"Guard hua suong chan AI reply: {reply[:200]}",
                      flush=True)
                reply = ("Dạ phần này em chưa thực thi được tại chỗ ạ. "
                         "Anh/chị ra lệnh cụ thể giúp em (gửi vào kênh "
                         "nào nội dung gì, tạo/sửa gì, số nào thành bao "
                         "nhiêu) là em làm ngay và báo lại kết quả thật ạ.")
            await message.reply(reply or (
                "Dạ em đã ghi nhận nguyên văn chỉ đạo của ban lãnh đạo. "
                "Em chưa trích xuất được thao tác cụ thể để làm ngay "
                "tại chỗ, nên hệ thống tổng kết 00:00 sẽ áp dụng đúng "
                "nguyên văn ạ."))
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
            server_key = GUILD_DATA_KEY.get(
                message.guild.id if message.guild else None)
            direct = None
            if server_key:
                direct = await asyncio.to_thread(
                    _direct_data_reply, server_key, message.content,
                    _author_names(message))
            reply = direct or await ai_reply(message)
            await message.reply(reply or (
                "Đã tiếp thu yêu cầu. Em sẽ điều chỉnh dữ liệu thu thập "
                "hoặc giải đáp dựa trên cơ sở dữ liệu hiện có trong lượt "
                "xử lý gần nhất; cơ chế vận hành giữ nguyên."))
    except discord.DiscordException as e:
        print(f"Loi phan hoi lenh quan li: {e}", flush=True)


if __name__ == "__main__":
    threading.Thread(target=serve_health, daemon=True).start()
    client.run(TOKEN)
