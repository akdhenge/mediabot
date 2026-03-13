# 🎬 MediaBot — Telegram Bot for Radarr & Sonarr

A Telegram bot that lets you search and add movies/TV series to your Radarr and Sonarr libraries from your phone.

---

## ✅ Prerequisites

- Radarr running and accessible on your network
- Sonarr running and accessible on your network
- Docker installed (TrueNAS SCALE has this built-in via Apps)
- A Telegram account

---

## 🔑 Step 1 — Create your Telegram Bot

1. Open Telegram and search for **@BotFather**
2. Send `/newbot`
3. Give it a name (e.g. `My Media Bot`)
4. Give it a username ending in `bot` (e.g. `mymedia_bot`)
5. Copy the **token** it gives you — looks like `123456789:ABCdef...`

---

## 🔑 Step 2 — Get your Radarr & Sonarr API Keys

**Radarr:** Go to `Settings → General → Security → API Key`  
**Sonarr:** Go to `Settings → General → Security → API Key`

Note down both keys and the IP:port your services run on.

---

## 🔑 Step 3 — Find your Telegram User ID (recommended)

Message **@userinfobot** on Telegram — it will reply with your numeric user ID.  
Put this in `ALLOWED_USER_ID` so only you can use the bot.

---

## 🚀 Step 4 — Deploy

### Option A: TrueNAS SCALE (Docker Compose via Custom App)

1. Copy the entire `mediabot/` folder to your TrueNAS (e.g. via SMB share)
2. Go to **Apps → Discover Apps → Custom App**
3. Use the **docker-compose.yml** as your compose file
4. Fill in your tokens/keys/URLs in the environment section
5. Deploy — the bot starts automatically and restarts on reboot

### Option B: Windows (Docker Desktop)

1. Install Docker Desktop for Windows
2. Open a terminal in the `mediabot/` folder
3. Edit `docker-compose.yml` with your values
4. Run:
   ```
   docker compose up -d
   ```
5. The bot runs in the background. To stop: `docker compose down`

### Option C: Windows (no Docker, plain Python)

1. Install Python 3.11+
2. Open terminal in `mediabot/` folder
3. Run: `pip install -r requirements.txt`
4. Set environment variables:
   ```cmd
   set TELEGRAM_TOKEN=your_token
   set RADARR_URL=http://192.168.x.x:7878
   set RADARR_API_KEY=your_key
   set SONARR_URL=http://192.168.x.x:8989
   set SONARR_API_KEY=your_key
   set ALLOWED_USER_ID=your_id
   python bot.py
   ```

---

## 💬 Bot Commands

| Command | What it does |
|---|---|
| `/search Inception` | Search for a movie or series by name |
| Just type a name | Same as /search — plain text works too |
| `/status` | Show active downloads in Radarr & Sonarr |
| `/help` | Show help message |

---

## 🔁 How it works

1. You type a movie or show name
2. Bot searches both Radarr (movies) and Sonarr (series)
3. It auto-detects which type based on your query
4. Shows you up to 6 results with 🎬/📺 labels
5. You pick one, confirm, and it gets added + search starts immediately

---

## ⚠️ Troubleshooting

- **Bot not responding:** Check `docker logs mediabot` for errors
- **Can't reach Radarr/Sonarr:** Make sure URLs use the internal network IP, not `localhost` (Docker containers can't reach host `localhost`)
- **On TrueNAS:** Use the TrueNAS IP like `http://192.168.1.100:7878` not `localhost`
