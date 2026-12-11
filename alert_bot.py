import websocket
import json
import time
import threading
import requests
import os
from flask import Flask

# --- НАСТРОЙКИ ---
SYMBOL = "paxgusdt" # Следим за золотом PAXG
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "ТВОЙ_ТОКЕН")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "-1002451168148")
THREAD_ID = int(os.environ.get("THREAD_ID", 34))

TRACKED_LEVELS = {}
MSG_COUNT = 0 # Счетчик для отладки

def send_alert(text):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {
        "chat_id": TELEGRAM_CHAT_ID,
        "text": text,
        "parse_mode": "HTML",
        "message_thread_id": THREAD_ID
    }
    try:
        requests.post(url, json=payload)
    except Exception as e:
        print(f"ОШИБКА ОТПРАВКИ В ТГ: {e}")

def on_message(ws, message):
    global MSG_COUNT
    MSG_COUNT += 1
    
    data = json.loads(message)
    bids = data.get('bids', [])
    asks = data.get('asks', [])
    
    if not bids or not asks: return

    top_bids = bids[:10]
    top_asks = asks[:10]
    all_volumes = [float(b[1]) for b in top_bids] + [float(a[1]) for a in top_asks]
    avg_volume = sum(all_volumes) / len(all_volumes) if all_volumes else 0
    current_time = time.time()
    
    # Выводим в логи средний объем раз в 500 сообщений (чтобы видеть, что бот жив)
    if MSG_COUNT % 500 == 0:
        print(f"[{MSG_COUNT} сообщений] Бот смотрит стакан. Текущий средний объем: {round(avg_volume, 2)} PAXG")

    # Проверяем покупки
    for price_str, vol_str in top_bids:
        price, vol = float(price_str), float(vol_str)
        if vol > avg_volume * 5 and price not in TRACKED_LEVELS:
            TRACKED_LEVELS[price] = current_time
            msg = f"🚨 <b>Полка на ПОКУПКУ</b> (PAXG)\nЦена: {price}\nОбъем: {vol} (x{round(vol/avg_volume, 1)} выше среднего)"
            print(f"!!! СРАБОТАЛ АЛЕРТ: {msg}")
            send_alert(msg)

    # Проверяем продажи
    for price_str, vol_str in top_asks:
        price, vol = float(price_str), float(vol_str)
        if vol > avg_volume * 5 and price not in TRACKED_LEVELS:
            TRACKED_LEVELS[price] = current_time
            msg = f"🚨 <b>Полка на ПРОДАЖУ</b> (PAXG)\nЦена: {price}\nОбъем: {vol} (x{round(vol/avg_volume, 1)} выше среднего)"
            print(f"!!! СРАБОТАЛ АЛЕРТ: {msg}")
            send_alert(msg)

    # Проверяем спуфинг (исчезновение)
    current_prices = [float(p) for p, _ in top_bids] + [float(p) for p, _ in top_asks]
    for tracked_price, start_time in list(TRACKED_LEVELS.items()):
        if tracked_price not in current_prices:
            lifespan = current_time - start_time
            if lifespan < 10:
                msg = f"💨 <b>Фейковая полка</b> (PAXG)\nЦена: {tracked_price}\nИсчезла за {round(lifespan, 1)} сек."
                print(f"!!! СРАБОТАЛ АЛЕРТ: {msg}")
                send_alert(msg)
            else:
                msg = f"✅ <b>Полка отработана</b> (PAXG)\nЦена: {tracked_price}\nЗаявка стояла {round(lifespan, 1)} сек."
                print(f"!!! СРАБОТАЛ АЛЕРТ: {msg}")
                send_alert(msg)
            del TRACKED_LEVELS[tracked_price]

def on_error(ws, error):
    print(f"КРИТИЧЕСКАЯ ОШИБКА WEBSOCKET: {error}")

def on_close(ws, close_status_code, close_msg):
    print("СОЕДИНЕНИЕ ЗАКРЫТО. Переподключаемся через 5 секунд...")
    time.sleep(5)
    start_ws()

def on_open(ws):
    print(f"✅ ПОДКЛЮЧЕНО К BINANCE! Начинаем слушать стакан {SYMBOL}...")

def start_ws():
    # Используем более стабильный эндпоинт
    socket_url = f"wss://stream.binance.com:9443/ws/{SYMBOL}@depth20@100ms"
    ws = websocket.WebSocketApp(socket_url,
                                on_open=on_open,
                                on_message=on_message,
                                on_error=on_error,
                                on_close=on_close)
    ws.run_forever()

# --- ВЕБ-СЕРВЕР ---
app = Flask(__name__)

@app.route('/')
def home(): return "Alert Bot is alive!"

if __name__ == "__main__":
    # Запускаем WebSocket в фоне
    t = threading.Thread(target=start_ws)
    t.daemon = True
    t.start()

    # Запускаем Flask для Render
    port = int(os.environ.get("PORT", 5000))
    app.run(host='0.0.0.0', port=port)
