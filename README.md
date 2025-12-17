# MT5 Trading Bot V2

An automated trading bot for MetaTrader 5 that uses ATR-based signals with multi-stage take profit management and Telegram notifications.

## ⚠️ Important: Python Version Requirement

**Python 3.10-3.12 is required** for this project. In the below Quick Start, we will be using Python 3.10 for demonstration.

The MetaTrader5 Python package does not support Python 3.13 or later. You must use **Python 3.10-3.12** for the MetaTrader5 package to install and work correctly.

## Prerequisites

- **Python 3.10-3.12** (required - see above)
- **MetaTrader 5 (MT5)** installed and accessible
- **MT5 Account** with login credentials
- **Telegram Bot Token** and Chat ID (for notifications)

## Quick Start

### Telegram Bot Token

Follow this basic instruction on how to create a telegram bot and getting the chat id: [Git Gist](https://gist.github.com/zapisnicar/247d53f8e3980f6013a221d8c7459dc3)

### Windows

1. **Python 3.10 (REQUIRED)**
   - Download Python 3.10 from: https://www.python.org/downloads/release/python-31011/
   - During installation, **check "Add Python to PATH"** or add it manually after installation finished
   - Verify installation: Open Command Prompt and run `py -3.10 --version` or `python -version`
   - Should display: `Python 3.10.x`

2. **Create `.env` file** in the project root with the following content:
   ```
   TELEGRAM_BOT_TOKEN=your_telegram_bot_token_here
   TELEGRAM_CHAT_ID=your_telegram_chat_id_here
   LOG_FILE=logs/trading.log
   ```

3. **Run the setup script**:
- Simply double-click the `run.bat` file in Windows Explorer
- The script will automatically:
  - Create a virtual environment
  - Install all dependencies
  - Check for .env file
  - Start the bot

### Linux

Reserve for future implementation.

### Mac

Reserve for future implementation.

## Usage

### Basic Command

```bash
python main.py SYMBOL [OPTIONS]
```

### Examples

```bash
# Default settings (BTCUSD, $100 risk)
python main.py BTCUSDm --risk 100

# Custom symbol and risk
python main.py XAUUSD --risk 200

# With custom parameters
python main.py BTCUSDm --risk 150 --atr-min 2.0 --atr-sl 3.5

# Specify timeframe (e.g., M1, M5, M15, M30, H1, H4, D1)
python main.py BTCUSDm --risk 150 --timeframe M15
```

## Stopping the Bot

- Press `Ctrl+C` in the terminal/command prompt
- Or close the terminal window

## Logs

Logs are saved to the `logs` directory (default: `logs/trading.log`)

### Command Line Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `symbol` | str | Required | Trading symbol (e.g., BTCUSD, XAUUSD) |
| `--risk` | float | 100.0 | Risk amount per trade ($) |
| `--atr-period` | int | 14 | ATR calculation period |
| `--atr-min` | float | 1.75 | Minimum ATR multiplier for entry |
| `--atr-max` | float | 4.0 | Maximum ATR multiplier for entry |
| `--atr-sl` | float | 3.0 | ATR multiplier for stop loss |
| `--max-sma-std` | float | 3.0 | Max SMA distance (std devs) |
| `--tp1-mult` | float | 3.0 | TP1 candle range multiplier |
| `--tp2-mult` | float | 8.0 | TP2 candle range multiplier |
| `--tp3-mult` | float | 12.0 | TP3 candle range multiplier |
| `--tp4-mult` | float | 20.0 | TP4 candle range multiplier |

## Telegram Commands

Once the bot is running, you can control it via Telegram:

| Command | Description |
|---------|-------------|
| `/tradestatus` | Show bot status and active trades summary |
| `/stopalgo` | Stop the trading algorithm |
| `/balance` | Show account balance and equity |
| `/trades` | Show detailed info for all active trades |
| `/status` | Show current market status |
| `/charts` | Generate and send SMA charts |

## Project Structure

```
tradingBotV2/
├── main.py                 # Main entry point
├── live_trading_bot.py     # Live trading bot orchestrator
├── mt5_core.py            # MT5 connection and operations
├── signal_analyzer.py     # Signal detection logic
├── telegram_bot.py        # Telegram integration
├── chart_generator.py      # Chart generation
├── backtester.py          # Backtesting engine
├── requirements.txt       # Python dependencies
├── run.bat                # Windows startup script
├── run.sh                 # Linux/Mac startup script
└── .env                   # Environment variables (create this)
```

## Documentation

- **[QUICK_REFERENCE.MD](QUICK_REFERENCE.MD)** - Quick reference for parameters and commands

## Troubleshooting

### "Python is not recognized"
- Make sure Python 3.10 is installed and added to PATH

### "No matching distribution found for MetaTrader5"
- **You must use Python 3.10** - MetaTrader5 does not support Python 3.14+
- Verify you're using Python 3.10: `py -3.10 --version`
- Delete virtual environment and run the script `run.bat` or `run.sh` again

### "Missing Telegram credentials"
- Make sure `.env` file exists in the project root
- Verify the file contains `TELEGRAM_BOT_TOKEN` and `TELEGRAM_CHAT_ID`
- Check for typos in variable names

### Bot won't start
- Check the logs in the `logs` directory
- Make sure MT5 is running or accessible
- Verify your MT5 account credentials are correct

## License

This project is for educational purposes. Use at your own risk.

## Support

For issues and questions, check the documentation files or review the code comments.

