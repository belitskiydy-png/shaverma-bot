"""Сервер заказов: принимает заказ с сайта и отправляет его админу в Telegram."""
import json
import logging
import os
import time
import urllib.request
from collections import defaultdict, deque

from flask import Flask, jsonify, request

import orders

TOKEN = os.environ.get('TELEGRAM_TOKEN', '')
CHAT_ID = os.environ.get('TELEGRAM_CHAT_ID', '')
# Адреса сайта, которым разрешено слать заказы, через запятую: https://shaverma.example
ALLOWED = {o.strip().rstrip('/') for o in os.environ.get('ALLOWED_ORIGINS', '').split(',') if o.strip()}
RATE_LIMIT = 5        # заказов с одного IP...
RATE_WINDOW = 600     # ...за это количество секунд
_hits = defaultdict(deque)

app = Flask(__name__)
logging.basicConfig(level=logging.INFO)


@app.after_request
def cors(resp):
    origin = request.headers.get('Origin', '')
    if origin in ALLOWED:
        resp.headers['Access-Control-Allow-Origin'] = origin
        resp.headers['Access-Control-Allow-Methods'] = 'POST, OPTIONS'
        resp.headers['Access-Control-Allow-Headers'] = 'Content-Type'
        resp.headers['Vary'] = 'Origin'
    return resp


def rate_ok(ip):
    now = time.time()
    q = _hits[ip]
    while q and now - q[0] > RATE_WINDOW:
        q.popleft()
    if len(q) >= RATE_LIMIT:
        return False
    q.append(now)
    return True


def send_telegram(text):
    body = json.dumps({
        'chat_id': CHAT_ID,
        'text': text,
        'parse_mode': 'HTML',
        'disable_web_page_preview': True,
    }).encode('utf-8')
    req = urllib.request.Request(
        f'https://api.telegram.org/bot{TOKEN}/sendMessage',
        data=body,
        headers={'Content-Type': 'application/json'},
    )
    with urllib.request.urlopen(req, timeout=10) as r:
        return bool(json.load(r).get('ok'))


@app.route('/')
def health():
    return 'ok'


@app.route('/order', methods=['POST', 'OPTIONS'])
def order():
    if request.method == 'OPTIONS':
        return ('', 204)
    if not TOKEN or not CHAT_ID:
        return jsonify(ok=False, error='Сервер не настроен'), 500
    ip = request.headers.get('X-Forwarded-For', request.remote_addr or '').split(',')[0].strip()
    if not rate_ok(ip):
        return jsonify(ok=False, error='Слишком много заказов, попробуйте позже'), 429
    try:
        name, phone, items, comment = orders.validate(request.get_json(silent=True))
    except orders.OrderError as e:
        return jsonify(ok=False, error=str(e)), 400
    oid = orders.new_id()
    text, total = orders.build(oid, name, phone, items, comment)
    try:
        sent = send_telegram(text)
    except Exception:
        app.logger.exception('Не удалось отправить в Telegram')
        sent = False
    if not sent:
        return jsonify(ok=False, error='Не удалось отправить заказ'), 502
    return jsonify(ok=True, id=oid, total=total)
