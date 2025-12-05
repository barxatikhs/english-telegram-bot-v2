import logging
import random
from datetime import datetime
from typing import Dict, List, Optional

from telegram import Update, ReplyKeyboardMarkup, ReplyKeyboardRemove
from telegram.ext import (
    Application,
    CommandHandler,
    MessageHandler,
    ContextTypes,
    ConversationHandler,
    filters,
)

import config

# настраиваем логирование 
logging.basicConfig(
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# состояния для ConversationHandler
ADD_ENGLISH, ADD_RUSSIAN, CHOOSE_STUDENT, CONFIRM_WORD = range(4)

# временное хранилище данных - пока работаем без google sheets 

    def __init__(self):
        self.students: Dict[int, Dict] = {}  # student_id -> student_info
        self.words: List[Dict] = []  # список слов
        self.pending_words: Dict[int, Dict] = {}  # временное хранение слов при добавлении
    
    def add_student(self, student_id: int, username: str, first_name: str):
        """Добавление студента в хранилище"""
        self.students[student_id] = {
            'id': student_id,
            'username': username,
            'first_name': first_name,
            'joined_date': datetime.now().strftime("%Y-%m-%d"),
            'words_sent': 0,
            'words_learned': 0
        }
        logger.info(f"Добавлен студент: {first_name} (ID: {student_id})")
    
    def add_word(self, word_data: Dict):
        """Добавление слова в хранилище"""
        word_data['id'] = len(self.words) + 1
        word_data['added_date'] = datetime.now().strftime("%Y-%m-%d %H:%M")
        self.words.append(word_data)
        logger.info(f"Добавлено слово: {word_data['russian']} -> {word_data['english']}")
        return word_data['id']
    
    def get_student_stats(self, student_id: int) -> Optional[Dict]:
        """Получение статистики студента"""
        return self.students.get(student_id)
    
    def get_words_for_student(self, student_id: int) -> List[Dict]:
        """Получение слов, отправленных студенту"""
        return [w for w in self.words if w.get('student_id') == student_id]

# создаем экземпляр хранилища
storage = Storage()

# шаблоны вопросов для студентов
QUESTION_TEMPLATES = [
    "Как по-английски будет '{word}'?",
    "Переведи на английский: '{word}'",
    "Английский эквивалент слова '{word}'?",
    "Как сказать '{word}' по-английски?",
    "Перевод слова '{word}' на английский:"
]

# клавиатура для админа в самом ботике
ADMIN_KEYBOARD = ReplyKeyboardMarkup([
    ['➕ Добавить слово', '👥 Студенты'],
    ['📊 Статистика', '📝 Отправить задание'],
    ['❓ Помощь']
], resize_keyboard=True, input_field_placeholder='Выберите действие...')

# ОСНОВНЫЕ КОМАНДЫ 

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /start"""
    user = update.effective_user
    user_id = user.id
    
    # регистрируем пользователя
    if user_id not in storage.students:
        storage.add_student(user_id, user.username, user.first_name)
    
    # рроверяем, админ ли это
    if user_id == config.ADMIN_ID:
        # сделаем приветули для админчика
        welcome_text = (
            f"👋 Добро пожаловать, {user.first_name}!\n"
            f"Вы вошли как <b>администратор</b>.\n\n"
            f"📊 <b>Статистика:</b>\n"
            f"• Студентов: {len(storage.students)}\n"
            f"• Слов в базе: {len(storage.words)}\n\n"
            f"Используйте меню ниже для управления ботом."
        )
        
        await update.message.reply_text(
            welcome_text,
            reply_markup=ADMIN_KEYBOARD,
            parse_mode='HTML'
        )
    else:
        # приветульчики для студентов
        welcome_text = (
            f"👋 Привет, {user.first_name}!\n\n"
            f"Я бот для изучения английских слов! 🇬🇧\n\n"
            f"<b>Как это работает:</b>\n"
            f"1. Вы получаете слова для перевода\n"
            f"2. Отправляете свой ответ\n"
            f"3. Преподаватель проверяет и дает обратную связь\n\n"
            f"Готовы начать? Ждите первое задание!"
        )
        
        await update.message.reply_text(
            welcome_text,
            parse_mode='HTML'
        )
        
        # пишем админу что появился новый студентик
        try:
            await context.bot.send_message(
                chat_id=config.ADMIN_ID,
                text=f"🎓 Новый студент:\n"
                     f"Имя: {user.first_name}\n"
                     f"Username: @{user.username if user.username else 'нет'}\n"
                     f"ID: {user_id}\n"
                     f"Всего студентов: {len(storage.students)}"
            )
        except Exception as e:
            logger.error(f"Не удалось уведомить админа: {e}")

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработчик команды /help"""
    help_text = (
        "<b>📚 Помощь по командам:</b>\n\n"
        
        "<b>Для всех:</b>\n"
        "/start - Начать работу с ботом\n"
        "/help - Показать это сообщение\n"
        "/progress - Моя статистика\n\n"
        
        "<b>Для преподавателя (админа):</b>\n"
        "/add_word - Добавить новое слово\n"
        "/students - Список студентов\n"
        "/stats - Общая статистика\n"
        "/send_word - Отправить слово студенту\n\n"
        
        "<b>Как учить слова:</b>\n"
        "1. Получайте слова для перевода\n"
        "2. Отправляйте ответ боту\n"
        "3. Преподаватель проверит ваш ответ\n"
        "4. Получайте обратную связь\n\n"
        
        "💡 <i>Регулярность - ключ к успеху!</i>"
    )
    
    await update.message.reply_text(help_text, parse_mode='HTML')

async def progress_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать прогресс студента"""
    user_id = update.effective_user.id
    
    if user_id == config.ADMIN_ID:
        await update.message.reply_text(
            "Эта команда для студентов. "
            "Для статистики используйте /stats",
            reply_markup=ADMIN_KEYBOARD
        )
        return
    
    stats = storage.get_student_stats(user_id)
    if stats:
        student_words = storage.get_words_for_student(user_id)
        
        progress_text = (
            f"📊 <b>Ваш прогресс, {stats['first_name']}:</b>\n\n"
            f"📅 Зарегистрирован: {stats['joined_date']}\n"
            f"📚 Всего слов: {len(student_words)}\n"
            f"✅ Выучено: {stats['words_learned']}\n"
            f"🎯 Активность: {'Высокая' if len(student_words) > 5 else 'Начальный уровень'}\n\n"
            f"<i>Продолжайте в том же духе!</i> 🚀"
        )
        
        await update.message.reply_text(progress_text, parse_mode='HTML')
    else:
        await update.message.reply_text(
            "Вы еще не зарегистрированы. Используйте /start",
            parse_mode='HTML'
        )

#  ФУНКЦИИ ДЛЯ АДМИНА 

async def admin_add_word(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Начать процесс добавления слова (админ)"""
    if update.effective_user.id != config.ADMIN_ID:
        await update.message.reply_text("Эта команда только для администратора!")
        return
    
    await update.message.reply_text(
        "➕ <b>Добавление нового слова</b>\n\n"
        "Введите слово на <b>английском</b> языке:\n"
        "<i>Например: apple</i>",
        parse_mode='HTML',
        reply_markup=ReplyKeyboardRemove()
    )
    
    return ADD_ENGLISH

async def add_english_word(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получить английское слово"""
    english_word = update.message.text.strip().lower()
    
    # сохраняем в контексте
    context.user_data['english_word'] = english_word
    
    await update.message.reply_text(
        f"✅ Английское слово: <b>{english_word}</b>\n\n"
        "Теперь введите перевод на <b>русский</b>:\n"
        "<i>Например: яблоко</i>",
        parse_mode='HTML'
    )
    
    return ADD_RUSSIAN

async def add_russian_translation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Получить русский перевод"""
    russian_word = update.message.text.strip().lower()
    english_word = context.user_data['english_word']
    
    # сохраняем слово во временное хранилище
    storage.pending_words[update.effective_user.id] = {
        'english': english_word,
        'russian': russian_word,
        'added_by': config.ADMIN_ID,
        'timestamp': datetime.now().isoformat()
    }
    
    # показываем список студентов
    if storage.students:
        keyboard = []
        for student_id, student in storage.students.items():
            if student_id != config.ADMIN_ID:  # Не показываем админа в списке
                keyboard.append([f"👤 {student['first_name']} (ID: {student_id})"])
        
        keyboard.append(["👥 Всем студентам"])
        keyboard.append(["❌ Отмена"])
        
        reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
        
        await update.message.reply_text(
            f"✅ Слово сохранено:\n"
            f"<b>{english_word}</b> → <b>{russian_word}</b>\n\n"
            "Выберите студента для отправки:",
            parse_mode='HTML',
            reply_markup=reply_markup
        )
        
        return CHOOSE_STUDENT
    else:
        await update.message.reply_text(
            f"✅ Слово добавлено в базу:\n"
            f"<b>{english_word}</b> → <b>{russian_word}</b>\n\n"
            "Студентов пока нет. Они увидят это слово, когда зарегистрируются.",
            parse_mode='HTML',
            reply_markup=ADMIN_KEYBOARD
        )
        
        # сохраняем слово без привязки к студенту
        storage.add_word({
            'english': english_word,
            'russian': russian_word,
            'student_id': None,
            'status': 'pending'
        })
        
        return ConversationHandler.END

async def choose_student_for_word(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Выбор студента для отправки слова"""
    choice = update.message.text
    
    if choice == "❌ Отмена":
        await update.message.reply_text(
            "Добавление слова отменено.",
            reply_markup=ADMIN_KEYBOARD
        )
        return ConversationHandler.END
    
    # сохраняем выбор
    context.user_data['student_choice'] = choice
    
    if choice == "👥 Всем студентам":
        student_info = "всем студентам"
    else:
        # извлекаем ID студента из текста
        try:
            student_id = int(choice.split("ID: ")[1].rstrip(")"))
            student_info = storage.students[student_id]['first_name']
        except (IndexError, KeyError, ValueError):
            await update.message.reply_text(
                "Ошибка при выборе студента. Попробуйте еще раз.",
                reply_markup=ADMIN_KEYBOARD
            )
            return ConversationHandler.END
    
    # подтверждение
    english_word = context.user_data['english_word']
    russian_word = storage.pending_words[update.effective_user.id]['russian']
    
    keyboard = [["✅ Да, отправить"], ["❌ Нет, отменить"]]
    reply_markup = ReplyKeyboardMarkup(keyboard, resize_keyboard=True)
    
    await update.message.reply_text(
        f"📨 <b>Подтверждение отправки</b>\n\n"
        f"Слово: <b>{english_word}</b> → <b>{russian_word}</b>\n"
        f"Получатель: {student_info}\n\n"
        f"Отправить задание?",
        parse_mode='HTML',
        reply_markup=reply_markup
    )
    
    return CONFIRM_WORD

async def confirm_word_sending(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Подтверждение и отправка слова"""
    choice = update.message.text
    user_id = update.effective_user.id
    
    if "отменить" in choice.lower():
        await update.message.reply_text(
            "Отправка отменена.",
            reply_markup=ADMIN_KEYBOARD
        )
        return ConversationHandler.END
    
    # Получаем данные слова
    word_data = storage.pending_words.get(user_id)
    if not word_data:
        await update.message.reply_text(
            "Ошибка: данные слова не найдены.",
            reply_markup=ADMIN_KEYBOARD
        )
        return ConversationHandler.END
    
    english_word = word_data['english']
    russian_word = word_data['russian']
    student_choice = context.user_data.get('student_choice', '')
    
    # определяем ID студента
    if student_choice == "👥 Всем студентам":
        student_ids = [sid for sid in storage.students.keys() if sid != config.ADMIN_ID]
        student_info = "всем студентам"
    else:
        try:
            student_id = int(student_choice.split("ID: ")[1].rstrip(")"))
            student_ids = [student_id]
            student_info = storage.students[student_id]['first_name']
        except:
            await update.message.reply_text(
                "Ошибка при определении студента.",
                reply_markup=ADMIN_KEYBOARD
            )
            return ConversationHandler.END
    
    # отправляем слово студентам
    sent_count = 0
    template = random.choice(QUESTION_TEMPLATES)
    question = template.format(word=russian_word)
    
    for student_id in student_ids:
        try:
            await context.bot.send_message(
                chat_id=student_id,
                text=f"📚 <b>Новое слово для изучения!</b>\n\n{question}\n\n"
                     f"<i>Отправьте перевод в ответном сообщении</i>",
                parse_mode='HTML'
            )
            sent_count += 1
            
            # сохраняем слово в базу
            storage.add_word({
                'english': english_word,
                'russian': russian_word,
                'student_id': student_id,
                'status': 'sent',
                'sent_date': datetime.now().strftime("%Y-%m-%d %H:%M")
            })
            
            # обновляем статистику студента
            if student_id in storage.students:
                storage.students[student_id]['words_sent'] += 1
            
        except Exception as e:
            logger.error(f"Не удалось отправить слово студенту {student_id}: {e}")
    
    # удаляем временные данные
    if user_id in storage.pending_words:
        del storage.pending_words[user_id]
    
    # отчет админу
    await update.message.reply_text(
        f"✅ <b>Задание отправлено!</b>\n\n"
        f"Слово: <b>{english_word}</b> → <b>{russian_word}</b>\n"
        f"Получатель: {student_info}\n"
        f"Отправлено: {sent_count} студентам\n\n"
        f"Студенты получили вопрос: <i>\"{question}\"</i>",
        parse_mode='HTML',
        reply_markup=ADMIN_KEYBOARD
    )
    
    return ConversationHandler.END

async def admin_students(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать список студентов (админ)"""
    if update.effective_user.id != config.ADMIN_ID:
        await update.message.reply_text("Эта команда только для администратора!")
        return
    
    if not storage.students:
        await update.message.reply_text(
            "📭 Студентов пока нет.\n"
            "Как только кто-то нажмет /start, он появится здесь."
        )
        return
    
    students_text = "📋 <b>Список студентов:</b>\n\n"
    
    for i, (student_id, student) in enumerate(storage.students.items(), 1):
        if student_id == config.ADMIN_ID:
            continue  # пропускаем админа
        
        student_words = storage.get_words_for_student(student_id)
        
        students_text += (
            f"{i}. <b>{student['first_name']}</b>\n"
            f"   ID: {student_id}\n"
            f"   Дата регистрации: {student['joined_date']}\n"
            f"   Слов отправлено: {len(student_words)}\n"
            f"   Выучено: {student.get('words_learned', 0)}\n\n"
        )
    
    students_text += f"Всего студентов: {len(storage.students) - 1}"
    
    await update.message.reply_text(students_text, parse_mode='HTML')

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Показать статистику (админ)"""
    if update.effective_user.id != config.ADMIN_ID:
        await update.message.reply_text("Эта команда только для администратора!")
        return
    
    stats_text = (
        "📊 <b>Статистика бота:</b>\n\n"
        f"👥 <b>Студенты:</b> {len(storage.students) - 1}\n"
        f"📚 <b>Слов в базе:</b> {len(storage.words)}\n"
        f"📅 <b>Дата запуска:</b> {datetime.now().strftime('%d.%m.%Y')}\n\n"
    )
    
    # статистика по активным студентам
    active_students = 0
    for student_id, student in storage.students.items():
        if student_id != config.ADMIN_ID and student.get('words_sent', 0) > 0:
            active_students += 1
    
    stats_text += f"🎯 <b>Активных студентов:</b> {active_students}\n"
    
    if storage.words:
        last_word = storage.words[-1]
        stats_text += (
            f"\n<b>Последнее добавленное слово:</b>\n"
            f"{last_word['english']} → {last_word['russian']}\n"
            f"Дата: {last_word.get('added_date', 'неизвестно')}"
        )
    
    await update.message.reply_text(stats_text, parse_mode='HTML')

# ОБРАБОТКА ОТВЕТОВ СТУДЕНТОВ

async def handle_student_answer(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка ответов от студентов"""
    user = update.effective_user
    user_id = user.id
    answer = update.message.text.strip()
    
    # игнорируем сообщения от админа (кроме команд)
    if user_id == config.ADMIN_ID:
        return
    
    # уведомляем админа
    try:
        await context.bot.send_message(
            chat_id=config.ADMIN_ID,
            text=f"📨 <b>Новый ответ от студента:</b>\n\n"
                 f"👤 <b>Студент:</b> {user.first_name}\n"
                 f"🆔 <b>ID:</b> {user_id}\n"
                 f"💬 <b>Ответ:</b> {answer}\n\n"
                 f"<i>Для ответа студенту перешлите это сообщение и добавьте свой комментарий</i>",
            parse_mode='HTML'
        )
    except Exception as e:
        logger.error(f"Не удалось уведомить админа: {e}")
    
    # подтверждаем получение ответа студенту
    await update.message.reply_text(
        "✅ <b>Ваш ответ получен!</b>\n\n"
        "Преподаватель проверит его и даст обратную связь.\n"
        "Ожидайте, пожалуйста! ⏳",
        parse_mode='HTML'
    )
    
    # обновляем статистику
    if user_id in storage.students:
        storage.students[user_id]['last_activity'] = datetime.now().strftime("%Y-%m-%d %H:%M")

#  ОТМЕНА ДИАЛОГА 

async def cancel_conversation(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Отмена текущего диалога"""
    user_id = update.effective_user.id
    
    # очищаем временные данные
    if user_id in storage.pending_words:
        del storage.pending_words[user_id]
    
    if user_id == config.ADMIN_ID:
        reply_markup = ADMIN_KEYBOARD
    else:
        reply_markup = None
    
    await update.message.reply_text(
        "Действие отменено.",
        reply_markup=reply_markup
    )
    
    return ConversationHandler.END

# ОБРАБОТКА СООБЩЕНИЙ ОТ АДМИНА К СТУДЕНТАМ

async def handle_admin_to_student(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Обработка пересланных сообщений от админа к студенту"""
    if update.effective_user.id != config.ADMIN_ID:
        return
    
    if update.message.forward_from:
        # сообщение переслано от студента
        student_id = update.message.forward_from.id
        
        if update.message.text and update.message.text.startswith('/'):
            return  # игнорируем команды
        
        # отправляем ответ студенту
        try:
            await context.bot.send_message(
                chat_id=student_id,
                text=f"📝 <b>Ответ от преподавателя:</b>\n\n{update.message.text}",
                parse_mode='HTML'
            )
            
            # обновляем статистику
            if student_id in storage.students:
                storage.students[student_id]['words_learned'] = \
                    storage.students[student_id].get('words_learned', 0) + 1
            
            await update.message.reply_text(
                f"✅ Ответ отправлен студенту (ID: {student_id})",
                reply_markup=ADMIN_KEYBOARD
            )
        except Exception as e:
            logger.error(f"Не удалось отправить ответ студенту: {e}")
            await update.message.reply_text(
                "❌ Не удалось отправить ответ студенту. "
                "Возможно, он заблокировал бота.",
                reply_markup=ADMIN_KEYBOARD
            )

# ОСНОВНАЯ ФУНКЦИЯ 

def main():
    """Запуск бота"""
    
    # создаем Application
    application = Application.builder().token(config.TOKEN).build()
    
    # сonversationHandler для добавления слов
    conv_handler = ConversationHandler(
        entry_points=[
            CommandHandler('add_word', admin_add_word),
            MessageHandler(filters.Regex('^➕ Добавить слово$'), admin_add_word)
        ],
        states={
            ADD_ENGLISH: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, add_english_word)
            ],
            ADD_RUSSIAN: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, add_russian_translation)
            ],
            CHOOSE_STUDENT: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, choose_student_for_word)
            ],
            CONFIRM_WORD: [
                MessageHandler(filters.TEXT & ~filters.COMMAND, confirm_word_sending)
            ],
        },
        fallbacks=[
            CommandHandler('cancel', cancel_conversation),
            MessageHandler(filters.Regex('^❌'), cancel_conversation)
        ]
    )
    
    # Обработчики команд
    application.add_handler(CommandHandler("start", start_command))
    application.add_handler(CommandHandler("help", help_command))
    application.add_handler(CommandHandler("progress", progress_command))
    application.add_handler(conv_handler)
    
    # Команды админа
    application.add_handler(CommandHandler("students", admin_students))
    application.add_handler(CommandHandler("stats", admin_stats))
    application.add_handler(MessageHandler(filters.Regex('^👥 Студенты$'), admin_students))
    application.add_handler(MessageHandler(filters.Regex('^📊 Статистика$'), admin_stats))
    application.add_handler(MessageHandler(filters.Regex('^❓ Помощь$'), help_command))
    
    # Обработка ответов студентов
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & ~filters.Regex('^[➕👥📊📝❓❌✅👤👥]'),
            handle_student_answer
        )
    )
    
    # Обработка сообщений админа к студентам (пересылка)
    application.add_handler(
        MessageHandler(
            filters.TEXT & ~filters.COMMAND & filters.FORWARDED,
            handle_admin_to_student
        )
    )
    
    # Запуск бота
    print("=" * 50)
    print("🤖 English Vocabulary Bot запущен!")
    print(f"👑 Админ ID: {config.ADMIN_ID}")
    print(f"📅 Дата: {datetime.now().strftime('%d.%m.%Y %H:%M')}")
    print("=" * 50)
    print("Логи:")
    
    application.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == '__main__':
    main()