import time
import telebot
from telebot import types
import sqlite3
import random


API_TOKEN = "7564200413:AAFf9ZJL9dZaExkqMGcAlPaw8oHlu7DLqj4"
bot = telebot.TeleBot(API_TOKEN)
DB_PATH = "users.db"


def init_database():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            wave INTEGER DEFAULT 1,
            gold INTEGER DEFAULT 150,
            wall_hp INTEGER DEFAULT 100,
            max_wall_hp INTEGER DEFAULT 100,
            knights INTEGER DEFAULT 0,
            archers INTEGER DEFAULT 0,
            mages INTEGER DEFAULT 0
        )
    ''')
    conn.commit()
    conn.close()


def get_user_data(user_id):
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()
    conn.close()
    return result


def save_user_data(user_id, wave, gold, wall_hp, max_wall_hp, knights, archers, mages): # Сохранение данных игрока в БД
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute('''
        INSERT OR REPLACE INTO users 
        (user_id, wave, gold, wall_hp, max_wall_hp, knights, archers, mages)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?)
    ''', (user_id, wave, gold, wall_hp, max_wall_hp, knights, archers, mages))
    conn.commit()
    conn.close()


def delete_user_data(user_id): # Удаление данных игрока (при проигрыше)
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    cursor.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
    conn.commit()
    conn.close()


UNIT_STATS = { # Характеристики всех типов юнитов
    "knight": {"name": "Рыцарь", "cost": 50, "hp": 20, "dmg": 5},
    'archer': {'name': "Лучник", "cost": 80, "hp": 10, "dmg": 12},
    'mage': {'name': "Маг", "cost": 150, "hp": 5, "dmg": 30}
}
WALL_UPGRADE_COST = 100 # Стоимость улучшения стены
WALL_REPAIR_COST = 20 # Стоимость и количество восстанавливаемого HP при починке
WALL_REPAIR_AMOUNT = 50 # Стоимость и количество восстанавливаемого HP при починке


# КЛАСС ИГРОКА - хранит все данные и действия игрока
class Player:
    def __init__(self, user_id):
        self.user_id = user_id
        user_data = get_user_data(self.user_id)

        if not user_data:
            # Создаем нового игрока с начальными параметрами
            self.wave = 1
            self.gold = 150
            self.wall_hp = 100
            self.max_wall_hp = 100
            self.units = {
                'knight': 0,
                'archer': 0,
                'mage': 0
            }
            self.save() # Сохраняем в БД
        else:
            # Загружаем существующего игрока из БД
            self.wave = user_data[1]
            self.gold = user_data[2]
            self.wall_hp = user_data[3]
            self.max_wall_hp = user_data[4]
            self.units = {
                'knight': user_data[5],
                'archer': user_data[6],
                'mage': user_data[7]
            }

    # Сохраняем текущее состояние игрока
    def save(self):
        save_user_data(
            self.user_id,
            self.wave,
            self.gold,
            self.wall_hp,
            self.max_wall_hp,
            self.units['knight'],
            self.units['archer'],
            self.units['mage']
        )

    # Сброс прогресса при проигрыше
    def reset_progress(self):
        delete_user_data(self.user_id)
        self.__init__(self.user_id)

    # Покупка юнита
    def buy_unit(self, unit_type):
        cost = UNIT_STATS[unit_type]['cost']
        if self.gold >= cost:
            self.gold -= cost
            self.units[unit_type] += 1
            self.save()
            return True, f"Вы наняли {UNIT_STATS[unit_type]['name']}!"
        return False, "Недостаточно золота!"

    def repair_wall(self):     # Починка стены
        if self.wall_hp >= self.max_wall_hp:
            return False, "Стена полностью цела."
        if self.gold >= WALL_REPAIR_COST:
            self.gold -= WALL_REPAIR_COST
            self.wall_hp = min(self.max_wall_hp, self.wall_hp + WALL_REPAIR_AMOUNT)
            self.save()
            return True, f"Стена починена! HP: {self.wall_hp} / {self.max_wall_hp}"
        return False, "Недостаточно золота."

    def upgrade_wall(self):     # Улучшение стены (увеличивает максимальное HP)
        if self.gold >= WALL_UPGRADE_COST:
            self.gold -= WALL_UPGRADE_COST
            self.max_wall_hp += 50
            self.wall_hp += 50
            self.save()
            return True, f"Стена улучшена! Макс HP: {self.max_wall_hp}"
        return False, "Недостаточно золота."


class BattleEngine:     # КЛАСС БИТВЫ - управляет сражением
    def __init__(self, player: Player):
        self.player = player

    def generate_enemies(self):    # Генерация врагов в зависимости от волны
        wave = self.player.wave
        enemies = []  # Гоблины - появляются всегда
        num_goblins = wave * 3
        for _ in range(num_goblins):
            enemies.append({'type': 'goblin', 'hp': 5 + wave, 'dmg': 2})  # Орки - с 3 волны
        if wave >= 3:
            num_orcs = int(wave / 2)
            for _ in range(num_orcs):
                enemies.append({"type": "orc", "hp": 25 + (wave * 2), "dmg": 8})  # Тараны - с 5 волны (бьют по стене)
        if wave >= 5:
            num_rams = int(wave / 4)
            for _ in range(num_rams):
                enemies.append({'type': 'ram', 'hp': 40 + (wave * 5), 'dmg': 20})
        return enemies

    def run_simulation(self):     # Симуляция боя
        enemies = self.generate_enemies()
        initial_enemies_count = len(enemies)
        rounds = 0
        knights_lost = 0 # Бой идет пока есть враги и стена цела

        # Маги наносят урон всем врагам сразу (магический урон)
        while enemies and self.player.wall_hp > 0:
            rounds += 1

            mage_dmg = self.player.units['mage'] * UNIT_STATS['mage']['dmg']
            if mage_dmg > 0:
                for e in enemies:
                    e['hp'] -= mage_dmg
             # Убираем мертвых врагов
            enemies = [e for e in enemies if e['hp'] > 0]

            if not enemies:
                break

            # Физический урон (лучники и рыцари)
            total_phys_dmg = (self.player.units['archer'] * UNIT_STATS['archer']['dmg']) + \
                             (self.player.units['knight'] * UNIT_STATS['knight']['dmg'])

            # Распределяем урон по врагам
            while total_phys_dmg > 0 and enemies:
                target = enemies[0]
                if total_phys_dmg >= target['hp']:
                    total_phys_dmg -= target['hp']
                    enemies.pop(0)
                else:
                    target['hp'] -= total_phys_dmg
                    total_phys_dmg = 0

            if not enemies:
                break

            # Враги атакуют
            for e in enemies:
                dmg = e['dmg']
                if e['type'] == 'ram':
                    # Таран бьет прямо по стене
                    self.player.wall_hp -= dmg
                else:
                    # Обычные враги сначала пытаются убить рыцарей
                    if self.player.units['knight'] > 0:
                        kill_chance = min(dmg / UNIT_STATS['knight']['hp'], 1.0)
                        if random.random() < kill_chance:
                            self.player.units['knight'] -= 1
                            knights_lost += 1
                    else:
                        # Если рыцарей нет, бьют по стене
                        self.player.wall_hp -= dmg

            if self.player.wall_hp <= 0:
                break

        # Определяем результат битвы
        won = self.player.wall_hp > 0
        reward = 0

        if won:
            # Победа: начисляем награду и увеличиваем волну
            reward = initial_enemies_count * 5 + (self.player.wave * 10)
            self.player.gold += reward
            self.player.wave += 1
            self.player.save()
            return {'status': 'win', 'reward': reward, 'knights_lost': knights_lost, 'wall_hp': self.player.wall_hp}
        else:
            # Поражение: сбрасываем прогресс
            self.player.reset_progress()
            return {'status': 'lose', 'wave': self.player.wave}

# Обработчик команды /start
@bot.message_handler(commands=['start'])
def send_welcome(message):
    Player(message.from_user.id)
    # Создаем клавиатуру с кнопками
    markup = types.ReplyKeyboardMarkup(resize_keyboard=True, row_width=2)
    markup.add(types.KeyboardButton("В бой"), types.KeyboardButton("Замок"))
    markup.add(types.KeyboardButton("Статистика"))
    bot.send_message(message.chat.id,
                     "🏰 **Castle Keeper Bot**\n\nЗащищай стены, нанимай войска.\n"
                     "⚠️ **Внимание:** Это Roguelike. Если стена падет, прогресс сбросится!",
                     reply_markup=markup, parse_mode='Markdown')

# Показ статистики игрока
@bot.message_handler(func=lambda m: m.text == "Статистика")
def stats(message):
    p = Player(message.from_user.id)
    text = (f" **Статистика**\n\n"
            f"🌊 Волна: {p.wave}\n"
            f"💰 Золото: {p.gold}\n"
            f"🧱 Стена: {p.wall_hp}/{p.max_wall_hp}\n"
            f"⚔️ Рыцари: {p.units['knight']}\n"
            f"🏹 Лучники: {p.units['archer']}\n"
            f"🔮 Маги: {p.units['mage']}")
    bot.send_message(message.chat.id, text, parse_mode='Markdown')

# Меню замка (магазин)
@bot.message_handler(func=lambda m: m.text == "Замок")
def shop(message):
    p = Player(message.from_user.id)
    # Создаем кнопки с inline-кнопками
    markup = types.InlineKeyboardMarkup(row_width=2)
    btn1 = types.InlineKeyboardButton(f"⚔️ Рыцарь ({UNIT_STATS['knight']['cost']}💰)", callback_data="buy_knight")
    btn2 = types.InlineKeyboardButton(f"🏹 Лучник ({UNIT_STATS['archer']['cost']}💰)", callback_data="buy_archer")
    btn3 = types.InlineKeyboardButton(f"🔮 Маг ({UNIT_STATS['mage']['cost']}💰)", callback_data="buy_mage")
    btn4 = types.InlineKeyboardButton(f"🔧 Починить ({WALL_REPAIR_COST}💰)", callback_data="repair_wall")
    btn5 = types.InlineKeyboardButton(f"⬆️ Укрепить ({WALL_UPGRADE_COST}💰)", callback_data="upgrade_wall")
    markup.add(btn1, btn2, btn3, btn4, btn5)

    bot.send_message(message.chat.id,
                     f"🏰 **Ваш замок**\n\n💰 Золото: {p.gold}\n🧱 Стена: {p.wall_hp}/{p.max_wall_hp}",
                     reply_markup=markup, parse_mode='Markdown')


# Обработчик нажатий на inline-кнопки
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    p = Player(call.from_user.id)
    msg = ""
    success = False

    # Выполняем действие в зависимости от нажатой кнопки
    if call.data == "buy_knight":
        success, msg = p.buy_unit('knight')
    elif call.data == "buy_archer":
        success, msg = p.buy_unit('archer')
    elif call.data == "buy_mage":
        success, msg = p.buy_unit('mage')
    elif call.data == "repair_wall":
        success, msg = p.repair_wall()
    elif call.data == "upgrade_wall":
        success, msg = p.upgrade_wall()

    # Отправляем уведомление о результате
    bot.answer_callback_query(call.id, msg, show_alert=False)

    # Обновляем сообщение с новыми данными
    try:
        new_text = f"🏰 **Ваш замок**\n\n💰 Золото: {p.gold}\n🧱 Стена: {p.wall_hp}/{p.max_wall_hp}"
        bot.edit_message_text(new_text, call.message.chat.id, call.message.message_id,
                              reply_markup=call.message.reply_markup, parse_mode='Markdown')
    except Exception as e:
        pass  # Игнорируем ошибки при обновлении

# Начало битвы
@bot.message_handler(func=lambda m: m.text == "В бой")
def battle(message):
    p = Player(message.from_user.id)
    bot.send_message(message.chat.id, f"⚔️ **Волна {p.wave} начинается!** ⚔️", parse_mode='Markdown')
    time.sleep(1) # Небольшая задержка для атмосферы

    # Запускаем битву
    engine = BattleEngine(p)
    res = engine.run_simulation()

    if res['status'] == 'win':
        # Сообщение о победе
        response = (f"✅ **Победа!** ✅\n\n"
                    f"💰 +{res['reward']} золота\n"
                    f"💀 Потери: {res['knights_lost']} рыцарей\n"
                    f"🧱 Стена: {res['wall_hp']}/{p.max_wall_hp}")
        bot.send_message(message.chat.id, response, parse_mode='Markdown')
    else:
        # Сообщение о поражении
        bot.send_message(message.chat.id,
                         f"💀 **GAME OVER** 💀\n\nЗамок пал на волне {res['wave']}.\nПрогресс сброшен.\n"
                         f"Используй /start чтобы начать заново!",
                         parse_mode='Markdown')

# Запуск бота
if __name__ == "__main__":
    # Инициализируем базу данных
    init_database()

    try:
        # Запускаем бота
        bot.infinity_polling()
    except Exception as e:
        print(f"❌ Error: {e}")