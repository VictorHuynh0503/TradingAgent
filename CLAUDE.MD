# CLAUDE.MD — Migration & Enhancements for `tradingbotsignalv2`

> Goal: migrate the Windows-deployed `tradingbotsignalv2` to Ubuntu, run MetaTrader5 under Wine, and replace noisy terminal `print()` logging with a robust, high-throughput log store (Redis or alternatives). This doc is an actionable spec + commands + code snippets so you (or an engineer) can execute the migration and enhancements immediately.

---

## Summary / Quick decision points

* **MetaTrader5 (MT5) is a Windows application** but can be run on Linux using **Wine**; the recommended pattern for Python + MT5 on Linux is:

  1. Install Wine.
  2. Install MT5 inside Wine.
  3. Install a Windows Python inside the same Wine prefix and install the `MetaTrader5` pip package there.
  4. Bridge between the Wine-hosted Windows Python/MT5 and your Linux Python process using an RPC helper (projects like `pymt5linux` / `mt5linux` or a small rpyc/rpc wrapper), or run your trading app *inside* Wine Python. ([MetaTrader 5][1])

* **Logging**: stop using `print()` for runtime logs. Use Python `logging` and write logs to:

  * **Primary store**: Redis (good for high-throughput ephemeral logs, streams, quick retrieval).
  * **Long-term store (optional)**: file with rotation or Postgres / Elasticsearch (for analytics & persistence).
  * Example: add a `RedisHandler` for immediate storage + `RotatingFileHandler` for fallback and persistence.

* **Daemonization / startup**: Replace `run.bat` with:

  * `run.sh` for manual/dev,
  * a **systemd** unit (recommended on Ubuntu) or `supervisord` for production,
  * or containerize with a Wine-enabled Docker image for reproducible deployments. ([Medium][2])

---

## Detailed migration plan (step-by-step)

### 0) Pre-checks and constraints

* MT5 Python wheel packages are Windows binaries; ensure the Windows Python version inside Wine matches the supported cpX tag for the `MetaTrader5` wheel you need. (In practice many people use Python 3.8–3.10 in Wine to match MT5 pip compatibility). ([Stack Overflow][3])
* Decide whether to:

  1. Run your entire app inside **Wine Python** (simpler, less bridging work), or
  2. Run app in native Linux Python + use a lightweight **RPC/bridge** to a Windows Python (mt5) process inside Wine (more flexible; used by `pymt5linux`/`mt5linux` approaches). ([GitHub][4])

I recommend option **(2)** for maintainability (so your code stays native Linux, virtualenv-able, containerizable), unless you prefer the simplest path (run everything in Wine).

---

### 1) Install prerequisites on Ubuntu (example commands)

```bash
# update
sudo apt update && sudo apt upgrade -y

# install wine recommended packages
sudo dpkg --add-architecture i386
sudo apt install -y wine wine64 wine32 winetricks

# helpful utilities
sudo apt install -y python3-venv python3-pip unzip curl jq
```

(If you prefer a single container approach, see the Docker + wine-vnc approach later.) ([MetaTrader 5][1])

---

### 2) Create a dedicated Wine prefix and install Windows Python + MT5 inside it

Example commands (run as the user that will run MT5):

```bash
# create a wine prefix (isolated)
export WINEPREFIX="$HOME/.wine_mt5"
export WINEARCH=win64
wineboot --init

# install corefonts / winetricks helpers (optional)
winetricks -q corefonts
```

**Install Windows Python inside Wine**: download the embeddable or installer for a compatible Python version (e.g., 3.8 or 3.10) and run the installer with Wine. Then use that pip (inside Wine) to install `MetaTrader5`:

```bash
# download python installer (example)
curl -LO https://www.python.org/ftp/python/3.10.11/python-3.10.11-amd64.exe

# install (interactive) or use silent install switches; example:
wine python-3.10.11-amd64.exe /quiet InstallAllUsers=1 PrependPath=1

# then install MetaTrader5 using wine pip
wine "C:\\\\Python310\\\\Scripts\\\\pip.exe" install MetaTrader5
```

**Install MT5 terminal**: download official MT5 installer and run with Wine:

```bash
curl -LO "https://download.mql5.com/cdn/web/metaquotes.software.corp/mt5/mt5setup.exe"
wine mt5setup.exe
```

Notes:

* You may need to run the installed terminal once to complete its setup (login files, libraries).
* You can place MT5 under the Wine prefix; many guides and the official MT5 docs cover this. ([MetaTrader 5][1])

---

### 3)  bridging strategy



**Option  — run your bot inside Wine Python**

* Simplest: run `python main.py` with the Wine Python binary. Downsides: harder to debug, strange file paths, harder to use Linux-native systemd/venv.
 for reproducible VPS deployment. ([Medium][2])

---

### 4) Replace `run.bat` with `run.sh` + systemd unit

**`run.sh`** (example)

```bash
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

# activate linux venv (for native host process)
if [ ! -d "venv" ]; then
  python3 -m venv venv
fi
source venv/bin/activate
pip install -r requirements.txt

# if using bridge: ensure wine server is up (example)
export WINEPREFIX="$HOME/.wine_mt5"
# start the wine-side RPC server (if you use pymt5linux)
# wine "C:\\Python310\\python.exe" C:\\path\\to\\mt5_server.py &

# run the app (example)
python main.py BTCUSD --risk 100
```

Make executable:

```bash
chmod +x run.sh
```

**systemd unit** (example, `/etc/systemd/system/tradingbotsignalv2.service`):

```ini
[Unit]
Description=tradingbotsignalv2
After=network.target

[Service]
User=trader
WorkingDirectory=/home/trader/tradingbotsignalv2
Environment="WINEPREFIX=/home/trader/.wine_mt5"
ExecStart=/home/trader/tradingbotsignalv2/run.sh
Restart=on-failure
LimitNOFILE=65536

[Install]
WantedBy=multi-user.target
```

Enable & start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable tradingbotsignalv2
sudo systemctl start tradingbotsignalv2
sudo journalctl -u tradingbotsignalv2 -f
```

(If you run inside Wine container, adapt the ExecStart to use `wine` python path.)

---

## Logging architecture (replace terminal `print()`)

### goals

* Avoid terminal flooding and crashes.
* Persist logs reliably, make them queryable, and enable alerts.
* Support high-throughput: many log lines/sec.

### recommended approach (practical)

1. Use Python `logging` with structured log messages (JSON).
2. Add multiple handlers:

   * `RotatingFileHandler` or `TimedRotatingFileHandler` — local durable backup.
   * `RedisHandler` — push logs into Redis stream/list for real-time consumption (dashboard, alerting).
   * Optionally `SocketHandler` / `HTTPHandler` to push to ELK/Logstash or external logging service.
3. Replace ad-hoc `print(...)` lines in modules (`mt5_core`, `signal_analyzer`, `main.py`) with `logger.debug/info/warning/error`.

### Example `logging` setup (add file `logging_config.py`)

```python
import logging
import logging.handlers
import json
import redis
import time

class RedisHandler(logging.Handler):
    def __init__(self, redis_url="redis://127.0.0.1:6379/0", key="trading_logs"):
        super().__init__()
        self.redis = redis.from_url(redis_url)
        self.key = key

    def emit(self, record):
        try:
            msg = self.format(record)
            # use XADD for streams (requires Redis >=5), fallback to RPUSH
            try:
                self.redis.xadd(self.key, {'msg': msg, 'ts': str(int(time.time() * 1000))})
            except Exception:
                self.redis.rpush(self.key, msg)
        except Exception:
            self.handleError(record)

def setup_logging(redis_url="redis://127.0.0.1:6379/0", logfile="logs/trading.log"):
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)

    # JSON formatter
    class JsonFormatter(logging.Formatter):
        def format(self, record):
            payload = {
                'ts': int(record.created * 1000),
                'level': record.levelname,
                'module': record.name,
                'message': record.getMessage(),
            }
            if record.exc_info:
                payload['exc'] = self.formatException(record.exc_info)
            return json.dumps(payload)

    fmt = JsonFormatter()

    # Rotating file
    fh = logging.handlers.RotatingFileHandler(logfile, maxBytes=10_000_000, backupCount=10)
    fh.setFormatter(fmt)
    logger.addHandler(fh)

    # Redis
    try:
        rh = RedisHandler(redis_url=redis_url, key="trading:logs")
        rh.setFormatter(fmt)
        logger.addHandler(rh)
    except Exception as e:
        logger.warning("Failed to add Redis handler: %s", e)

    # Console (optional; INFO only)
    ch = logging.StreamHandler()
    ch.setLevel(logging.INFO)
    ch.setFormatter(fmt)
    logger.addHandler(ch)
```

**How to use** (in `main.py` top):

```python
from logging_config import setup_logging
setup_logging(redis_url=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"))
import logging
logger = logging.getLogger(__name__)
logger.info("Starting trading bot")
```

**Replace `print()`** in modules with `logger.info`, `logger.debug`, etc. Example:

```python
# instead of print("✅ MT5 initialized successfully")
logger.info("MT5 initialized successfully")
```

**Why Redis?**

* Fast append, stream processing, easy to integrate with consumers (dashboards, alerts).
* Use `XREAD`/consumer groups to build reliable consumers. If you need long-term storage, create a consumer that persists into Postgres/Elasticsearch.

---

## Code changes to support logging & config (quick diff recommendations)

* Add `logging_config.py` (above).
* In every module (`mt5_core`, `signal_analyzer`, `main.py`), replace `print(...)` with `logger = logging.getLogger(__name__)` + proper calls.
* Add environment variables to `.env`:

  * `REDIS_URL=redis://127.0.0.1:6379/0`
  * `WINEPREFIX=/home/trader/.wine_mt5` (if needed)
* Add requirements to `requirements.txt`:

  ```
  redis>=4.0.0
  python-dotenv
  pandas
  MetaTrader5  # for the wine/python side or installed inside wine pip
  pymt5linux   # optional bridge
  ```

  Note: `MetaTrader5` may be Windows-only wheel; ensure you install it inside Wine Python or use pymt5linux bridge. ([PyPI][6])

---

## Running and testing

1. **Local test** (native Linux Python + bridge):

   * Start Wine RPC server (in wine/prefix) that can call MT5 functions.
   * Start Redis: `sudo apt install redis-server && sudo systemctl enable --now redis-server`
   * Start your Linux app (`run.sh`) and inspect logs:

     * `sudo journalctl -u tradingbotsignalv2 -f`
     * `redis-cli XREAD BLOCK 0 STREAMS trading:logs 0` (or `LRANGE` if fallback list)
2. **Integration test**:

   * Simulate MT5 responses (or run on a demo account) and ensure `SignalAnalyzer.check_atr_signal()` produces outputs.
   * Verify logs are in Redis and file rotation works.
3. **Load test**:

   * Generate many log lines and ensure Redis and rotating file handler handle the throughput.

---

## Rollback plan & caveats

* If MT5 under Wine causes instability on server, fallback to:

  * a Windows VPS / VM (Hyper-V, KVM) where Windows MT5 runs natively, or
  * use a containerized Wine image for easier reproducibility. ([Medium][2])
* Ensure any production trading MUST have safety guards: separate test/demo account first, risk parameter checks, and `--dry-run` flag to avoid unwanted live orders.

---

## Example `main.py` adjustments (snippets)

Replace top-of-file prints with logger and startup check:

```python
from logging_config import setup_logging
setup_logging(redis_url=os.getenv("REDIS_URL", "redis://127.0.0.1:6379/0"))
import logging
logger = logging.getLogger(__name__)

# earlier: if not bot_token or not chat_id: print(...) sys.exit
if not bot_token or not chat_id:
    logger.error("Missing Telegram credentials. Please set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID in .env file")
    sys.exit(1)
...
logger.info("MT5 LIVE TRADING SYSTEM starting", extra={
    'symbol': args.symbol, 'risk': args.risk
})
```

In `MT5Core.initialize()` replace prints with logs and include log levels:

```python
if mt5.initialize():
    self.initialized = True
    logger.info("MT5 initialized successfully")
else:
    logger.error("MT5 initialization failed")
```

---

## Helpful resources & references

* Official MT5 docs: installing on Linux (runs under Wine). ([MetaTrader 5][1])
* Community guides & issues: StackOverflow discussion about installing `MetaTrader5` pip package (Windows-only wheel; use Wine's Windows Python). ([Stack Overflow][3])
* `pymt5linux` / `mt5linux` / `mt5_server` projects (bridge patterns). ([PyPI][5])
* Docker + Wine approach (wine-vnc images) for containerized MT5 + Python. ([Medium][2])

---

## Checklist before you go to production

* [ ] Decide bridging approach (native Wine Python vs host+bridge).
* [ ] Create Wine prefix and install MT5 + Windows Python + MetaTrader5 (verify `mt5.initialize()` in that environment).
* [ ] Implement and test the RPC bridge if using host Python.
* [ ] Replace `print` with `logging` across all modules; add `RedisHandler` + `RotatingFileHandler`.
* [ ] Add `run.sh` and `systemd` unit (or container orchestrator config).
* [ ] Test on demo account for several days to validate stability.
* [ ] Add monitoring/alerts (systemd + Redis consumer that raises alerts to Telegram if app crashes or produces critical logs).

---

## Final notes / Recommendations

* **Start with a PoC**: choose a test VPS, install Wine, MT5, and the bridge, and run the bot in demo mode for 24–72 hours before migrating production.
* **Logging**: Redis is an excellent choice for real-time logs and short-to-mid-term retention — pair it with a consumer to store into a long-term datastore if you need analytics.
* **Version pinning**: be explicit about Python version in Wine (e.g., Python 3.10) to match available `MetaTrader5` wheel builds. ([Stack Overflow][3])

