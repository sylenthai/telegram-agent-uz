"""Short conversational turns that do not need a remote model."""

from dataclasses import dataclass
import re
import heapq
from difflib import SequenceMatcher
import time
import unicodedata

from brain import basic, simple_chat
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

    def fresh(self, keep_alias=False):
        if time.monotonic() - self.touched > 1200:
            self.topic = ""
            self.last_answer = self.prev_answer = ""
            if not keep_alias:
                self.alias = ""
            self.last_file = None
        return self

    def advance(self, topic):
        self.topic = topic
        self.touched = time.monotonic()


def local_turn(text, name, previous, files, model_context=False):
    s = normalize(text)
    greet = HELLO.match(s)
    body = s[greet.end() :].strip() if greet else s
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
        return Turn(hello.strip(), "greeting")
    if CHECK.fullmatch(body):
        return Turn(hello + "Rahmat, o‘zingiz qalaysiz?", "how")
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
    keys = keywords(question)
    recall_start = bool(
        re.search(r"\b(?:birinchi|dastlab|boshida|avvaliga|ilk)\b", normalize(question))
    )
    recent = []
    ranked = []
    direct = first = owner = None
    remaining = budget
    for i, (mid, rid, ask, reply) in enumerate(entries):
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
    elif answer == "Buni aniq bilmayman.":
        variants = ["Aniq javobim yo‘q.", "Adashtirib qo‘ymay, buni bilmayman."]
    elif answer == "Tushundim. Qanday yordam kerak?":
        variants = ["Nima qilay?", "Qaysi joyini ko‘rib beray?"]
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
