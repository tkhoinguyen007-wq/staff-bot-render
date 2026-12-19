"""STAFF BOT treo tren Render: hien online 24/7, lang nghe kenh
cap-nhat-kien-thuc-ai. Khi GTA-AE.PRO tag STAFF BOT ghi dieu chinh
thong tin, bot phan hoi xac nhan da tiep thu; Muse doc kenh nay
trong luot tong ket 00:00 de sua du lieu (thong tin sua ngay,
co che phai hoi Bo truoc)."""
import os
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import discord

TOKEN = os.environ["DISCORD_TOKEN"]
KNOWLEDGE_CHANNEL_ID = 1572937441453539338   # cap-nhat-kien-thuc-ai
GTA_BOT_ID = 931889228764315708               # GTA-AE.PRO
STAFF_BOT_ID = 1572692030079893544            # STAFF BOT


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


@client.event
async def on_message(message):
    if message.author.id != GTA_BOT_ID:
        return
    if message.channel.id != KNOWLEDGE_CHANNEL_ID:
        return
    if STAFF_BOT_ID not in [u.id for u in message.mentions]:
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


if __name__ == "__main__":
    threading.Thread(target=serve_health, daemon=True).start()
    client.run(TOKEN)
