CULTURE SCHOOL — Telegram bot starter

Файлы:
- culture_school_bot.py — основной код бота
- requirements.txt — зависимости Python

ВАЖНО:
Это стартовый MVP, а не готовая коммерческая платформа. Код нужно протестировать с реальным ботом и доработать перед продажами.
В этой версии:
- есть каталог и личная библиотека;
- отдельная покупка материала за Telegram Stars;
- подписка FULL ACCESS на 30 дней;
- добавление текстовых материалов администратором командой /addmaterial;
- контент пока текстовый — загрузка PDF, видео и изображений ещё не реализована.

Публикация:
1. Создайте GitHub repository.
2. Загрузите туда culture_school_bot.py и requirements.txt.
3. В Railway создайте проект из GitHub repository.
4. В Railway Variables добавьте:
   BOT_TOKEN = токен от BotFather
   ADMIN_IDS = ваш Telegram numeric user ID
   LIBRARY_PRICE_STARS = 250
   SUPPORT_USERNAME = username поддержки без @ (необязательно)
   DB_PATH = /app/culture_school.db
5. Start command: python culture_school_bot.py

Секреты:
- Никогда не публикуйте BOT_TOKEN в GitHub и не отправляйте его в чат.
- BOT_TOKEN вводите только в Railway Variables.
- ADMIN_IDS — числовой Telegram ID администратора, не username.

Добавление материала:
/ addmaterial | CATEGORY | TITLE | SHORT DESCRIPTION | FULL TEXT | PRICE
(уберите пробел после / в начале; команда должна начинаться с /addmaterial)

Пример:
/addmaterial | ART DIRECTION | Свет и композиция | Основы работы с референсами | Полный текст материала здесь | 100

Примечание:
Период подписки 30 дней использует recurring subscription Telegram Stars. Перед реальным запуском проверьте обработку продления, отмены, возвратов и все сценарии платежей по актуальной документации Telegram.
