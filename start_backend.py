"""
Скрипт для запуска FastAPI бэкенда с настройками доступа
"""
import uvicorn
import sys
import os
from pathlib import Path

# Получаем IP-адрес машины (для локальной сети)
def get_local_ip():
    import socket
    try:
        # Подключаемся к внешнему адресу для определения локального IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"

if __name__ == "__main__":
    # Проверяем аргументы командной строки
    host = "127.0.0.1"  # по умолчанию только localhost
    port = 8001
    
    if len(sys.argv) > 1:
        if "--network" in sys.argv or "-n" in sys.argv:
            # Запуск для доступа из локальной сети
            host = "0.0.0.0"
            local_ip = get_local_ip()
            print(f"[INFO] Бэкенд доступен в локальной сети по адресу: http://{local_ip}:{port}")
        elif "--public" in sys.argv or "-p" in sys.argv:
            # Запуск для публичного доступа (требует настройки файрвола)
            host = "0.0.0.0"
            local_ip = get_local_ip()
            print(f"[INFO] Бэкенд запущен для публичного доступа: http://{local_ip}:{port}")
            print(f"[WARN] Убедитесь, что файрвол разрешает входящие подключения на порт {port}!")
    
    # Запуск сервера
    print(f"[INFO] Запуск бэкенда на http://{host}:{port}")
    print("[INFO] Использование:")
    print("  python start_backend.py          # только localhost")
    print("  python start_backend.py --network # доступ из локальной сети")
    print("  python start_backend.py --public # публичный доступ")
    print()
    
    uvicorn.run(
        "backend.main:app",
        host=host,
        port=port,
        reload=True,
        log_level="info"
    )


