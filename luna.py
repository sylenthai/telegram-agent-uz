import asyncio
import getpass
import http.client
import json
import re
import time
from collections import deque
from types import SimpleNamespace

from brain import GUIDE, SECRET, acceptable

MODEL = "gpt-5.6-luna"
NOTICE = ("Shu chatda keyingi xabarlarni va tahlil so‘ragan fayllarni tashqi AI bilan "
          "qayta ishlash uchun shu xabarga «Ha» deb javob bering. O‘chirish uchun /off.")


class ServiceError(Exception):
    pass


def request(host, path, data=None, key=None):
    headers = {"Content-Type":"application/json"}
    if key:
        headers["Authorization"] = "Bearer " + key
    conn = http.client.HTTPSConnection(host, timeout=30)
    try:
        conn.request("GET" if data is None else "POST", path,
                     None if data is None else json.dumps(data), headers)
        r = conn.getresponse()
        if r.status==429 and host=="api.openai.com":
            try:
                error=json.loads(r.read(8192)).get("error",{})
                if {error.get("type"),error.get("code")} & {"insufficient_quota","credit_balance_exhausted","organization_spend_limit_exceeded","project_spend_limit_exceeded","api_key_spend_limit_exceeded"}:
                    raise ServiceError("AI HTTP 429 insufficient_quota")
            except (AttributeError,ValueError,TypeError):
                pass
        if r.status != 200:
            raise ServiceError(f"{host} HTTP {r.status}")
        return json.loads(r.read())
    finally:
        conn.close()


class Luna:
    def __init__(self, key):
        self.key = key
        self.calls = deque()
        self.retry_at=0

    def __call__(self, text, history, tone, attachment=None):
        now = time.monotonic()
        while self.calls and self.calls[0] < now - 3600:
            self.calls.popleft()
        if now<self.retry_at or len(self.calls) >= 60 or SECRET.search(text):
            return ""
        self.calls.append(now)
        content = text
        if attachment:
            content = [dict(type="input_text",text=text),attachment]
        data = dict(model=MODEL, store=False, max_output_tokens=1050,
                    reasoning={"effort":"none"},
                    instructions=GUIDE + "\nOhang: " + tone,
                    input=[*history,dict(role="user",content=content)])
        try:
            out = request("api.openai.com", "/v1/responses", data, self.key)
            if out.get("status") != "completed":
                return ""
            result = "".join(c["text"] for item in out["output"] if item["type"]=="message"
                             for c in item["content"] if c["type"]=="output_text").strip()
            if acceptable(result):
                return result
        except ServiceError as exc:
            if "429" in str(exc):
                self.retry_at=time.monotonic()+(60 if "insufficient_quota" in str(exc) else 15)
            print(str(exc))
        except Exception:
            print("OpenAI bilan ulanishda xato.")
        return ""


def configure(root, load, save, bot, reset):
    path = root / "luna.bin"
    cfg = load(path) if path.exists() and not reset else {}
    if not cfg.get("key"):
        cfg["key"] = getpass.getpass("YANGI OpenAI API key (yashirin): ").strip()
    if not cfg["key"].startswith("sk-"):
        raise ServiceError("OpenAI kalit formati xato.")
    request("api.openai.com", "/v1/models/" + MODEL, key=cfg["key"])
    if bot:
        if not cfg.get("token"):
            cfg["token"] = getpass.getpass("YANGI BotFather token (yashirin): ").strip()
        if not re.fullmatch(r"\d+:[\w-]{25,}", cfg["token"]):
            raise ServiceError("Bot token formati xato.")
        bot.call_token = cfg["token"]
        bot.me_id = bot.call("getMe", {})["id"]
        if bot.call("getWebhookInfo", {}).get("url"):
            raise ServiceError("Bot webhook orqali boshqa xizmatga ulangan.")
    save(path,cfg)
    return Luna(cfg["key"])


class Bot:
    def call(self, method, data):
        result = request("api.telegram.org", "/bot"+self.call_token+"/"+method, data)
        if not result.get("ok"):
            raise ServiceError("Telegram Bot API xatosi")
        return result["result"]

    async def send_message(self, uid, text, **kwargs):
        result = await asyncio.to_thread(self.call, "sendMessage", dict(chat_id=uid,text=text,
                                link_preview_options={"is_disabled":True}))

        return SimpleNamespace(id=result["message_id"])

    @staticmethod
    def event(m):
        sender = m.get("from", {})
        chat = m.get("chat", {})
        if (chat.get("type")!="private" or not sender or sender.get("is_bot")
                or sender["id"]!=chat["id"] or m.get("via_bot")):
            return None
        async def user():
            return SimpleNamespace(id=sender["id"],bot=False,deleted=False,is_self=False,
                                   contact=False,first_name=sender.get("first_name",""))
        async def peer():
            return chat["id"]
        return SimpleNamespace(chat_id=chat["id"],id=m["message_id"],is_private=True,
            date=SimpleNamespace(timestamp=lambda:m["date"]),get_sender=user,get_input_chat=peer,
            reply_to_msg_id=m.get("reply_to_message",{}).get("message_id"),raw_text=m.get("text",""),out=False,via_bot_id=None,fwd_from=m.get("forward_origin"),
            media=False,photo=m.get("photo"),document=m.get("document"),voice=m.get("voice"))

    async def run(self, agent):
        offset = 0
        tasks = set()
        print("Bot faol. GPT-5.6 Luna. To‘xtatish: Ctrl+C")
        while True:
            try:
                updates = await asyncio.to_thread(self.call,"getUpdates",
                    dict(offset=offset,timeout=18,allowed_updates=["message"]))
                for update in updates:
                    offset = update["update_id"] + 1
                    event = self.event(update.get("message",{}))
                    if event:
                        task = asyncio.create_task(agent.handle(event))
                        tasks.add(task)
                        task.add_done_callback(tasks.discard)
                        await asyncio.sleep(0)
            except ServiceError:
                raise
            except (OSError,http.client.HTTPException):
                await asyncio.sleep(5)
