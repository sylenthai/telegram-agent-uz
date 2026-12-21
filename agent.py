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
from dialogue import Chat, local_turn, safe_address, normalize, ANALYZE
from privacy import PRIVATE, identity_reply, outgoing, restricted
from telethon.tl import types

if sys.platform == "win32":
    import win32crypt
    import win32event
    import win32api
from telethon import TelegramClient, events, errors
from telethon.sessions import StringSession
from brain import SECRET, SAFE, NOTICE, natural, address, basic, local_ai, tone_for

ROOT = (
    Path(os.environ["LOCALAPPDATA"]) / "TelegramAgentUZ" if sys.platform == "win32" else Path("/data")
)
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
        self.mode = "luna" if model else "notice"
        self.offered = self.mode + "-notice-v3"
        self.enabled = self.mode + "-enabled-v3"
        self.legacy = self.mode + "-enabled-v2"
        self.client = client
        self.prefs = prefs
        self.ready = ai_ready
        self.ai = {
            int(k)
            for k, v in prefs.items()
            if ai_ready and v in (self.enabled, self.legacy) and k.isdigit()
        }
        self.history = defaultdict(lambda: deque(maxlen=6))
        self.jobs = {}
        self.sent = defaultdict(deque)
        self.block_until = 0
        self.newest = {}
        self.busy = asyncio.Semaphore(3)
        self.pending = {}
        self.greeted = {}
        self.chats = defaultdict(Chat)
        self.extended = set()
        self.loaded = set()
        self.persistent = set()
        self.own = deque(maxlen=150)
        self.sending = {}
        self.offers = {
            int(k.split(":")[1]): v
            for k, v in prefs.items()
            if k.startswith("offer:")
            and k[6:].isdigit()
            and isinstance(v, int)
            and prefs.get(k[6:]) in (self.offered, self.legacy)
        }
        self.peers = {}
        self.files = asyncio.Semaphore(1)
        self.file_calls = deque()
        self.cloud = isinstance(model, luna.Luna) and hasattr(client, "iter_download")

    async def send(self, uid, peer, text):
        text = outgoing(text)
        self.sending[uid] = text
        try:
            result = await self.client.send_message(peer, text, parse_mode=None, link_preview=False)
            if result:
                self.own.append((uid, result.id))
            return result
        finally:
            self.sending.pop(uid, None)

    def enable(self, uid):
        self.prefs.pop(f"offer:{uid}", None)
        self.prefs[str(uid)] = self.enabled
        save(self.state, self.prefs)
        self.ai.add(uid)
        self.offers.pop(uid, None)
        self.pending.pop(uid, None)

    async def reaction(self, update):
        if not isinstance(update.peer, types.PeerUser):
            return
        uid = update.peer.user_id
        if self.offers.get(uid) != update.msg_id or not self.ready:
            return
        if self.prefs.get(str(uid)) not in (self.offered, self.legacy):
            return
        for r in update.reactions.recent_reactions or []:
            if (
                isinstance(r.peer_id, types.PeerUser)
                and r.peer_id.user_id == uid
                and not r.my
                and getattr(r.reaction, "emoticon", "") == "👍"
            ):
                chat = self.chats[uid].fresh()
                pending = chat.last_request
                self.enable(uid)
                if pending and self.newest.get(uid) == pending[0].id:
                    await self.reply(pending[0], uid, "", "resume")
                else:
                    await self.send(uid, self.peers.get(uid, uid), "Bo‘ldi, savolingizni yozavering.")
                break

    async def analyze(self, event, text, uid, current_id):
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
        now = time.monotonic()
        while self.file_calls and now - self.file_calls[0][0] > 3600:
            self.file_calls.popleft()
        if (
            self.files.locked()
            or len(self.file_calls) >= 20
            or sum(u == uid for _, u in self.file_calls) >= 5
        ):
            return "Hozir fayl tahlili band. Iltimos, keyinroq qayta urinib ko‘ring."
        self.file_calls.append((now, uid))
        async with self.files:
            try:
                payload = await media.read(self.client, event, ext)
                if uid not in self.ai or self.newest.get(uid) != current_id:
                    return ""
                answer = await asyncio.to_thread(self.model, text, [], tone_for(""), payload)
                return (
                    answer
                    or "Faylni ishonchli tahlil qila olmadim. Kerakli qismini matn qilib yubora olasizmi?"
                )
            except (ValueError, TimeoutError, OSError):
                return (
                    "Fayl hajmi, formati yoki mazmuni sababli tahlilni bajara olmadim. " + media.FORMATS
                )

    def clear_memory(self, uid):
        self.history.pop(uid, None)
        self.chats.pop(uid, None)
        self.pending.pop(uid, None)
        self.loaded.discard(uid)
        self.extended.discard(uid)
        self.persistent.discard(uid)
        if self.memory:
            self.memory.clear(uid)

    def restore(self, uid):
        if not self.memory or uid not in self.ai:
            return
        if uid in self.loaded:
            if uid in self.persistent and not self.memory.path(uid).exists():
                self.clear_memory(uid)
            return
        try:
            record = self.memory.record(uid)
            if isinstance(record, dict):
                self.extended.add(uid)
                self.chats[uid].alias = record.get("alias", "")
                record = record["turns"]
            if record is not None:
                self.persistent.add(uid)
                self.history[uid] = deque(record, maxlen=24 if uid in self.extended else 6)
            self.loaded.add(uid)
        except Exception:
            print("Chat memory unavailable")

    def persist(self, uid):
        if self.memory and uid in self.persistent:
            self.memory.write(
                uid, self.history[uid], extended=uid in self.extended, alias=self.chats[uid].alias
            )

    def context(self, uid, question=""):
        self.restore(uid)
        turns = list(self.history[uid])
        if len(turns) <= 6 or not question:
            return turns[-6:]
        # Two recent turns plus the older exchange most relevant to this question.
        terms = {w for w in normalize(question).split() if len(w) > 3}
        best, score = turns[-6:-4], 0
        for i in range(0, len(turns) - 4, 2):
            pair = turns[i : i + 2]
            words = set(normalize(" ".join(m["content"] for m in pair)).split())
            matches = len(terms & words)
            if matches and matches >= score:
                best, score = pair, matches
        return best + turns[-4:]

    def clear_recent(self, uid):
        chat = self.chats.get(uid)
        if chat:
            chat.last_file = chat.last_request = None
            chat.topic = ""
            chat.last_offer = 0

    def expire_request(self, uid, stamp):
        chat = self.chats.get(uid)
        if chat and chat.last_offer == stamp:
            chat.last_request = None

    def expire_file(self, uid, message_id):
        chat = self.chats.get(uid)
        if chat and chat.last_file and chat.last_file.id == message_id:
            chat.last_file = None

    def forget(self, uid):
        self.clear_memory(uid)
        self.offers.pop(uid, None)
        self.prefs.pop(f"offer:{uid}", None)
        self.ai.discard(uid)
        self.peers.pop(uid, None)

    async def handle(self, event):
        uid = event.chat_id
        if not event.is_private or not uid or uid == 777000 or uid == self.client.me_id:
            return
        if event.out and ((uid, event.id) in self.own or self.sending.get(uid) == event.raw_text):
            return
        if event.id <= self.newest.get(uid, 0):
            return
        self.newest[uid] = event.id
        if uid in self.jobs:
            self.jobs.pop(uid).cancel()
        if event.out:
            if uid not in self.persistent:
                self.history.pop(uid, None)
            self.clear_recent(uid)
            self.pending.pop(uid, None)
            return
        if (
            event.via_bot_id
            or getattr(event.media, "ttl_seconds", None)
            or getattr(event, "noforwards", False)
        ):
            return
        text = event.raw_text.strip()
        if (
            not text
            and not event.media
            and not any(getattr(event, k, None) for k in ("photo", "document", "voice"))
        ):
            return
        cmd = text.casefold() if not event.fwd_from and not event.media else ""
        key = str(uid)
        phrase = cmd.strip().rstrip(".! ").replace("‘", "'").replace("’", "'").replace("ʻ", "'")
        if re.fullmatch(r"(?:ai|sun'iy intellekt) ?(?:ni )?o'chir(?:ing)?|ai ?ga rozi emasman", phrase):
            cmd = "/off"
        if phrase in ("avtojavobni to'xtat", "avtojavoblarni to'xtat"):
            cmd = "/stop"
        if phrase in ("xotirani tozala", "xotirani o'chir", "xotirani unut", "/forget"):
            cmd = "/forget"
            self.clear_memory(uid)
            self.offers.pop(uid, None)
            self.peers.pop(uid, None)
            if self.prefs.pop(f"offer:{uid}", None) is not None:
                save(self.state, self.prefs)
        elif phrase in ("xotirani yoq", "/memory"):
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
        quoted = getattr(event, "reply_to_msg_id", None)
        chat = self.chats[uid].fresh()
        current_offer = (
            chat.topic == "permission"
            and time.monotonic() - chat.last_offer < 120
            and uid in self.offers
        )
        addressed = quoted == self.offers.get(uid) if quoted else current_offer
        direct = addressed and phrase in ("ha", "yes", "да", "mayli")
        if addressed and phrase in ("yo'q", "yoq", "нет", "no"):
            self.forget(uid)
            self.prefs[key] = "disabled"
            save(self.state, self.prefs)
            cmd = "/off"
        if direct or phrase in (
            "aiga roziman",
            "ai ga roziman",
            "ai'ga roziman",
            "sun'iy intellektga roziman",
            "ha, aiga roziman",
            "ha, ai ga roziman",
            "ai bilan ishlashga roziman",
        ):
            cmd = "accept"
            if self.ready and (
                self.prefs.get(key) in (self.offered, self.enabled)
                or (self.prefs.get(key) == self.legacy and uid in self.offers)
            ):
                self.enable(uid)
                if chat.last_request and chat.topic == "permission":
                    cmd = "resume"
        if cmd != "resume":
            chat.last_request = None
        if (
            cmd not in ("accept", "resume", "/off", "/memory", "/forget")
            and text
            and not text.startswith("/")
            and not event.media
            and not event.fwd_from
            and len(text) <= 1800
            and not SECRET.search(text)
        ):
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

    def remember_choice(self, uid, chat, text):
        phrase = normalize(text)
        match = re.fullmatch(
            r"meni ([^\W\d_][^\W\d_']{0,21}(?:'[a-z]+)?(?: aka| opa)?) deb (?:chaqir|ata|yoz)(?:ing)?",
            phrase,
        )
        if match and not restricted(match[1]):
            chat.alias = match[1].capitalize()
            self.persist(uid)
            return "Xo‘p, " + chat.alias + "!"
        if phrase in {
            "ismim nima",
            "meni nima deb chaqirasan",
            "ismimni eslaysanmi",
            "mening ismim nima",
        }:
            return (
                "Sizni " + chat.alias + " deb chaqiraman." if chat.alias else "Sizni qanday chaqiray?"
            )
        return ""

    def limited(self, uid):
        now = time.time()
        for k, limit in ((uid, 15), (0, 60)):
            bucket = self.sent[k]
            while bucket and bucket[0] <= now - 60:
                bucket.popleft()
            if len(bucket) >= limit:
                return True
        return now < self.block_until

    async def reply(self, event, uid, text, cmd):
        user = await event.get_sender()
        if not user or user.bot or user.deleted or user.is_self or user.id != uid or self.limited(uid):
            return
        self.restore(uid)
        chat = self.chats[uid].fresh()
        key = str(uid)
        state = self.prefs.get(key)
        source = event
        if cmd == "resume" and chat.last_request:
            source, text = chat.last_request
            chat.last_request = None
            if text == "/memory":
                cmd = "/memory"
        contact = chat.alias or address(user)
        if restricted(contact):
            contact = ""
        name = (
            safe_address(contact, text)
            if time.monotonic() - self.greeted.get(uid, -3600) > 1800
            else ""
        )
        attachment = bool(getattr(source, "photo", None) or getattr(source, "document", None))
        plain = not source.fwd_from and not source.media and not attachment
        words = normalize(text)
        identity = identity_reply(text) if not attachment else ""
        ai_on = uid in self.ai
        offer = False
        request = None
        remember = False
        topic = "chat"
        answer = ""
        if cmd == "/forget":
            answer = "Shu suhbat xotirasini tozaladim."
        elif cmd == "/memory":
            if self.memory and ai_on:
                self.persistent.add(uid)
                self.extended.add(uid)
                self.loaded.add(uid)
                self.history[uid] = deque(
                    self.history[uid] if self.memory.path(uid).exists() else [], maxlen=24
                )
                self.persist(uid)
                answer = "Endi shu chatdagi oxirgi 12 savol-javobni eslab qolaman. O‘chirish uchun «Xotirani tozala» deb yozing."
            elif not ai_on and self.ready and self.memory:
                offer = True
                request = (source, "/memory")
            else:
                answer = "Bu yerda faqat joriy suhbatni eslayman."
        elif cmd == "/off":
            answer = "Xo‘p, AI o‘chirildi."
        elif cmd in ("accept", "resume") and ai_on and not text:
            answer = "Bo‘ldi, savolingizni yozavering."
        elif cmd == "accept" and ai_on:
            answer = "Bo‘ldi, savolingizni yozavering."
        elif cmd in ("accept", "/help", "/start"):
            if self.ready and state != self.enabled:
                offer = True
            else:
                answer = "Savolingizni yozing. AI javoblarini to‘xtatish uchun «AIni o‘chir» deng."
            if self.memory and cmd == "/help" and not offer:
                answer += " Xotira uchun «Xotirani yoq», o‘chirish uchun «Xotirani tozala» deb yozing."
        elif identity:
            answer = identity
        elif SECRET.search(text) or media.PRIVATE.search(text) or len(text) > 1800:
            answer = SAFE
        elif getattr(source, "voice", None):
            answer = "Ovozli xabarni tinglay olmayman. Qisqacha yozib yuborasizmi?"
        elif getattr(source, "sticker", None):
            answer = "Nima gaplar?"
        elif getattr(source, "video", None):
            answer = "Videodagi kerakli joydan skrinshot yubora olasizmi?"
        elif source.fwd_from:
            answer = "Bu xabarning qaysi joyi haqida so‘ramoqchisiz?"
        else:
            if (
                plain
                and chat.last_file
                and (ANALYZE.fullmatch(words) or (chat.topic == "file" and media.ASK.search(text)))
            ):
                last = chat.last_file
                if (
                    last.chat_id == uid
                    and not last.fwd_from
                    and (
                        not getattr(source, "reply_to_msg_id", None)
                        or source.reply_to_msg_id == last.id
                    )
                ):
                    source = last
                    attachment = True
            if attachment and self.cloud:
                if source == event:
                    chat.last_file = None
                if not media.descriptor(source):
                    answer = media.FORMATS
                else:
                    chat.last_file = source
                    asyncio.get_running_loop().call_later(300, self.expire_file, uid, source.id)
                    topic = "file"
                    if not media.ASK.search(text):
                        answer = "Nimaga e’tibor beray? Masalan, «Qisqacha xulosa qil» deb yozing."
                    elif state == self.enabled:
                        answer = await self.analyze(source, text, uid, event.id)
                    elif state == "disabled":
                        answer = "Faylni tahlil qilish uchun AI o‘chiq. Uni /start orqali yoqishingiz mumkin."
                    else:
                        offer = True
                        request = (source, text)
            elif attachment or not text:
                answer = "Matnini yubora olasizmi?"
            else:
                if plain:
                    answer = self.remember_choice(uid, chat, text)
                turn = local_turn(
                    text, name, chat.topic, self.cloud, ai_on and bool(self.history.get(uid))
                )
                if not answer and turn.answer:
                    answer, topic = turn.answer, turn.topic
                if not answer:
                    if chat.topic == "analyze" and plain and "?" not in text:
                        text = "Quyidagi matnni qisqacha tahlil qiling:\n" + text
                    elif chat.topic == "translate" and plain and "?" not in text:
                        text = "Tarjima so‘rovi:\n" + text
                    if ai_on and plain:
                        if self.busy.locked():
                            answer = "Hozir biroz bandman. Bir ozdan keyin yana yozasizmi?"
                        else:
                            history = self.context(uid, text)
                            async with self.busy:
                                answer = await asyncio.to_thread(
                                    self.model, text, history, tone_for(contact)
                                )
                            remember = (
                                bool(answer)
                                and not restricted(answer)
                                and not media.PRIVATE.search(answer)
                            )
                            topic = "answer"
                            if not answer:
                                answer = "Hozir javobni tayyorlay olmadim. Birozdan keyin yana urinib ko‘ring."
                    else:
                        answer = basic(text, name)
                        generic = any(
                            s in answer
                            for s in (
                                "Qaysi jihati",
                                "qaysi jihati",
                                "Savolingizni biroz",
                                "savolingizni biroz",
                            )
                        )
                        if generic and self.ready and state != "disabled" and plain:
                            if uid in self.offers and chat.topic == "permission":
                                answer = "AI yordamini xohlasangiz, yuqoridagi savolga «Ha» deb javob bering."
                            else:
                                offer = True
                                request = (source, text)
        if offer:
            answer = self.notice
            if cmd == "/memory":
                answer = "Shu chatda 12 savol-javobni shifrlab saqlayman. " + answer
            topic = "permission"
        if outgoing(answer) != answer:
            remember = False
            answer = PRIVATE
        answer = natural(answer, text if not attachment else "") or "Nimani nazarda tutdingiz?"
        if self.limited(uid) or self.newest.get(uid) != event.id:
            return
        peer = await event.get_input_chat()
        if self.newest.get(uid) != event.id:
            return
        now = time.time()
        self.sent[uid].append(now)
        self.sent[0].append(now)
        result = await self.send(uid, peer, answer)
        if self.newest.get(uid) != event.id:
            return
        chat.advance(topic)
        if topic != "file" and not offer:
            chat.last_file = None
        if offer and result:
            self.offers[uid] = result.id
            self.peers[uid] = peer
            chat.last_offer = time.monotonic()
            chat.last_request = request
            asyncio.get_running_loop().call_later(120, self.expire_request, uid, chat.last_offer)
            if isinstance(result.id, int):
                self.prefs[f"offer:{uid}"] = result.id
            if state != self.legacy:
                self.prefs[key] = self.offered
            save(self.state, self.prefs)
        if name and name in answer:
            self.greeted[uid] = time.monotonic()
        if remember and uid in self.ai:
            self.history[uid].extend(
                [dict(role="user", content=text), dict(role="assistant", content=answer)]
            )
            self.persist(uid)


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
    client = TelegramClient(
        StringSession(config["session"]),
        config["app_id"],
        config["secret"],
        device_model="Telegram Agent UZ",
        flood_sleep_threshold=0,
    )
    try:
        if background:
            await client.connect()
            if not await client.is_user_authorized():
                raise PermissionError("Telegram login required")
        else:
            await client.start(
                phone=lambda: getpass.getpass("Telefon (+998...): "),
                code_callback=lambda: getpass.getpass("Telegram kodi: "),
                password=lambda: getpass.getpass("2FA paroli: "),
            )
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
        client.add_event_handler(agent.reaction, events.Raw(types.UpdateMessageReactions))
        if on_ready:
            on_ready()
        print(
            "Agent faol. To‘xtatish: Ctrl+C. AI:",
            luna.MODEL if model else "mahalliy",
            "tayyor" if ready else "o‘chiq",
        )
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
