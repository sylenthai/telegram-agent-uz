"""Short conversational turns that do not need a remote model."""

from dataclasses import dataclass
import re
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
    last_request: object = None
    last_offer: float = 0
    alias: str = ""

    def fresh(self):
        if time.monotonic() - self.touched > 1200:
            self.topic = ""
            self.last_file = self.last_request = None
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
        if previous == "permission":
            return Turn(
                "Savolingizni AI yordamida ko‘rib chiqishimga ruxsat so‘ragandim.", "permission"
            )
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
