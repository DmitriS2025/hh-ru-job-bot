import os
import json
import requests
from telebot import TeleBot, types
from dotenv import load_dotenv

# Загрузка переменных окружения из файла .env
load_dotenv()

# Инициализация бота с токеном из переменных окружения
bot = TeleBot(os.getenv('TELEGRAM_BOT_TOKEN'))
JSON_FAVORITES = 'favorites.json'

# Загрузка избранных вакансий из JSON-файла
def load_favorites():
    if os.path.exists(JSON_FAVORITES):
        with open(JSON_FAVORITES, 'r', encoding='utf-8') as f:
            try:
                return json.load(f)
            except json.JSONDecodeError:
                return {"favorites": []}
    return {"favorites": []}

# Сохранение избранных вакансий в JSON-файл
def save_favorites(data):
    with open(JSON_FAVORITES, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=4)

# Поиск вакансий на hh.ru
def search_hh_vacancies(keyword, page=0, per_page=20):
    """
    Выполняет поиск вакансий на hh.ru по ключевому слову.
    
    :param keyword: Ключевое слово для поиска
    :param page: Номер страницы (пагинация)
    :param per_page: Количество вакансий на странице
    :return: Список вакансий или None при ошибке
    """
    url = "https://api.hh.ru/vacancies"
    params = {
        'text': keyword,
        'page': page,
        'per_page': per_page,
        'search_field': 'name'
    }
    
    try:
        response = requests.get(url, params=params)
        response.raise_for_status()  # Проверка на ошибки HTTP
        return response.json()
    except requests.exceptions.RequestException as e:
        print(f"Ошибка при запросе к API hh.ru: {e}")
        return None

# Форматирование данных о вакансии для красивого вывода
def format_vacancy(vacancy):
    """
    Форматирует информацию о вакансии в читаемый текст.
    
    :param vacancy: Данные о вакансии из API
    :return: Отформатированная строка с информацией
    """
    title = vacancy.get('name', 'Название не указано')
    
    # Обработка данных о зарплате
    salary_data = vacancy.get('salary')
    if salary_data:
        salary_from = salary_data.get('from', '')
        salary_to = salary_data.get('to', '')
        currency = salary_data.get('currency', '')
        
        if salary_from and salary_to:
            salary = f"{salary_from} - {salary_to} {currency}"
        elif salary_from:
            salary = f"от {salary_from} {currency}"
        elif salary_to:
            salary = f"до {salary_to} {currency}"
        else:
            salary = "Зарплата не указана"
    else:
        salary = "Зарплата не указана"
    
    employer = vacancy.get('employer', {}).get('name', 'Работодатель не указан')
    url = vacancy.get('alternate_url', 'https://hh.ru')
    
    return (f"**{title}**\n\n"
            f"💵 *Зарплата:* {salary}\n"
            f"🏢 *Работодатель:* {employer}\n"
            f"🔗 [Ссылка на вакансию]({url})")

# Глобальные переменные для хранения состояния
user_states = {}
vacancies_cache = {}

# Обработчик команды /start
@bot.message_handler(commands=['start'])
def send_welcome(message):
    """
    Приветственное сообщение при запуске бота.
    """
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True)
    btn_search = types.KeyboardButton('🔍 Поиск вакансий')
    btn_favorites = types.KeyboardButton('⭐ Избранное')
    btn_help = types.KeyboardButton('❓ Помощь')
    markup.add(btn_search, btn_favorites, btn_help)
    
    bot.send_message(message.chat.id,
                    "👋 Привет! Я бот для поиска вакансий с hh.ru\n\n"
                    "Выберите действие:",
                    reply_markup=markup)

# Обработчик команды /help
@bot.message_handler(commands=['help'])
def send_help(message):
    """
    Отправляет справку по использованию бота.
    """
    help_text = (
        "📖 *Справка по использованию бота:*\n\n"
        "🔍 *Поиск вакансий:*\n"
        "— Нажмите 'Поиск вакансий'\n"
        "— Введите ключевые слова для поиска\n"
        "— Просматривайте результаты\n"
        "— Сохраняйте понравившиеся вакансии в избранное\n\n"
        "⭐ *Работа с избранным:*\n"
        "— Нажмите 'Избранное' для просмотра\n"
        "— Удаляйте вакансии из избранного\n\n"
        "⚙ *Основные команды:*\n"
        "/start - Перезапустить бота\n"
        "/help - Показать справку"
    )
    bot.send_message(message.chat.id, help_text, parse_mode='Markdown')

# Обработчик текстовых сообщений
@bot.message_handler(content_types=['text'])
def handle_text(message):
    """
    Обрабатывает текстовые сообщения от пользователя.
    """
    if message.text == '🔍 Поиск вакансий':
        bot.send_message(message.chat.id, "Введите ключевые слова для поиска:")
        user_states[message.chat.id] = 'waiting_search_query'
    
    elif message.text == '⭐ Избранное':
        show_favorites(message)
    
    elif message.text == '❓ Помощь':
        send_help(message)
    
    elif user_states.get(message.chat.id) == 'waiting_search_query':
        # Поиск вакансий по запросу пользователя
        bot.send_message(message.chat.id, "🔎 Ищу вакансии...")
        search_query = message.text
        search_results = search_hh_vacancies(search_query)
        
        if search_results and 'items' in search_results and search_results['items']:
            vacancies_cache[message.chat.id] = {
                'vacancies': search_results['items'],
                'current_index': 0,
                'query': search_query,
                'page': 0
            }
            user_states[message.chat.id] = 'browsing_vacancies'
            show_vacancy(message.chat.id, 0)
        else:
            bot.send_message(message.chat.id, 
                           "😞 По вашему запросу ничего не найдено. Попробуйте другие ключевые слова.")
            user_states[message.chat.id] = None
    
    else:
        bot.send_message(message.chat.id, 
                       "Я не понимаю эту команду. Используйте кнопки меню или /help для справки.")

# Показ вакансии
def show_vacancy(chat_id, index):
    """
    Показывает вакансию по указанному индексу.
    
    :param chat_id: ID чата
    :param index: Индекс вакансии в кэше
    """
    user_data = vacancies_cache.get(chat_id)
    if not user_data or index >= len(user_data['vacancies']):
        bot.send_message(chat_id, "Вакансии закончились! Начните новый поиск.")
        return
    
    vacancy = user_data['vacancies'][index]
    formatted_text = format_vacancy(vacancy)
    
    markup = types.InlineKeyboardMarkup()
    
    # Кнопка "Следующая"
    if index < len(user_data['vacancies']) - 1:
        next_btn = types.InlineKeyboardButton("➡️ Следующая", callback_data=f"next_{index+1}")
    else:
        next_btn = types.InlineKeyboardButton("🔍 Новый поиск", callback_data="new_search")
    
    # Кнопка "Сохранить"
    save_btn = types.InlineKeyboardButton("⭐ Сохранить", callback_data=f"save_{vacancy['id']}")
    markup.row(save_btn, next_btn)
    
    bot.send_message(chat_id, formatted_text, 
                   reply_markup=markup, parse_mode='Markdown')

# Показ избранных вакансий
def show_favorites(message):
    """
    Показывает избранные вакансии пользователя.
    """
    favorites_data = load_favorites()
    if not favorites_data['favorites']:
        bot.send_message(message.chat.id, "В вашем избранном пока нет вакансий.")
        return
    
    for vacancy in favorites_data['favorites']:
        formatted_text = (f"⭐ *{vacancy['title']}*\n\n"
                         f"💵 *Зарплата:* {vacancy['salary']}\n"
                         f"🏢 *Работодатель:* {vacancy['employer']}\n"
                         f"🔗 [Ссылка на вакансию]({vacancy['url']})")
        
        markup = types.InlineKeyboardMarkup()
        delete_btn = types.InlineKeyboardButton(
            "🗑️ Удалить", 
            callback_data=f"delete_{vacancy['id']}"
        )
        markup.add(delete_btn)
        
        bot.send_message(message.chat.id, formatted_text, 
                       reply_markup=markup, parse_mode='Markdown')

# Обработчик callback-запросов от inline-кнопок
@bot.callback_query_handler(func=lambda call: True)
def handle_callback(call):
    """
    Обрабатывает нажатия на inline-кнопки.
    """
    chat_id = call.message.chat.id
    
    if call.data.startswith('next_'):
        index = int(call.data.split('_')[1])
        show_vacancy(chat_id, index)
        bot.answer_callback_query(call.id)
    
    elif call.data == 'new_search':
        bot.send_message(chat_id, "Введите ключевые слова для нового поиска:")
        user_states[chat_id] = 'waiting_search_query'
        bot.answer_callback_query(call.id)
    
    elif call.data.startswith('save_'):
        vacancy_id = call.data.split('_')[1]
        user_data = vacancies_cache.get(chat_id)
        
        if user_data:
            vacancy = next((v for v in user_data['vacancies'] if v['id'] == vacancy_id), None)
            if vacancy:
                save_vacancy_to_favorites(chat_id, vacancy)
                bot.answer_callback_query(call.id, "✅ Вакансия сохранена в избранное!")
            else:
                bot.answer_callback_query(call.id, "❌ Ошибка при сохранении")
    
    elif call.data.startswith('delete_'):
        vacancy_id = call.data.split('_')[1]
        remove_vacancy_from_favorites(chat_id, vacancy_id)
        bot.answer_callback_query(call.id, "✅ Вакансия удалена из избранного!")
        bot.delete_message(chat_id, call.message.message_id)

# Сохранение вакансии в избранное
def save_vacancy_to_favorites(chat_id, vacancy):
    """
    Сохраняет вакансию в избранное.
    
    :param chat_id: ID чата
    :param vacancy: Данные вакансии
    """
    favorites_data = load_favorites()
    
    # Проверка на дубликат
    if any(v['id'] == vacancy['id'] for v in favorites_data['favorites']):
        return
    
    # Форматирование данных о зарплате
    salary_data = vacancy.get('salary', {})
    if salary_data:
        salary_from = salary_data.get('from', '')
        salary_to = salary_data.get('to', '')
        currency = salary_data.get('currency', '')
        
        if salary_from and salary_to:
            salary = f"{salary_from} - {salary_to} {currency}"
        elif salary_from:
            salary = f"от {salary_from} {currency}"
        elif salary_to:
            salary = f"до {salary_to} {currency}"
        else:
            salary = "Не указана"
    else:
        salary = "Не указана"
    
    # Добавление вакансии в избранное
    favorites_data['favorites'].append({
        'id': vacancy['id'],
        'title': vacancy.get('name', 'Без названия'),
        'salary': salary,
        'employer': vacancy.get('employer', {}).get('name', 'Не указан'),
        'url': vacancy.get('alternate_url', 'https://hh.ru')
    })
    
    save_favorites(favorites_data)

# Удаление вакансии из избранного
def remove_vacancy_from_favorites(chat_id, vacancy_id):
    """
    Удаляет вакансию из избранного.
    
    :param chat_id: ID чата
    :param vacancy_id: ID вакансии
    """
    favorites_data = load_favorites()
    favorites_data['favorites'] = [
        v for v in favorites_data['favorites'] 
        if v['id'] != vacancy_id
    ]
    save_favorites(favorites_data)

# Запуск бота
if __name__ == '__main__':
    print("Бот запущен...")
    bot.infinity_polling()