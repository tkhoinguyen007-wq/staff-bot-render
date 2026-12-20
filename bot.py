"""STAFF BOT treo tren Render: hien online 24/7, lang nghe kenh
cap-nhat-kien-thuc-ai. Khi GTA-AE.PRO tag STAFF BOT ghi dieu chinh
thong tin, bot phan hoi xac nhan da tiep thu; Muse doc kenh nay
trong luot tong ket 00:00 de sua du lieu (thong tin sua ngay,
co che phai hoi Bo truoc)."""
import os
import threading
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
    print(f"STAFF BOT online: {client.user} ({client.user.id})", flush=True)
    await client.change_presence(
        status=discord.Status.online,
        activity=discord.Activity(
            type=discord.ActivityType.watching,
            name="điểm danh & KPI STAFF TEAM + TAXI COMPANY"))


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
                "nội dung chạm cơ chế/vận hành sẽ hỏi Bo trước khi áp dụng.")
        except discord.DiscordException as e:
            print(f"Loi phan hoi: {e}", flush=True)
        return

    # Kenh system-ai TAXI: ban lanh dao dieu chinh thong tin hoac co che,
    # bot nghe va lam theo (Bo chot 20/12/2026)
    if message.channel.id == TAXI_SYSTEM_AI_ID:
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
            await message.add_reaction("✅")
            await message.reply(
                "Đã tiếp thu chỉ đạo của ban lãnh đạo. Em sẽ điều chỉnh "
                "thông tin/cơ chế vận hành theo yêu cầu trong lượt xử lý "
                "gần nhất và báo lại kết quả.")
            await forward_request(message, "chỉ đạo ban lãnh đạo TAXI (thông tin/cơ chế)")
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
                "thực hiện. Em đã ghi nhận và sẽ hỏi ý kiến Bo trước, "
                "Bo duyệt xong mới áp dụng.")
            await forward_request(message, "cơ chế (chờ Bo duyệt)")
        else:
            await message.add_reaction("✅")
            await message.reply(
                "Đã tiếp thu yêu cầu. Em sẽ điều chỉnh dữ liệu thu thập "
                "hoặc giải đáp dựa trên cơ sở dữ liệu hiện có trong lượt "
                "xử lý gần nhất; cơ chế vận hành giữ nguyên.")
            await forward_request(message, "điều chỉnh dữ liệu")
    except discord.DiscordException as e:
        print(f"Loi phan hoi lenh quan li: {e}", flush=True)


if __name__ == "__main__":
    threading.Thread(target=serve_health, daemon=True).start()
    client.run(TOKEN)
