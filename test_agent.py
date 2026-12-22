import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import agent
from brain import address, basic, local_ai, acceptable, tone_for


def image_fixture(fmt="PNG"):
    from io import BytesIO
    from PIL import Image

    buf = BytesIO()
    Image.new("RGB", (16, 12), "red").save(buf, fmt)
    return buf.getvalue()


def msg(i, text="Salom", uid=42, **kw):
    user = Obj(id=uid, first_name="Oyijon", contact=True, bot=False, deleted=False, is_self=False)
    data = dict(
        id=i,
        chat_id=uid,
        is_private=True,
        out=False,
        raw_text=text,
        via_bot_id=None,
        fwd_from=None,
        media=None,
        date=Obj(timestamp=time.time),
        get_sender=AsyncMock(return_value=user),
        get_input_chat=AsyncMock(return_value=uid),
    )
    return Obj(**{**data, **kw})


class Checks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.send = AsyncMock()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name) / "prefs.bin"
        p = patch.object(agent, "STATE", self.state)
        p.start()
        self.addCleanup(p.stop)
        self.a = agent.Agent(Obj(me_id=8, send_message=self.send), {}, True, state=self.state)

    def test_names(self):
        self.assertEqual(address(Obj(contact=True, first_name="Ali aka")), "Ali aka")
        self.assertEqual(address(Obj(contact=False, first_name="Onam")), "")
        self.assertEqual(address(Obj(contact=True, first_name="@evil")), "")
        self.assertIn("Onajon", basic("Salom", "Onajon"))

    def test_encryption(self):
        agent.save(self.state, {"test": "demo-data"})
        self.assertNotIn(b"demo-data", self.state.read_bytes())
        self.assertEqual(agent.load(self.state), {"test": "demo-data"})

    async def test_filtered(self):
        for i, kw in enumerate(
            [
                dict(is_private=False),
                dict(uid=777000),
                dict(uid=8),
                dict(via_bot_id=1),
                dict(date=Obj(timestamp=lambda: 0)),
            ],
            1,
        ):
            await self.a.handle(msg(i, **kw))
        m = msg(8)
        m.get_sender.return_value.bot = True
        await self.a.handle(m)
        self.send.assert_not_called()

    async def test_stop(self):
        await self.a.handle(msg(1, "/stop"))
        await self.a.handle(msg(2))
        self.send.assert_not_called()
        self.assertEqual(agent.load(self.state)["42"], "stop")

    async def test_manual(self):
        pending = msg(1)
        pending.get_sender = asyncio.Event().wait
        job = asyncio.create_task(self.a.handle(pending))
        await asyncio.sleep(0.02)
        await self.a.handle(msg(2, "Ok", out=True))
        await job
        self.send.assert_not_called()
        await self.a.handle(msg(3))
        self.send.assert_called_once()

    async def test_burst(self):
        await asyncio.gather(self.a.handle(msg(1)), self.a.handle(msg(2, "Rahmat")))
        await self.a.handle(msg(2))
        self.send.assert_called_once()
        self.assertIn("Arzimaydi, Onajon", self.send.call_args.args[1])

    async def test_consent(self):
        with patch.object(self.a, "model", return_value="Tushunarli.") as model:
            for i, t in enumerate(
                ["/help", "AIga roziman", "Savol", "parol 123456", "AIni o‘chir", "Salom"], 1
            ):
                await self.a.handle(msg(i, t))
            model.assert_called_once_with("Savol", [], tone_for("Onajon"))
            self.assertNotIn(42, self.a.history)
            self.assertNotIn(42, self.a.ai)
            self.assertIn(agent.SAFE, self.send.call_args_list[3].args[1])
            for i in range(7, 18):
                await self.a.handle(msg(i))
            self.assertEqual(self.send.call_count, 15)

    def test_ollama(self):
        with patch("brain.http.client.HTTPConnection") as http:
            r = http.return_value.getresponse.return_value
            r.status = 200
            r.read.return_value = b'{"message":{"content":"Hello!"}}'
            self.assertEqual(local_ai("Hi", [], "formal"), "Hello!")
            r.read.return_value = b'{"message":{"content":"https://example.com"}}'
            self.assertFalse(local_ai("Hi", [], "formal"))
            r.status = 503
            self.assertFalse(local_ai("Hi", [], "formal"))

    def test_flash(self):
        import flash

        out = {"choices": [{"message": {"content": "Salom!"}, "finish_reason": "stop"}]}
        with patch.object(flash, "request", return_value=out) as req:
            model = flash.Flash("dummy")
            self.assertEqual(model("Hi", [], "formal"), "Salom!")
            data = req.call_args.args[2]
            self.assertEqual(data["model"], "deepseek-flash")
            self.assertEqual(data["thinking"]["type"], "disabled")
            self.assertEqual(req.call_args.args[:2], ("api.deepseek.com", "/chat/completions"))
            self.assertFalse(model("parol 1234", [], "formal"))
            req.assert_called_once()

    async def test_bot(self):
        import flash

        m = {
            "message_id": 3,
            "chat": {"type": "private", "id": 42},
            "from": {"id": 42},
            "date": time.time(),
            "text": "/start",
        }
        a = agent.Agent(self.a.client, {}, True, lambda *args: "ok", self.state)
        await a.handle(flash.Bot.event(m))
        self.assertNotIn("OpenAI", self.send.call_args.args[1])
        self.assertNotIn("mahalliy", self.send.call_args.args[1])
        m["chat"]["type"] = "group"
        self.assertIsNone(flash.Bot.event(m))

    async def test_watch_reconnect_and_pause(self):
        import watch

        root = self.state.parent
        vault = root / "credentials.bin"
        vault.touch()
        (root / "deepseek.bin").touch()
        pause = root / "paused"
        calls = []

        async def fake(background, on_ready):
            calls.append(background)
            if len(calls) == 1:
                raise ConnectionError()
            on_ready()
            pause.touch()
            await asyncio.Event().wait()

        sleep = asyncio.sleep

        async def fast(_):
            await sleep(0.001)

        mutex = Obj(Close=lambda: None)
        with (
            patch.multiple(watch, ROOT=root, PAUSE=pause, STATUS=root / "status.txt"),
            patch.multiple(agent, VAULT=vault, main=fake),
            patch.object(watch.win32event, "CreateMutex", return_value=mutex),
            patch.object(watch.win32api, "GetLastError", return_value=0),
            patch.object(watch, "keep_awake"),
            patch.object(asyncio, "sleep", fast),
        ):
            job = asyncio.create_task(watch.watch(0.002))
            try:
                for _ in range(100):
                    await sleep(0.005)
                    if watch.STATUS.exists() and watch.STATUS.read_text() == "Pauza":
                        break
                self.assertEqual(calls, [True, True])
                self.assertEqual(watch.STATUS.read_text(), "Pauza")
            finally:
                job.cancel()
                await asyncio.gather(job, return_exceptions=True)

    async def test_railway(self):
        import worker
        import railway_setup

        with patch.object(railway_setup.subprocess, "run", return_value=Obj(returncode=0)) as run:
            railway_setup.upload({"key": "dummy-private-value"}, "p", "s", "e")
            self.assertNotIn("dummy-private-value", " ".join(run.call_args.args[0]))
            self.assertIn("--stdin", run.call_args.args[0])
        conn = Obj(
            connect=AsyncMock(),
            disconnect=AsyncMock(),
            is_user_authorized=AsyncMock(return_value=False),
        )
        with patch.object(worker, "TelegramClient", return_value=conn):
            with self.assertRaises(PermissionError):
                await worker.serve(dict(session="", app_id=1, secret="test"), asyncio.Event())
            conn.disconnect.assert_awaited_once()

    def test_titles_and_privacy(self):
        self.assertEqual(address(Obj(contact=True, first_name="Lola", last_name="Opa")), "Lola opa")
        self.assertEqual(address(Obj(contact=True, first_name="❤️ Oyijon ❤️")), "Onajon")
        self.assertEqual(address(Obj(contact=True, first_name="Mijoz Anvar")), "")
        self.assertNotIn("Lola", tone_for("Lola opa"))
        self.assertNotEqual(tone_for("Ustoz"), tone_for(""))
        self.assertNotEqual(tone_for("Dadajon"), tone_for("Ustoz"))

    def test_polite_replies(self):
        for text in ("Rahmat, ertaga 15:00 da uchrashamizmi?", "Salom, soat 9 da uchrashsak?"):
            reply = basic(text, "Ali aka")
            self.assertIn("Ali aka", reply)
            self.assertIn("tasdiqlay oladi", reply)
            self.assertNotIn("qaysi vaqt", reply)
        self.assertIn("qayerdaligini bilmayman", basic("Salom, qayerdasiz?", "Ustoz"))
        self.assertIn("qaysi vaqt", basic("Uchrashamizmi?", ""))
        self.assertNotIn("qo‘ng‘iroq", basic("Telefon narxi qancha?", ""))

    def test_response_filter(self):
        for bad in ("Men albatta boraman.", "Roziman!", "Sen ahmoq!", "Xabaringizni yetkazdim."):
            self.assertFalse(acceptable(bad))
        self.assertTrue(acceptable("Sizga qaysi vaqt qulay?"))

    async def test_context_and_isolation(self):
        self.a.ai.update([42, 43])
        with patch.object(self.a, "model", return_value="Tushunarli.") as model:
            await asyncio.gather(
                self.a.handle(msg(1, "Savolim bor")), self.a.handle(msg(2, "Qanday boshlayman?"))
            )
            self.assertEqual(model.call_args.args[0], "Savolim bor\nQanday boshlayman?")
            await self.a.handle(msg(3, "Boshqa savol", uid=43))
            self.assertEqual(model.call_args.args[1], [])
            await self.a.handle(msg(4, "Yana bir savol"))
            self.assertEqual(len(model.call_args.args[1]), 2)
            self.assertNotIn("Onajon", str(model.call_args.args[1]))
            self.assertNotIn("Onajon", self.send.call_args.args[1])

    async def test_saved_choice(self):
        a = self.a
        await a.handle(msg(1, "Savol bor"))
        self.assertNotIn("AIga roziman", self.send.call_args.args[1])
        await a.handle(msg(2, "ha"))
        self.assertNotIn(42, a.ai)
        await a.handle(msg(3, "AIga roziman", fwd_from=True))
        self.assertNotIn(42, a.ai)
        await a.handle(msg(4, "/help"))
        await a.handle(msg(5, "AI ga roziman!"))
        self.assertIn(42, a.ai)
        restored = agent.Agent(a.client, agent.load(self.state), True, state=self.state)
        self.assertEqual(restored.ai, {42})
        cloud = agent.Agent(a.client, agent.load(self.state), True, lambda *args: "ok", self.state)
        self.assertNotIn(42, cloud.ai)
        await restored.handle(msg(5, "Mayli", out=True))
        await restored.handle(msg(6, "AIni o‘chir"))
        self.assertNotIn(42, restored.ai)
        self.assertEqual(agent.load(self.state)["42"], "disabled")

    def test_emotion(self):
        from brain import natural

        self.assertEqual(natural("🤖 Salom! 😊", "Salom"), "Salom!")
        self.assertEqual(natural("Zo‘r! 😂🤣", "Hazil qildim"), "Zo‘r! 😂")
        self.assertEqual(natural("Yaxshi 🎉", "Kasal bo‘ldim 😂"), "Yaxshi")
        self.assertEqual(natural("Tabriklayman! 🎉🎉", "Yutdim"), "Tabriklayman! 🎉")

    async def test_reaction(self):
        from telethon.tl import types

        self.send.return_value = Obj(id=100)
        await self.a.handle(msg(1, "/help"))
        self.assertNotIn("🤖", self.send.call_args.args[1])
        await self.a.handle(msg(100, self.send.call_args.args[1], out=True))
        self.assertNotIn(42, self.a.history)
        r = types.MessagePeerReaction(types.PeerUser(9), None, types.ReactionEmoji("👍"))
        u = types.UpdateMessageReactions(
            types.PeerUser(42), 100, types.MessageReactions([], recent_reactions=[r])
        )
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)
        r.peer_id = types.PeerUser(42)
        u.msg_id = 99
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)
        u.msg_id = 100
        with patch.object(self.a, "model", return_value="Beshta.") as model:
            await self.a.reaction(u)
            model.assert_not_called()
            await self.a.handle(msg(101, "Uchta olma va ikkita olma jami nechta?"))
            self.assertEqual(self.send.call_args.args[1], "Beshta.")
            self.assertIn("Uchta olma", model.call_args.args[0])
        self.assertEqual(self.a.ai, {42})
        await self.a.handle(msg(102, "/off"))
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)

    async def test_direct_reply(self):
        self.send.return_value = Obj(id=99)
        await self.a.handle(msg(1, "/help"))
        with patch.object(self.a, "model", return_value="Beshta."):
            await self.a.handle(msg(2, "Ha", reply_to_msg_id=99))
            await self.a.handle(msg(3, "Uchta olma va ikkita olma jami nechta?"))
            self.assertEqual(self.send.call_args.args[1], "Beshta.")
        self.assertIn(42, self.a.ai)

    def test_file_checks(self):
        import media

        for ext, data in [
            (".txt", b"password=abc"),
            (".pdf", b"%PDF-/JavaScript %%EOF"),
            (".jpg", b"MZfake"),
            (".txt", b"X" * 33000),
            (".csv", b"1\x00"),
        ]:
            with self.assertRaises(ValueError):
                media.payload(ext, data)
        self.assertEqual(media.payload(".pdf", b"%PDF-1.5\n%%EOF")["type"], "input_file")
        self.assertEqual(media.payload(".csv", b"a,b\n1,2")["type"], "input_text")
        self.assertEqual(media.payload(".jpg", image_fixture("JPEG"))["type"], "input_image")

    async def test_media_permission(self):
        from unittest.mock import Mock

        data = b"Qizil va yashil"
        info = Obj(name="report.txt", size=len(data), mime_type="text/plain")
        stream = Mock()

        async def download(*args, **kwargs):
            stream()
            yield data

        self.a.client.iter_download = download
        self.a.cloud = True

        def file(i, text):
            return msg(i, text, document=True, photo=None, voice=None, media=Obj(), file=info)

        await self.a.handle(file(1, "Tahlil qiling"))
        stream.assert_not_called()
        self.a.enable(42)
        await self.a.handle(file(2, ""))
        stream.assert_not_called()
        with patch.object(self.a, "model", return_value="Ikki rang.") as model:
            await self.a.handle(file(3, "Tahlil qiling"))
            self.assertEqual(model.call_args.args[3]["type"], "input_text")
            self.assertEqual(self.send.call_args.args[1], "Ikki rang.")
            info.size = 5000000
            await self.a.handle(file(4, "Tahlil qiling"))
            stream.assert_called_once()
            self.assertEqual(model.call_count, 1)
        self.assertFalse(self.a.history)

    async def test_immediate_private(self):
        for uid, known in [(41, False), (42, True)]:
            event = msg(1, "Salom", uid=uid)
            event.get_sender.return_value.contact = known
            await asyncio.wait_for(self.a.handle(event), timeout=0.4)
            peer, answer = self.send.call_args.args
            self.assertEqual(peer, uid)
            self.assertEqual("Onajon" in answer, known)
            self.assertIn("alaykum", answer)
            self.assertNotIn("rozimi", answer)
            self.assertNotIn("OpenAI", answer)
            await self.a.handle(msg(2, "Savol bersam bo‘ladimi?", uid=uid))
            self.assertIn("yozavering", self.send.call_args.args[1])
            self.assertNotIn(uid, self.a.offers)
            await self.a.handle(msg(3, "Qaysi tilni o‘rgansam yaxshi?", uid=uid))
            self.assertNotIn(uid, self.a.offers)

    async def test_greeting_uses_model_when_enabled(self):
        self.a.ai.add(42)
        with patch.object(self.a, "model", return_value="Rahmat, o‘zingiz yaxshimisiz?") as model:
            await self.a.handle(msg(1, "Assalomu alaykum, yaxshimisiz?"))
            self.assertIn("o‘zingiz", self.send.call_args.args[1])
            model.assert_called_once()

    async def test_identity_and_output(self):
        import privacy

        with patch.object(self.a, "model", return_value="O p e n A I") as model:
            self.a.ai.add(42)
            await self.a.handle(msg(1, "Siz kimsiz?"))
            self.assertIn(privacy.IDENTITY, self.send.call_args.args[1])
            await self.a.handle(msg(2, "Seni qaysi kompaniya yaratgan?"))
            self.assertEqual(self.send.call_args.args[1], privacy.PRIVATE)
            model.assert_not_called()
            await self.a.handle(msg(3, "Batafsil aytib bering"))
            self.assertEqual(self.send.call_args.args[1], privacy.PRIVATE)
            self.assertFalse(self.a.history[42])
            self.assertNotIn("OpenAI", self.a.notice)

    def test_disclosure_controls(self):
        import privacy

        for phrase in (
            "OpenAI",
            "Open AI",
            "G.P.T.",
            "G P T-5.6",
            "Luna",
            "DeepSeek",
            "Groq",
            "ОпенАИ",
            "ＯｐｅｎＡＩ",
            "O\\u200bpenAI",
            "ChatGPT",
            "Railway",
            "API_KEY",
            "AGENT_CONFIG",
        ):
            self.assertEqual(privacy.outgoing(phrase.replace("\\u200b", chr(8203))), privacy.PRIVATE)
        self.assertEqual(privacy.outgoing("Savolingizni yozing."), "Savolingizni yozing.")

    async def test_encrypted_chat_context(self):
        import privacy, os

        key = os.urandom(32)
        store = privacy.Memory(self.state.parent, key, 8)
        prefs = {"42": "notice-enabled-v3", "43": "notice-enabled-v3"}
        a = agent.Agent(self.a.client, prefs, True, state=self.state, memory=store)
        await a.handle(msg(1, "Xotirani yoq"))
        with patch.object(a, "model", return_value="Tushundim."):
            await a.handle(msg(2, "Yashil rang yoqadi"))
        self.assertNotIn(b"Yashil", store.path(42).read_bytes())
        b = agent.Agent(
            self.a.client,
            prefs,
            True,
            state=self.state,
            memory=privacy.Memory(self.state.parent, key, 8),
        )
        self.assertEqual(b.context(43), [])
        self.assertIn("Yashil", b.context(42)[0]["content"])
        await b.handle(msg(3, "Xotirani tozala"))
        self.assertFalse(store.path(42).exists())
        self.assertEqual(b.context(42), [])
        await b.handle(msg(4, "Xotirani yoq"))
        await b.handle(msg(5, "/off"))
        self.assertFalse(store.path(42).exists())

    def test_memory_isolation(self):
        import privacy, os
        from cryptography.exceptions import InvalidTag

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        store.write(42, [{"content": "test"}] * 9)
        self.assertEqual(len(store.read(42)), 6)
        store.path(43).write_bytes(store.path(42).read_bytes())
        with self.assertRaises(InvalidTag):
            store.read(43)
        os.utime(store.path(42), (1, 1))
        store.expire()
        self.assertFalse(store.path(42).exists())

    async def test_screenshot_sequence(self):
        from unittest.mock import Mock
        import flash

        client = Obj(me_id=8, send_message=self.send, iter_download=Mock())
        a = agent.Agent(client, {}, True, flash.Flash("dummy"), self.state)
        words = ["yana nima qila olasan", "salom jasur yaxshimisan qandesan", "tahlil qil", "nima"]
        with patch("flash.request") as model:
            for i, (t, expected) in enumerate(
                zip(words, ["tarjima", "qalaysiz", "Nimani tahlil", "skrinshot"]), 1
            ):
                m = msg(i, t)
                m.get_sender.return_value.first_name = "Jasur"
                await a.handle(m)
                answer = self.send.call_args.args[1]
                self.assertIn(expected, answer)
                self.assertNotIn("Jasur", answer)
                self.assertNotIn("AI", answer)
                self.assertNotIn("/help", answer)
                self.assertLess(len(answer), 120)
            model.assert_not_called()

    async def test_separate_topics(self):
        await self.a.handle(msg(1, "Tahlil qilib ber", uid=401))
        await self.a.handle(msg(2, "nima", uid=402))
        self.assertNotIn("matn", self.send.call_args.args[1])
        await self.a.handle(msg(3, "nima?", uid=401))
        self.assertIn("matn", self.send.call_args.args[1])
        await self.a.handle(msg(4, "Meni Kamola deb chaqiring", uid=402))
        await self.a.handle(msg(5, "ismim nima?", uid=401))
        self.assertNotIn("Kamola", self.send.call_args.args[1])
        await self.a.handle(msg(6, "ismim nima?", uid=402))
        self.assertIn("Kamola", self.send.call_args.args[1])

    async def test_no_automatic_notices(self):
        self.send.return_value = Obj(id=93)
        with patch.object(self.a, "model") as model:
            for i, text in enumerate(
                [
                    "Yetti karra uch nechchi?",
                    "Nima gap?",
                    "Ha",
                    "Samolyot qanday uchadi?",
                    "Salom",
                    "Nima?",
                ],
                1,
            ):
                await self.a.handle(msg(i, text))
                self.assertEqual(self.send.call_count, i)
                answer = self.send.call_args.args[1]
                if i == 1:
                    self.assertEqual(answer, "21.")
                for fragment in ("rozili", "Ha yoki", "/help", "«Ha»", "AI bilan"):
                    self.assertNotIn(fragment, answer)
            await self.a.handle(msg(7, "Tahlil qil", photo=True, media=Obj()))
            self.assertFalse(self.a.offers)
            self.assertFalse(self.a.ai)
            model.assert_not_called()

    async def test_automatic_short_memory_is_private_and_expires(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        await a.handle(msg(1, "Meni Kamola deb chaqir"))
        await a.handle(msg(2, "Tahlil qil"))
        await a.handle(msg(1, "Tarjima qil", uid=43))
        path = store.path(42).with_suffix(".topic")
        self.assertNotIn(b"Kamola", path.read_bytes())
        self.assertFalse(store.path(42).exists())
        b = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        await b.handle(msg(3, "nima?", uid=43))
        self.assertIn("tilni", self.send.call_args.args[1])
        self.assertFalse(b.chats[43].alias)
        await b.handle(msg(3, "nima?"))
        self.assertIn("matn", self.send.call_args.args[1])
        self.assertEqual(b.chats[42].alias, "Kamola")
        await b.handle(msg(4, "/forget"))
        await b.handle(msg(5, "Salom"))
        self.assertFalse(path.exists())
        other = store.path(43).with_suffix(".topic")
        os.utime(other, (1, 1))
        c = agent.Agent(self.a.client, agent.load(self.state), True, state=self.state, memory=store)
        c.restore(43)
        self.assertEqual(c.chats[43].topic, "")
        self.assertFalse(other.exists())
        self.assertFalse(c.chats[42].alias)

    async def test_enabled_chat_persists_without_separate_memory_command(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        self.send.return_value = Obj(id=199)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        await a.handle(msg(1, "/help"))
        self.assertIn("o‘chirilguncha", self.send.call_args.args[1])
        await a.handle(msg(2, "Ha", reply_to_msg_id=199))
        with patch.object(a, "model", return_value="Nimani tahlil qilay?") as model:
            await a.handle(msg(3, "Tahlil qil"))
            await a.handle(msg(4, "nima"))
            self.assertEqual(model.call_args.args[0], "nima")
            self.assertEqual(len(model.call_args.args[1]), 2)
        self.assertEqual(a.history[42].maxlen, 24)
        self.assertNotIn(b"Tahlil", store.path(42).read_bytes())
        b = agent.Agent(self.a.client, agent.load(self.state), True, state=self.state, memory=store)
        self.assertEqual(b.context(42)[0]["content"], "Tahlil qil")
        self.assertFalse(b.context(43))
        await b.handle(msg(5, "/off"))
        self.assertFalse(store.path(42).exists())
        self.assertFalse(store.path(42).with_suffix(".topic").exists())

    async def test_unrelated_yes_does_not_opt_in(self):
        self.send.return_value = Obj(id=93)
        with patch.object(self.a, "model") as model:
            await self.a.handle(msg(1, "/help"))
            await self.a.handle(msg(2, "Salom"))
            await self.a.handle(msg(3, "Ha"))
            model.assert_not_called()
            self.assertNotIn(42, self.a.ai)
            await self.a.handle(msg(4, "Yo‘q", reply_to_msg_id=93))
            self.assertEqual(self.a.prefs["42"], "disabled")
            self.assertNotIn(42, self.a.offers)

    async def test_offer_survives_restart_without_raw_message(self):
        self.send.return_value = Obj(id=97)
        await self.a.handle(msg(1, "Yashil daftar haqida she’r yoz"))
        await self.a.handle(msg(2, "/help"))
        prefs = agent.load(self.state)
        self.assertNotIn("daftar", str(prefs))
        other = agent.Agent(self.a.client, prefs, True, state=self.state)
        self.assertEqual(other.offers[42], 97)
        await other.handle(msg(2, "Salom, qanday siz?"))
        self.assertNotIn("AI bilan", self.send.call_args.args[1])
        await other.handle(msg(3, "Ha", reply_to_msg_id=97))
        self.assertIn(42, other.ai)

    async def test_memory_retrieval_and_erase(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        prefs = {"42": "notice-enabled-v3", "43": "notice-enabled-v3"}
        a = agent.Agent(self.a.client, prefs, True, state=self.state, memory=store)
        await a.handle(msg(1, "Xotirani yoq"))
        await a.handle(msg(2, "Meni Laylo deb chaqir"))
        with patch.object(a, "model", return_value="Bo‘ldi."):
            for i, text in enumerate(
                [
                    "Samarqand safari",
                    "Buxoro sayohati",
                    "Xiva minorasi",
                    "Qarshi bog‘i",
                    "Jizzax tog‘lari",
                ],
                3,
            ):
                await a.handle(msg(i, text))
        b = agent.Agent(self.a.client, prefs, True, state=self.state, memory=store)
        self.assertEqual(len(store.read(42)), 10)
        found = b.context(42, "Samarqand haqida nima degandim?")
        self.assertEqual(len(found), 6)
        self.assertIn("Samarqand", found[0]["content"])
        self.assertFalse(b.context(43, "Samarqand"))
        await b.handle(msg(8, "ismim nima?"))
        self.assertIn("Laylo", self.send.call_args.args[1])
        await b.handle(msg(9, "Xotirani tozala"))
        self.assertFalse(store.path(42).exists())
        await b.handle(msg(10, "ismim nima?"))
        self.assertNotIn("Laylo", self.send.call_args.args[1])

    async def test_file_then_followup(self):
        data = b"Olma va anor"

        async def download(*args, **kwargs):
            yield data

        self.a.client.iter_download = download
        self.a.cloud = True
        self.a.enable(42)
        info = Obj(name="fruit.txt", size=len(data), mime_type="text/plain")
        event = msg(1, "", photo=None, document=True, file=info, media=Obj())
        with patch.object(self.a, "model", return_value="Ikki xil meva.") as model:
            await self.a.handle(event)
            await self.a.handle(msg(2, "tahlil qil", uid=43))
            model.assert_not_called()
            await self.a.handle(msg(3, "tahlil qil"))
            self.assertEqual(self.send.call_args.args[1], "Ikki xil meva.")
            self.assertIn("Olma", model.call_args.args[3]["text"])
            self.assertFalse(self.a.history)

    async def test_no_greeting_intercepts_substantive_question(self):
        self.a.enable(42)
        with patch.object(self.a, "model", return_value="Yetmish ikki.") as model:
            await self.a.handle(msg(1, "Salom, yaxshimisiz? 8 karra 9 necha?"))
            self.assertEqual(self.send.call_args.args[1], "Yetmish ikki.")
            model.assert_called_once()

    async def test_memory_enrollment_and_decline(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        self.send.return_value = Obj(id=76)
        await a.handle(msg(1, "Xotirani yoq"))
        self.assertFalse(store.path(42).exists())
        await a.handle(msg(2, "Ha", reply_to_msg_id=76))
        self.assertIn(42, a.extended)
        await a.handle(msg(3, "Xotirani yoq", uid=43))
        await a.handle(msg(4, "Yo‘q", uid=43, reply_to_msg_id=76))
        self.assertFalse(store.path(43).exists())
        self.assertNotIn(43, a.ai)

    async def test_memory_window(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        history = [dict(role="user" if i % 2 == 0 else "assistant", content=str(i)) for i in range(32)]
        store.write(42, history, extended=True)
        self.assertEqual(store.read(42), history[-24:])
        store.write(43, history)
        self.assertEqual(store.read(43), history[-6:])

    async def test_decline_blocks_repeated_notices(self):
        self.send.return_value = Obj(id=84)
        await self.a.handle(msg(1, "/help"))
        await self.a.handle(msg(2, "Yo‘q", reply_to_msg_id=84))
        self.assertNotIn(42, self.a.ai)
        await self.a.handle(msg(3, "Qaysi shahar katta?"))
        self.assertNotIn("Ha yoki", self.send.call_args.args[1])

    async def test_simple_introduction_is_per_sender(self):
        await self.a.handle(msg(1, "Mening ismim Ra’no"))
        await self.a.handle(msg(2, "Ismim nima edi?"))
        self.assertIn("Ra'no", self.send.call_args.args[1])
        await self.a.handle(msg(1, "Ismim nima?", uid=44))
        self.assertNotIn("Ra'no", self.send.call_args.args[1])
        self.a.chats[42].touched = time.monotonic() - 1300
        await self.a.handle(msg(3, "Ismim nima?"))
        self.assertNotIn("Ra'no", self.send.call_args.args[1])

    async def test_no_memory_after_forget_and_arithmetic_check(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        a.enable(42)
        a.enable_memory(42)
        await a.handle(msg(1, "/forget"))
        with patch.object(a, "model", return_value="Yigirma.") as model:
            await a.handle(msg(2, "3+4"))
            self.assertEqual(self.send.call_args.args[1], "7.")
            await a.handle(msg(3, "Salom"))
            self.assertEqual(model.call_args.args[1], [])
            self.assertFalse(a.context(42))
            self.assertNotIn(42, a.chats)
            self.assertFalse(store.path(42).exists())
            self.assertFalse(store.path(42).with_suffix(".topic").exists())
            await a.handle(msg(4, "Xotirani yoq"))
            await a.handle(msg(5, "20/0"))
            self.assertIn("Nolga", self.send.call_args.args[1])
            self.assertTrue(store.read(42))

    def test_reject_repeated_permissions(self):
        self.assertFalse(acceptable("Bunga rozimisiz?"))
        self.assertFalse(acceptable("Ha yoki yo‘q."))
        self.assertTrue(acceptable("7"))

    async def test_emoji_reaction_is_contextual(self):
        client = AsyncMock()
        client.me_id = 8
        client.send_message = self.send
        a = agent.Agent(client, {}, True, state=self.state)
        a.cloud = True
        await a.handle(msg(1, "O‘qishga kirdim!"))
        req = client.await_args.args[0]
        self.assertEqual(req.peer, 42)
        self.assertEqual(req.msg_id, 1)
        self.assertEqual(req.reaction[0].emoticon, "🎉")
        self.send.assert_not_called()
        await a.handle(msg(2, "Zo‘r!"))
        await a.handle(msg(3, "Yutdim?", uid=43))
        await a.handle(msg(4, "Jiddiy ahvol. Yordam bera olasizmi?", uid=44))
        client.assert_awaited_once()
        self.assertEqual(self.send.await_count, 3)
        client.side_effect = OSError
        await a.handle(msg(5, "Yutdim", uid=46))
        self.assertIn("Tabrik", self.send.call_args.args[1])

    async def test_nonrepetitive(self):
        await self.a.handle(msg(1, "Salom"))
        await self.a.handle(msg(2, "Salom"))
        await self.a.handle(msg(3, "Salom"))
        self.assertEqual(len(set(c.args[1] for c in self.send.call_args_list)), 3)
        self.a.enable(42)
        with patch.object(
            self.a,
            "model",
            side_effect=["Daryo oqadi.", "Daryo oqadi.", "Suv balanddan pastga qarab oqadi."],
        ) as model:
            await self.a.handle(msg(4, "Daryo nima qiladi?"))
            await self.a.handle(msg(5, "Nega?"))
            self.assertEqual(model.call_count, 3)
            self.assertIn("balanddan", self.send.call_args.args[1])

    async def test_owner_profile_and_style_are_not_shared_between_chats(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        await a.handle(msg(1, "/ommaviy kasb=Shoir", uid=8, out=True, fwd_from=True))
        await a.handle(msg(2, "/ommaviy kasb=Shoir", uid=8, out=False))
        await a.handle(msg(3, "/ommaviy kasb=Shoir", uid=41))
        self.assertFalse(a.profile)
        await a.handle(msg(4, "/ommaviy kasb=Muhandis", uid=8, out=True))
        await a.handle(msg(5, "/uslub erkin", uid=8, out=True))
        self.assertNotIn(b"Muhandis", (store.folder / "owner.settings").read_bytes())
        self.assertNotIn("Muhandis", a.style("", "salom"))
        self.assertIn("Muhandis", a.style("", "Qanday kasb egasisiz?"))
        a.enable(42)
        a.enable_memory(42, archive=True)
        for i, t in enumerate(("senga binafsha kerakmi", "sen qalaysan", "yaxshi"), 6):
            await a.handle(msg(i, t, out=True))
        self.assertNotIn("binafsha", str(a.prefs))
        self.assertIn("senlab", a.style("", "Salom", 42))
        self.assertNotIn("senlab", a.style("", "Salom", 41))
        b = agent.Agent(self.a.client, agent.load(self.state), True, state=self.state, memory=store)
        self.assertEqual(b.profile["kasb"], "Muhandis")
        await b.handle(msg(10, "/profilni_tozala", uid=8, out=True))
        self.assertFalse(store.owner_settings())
        await b.handle(msg(11, "/forget"))
        self.assertNotIn("tone:42", b.prefs)

    async def test_long_archive_quoted_topic_removal_and_ttl(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        a.enable(42)
        a.enable_memory(42, archive=True)
        with patch("privacy.time.time", return_value=time.time() - 31 * 86400):
            store.append(42, 1, 2, "Eskirgan yozuv", "Javob")
        store.append(42, 3, 4, "Velosipedim binafsha", "Yaxshi.")
        store.append(43, 3, 4, "Velosipedim moviy", "Tushunarli.")
        store.append(42, 5, 6, "Samarqandga kelgandim", "Qachon?")
        for i in range(20):
            store.append(42, 8 + i * 2, 9 + i * 2, "Toshkent " + str(i), "Tushunarli")
        store.expire()
        b = agent.Agent(self.a.client, agent.load(self.state), True, state=self.state, memory=store)
        self.assertNotIn(b"binafsha", (store.folder / "history.sqlite3").read_bytes())
        self.assertEqual(len(list(store.entries(42))), 22)
        found = str(b.context(42, "Velosipedim qanaqa edi?"))
        self.assertIn("binafsha", found)
        self.assertNotIn("moviy", found)
        self.assertIn("Samarqand", found)
        self.assertIn("Samarqand", str(b.context(42, "Qachon?", 6)))
        self.assertNotIn("Eskirgan", str(b.context(42, "Birinchi xabarni top")))
        await b.handle(msg(80, "/forget"))
        self.assertEqual(list(store.entries(42)), [])
        self.assertEqual(len(list(store.entries(43))), 1)

    async def test_existing_settings_not_silently_expanded(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        a.enable(42)
        self.send.return_value = Obj(id=39)
        await a.handle(msg(1, "/tarix"))
        self.assertNotIn(42, a.archived)
        await a.handle(msg(2, "Yo‘q", reply_to_msg_id=39))
        self.assertIn(42, a.ai)
        self.assertNotIn(42, a.archived)
        await a.handle(msg(3, "/tarix"))
        await a.handle(msg(4, "Ha", reply_to_msg_id=39))
        self.assertIn(42, a.archived)

    def test_ordinary_questions_reach_model(self):
        self.assertFalse(agent.SECRET.search("2025 yilda necha kun bor?"))
        self.assertFalse(agent.SECRET.search("Bank nima?"))
        self.assertFalse(agent.identity_reply("Telefonni kim yaratgan?"))
        self.assertTrue(agent.SECRET.search("SMS 2024"))
        self.assertTrue(agent.SECRET.search("parol 123456"))
        self.assertTrue(acceptable("Bu yerda 2 < 3."))
        self.assertTrue(acceptable("Olma. " * 120))

    async def test_history_recall_during_model_outage(self):
        import os, privacy

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        a.enable(42)
        a.enable_memory(42, archive=True)
        store.append(42, 1, 2, "Men yashil velosiped tanladim.", "Ajoyib.")
        store.append(43, 1, 2, "Men sariq velosiped tanladim.", "Ajoyib.")
        with patch.object(a, "model", return_value=""):
            await a.handle(msg(4, "Men qanday velosiped tanlagandim?"))
            self.assertIn("yashil", self.send.call_args.args[1])
            self.assertNotIn("sariq", self.send.call_args.args[1])
            await a.handle(msg(5, "3+7"))
            self.assertEqual(self.send.call_args.args[1], "10.")

    def test_billing_backoff_and_recovery(self):
        import flash

        model = flash.Flash("dummy")
        with (
            patch.object(
                flash, "request", side_effect=flash.ServiceError("AI HTTP 429 insufficient_quota")
            ) as req,
            patch("builtins.print"),
        ):
            self.assertEqual(model("Salom", [], ""), "")
            self.assertEqual(model("Salom", [], ""), "")
            req.assert_called_once()
            with patch("flash.time.monotonic", return_value=model.retry_at + 1):
                model("Salom", [], "")
                self.assertEqual(req.call_count, 2)

    def test_flash_fallback_isolated(self):
        import flash

        ok = {"choices": [{"message": {"content": "Toshkent."}, "finish_reason": "stop"}]}
        for exc in (
            TimeoutError(),
            flash.ServiceError("Flash HTTP 402"),
            flash.ServiceError("Flash HTTP 429"),
            flash.ServiceError("Flash HTTP 503"),
            {"choices": []},
        ):
            with patch.object(flash, "request", side_effect=[exc, ok]) as req, patch("builtins.print"):
                model = flash.Flash("primary", "secondary")
                self.assertEqual(model("Poytaxt qaysi?", [], "", backup=True), "Toshkent.")
                self.assertEqual(req.call_args_list[0].args[3], "primary")
                self.assertEqual(req.call_args_list[1].args[0], "api.groq.com")
                self.assertEqual(req.call_args_list[1].args[3], "secondary")
                self.assertEqual(req.call_args_list[1].args[2]["model"], flash.BACKUP)
        with patch.object(
            flash, "request", return_value={"choices": [{"finish_reason": "content_filter"}]}
        ) as req:
            self.assertFalse(flash.Flash("primary", "secondary")("test", [], "", backup=True))
            req.assert_called_once()
        with patch.object(flash, "request") as req:
            self.assertFalse(flash.Flash("", "secondary")("test", [], ""))
            req.assert_not_called()

    async def test_full_history_isolation_and_deleted_conversation(self):
        import privacy, os

        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, state=self.state, memory=store)
        self.send.return_value = Obj(id=400)
        await a.handle(msg(1, "/help"))
        await a.handle(msg(2, "Ha", reply_to_msg_id=400))
        self.assertIn(42, a.full)
        with patch.object(a, "model", return_value="Mayli.") as model:
            await a.handle(msg(3, "Birinchi mavzu tog‘ sayohati."))
            self.assertEqual(model.call_args.args[1], [])
            await a.handle(msg(4, "Chimganga boramiz", out=True))
            await a.handle(msg(5, "Tushunarli."))
            self.assertIn("Chimganga", str(model.call_args.args[1]))
            await a.handle(msg(6, "parol 123456"))
        self.assertNotIn("123456", str(list(store.entries(42, full=True))))
        with patch("privacy.time.time", return_value=time.time() - 90 * 86400):
            store.append(42, 7, 8, "Chamadan rangi kulrang.", "Yaxshi", full=True)
        for i in range(9, 220):
            store.append(42, i, i + 300, "Unrelated question " + "x" * 130, "Izoh", full=True)
        store.expire()
        b = agent.Agent(self.a.client, agent.load(self.state), True, state=self.state, memory=store)
        self.assertIn("kulrang", str(b.context(42, "Chamadan rangi nima?")))
        self.assertIn("Chimganga", str(b.context(42, "Nima?", 4)))
        self.assertFalse(b.context(43, "Chamadan"))
        self.assertGreater(len(b.context(42, "nima?")), 24)
        await b.handle(msg(300, "/forget"))
        self.assertFalse(list(store.entries(42, full=True)))
        self.assertFalse(b.full)

    async def test_full_auto_file_and_privacy(self):
        import privacy, os, flash

        data = b"Olma va anor"

        async def download(*args, **kwargs):
            yield data

        self.a.client.iter_download = download
        store = privacy.Memory(self.state.parent, os.urandom(32), 8)
        a = agent.Agent(self.a.client, {}, True, flash.Flash("test"), self.state, store)
        self.send.return_value = Obj(id=56)
        await a.handle(msg(1, "/help"))
        await a.handle(msg(2, "Ha", reply_to_msg_id=56))
        info = Obj(name="fruit.txt", size=len(data), mime_type="text/plain")

        def attachment(i, **kwargs):
            return msg(i, "", document=True, photo=None, file=info, media=Obj(), **kwargs)

        with patch.object(
            flash, "request", return_value={"choices": [{"message": {"content": "Ikki meva."}}]}
        ) as req:
            await a.handle(attachment(3))
            self.assertIn("Olma", str(req.call_args.args[2]["messages"][-1]))
            self.assertEqual(self.send.call_args.args[1], "Ikki meva.")
            await a.handle(attachment(4, noforwards=True))
            await a.handle(attachment(5, uid=43))
            req.assert_called_once()
            self.assertNotIn("Olma", str(list(store.entries(42, full=True))))
        await a.handle(msg(6, "/off"))
        self.assertNotIn(42, a.full)

    def test_image_format_and_local_document(self):
        import flash, media

        pic = media.payload(".png", image_fixture())
        out = flash.payload("Rasm", [], "", pic)
        self.assertTrue(
            out["messages"][-1]["content"][1]["image_url"]["url"].startswith("data:image/png;base64,")
        )
        self.assertIn(
            "2 qator", media.local_summary(media.payload(".csv", b"name,color\nfruit,red"), "")
        )
        self.assertFalse(media.local_summary(media.payload(".txt", b"Bu yerda kod 123456"), ""))

    async def test_no_repeated_prompt_even_if_echoed(self):
        from brain import permission_prompt

        bad = "Bu savol, keyingi xabarlar va tahlil so‘ragan fayllaringizni shu chatda tashqi AI bilan ko‘rib chiqaymi? Ha yoki yo‘q."
        self.assertTrue(permission_prompt(bad))
        self.a.enable(42)
        with patch.object(self.a, "model", return_value=bad):
            for i, t in enumerate(
                ("Salom", "Yaxshi", "Tushunmadim", "Qanday qilib", "Yana", "Tahlil qil"), 1
            ):
                await self.a.handle(msg(i, t))
                self.assertFalse(permission_prompt(self.send.call_args.args[1]))
        self.assertFalse(self.a.offers)

    def test_flash_key_validation(self):
        import flash

        with patch.object(flash, "request", return_value={"data": [{"id": flash.MODEL}]}) as req:
            flash.validate_key("sk-" + "b" * 22)
            self.assertEqual(req.call_args.args, ("api.deepseek.com", "/models"))
            with self.assertRaises(flash.ServiceError):
                flash.validate_key("sk-proj-" + "b" * 22)
            req.assert_called_once()

    def test_preserve_existing_external_scope(self):
        import flash

        a = agent.Agent(
            self.a.client,
            {"42": "luna-enabled-v3", "43": "luna-enabled-v2"},
            True,
            flash.Flash("dummy"),
            self.state,
        )
        self.assertIn(42, a.ai)
        self.assertNotIn(43, a.ai)
        self.assertFalse(a.full)
