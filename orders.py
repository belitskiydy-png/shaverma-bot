"""Логика заказа: проверка данных, расчёт суммы по своему меню и текст для админа. Без сети."""
import html
import re
import secrets
from datetime import datetime
from zoneinfo import ZoneInfo

# Должно совпадать с меню на сайте. Цены берём отсюда, а не от браузера клиента.
MENU = {
    'falafel-lavash':   ('Фалафель в лаваше', 350, True),
    'falafel-plate':    ('Фалафель на тарелке', 420, True),
    'shav-barbecue':    ('Шаверма барбекю', 520, True),
    'shav-pita':        ('Шаверма в пите', 440, True),
    'shav-plate':       ('Шаверма на тарелке', 600, True),
    'shav-original':    ('Шаверма оригинальная', 500, True),
    'shav-supercheese': ('Шаверма суперчиз', 525, True),
    'shav-cheese':      ('Шаверма сырная', 500, True),
    'salad-carrot':     ('Морковь по-корейски', 250, False),
    'salad-vitamin':    ('Салат витаминный', 250, False),
    'salad-veg':        ('Салат овощной', 250, False),
    'cola-500':         ('Coca-Cola 500 мл', 160, False),
    'cola-330':         ('Coca-Cola 330 мл', 140, False),
    'morse-currant':    ('Морс чёрная смородина', 100, False),
    'fries':            ('Картофель фри', 200, False),
}
# Регулируемые ингредиенты: (название, стандартное количество). Порядок как на сайте.
INGREDIENTS = [('Огурцы', 1), ('Помидоры', 1), ('Халапеньо', 0), ('Соус', 1), ('Морковь по-корейски', 1)]
PHONE_RE = re.compile(r'^\+?[\d\s()\-]{10,20}$')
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
    return name, phone, clean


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


def build(order_id, name, phone, items, now=None):
    """Текст заказа для админа (HTML для Telegram) и итоговая сумма."""
    now = now or datetime.now(TZ)
    lines, total = [], 0
    for n, it in enumerate(items, 1):
        title, price, _ = MENU[it['id']]
        total += price * it['q']
        lines.append(f"{n}. <b>{html.escape(title)}</b> ×{it['q']} — {rub(price * it['q'])}")
        if it['mods'] is not None:
            ch = changes(it['mods'])
            lines.extend('    ' + c for c in ch) if ch else lines.append('    состав стандартный')
    text = (
        f"🆕 <b>Заказ {order_id}</b> · самовывоз\n"
        f"🕒 {now:%d.%m %H:%M}\n\n"
        f"👤 {html.escape(name)}\n"
        f"📞 {html.escape(phone)}\n\n"
        + '\n'.join(lines)
        + f"\n\n💰 <b>Итого: {rub(total)}</b>"
    )
    return text, total
