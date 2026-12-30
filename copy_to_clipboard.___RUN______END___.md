# Rahnamaye Robat

Ye robat-e sade baraye Termux ke clipboard ro mikhone,
dastoorat-e dakhel-e block ro ejra mikone,
va khorooji ro be clipboard bar migardoone.

## In robat chi kar mikone?
- Har 0.3 saniye clipboard ro check mikone
- Block bein <<<RUN>>> va <<<END>>> peyda mikone
- Dastoor ro dar bash ejra mikone
- Khorooji ro be clipboard bar migardoone
- Dastoor-e tekrari dobare ejra nemishe
- Khorooji-e tekrari dobare copy nemishe
- Dastoorat-e khatarnak block mishan
- Timeout 120 saniye
- Avvalin bar: rahnama
- Har 10 bar: khorooji + rahnama

## Pish-niyazha
- Termux
- termux-api
- Python 3

Nasb:
pkg install termux-api python

## Ejra
cd ~/projects/<robot_name>
python <robot_name>.py

## Nahve estefade
<<<RUN>>>
echo "salam"
date
<<<END>>>

## Mesal-haye ghalat
- Chand block hamzaman
- Naboodan-e <<<END>>>

## File-haye vaziat
In file-ha dar ~ ذخیره mishan va jozve pooshe project nistan:
- ~/.ctc_last_cmd
- ~/.ctc_last_out
- ~/.ctc_first_run

## Sakhtar-e pooshe
Toye ~/projects/ ye pooshe hamnam-e robat besaz.
Toye oon pooshe faghat 2 file negah dar:
- File-e code khalet, hamnam-e robat (pasvand .py)
- File-e tozihat, hamnam-e robat (pasvand .md)

Hich file-e ezafe-i toye pooshe project nabashe.

Baraye sakht-e file-e tozihat az dastoor-e nano estefade kon:
nano <robot_name>.md
(choon Paste chand-khatti dar terminal be ham mirizad)
---

# راهنمای ربات (فارسی)

رباتی ساده برای Termux که کلیپ‌بورد را می‌خواند،
دستورات داخل بلوک مشخص را اجرا می‌کند،
و خروجی را به کلیپ‌بورد برمی‌گرداند.

## این ربات چه کار می‌کند؟
- هر ۰.۳ ثانیه کلیپ‌بورد را بررسی می‌کند
- بلوک بین <<<RUN>>> و <<<END>>> را پیدا می‌کند
- دستور را در bash اجرا می‌کند
- خروجی را به کلیپ‌بورد برمی‌گرداند
- دستور تکراری دوباره اجرا نمی‌شود
- خروجی تکراری دوباره کپی نمی‌شود
- دستورات خطرناک مسدود می‌شوند
- timeout هر دستور ۱۲۰ ثانیه است
- در اولین اجرا: راهنما
- هر ۱۰ بار: خروجی + راهنما

## پیش‌نیازها
- Termux
- termux-api
- Python 3

نصب:
pkg install termux-api python

## اجرا
برو توی پوشه پروژه و فایل کد خالص را با python اجرا کن.

## نحوه استفاده
<<<RUN>>>
echo "سلام"
date
<<<END>>>

## مثال‌های غلط
- چند بلوک همزمان
- نبودن <<<END>>>

## فایل‌های وضعیت
این فایل‌ها در پوشه خانه (~) ذخیره می‌شوند و جزو پوشه پروژه نیستند:
- ~/.ctc_last_cmd
- ~/.ctc_last_out
- ~/.ctc_first_run

## ساختار پوشه
توی ~/projects/ یه پوشه هم‌نام ربات بساز.
توی اون پوشه فقط دو فایل نگه دار:
- فایل کد خالص، هم‌نام ربات (پسوند .py)
- فایل توضیحات، هم‌نام ربات (پسوند .md) شامل پیش‌نیازها و نحوه کار

هیچ فایل اضافه‌ای توی پوشه پروژه نباشه.

برای ساخت فایل توضیحات از دستور nano استفاده کن:
nano <robot_name>.md
(چون Paste چندخطی در ترمینال به هم می‌ریزد)
