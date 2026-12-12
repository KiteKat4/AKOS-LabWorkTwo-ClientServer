import time
import uuid
from ipc_core import access_bus, cleanup_dead_servers

SERVER_ID = f"SRV-{uuid.uuid4().hex[:4].upper()}"
state = "1_WAIT"
msg = None
last_hb = 0.0

print(f"[{SERVER_ID}] Сервер запущен. Выход: Ctrl+C")

try:
    while True:
        # Состояние 1: Ожидание запроса
        if state == "1_WAIT":
            if time.time() - last_hb >= 1.0:
                with access_bus() as data:
                    cleanup_dead_servers(data)
                    data["servers"][SERVER_ID] = time.time()
                last_hb = time.time()

            with access_bus() as data:
                msg = next(
                    (m for m in data["messages"] if m.get("to") == SERVER_ID and m.get("status") == "REQUEST"),
                    None,
                )

            if not msg:
                time.sleep(0.1)
            elif isinstance(msg.get("payload"), str) and msg["payload"].isascii() and msg["payload"].lower() == "ping":
                print(f"[{SERVER_ID}] 1 -> 2.1 (получен '{msg['payload']}' от {msg['from']})")
                state = "2.1_PROCESS"
            else:
                print(f"[{SERVER_ID}] 1 -> 2.2 (ошибка в запросе)")
                state = "2.2_ERROR"

        # Состояние 2.1: Обработка запроса
        elif state == "2.1_PROCESS":
            reply = "pong"
            print(f"[{SERVER_ID}] 2.1 -> 3 (сформирован '{reply}')")
            state = "3_SEND"

        # Состояние 2.2: Ошибка
        elif state == "2.2_ERROR":
            with access_bus() as data:
                data["messages"] = [m for m in data["messages"] if m.get("id") != msg.get("id")]
            print(f"[{SERVER_ID}] 2.2 -> 1 (битый запрос удалён)")
            state = "1_WAIT"

        # Состояние 3: Отправка ответа
        elif state == "3_SEND":
            with access_bus() as data:
                target = next((m for m in data["messages"] if m.get("id") == msg["id"]), None)
                if target:
                    target.update({"status": "RESPONSE", "from": SERVER_ID, "to": msg["from"], "payload": reply})
            print(f"[{SERVER_ID}] 3 -> 1 (ответ отправлен для {msg['from']})")
            state = "1_WAIT"

except KeyboardInterrupt:
    print(f"\n[{SERVER_ID}] Остановка...")
finally:
    with access_bus() as data:
        data["servers"].pop(SERVER_ID, None)
