"""Логика заказа: проверка данных, расчёт суммы по своему меню и текст для админа. Без сети."""
import html
import re
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

# Должно совпадать с меню на сайте. Цены берём отсюда, а не от браузера клиента.
MENU = {
    'fir-barbecue': ('Шаверма барбекю', 475, True),
    'fir-mushroom': ('Шаверма с грибами', 475, True),
    'fir-superchees': ('Шаверма сырный суперчиз', 475, True),
    'fir-arabic': ('Шаверма арабская в лаваше', 455, True),
    'fir-mexican': ('Шаверма мексиканская острая', 425, True),
    'fir-double-potato': ('Шаверма двойная с картошкой', 480, True),
    'kla-mini': ('Шаверма мини классическая', 299, True),
    'kla-lavash': ('Шаверма в лаваше классическая', 399, True),
    'kla-double-meat': ('Шаверма двойная с мясом', 499, True),
    'kla-cheese': ('Шаверма в сырном лаваше', 425, True),
    'kla-pita': ('Шаверма в пите', 375, True),
    'tar-arabic': ('Арабский на тарелке', 520, True),
    'tar-plate': ('Шаверма на тарелке', 520, True),
    'fal-lavash': ('Фалафель в лаваше', 375, True),
    'fal-pita': ('Фалафель в пите', 370, True),
    'fal-plate': ('Фалафель на тарелке', 425, True),
    'hot-lavash': ('Хот-дог в лаваше', 375, False),
    'hot-plate': ('Хот-дог на тарелке', 425, False),
    'gar-potato': ('Картошка по-деревенски', 130, False),
    'gar-salad': ('Салат', 130, False),
    'drk-tea': ('Чай', 50, False),
    'drk-espresso': ('Эспрессо', 100, False),
    'drk-americano': ('Американо', 100, False),
    'drk-cap-02': ('Капучино 0,2 л', 120, False),
    'drk-cap-03': ('Капучино 0,3 л', 150, False),
    'drk-latte-02': ('Латте 0,2 л', 120, False),
    'drk-latte-03': ('Латте 0,3 л', 150, False),
    'drk-morse-02': ('Морс 0,2 л', 60, False),
    'drk-morse-03': ('Морс 0,3 л', 80, False),
    'drk-juice': ('Сок', 80, False),
    'drk-water': ('Вода', 80, False),
    'drk-lemonade-03': ('Лимонад 0,3 л', 120, False),
    'drk-lemonade-05': ('Лимонад 0,5 л', 130, False),
    'drk-iced-tea': ('Чай холодный', 130, False),
    'sou-cheese': ('Сырный соус', 50, False),
    'sou-bbq': ('Барбекю соус', 50, False),
    'sou-ketchup': ('Кетчуп', 50, False),
    'sou-hot': ('Острый соус', 50, False),
    'sou-garlic': ('Чесночный соус', 50, False),
    'sou-jalapeno': ('Халапеньо', 30, False),
    'sou-mushroom': ('Грибы шампиньоны', 50, False),
}
# Регулируемые ингредиенты: (название, стандартное количество). Порядок как на сайте.
INGREDIENTS = [('Огурцы', 1), ('Помидоры', 1), ('Халапеньо', 0), ('Соус', 1), ('Морковь по-корейски', 1)]
PHONE_RE = re.compile(r'^\+?[\d\s()\-]{10,20}$')
COMMENT_MAX = 300
TZ = ZoneInfo('Europe/Moscow')


class OrderError(ValueError):
    pass


def rub(n):
    return f"{n:,}".replace(',', ' ') + ' ₽'


def new_id():
    return secrets.token_hex(3).upper()


def validate(data):
    """Проверяет присланный заказ и возвращает (имя, телефон, очищенные позиции)."""
    if not isinstance(data, dict):
        raise OrderError('Неверный формат заказа')
    name = str(data.get('name', '')).strip()
    phone = str(data.get('phone', '')).strip()
    comment = str(data.get('comment') or '').strip()[:COMMENT_MAX]
    if not 2 <= len(name) <= 40:
        raise OrderError('Укажите имя (от 2 до 40 символов)')
    if not PHONE_RE.match(phone) or not 10 <= len(re.sub(r'\D', '', phone)) <= 15:
        raise OrderError('Укажите телефон')
    items = data.get('items')
    if not isinstance(items, list) or not 1 <= len(items) <= 30:
        raise OrderError('Корзина пуста')
    clean = []
    for it in items:
        if not isinstance(it, dict) or it.get('id') not in MENU:
            raise OrderError('Неизвестная позиция в заказе')
        q = it.get('q')
        if not isinstance(q, int) or not 1 <= q <= 20:
            raise OrderError('Неверное количество')
        has_ing = MENU[it['id']][2]
        mods = None
        if has_ing and it.get('mods') is not None:
            m = it['mods']
            if isinstance(m, list) and len(m) == len(INGREDIENTS) - 1:
                m = m + [INGREDIENTS[-1][1]]  # старая версия сайта без нового пункта
            if (not isinstance(m, list) or len(m) != len(INGREDIENTS)
                    or not all(isinstance(x, int) and 0 <= x <= 5 for x in m)):
                raise OrderError('Неверный состав позиции')
            mods = m
        clean.append({'id': it['id'], 'q': q, 'mods': mods})
    return name, phone, clean, comment


def changes(mods):
    """Что убрать и что добавить относительно стандартного состава."""
    out = []
    for (name, std), m in zip(INGREDIENTS, mods):
        if m == std:
            continue
        low = name.lower()
        if m == 0:
            out.append(f'➖ убрать: {low}')
        elif m > std:
            out.append(f'➕ добавить: {low} ×{m - std}')
        else:
            out.append(f'✏️ меньше: {low}, {m} вместо {std}')
    return out


def build(order_id, name, phone, items, comment='', now=None):
    """Текст заказа для админа (HTML для Telegram) и итоговая сумма."""
    now = now or datetime.now(TZ)
    lines, total = [], 0
    for n, it in enumerate(items, 1):
        title, price, _ = MENU[it['id']]
        total += price * it['q']
        lines.append(f"{n}. <b>{html.escape(title)}</b> ×{it['q']} — {rub(price * it['q'])}")
        if it['mods'] is not None:
            ch = changes(it['mods'])
            if ch:
                lines.extend('    ' + c for c in ch)
            else:
                lines.append('    состав стандартный')
    head = (
        f"🆕 <b>Заказ {order_id}</b> · самовывоз\n"
        f"🕒 {now:%d.%m %H:%M}\n\n"
        f"👤 {html.escape(name)}\n"
        f"📞 {html.escape(phone)}\n"
    )
    if comment:
        head += f"💬 {html.escape(comment)}\n"
    text = head + '\n' + '\n'.join(lines) + f"\n\n💰 <b>Итого: {rub(total)}</b>"
    return text, total
