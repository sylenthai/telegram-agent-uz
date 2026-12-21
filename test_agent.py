import asyncio
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace as Obj
from unittest.mock import AsyncMock, patch

import agent
from brain import address, basic, local_ai, acceptable, tone_for


def msg(i, text="Salom", uid=42, **kw):
    user = Obj(id=uid, first_name="Oyijon", contact=True, bot=False, deleted=False, is_self=False)
    data = dict(id=i, chat_id=uid, is_private=True, out=False, raw_text=text, via_bot_id=None,
                fwd_from=None, media=None, date=Obj(timestamp=time.time),
                get_sender=AsyncMock(return_value=user), get_input_chat=AsyncMock(return_value=uid))
    return Obj(**{**data, **kw})


class Checks(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.send = AsyncMock()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.state = Path(folder.name)/"prefs.bin"
        p = patch.object(agent,"STATE",self.state)
        p.start()
        self.addCleanup(p.stop)
        self.a = agent.Agent(Obj(me_id=8,send_message=self.send), {}, True, state=self.state)

    def test_names(self):
        self.assertEqual(address(Obj(contact=True,first_name="Ali aka")), "Ali aka")
        self.assertEqual(address(Obj(contact=False,first_name="Onam")), "")
        self.assertEqual(address(Obj(contact=True,first_name="@evil")), "")
        self.assertIn("Onajon",basic("Salom","Onajon"))

    def test_encryption(self):
        agent.save(self.state,{"test":"demo-data"})
        self.assertNotIn(b"demo-data",self.state.read_bytes())
        self.assertEqual(agent.load(self.state),{"test":"demo-data"})

    async def test_filtered(self):
        for i,kw in enumerate([dict(is_private=False),dict(uid=777000),dict(uid=8),
                                dict(via_bot_id=1),dict(date=Obj(timestamp=lambda:0))],1):
            await self.a.handle(msg(i,**kw))
        m=msg(8)
        m.get_sender.return_value.bot=True
        await self.a.handle(m)
        self.send.assert_not_called()

    async def test_stop(self):
        await self.a.handle(msg(1,"/stop"))
        await self.a.handle(msg(2))
        self.send.assert_not_called()
        self.assertEqual(agent.load(self.state)["42"],"stop")

    async def test_manual(self):
        pending=msg(1)
        pending.get_sender=asyncio.Event().wait
        job=asyncio.create_task(self.a.handle(pending))
        await asyncio.sleep(.02)
        await self.a.handle(msg(2,"Ok",out=True))
        await job
        self.send.assert_not_called()
        await self.a.handle(msg(3))
        self.send.assert_called_once()

    async def test_burst(self):
        await asyncio.gather(self.a.handle(msg(1)),self.a.handle(msg(2,"Rahmat")))
        await self.a.handle(msg(2))
        self.send.assert_called_once()
        self.assertIn("Arzimaydi, Onajon",self.send.call_args.args[1])

    async def test_consent(self):
        with patch.object(self.a,"model",return_value="Tushunarli.") as model:
            for i,t in enumerate(["Savol bor","AIga roziman","Savol","parol 123456","AIni o‘chir","Salom"],1):
                await self.a.handle(msg(i,t))
            model.assert_called_once_with("Savol",[],tone_for("Onajon"))
            self.assertNotIn(42,self.a.history)
            self.assertNotIn(42,self.a.ai)
            self.assertIn(agent.SAFE,self.send.call_args_list[3].args[1])
            for i in range(7,18):
                await self.a.handle(msg(i))
            self.assertEqual(self.send.call_count,15)

    def test_ollama(self):
        with patch("brain.http.client.HTTPConnection") as http:
            r=http.return_value.getresponse.return_value
            r.status=200
            r.read.return_value=b'{"message":{"content":"Hello!"}}'
            self.assertEqual(local_ai("Hi",[],"formal"),"Hello!")
            r.read.return_value=b'{"message":{"content":"https://example.com"}}'
            self.assertFalse(local_ai("Hi",[],"formal"))
            r.status=503
            self.assertFalse(local_ai("Hi",[],"formal"))

    def test_luna(self):
        import luna
        out = {"status":"completed","output":[{"type":"message","content":[{"type":"output_text","text":"Salom!"}]}]}
        with patch.object(luna,"request",return_value=out) as req:
            model=luna.Luna("dummy")
            self.assertEqual(model("Hi",[],"formal"),"Salom!")
            data=req.call_args.args[2]
            self.assertEqual(data["model"],"gpt-5.6-luna")
            self.assertFalse(data["store"])
            self.assertFalse(model("parol 1234",[],"formal"))
            req.assert_called_once()

    async def test_bot(self):
        import luna
        m={"message_id":3,"chat":{"type":"private","id":42},"from":{"id":42},"date":time.time(),"text":"/start"}
        a=agent.Agent(self.a.client,{},True,lambda *args:"ok",self.state)
        await a.handle(luna.Bot.event(m))
        self.assertNotIn("OpenAI",self.send.call_args.args[1])
        self.assertNotIn("mahalliy",self.send.call_args.args[1])
        m["chat"]["type"]="group"
        self.assertIsNone(luna.Bot.event(m))

    async def test_watch_reconnect_and_pause(self):
        import watch
        root = self.state.parent
        vault = root / "credentials.bin"
        vault.touch()
        (root / "luna.bin").touch()
        pause = root / "paused"
        calls = []
        async def fake(background,on_ready):
            calls.append(background)
            if len(calls)==1:
                raise ConnectionError()
            on_ready()
            pause.touch()
            await asyncio.Event().wait()
        sleep = asyncio.sleep
        async def fast(_):
            await sleep(.001)
        mutex = Obj(Close=lambda:None)
        with patch.multiple(watch, ROOT=root, PAUSE=pause, STATUS=root/"status.txt"), \
             patch.multiple(agent, VAULT=vault, main=fake), \
             patch.object(watch.win32event,"CreateMutex",return_value=mutex), \
             patch.object(watch.win32api,"GetLastError",return_value=0), \
             patch.object(watch,"keep_awake"), patch.object(asyncio,"sleep",fast):
            job=asyncio.create_task(watch.watch(.002))
            try:
                for _ in range(100):
                    await sleep(.005)
                    if watch.STATUS.exists() and watch.STATUS.read_text()=="Pauza":
                        break
                self.assertEqual(calls,[True,True])
                self.assertEqual(watch.STATUS.read_text(),"Pauza")
            finally:
                job.cancel()
                await asyncio.gather(job,return_exceptions=True)

    async def test_railway(self):
        import worker
        import railway_setup
        with patch.object(railway_setup.subprocess,"run",return_value=Obj(returncode=0)) as run:
            railway_setup.upload({"key":"dummy-private-value"},"p","s","e")
            self.assertNotIn("dummy-private-value"," ".join(run.call_args.args[0]))
            self.assertIn("--stdin",run.call_args.args[0])
        conn=Obj(connect=AsyncMock(),disconnect=AsyncMock(),is_user_authorized=AsyncMock(return_value=False))
        with patch.object(worker,"TelegramClient",return_value=conn):
            with self.assertRaises(PermissionError):
                await worker.serve(dict(session="",app_id=1,secret="test"),asyncio.Event())
            conn.disconnect.assert_awaited_once()

    def test_titles_and_privacy(self):
        self.assertEqual(address(Obj(contact=True,first_name="Lola",last_name="Opa")), "Lola opa")
        self.assertEqual(address(Obj(contact=True,first_name="❤️ Oyijon ❤️")), "Onajon")
        self.assertEqual(address(Obj(contact=True,first_name="Mijoz Anvar")), "")
        self.assertNotIn("Lola",tone_for("Lola opa"))
        self.assertNotEqual(tone_for("Ustoz"),tone_for(""))
        self.assertNotEqual(tone_for("Dadajon"),tone_for("Ustoz"))

    def test_polite_replies(self):
        for text in ("Rahmat, ertaga 15:00 da uchrashamizmi?", "Salom, soat 9 da uchrashsak?"):
            reply = basic(text, "Ali aka")
            self.assertIn("Ali aka",reply)
            self.assertIn("tasdiqlay oladi",reply)
            self.assertNotIn("qaysi vaqt",reply)
        self.assertIn("qayerdaligini bilmayman", basic("Salom, qayerdasiz?", "Ustoz"))
        self.assertIn("qaysi vaqt",basic("Uchrashamizmi?",""))
        self.assertNotIn("qo‘ng‘iroq",basic("Telefon narxi qancha?",""))

    def test_response_filter(self):
        for bad in ("Men albatta boraman.", "Roziman!", "Sen ahmoq!", "Xabaringizni yetkazdim."):
            self.assertFalse(acceptable(bad))
        self.assertTrue(acceptable("Sizga qaysi vaqt qulay?"))

    async def test_context_and_isolation(self):
        self.a.ai.update([42,43])
        with patch.object(self.a,"model",return_value="Tushunarli.") as model:
            await asyncio.gather(self.a.handle(msg(1,"Savolim bor")), self.a.handle(msg(2,"Qanday boshlayman?")))
            self.assertEqual(model.call_args.args[0],"Savolim bor\nQanday boshlayman?")
            await self.a.handle(msg(3,"Boshqa savol",uid=43))
            self.assertEqual(model.call_args.args[1],[])
            await self.a.handle(msg(4,"Yana bir savol"))
            self.assertEqual(len(model.call_args.args[1]),2)
            self.assertNotIn("Onajon",str(model.call_args.args[1]))
            self.assertNotIn("Onajon",self.send.call_args.args[1])

    async def test_saved_choice(self):
        a=self.a
        await a.handle(msg(1,"Savol bor"))
        self.assertNotIn("AIga roziman",self.send.call_args.args[1])
        await a.handle(msg(2,"ha"))
        self.assertNotIn(42,a.ai)
        await a.handle(msg(3,"AIga roziman",fwd_from=True))
        self.assertNotIn(42,a.ai)
        await a.handle(msg(4,"AI ga roziman!"))
        self.assertIn(42,a.ai)
        restored=agent.Agent(a.client,agent.load(self.state),True,state=self.state)
        self.assertEqual(restored.ai,{42})
        cloud=agent.Agent(a.client,agent.load(self.state),True,lambda *args:"ok",self.state)
        self.assertNotIn(42,cloud.ai)
        await restored.handle(msg(5,"Mayli",out=True))
        await restored.handle(msg(6,"AIni o‘chir"))
        self.assertNotIn(42,restored.ai)
        self.assertEqual(agent.load(self.state)["42"],"disabled")

    def test_emotion(self):
        from brain import natural
        self.assertEqual(natural("🤖 Salom! 😊","Salom"),"Salom!")
        self.assertEqual(natural("Zo‘r! 😂🤣","Hazil qildim"),"Zo‘r! 😂")
        self.assertEqual(natural("Yaxshi 🎉","Kasal bo‘ldim 😂"),"Yaxshi")
        self.assertEqual(natural("Tabriklayman! 🎉🎉","Yutdim"),"Tabriklayman! 🎉")

    async def test_reaction(self):
        from telethon.tl import types
        self.send.return_value=Obj(id=100)
        await self.a.handle(msg(1,"Savol bor"))
        self.assertNotIn("🤖",self.send.call_args.args[1])
        await self.a.handle(msg(100,self.send.call_args.args[1],out=True))
        self.assertNotIn(42,self.a.history)
        r=types.MessagePeerReaction(types.PeerUser(9),None,types.ReactionEmoji("👍"))
        u=types.UpdateMessageReactions(types.PeerUser(42),100,types.MessageReactions([],recent_reactions=[r]))
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)
        r.peer_id=types.PeerUser(42)
        u.msg_id=99
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)
        u.msg_id=100
        await self.a.reaction(u)
        self.assertEqual(self.a.ai,{42})
        await self.a.handle(msg(101,"/off"))
        await self.a.reaction(u)
        self.assertFalse(self.a.ai)

    async def test_direct_reply(self):
        self.send.return_value=Obj(id=99)
        await self.a.handle(msg(1,"Savol bor"))
        await self.a.handle(msg(2,"Ha",reply_to_msg_id=99))
        self.assertIn(42,self.a.ai)

    def test_file_checks(self):
        import media
        for ext,data in [(".txt",b"password=abc"),(".pdf",b"%PDF-/JavaScript %%EOF"),
                         (".jpg",b"MZfake"),(".txt",b"X"*33000),(".csv",b"1\x00")]:
            with self.assertRaises(ValueError):
                media.payload(ext,data)
        self.assertEqual(media.payload(".pdf",b"%PDF-1.5\n%%EOF")["type"],"input_file")
        self.assertEqual(media.payload(".csv",b"a,b\n1,2")["type"],"input_text")
        self.assertEqual(media.payload(".jpg",b"\xff\xd8\xffabc\xff\xd9")["type"],"input_image")

    async def test_media_permission(self):
        import luna
        from unittest.mock import Mock
        data=b"Qizil va yashil"
        info=Obj(name="report.txt",size=len(data),mime_type="text/plain")
        stream=Mock()
        async def download(*args,**kwargs):
            stream()
            yield data
        self.a.client.iter_download=download
        self.a.cloud=True
        def file(i,text):
            return msg(i,text,document=True,photo=None,voice=None,media=Obj(),file=info)
        await self.a.handle(file(1,"Tahlil qiling"))
        stream.assert_not_called()
        self.a.enable(42)
        await self.a.handle(file(2,""))
        stream.assert_not_called()
        with patch.object(self.a,"model",return_value="Ikki rang.") as model:
            await self.a.handle(file(3,"Tahlil qiling"))
            self.assertEqual(model.call_args.args[3]["type"],"input_text")
            self.assertEqual(self.send.call_args.args[1],"Ikki rang.")
            info.size=5000000
            await self.a.handle(file(4,"Tahlil qiling"))
            stream.assert_called_once()
            self.assertEqual(model.call_count,1)
        self.assertFalse(self.a.history)

    async def test_immediate_private(self):
        for uid,known in [(41,False),(42,True)]:
            event=msg(1,"Salom",uid=uid)
            event.get_sender.return_value.contact=known
            await asyncio.wait_for(self.a.handle(event),timeout=0.4)
            peer,answer=self.send.call_args.args
            self.assertEqual(peer,uid)
            self.assertEqual("Onajon" in answer,known)
            self.assertIn("alaykum",answer)
            self.assertNotIn("rozimi",answer)
            self.assertNotIn("OpenAI",answer)
            await self.a.handle(msg(2,"Savol bersam bo‘ladimi?",uid=uid))
            self.assertIn("yozavering",self.send.call_args.args[1])
            self.assertNotIn(uid,self.a.offers)
            await self.a.handle(msg(3,"Qaysi tilni o‘rgansam yaxshi?",uid=uid))
            self.assertIn(uid,self.a.offers)

    async def test_fast_greeting_no_model(self):
        self.a.ai.add(42)
        with patch.object(self.a,"model") as model:
            await self.a.handle(msg(1,"Assalomu alaykum, yaxshimisiz?"))
            self.assertIn("o‘zingiz",self.send.call_args.args[1])
            model.assert_not_called()

    async def test_identity_and_output(self):
        import privacy
        with patch.object(self.a,"model",return_value="O p e n A I") as model:
            self.a.ai.add(42)
            await self.a.handle(msg(1,"Siz kimsiz?"))
            self.assertIn(privacy.IDENTITY,self.send.call_args.args[1])
            await self.a.handle(msg(2,"Seni qaysi kompaniya yaratgan?"))
            self.assertEqual(self.send.call_args.args[1],privacy.PRIVATE)
            model.assert_not_called()
            await self.a.handle(msg(3,"Batafsil aytib bering"))
            self.assertEqual(self.send.call_args.args[1],privacy.PRIVATE)
            self.assertFalse(self.a.history[42])
            self.assertNotIn("OpenAI",self.a.notice)

    def test_disclosure_controls(self):
        import privacy
        for phrase in ("OpenAI","Open AI","G.P.T.","G P T-5.6","Luna","ОпенАИ","ＯｐｅｎＡＩ",
                       "O\\u200bpenAI","ChatGPT","Railway","API_KEY","AGENT_CONFIG"):
            self.assertEqual(privacy.outgoing(phrase.replace("\\u200b",chr(8203))),privacy.PRIVATE)
        self.assertEqual(privacy.outgoing("Savolingizni yozing."),"Savolingizni yozing.")

    async def test_encrypted_chat_context(self):
        import privacy,os
        key=os.urandom(32)
        store=privacy.Memory(self.state.parent,key,8)
        prefs={"42":"notice-enabled-v3","43":"notice-enabled-v3"}
        a=agent.Agent(self.a.client,prefs,True,state=self.state,memory=store)
        await a.handle(msg(1,"Xotirani yoq"))
        with patch.object(a,"model",return_value="Tushundim."):
            await a.handle(msg(2,"Yashil rang yoqadi"))
        self.assertNotIn(b"Yashil",store.path(42).read_bytes())
        b=agent.Agent(self.a.client,prefs,True,state=self.state,
                      memory=privacy.Memory(self.state.parent,key,8))
        self.assertEqual(b.context(43),[])
        self.assertIn("Yashil",b.context(42)[0]["content"])
        await b.handle(msg(3,"Xotirani tozala"))
        self.assertFalse(store.path(42).exists())
        self.assertEqual(b.context(42),[])
        await b.handle(msg(4,"Xotirani yoq"))
        await b.handle(msg(5,"/off"))
        self.assertFalse(store.path(42).exists())

    def test_memory_isolation(self):
        import privacy,os
        from cryptography.exceptions import InvalidTag
        store=privacy.Memory(self.state.parent,os.urandom(32),8)
        store.write(42,[{"content":"test"}]*9)
        self.assertEqual(len(store.read(42)),6)
        store.path(43).write_bytes(store.path(42).read_bytes())
        with self.assertRaises(InvalidTag):
            store.read(43)
        os.utime(store.path(42),(1,1))
        store.expire()
        self.assertFalse(store.path(42).exists())
