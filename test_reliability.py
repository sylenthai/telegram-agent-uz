"""Regression tests use temporary stores and simulated Telegram clients only."""

import asyncio
import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, Mock, patch
from types import SimpleNamespace as Obj

import agent
import flash
import media
import privacy
from test_agent import msg


class Reliability(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.state = self.root / "prefs.bin"
        state_patch = patch.object(agent, "STATE", self.state)
        state_patch.start()
        self.addCleanup(state_patch.stop)
        self.client = Obj(me_id=9, send_message=AsyncMock(return_value=Obj(id=555)))
        self.memory = privacy.Memory(self.root, os.urandom(32), 9)
        self.prefs = {"42": "flash-enabled-v3", "archive:42": True, "full:42": True}
        self.model = Mock(return_value="Mayli, tushundim.")
        self.a = self.restart()

    def restart(self):
        return agent.Agent(self.client, self.prefs.copy(), True, self.model, self.state, self.memory)

    async def test_start_does_not_erase_active_chat(self):
        self.memory.append(42, 2, 3, "Qizil kitob", "Ha.", full=True)
        await self.a.handle(msg(4, "/start"))
        self.assertIn(42, self.a.full)
        self.assertEqual(list(self.memory.entries(42, full=True))[0][2], "Qizil kitob")

    async def test_invalid_sender_cannot_change_settings_or_enter_transcript(self):
        m = msg(1, "Mening ismim Ozod")
        m.get_sender.return_value.bot = True
        await self.a.handle(m)
        self.assertFalse(list(self.memory.entries(42, full=True)))
        m = msg(2, "/off")
        m.get_sender.return_value.id = 99
        await self.a.handle(m)
        self.assertIn(42, self.a.ai)
        self.client.send_message.assert_not_called()

    async def test_ignored_message_does_not_cancel_work(self):
        await asyncio.gather(
            self.a.handle(msg(1, "Salom")), self.a.handle(msg(2, "x", noforwards=True))
        )
        self.client.send_message.assert_awaited_once()

    async def test_duplicate_after_reconnect_and_independent_chats(self):
        await self.a.handle(msg(1, "Salom"))
        b = self.restart()
        await b.handle(msg(1, "Salom"))
        await b.handle(msg(1, "Salom", uid=44))
        self.assertEqual([c.args[0] for c in self.client.send_message.call_args_list], [42, 44])
        self.assertEqual(list(self.memory.entries(42, full=True))[0][3], "Mayli, tushundim.")

    async def test_stale_commands_and_newer_input(self):
        await self.a.handle(msg(5, "/start", date=Obj(timestamp=lambda: 0)))
        await self.a.handle(msg(4, "Savol"))
        self.client.send_message.assert_awaited_once()
        self.assertIn(42, self.a.full)

    async def test_one_bad_archive_row_does_not_hide_others(self):
        self.memory.append(42, 1, 2, "Birinchi gap", "Bo‘ldi.", full=True)
        self.memory.append(42, 3, 4, "Ikkinchi gap", "Ha.", full=True)
        with self.memory._db() as db:
            db.execute("UPDATE transcript SET sealed=? WHERE id=3", (b"damaged",))
        await self.a.handle(msg(5, "Birinchi gapim nima edi?"))
        self.assertIn("Birinchi gap", str(self.model.call_args.args[1]))
        self.assertNotIn("Ikkinchi gap", str(self.model.call_args.args[1]))

    async def test_rapid_messages_use_one_request(self):
        self.a.model = flash.Flash("dummy")
        response = {"choices": [{"message": {"content": "Yaxshi."}, "finish_reason": "stop"}]}
        with patch.object(flash, "request", return_value=response) as request:
            jobs = []
            for i, t in enumerate(("Menga", "bir savol", "bo‘yicha yordam kerak"), 1):
                jobs.append(asyncio.create_task(self.a.handle(msg(i, t))))
                await asyncio.sleep(0.025)
            await asyncio.gather(*jobs)
            request.assert_called_once()
            self.assertEqual(
                request.call_args.args[2]["messages"][-1]["content"],
                "Menga\nbir savol\nbo‘yicha yordam kerak",
            )
            self.client.send_message.assert_awaited_once()

    async def test_follow_up_immediately_after_photo(self):
        data = b"Olma va anor"

        async def read(*args, **kwargs):
            yield data

        self.client.iter_download = read
        self.a.cloud = True
        info = Obj(name="test.txt", size=len(data), mime_type="text/plain")
        event = msg(1, "", document=True, photo=None, file=info, media=Obj())
        await asyncio.gather(
            self.a.handle(event), self.a.handle(msg(2, "Bu yerda nechta meva bor?", reply_to_msg_id=1))
        )
        self.assertEqual(len(self.model.call_args.args), 4)
        self.assertIn("Olma", self.model.call_args.args[3]["text"])
        self.client.send_message.assert_awaited_once()

    async def test_file_expiry_cannot_be_extended_by_questions(self):
        self.a.cloud = True
        self.a.chats[42].advance("file")
        self.a.chats[42].last_file = msg(
            1, "", document=True, media=Obj(), date=Obj(timestamp=lambda: time.time() - 310)
        )
        with patch.object(self.a, "analyze", new=AsyncMock(return_value="Eskirgan.")) as analyze:
            await self.a.handle(msg(2, "Tahlil qil"))
            analyze.assert_not_awaited()

    async def test_cross_account_settings(self):
        foreign = Obj(me_id=11, send_message=AsyncMock())
        a = agent.Agent(foreign, {"owner_id": 9, **self.prefs}, True, self.model, self.state)
        self.assertNotIn(42, a.ai)
        self.assertFalse(a.full)

    async def test_model_absent_falls_back_without_request(self):
        with patch.object(flash, "request") as call:
            self.a.model = flash.Flash()
            await self.a.handle(msg(2, "Yetti karra uch nechchi?"))
            call.assert_not_called()
            self.assertEqual(self.client.send_message.call_args.args[1], "21.")

    async def test_invalid_secret_is_not_relayed_or_recalled(self):
        for i, text in enumerate(["gsk_" + "x" * 38, "ghp_" + "t" * 36, "Bearer " + "s" * 30], 1):
            await self.a.handle(msg(i, text))
        self.model.assert_not_called()
        self.assertFalse(list(self.memory.entries(42, full=True)))

    async def test_incoming_sticker_not_reacted_to_as_question(self):
        await self.a.handle(msg(1, "", media=Obj(), sticker=True))
        self.model.assert_not_called()
        self.client.send_message.assert_awaited_once()

    async def test_outgoing_reply_cancels_model_without_backup(self):
        import threading

        started = threading.Event()
        finish = threading.Event()

        def blocked(*args):
            started.set()
            finish.wait(3)
            raise TimeoutError()

        self.a.model = flash.Flash("primary", "other")
        with patch.object(flash, "request", side_effect=blocked) as req, patch("builtins.print"):
            task = asyncio.create_task(self.a.handle(msg(1, "Qanday yordam berasan?")))
            try:
                self.assertTrue(await asyncio.to_thread(started.wait, 2))
                await self.a.handle(msg(2, "O‘zim yozaman", out=True))
                await task
                self.assertTrue(self.a.inflight)
                self.client.send_message.assert_not_called()
            finally:
                finish.set()
                await self.a.close()
            req.assert_called_once()
            self.assertFalse(self.a.inflight)

    async def test_rate_limit_retry_after_and_backoff(self):
        model = flash.Flash("primary", "other")
        ok = {"choices": [{"message": {"content": "Mayli."}}]}
        with (
            patch.object(
                flash, "request", side_effect=[flash.ServiceError("Flash HTTP 429", 90), ok, ok, ok]
            ) as req,
            patch("builtins.print"),
        ):
            before = time.monotonic()
            self.assertTrue(model("Salom", [], "", backup=True))
            self.assertGreaterEqual(model.retry_at, before + 90)
            self.assertTrue(model("Yangi mavzu", [], "", backup=True))
            self.assertEqual(req.call_args.args[0], "api.groq.com")
            with patch("flash.time.monotonic", return_value=model.retry_at + 2):
                self.assertTrue(model("Yangi mavzu", [], "", backup=True))
                self.assertEqual(req.call_args.args[0], "api.deepseek.com")

    async def test_no_private_image_upload_or_metadata(self):
        from PIL import Image, PngImagePlugin
        import io, base64

        buf = io.BytesIO()
        metadata = PngImagePlugin.PngInfo()
        metadata.add_text("Comment", "TEST PRIVATE COMMENT")
        Image.new("RGB", (30, 20), "white").save(buf, "PNG", pnginfo=metadata)
        raw = buf.getvalue()
        clean = media.payload(".png", raw)
        self.assertNotIn(b"TEST PRIVATE COMMENT", base64.b64decode(clean["image_url"].split(",")[1]))
        with self.assertRaises(ValueError):
            media.payload(".png", raw[:23])
        with self.assertRaises(ValueError):
            media.payload(".jpg", raw)

        async def download(*args, **kwargs):
            yield raw

        self.client.iter_download = download
        self.a.cloud = True
        info = Obj(name="image.png", size=len(raw), mime_type="image/png")
        m = msg(10, "", photo=True, document=None, file=info, media=Obj())
        with patch("media._run_reader", return_value="SMS kod 123456"):
            await self.a.handle(m)
        self.model.assert_not_called()
        self.assertIn("maxfiy", self.client.send_message.call_args.args[1])
        self.assertFalse(list(self.memory.entries(42, full=True)))

    async def test_payment_key_in_file_stops_before_network(self):
        data = b"Bearer " + b"x" * 22
        with self.assertRaises(PermissionError):
            media.prepare(".txt", data)

    async def test_production_settings_migration_and_account_binding(self):
        import worker

        original = {"42": "flash-enabled-v3", "full:42": True, "archive:42": True}
        with patch.object(agent.sys, "platform", "linux"):
            agent.save(self.state, original)
            prefs = worker.load_preferences(self.memory, 9)
            self.assertEqual(prefs["42"], original["42"])
            self.assertEqual(agent.load(self.state), {"owner_id": 9, "encrypted": True})
            self.assertNotIn(
                b"flash-enabled", (self.memory.folder / "preferences.bin.aead").read_bytes()
            )
            self.assertEqual(worker.load_preferences(self.memory, 9), prefs)
            b = agent.Agent(self.client, prefs, True, self.model, self.state, self.memory)
            await b.handle(msg(3, "/off"))
            self.assertEqual(worker.load_preferences(self.memory, 9)["42"], "disabled")
            second = privacy.Memory(self.root, os.urandom(32), 10)
            self.assertNotIn("42", worker.load_preferences(second, 10))
            with self.assertRaises(RuntimeError):
                worker.load_preferences(None, 9)
            self.assertEqual(worker.load_preferences(self.memory, 9)["42"], "disabled")

    async def test_prune_does_not_lose_archive(self):
        await self.a.handle(msg(1, "Malina rangli daftar."))
        self.a.last_cleanup -= 1900
        self.a.activity[42] -= 1900
        self.a.prune_idle()
        self.assertNotIn(42, self.a.chats)
        self.assertNotIn(42, self.a.history)
        self.assertTrue(self.a.full)
        self.assertIn("Malina", str(self.a.context(42, "Daftar rangini ayt")))

    async def test_wont_answer_twice_if_receipt_survives_worker_restart(self):
        self.memory.delivered(42, 105)
        new = self.restart()
        await new.handle(msg(104, "salom"))
        await new.handle(msg(105, "salom"))
        self.client.send_message.assert_not_called()
        await new.handle(msg(106, "Xabar"))
        self.client.send_message.assert_awaited_once()
        with patch("privacy.time.time", return_value=time.time() + 200):
            self.assertFalse(self.memory.recent_deliveries())

    async def test_only_safe_calculation_skips_model(self):
        await self.a.handle(msg(1, "8 × 9"))
        self.model.assert_not_called()
        self.assertEqual(self.client.send_message.call_args.args[1], "72.")
        await self.a.handle(msg(2, "Nega 8 × 9 shunday?"))
        self.model.assert_called_once()
        self.assertIn("72.", str(self.model.call_args.args[1]))

    def test_linux_reader_sandbox(self):
        import sys

        if sys.platform != "linux":
            # On Windows this path is unavailable and must return no OCR data.
            self.assertEqual(media._run_reader(["tesseract", "stdin", "stdout"], b""), "")
            return
        languages = media._run_reader(["tesseract", "--list-langs"], b"")
        for lang in ("eng", "rus", "uzb"):
            self.assertIn(lang, languages)
        self.assertEqual(media._run_reader(["cat"], b"reader-ok"), "reader-ok")

    async def test_wrong_account_cannot_restore_other_store(self):
        different = Obj(me_id=221, send_message=AsyncMock())
        with self.assertRaises(ValueError):
            agent.Agent(different, self.prefs, True, self.model, self.state, self.memory)

    async def test_real_contact_content_not_used_in_logs(self):
        from contextlib import redirect_stdout
        from io import StringIO

        buf = StringIO()
        self.a.model = flash.Flash("dummy")
        with (
            patch.object(flash, "request", side_effect=OSError("PRIVATE-DETAIL")),
            redirect_stdout(buf),
        ):
            await self.a.handle(msg(1, "Mening ismim haqida yozib bering"))
        self.assertNotIn("PRIVATE-DETAIL", buf.getvalue())
        self.assertNotIn("Mening ismim", buf.getvalue())
        self.client.send_message.assert_awaited_once()

    async def test_saved_messages_skip_private_notes_and_forwards(self):
        for i, txt in enumerate(
            [
                "Qayd: Mening kundaligim",
                "Agent, parol 123456",
                "Eslatma: Ish uchun qayd",
                "Note: Agentlik kelishuvi",
            ],
            1,
        ):
            await self.a.handle(msg(i, txt, uid=9, out=True))
        await self.a.handle(msg(5, "Agent, sir", uid=9, out=True, fwd_from=True))
        self.model.assert_not_called()
        self.client.send_message.assert_not_called()
        self.model.return_value = "Birinchi mavzu bog‘dorchilik edi."
        await self.a.handle(msg(6, "Agent, bog‘dorchilik mavzusini eslab qol", uid=9, out=True))
        self.model.assert_called_once()
        self.assertEqual(self.client.send_message.call_args.args[0], 9)
        await self.a.handle(msg(555, "Agent, matn", uid=9, out=True))
        self.model.assert_called_once()
        self.model.return_value = "Pomidor ekishdan boshlang."
        await self.a.handle(msg(7, "Qanday boshlayman?", uid=9, out=True, reply_to_msg_id=555))
        self.assertIn("bog‘dorchilik", str(self.model.call_args.args[1]))
        self.assertNotIn("kundaligim", str(self.model.call_args.args[1]))
        await self.a.handle(msg(8, "Nima haqida yozgandim?", uid=42))
        self.assertNotIn("bog‘dorchilik", str(self.model.call_args.args[1]))
        await self.a.handle(msg(9, "Agent, xotirani tozala", uid=9, out=True))
        self.assertFalse(list(self.memory.entries(9, full=True)))
        self.assertTrue(list(self.memory.entries(42, full=True)))

    async def test_long_burst_preserves_first_instruction(self):
        parts = ["Birinchi savol", "Malina", "olma", "anor", "uzum", "qovun", "oxirgi savol"]
        await asyncio.gather(*(self.a.handle(msg(i, t)) for i, t in enumerate(parts, 1)))
        self.assertEqual(self.model.call_args.args[0].splitlines(), parts)
        self.assertFalse(self.model.call_args.args[1])
        self.client.send_message.assert_awaited_once()
        self.assertEqual(len(list(self.memory.entries(42, full=True))), len(parts))

    async def test_multi_question_expanded_without_changing_facts(self):
        topic = "Birinchi savol qanday ishlaydi? Ikkinchi savol nega muhim?"
        expected = "Birinchi savol usulga tegishli. Ikkinchisi uning maqsadini so‘raydi. Masalan, rejani tuzish usuli bilan uni tuzish sababi ikki alohida masala."
        self.model.side_effect = ["Tushundim.", expected]
        await self.a.handle(msg(20, topic))
        self.assertEqual(self.client.send_message.call_args.args[1], expected)
        self.assertEqual(self.model.call_count, 2)
        self.assertEqual(self.model.call_args.args[0], topic)
        self.assertIn("hamma", self.model.call_args.args[2])

    async def test_short_user_preference_and_correction(self):
        self.model.return_value = "Yashil."
        await self.a.handle(msg(1, "Faqat rangini ayt. Qisqacha tushuntir."))
        self.model.assert_called_once()
        choice = flash.payload("Meni tushunmading, qayta tushuntir", [], "", None)
        self.assertIn("tuzatishga", choice["messages"][0]["content"])
        self.assertGreater(choice["max_tokens"], 1100)
        self.assertNotIn("bir yoki ikki qisqa", choice["messages"][0]["content"])

    async def test_owner_reply_recalled_for_next_incoming_question(self):
        await self.a.handle(msg(1, "Avval juma kuni deb aytgandim", out=True))
        await self.a.handle(msg(2, "Yo‘q, yakshanbaga o‘zgardi", out=True))
        await self.a.handle(msg(3, "Qaysi kunga o‘zgargandi?"))
        ctx = self.model.call_args.args[1]
        self.assertIn("yakshanbaga", ctx[-1]["content"])
        self.assertEqual(ctx[-1]["role"], "assistant")
        self.assertIn("Egasi yozgan", ctx[-1]["content"])

    async def test_does_not_convert_followup_to_translation_input(self):
        self.a.chats[42].advance("translate")
        await self.a.handle(msg(1, "Endi yomg‘ir qanday paydo bo‘lishini ayting"))
        self.assertTrue(self.model.call_args.args[0].startswith("Endi yomg‘ir"))

    def test_complete_sentences_preserved_for_long_model_output(self):
        raw = ("Sodda izoh va mazmunli misol. " * 160) + "oxiri chala"
        with patch.object(
            flash,
            "request",
            return_value={"choices": [{"finish_reason": "length", "message": {"content": raw}}]},
        ):
            result = flash.Flash("dummy")("Batafsil yoz", [], "")
        self.assertTrue(result.endswith("."))
        self.assertGreater(len(result), 3500)
        self.assertLess(len(result), 4000)

    async def test_sender_lookup_cannot_drop_earlier_part(self):
        first = msg(10, "Matnni nemis tiliga tarjima qiling")
        sender = first.get_sender.return_value

        async def slow_lookup():
            await asyncio.sleep(0.04)
            return sender

        first.get_sender.side_effect = slow_lookup
        await asyncio.gather(self.a.handle(first), self.a.handle(msg(11, "Bu mening kitobim.")))
        self.assertEqual(
            self.model.call_args.args[0].splitlines(), [first.raw_text, "Bu mening kitobim."]
        )
        self.client.send_message.assert_awaited_once()

    async def test_saved_question_during_send_is_not_dropped(self):
        self.a.sending[9] = "Kitob qizil edi."
        await self.a.handle(msg(1, "Agent, endi boshqa savolim bor.", uid=9, out=True))
        self.model.assert_called_once()
        self.client.send_message.assert_awaited_once()

    async def test_direct_question_with_no_text(self):
        await self.a.handle(msg(1, None, uid=9, out=True, media=Obj()))
        self.model.assert_not_called()
        self.client.send_message.assert_not_called()

    def test_repeated_punctuation_is_not_a_second_question(self):
        self.assertFalse(agent.incomplete_answer("Yaxshimisiz? 8 karra 9 qancha???", "72."))
        self.assertTrue(
            agent.incomplete_answer(
                "Nega yomg‘ir yog‘adi? Bulutlar qanday paydo bo‘ladi?", "Yog‘in bo‘ladi."
            )
        )
        self.assertTrue(agent.incomplete_answer("Koproq misol keltiring", "Mayli."))

    def test_plain_telegram_text_preserves_math_and_list_structure(self):
        answer = "**1. Takrorlash (2 daqiqa).**\n\n*borrow* — qarz olmoq. 2**3 + 4*5."
        expected = "1. Takrorlash (2 daqiqa).\n\nborrow — qarz olmoq. 2**3 + 4*5."
        self.assertEqual(agent.natural(answer, "Reja tuz"), expected)
        self.assertEqual(agent.natural(answer, "Markdown yoz"), answer)

    async def test_automatic_private_replies_for_new_and_saved_contacts(self):
        for known, uid, language, minutes in [(False, 51, "Ingliz", 20), (True, 52, "Nemis", 40)]:
            for i, text in enumerate(
                [f"Men {language.lower()} tilini o‘rganyapman.", f"Kuniga {minutes} daqiqa ajrataman."],
                1,
            ):
                event = msg(i, text, uid=uid)
                event.get_sender.return_value.contact = known
                await self.a.handle(event)
                peer, reply = self.client.send_message.call_args.args
                self.assertEqual(peer, uid)
                self.assertNotIn("/help", reply)
                self.assertFalse(agent.permission_prompt(reply))
            self.assertIn(language, reply)
            self.assertIn(f"{minutes} daqiqa", reply)
            self.assertIn("suhbat", reply)
            self.assertEqual(list(self.memory.entries(uid, full=True)), [])
            self.assertNotIn(uid, self.a.ai)
            choices = self.memory.path(uid).with_suffix(".choices")
            self.assertNotIn(language.encode(), choices.read_bytes())
            self.assertFalse(self.memory.path(uid).exists())
        b = self.restart()
        await b.handle(msg(3, "Qaysi tilni o‘rganyapman?", uid=51))
        answer = self.client.send_message.call_args.args[1]
        self.assertIn("Ingliz", answer)
        self.assertIn("20 daqiqa", answer)
        self.assertNotIn("Nemis", answer)
        await b.handle(msg(4, "Endi 10 daqiqa bo‘lsin", uid=51))
        answer = self.client.send_message.call_args.args[1]
        self.assertIn("10 daqiqa", answer)
        self.assertNotIn("20 daqiqa", answer)
        self.model.assert_not_called()

    async def test_automatic_preferences_expire_and_respect_forget(self):
        for uid in [53, 54]:
            await self.a.handle(msg(1, "Sevimli rangim yashil", uid=uid))
            await self.a.handle(msg(2, "Sevimli rangim ko‘k", uid=uid))
        await self.a.handle(msg(3, "Mening sevimli rangim qaysi?", uid=53))
        self.assertIn("ko‘k", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(4, "Xotirani tozala", uid=53))
        self.assertFalse(self.memory.path(53).with_suffix(".choices").exists())
        await self.a.handle(msg(5, "Sevimli rangim qizil", uid=53))
        await self.a.handle(msg(6, "Mening sevimli rangim qaysi?", uid=53))
        self.assertNotIn("qizil", self.client.send_message.call_args.args[1])
        self.assertFalse(self.memory.path(53).with_suffix(".choices").exists())
        with patch("dialogue.time.time", return_value=time.time() + 8 * 86400):
            self.assertEqual(self.a.chats[54].active_preferences(), {})
            self.memory.expire()
            self.assertFalse(self.memory.path(54).with_suffix(".choices").exists())
        self.model.assert_not_called()

    async def test_automatic_meeting_recall_is_only_a_proposal(self):
        await self.a.handle(msg(1, "Ertaga soat 15:30 da uchrashamizmi?", uid=55))
        await self.a.handle(msg(2, "Yo‘q, ertaga soat 16:00 da.", uid=55))
        b = self.restart()
        for uid in [55, 56]:
            await b.handle(msg(3, "Soat nechada degandim?", uid=uid))
            answer = self.client.send_message.call_args.args[1]
            if uid == 55:
                self.assertIn("16:00", answer)
                self.assertIn("tasdiqlay olmayman", answer)
            else:
                self.assertNotIn("16:00", answer)
            self.assertNotIn("15:30", answer)
        self.model.assert_not_called()

    async def test_no_flow_from_default_memory_to_model(self):
        await self.a.handle(msg(1, "Sevimli rangim binafsha.", uid=57))
        await self.a.handle(msg(2, "/avto", uid=57))
        await self.a.handle(msg(3, "Ha", uid=57, reply_to_msg_id=555))
        self.assertIn(57, self.a.full)
        await self.a.handle(msg(4, "Kitob tavsiya qiling", uid=57))
        self.model.assert_called_once()
        self.assertNotIn("binafsha", str(self.model.call_args))
        self.assertNotIn("binafsha", str(list(self.memory.entries(57, full=True))))

    async def test_public_profile_only_answers_relevant_fields_and_multiple_questions(self):
        self.a.profile = {
            "kasb": "Dasturchi",
            "ish vaqti": "09:00 dan 18:00 gacha",
            "shahar": "Samarqand",
            "style": "erkin",
        }
        await self.a.handle(msg(1, "Salom, nima ish qilasiz? Ish vaqtingiz qanday?", uid=58))
        answer = self.client.send_message.call_args.args[1]
        self.assertIn("Dasturchi", answer)
        self.assertIn("18:00", answer)
        self.assertNotIn("Samarqand", answer)
        self.assertNotIn("erkin", answer)
        await self.a.handle(msg(2, "Salom! Yaxshimisiz? 2+3? 8 karra 7?", uid=58))
        answer = self.client.send_message.call_args.args[1]
        self.assertIn("5.", answer)
        self.assertIn("56.", answer)
        self.model.assert_not_called()

    async def test_no_unsolicited_notice_or_storage_after_disable(self):
        for i, text in enumerate(
            ["/off", "Men nemis tilini o‘rganyapman.", "Kuniga 20 daqiqa", "Qaysi tilni o‘rganyapman?"],
            1,
        ):
            await self.a.handle(msg(i, text, uid=59))
        self.assertNotIn("Nemis", self.client.send_message.call_args.args[1])
        self.assertNotIn(59, self.a.chats)
        self.assertFalse(self.memory.path(59).with_suffix(".choices").exists())
        self.assertFalse(self.memory.path(59).with_suffix(".topic").exists())
        self.assertNotIn(59, self.a.offers)
        self.model.assert_not_called()

    async def test_meeting_correction_then_cancel(self):
        await self.a.handle(msg(1, "Juma soat 14:00 da uchrashamizmi? Yo‘q, soat 16:30 da.", uid=61))
        self.assertIn("juma soat 16:30", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(2, "Uchrashuv bekor bo‘ldi", uid=61))
        await self.a.handle(msg(3, "Soat nechada degandim?", uid=61))
        self.assertNotIn("16:30", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(4, "Soat 10:87 da uchrashamizmi?", uid=61))
        self.assertFalse(self.a.chats[61].proposal)
        self.model.assert_not_called()

    async def test_default_memory_summary_is_private_and_limited(self):
        for i, text in enumerate(
            [
                "Meni Aziza deb chaqir",
                "Men nemis tilini o‘rganyapman, kuniga 25 daqiqa ajrataman.",
                "Menga yashil rang yoqadi.",
                "Men haqimda nima bilasiz?",
            ],
            1,
        ):
            await self.a.handle(msg(i, text, uid=62))
        summary = self.client.send_message.call_args.args[1]
        for word in ["Aziza", "Nemis", "25 daqiqa", "yashil"]:
            self.assertIn(word, summary)
        await self.a.handle(msg(5, "Men haqimda nima bilasiz?", uid=63))
        self.assertNotIn("Aziza", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(6, "Men rus tilini o‘rganyapman.", uid=62))
        self.assertNotIn("25 daqiqa", self.client.send_message.call_args.args[1])
        self.model.assert_not_called()

    def test_railway_uses_only_gemini_and_redacts_internal_answers(self):
        import worker

        model = worker.provider({"gemini_key": "dummy", "flash_key": "old", "backup_key": "older"})
        data = {
            "candidates": [
                {
                    "finishReason": "STOP",
                    "content": {
                        "parts": [{"text": "internal", "thought": True}, {"text": "Javob tayyor."}]
                    },
                }
            ]
        }
        with patch.object(flash, "request", return_value=data) as call:
            self.assertEqual(model("Savol", [], "", backup=True), "Javob tayyor.")
            self.assertEqual(call.call_args.args[0], "generativelanguage.googleapis.com")
            self.assertEqual(
                call.call_args.args[1], "/v1beta/models/gemini-3.5-flash-lite:generateContent"
            )
            self.assertNotIn("dummy", str(call.call_args.args[2]))
            self.assertEqual(call.call_args.args[3], "dummy")
            self.assertFalse(model("AIza" + "p" * 35, [], ""))
            self.assertFalse(model("AQ." + "y" * 42, [], ""))
            call.assert_called_once()
            data["candidates"][0]["content"]["parts"][1]["text"] = "Google Gemini"
            self.assertFalse(model("Savol", [], ""))
        with (
            patch.object(flash, "request", side_effect=flash.ServiceError("HTTP 429", 20)) as call,
            patch("builtins.print"),
        ):
            self.assertFalse(model("Savol", [], "", backup=True))
            self.assertFalse(model("Savol", [], "", backup=True))
            call.assert_called_once()

    def test_gemini_header_and_private_data(self):
        with patch("flash.http.client.HTTPSConnection") as connection:
            conn = connection.return_value
            response = conn.getresponse.return_value
            response.status = 200
            response.read.return_value = b"{}"
            flash.request(flash.GEMINI_HOST, flash.GEMINI_PATH, {}, "dummy")
            method, path, body, headers = conn.request.call_args.args
            self.assertEqual(method, "POST")
            self.assertEqual(headers["x-goog-api-key"], "dummy")
            self.assertNotIn("Authorization", headers)
            self.assertNotIn("dummy", path + body)
            conn.close.assert_called_once()
        self.assertFalse(
            flash.gemini_payload(
                "Rasm", [], "", {"type": "input_image", "image_url": "https://invalid"}
            )
        )
        data = flash.gemini_payload(
            "Savol",
            [
                {"role": "assistant", "content": "[Egasi yozgan] Juma kuni"},
                {"role": "user", "content": "parol 123456"},
            ],
            "",
            media.payload(".txt", b"Olma va anor"),
        )
        self.assertIn("Juma", str(data["contents"]))
        self.assertIn("Olma", str(data["contents"]))
        self.assertNotIn("123456", str(data))
        self.assertEqual(data["contents"][0]["role"], "user")

    async def test_saved_messages_natural_conversation_no_self_loop_after_restart(self):
        await self.a.handle(msg(1, "Men uzumni yaxshi ko‘raman", uid=9, out=True))
        self.model.assert_called_once()
        self.assertEqual(self.model.call_args.args[0], "Men uzumni yaxshi ko‘raman")
        self.assertFalse(self.model.call_args.args[1])
        b = self.restart()
        await b.handle(msg(555, "Mayli, tushundim.", uid=9, out=True))
        self.model.assert_called_once()
        self.model.return_value = "Uzumni yaxshi ko‘rishingizni aytgandingiz."
        await b.handle(msg(556, "Qaysi mevani aytgandim?", uid=9, out=True))
        self.assertEqual(self.model.call_count, 2)
        self.assertIn("uzumni", str(self.model.call_args.args[1]))
        self.assertEqual(self.client.send_message.call_args.args[0], 9)
        await b.handle(msg(557, "xotirani tozala", uid=9, out=True))
        self.assertFalse(list(self.memory.entries(9, full=True)))

    async def test_saved_messages_media_without_caption_and_followup(self):
        raw = b"Yashil va oq"

        async def download(*args, **kw):
            yield raw

        self.client.iter_download = download
        self.a.cloud = True
        await self.a.handle(
            msg(
                1,
                None,
                uid=9,
                out=True,
                media=Obj(),
                file=Obj(name="colors.txt", size=len(raw), mime_type="text/plain"),
                document=True,
                photo=None,
            )
        )
        self.assertIn("Yashil", self.model.call_args.args[3]["text"])
        await self.a.handle(msg(2, "Qanday ranglar?", uid=9, out=True, reply_to_msg_id=1))
        self.assertEqual(self.model.call_count, 2)
        self.assertIn("Yashil", self.model.call_args.args[3]["text"])
        self.assertNotIn("Yashil", str(list(self.memory.entries(9, full=True))))
        await self.a.handle(msg(3, "Javob", uid=9, out=True, fwd_from=True))
        self.assertEqual(self.model.call_count, 2)

    async def test_no_message_reaction_or_read_to_groups_or_channels(self):
        from telethon.tl import types

        for i, kw in enumerate(
            [
                dict(uid=-10, is_private=False),
                dict(uid=-11, is_private=True),
                dict(is_channel=True),
                dict(is_group=True),
            ],
            1,
        ):
            await self.a.handle(msg(i, "Salom", **kw))
        for peer in [
            types.InputPeerChannel(12, 1),
            types.InputPeerChat(12),
            -12,
            types.InputPeerUser(888, 1),
        ]:
            with self.assertRaises(ValueError):
                await self.a.send(42, peer, "Send nothing")
            self.assertFalse(await self.a.react_to(peer, 1, "👍", 42))
        self.model.assert_not_called()
        self.client.send_message.assert_not_called()
        self.assertTrue(self.a.private_target(9, types.InputPeerSelf()))
        self.assertTrue(self.a.private_target(42, types.InputPeerUser(42, 17)))

    async def test_owner_only_readonly_dialog_preview(self):
        async def dialogs(**kwargs):
            for index, title, group, protected in [
                (1, "Sinfdoshlar", True, False),
                (2, "Yangiliklar", False, False),
                (3, "Yopiq", False, True),
            ]:
                yield Obj(
                    id=-index,
                    name=title,
                    is_group=group,
                    is_channel=True,
                    entity=Obj(noforwards=protected),
                    message=Obj(raw_text=title + " matni"),
                    unread_count=2,
                )

        self.client.iter_dialogs = Mock(side_effect=dialogs)
        await self.a.handle(msg(1, "Kanallarim", uid=67))
        self.client.iter_dialogs.assert_not_called()
        await self.a.handle(msg(2, "Kanallarim", uid=9, out=True))
        result = self.client.send_message.call_args.args[1]
        self.assertIn("Yangiliklar", result)
        self.assertNotIn("Sinfdoshlar", result)
        await self.a.handle(msg(3, "Kanal 1", uid=9, out=True))
        self.assertIn("Yangiliklar matni", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(4, "Kanal 2", uid=9, out=True))
        self.assertNotIn("Yopiq matni", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(5, "Guruhlarimni ko‘rsat", uid=9, out=True))
        self.assertIn("Sinfdoshlar", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(6, "Guruh 1", uid=9, out=True))
        self.assertIn("Sinfdoshlar matni", self.client.send_message.call_args.args[1])
        self.assertTrue(all(c.args[0] == 9 for c in self.client.send_message.call_args_list[1:]))
        self.assertFalse(list(self.memory.entries(9, full=True)))
        self.model.assert_not_called()

    async def test_plain_language_permission_stays_with_sender(self):
        phrase = "Shu chatdagi yangi yozishmalarni o‘chirilguncha saqlashga va xabar, rasm, fayllarni tashqi AI tahlil qilishiga roziman."
        await self.a.handle(msg(1, phrase, uid=60, fwd_from=True))
        await self.a.handle(msg(2, phrase, uid=60, reply_to_msg_id=500))
        self.assertNotIn(60, self.a.full)
        await self.a.handle(msg(3, phrase, uid=61))
        self.assertIn(61, self.a.full)
        await self.a.handle(msg(4, "Birinchi savol", uid=61))
        self.model.assert_called_once()
        self.assertNotIn(60, self.a.ai)
        await self.a.handle(msg(5, "Avtojavobni to‘xtat", uid=61))
        self.assertNotIn(61, self.a.ai)
        self.assertFalse(list(self.memory.entries(61, full=True)))

    async def test_casual_uzbek_with_typing_errors(self):
        phrases = [
            ("SALOM", "alaykum"),
            ("QANDESAN DOST", "qalaysiz"),
            ("SALOM DOSTIM", "do‘stim"),
            ("SALOM AGENT QANDAYSAN", "qalaysiz"),
            ("YAXSHI RAHMAYT", "xursandman"),
            ("IFLOS EKANSAN", "uzr"),
            ("HECH QANDAY", "Mayli"),
        ]
        for index, (message, expected) in enumerate(phrases, 1):
            await self.a.handle(msg(index, message, uid=66))
            answer = self.client.send_message.call_args.args[1]
            self.assertIn(expected, answer)
            self.assertFalse(agent.generic_reply(answer))
        self.model.assert_not_called()

    async def test_unapproved_chat_analysis_stays_local(self):
        async def recent(peer, limit, offset_id):
            self.assertEqual((peer, limit, offset_id), (66, 10, 50))
            for i, body in enumerate(
                ["SALOM", "QANDESAN DOST", "YAXSHI RAHMAYT", "SALOM DOSTIM", "Nega?"]
            ):
                yield msg(49 - i * 2, "Tushundim. Qanday yordam kerak?", uid=66, out=True)
                yield msg(48 - i * 2, body, uid=66)

        self.client.iter_messages = recent
        await self.a.handle(msg(50, "AGENT OXIRGI 10 TA HABARNI TAHLIL QIL", uid=66))
        reply = self.client.send_message.call_args.args[1]
        self.assertIn("10 ta", reply)
        self.assertIn("4 marta takrorlangan", reply)
        self.assertIn("salomlash", reply)
        self.model.assert_not_called()
        self.assertFalse(list(self.memory.entries(66, full=True)))

    async def test_local_review_cannot_cross_chats_or_erasure(self):
        async def recent(*args, **kw):
            yield msg(10, "Nega?", uid=99)
            yield msg(9, "Salom", uid=66, fwd_from=True)
            yield msg(8, "Salom", uid=66, noforwards=True)
            yield msg(7, "Salom", uid=66)
            yield msg(6, "/forget", uid=66)
            yield msg(5, "Nega?", uid=66)

        self.client.iter_messages = Mock(side_effect=recent)
        await self.a.handle(msg(11, "Oxirgi 10 ta xabarni tahlil qilib ber", uid=66))
        self.assertIn("1 ta mos", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(12, "Xotirani tozala", uid=66))
        await self.a.handle(msg(13, "Oxirgi 10 ta xabarni tahlil qil", uid=66))
        self.client.iter_messages.assert_called_once()
        self.model.assert_not_called()

    async def test_counted_review_uses_exact_last_messages_both_chats(self):
        for uid in [42, 9]:
            for i in range(1, 10):
                self.memory.append(uid, i * 2, i * 2 + 1, f"Xabar {i}", f"Javob {i}", full=True)
            await self.a.handle(msg(21, "AGENT OXIRGI 10 TA HABARNI TAHLIL QIL", uid=uid, out=uid == 9))
            history = self.model.call_args.args[1]
            self.assertEqual(len(history), 10)
            self.assertEqual(history[0]["content"], "Xabar 5")
            self.assertEqual(history[-1]["content"], "Javob 9")
            self.assertIn("10 ta oldingi", self.model.call_args.args[2])

    async def test_entire_long_answer_delivered_and_recalled(self):
        answer = (
            "Birinchi mavzu. Juda muhim izoh va aniq misol. " * 80 + "\n\n"
        ) * 3 + "Oxirgi xulosa."
        response = {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": answer}]}}]}
        self.a.model = flash.Gemini("dummy")
        ids = iter(range(12, 30))
        self.client.send_message.side_effect = lambda *args, **kwargs: Obj(id=next(ids))
        with (
            patch.object(flash, "request", return_value=response) as req,
            patch("agent.asyncio.sleep", new=AsyncMock()),
        ):
            await self.a.handle(msg(10, "Menga batafsil insho yoz", uid=9, out=True))
        parts = [c.args[1] for c in self.client.send_message.call_args_list]
        self.assertGreater(len(parts), 2)
        self.assertEqual("".join(parts), answer)
        self.assertTrue(all(len(p.encode("utf-16-le")) <= 8000 for p in parts))
        self.assertEqual(len(list(self.memory.entries(9, full=True))), 1)
        self.assertEqual(next(self.memory.entries(9, full=True))[-1], answer)
        self.assertTrue(all(self.memory.is_owner_reply(i) for i in range(12, 12 + len(parts))))
        self.assertEqual(req.call_args.args[2]["generationConfig"]["maxOutputTokens"], 65536)
        req.assert_called_once()

    def test_split_unicode_and_read_large_turn(self):
        text = ("🌍" * 2800) + " a\n\n" + ("s" * 8300)
        pieces = list(agent.telegram_parts(text))
        self.assertEqual("".join(pieces), text)
        self.assertTrue(all(len(p.encode("utf-16-le")) <= 8000 for p in pieces))
        history = agent.select_history(
            [(1, 2, "Yordam kerak", "Boshi" + "x" * 90000 + "Oxiri")], "Nega?", budget=64000
        )
        self.assertTrue(history[-1]["content"].startswith("Boshi"))
        self.assertTrue(history[-1]["content"].endswith("Oxiri"))

    async def test_generic_answer_is_retried(self):
        self.model.side_effect = ["Tushundim. Qanday yordam kerak?", "Yaxshi, rahmat! Ishlar qalay?"]
        await self.a.handle(msg(1, "QANDESAN DOST"))
        self.assertEqual(self.model.call_count, 2)
        self.assertIn("Ishlar qalay", self.client.send_message.call_args.args[1])

    def test_gemini_service_busy_then_success(self):
        ok = {
            "candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "Javob tayyor."}]}}]
        }
        with (
            patch.object(
                flash,
                "request",
                side_effect=[flash.ServiceError("HTTP 503"), flash.ServiceError("HTTP 503"), ok],
            ) as request,
            patch("flash.time.sleep") as sleep,
            patch("builtins.print"),
        ):
            self.assertEqual(flash.Gemini("dummy")("Savol", [], ""), "Javob tayyor.")
            self.assertEqual(request.call_count, 3)
            self.assertGreater(sleep.call_args_list[1].args[0], sleep.call_args_list[0].args[0])

    async def test_contact_chat_keeps_context_and_responds_to_creative_requests(self):
        for uid, known in ((74, True), (75, False)):
            answers = []
            for i, text in enumerate(
                (
                    "QANDAYSAN",
                    "YOMON BOLA",
                    "NIMA HAQIDA",
                    "TEKTAK GAP AYT",
                    "MENGA SHER YOZIB BER QUYOSH HAQIDA",
                    "Yana",
                    "Oy haqida ham",
                ),
                1,
            ):
                event = msg(i, text, uid=uid)
                event.get_sender.return_value.contact = known
                await self.a.handle(event)
                answer = self.client.send_message.call_args.args[1]
                self.assertFalse(agent.generic_reply(answer))
                self.assertFalse(agent.permission_prompt(answer))
                answers.append(answer)
            self.assertIn("qalaysiz", answers[0])
            self.assertIn("Hazil", answers[1])
            self.assertIn("gapingiz", answers[2])
            self.assertIn("budilnik", answers[3])
            self.assertIn("Quyosh", answers[4])
            self.assertEqual(len(answers[4].splitlines()), 4)
            self.assertIn("Quyosh", answers[5])
            self.assertIn("Oy", answers[6])
            self.assertEqual(len(set(answers)), len(answers))
        self.model.assert_not_called()

    async def test_contact_poem_followups_do_not_leak_between_senders(self):
        await self.a.handle(msg(1, "Bir she’r yozib bering", uid=71))
        self.assertIn("mavzuda", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(2, "Bahor haqida", uid=71))
        self.assertIn("Bahor", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(3, "Yana", uid=72))
        self.assertNotIn("Bahor", self.client.send_message.call_args.args[1])
        await self.a.handle(msg(4, "Quyosh haqida 8 qator she’r yozing", uid=71))
        self.assertIn("Quyosh", self.client.send_message.call_args.args[1])
        self.assertEqual(
            len([s for s in self.client.send_message.call_args.args[1].splitlines() if s.strip()]), 8
        )
        self.model.assert_not_called()

    async def test_contact_uses_model_after_explicit_permission_and_restart(self):
        await self.a.handle(msg(1, "/help", uid=81))
        await self.a.handle(msg(2, "Ha", uid=81, reply_to_msg_id=555))
        b = agent.Agent(self.client, self.a.prefs.copy(), True, self.model, self.state, self.memory)
        self.model.return_value = "Osmonni yoritar quyosh.\nYangi tong keladi."
        await b.handle(msg(3, "Quyosh haqida she’r yozing", uid=81))
        self.model.assert_called_once()
        self.assertEqual(self.client.send_message.call_args.args[1], self.model.return_value)
        self.assertIn(81, b.full)
        self.assertNotIn(80, b.ai)

    async def test_ai_stock_phrase_does_not_replace_poem(self):
        self.model.return_value = "Shu haqda yana bir oz aytib berasizmi?"
        await self.a.handle(msg(1, "Menga quyosh haqida she'r yoz"))
        self.assertEqual(self.model.call_count, 2)
        self.assertIn("Quyosh", self.client.send_message.call_args.args[1])

    async def test_direct_chat_question_and_no_followup_command(self):
        ask = "Menga quyosh haqida she’r yozib ber"
        self.model.return_value = "Quyosh uyg‘otdi tongni."
        await self.a.handle(
            msg(1, "Shu chatda tashqi AI bilan suhbatlashishga roziman. " + ask, uid=82)
        )
        self.model.assert_called_once()
        self.assertEqual(self.model.call_args.args[:2], (ask, []))
        self.assertNotIn(82, self.a.full)
        self.assertEqual(self.client.send_message.call_args.args[1], self.model.return_value)
        for i in range(2, 7):
            self.model.return_value = f"Yangi band raqami {i}."
            await self.a.handle(msg(i, "Yana bir band yoz", uid=82))
        self.assertEqual(self.model.call_args.args[1][0]["content"], ask)
        self.assertEqual(len(self.model.call_args.args[1]), 10)
        b = agent.Agent(self.client, self.a.prefs.copy(), True, self.model, self.state, self.memory)
        self.assertIn(82, b.ai)
        self.assertNotIn(83, b.ai)
        b.cloud = True
        with patch.object(b, "analyze", new_callable=AsyncMock) as analyze:
            await b.handle(msg(7, "Tahlil qil", uid=82, media=Obj(), photo=True))
            analyze.assert_not_called()
        await b.handle(msg(8, "AIni o‘chir", uid=82))
        self.assertNotIn(82, b.ai)
        self.assertNotIn("text-only:82", b.prefs)

    async def test_no_grant_on_ambiguous_or_quoted_messages(self):
        head = "Shu chatda tashqi AI bilan gaplashishga roziman"
        for i, ev in enumerate(
            [
                msg(1, "Ha. She’r yoz.", uid=83),
                msg(2, head + "?", uid=83),
                msg(3, head + ". Lekin faqat bir marta", uid=83),
                msg(4, head, uid=83, fwd_from=True),
                msg(5, head, uid=83, reply_to_msg_id=50),
            ],
            1,
        ):
            await self.a.handle(ev)
            self.assertNotIn(83, self.a.ai)
        self.model.assert_not_called()

    async def test_answer_with_offer_keeps_only_request(self):
        await self.a.handle(msg(1, "/help", uid=84))
        await self.a.handle(msg(2, "Ha, roziman. Bahor haqida yoz.", uid=84, reply_to_msg_id=555))
        self.model.assert_called_once()
        self.assertEqual(self.model.call_args.args[0], "Bahor haqida yoz.")
        self.assertEqual(list(self.memory.entries(84, full=True))[0][2], "Bahor haqida yoz.")
        await self.a.handle(msg(3, "Rozi emasman", uid=84))
        self.assertIn(84, self.a.full)

    def railway_agent(self):
        self.client.iter_download = Mock()
        return agent.Agent(
            self.client, self.prefs.copy(), True, flash.Gemini("dummy"), self.state, self.memory
        )

    async def test_gemini_chats_no_fallback_on_empty_blocked_or_generic_output(self):
        a = self.railway_agent()
        with (
            patch.object(a, "model_call", new_callable=AsyncMock) as model,
            patch("agent.asyncio.sleep", new=AsyncMock()),
        ):
            for i, reply in enumerate(
                ["", "Tushundim. Qanday yordam kerak?", "Tashqi AI bilan ishlashga rozimisiz?", "😃"], 1
            ):
                model.return_value = reply
                await a.handle(msg(i, "Quyosh haqida she’r yoz"))
                self.client.send_message.assert_not_called()
            self.assertGreaterEqual(model.await_count, 4)
            model.return_value = ""
            await a.handle(msg(6, "Oxirgi uchta xabarni tahlil qil"))
            self.client.send_message.assert_not_called()
            model.return_value = "Tong otganda olam nurga to‘ldi."
            await a.handle(msg(7, "Bahor haqida yoz"))
            self.client.send_message.assert_awaited_once()
            self.assertEqual(self.client.send_message.call_args.args[1], model.return_value)

    async def test_gemini_conversation_starts_with_actual_text_and_keeps_history_private(self):
        a = self.railway_agent()
        with (
            patch.object(a, "model_call", new_callable=AsyncMock) as model,
            patch("agent.asyncio.sleep", new=AsyncMock()),
        ):
            model.return_value = "Salom, ishlaring qanday?"
            await a.handle(msg(1, "Salom"))
            self.assertEqual(model.call_args.args[:3], (42, "Salom", []))
            model.return_value = "Hi, Ali!"
            await a.handle(msg(2, "Mening ismim Ali"))
            self.assertEqual(model.call_args.args[1], "Mening ismim Ali")
            self.assertEqual(self.client.send_message.call_args.args[1], model.return_value)
            model.return_value = "Yig‘indi to‘rtga teng."
            await a.handle(msg(3, "2 + 2"))
            self.assertEqual(model.call_args.args[1], "2 + 2")
            self.assertEqual(self.client.send_message.call_args.args[1], model.return_value)
            self.assertEqual(model.await_count, 3)
            model.return_value = "Tong shamoli mayin esadi."
            ev = msg(4, "Shu chatda tashqi AI bilan suhbatlashishga roziman. Bahor haqida yoz", uid=71)
            ev.get_sender.return_value.contact = False
            await a.handle(ev)
            self.assertEqual(model.call_args.args[:3], (71, "Bahor haqida yoz", []))
            self.assertEqual(self.client.send_message.call_args.args[:2], (71, model.return_value))
            await a.handle(msg(5, "AIni o‘chir", uid=71))
            await a.handle(msg(6, "Salom", uid=71))
            self.assertEqual(model.await_count, 4)
            self.assertEqual(self.client.send_message.await_count, 5)

    async def test_gemini_no_unsolicited_reply_or_upload_without_chat_permission(self):
        a = self.railway_agent()
        with patch.object(a, "model_call", new_callable=AsyncMock) as model:
            for uid, known in [(75, True), (76, False)]:
                for i, text in enumerate(
                    ["Salom", "Quyosh haqida she’r yoz", "Rahmat", "2 + 2", "Ha"], 1
                ):
                    e = msg(i, text, uid=uid)
                    e.get_sender.return_value.contact = known
                    await a.handle(e)
                await a.handle(msg(6, "Tahlil qil", uid=uid, photo=True, media=Obj()))
                self.assertFalse(list(self.memory.entries(uid, full=True)))
                self.assertNotIn(uid, a.pending)
                self.assertNotIn(uid, a.chats)
            self.client.iter_download.assert_not_called()
            model.assert_not_called()
            self.client.send_message.assert_not_called()
            await a.handle(msg(7, "/help", uid=75))
            self.client.send_message.assert_awaited_once()
            model.return_value = "Bugun havo haqida so‘rayapsizmi?"
            await a.handle(msg(8, "Ha. Bugun qanday kun?", uid=75, reply_to_msg_id=555))
            model.assert_awaited_once()
            self.assertEqual(model.call_args.args[:3], (75, "Bugun qanday kun?", []))
