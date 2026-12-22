# Telegram Agent UZ

Windows 10/11 va Python 3.12 uchun shaxsiy avtojavobchi. Telethon yordamida sizning akkauntingizdan javob beradi. Oddiy javoblarda emoji ishlatilmaydi, hazil yoki tabrikda ko‘pi bilan bitta emoji bo‘lishi mumkin. BotFather tokeni kerak emas.

## DeepSeek Flash bilan ishga tushirish

Avval eski agent oynasini yoping. FLASH.cmd ni oching. [DeepSeek API Keys](https://platform.deepseek.com/api_keys) orqali yangi kalit yarating. Ochiq joyga yuborilgan kalitlarni bekor qiling. Kalitlarni faqat dastur so‘raganida mahalliy oynaga kiriting. Ular yozilayotganda ko‘rinmaydi.

1. Shaxsiy akkaunt uchun 1 ni tanlang. DeepSeek kalitini kiriting. Birinchi kirishda [Telegram API](https://my.telegram.org/apps) dan api_id va api_hash, telefon, tasdiqlash kodi hamda 2FA yoqilgan bo‘lsa parol kerak. Saqlangan kontakt ismlari shu rejimda ishlaydi.
2. Alohida bot uchun 2 ni tanlang. DeepSeek kaliti va [BotFather](https://t.me/BotFather) tokenini kiriting. Bu rejim faqat botga yuborilgan shaxsiy xabarlarni oladi. Kontaktlar ro‘yxatini ko‘rmaydi. Boshqa webhook ulangan bo‘lsa ishga tushmaydi.

Agent oddiy xabarlarda ruxsat so‘ramaydi. AI yoqilgan suhbatda matn va rasm uchun [DeepSeek Flash](https://api-docs.deepseek.com/quick_start/pricing) ishlatiladi. API modeli `deepseek-flash`. Tez javob uchun fikrlash rejimi o‘chirilgan. API pullik. Soatiga 60 tagacha asosiy chaqiruv bor.

Agar asosiy model javob bermasa, xizmat xatosi yoki limit bo‘lsa, to‘liq rejimda qo‘shimcha `GROQ_API_KEY` sozlangan taqdirda Groq’dagi Qwen modeli ishlatiladi. U [bepul tarifga](https://console.groq.com/docs/rate-limits) ega. Bu xizmatga yuborilgan ma’lumotlar [Groq qoidalari](https://console.groq.com/docs/your-data)ga bo‘ysunadi. Zaxira kalit majburiy emas. Ikkala xizmat mavjud bo‘lmasa agent shu chat xotirasi, sodda hisob, mahalliy matn ajratish va qisqa javoblardan foydalanadi. Model qayta ishlay boshlagach, yangi so‘rovlar asosiy modelga qaytadi.

Kalitlar %LOCALAPPDATA%\TelegramAgentUZ\deepseek.bin faylida Windows DPAPI bilan himoyalanadi. FLASH.cmd ni qayta ochganda Y kalitlarni almashtiradi, N saqlanganini ishlatadi. LOGOUT.cmd faqat shaxsiy Telegram sessiyasidan chiqaradi. HTTP 401 bo‘lsa kalitni tekshiring, 403 yoki 404 bo‘lsa modelga kirishni tekshiring. Kalitlarni GitHub yoki chatga yozmang.

## Mahalliy Ollama bilan ishga tushirish

1. [Telegram API](https://my.telegram.org/apps) sahifasida API development tools orqali o‘z ilovangizning api_id va api_hash qiymatlarini oling. [Telegram yo‘riqnomasi](https://core.telegram.org/api/obtaining_api_id).
2. Ixtiyoriy mahalliy AI uchun AI-setup.cmd ni oching. U winget orqali Ollama dasturini o‘rnatadi va qwen3:4b modelini yuklaydi. Bir necha GB internet va disk kerak. Ollama ishlayotgan bo‘lishi kerak. AI bo‘lmasa ham oddiy javoblar ishlaydi.
3. START.cmd ni oching. GitHub nusxasida Python 3.12 va py launcher yoki uv kerak. API ID, API hash, xalqaro formatdagi telefon raqami, Telegram kodi va kerak bo‘lsa ikki bosqichli parolni faqat mahalliy oynaga kiriting. Yashirin kiritishda belgilar ko‘rinmaydi.
4. Kirishingiz bilan barcha yangi shaxsiy chatlarda avtojavob boshlanadi. Sinash uchun boshqa akkauntdan “Salom” yozing. AI tayyorligi oynada ko‘rinadi. Kompyuter, internet va agent oynasi faol qolishi kerak.
5. Ctrl+C agentni to‘xtatadi. LOGOUT.cmd mahalliy sessiyani Telegramdan chiqaradi. Zarur bo‘lsa Telegram → Settings → Devices ichida Telegram Agent UZ sessiyasini tugating.

## Ishlash tartibi

- Telegramdagi saqlangan ismga qarab “Onajon”, “Dadajon”, “Ustoz” yoki “Ali aka” kabi murojaatlar tanlanadi. Begona profil ismiga ishonilmaydi. Murojaat qoidalarini brain.py ichida o‘zgartirish mumkin.
- Oddiy rejim salomlashish, rahmat, qo‘ng‘iroq, uchrashuv va narx kabi mavzularga andoza bilan javob beradi. Qisqa davomiy savollar o‘sha kontaktning so‘nggi mavzusiga bog‘lanadi. Mahalliy rejim ovoz va fayllarni tahlil qilmaydi.
- Oddiy yozishmalarda faollashtirish haqida eslatma chiqmaydi. /help yoki «AIni yoq» faqat so‘ralganda izoh beradi. Shu izohni belgilab «Ha» deb javob berish yoki unga bosh barmoq yuqoriga reaksiyasini qo‘yish AI’ni shu chat uchun yoqadi. Alohida yozilgan «Ha» sozlamani o‘zgartirmaydi. /off yoki «AIni o‘chir» AI’ni o‘chiradi. /stop avtojavoblarni to‘xtatadi. /start to‘xtagan chatni oddiy rejimda davom ettiradi. Faol chatga /start yuborish uning xotirasini o‘chirmaydi. [Telegram ma’lumotlardan foydalanish shartlari](https://telegram.org/tos/content-licensing) va [API qoidalari](https://core.telegram.org/api/terms)ni tekshiring. Tegishli foydalanuvchilarning aniq roziligi kerak. Bu o‘zi Telegram istisno berganini anglatmaydi.
- Eski Telegram tarixi yuklanmaydi. Windows rejimida suhbat tarixi vaqtinchalik. Railway xotirasi quyida tushuntirilgan. Maxfiy ma’lumot filtrlari barcha holatlarni ushlay olmaydi. AI ham xato qilishi mumkin.
- Shaxsiy akkauntdagi agent ayrim hazil, minnatdorchilik va xushxabarlarga matn o‘rniga Telegram reaksiyasini qo‘yishi mumkin. Bir chatda ikki reaksiya orasida kamida 90 soniya bor. Savol, jiddiy mavzu va oddiy salomlashuvga reaksiya qo‘yilmaydi.
- Guruh, kanal, bot va Telegramning 777000 xizmat chatiga javob berilmaydi. 90 soniyadan eski xabarlar tashlab ketiladi. DeepSeek so‘rovi boshlanishidan oldin 140 millisoniya ichida ketma-ket kelgan oddiy matnlar 24 000 belgi doirasida bitta javob uchun birlashtiriladi. Agent qayta ulanganida yaqinda javob berilgan xabarlarni takroran qayta ishlamaslik uchun chat va oxirgi xabar raqamidan foydalanadi. Ism bilan murojaat har 30 daqiqada ko‘pi bilan bir marta ishlatiladi. Siz javob bergan xabarga tayyorlanayotgan javob bekor qilinadi. Navbatdagi shaxsiy xabarga kontaktda bor-yo‘qligidan qat’i nazar darhol ishlov beriladi. Limit daqiqada bitta chatga 15 ta, jami 60 ta javob. AI band yoki javobsiz bo‘lsa oddiy rejim ishlaydi.
- API kalitlari, sessiya va chat sozlamalari %LOCALAPPDATA%\TelegramAgentUZ papkasida Windows DPAPI bilan shifrlanadi. Shu Windows foydalanuvchisi nomidan ishlaydigan dasturlar ularni o‘qishi mumkin. Papkani ulashmang. Telegram kodi va 2FA paroli saqlanmaydi. Git uchun faqat belgilangan fayllar ochiq. GitHub agentni ishlatmaydi.

## Tekshiruv

PowerShell ichida `.\.venv\Scripts\python.exe -m unittest -v` buyrug‘ini bajaring. Testlar haqiqiy Telegramga xabar yubormaydi. Docker ham har safar yangi versiyani tayyorlashda test_reliability.py tekshiruvlarini Linux ichida bajaradi. Sinovlardan biri o‘tmasa, yangi versiya ishga tushmaydi.

## Windows fon rejimi

Python kutubxonalari o‘rnatilgach PowerShell orqali bir marta `.\install.ps1` ni ishga tushiring. CONTROL.cmd orqali 1 ni tanlang va kalitlarni mahalliy oynaga kiriting. Fon rejimi shaxsiy Telegram + DeepSeek Flash uchun. CONTROL.cmd dagi 2 pauza qiladi, 3 qayta yoqadi. Sozlashdan keyin FLASH.cmd ni alohida ochish shart emas. Sessiyadan chiqish uchun avval pauza qiling, keyin LOGOUT.cmd ni oching.

Windows hisobingizga kirganingizda TelegramAgentUZ-Luna vazifasi boshlanadi. Uzilishda agent qayta urinadi. Rozilik shu chat va xizmat uchun qayta ishga tushirilganda ham saqlanadi. Elektrga ulanganda faqat agent ishlayotganda avtomatik uyqu vaqtincha cheklanadi. Kompyuter o‘chirilsa, qopqoq yopilib uyquga o‘tsa yoki Windows hisobidan chiqilsa javoblar to‘xtaydi. Tarmoq uzilganda barcha xabarlarni qayta ishlash kafolatlanmaydi. Haqiqiy uzluksiz xizmat uchun doim yoqilgan server zarur.

## Railway • shaxsiy akkaunt

1. Faqat o‘zingiz boshqaradigan Railway loyihasida Dockerfile orqali bitta xizmat yarating. Unga /data manzilida doimiy disk ulang. Bitta nusxa ishlating, Serverless uyqu rejimini o‘chiring. Ochiq domen kerak emas.
2. Railway CLI ga mahalliy kompyuterda kiring. Loyihaning o‘zida Windows Python muhitidan `python railway_setup.py PROJECT_ID SERVICE_ID ENVIRONMENT_ID` ni ishga tushiring. Uchta ID ni Railway loyihangizdan oling. Faqat o‘zingiz ishonadigan xizmatga ruxsat bering. Mahalliy agent faol bo‘lsa avval CONTROL.cmd orqali pauza qiling.
3. Telegram API ma’lumotlarini mahalliy oynada kiriting. Railway Variables ichida alohida `DEEPSEEK_API_KEY` yarating. Telegram kodi va 2FA paroli Railway ga yuborilmaydi. AGENT_CONFIG maxfiy o‘zgaruvchisi Telegram akkauntiga kirish imkonini beruvchi sessiya, api_id va api_hash qiymatlarini saqlaydi. Uni kodga, GitHub yoki chatga yozmang. Loyiha va deploy huquqini boshqalarga bermang.
4. Railway logida WAITING sozlama kutilayotganini, READY Telegramga ulanganini bildiradi. /data papkasida chat identifikatorlari va avtojavob sozlamalari saqlanadi. Logda `Flash key pending` bo‘lsa asosiy kalit hali kiritilmagan. `Flash configured` kalit mavjudligini bildiradi. HTTP 401 kalit xatosi, 402 balans yetishmasligi, 429 esa limit bo‘lishi mumkin. Telegram → Settings → Devices orqali Agent UZ Railway sessiyasini bekor qilish mumkin. Tarif, kredit va internet uzluksiz ishlashga ta’sir qiladi.


## Shaxsiy Telegram + DeepSeek Flash uchun fayl tahlili

To‘liq rejimda yangi JPEG, PNG, matnli PDF, UTF-8 TXT va CSV izohsiz ham tahlil qilinadi. Avvalgi, faqat so‘ralganda tahlil qilishga ruxsat berilgan chatlarda izoh bilan savol bering yoki fayldan keyin 5 daqiqa ichida «Tahlil qil» deb yozing. Bir martalik, himoyalangan va yo‘naltirilgan fayllar olinmaydi. Agent eski fayllarni Telegramdan yig‘maydi.

Rasmlar hajmi va formati tekshiriladi. Ko‘pi bilan 16 million pikselli bir kadrli JPEG yoki PNG fayli qabul qilinadi. Tashqi tahlil uchun EXIF va joylashuv ma’lumotlarisiz, uzun tomoni ko‘pi bilan 2500 piksel bo‘lgan nusxa tayyorlanadi. Railway’da Tesseract aniqlagan matnda maxfiy ma’lumot topilsa, fayl AI xizmatiga yuborilmaydi. Rasmdagi barcha sirlar aniqlanishiga kafolat yo‘q.

Limit faylga 4 MiB, TXT va CSV uchun 32 000 bayt. Soatiga bir chat uchun 5, jami 20 ta tahlil urinishi. Serverda PDF matni dastlabki 15 sahifadan ajratiladi. Model ishlamasa rasmdagi matn uchun Tesseract ishlatiladi. Natija doim ham aniq emas. Fayl diskka yoki xotiraga yozilmaydi. Maxfiy hujjatlarni yubormang.

## Agentning ismi va xotirasi

Railway muhitidagi AGENT_OWNER yordamchi kimga tegishli ekanini belgilaydi. Ushbu ism suhbatdoshlarga ko‘rinadi. Model va xizmat nomlarini javoblardan cheklash uchun so‘rovga ham, chiquvchi matnga ham filtr qo‘llanadi. Ochiq manba kodida texnik tafsilotlar mavjud.

Railway’da xotira yoqilganda chat sozlamalari ham akkaunt bo‘yicha ajratilib shifrlanadi. Eski sozlamalar o‘tkazilganda yangi nusxa qayta o‘qib tekshiriladi. Kalit topilmasa, agent shifrlangan sozlamalarni bo‘sh sozlama bilan almashtirmaydi. Diskni boshqa akkauntga ulashdan oldin dastlabki ko‘chirishni asl akkauntda yakunlang.

AGENT_MEMORY_KEY uchun alohida 32 baytli tasodifiy kalitni 64 ta o‘n oltilik belgi ko‘rinishida Railway Variables orqali kiriting. Kalitni repozitoriyga joylamang. Uni almashtirish eski yozuvlarni o‘qib bo‘lmaydigan qiladi.

Har bir shaxsiy chat o‘z Telegram ID raqami bilan ajratiladi. Masalan, «Mening ismim Ra’no» yoki «Meni Ali deb chaqir» faqat shu chatda ishlaydi. Oddiy rejim kontakt va notanish suhbatdosh uchun birinchi xabardan avtomatik ishlaydi. Alohida buyruq yoki rozilik savoli yo‘q. So‘nggi mavzu, murojaat shakli va taklif qilingan uchrashuv vaqti 20 daqiqa harakatsizlikdan so‘ng unutiladi. Uchrashuv vaqti faqat taklif sifatida ko‘riladi.

Oddiy rejimda suhbatdosh aytgan ayrim ma’lumotlar (o‘rganayotgan tili, kunlik mashq daqiqalari va yoqtirgan rangi) 7 kungacha esda turadi. «Men haqimda nima bilasiz?» deb tekshirish mumkin. Railway’da xotira kaliti bo‘lsa, bu maydonlar shifrlangan holda qayta ishga tushirishdan keyin ham tiklanadi. Oddiy rejim xabar matnlarini diskka yozmaydi va bu ma’lumotlarni AI xizmatiga uzatmaydi. Savollarga mahalliy qoidalar, hisob-kitoblar va egasi alohida ommaviy deb belgilagan profil maydonlari orqali javob beradi. Har qanday savolga batafsil javob bera olmaydi.

Railway’da yangi to‘liq rejimni shu chatdagi suhbatdosh /tarix yoki /avto orqali ochadi. Yangi suhbatdosh /help orqali ham ochishi mumkin. Faqat izohga bevosita «Ha» javobi yoki unga tegishli reaksiya rejimni yoqadi. Oddiy suhbatda izoh takrorlanmaydi. Avvalgi torroq ruxsat avtomatik kengaytirilmaydi.

To‘liq rejimda yoqilgan vaqtdan keyingi oddiy matnlar, jumladan egasining shu chatga qo‘lda yozgan javoblari, Telegram ID bo‘yicha ajratilib AES-GCM bilan shifrlanadi. Xabarlar soni yoki 30 kunlik chegara yangi matnlarga tatbiq etilmaydi. Xotira o‘chirilguncha va diskda joy bor ekan, tarix saqlanadi. Xabar raqamlari va vaqt qidiruv uchun saqlanadi. Agent butun arxivdan oxirgi xabarlar, savolga aloqador eski gaplar va belgilangan xabarni tanlaydi. Modelga bitta so‘rovda 24 000 belgigacha kontekst beriladi. Zaxira xizmat hajmi kichikroq. Bu har bir fakt topilishini kafolatlamaydi. Maxfiy deb topilgan matnlar, fayllar va buyruqlar arxivga kirmaydi. Avvalgi 30 kunlik yozuvlar o‘z muddati bilan o‘chiriladi.

«Xotirani tozala» yoki /forget shu chat xotirasini o‘chiradi. /off va /stop ham xotirani o‘chiradi. Telegramdagi asl yozishmalar o‘zgarmaydi. Telegramdan xabarni o‘chirish agentdagi nusxani o‘chirmaydi.

## Egasi bilan shaxsiy suhbat

**Saqlangan xabarlar** (Saved Messages) ichida «Agent, bug‘lanish va qaynashning farqini ikkita misolda tushuntir» yoki «Yordamchi, ...» deb yozing. Shu seansda agent javobini belgilab javob yozsangiz, murojaatni takrorlash shart emas. Oddiy qaydlar, boshqa joydan ulashilgan xabarlar va maxfiy deb topilgan matnlar modelga yuborilmaydi. Agentga atalgan savollar AI xizmatiga yuboriladi. Railway’da xotira sozlangan bo‘lsa, shaxsiy suhbat boshqa chatlardan alohida shifrlanadi. «Agent, xotirani tozala» faqat shaxsiy savol-javoblar xotirasini o‘chiradi.

## Javob uslubi va egasi haqidagi ochiq ma’lumotlar

AI yoqilgan suhbatda agent savolning barcha qismlariga javob berishga va oxirgi tuzatishni hisobga olishga harakat qiladi. Izohli savollarda odatda 4–7 ta gap, batafsil so‘ralganda misollar va amaliy qadamlar bilan bir necha xatboshi yozadi. «Qisqacha» deb so‘rash mumkin. Salomlashuv va sodda javoblar qisqa qoladi. Javob chala yoki takroriy ko‘rinsa, agent uni bir marta qayta so‘rashi mumkin.

Kengaytirilgan xotira yoqilgan chatda egasining so‘nggi 12 ta qo‘lda yozgan xabaridan faqat senlash yoki sizlash belgilari olinadi. Uslub sozlamasida matn saqlanmaydi. Uslub boshqa kontaktga o‘tmaydi. Agent o‘zini egasining yordamchisi sifatida tanishtiradi, u kishining nomidan va’da bermaydi.

Quyidagi ixtiyoriy buyruqlarni faqat shaxsiy akkauntingizning **Saved Messages** chatiga yozing. Railway’da xotira kaliti kerak. Buyruqlarga alohida javob yuborilmaydi.

- `/uslub erkin` yozish uslubini tanlaydi. Boshqa qiymatlar `batafsil`, `qisqa`, `samimiy`, `sokin`, `odatiy`.
- `/ommaviy kasb=Muhandis` shu ma’lumotni tegishli savolda AI va istalgan suhbatdoshga ulashishga ruxsat beradi. Faqat ommaviy ma’lumot kiriting. Maydonlar `kasb`, `ish vaqti`, `shahar`, `til`, `xizmat`, `qiziqish`.
- `/ommaviy kasb=` profil maydonini olib tashlaydi. `/profilni_tozala` egasining uslub sozlamasi va ochiq profilini o‘chiradi. Allaqachon yuborilgan javoblarni yoki alohida chat tarixini o‘chirmaydi.
