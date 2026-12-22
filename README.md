# Telegram Agent UZ

Windows 10/11 va Python 3.12 uchun shaxsiy avtojavobchi. Telethon yordamida sizning akkauntingizdan javob beradi. Oddiy javoblarda emoji ishlatilmaydi, hazil yoki tabrikda ko‘pi bilan bitta emoji bo‘lishi mumkin. BotFather tokeni kerak emas.

## GPT-5.6 Luna bilan ishga tushirish

Avval eski agent oynasini yoping. LUNA.cmd ni oching. [OpenAI API Keys](https://platform.openai.com/api-keys) orqali yangi kalit yarating. Ochiq joyga yuborilgan kalitlarni bekor qiling. Kalitlarni faqat dastur so‘raganida mahalliy oynaga kiriting. Ular yozilayotganda ko‘rinmaydi.

1. Shaxsiy akkaunt uchun 1 ni tanlang. OpenAI kalitini kiriting. Birinchi kirishda [Telegram API](https://my.telegram.org/apps) dan api_id va api_hash, telefon, tasdiqlash kodi hamda 2FA yoqilgan bo‘lsa parol kerak. Saqlangan kontakt ismlari shu rejimda ishlaydi.
2. Alohida bot uchun 2 ni tanlang. OpenAI kaliti va [BotFather](https://t.me/BotFather) tokenini kiriting. Bu rejim faqat botga yuborilgan shaxsiy xabarlarni oladi. Kontaktlar ro‘yxatini ko‘rmaydi. Boshqa webhook ulangan bo‘lsa ishga tushmaydi.

Agent oddiy xabarlarga rozilik so‘rovini qo‘shmaydi. Kontaktlar va begona odamlardan kelgan shaxsiy xabarlar darhol qayta ishlanadi. AI yoqilgan chatlarda salomlashuv va qisqa savollar ham modelga boradi. Model bir xil javobni takrorlasa, agent bir marta boshqacha tushuntirishni so‘raydi. Soatiga ko‘pi bilan 60 ta model chaqiruvi bor, xarajat API egasiga tushadi. API ishlamasa, agent cheklangan mahalliy javoblar, suhbat mavzusi, sodda hisob va shu chatdan ma’lumot topish bilan ishlaydi. Railway logidagi `AI HTTP 429 insufficient_quota` xabarida [API balansi va limitlarini](https://platform.openai.com/settings/organization/billing/overview) tekshiring. Bir daqiqadan keyingi yangi so‘rovda agent yana urinadi.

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
- Oddiy yozishmalarda faollashtirish haqida eslatma chiqmaydi. /help yoki «AIni yoq» faqat so‘ralganda izoh beradi. Shu izohni belgilab «Ha» deb javob berish yoki unga bosh barmoq yuqoriga reaksiyasini qo‘yish AI’ni shu chat uchun yoqadi. Alohida yozilgan «Ha» sozlamani o‘zgartirmaydi. /off yoki «AIni o‘chir» AI’ni o‘chiradi. /stop avtojavoblarni to‘xtatadi. /start oddiy rejimni tiklaydi. [Telegram ma’lumotlardan foydalanish shartlari](https://telegram.org/tos/content-licensing) va [API qoidalari](https://core.telegram.org/api/terms)ni tekshiring. Tegishli foydalanuvchilarning aniq roziligi kerak. Bu o‘zi Telegram istisno berganini anglatmaydi.
- Eski Telegram tarixi yuklanmaydi. Mahalliy Windows rejimida model oxirgi uch juft xabarni tezkor xotiradan oladi. Railway xotirasi quyida tushuntirilgan. Maxfiy ma’lumot filtrlari barcha holatlarni ushlay olmaydi. AI ham xato qilishi mumkin.
- Shaxsiy akkauntdagi Luna ayrim hazil, minnatdorchilik va xushxabarlarga matn o‘rniga Telegram reaksiyasini qo‘yishi mumkin. Bir chatda ikki reaksiya orasida kamida 90 soniya bor. Savol, jiddiy mavzu va oddiy salomlashuvga reaksiya qo‘yilmaydi.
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

Har bir shaxsiy chat o‘z Telegram ID raqami bilan ajratiladi. Masalan, «Mening ismim Ra’no» yoki «Meni Ali deb chaqir» faqat shu chatda ishlaydi. Qisqa xotira sukut bo‘yicha so‘nggi mavzu va murojaat shaklini 20 daqiqagacha eslaydi. Railway’da kalit bo‘lsa bu ikki maydon shifrlangan holda qayta ishga tushirishdan keyin ham tiklanadi. Oddiy rejim diskka xabar matnini yozmaydi.

Railway’da xotira kaliti sozlangan bo‘lsa, yangi izoh orqali AI yoqilganda shu chatning 30 kunlik matn xotirasi ham yoqiladi. Eski chatlarda avvalgi 3 yoki 12 juftlik chegarasi saqlanadi. Ularda kengroq tarix uchun suhbatdosh /tarix yozib, izohga javob berishi mumkin. «Xotirani yoq» ilgari faollashtirilgan qisqa rejimda 12 juftlikni yoqadi.

30 kunlik tarixda har bir yangi matnli savol-javob alohida AES-GCM bilan shifrlanadi. Xabar raqamlari va vaqt qidiruv uchun saqlanadi. Agent oxirgi muloqotni, mavzuga eng yaqin eski gaplarni va belgilangan xabarni tanlaydi. Bir so‘rovga 18 000 belgigacha tarix qo‘shiladi. Fayllar, maxfiy deb topilgan xabarlar, reaksiyalar va egasining qo‘lda yozgan javoblari arxivga kirmaydi. Eski yozuvlar 30 kundan keyin qidiruvdan chiqariladi va navbatdagi tozalashda o‘chiriladi. «Xotirani tozala» yoki /forget shu chat xotirasini o‘chiradi. /off va /stop ham xotirani o‘chiradi. Telegramdagi asl yozishmalar o‘zgarmaydi.

## Javob uslubi va egasi haqidagi ochiq ma’lumotlar

30 kunlik xotira yoqilgan chatda egasining so‘nggi 12 ta qo‘lda yozgan xabaridan faqat qisqalik va senlash yoki sizlash belgilari olinadi. Matn ko‘chirilmaydi. Uslub boshqa kontaktga o‘tmaydi. Agent o‘zini egasining yordamchisi sifatida tanishtiradi, u kishining nomidan va’da bermaydi.

Quyidagi ixtiyoriy buyruqlarni faqat shaxsiy akkauntingizning **Saved Messages** chatiga yozing. Railway’da xotira kaliti kerak. Buyruqlarga alohida javob yuborilmaydi.

- `/uslub erkin` yozish uslubini tanlaydi. Boshqa qiymatlar `qisqa`, `samimiy`, `sokin`, `odatiy`.
- `/ommaviy kasb=Muhandis` shu ma’lumotni tegishli savolda AI va istalgan suhbatdoshga ulashishga ruxsat beradi. Faqat ommaviy ma’lumot kiriting. Maydonlar `kasb`, `ish vaqti`, `shahar`, `til`, `xizmat`, `qiziqish`.
- `/ommaviy kasb=` profil maydonini olib tashlaydi. `/profilni_tozala` egasining uslub sozlamasi va ochiq profilini o‘chiradi. Allaqachon yuborilgan javoblarni yoki alohida chat tarixini o‘chirmaydi.
