import time
import uuid
from ipc_core import access_bus, cleanup_dead_servers

SERVER_ID = f"SRV-{str(uuid.uuid4())[:4].upper()}"
IDLE_TIMEOUT = 90.0


def run_server():
    print(f"[{SERVER_ID}] Сервер запущен. Ожидание запросов...")
    last_activity = time.time()
    state = "1_WAIT_REQUEST"

    try:
        while True:
            if state == "1_WAIT_REQUEST":
                # Проверка таймаута простоя (90 сек)
                if (time.time() - last_activity) > IDLE_TIMEOUT:
                    answer = input(f"\n[{SERVER_ID}] Нет запросов от клиентов 90 сек. Завершить работу? (y/n): ").strip().lower()
                    if answer == 'y':
                        break
                    if answer == 'n':
                        last_activity = time.time()
                        print(f"\n[{SERVER_ID}] Ожидание запросов...")
                    else:
                        print(f"\n[{SERVER_ID}] Ошибка ввода! Напишите: 'y' (yes) или 'n' (no).")

                req_to_process = None
                with access_bus() as data:
                    cleanup_dead_servers(data)
                    # Регистрируем/обновляем пульс сервера
                    data["servers"][SERVER_ID] = time.time()

                    # Ищем запрос, адресованный этому серверу
                    for msg in data["messages"]:
                        if msg["to"] == SERVER_ID and msg["status"] == "REQUEST":
                            req_to_process = msg
                            break

                if req_to_process:
                    last_activity = time.time()
                    state = "2_PROCESS"
                else:
                    time.sleep(0.2)

            elif state == "2_PROCESS":
                # 2.1 Обработка запроса / 2.2 Ошибка
                #req_to_process.get("payload", "") безопасно достаёт из словаря req_to_process значение по ключу "payload", а если такого ключа в словаре
                #вдруг не окажется — возвращает значение по умолчанию "" (пустую строку) вместо того, чтобы остановить программу с ошибкой.
                payload = req_to_process.get("payload", "")
                if payload.lower() == "ping":
                    print(f"[{SERVER_ID}] Получен '{payload}' от {req_to_process['from']} -> Состояние 2.1 (Успех)")
                    response_payload = "pong"
                    state = "3_SEND_RESPONSE"
                else:
                    print(f"[{SERVER_ID}] Некорректный запрос от {req_to_process['from']} -> Состояние 2.2 (Ошибка)")
                    response_payload = "ERROR"
                    state = "3_SEND_RESPONSE"

            elif state == "3_SEND_RESPONSE":
                with access_bus() as data:
                    for msg in data["messages"]:
                        if msg["id"] == req_to_process["id"]:
                            msg["status"] = "RESPONSE"
                            msg["payload"] = response_payload
                            msg["from"], msg["to"] = SERVER_ID, req_to_process["from"]
                            break

                print(f"[{SERVER_ID}] Ответ '{response_payload}' отправлен -> Возврат в Состояние 1 (Ожидание запроса)")
                state = "1_WAIT_REQUEST"

    except KeyboardInterrupt:
        print(f"\n[{SERVER_ID}] Принудительная остановка...")
    finally:
        # Корректное удаление сервера из списка при выходе.
        # При закрытии сервера убираем его и стираем историю, если серверов больше не осталось.
        with access_bus() as data:
            #Метод .pop(SERVER_ID, None) удаляет ключ SERVER_ID (и его значение) из словаря data["servers"], а второй аргумент None страхует
            #программу от ошибки, если этого ключа там уже нет.
            data["servers"].pop(SERVER_ID, None)
            if not data["servers"]:                                     #
                data["messages"] = []                                   # Удаляем, чтобы вернуться к "несохранению логов в .json"!
            print(f"[{SERVER_ID}] Сервер остановлен. Данные очищены.")  #

        print(f"[{SERVER_ID}] Работа корректно завершена.")


if __name__ == "__main__":
    run_server()
