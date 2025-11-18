#!/usr/bin/env bash
# ==================== run.sh ====================
# Ubuntu/Linux startup script for MT5 Trading Bot
# Replaces run.bat for Linux deployment

set -euo pipefail
cd "$(dirname "$0")"

echo "Starting MT5 Trading Bot..."

# Create virtual environment if it doesn't exist
if [ ! -d "venv" ]; then
  echo "Creating virtual environment..."
  python3 -m venv venv
fi

# Activate virtual environment
echo "Activating virtual environment..."
source venv/bin/activate

# Install/update requirements
echo "Installing requirements..."
pip install --upgrade pip
pip install -r requirements.txt

# Check if .env file exists
if [ ! -f ".env" ]; then
  echo "ERROR: .env file not found!"
  echo "Please create .env file with required credentials:"
  echo "  TELEGRAM_BOT_TOKEN=your_token"
  echo "  TELEGRAM_CHAT_ID=your_chat_id"
  echo "  REDIS_URL=redis://127.0.0.1:6379/0 (optional)"
  echo "  LOG_FILE=logs/trading.log (optional)"
  exit 1
fi

# Create logs directory if it doesn't exist
mkdir -p logs

# Optional: Set Wine prefix if using Wine for MT5 on Linux
# export WINEPREFIX="$HOME/.wine_mt5"

# Run the application
# Customize symbol and risk as needed
echo "Starting application..."
python main.py BTCUSD --risk 100

# Note: For production deployment, use systemd instead of this script
# See tradingbotsignalv2.service for systemd configuration
