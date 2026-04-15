import logging
import random
from datetime import datetime
from typing import Dict, List, Optional
import sys
import traceback
import asyncio

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)
import pytesseract
import config
pytesseract.pytesseract.tesseract_cmd = config.TESSERACT_PATH
from PIL import Image
import io

import tempfile
import os

import openai
from openai import OpenAI, APIError, Timeout, APIConnectionError

try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    print("⚠️  Whisper не установлен. Установи: pip install openai-whisper")

# ==================== НАСТРОЙКА ЛОГИРОВАНИЯ ====================

log_dir = "logs"
if not os.path.exists(log_dir):
    os.makedirs(log_dir)

log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
date_format = '%Y-%m-%d %H:%M:%S'

file_handler = logging.FileHandler(
    filename=f'logs/bot_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log',
    encoding='utf-8'
)
file_handler.setFormatter(logging.Formatter(log_format, date_format))

console_handler = logging.StreamHandler(sys.stdout)
console_handler.setFormatter(logging.Formatter(log_format, date_format))

logging.basicConfig(
    level=logging.DEBUG,
    handlers=[file_handler, console_handler]
)

logger = logging.getLogger(__name__)

# ==================== СОСТОЯНИЯ ДЛЯ ДИАЛОГОВ ====================

# Состояния для генерации упражнения
WAITING_FOR_MATERIAL, CONFIRM_EXERCISE, EDIT_EXERCISE, CHOOSE_STUDENTS_FOR_EXERCISE = range(4)

# Состояния для отправки задания
CHOOSE_STUDENTS_FOR_TASK, CONFIRM_TASK = range(4, 6)

# ==================== КЛАСС ДЛЯ ГЕНЕРАЦИИ УПРАЖНЕНИЙ ====================

class ExerciseGenerator:
    def __init__(self, api_key):
        self.api_key = api_key
        self.base_url = "https://openrouter.ai/api/v1"
        self.models = [
    "arcee-ai/trinity-large-preview:free"
]
        logger.info("✅ ExerciseGenerator инициализирован")
    
    def generate_exercise(self, material: str, task_type: str = "general"):
        """Генерация упражнения на основе предоставленного материала"""
        logger.info(f"🎯 Генерация упражнения для материала: {material[:50]}...")
        
        # Отладка ключа
        if self.api_key:
            logger.info(f"🔑 Ключ найден: {self.api_key[:10]}...{self.api_key[-5:]}")
        else:
            logger.error("❌ КЛЮЧ НЕ НАЙДЕН в config.py!")
            return self._get_fallback_exercise(material)
        
        prompt = self._create_prompt(material, task_type)
        
        # Пробуем каждую модель по очереди
        for model in self.models:
            try:
                logger.info(f"Пробуем модель: {model}")
                
                client = OpenAI(
                    base_url=self.base_url,
                    api_key=self.api_key,
                    default_headers={
                        "HTTP-Referer": "https://t.me/english_vocabulary_bot",
                        "X-Title": "English Vocabulary Bot",
                    },
                    timeout=30.0
                )
                
                logger.info(f"Отправка запроса к {self.base_url}")
                
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Ты преподаватель английского языка. Создавай интересные, интерактивные упражнения для студентов. Используй эмодзи для наглядности."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.7,
                    max_tokens=1500
                )
                
                result = response.choices[0].message.content
                logger.info(f"✅ Упражнение сгенерировано успешно с моделью {model}")
                return result
                
            except Exception as e:
                logger.error(f"❌ Ошибка с моделью {model}: {str(e)}")
                if "401" in str(e):
                    logger.error("🚫 ОШИБКА 401: Проблема с API ключом!")
                    logger.error("Проверьте ключ в config.py")
                continue
        
        logger.error("❌ Все модели OpenRouter не сработали, использую запасной вариант")
        return self._get_fallback_exercise(material)
    
    def _create_prompt(self, material: str, task_type: str) -> str:
        """Создание промпта в зависимости от типа материала"""
        base_prompt = f"""
        ROLE: Ты опытный преподаватель английского языка
        TASK: Создай интерактивное упражнение для студентов на основе предоставленного материала
        
        МАТЕРИАЛ:
        {material}
        
        ТРЕБОВАНИЯ К УПРАЖНЕНИЮ:
        1. Упражнение должно быть интересным и engaging
        2. Используй разные форматы: вставь пропущенное слово, перефразируй, ответь на вопрос, составь предложение и т.д.
        3. Добавь пояснения на русском языке
        4. Используй эмодзи для наглядности
        5. Укажи цель упражнения
        6. Дай пример выполнения
        
        ФОРМАТ ОТВЕТА:
        
        ## 🎯 Упражнение
        
        ### 📚 Материал:
        [Краткое описание материала]
        
        ### 💡 Цель:
        [Чему научится студент]
        
        ### 📝 Задание:
        [Текст задания]
        
        ### ✨ Пример выполнения:
        [Пример, как нужно выполнять]
        
        ### ⏱️ Время на выполнение:
        [Рекомендуемое время]
        
        Отвечай только на русском языке, кроме самого упражнения (оно может быть на английском).
        """
        return base_prompt
    
    def _get_fallback_exercise(self, material: str) -> str:
        """Запасной вариант упражнения"""
        return (
            f"## 🎯 Упражнение\n\n"
            f"### 📚 Материал:\n"
            f"{material[:100]}...\n\n"
            f"### 💡 Цель:\n"
            f"Практика использования изученного материала\n\n"
            f"### 📝 Задание:\n"
            f"Составьте 5 предложений, используя слова/фразы из материала\n\n"
            f"### ✨ Пример выполнения:\n"
            f"1. [Ваше предложение]\n"
            f"2. [Ваше предложение]\n\n"
            f"### ⏱️ Время на выполнение:\n"
            f"10 минут"
        )
    
    def edit_exercise(self, original_exercise: str, edit_request: str) -> str:
        """Редактирование существующего упражнения по запросу"""
        logger.info(f"✏️ Редактирование упражнения: {edit_request}")
        
        prompt = f"""
        ROLE: Ты преподаватель английского языка
        TASK: Отредактируй упражнение согласно запросу
        
        ОРИГИНАЛЬНОЕ УПРАЖНЕНИЕ:
        {original_exercise}
        
        ЗАПРОС НА РЕДАКТИРОВАНИЕ:
        {edit_request}
        
        СОХРАНИ ФОРМАТИРОВАНИЕ:
        - Заголовки с ##
        - Подзаголовки с ###
        - Используй эмодзи
        """
        
        for model in self.models:
            try:
                client = OpenAI(
                    base_url=self.base_url,
                    api_key=self.api_key,
                    default_headers={
                        "HTTP-Referer": "https://t.me/english_vocabulary_bot",
                        "X-Title": "English Vocabulary Bot",
                    },
                    timeout=30.0
                )
                
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Ты преподаватель английского языка."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.5,
                    max_tokens=1500
                )
                
                return response.choices[0].message.content
                
            except Exception as e:
                logger.error(f"❌ Ошибка при редактировании с моделью {model}: {e}")
                continue
        
        return "❌ Не удалось отредактировать упражнение. Попробуйте еще раз."
    
    def _create_prompt(self, material: str, task_type: str) -> str:
        """Создание промпта в зависимости от типа материала"""
        
        base_prompt = f"""
        ROLE: Ты опытный преподаватель английского языка
        TASK: Создай интерактивное упражнение для студентов на основе предоставленного материала
        
        МАТЕРИАЛ:
        {material}
        
        ТРЕБОВАНИЯ К УПРАЖНЕНИЮ:
        1. Упражнение должно быть интересным и engaging
        2. Используй разные форматы: вставь пропущенное слово, перефразируй, ответь на вопрос, составь предложение и т.д.
        3. Добавь пояснения на русском языке
        4. Используй эмодзи для наглядности
        5. Укажи цель упражнения
        6. Дай пример выполнения
        
        ФОРМАТ ОТВЕТА:
        
        ## 🎯 Упражнение
        
        ### 📚 Материал:
        [Краткое описание материала]
        
        ### 💡 Цель:
        [Чему научится студент]
        
        ### 📝 Задание:
        [Текст задания]
        
        ### ✨ Пример выполнения:
        [Пример, как нужно выполнять]
        
        ### ⏱️ Время на выполнение:
        [Рекомендуемое время]
        
        Отвечай только на русском языке, кроме самого упражнения (оно может быть на английском).
        """
        
        return base_prompt
    
    def _get_fallback_exercise(self, material: str) -> str:
        """Запасной вариант упражнения"""
        return (
            f"## 🎯 Упражнение\n\n"
            f"### 📚 Материал:\n"
            f"{material[:100]}...\n\n"
            f"### 💡 Цель:\n"
            f"Практика использования изученного материала\n\n"
            f"### 📝 Задание:\n"
            f"Составьте 5 предложений, используя слова/фразы из материала\n\n"
            f"### ✨ Пример выполнения:\n"
            f"1. [Ваше предложение]\n"
            f"2. [Ваше предложение]\n\n"
            f"### ⏱️ Время на выполнение:\n"
            f"10 минут"
        )
    
    def edit_exercise(self, original_exercise: str, edit_request: str) -> str:
        """Редактирование существующего упражнения по запросу"""
        logger.info(f"✏️ Редактирование упражнения: {edit_request}")
        
        prompt = f"""
        ROLE: Ты преподаватель английского языка
        TASK: Отредактируй упражнение согласно запросу
        
        ОРИГИНАЛЬНОЕ УПРАЖНЕНИЕ:
        {original_exercise}
        
        ЗАПРОС НА РЕДАКТИРОВАНИЕ:
        {edit_request}
        
        СОХРАНИ ФОРМАТИРОВАНИЕ:
        - Заголовки с ##
        - Подзаголовки с ###
        - Используй эмодзи
        """
        
        for model in self.models:
            try:
                client = OpenAI(
                    base_url=self.base_url,
                    api_key=self.api_key,
                    timeout=30.0
                )
                
                response = client.chat.completions.create(
                    model=model,
                    messages=[
                        {"role": "system", "content": "Ты преподаватель английского языка."},
                        {"role": "user", "content": prompt}
                    ],
                    temperature=0.5,
                    max_tokens=1500,
                    timeout=30
                )
                
                return response.choices[0].message.content
                
            except Exception as e:
                logger.error(f"❌ Ошибка при редактировании: {e}")
                continue
        
        return "❌ Не удалось отредактировать упражнение. Попробуйте еще раз."


generator = ExerciseGenerator(config.OPENROUTER_API_KEY)

# ==================== ХРАНИЛИЩЕ ДАННЫХ ====================

class Storage:
    def __init__(self):
        self.students: Dict[int, Dict] = {}  # student_id -> student_info
        self.pending_exercises: Dict[int, Dict] = {}  # user_id -> exercise_data
        self.sent_tasks: List[Dict] = []  # история отправленных заданий
        logger.info("✅ Хранилище инициализировано")
    
    def add_student(self, student_id: int, username: str, first_name: str):
        """Добавление студента"""
        if student_id not in self.students:
            self.students[student_id] = {
                'id': student_id,
                'username': username,
                'first_name': first_name,
                'joined_date': datetime.now().strftime("%Y-%m-%d"),
                'tasks_completed': 0
            }
            logger.info(f"✅ Добавлен студент: {first_name}")
            return True
        return False
    
    def get_students_list(self) -> str:
        """Получить список студентов для отображения"""
        if len(self.students) <= 1:  # только админ
            return "📭 Студентов пока нет"
        
        text = "📋 **Список студентов:**\n\n"
        for student_id, student in self.students.items():
            if student_id != config.ADMIN_ID:
                text += f"• {student['first_name']}"
                if student['username']:
                    text += f" (@{student['username']})"
                text += f"\n  ID: {student_id}\n"
                text += f"  Заданий выполнено: {student['tasks_completed']}\n\n"
        
        return text
    
    def save_exercise(self, user_id: int, material: str, exercise: str):
        """Сохранить сгенерированное упражнение"""
        self.pending_exercises[user_id] = {
            'material': material,
            'exercise': exercise,
            'created_at': datetime.now().isoformat(),
            'edited': False
        }
        logger.info(f"✅ Упражнение сохранено для пользователя {user_id}")
    
    def get_exercise(self, user_id: int) -> Optional[Dict]:
        """Получить сохраненное упражнение"""
        return self.pending_exercises.get(user_id)
    
    def update_exercise(self, user_id: int, new_exercise: str):
        """Обновить упражнение"""
        if user_id in self.pending_exercises:
            self.pending_exercises[user_id]['exercise'] = new_exercise
            self.pending_exercises[user_id]['edited'] = True
            logger.info(f"✏️ Упражнение обновлено для пользователя {user_id}")
    
    def clear_exercise(self, user_id: int):
        """Очистить сохраненное упражнение"""
        if user_id in self.pending_exercises:
            del self.pending_exercises[user_id]
            logger.info(f"🗑️ Упражнение удалено для пользователя {user_id}")


storage = Storage()

# ==================== КЛАВИАТУРЫ ====================

MAIN_KEYBOARD = ReplyKeyboardMarkup([
    ['🎤 Аудио в текст', '🖼️ OCR (текст с фото)'],
    ['🧠 Сгенерировать упражнение', '📝 Отправить задание'],
    ['👥 Студенты', '❓ Помощь']
], resize_keyboard=True)

EXERCISE_ACTIONS_KEYBOARD = ReplyKeyboardMarkup([
    ['✅ Отправить студентам', '✏️ Редактировать'],
    ['🔄 Сгенерировать заново', '❌ Отмена']
], resize_keyboard=True)

STUDENT_SELECTION_KEYBOARD = ReplyKeyboardMarkup([
    ['👥 Всем студентам'],
    ['🔙 Назад']
], resize_keyboard=True)

CONFIRM_KEYBOARD = ReplyKeyboardMarkup([
    ['✅ Да, отправить'],
    ['❌ Нет, отменить']
], resize_keyboard=True)

CANCEL_KEYBOARD = ReplyKeyboardMarkup([
    ['❌ Отмена']
], resize_keyboard=True)

# ==================== ДЕКОРАТОР ДЛЯ ЛОГИРОВАНИЯ ====================

def log_handler(func):
    async def wrapper(update: Update, context: ContextTypes.DEFAULT_TYPE, *args, **kwargs):
        handler_name = func.__name__
        user = update.effective_user
        user_id = user.id if user else None
        username = user.username if user else None
        
        if update.message:
            logger.info(f"📨 [{handler_name}] Сообщение от @{username} (ID: {user_id}): {update.message.text}")
        elif update.callback_query:
            logger.info(f"🔘 [{handler_name}] Callback от @{username}: {update.callback_query.data}")
        
        try:
            result = await func(update, context, *args, **kwargs)
            return result
        except Exception as e:
            logger.error(f"❌ [{handler_name}] Ошибка: {str(e)}")
            logger.error(traceback.format_exc())
            raise
    
    return wrapper

# ==================== ОСНОВНЫЕ КОМАНДЫ ====================

@log_handler
async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    
    # Регистрируем студента (если не админ)
    if user.id != config.ADMIN_ID:
        storage.add_student(user.id, user.username, user.first_name)
        
        welcome_text = (
            f"👋 Привет, {user.first_name}!\n\n"
            f"Я бот для изучения английского языка! 🇬🇧\n\n"
            f"<b>Как это работает:</b>\n"
            f"1. Преподаватель отправляет вам задания\n"
            f"2. Вы выполняете и отправляете ответ\n"
            f"3. Преподаватель проверяет и дает обратную связь\n\n"
            f"Ждите первое задание! 📚"
        )
        
        await update.message.reply_text(welcome_text, parse_mode='HTML')
        
        # Уведомляем админа
        await context.bot.send_message(
            chat_id=config.ADMIN_ID,
            text=f"🎓 Новый студент:\n"
                 f"Имя: {user.first_name}\n"
                 f"Username: @{user.username if user.username else 'нет'}"
        )
    
    else:
        # Админ
        await update.message.reply_text(
            f"👋 Добро пожаловать, {user.first_name}!\n"
            f"Вы вошли как <b>администратор</b>.\n\n"
            f"<b>Доступные действия:</b>\n"
            f"• 🎤 Аудио в текст - расшифровка аудио\n"
            f"• 🖼️ OCR - распознавание текста с фото\n"
            f"• 🧠 Сгенерировать упражнение - создание заданий\n"
            f"• 📝 Отправить задание - отправка студентам\n"
            f"• 👥 Студенты - список учеников",
            parse_mode='HTML',
            reply_markup=MAIN_KEYBOARD
        )

@log_handler
async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /help"""
    help_text = (
        "<b>📚 Помощь по боту:</b>\n\n"
        
        "<b>Для преподавателя:</b>\n"
        "• 🎤 <b>Аудио в текст</b> - отправьте аудио, получите расшифровку\n"
        "• 🖼️ <b>OCR</b> - отправьте фото с текстом, получите распознанный текст\n"
        "• 🧠 <b>Сгенерировать упражнение</b> - отправьте материал (слова, текст), получите упражнение\n"
        "• 📝 <b>Отправить задание</b> - отправьте готовое упражнение студентам\n"
        "• 👥 <b>Студенты</b> - просмотр списка учеников\n\n"
        
        "<b>Для студентов:</b>\n"
        "• Отвечайте на задания преподавателя\n"
        "• Получайте обратную связь\n\n"
        
        "💡 <i>По всем вопросам обращайтесь к преподавателю</i>"
    )
    
    await update.message.reply_text(help_text, parse_mode='HTML', reply_markup=MAIN_KEYBOARD)

# ==================== ОБРАБОТКА АУДИО ====================

@log_handler
async def handle_audio_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопки 'Аудио в текст'"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    await update.message.reply_text(
        "🎤 <b>Распознавание аудио</b>\n\n"
        "Отправьте мне:\n"
        "• 🎤 Голосовое сообщение\n"
        "• 📁 Аудиофайл (MP3, WAV, M4A, OGG)\n\n"
        "<i>После распознавания вы сможете сразу сгенерировать упражнение</i>",
        parse_mode='HTML',
        reply_markup=CANCEL_KEYBOARD
    )

@log_handler
async def handle_audio_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка аудио файлов"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    if not WHISPER_AVAILABLE:
        await update.message.reply_text(
            "❌ Whisper не установлен. Установите: pip install openai-whisper",
            reply_markup=MAIN_KEYBOARD
        )
        return
    
    status_msg = await update.message.reply_text("🎧 Обрабатываю аудио...")
    
    try:
        # Получаем файл
        if update.message.voice:
            audio_file = await update.message.voice.get_file()
            file_path = "voice.ogg"
        elif update.message.audio:
            audio_file = await update.message.audio.get_file()
            file_path = "audio.mp3"
        else:
            return
        
        # Скачиваем
        await audio_file.download_to_drive(file_path)
        
        # Распознаем
        await status_msg.edit_text("🔍 Распознаю текст...")
        
        model = whisper.load_model("tiny")
        result = model.transcribe(file_path, language='en')
        text = result["text"].strip()
        
        # Удаляем файл
        os.unlink(file_path)
        
        if text:
            # Сохраняем в контекст
            context.user_data['last_material'] = text
            context.user_data['material_type'] = 'audio'
            
            response = (
                f"✅ **Аудио распознано!**\n\n"
                f"📝 **Текст:**\n{text}\n\n"
                f"Хотите сгенерировать упражнение на основе этого текста?"
            )
            
            # Удаляем предыдущее сообщение
            await status_msg.delete()
            
            # Создаем клавиатуру с кнопкой генерации
            generate_keyboard = ReplyKeyboardMarkup([
                ['🧠 Сгенерировать упражнение'],
                ['❌ Отмена']
            ], resize_keyboard=True)
            
            # Отправляем новое сообщение
            await update.message.reply_text(
                response, 
                parse_mode='Markdown',
                reply_markup=generate_keyboard
            )
        else:
            await status_msg.edit_text("❌ Не удалось распознать текст")
            
    except Exception as e:
        logger.error(f"Ошибка обработки аудио: {e}")
        await status_msg.edit_text(f"❌ Ошибка: {str(e)[:150]}")

# ==================== ОБРАБОТКА OCR ====================

@log_handler
async def handle_ocr_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка кнопки OCR"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    await update.message.reply_text(
        "🖼️ <b>Распознавание текста с фото</b>\n\n"
        "Отправьте изображение с текстом.\n\n"
        "<i>Рекомендации:</i>\n"
        "• Хорошее освещение\n"
        "• Четкий текст\n"
        "• Английский язык\n\n"
        "<i>После распознавания вы сможете сгенерировать упражнение</i>",
        parse_mode='HTML',
        reply_markup=CANCEL_KEYBOARD
    )

@log_handler
async def handle_image(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка изображений для OCR"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    status_msg = await update.message.reply_text("🖼️ Обрабатываю изображение...")
    
    try:
        # Получаем фото
        photo_file = await update.message.photo[-1].get_file()
        image_bytes = await photo_file.download_as_bytearray()
        
        # Распознаем
        image = Image.open(io.BytesIO(image_bytes))
        await status_msg.edit_text("🔍 Распознаю текст...")
        
        text = pytesseract.image_to_string(image, lang='eng')
        text = text.strip()
        
        if text:
            # Сохраняем в контекст
            context.user_data['last_material'] = text
            context.user_data['material_type'] = 'ocr'
            
            response = (
                f"✅ **Текст распознан!**\n\n"
                f"📝 **Текст:**\n{text}\n\n"
                f"Хотите сгенерировать упражнение на основе этого текста?"
            )
            
            # Удаляем предыдущее сообщение
            await status_msg.delete()
            
            # Создаем клавиатуру с кнопкой генерации
            generate_keyboard = ReplyKeyboardMarkup([
                ['🧠 Сгенерировать упражнение'],
                ['❌ Отмена']
            ], resize_keyboard=True)
            
            # Отправляем новое сообщение
            await update.message.reply_text(
                response, 
                parse_mode='Markdown',
                reply_markup=generate_keyboard
            )
        else:
            await status_msg.edit_text("❌ Не удалось распознать текст")
            
    except Exception as e:
        logger.error(f"Ошибка OCR: {e}")
        await status_msg.edit_text(f"❌ Ошибка: {str(e)[:150]}")

# ==================== ГЕНЕРАЦИЯ УПРАЖНЕНИЙ ====================

@log_handler
async def generate_exercise_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало процесса генерации упражнения"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    # Проверяем, есть ли сохраненный материал
    last_material = context.user_data.get('last_material')
    
    if last_material:
        # Спрашиваем, использовать ли последний материал
        keyboard = ReplyKeyboardMarkup([
            ['✅ Да, использовать этот'],
            ['✏️ Ввести новый материал'],
            ['❌ Отмена']
        ], resize_keyboard=True)
        
        await update.message.reply_text(
            f"🧠 <b>Генерация упражнения</b>\n\n"
            f"У вас есть последний материал:\n"
            f"<i>{last_material[:100]}...</i>\n\n"
            f"Хотите использовать его?",
            parse_mode='HTML',
            reply_markup=keyboard
        )
        return WAITING_FOR_MATERIAL
    else:
        # Запрашиваем материал
        await update.message.reply_text(
            "🧠 <b>Генерация упражнения</b>\n\n"
            "Отправьте материал для упражнения:\n"
            "• Слово или список слов\n"
            "• Текст\n"
            "• Расшифровка аудио\n"
            "• Любой другой учебный материал",
            parse_mode='HTML',
            reply_markup=CANCEL_KEYBOARD
        )
        return WAITING_FOR_MATERIAL

@log_handler
async def handle_material_input(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ввода материала для упражнения"""
    text = update.message.text
    
    if text == "❌ Отмена":
        await update.message.reply_text("❌ Отменено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    if text == "✅ Да, использовать этот":
        # Используем сохраненный материал
        material = context.user_data.get('last_material')
        if not material:
            await update.message.reply_text("❌ Материал не найден", reply_markup=MAIN_KEYBOARD)
            return ConversationHandler.END
    elif text == "✏️ Ввести новый материал":
        await update.message.reply_text(
            "Отправьте новый материал:",
            reply_markup=CANCEL_KEYBOARD
        )
        return WAITING_FOR_MATERIAL
    else:
        # Это новый материал
        material = text
        context.user_data['last_material'] = material
    
    # Генерируем упражнение
    status_msg = await update.message.reply_text("🧠 Генерирую упражнение... (до 30 секунд)")
    
    try:
        # Запускаем генерацию
        loop = asyncio.get_event_loop()
        exercise = await loop.run_in_executor(None, generator.generate_exercise, material, "general")
        
        # Сохраняем
        storage.save_exercise(update.effective_user.id, material, exercise)
        
        # Удаляем сообщение "Генерирую упражнение..."
        await status_msg.delete()
        
        # Отправляем новое сообщение с результатом - НО БЕЗ ПАРСИНГА!
        await update.message.reply_text(
            f"✅ **Упражнение готово!**\n\n{exercise}\n\n"
            f"Что делаем дальше?",
            parse_mode=None,  # <--- ИЗМЕНИТЬ: было 'Markdown', стало None
            reply_markup=EXERCISE_ACTIONS_KEYBOARD
        )
        
        return CONFIRM_EXERCISE
    
    except Exception as e:
        logger.error(f"Ошибка генерации: {e}")
        # Здесь status_msg ЕЩЕ СУЩЕСТВУЕТ, поэтому edit_text работает
        await status_msg.edit_text(
            f"❌ Ошибка: {str(e)[:200]}",
            reply_markup=None 
        )
        return ConversationHandler.END

@log_handler
async def handle_exercise_actions(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка действий с упражнением"""
    text = update.message.text
    user_id = update.effective_user.id
    
    exercise_data = storage.get_exercise(user_id)
    if not exercise_data:
        await update.message.reply_text("❌ Упражнение не найдено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    if text == "✅ Отправить студентам":
        # Показываем список студентов
        students_text = storage.get_students_list()
        
        # Создаем клавиатуру со студентами
        keyboard = []
        for student_id, student in storage.students.items():
            if student_id != config.ADMIN_ID:
                keyboard.append([f"👤 {student['first_name']} (ID: {student_id})"])
        
        keyboard.append(["👥 Всем студентам"])
        keyboard.append(["🔙 Назад"])
        
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        
        await update.message.reply_text(
            f"📤 **Выберите получателей:**\n\n{students_text}",
            parse_mode='Markdown',
            reply_markup=reply_markup
        )
        
        return CHOOSE_STUDENTS_FOR_EXERCISE
        
    elif text == "✏️ Редактировать":
        await update.message.reply_text(
            "✏️ Напишите, что нужно изменить в упражнении:",
            reply_markup=CANCEL_KEYBOARD
        )
        return EDIT_EXERCISE
        
    elif text == "🔄 Сгенерировать заново":
        # Генерируем заново с тем же материалом
        status_msg = await update.message.reply_text("🧠 Генерирую заново...")
        
        try:
            loop = asyncio.get_event_loop()
            new_exercise = await loop.run_in_executor(
                None, 
                generator.generate_exercise, 
                exercise_data['material'], 
                "general"
            )
            
            storage.update_exercise(user_id, new_exercise)
            
            await status_msg.edit_text(
                f"✅ **Новое упражнение:**\n\n{new_exercise}\n\n"
                f"Что делаем дальше?",
                parse_mode='Markdown',
                reply_markup=EXERCISE_ACTIONS_KEYBOARD
            )
            return CONFIRM_EXERCISE
            
        except Exception as e:
            await status_msg.edit_text(f"❌ Ошибка: {e}")
            return CONFIRM_EXERCISE
            
    elif text == "❌ Отмена":
        storage.clear_exercise(user_id)
        await update.message.reply_text("❌ Отменено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    return CONFIRM_EXERCISE

@log_handler
async def handle_edit_request(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка запроса на редактирование"""
    text = update.message.text
    user_id = update.effective_user.id
    
    if text == "❌ Отмена":
        await update.message.reply_text("❌ Отменено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    exercise_data = storage.get_exercise(user_id)
    if not exercise_data:
        await update.message.reply_text("❌ Упражнение не найдено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    status_msg = await update.message.reply_text("✏️ Редактирую...")
    
    try:
        loop = asyncio.get_event_loop()
        edited_exercise = await loop.run_in_executor(
            None,
            generator.edit_exercise,
            exercise_data['exercise'],
            text
        )
        
        storage.update_exercise(user_id, edited_exercise)
        
        await status_msg.edit_text(
            f"✅ **Отредактированное упражнение:**\n\n{edited_exercise}\n\n"
            f"Что делаем дальше?",
            parse_mode='Markdown',
            reply_markup=EXERCISE_ACTIONS_KEYBOARD
        )
        
        return CONFIRM_EXERCISE
        
    except Exception as e:
        await status_msg.edit_text(f"❌ Ошибка: {e}")
        return CONFIRM_EXERCISE

@log_handler
async def choose_students_for_exercise(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбор студентов для отправки упражнения"""
    text = update.message.text
    
    if text == "🔙 Назад":
        exercise_data = storage.get_exercise(update.effective_user.id)
        if exercise_data:
            await update.message.reply_text(
                f"✅ **Упражнение:**\n\n{exercise_data['exercise']}\n\n"
                f"Что делаем дальше?",
                parse_mode='Markdown',
                reply_markup=EXERCISE_ACTIONS_KEYBOARD
            )
            return CONFIRM_EXERCISE
    
    if text == "👥 Всем студентам":
        context.user_data['selected_students'] = 'all'
    else:
        # Извлекаем ID студента
        try:
            student_id = int(text.split("ID: ")[1].rstrip(")"))
            context.user_data['selected_students'] = [student_id]
        except:
            await update.message.reply_text("❌ Ошибка выбора")
            return CHOOSE_STUDENTS_FOR_EXERCISE
    
    # Запрашиваем подтверждение
    exercise_data = storage.get_exercise(update.effective_user.id)
    
    await update.message.reply_text(
        f"📤 **Подтверждение отправки**\n\n"
        f"Упражнение будет отправлено выбранным студентам.\n\n"
        f"Отправить?",
        parse_mode='Markdown',
        reply_markup=CONFIRM_KEYBOARD
    )
    
    return CONFIRM_TASK

# ==================== ОТПРАВКА ЗАДАНИЙ ====================

@log_handler
async def send_task_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начало процесса отправки задания"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    exercise_data = storage.get_exercise(update.effective_user.id)
    
    if not exercise_data:
        await update.message.reply_text(
            "❌ Сначала сгенерируйте упражнение!",
            reply_markup=MAIN_KEYBOARD
        )
        return ConversationHandler.END
    
    # Показываем список студентов
    students_text = storage.get_students_list()
    
    keyboard = []
    for student_id, student in storage.students.items():
        if student_id != config.ADMIN_ID:
            keyboard.append([f"👤 {student['first_name']} (ID: {student_id})"])
    
    keyboard.append(["👥 Всем студентам"])
    keyboard.append(["🔙 Назад"])
    
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        f"📤 **Выберите получателей:**\n\n{students_text}",
        parse_mode='Markdown',
        reply_markup=reply_markup
    )
    
    return CHOOSE_STUDENTS_FOR_TASK

@log_handler
async def choose_students_for_task(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбор студентов для отправки"""
    text = update.message.text
    
    if text == "🔙 Назад":
        await update.message.reply_text("❌ Отменено", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    if text == "👥 Всем студентам":
        context.user_data['task_recipients'] = 'all'
    else:
        try:
            student_id = int(text.split("ID: ")[1].rstrip(")"))
            context.user_data['task_recipients'] = [student_id]
        except:
            await update.message.reply_text("❌ Ошибка выбора")
            return CHOOSE_STUDENTS_FOR_TASK
    
    # Запрашиваем подтверждение
    exercise_data = storage.get_exercise(update.effective_user.id)
    
    await update.message.reply_text(
        f"📤 **Подтверждение отправки**\n\n"
        f"Вы действительно хотите отправить это задание?\n\n"
        f"{exercise_data['exercise'][:200]}...\n\n"
        f"Отправить?",
        parse_mode='Markdown',
        reply_markup=CONFIRM_KEYBOARD
    )
    
    return CONFIRM_TASK

@log_handler
async def confirm_task_sending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение отправки задания"""
    text = update.message.text
    
    if text == "❌ Нет, отменить":
        await update.message.reply_text("❌ Отправка отменена", reply_markup=MAIN_KEYBOARD)
        return ConversationHandler.END
    
    if text == "✅ Да, отправить":
        user_id = update.effective_user.id
        exercise_data = storage.get_exercise(user_id)
        recipients = context.user_data.get('task_recipients')
        
        if not exercise_data or not recipients:
            await update.message.reply_text("❌ Ошибка", reply_markup=MAIN_KEYBOARD)
            return ConversationHandler.END
        
        sent_count = 0
        
        if recipients == 'all':
            student_ids = [sid for sid in storage.students.keys() if sid != config.ADMIN_ID]
        else:
            student_ids = recipients
        
        for student_id in student_ids:
            try:
                await context.bot.send_message(
                    chat_id=student_id,
                    text=f"📚 **Новое задание!**\n\n{exercise_data['exercise']}\n\n"
                         f"<i>Отправьте ваш ответ</i>",
                    parse_mode='Markdown'
                )
                sent_count += 1
                
                # Обновляем статистику
                if student_id in storage.students:
                    storage.students[student_id]['tasks_completed'] += 1
                    
            except Exception as e:
                logger.error(f"Не удалось отправить студенту {student_id}: {e}")
        
        await update.message.reply_text(
            f"✅ **Задание отправлено!**\n\n"
            f"Получателей: {sent_count}",
            parse_mode='Markdown',
            reply_markup=MAIN_KEYBOARD
        )
        
        # Очищаем данные
        storage.clear_exercise(user_id)
        context.user_data.pop('task_recipients', None)
        
        return ConversationHandler.END
    
    return CONFIRM_TASK

# ==================== СТУДЕНТЫ И СТАТИСТИКА ====================

@log_handler
async def students_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать список студентов"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    students_text = storage.get_students_list()
    
    await update.message.reply_text(
        students_text,
        parse_mode='Markdown',
        reply_markup=MAIN_KEYBOARD
    )

# ==================== ОБРАБОТКА ОТВЕТОВ СТУДЕНТОВ ====================

@log_handler
async def handle_student_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ответов от студентов"""
    user = update.effective_user
    
    # Игнорируем админа
    if user.id == config.ADMIN_ID:
        return
    
    answer = update.message.text
    
    # Пересылаем ответ админу
    await context.bot.send_message(
        chat_id=config.ADMIN_ID,
        text=f"📨 **Ответ от студента**\n\n"
             f"👤 **Студент:** {user.first_name}\n"
             f"🆔 ID: {user.id}\n\n"
             f"💬 **Ответ:**\n{answer}\n\n"
             f"<i>Чтобы ответить, перешлите это сообщение и напишите свой ответ</i>",
        parse_mode='Markdown'
    )
    
    # Подтверждаем студенту
    await update.message.reply_text(
        "✅ Ваш ответ получен!\n\n"
        "Преподаватель скоро проверит и ответит.",
        reply_markup=ReplyKeyboardRemove()
    )

# ==================== ОТВЕТЫ АДМИНА СТУДЕНТАМ ====================

@log_handler
async def handle_admin_reply(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ответов админа студентам через пересылку"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    if not update.message.forward_from:
        return
    
    student_id = update.message.forward_from.id
    admin_reply = update.message.text
    
    # Отправляем ответ студенту
    await context.bot.send_message(
        chat_id=student_id,
        text=f"📝 **Ответ от преподавателя:**\n\n{admin_reply}",
        parse_mode='Markdown'
    )
    
    await update.message.reply_text(
        f"✅ Ответ отправлен студенту {update.message.forward_from.first_name}",
        reply_markup=MAIN_KEYBOARD
    )

# ==================== ОТМЕНА ====================

@log_handler
async def cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена текущего диалога"""
    user_id = update.effective_user.id
    
    # Очищаем временные данные
    storage.clear_exercise(user_id)
    context.user_data.clear()
    
    await update.message.reply_text(
        "❌ Действие отменено",
        reply_markup=MAIN_KEYBOARD
    )
    
    return ConversationHandler.END

# ==================== НЕИЗВЕСТНЫЕ СООБЩЕНИЯ ====================

@log_handler
async def handle_unknown(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка неизвестных сообщений"""
    user_id = update.effective_user.id
    
    if user_id == config.ADMIN_ID:
        await update.message.reply_text(
            "❓ Неизвестная команда. Используйте меню.",
            reply_markup=MAIN_KEYBOARD
        )
    else:
        # Для студентов просто игнорируем
        pass

# ==================== ОСНОВНАЯ ФУНКЦИЯ ====================

def main():
    """Запуск бота"""
    
    logger.info("=" * 60)
    logger.info("🚀 ЗАПУСК ENGLISH VOCABULARY BOT")
    logger.info("=" * 60)
    
    # Проверка конфигурации
    logger.info(f"👑 Admin ID: {config.ADMIN_ID}")
    logger.info(f"🎤 Whisper available: {WHISPER_AVAILABLE}")
    
    # Создаем Application
    application = Application.builder().token(config.TOKEN).build()
    
    # ===== ОБРАБОТЧИКИ ДЛЯ ГЕНЕРАЦИИ УПРАЖНЕНИЙ =====
    exercise_conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex('^🧠 Сгенерировать упражнение$') & filters.User(user_id=config.ADMIN_ID), generate_exercise_command)
        ],
        states={
            WAITING_FOR_MATERIAL: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_material_input)
            ],
            CONFIRM_EXERCISE: [
                MessageHandler(filters.Regex('^(✅ Отправить студентам|✏️ Редактировать|🔄 Сгенерировать заново|❌ Отмена)$'), handle_exercise_actions)
            ],
            EDIT_EXERCISE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, handle_edit_request)
            ],
            CHOOSE_STUDENTS_FOR_EXERCISE: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, choose_students_for_exercise)
            ],
        },
        fallbacks=[
            CommandHandler('cancel', cancel_conversation),
            MessageHandler(filters.Regex('^❌ Отмена$'), cancel_conversation)
        ]
    )
    
    # ===== ОБРАБОТЧИКИ ДЛЯ ОТПРАВКИ ЗАДАНИЙ =====
    task_conv = ConversationHandler(
        entry_points=[
            MessageHandler(filters.Regex('^📝 Отправить задание$') & filters.User(user_id=config.ADMIN_ID), send_task_command)
        ],
        states={
            CHOOSE_STUDENTS_FOR_TASK: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, choose_students_for_task)
            ],
            CONFIRM_TASK: [
                MessageHandler(filters.Regex('^(✅ Да, отправить|❌ Нет, отменить)$'), confirm_task_sending)
            ],
        },
        fallbacks=[
            CommandHandler('cancel', cancel_conversation),
            MessageHandler(filters.Regex('^🔙 Назад$'), cancel_conversation)
        ]
    )
    
    # ===== РЕГИСТРАЦИЯ ОБРАБОТЧИКОВ =====
    
    # Основные команды
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    
    # Кнопки меню
    application.add_handler(MessageHandler(filters.Regex('^🎤 Аудио в текст$') & filters.User(user_id=config.ADMIN_ID), handle_audio_command))
    application.add_handler(MessageHandler(filters.Regex('^🖼️ OCR.*$') & filters.User(user_id=config.ADMIN_ID), handle_ocr_command))
    application.add_handler(MessageHandler(filters.Regex('^👥 Студенты$') & filters.User(user_id=config.ADMIN_ID), students_command))
    application.add_handler(MessageHandler(filters.Regex('^❓ Помощь$'), help_command))
    
    # Conversation handlers
    application.add_handler(exercise_conv)
    application.add_handler(task_conv)
    
    # Медиа-обработчики
    application.add_handler(MessageHandler(filters.PHOTO & filters.User(user_id=config.ADMIN_ID), handle_image))
    application.add_handler(MessageHandler((filters.VOICE | filters.AUDIO) & filters.User(user_id=config.ADMIN_ID), handle_audio_file))
    
    # Ответы админа студентам (пересланные сообщения)
    application.add_handler(MessageHandler(filters.FORWARDED & filters.User(user_id=config.ADMIN_ID), handle_admin_reply))
    
    # Ответы студентов
    application.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND & ~filters.User(user_id=config.ADMIN_ID), handle_student_answer))
    
    # Неизвестные сообщения
    application.add_handler(MessageHandler(filters.ALL, handle_unknown))
    
    # Запуск
    logger.info("=" * 50)
    logger.info("🤖 Бот запущен!")
    logger.info("=" * 50)
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == '__main__':
    main()