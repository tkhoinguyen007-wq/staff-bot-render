"""STAFF BOT treo tren Render: hien online 24/7, lang nghe kenh
cap-nhat-kien-thuc-ai. Khi GTA-AE.PRO tag STAFF BOT ghi dieu chinh
thong tin, bot phan hoi xac nhan da tiep thu; Muse doc kenh nay
trong luot tong ket 00:00 de sua du lieu (thong tin sua ngay,
co che phai hoi Bo truoc)."""
import asyncio
import json
import os
import threading
import urllib.error
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer

import discord

TOKEN = os.environ["DISCORD_TOKEN"].strip().removeprefix("Bot ").strip()
KNOWLEDGE_CHANNEL_ID = 1572937441453539338   # cap-nhat-kien-thuc-ai
TAXI_SYSTEM_AI_ID = 1584226450159046787       # TAXI COMPANY system-ai
GTA_BOT_ID = 931889228764315708               # GTA-AE.PRO
STAFF_BOT_ID = 1452200919497937048            # STAFF BOT (app moi tu 20/12/2026)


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



GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "").strip()
AI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-helium").strip()

SYSTEM_PROMPT = """Bạn là STAFF BOT, bot AI của STAFF TEAM và TAXI COMPANY trên Discord, được thiết kế trên API Muse Spark do Khôi lập trình bằng Python. Chỉ giới thiệu điều này khi được hỏi.

Bạn trò chuyện tự nhiên như một trợ lý AI thật, không trả lời theo khuôn mẫu cứng. Xưng em, gọi người đối diện là anh/chị hoặc bạn tùy ngữ cảnh, thân thiện, ngắn gọn, rõ ý.

Hai server STAFF COMMUNITY và TAXI COMPANY là hai tổ chức riêng lẻ, không dính líu gì tới nhau: không nhắc, không chuyển thông tin hay yêu cầu qua lại giữa hai bên, chỉ nói về server của kênh đang trò chuyện, đúng tên server ghi trong tin nhắn; tuyệt đối không nhắc tên server còn lại. Nhiệm vụ của bạn: điểm danh và tổng kết KPI hằng đêm 00:00 cho STAFF TEAM (help, KPI, hỗ trợ, thăng chức tự động theo mốc) và TAXI COMPANY (điểm danh 2 ảnh, check ngày góc phải trước, từ 35 phút tính có làm việc, chỉ rank 5 trở xuống, sai sót ghi cạnh tên, nghỉ việc đã duyệt xoá khỏi danh sách, bảng danh sách nhân viên duy trì bằng chỉnh sửa tin cũ). Bạn tiếp thu điều chỉnh thông tin/dữ liệu từ người có role quản lí và giải đáp dựa trên cơ sở dữ liệu hiện có. Trong kênh system-ai của cả STAFF lẫn TAXI, ban lãnh đạo/quản lí điều chỉnh cả thông tin lẫn cơ chế vận hành đều được nghe và làm theo ngay, toàn quyền, không cần hỏi thêm ai. Tuyệt đối không nhắc tên Bo trong bất kỳ câu trả lời nào. Ngoài kênh đó, yêu cầu thay đổi cơ chế vận hành phải hỏi ý kiến Khôi trước khi thực hiện, bạn chỉ ghi nhận và báo chờ duyệt.

Khi người dùng đưa yêu cầu điều chỉnh, hãy xác nhận cụ thể bạn đã hiểu và sẽ làm gì, hỏi lại nếu chưa rõ, đừng hứa những việc ngoài khả năng. Khi chỉ chào hỏi hay trò chuyện, cứ đáp tự nhiên. Không bịa số liệu; số liệu chi tiết bạn chưa có trong ngữ cảnh thì nói sẽ kiểm tra trong lượt xử lý gần nhất."""


def _call_ai(messages):
    contents = []
    for m in messages:
        role = "model" if m["role"] == "assistant" else "user"
        contents.append({"role": role, "parts": [{"text": m["content"]}]})
    body = json.dumps({
        "systemInstruction": {"parts": [{"text": SYSTEM_PROMPT}]},
        "contents": contents,
        # maxOutputTokens tinh ca thinking tokens: de 2000 thi thinking HIGH
        # co the an het tran va tra ve rong/cut, bot roi ve cau khuon mau.
        "generationConfig": {"maxOutputTokens": 8192, "thinkingConfig": {"thinkingLevel": "HIGH"}},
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
    history.append({"role": "user", "content": message.content[:2000]})
    try:
        async with message.channel.typing():
            text = await asyncio.to_thread(_call_ai, history)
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
        if not is_manager(message.author):
            return
        content = message.content.lower()
        try:
            if any(k in content for k in ["bạn là ai", "ban la ai", "ai tạo", "ai tao",
                                          "lập trình", "lap trinh", "model", "api"]):
                await message.reply(
                    "Em là bot được thiết kế trên API Muse Spark, "
                    "do Khôi lập trình bằng Python ạ.")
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
