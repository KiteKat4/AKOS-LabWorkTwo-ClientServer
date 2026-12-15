import os
import json
import time
from contextlib import contextmanager

BUS_FILE = "ipc_bus.json"

# Кроссплатформенная блокировка файла
#nt - New Technology (историч. название ядра Windows)
if os.name == 'nt':
    import msvcrt #Системный модуль низкоуровневых команд Windows


    #Блокировка и разблокировка файла (решение "Состояния гонки")
    def lock_file(f):
        f.seek(0)  #Ставим курсор в самое начало, чтобы всегда блокировать первый байт (0)
        msvcrt.locking(f.fileno(), msvcrt.LK_LOCK, 1) #f.fileno() - файловый дескриптор


    def unlock_file(f):
        f.seek(0) #Перевод курсора в самое начало (на первый байт)
        msvcrt.locking(f.fileno(), msvcrt.LK_UNLCK, 1)
else:
    import fcntl #Системный модуль низкоуровневых команд для работы с файлами в Linux и MacOS


    #Блокировка и разблокировка файла (решение "Состояния гонки")
    def lock_file(f):
        fcntl.flock(f.fileno(), fcntl.LOCK_EX)


    def unlock_file(f):
        fcntl.flock(f.fileno(), fcntl.LOCK_UN)


#Используем этот декоратор, чтобы можно было писать with access_bus() as data: ... и использовать yield с уже заложенными __enter__ и __exit__ (без них)
@contextmanager
def access_bus():
    """Безопасный доступ к единому файлу-дескриптору с эксклюзивной блокировкой."""
    # Режим "a+" создаёт файл, если его нет, и не стирает содержимое, если файл уже создан другим процессом, и ставит курсор в самый конец файла
    f = open(BUS_FILE, "a+", encoding="utf-8")
    lock_file(f)
    try:
        f.seek(0)
        content = f.read()
        if content.strip() != "":
            #json.loads(content) преобразует обычную текстовую строку в формате JSON ('{"servers": {}, "messages": []}') в полноценный словарь Python,
            #с которым программа может работать.
            #А обычный json.load(f) напрямую читает файл и сразу преобразует в словарь Python
            data = json.loads(content)
        else:
            data = {"servers": {}, "messages": []}
        yield data
        f.seek(0)
        f.truncate() #Обрезает файл до текущей позиции курсора, полностью удаляя всё содержимое, которое находится после него
        #json.dump() превращает стартовый словарь Python в текстовый формат JSON и сразу записывает его в открытый файл f.
        #А test = json.dumps() просто возвращает словарь Python в текстовый формат JSON и потом через f.write(test) записать в файл
        json.dump(data, f, indent=2, ensure_ascii=False)
        f.flush() #Перекидывает данные из внутреннего буфера программы (Python) в операционную систему, а после очищает буфер Python после отправки
        os.fsync(f.fileno()) #Принудительно заставляет операционную систему немедленно записать все накопленные данные из своего кэша в ОЗУ прямо на жёсткий диск
    finally:
        unlock_file(f)
        f.close()


def cleanup_dead_servers(data, timeout=2.0):
    """Удаляет серверы, которые не обновляли статус дольше timeout секунд."""
    now = time.time() #Фиксирует текущее системное время в секундах.

    #Генератор списка для проверки каждого сервера в списке. Если разница между временем последнего ответа сервера
    #(т. е. изменением времени last_seen) и текущим временем больше, чем timeout - сервер удаляется из BUS_FILE.
    dead = [sid for sid, last_seen in data["servers"].items() if now - last_seen > timeout]
    for sid in dead:
        del data["servers"][sid] #Удаление сервера.

    #Если все серверы закрылись (например, их закрыли крестиком), то очищаем старую историю сообщений
    if not data["servers"]:    #
        data["messages"] = []  # Добавилось для логов
