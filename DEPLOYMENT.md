# Инструкция по настройке доступа к приложению

## Вариант 1: Доступ из локальной сети (другие устройства в той же сети Wi‑Fi)

### Бэкенд

```bash
# Запуск для доступа из локальной сети
python start_backend.py --network
```

Или напрямую через uvicorn:
```bash
uvicorn backend.main:app --host 0.0.0.0 --port 8001 --reload
```

После запуска вы увидите что-то вроде:
```
[INFO] Бэкенд доступен в локальной сети по адресу: http://192.168.1.100:8001
```

### Фронтенд

```bash
cd frontend
npm run dev
```

Фронтенд будет доступен по адресу: `http://<ваш-ip>:5173`

**Где найти свой IP:**
- Windows: `ipconfig` в командной строке, ищите "IPv4 Address"
- Linux/Mac: `ifconfig` или `ip addr`

Например, если ваш IP `192.168.1.100`:
- Бэкенд: `http://192.168.1.100:8001`
- Фронтенд: `http://192.168.1.100:5173`

## Вариант 2: Публичный доступ через интернет

### Настройка файрвола

**Windows:**
```powershell
# Разрешить входящие подключения на порт 8001 (бэкенд)
New-NetFirewallRule -DisplayName "Backend API" -Direction Inbound -LocalPort 8001 -Protocol TCP -Action Allow

# Разрешить входящие подключения на порт 5173 (фронтенд)
New-NetFirewallRule -DisplayName "Frontend" -Direction Inbound -LocalPort 5173 -Protocol TCP -Action Allow
```

**Linux (ufw):**
```bash
sudo ufw allow 8001/tcp
sudo ufw allow 5173/tcp
```

**Linux (iptables):**
```bash
sudo iptables -A INPUT -p tcp --dport 8001 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 5173 -j ACCEPT
```

### Запуск

```bash
# Бэкенд
python start_backend.py --public

# Фронтенд (в другом терминале)
cd frontend
npm run dev
```

Теперь доступ по вашему публичному IP:
- Узнать публичный IP: https://whatismyipaddress.com/
- Бэкенд: `http://<ваш-публичный-ip>:8001`
- Фронтенд: `http://<ваш-публичный-ip>:5173`

### Важно для публичного доступа:

1. Убедитесь, что роутер настроен на проброс портов (port forwarding):
   - Порт 8001 → ваш локальный IP (порт 8001)
   - Порт 5173 → ваш локальный IP (порт 5173)

2. Обновите CORS в бэкенде, если нужно разрешить доступ с других доменов

## Вариант 3: Использование ngrok для быстрого туннеля (без настройки файрвола)

### Установка ngrok

1. Скачайте с https://ngrok.com/
2. Зарегистрируйтесь и получите токен
3. Настройте: `ngrok config add-authtoken <ваш-токен>`

### Запуск

**Терминал 1 - Бэкенд:**
```bash
python start_backend.py
# или
uvicorn backend.main:app --reload --port 8001
```

**Терминал 2 - ngrok для бэкенда:**
```bash
ngrok http 8001
```

**Терминал 3 - Фронтенд:**
```bash
cd frontend
# Установите адрес бэкенда из ngrok
export VITE_BACKEND_URL=https://xxxxx.ngrok.io
npm run dev
```

**Терминал 4 - ngrok для фронтенда:**
```bash
ngrok http 5173
```

Теперь у вас будут два публичных URL от ngrok:
- Бэкенд: `https://xxxxx.ngrok.io` (указываете в VITE_BACKEND_URL)
- Фронтенд: `https://yyyyy.ngrok.io` (используете для доступа)

## Вариант 4: Развертывание на сервере (production)

### Бэкенд с nginx

1. Установите nginx
2. Создайте конфиг `/etc/nginx/sites-available/analytics`:

```nginx
server {
    listen 80;
    server_name ваш-домен.com;

    location /api {
        proxy_pass http://127.0.0.1:8001;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }

    location / {
        root /path/to/frontend/dist;
        try_files $uri $uri/ /index.html;
    }
}
```

3. Соберите фронтенд: `cd frontend && npm run build`
4. Запустите бэкенд как сервис (systemd, supervisor, и т.д.)

### Запуск бэкенда как сервис (systemd)

Создайте `/etc/systemd/system/analytics-backend.service`:

```ini
[Unit]
Description=Analytics Backend API
After=network.target

[Service]
Type=simple
User=ваш-пользователь
WorkingDirectory=/path/to/ai-descriptions
ExecStart=/usr/bin/python3 /path/to/ai-descriptions/start_backend.py --network
Restart=always

[Install]
WantedBy=multi-user.target
```

Затем:
```bash
sudo systemctl enable analytics-backend
sudo systemctl start analytics-backend
```

## Проверка доступности

После настройки проверьте:

```bash
# Проверка бэкенда
curl http://ваш-адрес:8001/stats

# Проверка фронтенда
curl http://ваш-адрес:5173
```

## Важные замечания

1. **Безопасность**: Для production используйте HTTPS (Let's Encrypt)
2. **CORS**: Текущие настройки разрешают доступ с любых источников (`allow_origins=["*"]`)
3. **Файрвол**: Убедитесь, что порты открыты
4. **Роутер**: Для внешнего доступа нужен проброс портов


