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

import luna
import media
from privacy import IDENTITY, PRIVATE, identity_reply, outgoing, restricted
from telethon.tl import types
if sys.platform == "win32":
    import win32crypt
    import win32event
    import win32api
from telethon import TelegramClient, events, errors
from telethon.sessions import StringSession
from brain import SECRET, SAFE, NOTICE, natural, address, basic, local_ai, tone_for, simple_chat

ROOT = (Path(os.environ["LOCALAPPDATA"]) / "TelegramAgentUZ" if sys.platform=="win32" else Path("/data"))
VAULT = ROOT / "credentials.bin"
STATE = ROOT / "prefs.bin"
logging.disable(logging.CRITICAL)


def save(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    tmp = path.with_suffix(".tmp")
    if sys.platform != "win32":
        if path != STATE:
            raise ValueError("Only preferences may be saved")
        tmp.write_text(json.dumps(data))
        tmp.chmod(0o600)
        tmp.replace(path)
        return
    tmp.write_bytes(win32crypt.CryptProtectData(json.dumps(data).encode(), None, None, None, None, 1))
    tmp.replace(path)


def load(path):
    if sys.platform != "win32":
        return json.loads(path.read_text())
    return json.loads(win32crypt.CryptUnprotectData(path.read_bytes(), None, None, None, 1)[1])


class Agent:
    def __init__(self, client, prefs, ai_ready, model=None, state=None, memory=None):
        self.memory = memory
        self.state = state or STATE
        self.model = model or local_ai
        self.notice = luna.NOTICE if model else NOTICE
        self.mode = 'luna' if model else 'notice'
        self.offered = self.mode + "-notice-v3"
        self.enabled = self.mode + "-enabled-v3"
        self.legacy = self.mode + "-enabled-v2"
        self.client = client
        self.prefs = prefs
        self.ready = ai_ready
        self.ai = {int(k) for k,v in prefs.items() if ai_ready and v in (self.enabled,self.legacy) and k.isdigit()}
        self.history = defaultdict(lambda: deque(maxlen=6))
        self.jobs = {}
        self.sent = defaultdict(deque)
        self.block_until = 0
        self.newest = {}
        self.busy = asyncio.Semaphore(3)
        self.pending = {}
        self.greeted = {}
        self.own = deque(maxlen=150)
        self.sending = {}
        self.offers = {}
        self.peers = {}
        self.files = asyncio.Semaphore(1)
        self.file_calls = deque()
        self.cloud = isinstance(model,luna.Luna) and hasattr(client,"iter_download")

    async def send(self, uid, peer, text):
        text = outgoing(text)
        self.sending[uid] = text
        try:
            result = await self.client.send_message(peer,text,parse_mode=None,link_preview=False)
            if result:
                self.own.append((uid,result.id))
            return result
        finally:
            self.sending.pop(uid,None)

    def enable(self, uid):
        self.prefs[str(uid)] = self.enabled
        save(self.state,self.prefs)
        self.ai.add(uid)
        self.offers.pop(uid,None)
        self.pending.pop(uid,None)

    async def reaction(self, update):
        if not isinstance(update.peer,types.PeerUser):
            return
        uid = update.peer.user_id
        if self.offers.get(uid) != update.msg_id or not self.ready:
            return
        if self.prefs.get(str(uid)) not in (self.offered,self.legacy):
            return
        for r in update.reactions.recent_reactions or []:
            if (isinstance(r.peer_id,types.PeerUser) and r.peer_id.user_id==uid and not r.my
                    and getattr(r.reaction,"emoticon","") == "👍"):
                self.enable(uid)
                await self.send(uid,self.peers.get(uid,uid),"Rahmat, endi savolingizni yozishingiz mumkin.")
                break

    async def analyze(self,event,text,uid):
        ext = media.descriptor(event)
        if not ext:
            return media.FORMATS
        if not media.ASK.search(text):
            return "Tahlil kerak bo‘lsa, faylni savolingiz bilan birga yuboring. Maxfiy hujjatlarni yubormang."
        if self.prefs.get(str(uid)) == "disabled":
            return "AI o‘chiq. Ruxsat haqida ma’lumot olish uchun /help yuboring."
        if self.prefs.get(str(uid)) != self.enabled:
            return "Faylni ochmadim. Tahlil uchun ruxsat bergach, uni savolingiz bilan qayta yuboring."
        if media.PRIVATE.search(text):
            return SAFE
        now=time.monotonic()
        while self.file_calls and now-self.file_calls[0][0] > 3600:
            self.file_calls.popleft()
        if (self.files.locked() or len(self.file_calls)>=20
                or sum(u==uid for _,u in self.file_calls)>=5):
            return "Hozir fayl tahlili band. Iltimos, keyinroq qayta urinib ko‘ring."
        self.file_calls.append((now,uid))
        async with self.files:
            try:
                payload=await media.read(self.client,event,ext)
                if uid not in self.ai or self.newest.get(uid)!=event.id:
                    return ""
                answer=await asyncio.to_thread(self.model,text,[],"formal",payload)
                return answer or "Faylni ishonchli tahlil qila olmadim. Kerakli qismini matn qilib yubora olasizmi?"
            except (ValueError,TimeoutError,OSError):
                return "Fayl hajmi, formati yoki mazmuni sababli tahlilni bajara olmadim. "+media.FORMATS

    def clear_memory(self, uid):
        self.history.pop(uid,None)
        self.pending.pop(uid,None)
        if self.memory:
            self.memory.clear(uid)

    def context(self, uid):
        if self.memory and uid in self.ai:
            try:
                stored = self.memory.read(uid)
                if stored is not None:
                    self.history[uid] = deque(stored,maxlen=6)
            except Exception:
                self.history.pop(uid,None)
                print("Chat memory unavailable")
        return list(self.history[uid])

    def forget(self, uid):
        self.clear_memory(uid)
        self.offers.pop(uid,None)
        self.ai.discard(uid)
        self.peers.pop(uid,None)

    async def handle(self, event):
        uid = event.chat_id
        if not event.is_private or not uid or uid == 777000 or uid == self.client.me_id:
            return
        if event.out and ((uid,event.id) in self.own or self.sending.get(uid)==event.raw_text):
            return
        if event.id <= self.newest.get(uid, 0):
            return
        self.newest[uid] = event.id
        if uid in self.jobs:
            self.jobs.pop(uid).cancel()
        if event.out:
            self.history.pop(uid, None)
            self.pending.pop(uid, None)
            return
        if event.via_bot_id or getattr(event.media,"ttl_seconds",None) or getattr(event,"noforwards",False):
            return
        text = event.raw_text.strip()
        if not text and not event.media and not any(getattr(event,k,None) for k in ("photo","document","voice")):
            return
        cmd = text.casefold() if not event.fwd_from and not event.media else ""
        key = str(uid)
        phrase = cmd.strip().rstrip(".! ").replace("‘","'").replace("’","'").replace("ʻ","'")
        if re.fullmatch(r"(?:ai|sun'iy intellekt) ?(?:ni )?o'chir(?:ing)?|ai ?ga rozi emasman",phrase):
            cmd = "/off"
        if phrase in ("avtojavobni to'xtat", "avtojavoblarni to'xtat"):
            cmd = "/stop"
        if phrase in ("xotirani tozala","xotirani o'chir","xotirani unut","/forget"):
            cmd = "/forget"
            self.clear_memory(uid)
        elif phrase in ("xotirani yoq","/memory"):
            cmd = "/memory"
        stale = time.time() - event.date.timestamp() > 90
        if stale and cmd not in ("/stop", "/off"):
            return
        if cmd in ("/stop", "/off", "/start"):
            self.forget(uid)
            if cmd == "/stop":
                self.prefs[key] = "stop"
                save(self.state, self.prefs)
                return
            if cmd == "/off" and self.prefs.get(key) != "stop":
                self.prefs[key] = "disabled"
                save(self.state, self.prefs)
            if cmd == "/start":
                self.prefs.pop(key, None)
                save(self.state, self.prefs)
        if stale or self.prefs.get(key) == "stop":
            return
        quoted = getattr(event,"reply_to_msg_id",None)
        direct = (quoted and quoted == self.offers.get(uid) and phrase in ("ha","yes","да","mayli"))
        if direct or phrase in ("aiga roziman", "ai ga roziman", "ai'ga roziman", "sun'iy intellektga roziman",
                      "ha, aiga roziman", "ha, ai ga roziman", "ai bilan ishlashga roziman"):
            cmd = "accept"
            if self.ready and (self.prefs.get(key) in (self.offered, self.enabled) or (self.prefs.get(key)==self.legacy and uid in self.offers)):
                self.enable(uid)
        if (cmd not in ("accept", "/off", "/memory", "/forget") and text and not text.startswith("/") and not event.media and not event.fwd_from
                and len(text) <= 1800 and not SECRET.search(text)):
            prior = self.pending.get(uid, [])
            batch = (prior + [text])[-4:]
            self.pending[uid] = batch
            text = "\n".join(batch)
        else:
            self.pending.pop(uid, None)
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
                self.pending.pop(uid, None)

    async def reply(self, event, uid, text, cmd):
        user = await event.get_sender()
        if not user or user.bot or user.deleted or user.is_self or user.id != uid:
            return
        contact = address(user)
        if restricted(contact):
            contact = ""
        name = contact if time.monotonic() - self.greeted.get(uid, -3600) > 1800 else ""
        key = str(uid)
        first = key not in self.prefs or (self.ready and self.prefs.get(key) not in (self.offered,self.enabled,"disabled","stop"))
        attachment = bool(getattr(event,"photo",None) or getattr(event,"document",None))
        if self.prefs.get(key)==self.legacy:
            first = attachment and uid not in self.offers
        if self.prefs.get(key)==self.offered and uid not in self.offers:
            first = True
        if time.time()<self.block_until or any(
                len(self.sent[k])>=limit and self.sent[k][-limit]>time.time()-60
                for k,limit in ((uid,15),(0,60))):
            return
        casual = simple_chat(text) and not attachment
        intro_only = first and casual
        remember = False
        identity = identity_reply(text) if not attachment else ""
        if cmd == "/forget":
            first = False
            answer = "Shu chatdagi yordamchi xotirasi tozalandi va saqlash o‘chirildi."
        elif cmd == "/memory":
            if self.memory and uid in self.ai:
                if self.memory.read(uid) is None:
                    self.history.pop(uid,None)
                    self.memory.write(uid,[])
                first = False
                answer = "Xotira yoqildi. Oxirgi 3 savol-javob shifrlanib saqlanadi. O‘chirish uchun «Xotirani tozala» deb yozing."
            elif uid not in self.ai:
                answer = "Avval shu chatda AI uchun ruxsat kerak."
                first = self.prefs.get(key)!="disabled"
            else:
                answer = "Bu rejimda faqat vaqtinchalik xotira mavjud."
        elif identity:
            first = False
            answer = identity
        elif cmd == "/off":
            answer = "AI o‘chirildi. Barcha avtomatik javoblarni to‘xtatish uchun «Avtojavobni to‘xtat» deb yozing."
        elif cmd == "accept" and self.prefs.get(key)==self.enabled:
            answer = "Rahmat! Endi shu chatda AI javob beradi. Istalgan vaqtda «AIni o‘chir» deb yozishingiz mumkin."
        elif cmd in ("accept", "/help", "/start"):
            first = uid not in self.ai
            if self.prefs.get(key)==self.legacy:
                first = False
            answer = self.notice if self.ready else "AI hozir mavjud emas. Avtojavobni to‘xtatish uchun /stop yozing."
            if self.memory:
                answer += ("\n\n«Xotirani yoq» desangiz, keyingi 3 ta savol-javob shifrlab saqlanadi. "
                           "«Xotirani tozala» desangiz, saqlangan tarix o‘chadi.")
        elif SECRET.search(text) or len(text)>1800:
            answer = SAFE
        elif getattr(event,"voice",None):
            answer = "Ovozli xabaringiz keldi. Iltimos, asosiy gapni yozib yubora olasizmi?"
        elif getattr(event,"sticker",None):
            answer = "Stikeringizni oldim. Nima gaplar?"
        elif getattr(event,"video",None):
            answer = "Videoni oldim. Qaysi joyiga e’tibor berish kerakligini yozib yubora olasizmi?"
        elif attachment and self.cloud:
            answer = await self.analyze(event,text,uid)
        elif attachment or not text:
            answer = "Iltimos, mazmunini matn qilib yuboring."
        else:
            answer = ""
            if not casual and uid in self.ai and not self.busy.locked() and not event.fwd_from and not event.media:
                tone = tone_for(contact)
                async with self.busy:
                    answer = await asyncio.to_thread(self.model, text, self.context(uid), tone)
                remember = bool(answer) and not restricted(answer) and not media.PRIVATE.search(text) and not media.PRIVATE.search(answer)
                model_text = answer
                if answer and name and not self.history[uid] and not answer.casefold().startswith(
                        ("salom", "assalom", "va alaykum", "hello", "здрав", name.casefold())):
                    answer = name + ", " + (answer[0].lower() + answer[1:] if answer.startswith(
                        ("Siz", "Bu ", "Men ", "Iltimos", "Hozir ", "Avval ", "Agar ")) else answer)
            answer = answer or basic(text, name)
            if not first and self.ready and uid not in self.ai and "aniq javob bera olmayman" in answer:
                answer += " AI yordamidan foydalanish haqida /help orqali bilib olishingiz mumkin."
        if outgoing(answer) != answer:
            remember = False
            first = False
            answer = PRIVATE
        answer = natural(answer,text if not attachment else "")
        if not answer:
            answer = "Iltimos, savolingizni biroz aniqlashtiring."
        if intro_only:
            if key not in self.prefs:
                if text.casefold().strip("!. ") in ("hi","hello"):
                    answer = answer.replace("How can I help?", IDENTITY + " How can I help?")
                elif text.casefold().strip("!. ") in ("привет","здравствуйте"):
                    answer = answer.replace("Чем могу помочь?", IDENTITY + " Чем могу помочь?")
                else:
                    answer = answer.replace("Marhamat, qanday yordam bera olaman?", IDENTITY + " Qanday yordam bera olaman?")
        elif first and cmd not in ("accept","/help","/start"):
            answer += "\n\n" + (self.notice if self.ready else "Avtojavobni to‘xtatish uchun /stop yozing.")
        now = time.time()
        for bucket, limit in ((self.sent[uid], 15), (self.sent[0], 60)):
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                return
        if now < self.block_until or self.newest.get(uid) != event.id:
            return
        self.sent[uid].append(now)
        self.sent[0].append(now)
        peer = await event.get_input_chat()
        result = await self.send(uid,peer,answer)
        if result and self.notice in answer and (uid not in self.ai or self.prefs.get(key)==self.legacy):
            self.offers[uid]=result.id
            self.peers[uid]=peer
        if name and name in answer:
            self.greeted[uid] = time.monotonic()
        if intro_only and key not in self.prefs:
            self.prefs[key] = "introduced"
            save(self.state, self.prefs)
        elif not intro_only and first and self.prefs.get(key)!=self.legacy:
            self.prefs[key] = self.offered if self.ready else "basic"
            save(self.state, self.prefs)
        if remember and uid in self.ai and self.newest.get(uid)==event.id:
            self.history[uid].extend([dict(role="user", content=text), dict(role="assistant", content=model_text)])
            if self.memory and self.memory.path(uid).exists():
                self.memory.write(uid,self.history[uid])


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


async def main(background=False, on_ready=None):
    model = None
    if background:
        model = luna.Luna(load(ROOT / "luna.bin")["key"])
    elif "--luna" in sys.argv:
        bot = luna.Bot() if "--bot" in sys.argv else None
        model = luna.configure(ROOT, load, save, bot, "--reset" in sys.argv)
        if bot:
            path = ROOT / f"bot-{bot.me_id}.bin"
            prefs = load(path) if path.exists() else {}
            await bot.run(Agent(bot, prefs, True, model, path))
            return
    if "--logout" in sys.argv and not VAULT.exists():
        print("Sessiya mavjud emas.")
        return
    if VAULT.exists() or background:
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
        if background:
            await client.connect()
            if not await client.is_user_authorized():
                raise PermissionError("Telegram login required")
        else:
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
        if "--setup" in sys.argv:
            (ROOT / "paused").unlink(missing_ok=True)
            print("Sozlandi. Fon rejimi avtomatik ishga tushadi.")
            return
        client.me_id = me.id
        prefs = load(STATE) if STATE.exists() else {}
        ready = bool(model) or available()
        agent = Agent(client, prefs, ready, model)
        client.add_event_handler(agent.handle, events.NewMessage())
        client.add_event_handler(agent.reaction,events.Raw(types.UpdateMessageReactions))
        if on_ready:
            on_ready()
        print("Agent faol. To‘xtatish: Ctrl+C. AI:", luna.MODEL if model else "mahalliy", "tayyor" if ready else "o‘chiq")
        await client.run_until_disconnected()
    finally:
        await client.disconnect()


if __name__ == "__main__":
    mutex = win32event.CreateMutex(None, False, "Local\\TelegramAgentUZ")
    if win32api.GetLastError() == 183:
        sys.exit("Agent allaqachon ishlayapti.")
    try:
        asyncio.run(main())
    except luna.ServiceError as exc:
        sys.exit(str(exc))
    except KeyboardInterrupt:
        pass
    except Exception as error:
        sys.exit("Agent to‘xtadi. Ulanish va kalitlarni tekshiring. " + type(error).__name__)
