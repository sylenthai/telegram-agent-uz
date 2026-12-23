"""Short conversational turns that do not need a remote model."""

from dataclasses import dataclass, field
import re
import heapq
from difflib import SequenceMatcher
import time
import unicodedata

from brain import basic, simple_chat, generic_reply
from privacy import OWNER

HELLO = re.compile(r"^(?:salom+|ass?alom(?:u|a)? ?(?:alaykum|aleykum|alekom|alekum)|salomaleykum)\b")
CHECK = re.compile(
    r"(?:(?:yaxshi(?:mi)? ?(?:san|siz|misiz|misan)|qand(?:ay|e|a) ?(?:san|siz)|"
    r"qal(?:ay|e) ?(?:san|siz)|qales|qaleysan|ishlar (?:qalay|yaxshimi)|"
    r"ishlaring(?:iz)? (?:qalay|yaxshimi)|tuzukmisiz|nima gap|nima yangilik|"
    r"charchamadingizmi|yaxshimisin|qandaysilar|qalaysizlar) *)+"
)
SKILLS = re.compile(
    r"(?:(?:sen|siz|yana|o'zing|o'zingiz|unda|menga|aytchi|xo'sh) )*"
    r"(?:nima(?:lar)?(?:ni)? (?:qila ?ol\w*|qilasan|qilasiz|bilasan|bilasiz|qilishing mumkin|"
    r"qilishingiz mumkin|qo'lingdan keladi|qo'lingizdan keladi)|"
    r"(?:qanday|qanaqa|nima) (?:yordam|ishlar?)(?: \w+){0,4}|"
    r"(?:qanday )?imkoniyatlaring(?:iz)?(?: qanday| nima| bor|ni ayt)?|"
    r"qo'ling(?:iz)?dan nima(?:lar)? keladi|nima uchun keraksan)"
)
ANALYZE = re.compile(
    r"(?:iltimos )?(?:(?:shu(?:ni)?|bu(?:ni)?|uni|oxirgi|oldingi|rasm(?:ni)?|surat(?:ni)?|"
    r"fayl(?:ni)?|hujjat(?:ni)?|matn(?:ni)?|skrinshot(?:ni)?|jadval(?:ni)?|pdf(?:ni)?) )*"
    r"(?:ta[hx]lil(?: qil(?:ing|ib)?| qivor|la(?:ng)?)?|tekshir(?:ing|ib)?|ko'rib chiq(?:ing)?|"
    r"tushuntir(?:ing|ib)?|izohla(?:ng)?|xulosa qil(?:ing)?|tarjima qil(?:ing|ib)?)"
    r"(?: ber(?:ing|asanmi|asizmi)?| chi| iltimos)?"
)
CLARIFY = {
    "nima",
    "nima degani",
    "nimani",
    "nima qilay",
    "nimani yuboray",
    "qanaqa",
    "qanday",
    "qanday qilib",
    "tushunmadim",
    "misol",
    "masalan",
    "ya'ni",
    "nima deyapsan",
    "nima dediz",
}
SHORT = {
    "ha",
    "yo'q",
    "mayli",
    "hop",
    "xo'p",
    "ok",
    "yana",
    "boshqacha",
    "davom et",
    "nega",
    "qisqaroq",
}


def normalize(text):
    text = unicodedata.normalize("NFKC", text).casefold().translate(str.maketrans("’‘ʻʼ", "'" * 4))
    return " ".join(re.sub(r"[^\w' ]", " ", text).split())


def safe_address(contact, text):
    # A first name used to address the account owner is not the sender's name.
    if not contact:
        return ""
    first = contact.split()[0].casefold()
    if first in OWNER.casefold().split() or (
        HELLO.match(normalize(text)) and first in normalize(text).split()
    ):
        return ""
    return contact


@dataclass
class Turn:
    answer: str = ""
    topic: str = ""


@dataclass
class Chat:
    topic: str = ""
    touched: float = 0
    last_file: object = None
    alias: str = ""
    last_answer: str = ""
    prev_answer: str = ""
    reacted: float = -3600
    preferences: dict = field(default_factory=dict)
    proposal: str = ""
    verse_subject: str = ""

    def active_preferences(self):
        # Expire each field independently, even if the conversation stays active.
        now = time.time()
        self.preferences = {k: pair for k, pair in self.preferences.items() if pair[1] > now}
        return {k: v for k, (v, _) in self.preferences.items()}

    def fresh(self, keep_alias=False):
        if time.monotonic() - self.touched > 1200:
            self.topic = ""
            self.proposal = ""
            self.verse_subject = ""
            self.last_answer = self.prev_answer = ""
            if not keep_alias:
                self.alias = ""
            self.last_file = None
        return self

    def advance(self, topic):
        self.topic = topic
        self.touched = time.monotonic()


ADDRESS_WORD = r"(?:do'?st(?:im)?|og'?ayni|aka|opa|ustoz|birodar|yordamchi|agent|bro|jo'?ra)"
THANKS = re.compile(r"\b(?:ra[hx]ma[ty]+|raxmat|ra[hx]matlar)\b")


def informal_body(text):
    """Normalize a few informal forms only for matching, never rewrite model input."""
    body = normalize(text)
    body = THANKS.sub("rahmat", body)
    body = re.sub(r"^(" + ADDRESS_WORD + r"\s+)+", "", body)
    greet = HELLO.match(body)
    if greet:
        body = body[greet.end() :].strip()
    body = re.sub(r"^" + ADDRESS_WORD + r"(?:\s+|$)", "", body)
    body = re.sub(r"\s+" + ADDRESS_WORD + r"$", "", body)
    return bool(greet), body.strip()


def recent_request(text):
    match = re.fullmatch(
        r"(?:(?:agent|yordamchi|iltimos|menga|shu chatdagi|bizning|bizni) )*"
        r"(?:oxirgi|so'nggi|songgi|oldingi|keyingi) (?:(\d{1,3}|o'n|on|besh|uch|yigirma) *(?:ta )?)?"
        r"(?:[hx]abar|yozishma|gap|suhbat)(?:lar)?(?:imiz|im)?(?:ni)? "
        r"(?:batafsil |to'liq |qisqacha )?(?:ta[hx]lil qil(?:ing|ib)?|ta[hx]lilla(?:ng)?|"
        r"xulosa qil(?:ing|ib)?|umumlashtir(?:ing|ib)?|ko'rib chiq(?:ing|ib)?|sarhisob qil(?:ing|ib)?)"
        r"(?: ber(?:ing)?| chi| iltimos)?",
        normalize(text),
    )
    if not match:
        return None
    value = match[1] or "10"
    return (
        int(value)
        if value.isdecimal()
        else {"o'n": 10, "on": 10, "besh": 5, "uch": 3, "yigirma": 20}[value]
    )


def short_context(body, limit):
    if len(body) <= limit:
        return body
    marker = "\n[…]\n"
    n = (limit - len(marker)) // 2
    return body[:n] + marker + body[-n:]


def recent_history(entries, count, budget=64000):
    """Count individual messages rather than whole question/answer pairs, newest first."""
    history = []
    for mid, rid, ask, reply in entries:
        for role, body in (("assistant", reply), ("user", ask)):
            if body:
                history.append(dict(role=role, content=body))
                if len(history) == count:
                    break
        if len(history) == count:
            break
    history.reverse()
    if history and sum(len(m["content"]) for m in history) > budget:
        for m in history:
            m["content"] = short_context(m["content"], budget // len(history))
    return history


def local_review(messages, count):
    """A local summary without quoting private history or sending it to an API."""
    if not messages:
        return "Shu suhbatdan avvalgi matnlarni topa olmadim. Tahlil uchun kerakli qismini shu yerga yozing."
    incoming = [s for out, s in messages if not out]
    outgoing = [s for out, s in messages if out]
    repeated_count = len(outgoing) - len({normalize(s) for s in outgoing})
    greeting = meeting = thanks = questions = frustrated = 0
    for s in incoming:
        hello, body = informal_body(s)
        greeting += int(hello or bool(CHECK.fullmatch(body)))
        thanks += int("rahmat" in body)
        meeting += int(bool(re.search(r"\b(?:uchrash|ko'rishamiz|majlis|yig'ilish)", body)))
        questions += int(
            "?" in s
            or bool(
                re.search(r"\b(?:nega|qanday|qachon|qayerda|nima|kim|qancha|tahlil|tushuntir)\b", body)
            )
        )
        frustrated += int(
            bool(re.search(r"\b(?:xato|noto'g'ri|tushunmading|o'qimading|iflos|takrorla\w*)\b", body))
        )
    n = len(messages)
    opening = (
        f"Oxirgi {n} ta xabarni ko‘rdim."
        if n == count
        else f"So‘ralgan {count} ta xabardan {n} ta mos matn topdim."
    )
    report = [
        opening,
        f"Siz {len(incoming)} ta xabar yozgansiz, bu tomondan esa {len(outgoing)} ta javob kelgan.",
    ]
    if greeting:
        report.append(f"Siz {greeting} marta salomlashgansiz yoki hol so‘ragansiz.")
    if thanks:
        report.append("Suhbatda minnatdorchilik ham bildirgansiz.")
    if meeting:
        report.append(
            "Uchrashuv masalasi ko‘tarilgan. Vaqt va joy ikkala tomonga ham mosligini aniqlash kerak."
        )
    if questions:
        report.append(f"Savol yoki topshiriq bor xabarlar soni {questions} ta.")
    if repeated_count or any(generic_reply(s) for s in outgoing):
        report.append(
            f"Javoblar {repeated_count} marta takrorlangan."
            if repeated_count
            else "Javoblar orasida umumiy ibora bor."
        )
        report.append(
            "Hol so‘ralganda yana yordam taklif qilish suhbatni uzib qo‘yadi."
            if greeting
            else "Bir xil javobni qaytarish o‘rniga oxirgi gapning mazmuniga javob berish kerak."
        )
    if frustrated:
        report.append(
            "Xabarlardan birida norozilik seziladi. Javobdagi xatoni aniq tuzatish foydali bo‘ladi."
        )
    if not any((greeting, thanks, meeting, questions, repeated_count, frustrated)):
        report.append("Bu matnlarda aniq savol yoki uchrashuv taklifini ajrata olmadim.")
    return " ".join(report)


def choose_fresh(choices, chat):
    for item in choices:
        if item not in (chat.last_answer, chat.prev_answer):
            return item
    return choices[-1]


JOKES = (
    "Bugun budilnik bilan kelishib oldik. U ertalab jiringlamaydi, men esa uni devorga otmayman.",
    "Muzlatkichni beshinchi marta ochsam, ichidagi pomidor ham «O‘zing nima qidiryapsan?» deb qarab turibdi.",
    "Telefonim «Xotira to‘ldi» dedi. Men undan kecha nimaga oshxonaga kirganimni so‘radim. Uni ham eslolmadi.",
)
VERSE = re.compile(r"\b(?:she'?r(?:ni|lar|cha|dan)?|sh[e']rcha|to'rtlik|tortlik|nazm)\b")
VERSE_REQUEST = re.compile(r"\b(?:yoz\w*|ayt\w*|tuz\w*|bit\w*|ber\w*|kerak|qil\w*|to'qi\w*)\b")
# Offline verses are original text. Only a short, validated topic is kept in this chat's RAM.
VERSE_LINES = {
    "quyosh": (
        "Quyosh derazamni chertdi ohista,\nKo‘zimga bir hovuch nur sochdi asta.\nHovlida bobomning eski tuti ham\nYashil kaftlarini ochdi birpasda.",
        "Hali uyqudaligida butun mahalla,\nQuyosh mo‘rimizga qo‘nibdi avval.\nSo‘ng oltin ip tortib ariq ustidan,\nSuvga kashta tikib ketibdi jadal.",
        "Shomda quyosh tog‘ga suyanib toldi,\nUfqda bir parcha cho‘g‘ yonib qoldi.\nKun bo‘yi u sochgan iliq nurlarni\nOnam tandirdagi nonga joyladi.",
    ),
    "oy": (
        "Oy suzadi hovuzda jim,\nQo‘l uzatsam, titrar mayin.\nSuv tinchisa, yana kulib,\nMenga boqar kumush gardish.",
        "Oy chiqdi, tun kiydi kumush ro‘molini,\nYulduzlar tingladi shamolning sozin.\nDerazam yonida bitta oq chechak\nTonggacha yashirdi tunning sirini.",
    ),
    "ona": (
        "Uzoq yo‘l yuraman, uyga qaytaman,\nEshik ochilmasdan ovoz kutaman.\n«Bolam» deb bir og‘iz aytsangiz, ona,\nYelkamdan tushadi bir dunyo charchoq.",
        "Ona, kaftingizda tandirning isi,\nKo‘zingizda qolgan bolalik fasli.\nDunyoning eng olis chetida ham men\nEshitib turaman allangiz sasini.",
    ),
    "bahor": (
        "Bahor kirib keldi loyli etikda,\nIzidan boychechak chiqdi yo‘lakda.\nQaldirg‘ochlar eski uyini topdi,\nBir olam quvonch bor mitti yurakda.",
        "Bahor yomg‘iridan so‘nggi bir tomchi\nNovdaning uchida turibdi kulib.\nTagida bir maysa boshini tutar,\nGo‘yo osmon tushar kaftiga qo‘nib.",
    ),
    "do'stlik": (
        "Do‘stlik — yarim nonni teng bo‘lib yeyish,\nEng og‘ir kuningda «men borman» deyish.\nBa’zida bir og‘iz so‘z ham ortiqcha,\nKifoya yonma-yon jim o‘tirish.",
        "Do‘stim, yo‘l uzoq deb qo‘rqmayman sira,\nYoningda bir zumda kech kirar yana.\nYo‘llar ham qisqarar, yuk ham yengillar,\nIkki kishi tutsa bir yukni birga.",
    ),
}


def creative_turn(text, chat):
    _, s = informal_body(text)
    follow = s in {
        "yana",
        "yana bitta",
        "yana bittasi",
        "boshqasini",
        "boshqacha",
        "davom et",
        "yana yoz",
        "yana ayt",
        "yana birini ayt",
    }
    if (chat.topic == "joke" and follow) or re.fullmatch(
        r"(?:(?:menga|bir|bitta|yana|iltimos|birorta|qani|biror|juda|eng) )*"
        r"(?:(?:tekta[kq]|tentak|kulgili|qiziq|g'alati|galati|antiqa|kulguli|hazil) (?:gap|narsa|latifa)|hazil|latifa|anekdot)"
        r"(?: (?:ayt\w*|qil\w*|ber\w*|yoz\w*|kerak|chi|iltimos|top\w*))? *"
        r"(?:(?:ber\w*|chi|iltimos) *)?",
        s,
    ):
        return Turn(choose_fresh(JOKES, chat), "joke")
    poem = bool(VERSE.search(s))
    subject = ""
    if chat.topic == "verse" and follow:
        subject = chat.verse_subject
    elif poem and (VERSE_REQUEST.search(s) or re.search(r"\bhaqida\b", s)):
        # Accept both "quyosh haqida she'r" and "she'r yozib ber quyosh haqida".
        rest = VERSE.sub(" ", s)
        rest = re.sub(
            r"\b(?:menga|men|uchun|iltimos|bitta|bir|yana|chiroyli|qisqa|uzun|haqida(?:gi)?|tog'risida|to'g'risida|ta|qator\w*|misra\w*|band\w*|to'rt|ham|yaxshi|zo'r|\d+)\b",
            " ",
            rest,
        )
        subject = " ".join(VERSE_REQUEST.sub(" ", rest).split())
    elif (
        chat.topic == "verse_subject"
        and not HELLO.match(normalize(text))
        and not CHECK.fullmatch(s)
        and not simple_chat(text)
        and "?" not in text
        and len(s.split()) <= 4
    ) or (chat.topic == "verse" and re.fullmatch(r"[\w' ]{1,50} haqida(?: ham)?", s)):
        subject = re.sub(r" haqida(?: ham)?$", "", s)
    elif s in {"sher", "she'r", "she'r kerak", "sher kerak"}:
        return Turn("She’rni qaysi mavzuda yozay?", "verse_subject")
    else:
        return Turn()
    if not subject:
        return Turn("Qaysi mavzuda she’r yozay?", "verse_subject")
    if len(subject) > 48 or not re.fullmatch(
        r"[^\W\d_']+(?:'[^\W\d_]+)*(?: [^\W\d_']+(?:'[^\W\d_]+)*){0,3}", subject
    ):
        return Turn()
    subject = {"dostlik": "do'stlik", "onam": "ona", "quyoshim": "quyosh"}.get(subject, subject)
    chat.verse_subject = subject
    title = subject.capitalize().replace("'", "‘")
    versions = VERSE_LINES.get(
        subject,
        (
            f"{title} haqida so‘z ochdim bugun,\nBir satr yozdim-u, jim qoldim uzoq.\nKo‘nglimga sig‘adi shuncha xotira,\nQog‘ozga sig‘madi bittasi biroq.",
            f"{title} — bir so‘z, ortida olam,\nUnutilgan yo‘llar, tanish bir ohang.\nKo‘zlarimni yumsam, olis yillardan\nQaytib kelar yana ming bitta rang.",
        ),
    )
    if re.search(r"\b(?:uzun|8|sakkiz|ikki band)\b", s):
        return Turn("\n\n".join(versions[:2]), "verse")
    return Turn(choose_fresh(versions, chat), "verse")


def social_turn(text, chat):
    _, s = informal_body(text)
    if re.fullmatch(
        r"(?:sen |siz )?(?:yomon|yaramas|sho'x|shox|tentak|tekta[kq]) (?:bola|bolasan|bola ekansan|ekansan)",
        s,
    ):
        return Turn(
            choose_fresh(
                (
                    "Hazillashyapsizmi yoki biror gapim sizga yoqmadimi?",
                    "Biror gapim og‘ir botdimi?",
                    "Qaysi gapimni nazarda tutdingiz?",
                ),
                chat,
            ),
            "teasing",
        )
    if s in {
        "nima haqida",
        "nimani aytyapsan",
        "nimani nazarda tutding",
        "nimani nazarda tutdingiz",
        "nima haqda",
        "nima to'g'risida",
    }:
        if chat.topic == "teasing":
            return Turn("Hozirgina aytgan gapingiz haqida. Hazil bo‘lsa, tushundim!", "chat")
        if chat.topic == "how":
            return Turn("Sizning ahvolingizni so‘ragandim. Kuningiz qanday o‘tyapti?", "how")
        if chat.topic in {"verse", "verse_subject"}:
            return Turn(
                "She’r mavzusini nazarda tutdim. Masalan, bahor, quyosh yoki do‘stlik haqida yozishim mumkin.",
                "verse_subject",
            )
        if chat.topic == "joke":
            return Turn("Hozirgi hazilni aytyapman. Yana bittasini aytaymi?", "joke")
        return Turn("Qiziqishingizga qarab suhbatlashamiz. Bugun sizni nima quvontirdi?", "listen")
    if re.fullmatch(
        r"(?:yaxshi(?:man)?|zo'r|zor|yomonmas|joyida|durust)(?: hozircha| o'zingchi| sizchi| o'zingizchi| o'zingiz| o'zing)?",
        s,
    ):
        return Turn(
            choose_fresh(
                (
                    "Xursandman! Bugun kuningiz qanday o‘tdi?",
                    "Yaxshi ekan! Nima yangiliklar bor?",
                    "Zo‘r, shunday davom etsin!",
                ),
                chat,
            ),
            "chat",
        )
    if s in {
        "gaplashamizmi",
        "gaplashaylik",
        "zerikdim",
        "nima haqida gaplashamiz",
        "menga gapir",
        "gap ayt",
    }:
        return Turn(
            choose_fresh(
                (
                    "Bir savol. Hozir istagan joyingizga bora olsangiz, qayerga ketardingiz?",
                    "Oxirgi marta qaysi filmni ko‘rib rosa kuldingiz?",
                    "Bolaligingizdagi eng esda qolgan o‘yin qaysi?",
                ),
                chat,
            ),
            "listen",
        )
    return creative_turn(text, chat)


def local_turn(text, name, previous, files, model_context=False):
    greet, body = informal_body(text)
    title = ", " + name if name else ""
    hello = "Va alaykum assalom" + title + "! " if greet else ""
    if greet:
        for word in OWNER.casefold().split() + ["aka", "opa", "ustoz", "do'stim", "yordamchi"]:
            if body == word or body.startswith(word + " "):
                body = body[len(word) :].strip()
        if (
            not CHECK.fullmatch(body)
            and len(body.split()) > 1
            and CHECK.fullmatch(body.partition(" ")[2])
        ):
            if body.split()[0] not in {"nima", "nega", "qachon", "qayerda", "kim"}:
                body = body.partition(" ")[2]
    if greet and not body:
        if re.search(r"\bdo'?st(?:im)?\b", normalize(text)):
            return Turn("Salom, do‘stim! Ishlar qalay?", "how")
        return Turn(hello.strip(), "greeting")
    if re.fullmatch(
        r"(?:hech (?:qanday|nima|narsa)(?: kerak emas)?|kerak emas|hechqanday|hechnima|shunchaki|mayli qo'y|bo'ldi rahmat)",
        body,
    ):
        return Turn("Mayli, bemalol. Kuningiz yaxshi o‘tsin!", "closing")
    if re.fullmatch(
        r"(?:(?:sen|siz|juda) )*(?:iflos|ahmoq|tentak|befahm|yomon|foydasiz|befoyda|tushunarsiz) (?:ekansan|ekansiz|ekan|san|siz)",
        body,
    ):
        return Turn(
            "Gapingizni yaxshi tushunmay, noo‘rin javob bergan bo‘lsam, uzr. Qaysi joyini noto‘g‘ri tushundim?",
            "repair",
        )
    if re.fullmatch(
        r"(?:yaxshi(?:man)?|zo'r|zor|a'lo) (?:katta )?rahmat|rahmat (?:yaxshi(?:man)?|zo'r|zor)", body
    ):
        return Turn("Yaxshi ekan, xursandman! Bugun nimalar bilan bandsiz?", "greeting")
    if CHECK.fullmatch(body):
        return Turn(hello + "Yaxshi, rahmat! O‘zingiz qalaysiz?", "how")
    if previous == "how" and body in {
        "yaxshi",
        "yaxshiman",
        "yaxshi rahmat",
        "rahmat yaxshi",
        "zo'r",
        "a'lo",
        "yomonmas",
    }:
        return Turn("Yaxshi ekan, xursandman!", "greeting")
    if previous == "how" and body in {
        "yomon",
        "yaxshi emas",
        "uncha emas",
        "tobim yo'q",
        "xafa",
        "yaxshimas",
    }:
        return Turn("Nima bo‘ldi? Xohlasangiz, aytib bering.", "listen")
    if SKILLS.fullmatch(body) or (previous == "skills" and body in {"yana", "yana chi", "boshqachi"}):
        if previous == "skills":
            return Turn(
                "Masalan, xatingizni ravonroq yozib beraman yoki uzun matnni qisqartiraman.", "skills"
            )
        reply = (
            "Matnni tarjima qilaman, rasmni tushuntiraman, hujjatdan asosiy fikrlarni ajrataman."
            if files
            else "Savollarga javob beraman, matnlarni tarjima qilaman va qisqartiraman."
        )
        return Turn(hello + reply, "skills")
    if body in {"what can you do", "что ты умеешь", "что вы умеете"}:
        return Turn(
            "I can explain, translate or summarize text."
            if body.startswith("what")
            else "Могу объяснить, перевести или сократить текст.",
            "skills",
        )
    if ANALYZE.fullmatch(body) and not (model_context and previous == "answer"):
        if "tarjima" in body:
            return Turn(hello + "Qaysi matnni qaysi tilga tarjima qilay?", "translate")
        return Turn(
            hello
            + (
                "Nimani tahlil qilay? Matn, rasm yoki fayl yuboring."
                if files
                else "Qaysi matnni tahlil qilay?"
            ),
            "analyze",
        )
    if body in CLARIFY:
        if previous == "analyze":
            return Turn(
                "Masalan, skrinshot yuboring. Unda nima bo‘layotganini tushuntiraman."
                if files
                else "Masalan, biror matn yuboring. Asosiy fikrini tushuntiraman.",
                "analyze",
            )
        if previous == "translate":
            return Turn(
                "Matnni yuboring va tilni ayting. Masalan, «Inglizchaga tarjima qil».", "translate"
            )
        if previous == "skills":
            return Turn("Masalan, uzoq xabarni yuborsangiz, qisqacha mazmunini aytaman.", "skills")
        if previous == "file":
            return Turn("Fayldagi nimani bilmoqchisiz? Masalan, «Asosiy fikrlarni ayt».", "file")
        if previous == "how":
            return Turn("Ahvolingizni so‘ragandim. Ishlaringiz yaxshimi?", "how")
        if not model_context:
            return Turn("Qaysi gapni tushuntirib beray?", "clarify")
    if previous in {"answer", "translate", "analyze", "file"} and model_context and body in SHORT:
        return Turn()
    if body in {
        "savol bor",
        "bir savol bor",
        "savolim bor",
        "gap bor",
        "bir gap bor",
        "yordam kerak",
        "yordam bera olasanmi",
        "yordam ber",
        "bir iltimos bor",
        "bir narsa so'rasam maylimi",
    }:
        return Turn(hello + "Albatta, yozavering.", "listen")
    if body in {"tashakkur", "raxmat", "rahmat", "katta rahmat"} or simple_chat(text):
        return Turn(basic(text, name), "chat")
    if body in {"yaxshiman", "yaxshi", "zo'r", "yaxshi rahmat"}:
        return Turn("Yaxshi ekan!", "chat")
    return Turn()


NUMBERS = {
    word: i
    for i, word in enumerate(
        ("nol", "bir", "ikki", "uch", "to'rt", "besh", "olti", "yetti", "sakkiz", "to'qqiz", "o'n")
    )
}


def calculate(text):
    """Small, explicit arithmetic grammar. Never evaluate a sender's Python."""
    raw = text.casefold().translate(str.maketrans("’‘ʻʼ", "'" * 4)).strip(" ?!.")
    match = re.fullmatch(
        r"([\w']+) *(karra|marta|plus|minus|qo'shuv|ayiruv|bo'luv|[+*/×÷−-]) *([\w']+)(?: (?:qancha|necha|nechchi|necha bo'ladi|qancha bo'ladi))?",
        raw,
    )
    if not match:
        return ""
    a, op, b = match.groups()

    def number(s):
        return int(s) if re.fullmatch(r"\d{1,3}", s) else NUMBERS.get(s)

    a, b = number(a), number(b)
    if a is None or b is None:
        return ""
    if op in ("-", "−", "minus", "ayiruv"):
        c = a - b
    elif op in ("+", "plus", "qo'shuv"):
        c = a + b
    elif op in ("/", "÷", "bo'luv"):
        if b == 0:
            return "Nolga bo‘lib bo‘lmaydi."
        c = a // b if a % b == 0 else f"{a}/{b}"
    else:
        c = a * b
    return str(c) + "."


def message_pair(question, answer):
    return [dict(role="user", content=question), dict(role="assistant", content=answer)]


def keywords(text):
    skip = {
        "esla",
        "eslaysizmi",
        "nima",
        "mening",
        "men",
        "haqida",
        "aytgandim",
        "aytgan",
        "bilan",
        "edi",
        "qaysi",
        "qanday",
        "nima",
        "yana",
        "qanaqa",
        "what",
        "that",
        "meniki",
        "qachon",
        "haqida",
        "menga",
        "oldin",
        "esingdami",
        "esingizdami",
        "nimani",
        "necha",
        "bormi",
        "bor",
        "qilib",
        "qil",
        "kerak",
        "qayerda",
        "nimalar",
        "deb",
        "siz",
        "sen",
        "yoki",
        "juda",
        "faqat",
    }
    return {w[:5] for w in normalize(text).split() if w not in skip and (len(w) >= 3 or w.isdecimal())}


def select_history(entries, question, quoted=None, *, budget=24000):
    """Search all eligible messages. Keep related older exchanges even on long threads."""
    count = recent_request(question)
    if count and count <= 100:
        try:
            return recent_history(entries, count, budget)
        finally:
            # The SQLite generator must be closed in its worker thread after early exit.
            if hasattr(entries, "close"):
                entries.close()
    keys = keywords(question)
    recall_start = bool(
        re.search(r"\b(?:birinchi|dastlab|boshida|avvaliga|ilk)\b", normalize(question))
    )
    recent = []
    ranked = []
    direct = first = owner = None
    remaining = budget
    for i, (mid, rid, ask, reply) in enumerate(entries):
        if len(ask) + len(reply) + 16 > budget:
            ask = short_context(ask, max(12, budget // 3))
            reply = short_context(reply, max(12, budget - len(ask) - 64))
        entry = (mid, rid, ask, reply)
        if owner is None and not ask and reply.startswith("[Egasi yozgan] "):
            owner = entry
        if quoted and quoted in (mid, rid):
            direct = entry
        if remaining > 0:
            recent.append(entry)
            remaining -= len(ask) + len(reply) + 16
        if keys:
            score = 3 * len(keys & keywords(ask)) + len(keys & keywords(reply))
            if score:
                heapq.heappush(ranked, (score, entry))
                if len(ranked) > 64:
                    heapq.heappop(ranked)
        first = entry
    wanted = [direct, first if recall_start else None, *recent[:2], owner]
    wanted.extend(e for _, e in sorted(ranked, reverse=True))
    wanted.extend(recent[2:])
    chosen = {}
    remaining = budget
    for entry in wanted:
        if not entry:
            continue
        mid, rid, ask, reply = entry
        if mid in chosen:
            continue
        parts = []
        for role, body, source in (("user", ask, mid), ("assistant", reply, rid or mid)):
            if not body:
                continue
            if quoted and quoted == source:
                body = "[Shu xabarga javob berildi] " + body
            parts.append(dict(role=role, content=body))
        size = sum(len(m["content"]) + 8 for m in parts)
        if size <= remaining:
            chosen[mid] = parts
            remaining -= size
    return [item for mid in sorted(chosen) for item in chosen[mid]]


def reaction_for(text):
    if "?" in text:
        return ""
    s = normalize(text)
    if re.fullmatch(r"(?:ha){2,}|(?:xa){2,}|juda kulgili|rosa kuldim|o'lib kuldim", s) or re.fullmatch(
        r"[😂🤣😄 ]{1,8}", text.strip()
    ):
        return "😁"
    if s in {
        "yutdim",
        "biz yutdik",
        "o'qishga kirdim",
        "imtihondan o'tdim",
        "uddaladim",
        "ishim o'xshadi",
        "g'olib bo'ldim",
    }:
        return "🎉"
    if s in {
        "zo'r",
        "gap yo'q",
        "ajoyib",
        "rahmat katta",
        "katta rahmat",
        "ming rahmat",
        "zo'r bo'ldi",
        "qoyil",
    }:
        return "👍"
    return ""


def repeated(answer, previous):
    s = normalize(answer)
    if not s or len(s) < 8 or any(c.isdigit() for c in s):
        return False
    for item in previous:
        t = normalize(item)
        if t and (
            s == t
            or (
                len(s) > 35
                and len(s) < 400
                and len(t) < 400
                and SequenceMatcher(None, s, t).ratio() > 0.90
            )
        ):
            return True
    return False


def variation(topic, text, previous, answer):
    options = {
        "greeting": ["Salom!", "Va alaykum assalom!", "Assalomu alaykum!"],
        "how": ["Rahmat! O‘zingiz yaxshimisiz?", "Sizda nima gaplar?", "Ishlaringiz qalay?"],
        "listen": ["Marhamat, eshitaman.", "Bemalol yozing.", "Qani, ayting."],
        "analyze": [
            "Qaysi qismini ko‘rib chiqay?",
            "Tahlil qiladigan narsangizni yuboring.",
            "Nimani ko‘rib beray?",
        ],
        "translate": ["Qaysi tilga o‘giray?", "Matnni va kerakli tilni yozing."],
        "skills": [
            "Masalan, uzun matnni qisqartiraman.",
            "Matn yozishga yoki tarjimaga yordam bera olaman.",
        ],
    }
    variants = options.get(topic, [])
    words = normalize(text)
    if words in {"rahmat", "raxmat", "tashakkur", "katta rahmat"}:
        variants = ["Arzimaydi!", "Bemalol!", "Doim yordam beraman."]
    elif words in {"mayli", "ha", "yaxshi", "xo'p", "hop", "ok", "yo'q"}:
        variants = ["Xo‘p.", "Tushunarli.", "Mayli."]
    elif topic == "clarify":
        variants = [
            "Xato tushunibman, uzr. Gapni boshqacharoq ayta olasizmi?",
            "Hozir bu so‘rovni bajara olmadim.",
        ]
    elif answer.startswith("Hozir javobni tekshira"):
        variants = ["Hozir javob olishda uzilish bo‘lyapti.", "Birozdan keyin qayta yozib ko‘rasizmi?"]
    if answer in previous or repeated(answer, previous):
        return next((v for v in variants if v not in previous and not repeated(v, previous)), answer)
    return answer


def recall_locally(text, history):
    if not history:
        return ""
    phrase = normalize(text)
    if not re.search(
        r"esla|esing|esingiz|aytgan|degand|yozgan|tanlagan|edi\b|oxirgi gap|avvalgi gap|birinchi xabar",
        phrase,
    ):
        return ""
    keys = keywords(text)
    best = (0, "")
    for message in history:
        if message["role"] != "user":
            continue
        value = message["content"].removeprefix("[Shu xabarga javob berildi] ").strip()
        fact = re.split(r"[.!?\n]", value, 1)[0].strip()
        if (
            not fact
            or len(fact) > 160
            or "?" in value[: len(fact) + 1]
            or re.search(r"eslays|degandim|aytgandim|yozgandim", normalize(fact))
        ):
            continue
        if "birinchi xabar" in phrase or "boshida nima" in phrase:
            return f"«{fact}» deb yozgandingiz."
        score = len(keys & keywords(fact))
        if score and score >= best[0]:
            best = (score, fact)
    if best[0]:
        return f"«{best[1]}» degandingiz."
    return ""


def conversational(text):
    body = normalize(text)
    greeting = HELLO.match(body)
    if greeting:
        body = body[greeting.end() :].strip()
    if re.fullmatch(
        r"(?:bugun )?(?:yutdim|o'qishga kirdim|imtihondan o'tdim|uddaladim|g'olib bo'ldim)", body
    ):
        return "Tabriklayman! Juda yaxshi yangilik."
    if re.fullmatch(r"(?:juda )?(?:zo'r|ajoyib|qoyil|gap yo'q)", body):
        return "Menga ham yoqdi!"
    if body in {
        "xafa bo'ldim",
        "xafa bo'lyapman",
        "kayfiyatim yo'q",
        "siqildim",
        "yomonman",
        "charchadim",
        "juda charchadim",
    }:
        return "Nima bo‘ldi? Xohlasangiz, gaplashamiz."
    if body in {"nima qilyapsan", "nima qilyapsiz", "nima qilayapsan", "nima qivosan", "nima gaplar"}:
        return "Shu yerdaman. Sizda nima gaplar?"
    if body in {"sog'indim", "sizni sog'indim", "seni sog'indim"}:
        return "Buni eshitish yoqimli. Qalaysiz?"
    if re.fullmatch(
        r"(?:menga )?(?:telegram )?bot (?:kerak|qil|yoz|yasab ber|yaratib ber|yozib ber)", body
    ):
        return "Bot qanday ishni bajarishi kerak?"
    if re.fullmatch(
        r"(?:menga )?(?:bitta )?(?:sayt|veb sayt) (?:kerak|qil|tuzib ber|yaratib ber|yozib ber)", body
    ):
        return "Sayt nima uchun kerak? Masalan, savdo yoki xizmatlar uchunmi?"
    if re.fullmatch(r"(?:salom )?(?:qayerdasan|qayerdasiz|qattan|qattasan|qayerda)", body):
        return "Hozir qayerdaligini bilmayman."
    if re.fullmatch(r"(?:meni )?(?:eshityapsanmi|ko'ryapsanmi|o'qiyapsanmi|eshityapsizmi)", body):
        return "Xabaringizni ko‘ryapman, yozavering."
    if body in {"nima uchun", "nega", "nimaga", "nega unday", "tushunmadim"}:
        return "Qaysi gapimni tushuntiray?"
    return ""


# Non-model replies for private conversations. Only these bounded, structured values
# are kept. No Telegram text or previous answers are passed from here to a model.
LANGUAGES = {
    "ingliz": "Ingliz",
    "rus": "Rus",
    "nemis": "Nemis",
    "fransuz": "Fransuz",
    "turk": "Turk",
    "koreys": "Koreys",
    "yapon": "Yapon",
    "arab": "Arab",
    "xitoy": "Xitoy",
    "ispan": "Ispan",
    "o'zbek": "O‘zbek",
}
COLORS = {
    "qizil",
    "ko'k",
    "qora",
    "oq",
    "binafsha",
    "yashil",
    "sariq",
    "pushti",
    "moviy",
    "kulrang",
    "jigarrang",
    "havorang",
    "zangori",
    "to'q sariq",
}
DAYS = r"bugun|ertaga|indin|dushanba|seshanba|chorshanba|payshanba|juma|shanba|yakshanba"
TIME = re.compile(
    r"(?<![\d:])\b(?:soat\s+([01]?\d|2[0-3])(?::([0-5]\d))?|([01]?\d|2[0-3]):([0-5]\d))(?:da|ga)?\b(?!:)"
)
PROFILE = {
    "kasb": (r"\b(?:kasbingiz|kasbi nima|nima ish (?:qilasiz|qiladi)|kim bo'lib ishlay)", "Kasbi"),
    "ish vaqti": (r"\b(?:ish vaqt|ish soat|qachon ishlay|soat nech\w* ishlay)", "Ish vaqti"),
    "shahar": (
        r"\b(?:qayerdansiz|qaysi shahar(?:da|dan)siz|qaysi shaharda yashay|qayerda yashay)",
        "Shahri",
    ),
    "til": (r"\b(?:qaysi|qanday) til\w* (?:bilasiz|biladi|gaplash)", "Biladigan tillari"),
    "xizmat": (r"\b(?:qanday xizmat|qaysi xizmat|xizmatlaringiz|nima bilan shug'ullan)", "Xizmatlari"),
    "qiziqish": (r"\b(?:qiziqishlaringiz|hobbiyingiz|nimaga qiziqasiz)", "Qiziqishlari"),
}


def public_answers(body, profile):
    answers = []
    for key, (pattern, title) in PROFILE.items():
        if profile.get(key) and re.search(pattern, body):
            answers.append(f"{title} — {profile[key].rstrip('.')}.")
    return " ".join(answers)


def study_plan(language, minutes):
    if not minutes:
        return f"{language} tilini mashq qilish uchun kuniga necha daqiqa ajrata olasiz?"
    review = max(1, minutes // 4)
    new = minutes // 2
    practice = minutes - review - new
    return (
        f"{language} tili uchun {minutes} daqiqani uchga bo‘ling. "
        f"Avval {review} daqiqa kechagi so‘zlarni yoddan ayting. "
        f"Keyingi {new} daqiqada kundalik hayotdan bitta vaziyat tanlang va unga mos ikkita yangi iborani o‘rganing. "
        f"Qolgan {practice} daqiqada shu iboralar bilan kichik suhbat tuzib, ovoz chiqarib ayting."
    )


def local_details(text, chat, profile, remember=True):
    """Handle common follow-ups without an AI request, a permission prompt or a raw transcript."""
    s = normalize(text)
    greeting = HELLO.match(s)
    if greeting:
        s = s[greeting.end() :].strip()
    public = public_answers(s, profile)
    if public:
        return Turn(public, "profile")
    if chat.topic == "profile" and s in {"yana", "yana nima", "batafsil", "batafsilroq"}:
        return Turn("Ish vaqti, xizmatlari yoki kasbi haqida so‘ramoqchimisiz?", "profile")
    if len(text) > 1500:
        return Turn()
    facts = chat.active_preferences() if remember else {}
    updated = {}
    for sentence in re.split(r"[.!?,\n]+", text):
        line = normalize(sentence)
        line = re.sub(r"^(?:salom |yo'q |yoq |aslida |endi |eslab qol |eslab qoling )+", "", line)
        language = re.fullmatch(
            r"(?:men )?([a-z']+) (?:tili(?:ni|dan)? )?(?:o'rgan(?:yapman|ayapman|moqchiman|aman)|o'qiyapman)(?: reja tuz(?:ib ber)?)?",
            line,
        )
        if language and language[1] in LANGUAGES:
            updated["language"] = LANGUAGES[language[1]]
        color = re.fullmatch(
            r"(?:mening )?(?:sevimli|yoqtirgan) rangim ([a-z' ]{2,15})", line
        ) or re.fullmatch(
            r"(?:men |menga )?([a-z' ]{2,15}) (?:rangni (?:yoqtiraman|yaxshi ko'raman)|rang yoqadi)",
            line,
        )
        if color and color[1] in COLORS:
            updated["color"] = color[1].replace("'", "‘")
        minutes = re.fullmatch(
            r"(?:men )?(?:(?:har kuni|kuniga) )?(?:faqat )?(\d{1,3}) (?:daqiqa|minut)(?:m bor| vaqtim bor| ajrataman| ajrata olaman| bo'lsin)?",
            line,
        )
        if (
            minutes
            and 4 <= int(minutes[1]) <= 480
            and (chat.topic == "study" or updated.get("language"))
        ):
            updated["minutes"] = int(minutes[1])
    if updated.get("language") and updated["language"] != facts.get("language"):
        facts.pop("minutes", None)
        if remember:
            chat.preferences.pop("minutes", None)
    if remember:
        for key, value in updated.items():
            chat.preferences[key] = [value, time.time() + 7 * 86400]
    facts.update(updated)
    language = facts.get("language")
    minutes = facts.get("minutes")
    if s in {
        "men haqimda nima bilasiz",
        "men haqimda nima bilasan",
        "nimalarni eslab qolding",
        "nimalarni eslab qoldingiz",
        "nimalarni eslaysiz",
        "meni eslaysizmi",
        "meni eslaysanmi",
    }:
        saved = []
        if remember and chat.alias:
            saved.append(f"Sizni {chat.alias} deb chaqiraman.")
        if language:
            saved.append(f"{language} tilini o‘rganayotganingizni aytgandingiz.")
            if minutes:
                saved.append(f"Bunga kuniga {minutes} daqiqa ajratasiz.")
        if facts.get("color"):
            saved.append(f"Yoqtirgan rangingiz {facts['color']}.")
        if remember and chat.proposal:
            saved.append(f"Uchrashuv uchun {chat.proposal} deb taklif qilgandingiz.")
        return Turn(
            " ".join(saved) or "Bu suhbatda siz haqingizda eslab qolgan ma’lumotim yo‘q.", "recall"
        )
    if "color" in updated:
        return Turn(f"Demak, sevimli rangingiz {updated['color']} ekan.", "choice")
    if "rang" in s and re.search(
        r"qaysi rangni (?:yoqtiraman|yaxshi ko'raman|aytgan)|rangim (?:nima|qaysi|qanday)|rangimni esla",
        s,
    ):
        if facts.get("color"):
            return Turn(f"Sevimli rangingiz {facts['color']} deb aytgandingiz.", "choice")
        return Turn("Qaysi rangni yoqtirishingizni hali bilmayman.", "choice")
    if language and (
        re.search(r"qaysi til\w* (?:o'rgan(?!sam)|o'qi|ayt|tanla)", s)
        or re.search(r"(?:necha|qancha) (?:daqiqa|minut|vaqt) (?:ajrata|degand|aytgan)", s)
    ):
        suffix = f" Kuniga {minutes} daqiqa ajratishingizni ham aytgandingiz." if minutes else ""
        return Turn(f"{language} tilini aytgandingiz." + suffix, "study")
    if language and (
        updated
        or re.search(r"\b(?:dars reja|tilni qanday o'rgan)", s)
        or (chat.topic == "study" and "reja tuz" in s)
        or (
            chat.topic == "study"
            and s in {"qanday", "masalan", "batafsil", "qanday boshlayman", "davom et"}
        )
    ):
        if chat.topic == "study" and not updated and s in {"masalan", "davom et", "batafsil"}:
            return Turn(
                "Masalan, do‘konda xarid qilishni mashq qiling. Avval mahsulot narxini so‘rang, keyin sotuvchining javobini ham o‘zingiz ayting. Ertasi kuni yozuvga qaramasdan ikkala gapni takrorlang.",
                "study",
            )
        return Turn(study_plan(language, minutes), "study")
    if re.search(r"\b(?:qaysi tilni o'rgansam|qanday til o'rgansam)", s):
        return Turn(
            "Bu maqsadingizga bog‘liq. Dasturlash va xalqaro kurslar uchun ingliz tili foydali. Boshqa davlatda ishlash yoki o‘qishni rejalashtirsangiz, o‘sha yerda talab qilinadigan tildan boshlang.",
            "study",
        )
    if re.search(
        r"\b(?:soat nech\w*|qaysi vaqt\w*|vaqtni|uchrashuv\w*|qachon uchrash\w*)\b", s
    ) and re.search(r"degandim|taklif qilgan|aytgan|eslay|edi\b|esing", s):
        if remember and chat.proposal:
            return Turn(
                f"Siz {chat.proposal} deb taklif qilgandingiz. Uchrashuvni men tasdiqlay olmayman.",
                "meeting",
            )
        return Turn("Uchrashuv uchun avval aytgan vaqtingiz menda yo‘q. Qaysi vaqt qulay?", "meeting")
    meeting = re.search(r"\b(?:uchrash|ko'rishamiz|yig'ilish|majlis)", s)
    clock = next(reversed(list(TIME.finditer(text.casefold()))), None)
    if (meeting or chat.topic == "meeting") and re.search(
        r"\b(?:bekor qil\w*|bekor bo'ldi|uchrashmaymiz)\b", s
    ):
        if remember:
            chat.proposal = ""
        return Turn("Avvalgi vaqtni endi taklif sifatida hisobga olmayman.", "chat")
    if meeting or (chat.topic == "meeting" and clock):
        if clock:
            day = re.findall(rf"\b({DAYS})(?:ga| kuni)?\b", s)
            if not day and remember and not meeting:
                day = re.findall(rf"^({DAYS})\b", chat.proposal)
            h, m = int(clock[1] or clock[3]), int(clock[2] or clock[4] or 0)
            when = (day[-1] + " " if day else "") + f"soat {h:02d}:{m:02d}"
            if remember:
                chat.proposal = when
            return Turn(
                f"Taklifingizni tushundim, {when}. Bu vaqt mosligini faqat o‘zlari tasdiqlay oladi.",
                "meeting",
            )
        if remember:
            chat.proposal = ""
        return Turn(
            "Uchrashuv uchun qaysi kun va soat sizga qulay? Men u kishining nomidan tasdiqlay olmayman.",
            "meeting",
        )
    # Resolve several independent short calculations in a single message.
    pieces = [
        part.strip() for part in re.split(r"[?!\n;]+", text) if part.strip() and not simple_chat(part)
    ]
    if 1 <= len(pieces) <= 10:
        numbers = [calculate(piece) for piece in pieces]
        if all(numbers):
            if len(numbers) == 1:
                return Turn(numbers[0], "math")
            return Turn("\n".join(f"{i}. {n}" for i, n in enumerate(numbers, 1)), "math")
    return Turn()
