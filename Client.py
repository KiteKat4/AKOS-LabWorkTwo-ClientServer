import time
import uuid
from ipc_core import access_bus, cleanup_dead_servers

CLIENT_ID = f"CLI-{str(uuid.uuid4())[:4].upper()}"
RESPONSE_TIMEOUT = 10.0


def select_server():
    """Механизм ручного выбора активного сервера."""
    with access_bus() as data:
        cleanup_dead_servers(data)
        servers = list(data["servers"].keys())

    if not servers:
        return None

    print("\nДоступные серверы:")
    for idx in range(len(servers)):
        print(f"  {idx+1}. {servers[idx]}")

    while True:
        choice = input("Выберите номер сервера (или '0' для отмены): ").strip()
        if choice == '0':
            return 1
        if (choice.isdigit()) and (1 <= int(choice) <= len(servers)):
            return servers[int(choice) - 1]
        print("Неверный выбор. Попробуйте снова.")


def validate_input(text):
    """Строгая проверка: только латинское слово ping в любом регистре."""
    #Проверяет, что все символы в строке относятся к базовой таблице ASCII (обычные английские буквы, цифры и знаки препинания).
    #Это защищает от хитрых подмен, например, когда пользователь по ошибке вводит русскую букву р вместо английской p
    return text.isascii() and text.lower() == "ping" #Возвращает True или False


def run_client():
    print(f"[{CLIENT_ID}] Клиент запущен. Для выхода введите 'exit'.")
    state = "1_CREATE_REQUEST"
    current_msg_id = None
    target_server = None
    wait_start = 0

    try:
        while True:
            if state == "1_CREATE_REQUEST":
                user_input = input(f"\n[{CLIENT_ID}] Введите 'ping' (или 'exit'): ").strip()
                if user_input.lower() == "exit":
                    break

                if not validate_input(user_input):
                    print(f"[{CLIENT_ID}] Ошибка ввода! Разрешено только слово 'ping' или 'exit' (в любом регистре).")
                    continue

                # Выбор сервера (изначально подключений нет)
                target_server = select_server()
                if not target_server:
                    print(f"[{CLIENT_ID}] Нет доступных серверов.")
                    continue
                if target_server == 1:
                    print(f"[{CLIENT_ID}] Отмена...")
                    continue

                current_msg_id = str(uuid.uuid4())
                with access_bus() as data:
                    data["messages"].append({
                        "id": current_msg_id,
                        "from": CLIENT_ID,
                        "to": target_server,
                        "status": "REQUEST",
                        "payload": user_input
                    })

                print(f"[{CLIENT_ID}] Запрос '{user_input}' отправлен на {target_server} -> Состояние 2 (Ожидание ответа)")
                wait_start = time.time()
                state = "2_WAIT_RESPONSE" #Последняя строчка в if
                #Поскольку это была последняя строчка внутри ветки if, текущий круг цикла while True на этом завершается (все нижние elif в этот момент пропускаются).
                #Начинается новый круг While и на if state == "1_CREATE_REQUEST": — теперь даёт False (ведь в переменной state уже новое значение).
                #А в elif state == "2_WAIT_RESPONSE": — теперь даёт True, и программа заходит в этот elif

            elif state == "2_WAIT_RESPONSE":
                if time.time() - wait_start > RESPONSE_TIMEOUT:
                    state = "4_ERROR_HANDLING"
                    continue #Идёт на самый верх While True:

                response_msg = None
                with access_bus() as data:
                    for msg in data["messages"]:
                        if msg["id"] == current_msg_id and msg["status"] == "RESPONSE":
                            response_msg = msg
                            break

                if response_msg:
                    state = "3_READ_RESPONSE"
                else:
                    #Когда пройдёт пауза time.sleep(0.2), программа дойдёт до конца тела цикла while True и сразу
                    #начнёт новый виток — снова зайдёт в ветку if state == "1_CREATE_REQUEST", но теперь она даст False (ведь в переменной state уже новое значение),
                    #а вот в elif state == "2_WAIT_RESPONSE" даст True и начнёт работу в нём
                    time.sleep(0.2)

            elif state == "3_READ_RESPONSE":
                with access_bus() as data:
                    # Меняем статус на DONE, чтобы запомнить сообщение      #
                    for m in data["messages"]:                              #
                        if m["id"] == current_msg_id: #m - словарь Python   # Что было раньше: data["messages"] = [m for m in data["messages"] if m["id"] != current_msg_id]
                            m["status"] = "DONE"                            # до запоминания логов в .json
                            break                                           #

                print(f"[{CLIENT_ID}] Получен ответ '{response_msg['payload']}' от {target_server} -> Возврат в Состояние 1 (Запрос)")
                state = "1_CREATE_REQUEST"

            elif state == "4_ERROR_HANDLING":
                # Очищаем зависший запрос
                with access_bus() as data:
                    data["messages"] = [m for m in data["messages"] if m["id"] != current_msg_id]

                print(f"[{CLIENT_ID}] Состояние 4 (Обработка ошибки) -> Timeout Error 10 sec: Сервер {target_server} не ответил.")
                state = "1_CREATE_REQUEST"

    except KeyboardInterrupt:
        print(f"\n[{CLIENT_ID}] Принудительный выход...")
    finally:
        print(f"[{CLIENT_ID}] Клиент корректно завершил работу.")


if __name__ == "__main__":
    run_client()

