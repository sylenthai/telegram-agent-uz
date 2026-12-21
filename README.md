# Telegram Agent UZ

Windows 10/11 va Python 3.12 uchun shaxsiy avtojavobchi. Telethon yordamida sizning akkauntingizdan javob beradi. Oddiy javoblarda emoji ishlatilmaydi, hazil yoki tabrikda ko‘pi bilan bitta emoji bo‘lishi mumkin. BotFather tokeni kerak emas.

## GPT-5.6 Luna bilan ishga tushirish

Avval eski agent oynasini yoping. LUNA.cmd ni oching. [OpenAI API Keys](https://platform.openai.com/api-keys) orqali yangi kalit yarating. Ochiq joyga yuborilgan kalitlarni bekor qiling. Kalitlarni faqat dastur so‘raganida mahalliy oynaga kiriting. Ular yozilayotganda ko‘rinmaydi.

1. Shaxsiy akkaunt uchun 1 ni tanlang. OpenAI kalitini kiriting. Birinchi kirishda [Telegram API](https://my.telegram.org/apps) dan api_id va api_hash, telefon, tasdiqlash kodi hamda 2FA yoqilgan bo‘lsa parol kerak. Saqlangan kontakt ismlari shu rejimda ishlaydi.
2. Alohida bot uchun 2 ni tanlang. OpenAI kaliti va [BotFather](https://t.me/BotFather) tokenini kiriting. Bu rejim faqat botga yuborilgan shaxsiy xabarlarni oladi. Kontaktlar ro‘yxatini ko‘rmaydi. Boshqa webhook ulangan bo‘lsa ishga tushmaydi.

Oddiy salomlashuv, imkoniyatlar va aniqlashtirish savollariga agent qisqa javob beradi. AI kerak bo‘lganda ruxsat so‘raydi. Suhbatdosh ikki daqiqa ichida bevosita «Ha» desa yoki so‘rovga bosh barmoq yuqoriga reaksiyasini qo‘ysa, agent kutayotgan savolga javob beradi. Savolni takrorlash shart emas. Yangi xabar yoki qayta ishga tushirish avvalgi savolni bekor qiladi. Ruxsat saqlanadi, foydalanuvchi «AIni o‘chir» yoki /off bilan uni bekor qilishi mumkin. Xizmat bir soatda ko‘pi bilan 60 ta AI so‘rovini qabul qiladi. API xarajati sizning hisobingizga tushadi.

Kalitlar %LOCALAPPDATA%\TelegramAgentUZ\luna.bin faylida Windows DPAPI bilan himoyalanadi. LUNA.cmd ni qayta ochganda Y kalitlarni almashtiradi, N saqlanganini ishlatadi. LOGOUT.cmd faqat shaxsiy Telegram sessiyasidan chiqaradi. HTTP 401 bo‘lsa kalitni tekshiring, 403 yoki 404 bo‘lsa modelga kirishni tekshiring. Kalitlarni GitHub yoki chatga yozmang.

## Mahalliy Ollama bilan ishga tushirish

1. [Telegram API](https://my.telegram.org/apps) sahifasida API development tools orqali o‘z ilovangizning api_id va api_hash qiymatlarini oling. [Telegram yo‘riqnomasi](https://core.telegram.org/api/obtaining_api_id).
2. Ixtiyoriy mahalliy AI uchun AI-setup.cmd ni oching. U winget orqali Ollama dasturini o‘rnatadi va qwen3:4b modelini yuklaydi. Bir necha GB internet va disk kerak. Ollama ishlayotgan bo‘lishi kerak. AI bo‘lmasa ham oddiy javoblar ishlaydi.
3. START.cmd ni oching. GitHub nusxasida Python 3.12 va py launcher yoki uv kerak. API ID, API hash, xalqaro formatdagi telefon raqami, Telegram kodi va kerak bo‘lsa ikki bosqichli parolni faqat mahalliy oynaga kiriting. Yashirin kiritishda belgilar ko‘rinmaydi.
4. Kirishingiz bilan barcha yangi shaxsiy chatlarda avtojavob boshlanadi. Sinash uchun boshqa akkauntdan “Salom” yozing. AI tayyorligi oynada ko‘rinadi. Kompyuter, internet va agent oynasi faol qolishi kerak.
5. Ctrl+C agentni to‘xtatadi. LOGOUT.cmd mahalliy sessiyani Telegramdan chiqaradi. Zarur bo‘lsa Telegram → Settings → Devices ichida Telegram Agent UZ sessiyasini tugating.

## Ishlash tartibi

- Telegramdagi saqlangan ismga qarab “Onajon”, “Dadajon”, “Ustoz” yoki “Ali aka” kabi murojaatlar tanlanadi. Begona profil ismiga ishonilmaydi. Murojaat qoidalarini brain.py ichida o‘zgartirish mumkin.
- Oddiy rejim salomlashish, rahmat, qo‘ng‘iroq, uchrashuv va narx kabi mavzularga andoza bilan javob beradi. Qisqa davomiy savollar o‘sha kontaktning so‘nggi mavzusiga bog‘lanadi. Mahalliy rejim ovoz va fayllarni tahlil qilmaydi.
- AI mavjud bo‘lsa suhbatdoshga avval tushuntirish yuboriladi. U tushuntirishga bevosita «Ha» deb javob bersa, keyingi oddiy matnlar mahalliy modelga beriladi. «AIni o‘chir» yoki /off AI ni o‘chiradi. /stop avtomatik javoblarni to‘xtatadi. /start qayta yoqadi. /help izoh beradi. [Telegram ma’lumotlardan foydalanish shartlari](https://telegram.org/tos/content-licensing)ga rioya qiling.
- AI suhbatning oxirgi 3 juft xabarini tezkor xotirada saqlaydi. Qo‘lda javob yoki qayta ishga tushirish tarixni tozalaydi. «AIni o‘chir», /off va /stop rozilikni ham bekor qiladi. Oldingi yozishmalar yuklanmaydi. Maxfiy matnlarni aniqlash filtri barcha holatlarni ushlay olmaydi. AI xato qilishi mumkin.
- Guruh, kanal, bot va Telegramning 777000 xizmat chatiga javob berilmaydi. 90 soniyadan eski xabarlar tashlab ketiladi. Ketma-ket kelgan 4 tagacha oddiy matn bitta javob uchun birlashtiriladi. Ism bilan murojaat har 30 daqiqada ko‘pi bilan bir marta ishlatiladi. Siz javob bergan xabarga tayyorlanayotgan javob bekor qilinadi. Navbatdagi shaxsiy xabarga kontaktda bor-yo‘qligidan qat’i nazar darhol ishlov beriladi. Limit daqiqada bitta chatga 15 ta, jami 60 ta javob. AI band yoki javobsiz bo‘lsa oddiy rejim ishlaydi.
- API kalitlari, sessiya va chat sozlamalari %LOCALAPPDATA%\TelegramAgentUZ papkasida Windows DPAPI bilan shifrlanadi. Shu Windows foydalanuvchisi nomidan ishlaydigan dasturlar ularni o‘qishi mumkin. Papkani ulashmang. Telegram kodi va 2FA paroli saqlanmaydi. Git uchun faqat belgilangan fayllar ochiq. GitHub agentni ishlatmaydi.

## Tekshiruv

PowerShell ichida `.\.venv\Scripts\python.exe -m unittest -v` buyrug‘ini bajaring. Testlar haqiqiy Telegramga xabar yubormaydi.

## Windows fon rejimi

Python kutubxonalari o‘rnatilgach PowerShell orqali bir marta `.\install.ps1` ni ishga tushiring. CONTROL.cmd orqali 1 ni tanlang va kalitlarni mahalliy oynaga kiriting. Fon rejimi shaxsiy Telegram + Luna uchun. CONTROL.cmd dagi 2 pauza qiladi, 3 qayta yoqadi. Sozlashdan keyin LUNA.cmd ni alohida ochish shart emas. Sessiyadan chiqish uchun avval pauza qiling, keyin LOGOUT.cmd ni oching.

Windows hisobingizga kirganingizda TelegramAgentUZ-Luna vazifasi boshlanadi. Uzilishda agent qayta urinadi. Rozilik shu chat va xizmat uchun qayta ishga tushirilganda ham saqlanadi. Elektrga ulanganda faqat agent ishlayotganda avtomatik uyqu vaqtincha cheklanadi. Kompyuter o‘chirilsa, qopqoq yopilib uyquga o‘tsa yoki Windows hisobidan chiqilsa javoblar to‘xtaydi. Tarmoq uzilganda barcha xabarlarni qayta ishlash kafolatlanmaydi. Haqiqiy uzluksiz xizmat uchun doim yoqilgan server zarur.

## Railway • shaxsiy akkaunt

1. Faqat o‘zingiz boshqaradigan Railway loyihasida Dockerfile orqali bitta xizmat yarating. Unga /data manzilida doimiy disk ulang. Bitta nusxa ishlating, Serverless uyqu rejimini o‘chiring. Ochiq domen kerak emas.
2. Railway CLI ga mahalliy kompyuterda kiring. Loyihaning o‘zida Windows Python muhitidan `python railway_setup.py PROJECT_ID SERVICE_ID ENVIRONMENT_ID` ni ishga tushiring. Uchta ID ni Railway loyihangizdan oling. Faqat o‘zingiz ishonadigan xizmatga ruxsat bering. Mahalliy agent faol bo‘lsa avval CONTROL.cmd orqali pauza qiling.
3. Yangi OpenAI kaliti va Telegram API ma’lumotlarini mahalliy oynada kiriting. Telegram kodi va 2FA paroli Railway ga yuborilmaydi. AGENT_CONFIG maxfiy o‘zgaruvchisi Telegram akkauntiga kirish imkonini beruvchi sessiya, api_id, api_hash va OpenAI kalitini saqlaydi. Uni kodga, GitHub yoki chatga yozmang. Loyiha va deploy huquqini boshqalarga bermang.
4. Railway logida WAITING sozlama kutilayotganini, READY Telegramga ulanganini bildiradi. /data papkasida chat identifikatorlari va avtojavob sozlamalari saqlanadi. Doimiy xotira yoqilmagan bo‘lsa, xabar tarixi faqat tezkor xotirada qoladi. Telegram → Settings → Devices orqali Agent UZ Railway sessiyasini bekor qilish mumkin. Tarif, kredit va internet uzluksiz ishlashga ta’sir qiladi.


## Shaxsiy Telegram + Luna uchun fayl tahlili

JPEG, PNG, PDF, UTF-8 TXT yoki CSV fayliga izoh qilib savol yozing. Yoki fayl yuborilganidan so‘ng 5 daqiqa ichida shu chatda «Tahlil qil» deb yozing. Masalan, «Bu jadvalni tahlil qiling». Oldingi faqat matnli ruxsat faylga tatbiq etilmaydi. Faylni yuklab olishdan oldin tahlilga ruxsat tekshiriladi. Ruxsatni bekor qilish uchun «AIni o‘chir» deb yozing. Reaksiya ishlamasa /help yuborib, yangi bildirishnomani belgilab «Ha» deb javob bering.

Limit fayl uchun 4 MiB, TXT va CSV uchun 32 000 bayt. Soatiga bir chat uchun 5, jami 20 ta tahlil urinishi. Fayl mazmuni OpenAI xizmatiga yuboriladi. Agent uni diskka yoki suhbat tarixiga yozmaydi. Tekshiruvlar barcha zararli yoki maxfiy mazmunni aniqlay olmaydi. Shaxsiy hujjatlar, parollar va bank ma’lumotlarini yubormang.


## Agentning ismi va xotirasi

Railway muhitidagi AGENT_OWNER yordamchi kimga tegishli ekanini belgilaydi. Ushbu ism suhbatdoshlarga ko‘rinadi. Model va xizmat nomlarini javoblardan cheklash uchun so‘rovga ham, chiquvchi matnga ham filtr qo‘llanadi. Ochiq manba kodida texnik tafsilotlar mavjud.

AGENT_MEMORY_KEY uchun alohida 32 baytli tasodifiy kalitni 64 ta o‘n oltilik belgi ko‘rinishida Railway Variables orqali kiriting. Kalitni repozitoriyga joylamang. Uni almashtirish eski yozuvlarni o‘qib bo‘lmaydigan qiladi.

Har bir shaxsiy chat o‘z Telegram ID raqami bilan ajratiladi. «Meni Ali deb chaqir» kabi murojaat tanlovi boshqa suhbatlarga o‘tmaydi. Tezkor mavzu xotirasi 20 daqiqa saqlanadi. Qayta ishlash uchun ruxsat kutilayotgan so‘rov faqat tezkor xotirada 2 daqiqagacha turadi.

Railway’da «Xotirani yoq» deyilsa, shu chatning keyingi 12 juft AI matnli savol-javobi va tanlangan murojaat shakli AES-GCM yordamida shifrlanib saqlanadi. Avvalgi versiyada saqlangan xotira uchun 3 juftlik chegarasi «Xotirani yoq» deb qayta so‘ralmaguncha saqlanadi. Har safar modelga joriy savoldan tashqari ko‘pi bilan 3 juftlik yuboriladi. Ikki eng yangi juftlik yoniga avvalgi mavzulardan savolga mos keladigani tanlanadi. Fayllar diskka yozilmaydi.

«Xotirani tozala», /off yoki /stop saqlangan kontekstni o‘chiradi. Telegramdagi asl yozishmalar o‘zgarmaydi. 30 kun yangilanmagan yozuvlar ishga tushishda va har soatda tozalanadi. Server boshqaruviga kirish huquqini faqat ishonchli shaxslarga bering.
