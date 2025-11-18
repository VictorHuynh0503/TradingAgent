# Ubuntu Deployment Guide for MT5 Trading Bot

This guide provides step-by-step instructions for deploying the MT5 Trading Bot on Ubuntu Linux with Wine.

## Table of Contents

1. [Prerequisites](#prerequisites)
2. [Initial Server Setup](#initial-server-setup)
3. [Wine and MT5 Installation](#wine-and-mt5-installation)
4. [Redis Installation](#redis-installation)
5. [Application Setup](#application-setup)
6. [Systemd Service Configuration](#systemd-service-configuration)
7. [Testing and Verification](#testing-and-verification)
8. [Monitoring and Maintenance](#monitoring-and-maintenance)
9. [Troubleshooting](#troubleshooting)

---

## Prerequisites

- Ubuntu 20.04 LTS or 22.04 LTS (recommended)
- Sudo/root access
- At least 2GB RAM
- Stable internet connection
- MT5 broker account with demo/live credentials

---

## Initial Server Setup

### 1. Update System

```bash
sudo apt update && sudo apt upgrade -y
```

### 2. Create Dedicated User

```bash
sudo useradd -m -s /bin/bash trader
sudo passwd trader
sudo usermod -aG sudo trader
```

### 3. Switch to Trader User

```bash
su - trader
cd ~
```

---

## Wine and MT5 Installation

### 1. Install Wine

```bash
# Enable 32-bit architecture
sudo dpkg --add-architecture i386

# Install Wine and dependencies
sudo apt update
sudo apt install -y wine wine64 wine32 winetricks

# Verify installation
wine --version
```

### 2. Create Wine Prefix for MT5

```bash
# Set up isolated Wine prefix
export WINEPREFIX="$HOME/.wine_mt5"
export WINEARCH=win64
wineboot --init

# Install fonts and common libraries
winetricks -q corefonts
```

### 3. Install Windows Python in Wine

```bash
# Download Python installer (adjust version as needed)
cd /tmp
wget https://www.python.org/ftp/python/3.10.11/python-3.10.11-amd64.exe

# Install Python in Wine
wine python-3.10.11-amd64.exe /quiet InstallAllUsers=1 PrependPath=1

# Verify installation
wine "C:\\Python310\\python.exe" --version

# Install MetaTrader5 package
wine "C:\\Python310\\Scripts\\pip.exe" install MetaTrader5
```

### 4. Install MT5 Terminal

```bash
# Download MT5 installer
cd /tmp
wget https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe

# Install MT5
wine mt5setup.exe

# Follow the GUI installer
# After installation, run MT5 once to complete setup and login
```

### 5. Make Wine Prefix Permanent

Add to `~/.bashrc` or `~/.profile`:

```bash
echo 'export WINEPREFIX="$HOME/.wine_mt5"' >> ~/.bashrc
source ~/.bashrc
```

---

## Redis Installation

### 1. Install Redis Server

```bash
sudo apt install -y redis-server
```

### 2. Configure Redis

```bash
sudo nano /etc/redis/redis.conf
```

Recommended settings:
- `supervised systemd` (for systemd integration)
- `bind 127.0.0.1` (local only for security)
- `maxmemory 256mb` (adjust as needed)
- `maxmemory-policy allkeys-lru` (evict old logs)

### 3. Enable and Start Redis

```bash
sudo systemctl enable redis-server
sudo systemctl start redis-server
sudo systemctl status redis-server
```

### 4. Test Redis

```bash
redis-cli ping
# Should return: PONG
```

---

## Application Setup

### 1. Clone/Upload Repository

```bash
cd ~
# If using git:
git clone https://github.com/your-repo/tradingBotV2.git
cd tradingBotV2

# Or upload via scp:
# scp -r /path/to/tradingBotV2 trader@server-ip:~/
```

### 2. Create Python Virtual Environment

```bash
python3 -m venv venv
source venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3. Configure Environment Variables

```bash
cp .env.example .env
nano .env
```

Fill in your credentials:
```
TELEGRAM_BOT_TOKEN=your_actual_bot_token
TELEGRAM_CHAT_ID=your_actual_chat_id
REDIS_URL=redis://127.0.0.1:6379/0
LOG_FILE=logs/trading.log
```

Secure the file:
```bash
chmod 600 .env
```

### 4. Make Run Script Executable

```bash
chmod +x run.sh
```

### 5. Test Manual Run

```bash
./run.sh
```

Verify:
- MT5 connects successfully
- Logs appear in `logs/trading.log`
- Redis receives log entries: `redis-cli XREAD COUNT 10 STREAMS trading:logs 0`
- Telegram notifications work

Press `Ctrl+C` to stop.

---

## Systemd Service Configuration

### 1. Update Service File

Edit `tradingbotsignalv2.service` and update:
- `User=trader` (your actual username)
- `WorkingDirectory=/home/trader/tradingBotV2` (your actual path)
- `ExecStart=/home/trader/tradingBotV2/venv/bin/python ...` (your actual path)

### 2. Install Service

```bash
sudo cp tradingbotsignalv2.service /etc/systemd/system/
sudo systemctl daemon-reload
```

### 3. Enable and Start Service

```bash
sudo systemctl enable tradingbotsignalv2
sudo systemctl start tradingbotsignalv2
```

### 4. Check Service Status

```bash
sudo systemctl status tradingbotsignalv2
```

Should show "active (running)".

---

## Testing and Verification

### 1. Monitor Logs in Real-Time

```bash
# Systemd logs
sudo journalctl -u tradingbotsignalv2 -f

# Application logs
tail -f ~/tradingBotV2/logs/trading.log

# Redis logs
redis-cli XREAD COUNT 100 STREAMS trading:logs 0
```

### 2. Test Telegram Commands

Send commands to your bot:
- `/start` - Should respond with available commands
- `/status` - Should show market status
- `/tradestatus` - Should show active trades

### 3. Verify MT5 Connection

Check logs for "MT5 initialized successfully" message.

### 4. Test Trading (Demo Account Recommended)

Wait for signal detection or create test conditions.

---

## Monitoring and Maintenance

### 1. Regular Health Checks

Create a monitoring script `~/check_bot.sh`:

```bash
#!/bin/bash
if ! systemctl is-active --quiet tradingbotsignalv2; then
    echo "Bot is down! Restarting..."
    sudo systemctl restart tradingbotsignalv2
fi
```

Add to crontab (`crontab -e`):
```
*/5 * * * * /home/trader/check_bot.sh
```

### 2. Log Rotation

Logs are automatically rotated by the RotatingFileHandler (10MB, 10 backups).

For systemd logs:
```bash
sudo journalctl --vacuum-time=7d
```

### 3. Redis Monitoring

```bash
# Check memory usage
redis-cli INFO memory

# Monitor in real-time
redis-cli MONITOR
```

### 4. Backup Important Data

```bash
# Backup .env
cp ~/.env ~/backup/.env.$(date +%Y%m%d)

# Backup logs (optional)
tar -czf ~/backup/logs_$(date +%Y%m%d).tar.gz ~/tradingBotV2/logs/
```

---

## Troubleshooting

### MT5 Not Connecting

1. Check Wine is working:
   ```bash
   wine "C:\\Program Files\\MetaTrader 5\\terminal64.exe"
   ```

2. Verify MT5 credentials are correct in MT5 terminal

3. Check firewall rules:
   ```bash
   sudo ufw status
   sudo ufw allow 443/tcp  # MT5 uses HTTPS
   ```

### Service Fails to Start

1. Check service logs:
   ```bash
   sudo journalctl -u tradingbotsignalv2 -n 50
   ```

2. Test manual run:
   ```bash
   cd ~/tradingBotV2
   source venv/bin/activate
   python main.py BTCUSD --risk 100
   ```

3. Check permissions:
   ```bash
   ls -la ~/tradingBotV2
   # Should be owned by trader:trader
   ```

### Redis Connection Issues

1. Check Redis is running:
   ```bash
   sudo systemctl status redis-server
   ```

2. Test connection:
   ```bash
   redis-cli ping
   ```

3. Check REDIS_URL in `.env` is correct

### Logs Not Appearing

1. Check logs directory exists:
   ```bash
   mkdir -p ~/tradingBotV2/logs
   chmod 755 ~/tradingBotV2/logs
   ```

2. Check log file permissions:
   ```bash
   touch ~/tradingBotV2/logs/trading.log
   chmod 644 ~/tradingBotV2/logs/trading.log
   ```

### High Memory Usage

1. Check Redis memory:
   ```bash
   redis-cli INFO memory
   ```

2. Adjust Redis maxmemory in `/etc/redis/redis.conf`

3. Consider log rotation settings in `logging_config.py`

---

## Production Checklist

Before going live:

- [ ] Test on demo account for at least 72 hours
- [ ] Verify all error handling works correctly
- [ ] Set up monitoring/alerting (consider external monitoring service)
- [ ] Configure firewall rules
- [ ] Enable automatic security updates
- [ ] Set up regular backups
- [ ] Document your specific configuration
- [ ] Test disaster recovery procedure
- [ ] Review and adjust risk parameters
- [ ] Enable systemd service auto-restart
- [ ] Set up log aggregation (optional)

---

## Additional Resources

- [Official MT5 Documentation](https://www.mql5.com/en/docs)
- [Wine HQ](https://www.winehq.org/)
- [Redis Documentation](https://redis.io/documentation)
- [Systemd Service Documentation](https://www.freedesktop.org/software/systemd/man/systemd.service.html)

---

## Support

For issues or questions:
1. Check logs: `sudo journalctl -u tradingbotsignalv2 -f`
2. Review CLAUDE.MD for detailed technical information
3. Test in isolation to identify the failing component
