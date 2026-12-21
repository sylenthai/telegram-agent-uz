import asyncio
import getpass
import json
import logging
import os
import re
import sys
import time
from collections import defaultdict, deque
from pathlib import Path

import win32crypt
import win32event
import win32api
from telethon import TelegramClient, events, errors
from telethon.sessions import StringSession
from brain import SECRET, SAFE, NOTICE, PREFIX, address, basic, local_ai

ROOT = Path(os.environ["LOCALAPPDATA"]) / "TelegramAgentUZ"
VAULT = ROOT / "credentials.bin"
STATE = ROOT / "prefs.bin"
logging.disable(logging.CRITICAL)


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_bytes(win32crypt.CryptProtectData(json.dumps(data).encode(), None, None, None, None, 1))
    tmp.replace(path)


def load(path):
    return json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])


class Agent:
    def __init__(self, client, prefs, ai_ready):
        self.client = client
        self.prefs = prefs
        self.ready = ai_ready
        self.ai = set()
        self.history = defaultdict(lambda: deque(maxlen=6))
        self.jobs = {}
        self.pause = {}
        self.sent = defaultdict(deque)
        self.block_until = 0
        self.newest = {}
        self.busy = asyncio.Lock()

    def forget(self, uid):
        self.ai.discard(uid)
        self.history.pop(uid, None)

    async def handle(self, event):
        uid = event.chat_id
        if not event.is_private or not uid or uid == 777000 or uid == self.client.me_id:
            return
        if event.out and event.raw_text.startswith(PREFIX):
            return
        if event.id <= self.newest.get(uid, 0):
            return
        self.newest[uid] = event.id
        if uid in self.jobs:
            self.jobs.pop(uid).cancel()
        if event.out:
            self.pause[uid] = time.time() + 600
            self.forget(uid)
            return
        if event.via_bot_id or time.time() - event.date.timestamp() > 90:
            return
        text = event.raw_text.strip()
        if not text and not (event.photo or event.document or event.voice):
            return
        cmd = text.casefold() if not event.fwd_from and not event.media else ""
        key = str(uid)
        if cmd in ("/stop", "/off", "/start"):
            self.forget(uid)
            if cmd == "/stop":
                self.prefs[key] = "stop"
                save(STATE, self.prefs)
                return
            if cmd == "/start":
                self.prefs.pop(key, None)
                save(STATE, self.prefs)
        if self.prefs.get(key) == "stop" or time.time() < self.pause.get(uid, 0):
            return
        job = asyncio.create_task(self.reply(event, uid, text, cmd))
        self.jobs[uid] = job
        try:
            await job
        except asyncio.CancelledError:
            pass
        except errors.FloodWaitError as exc:
            self.block_until = time.time() + exc.seconds
            print("Telegram vaqtincha cheklov qo‘ydi.")
        except Exception as exc:
            print("Javob yuborilmadi:", type(exc).__name__)
        finally:
            if self.jobs.get(uid) is job:
                self.jobs.pop(uid, None)

    async def reply(self, event, uid, text, cmd):
        await asyncio.sleep(0.65)
        user = await event.get_sender()
        if not user or user.bot or user.deleted or user.is_self or user.id != uid:
            return
        name = address(user)
        key = str(uid)
        first = key not in self.prefs
        remember = False
        if cmd == "/off":
            answer = "AI o‘chirildi. /stop barcha avtomatik javoblarni to‘xtatadi."
        elif cmd == "/ai" and self.ready and self.prefs.get(key) == "notice":
            self.ai.add(uid)
            answer = "Shu chat uchun mahalliy AI yoqildi. O‘chirish uchun /off yozing."
        elif cmd in ("/ai", "/help", "/start"):
            answer = NOTICE if self.ready else "AI hozir mavjud emas. Avtojavobni to‘xtatish uchun /stop yozing."
        elif SECRET.search(text) or len(text)>1800:
            answer = SAFE
        elif not text:
            answer = "Faylni tahlil qila olmayman. Iltimos, matn qilib yozing."
        else:
            answer = ""
            if uid in self.ai and not self.busy.locked() and not event.fwd_from and not event.media:
                tone = "warm and respectful" if name else "formal"
                async with self.busy:
                    answer = await asyncio.to_thread(local_ai, text, list(self.history[uid]), tone)
                remember = bool(answer)
                if answer and name and not self.history[uid]:
                    answer = name + ", " + answer
            answer = answer or basic(text, name)
        if first and cmd not in ("/ai","/help","/start"):
            answer += "\n\n" + (NOTICE if self.ready else "Avtojavobni to‘xtatish uchun /stop yozing.")
        now = time.time()
        for bucket, limit in ((self.sent[uid], 6), (self.sent[0], 30)):
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                return
        if now < self.block_until or self.newest.get(uid) != event.id:
            return
        self.sent[uid].append(now)
        self.sent[0].append(now)
        await self.client.send_message(await event.get_input_chat(), PREFIX + answer,
                                       parse_mode=None, link_preview=False)
        if first:
            self.prefs[key] = "notice" if self.ready else "basic"
            save(STATE, self.prefs)
        if remember and uid in self.ai:
            self.history[uid].extend([dict(role="user", content=text), dict(role="assistant", content=answer)])


def available():
    import http.client
    conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=2)
    try:
        conn.request("GET", "/api/tags")
        return any(m["name"] == "qwen3:4b" for m in json.loads(conn.getresponse().read())["models"])
    except Exception:
        return False
    finally:
        conn.close()


async def main():
    if "--logout" in sys.argv and not VAULT.exists():
        print("Sessiya mavjud emas.")
        return
    if VAULT.exists():
        config = load(VAULT)
    else:
        print("https://my.telegram.org/apps — API development tools")
        app_id = int(input("API ID: ").strip())
        secret = getpass.getpass("API hash (yashirin): ").strip()
        if not re.fullmatch("[0-9a-fA-F]{32}", secret):
            raise ValueError("API hash")
        config = dict(app_id=app_id, secret=secret, session="")
    client = TelegramClient(StringSession(config["session"]), config["app_id"], config["secret"],
                            device_model="Telegram Agent UZ", flood_sleep_threshold=0)
    try:
        await client.start(phone=lambda: getpass.getpass("Telefon (+998...): "),
                           code_callback=lambda: getpass.getpass("Telegram kodi: "),
                           password=lambda: getpass.getpass("2FA paroli: "))
        me = await client.get_me()
        if me.bot:
            raise ValueError("user account required")
        if "--logout" in sys.argv:
            if await client.log_out():
                VAULT.unlink(missing_ok=True)
            return
        config["session"] = client.session.save()
        save(VAULT, config)
        client.me_id = me.id
        prefs = load(STATE) if STATE.exists() else {}
        ready = available()
        if ready:
            prefs = {k:v for k,v in prefs.items() if v!="basic"}
        agent = Agent(client, prefs, ready)
        client.add_event_handler(agent.handle, events.NewMessage())
        print("Agent faol. To‘xtatish: Ctrl+C. Mahalliy AI:", "tayyor" if ready else "o‘chiq")
        await client.run_until_disconnected()
    finally:
        await client.disconnect()


if __name__ == "__main__":
    mutex = win32event.CreateMutex(None, False, "Local\\TelegramAgentUZ")
    if win32api.GetLastError() == 183:
        sys.exit("Agent allaqachon ishlayapti.")
    try:
        asyncio.run(main())
    except KeyboardInterrupt:
        pass
    except Exception as error:
        sys.exit("Agent to‘xtadi. Ulanish va kalitlarni tekshiring. " + type(error).__name__)
