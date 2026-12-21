"""Local interactive enrollment. Never copy this login step into a server build."""
import asyncio
import getpass
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from telethon import TelegramClient
from telethon.sessions import StringSession

import luna

CLI = shutil.which("railway.exe") or shutil.which("railway")
if not CLI:
    CLI = str(Path(__file__).resolve().parents[2] / "work/railway/node_modules/@railway/cli/bin/railway.exe")


def upload(config, project, service, environment):
    result = subprocess.run(
        [CLI,"variable","set","AGENT_CONFIG","--stdin","--project",project,
         "--service",service,"--environment",environment],
        input=json.dumps(config).encode(), capture_output=True, timeout=90)
    if result.returncode:
        raise RuntimeError("Upload failed")


async def setup():
    project, service, environment = sys.argv[1:]
    print("Railway loyiha:",project,"Xizmat:",service,"Muhit:",environment)
    print("Ushbu xizmatga Telegram sessiyasi va OpenAI kaliti yuboriladi.")
    print("Sessiya akkauntga kirish huquqini beradi. Faqat o‘zingiz boshqaradigan loyihani tanlang.")
    if input("Tasdiqlash uchun HA yozing: ").strip().upper() != "HA":
        return
    key = getpass.getpass("Yangi OpenAI kaliti: ").strip()
    luna.request("api.openai.com","/v1/models/"+luna.MODEL,key=key)
    app_id = int(input("Telegram API ID: "))
    secret = getpass.getpass("Telegram API hash: ").strip()
    if not re.fullmatch(r"[a-fA-F0-9]{32}",secret):
        raise ValueError()
    client = TelegramClient(StringSession(),app_id,secret,device_model="Agent UZ Railway")
    try:
        await client.start(phone=lambda:getpass.getpass("Telefon (+998...): "),
                           code_callback=lambda:getpass.getpass("Telegram kodi: "),
                           password=lambda:getpass.getpass("2FA paroli: "))
        if (await client.get_me()).bot:
            raise ValueError()
        session = client.session.save()
    finally:
        await client.disconnect()
    upload(dict(app_id=app_id,secret=secret,session=session,key=key),project,service,environment)
    print("Railway sozlamasi yuborildi. Deploy Logs ichida READY yozuvini tekshiring.")


if __name__=="__main__":
    try:
        asyncio.run(setup())
    except Exception as exc:
        print("Sozlash tugamadi:",type(exc).__name__)
        print("Agar Telegramga kirilgan bo‘lsa Settings > Devices orqali foydalanilmagan sessiyani yoping.")
        sys.exit(1)
