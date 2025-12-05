import os
import json
from dotenv import load_dotenv

# 1. Загружаем переменные из .env файла
load_dotenv()

# 2. Токен бота от @BotFather
TOKEN = os.getenv('BOT_TOKEN')

# 3. Ваш ID в Telegram
ADMIN_ID = int(os.getenv('ADMIN_ID', 0))

# 4. Название Google Sheets таблицы
SHEET_NAME = os.getenv('SHEET_NAME', 'BOT_FOR_ENGLISH')

# 5. Google Sheets credentials
GOOGLE_CREDS_JSON = os.getenv('GOOGLE_CREDS_JSON')

def get_google_creds():
    """Получение credentials для Google Sheets"""
    if not GOOGLE_CREDS_JSON:
        return None
    
    try:
        creds_dict = json.loads(GOOGLE_CREDS_JSON)
        return creds_dict
    except json.JSONDecodeError as e:
        print(f"Ошибка парсинга GOOGLE_CREDS_JSON: {e}")
        return None