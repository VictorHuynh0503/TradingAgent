# QUICK REFERENCE GUIDE

## Command Line Parameters

### Basic Usage
```bash
python main.py SYMBOL [OPTIONS]
run.bat live BTCUSD 100 M5
run.bat dry BTCUSD 100 M5
python -m tradingbot.cli.research train|tune|backtest --symbol BTCUSD
```

### All Parameters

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
| `--dry-run` | flag | off | Hybrid paper loop (no MT5 orders) |
| `--hybrid-live` | flag | off | Hybrid real orders + process trail |
| `--hybrid` | flag | off | Alone = live hybrid; with `--dry-run` = paper |
| `--artifact-dir` | path | models/{symbol}_{tf} | Classifier artifact dir |

### Hybrid live process logs
After `run.bat live BTCUSD 100 M5`:
- `logs/hybrid_live_btcusd_m5_process.log` — wait state, entry plan (SL/TP), order, stage exits
- `logs/hybrid_live_btcusd_m5_process.jsonl` — same events as JSON
- Look for `entry_price` / `exit_price` / `approx_pnl` on `order_open`, `stage`, `close`
- Multi-symbol research: `research_multi_symbol_m5_analysis.ipynb`

### Faster entry / faster exit knobs
| Goal | Knob | Example |
|------|------|---------|
| React faster to signals/TP/SL | `--poll-seconds` | `run.bat live BTCUSD 100 M5 0.01 5` or `--poll-seconds 5` |
| More / earlier entries | lower `--ml-threshold`, lower `--atr-min`, higher `--atr-max` | `--ml-threshold 0.55 --atr-min 1.4` |
| Faster first take-profit | lower `--tp1-mult` | `--tp1-mult 1.5` |
| Faster full scale-out | lower TP2–TP4 | `--tp2-mult 3 --tp3-mult 5 --tp4-mult 8` |
| Tighter stop (exits losers sooner) | lower `--atr-sl` | `--atr-sl 2.0` |
| Faster bar clock | shorter `--timeframe` | `--timeframe M1` (retrain artifact for that TF) |

Faster settings = more trades / more noise. Retest with `research tune/backtest` before raising size.

## Data Structure Reference

### Signal Dictionary
```python
{
    'symbol': str,              # Trading symbol
    'direction': int,           # 0=BUY, 1=SELL
    'time': datetime,           # Signal timestamp
    'entry_price': float,       # Entry price
    'signal_candle_open': float,# Signal candle open price
    'candle_range': float,      # Candle close-open range
    'atr': float,               # Current ATR value
    'atr_ratio': float,         # candle_range / atr
    'sma_values': list,         # [sma_1, sma_2, sma_3]
    'sma_distance_std': float   # Distance from SMA in std devs
}
```

### Trade Info Dictionary
```python
{
    'direction': int,           # 0=BUY, 1=SELL
    'entry_price': float,       # Actual entry price
    'original_lot_size': float, # Initial position size
    'remaining_lot_size': float,# Current position size
    'stop_loss': float,         # Current SL level
    'tp_1': float,              # TP1 price level
    'tp_2': float,              # TP2 price level
    'tp_3': float,              # TP3 price level
    'current_stage': int,       # 0=initial, 1=tp1_hit, 2=tp2_hit, 3=tp3_hit
    'tp_1_hit': bool,           # TP1 reached
    'tp_2_hit': bool,           # TP2 reached
    'tp_3_hit': bool,           # TP3 reached
    'signal_info': dict         # Original signal dictionary
}
```

## Telegram Commands

| Command | Description |
|---------|-------------|
| `/tradestatus` | Show bot status and active trades summary |
| `/stopalgo` | Stop the trading algorithm |
| `/balance` | Show account balance and equity |
| `/trades` | Show detailed info for all active trades |
| `/status` | Show current market status |
| `/charts` | Generate and send SMA charts |

## Constants & Enumerations

### Order Types (MT5)
```python
ORDER_TYPE_BUY = 0
ORDER_TYPE_SELL = 1
```

### Trade Directions
```python
BUY = 0   # Long position
SELL = 1  # Short position
```

### Trade Stages
```python
INITIAL = 0      # Before any TP hit
TP1_HIT = 1      # After TP1 hit
TP2_HIT = 2      # After TP2 hit
TP3_HIT = 3      # After TP3 hit (trade complete)
```


## Debugging Tips

### Enable Verbose Logging
The system already logs:
- Candle time
- Candle range and ATR
- SMA distance ratio
- All calculated levels

### Check Signal Detection
Look for console output:
```
Candle time: 2025-10-31 12:00:00
Candle range: 0.00150, ATR: 0.00080, Ratio: 1.88x
SMA distance ratio: 1.25 (std: 0.00060)
==================================================
```


## Testing Workflow

### 1. Start with Conservative Settings
```bash
python main.py BTCUSD --risk 50 --atr-sl 4.0 --atr-min 2.0
```

### 2. Monitor for 24 Hours
Check:
- Signal frequency
- Win rate
- Average TP level reached

### 3. Optimize Based on Results
- Too many signals → Increase `--atr-min`
- Too few signals → Decrease `--atr-min`
- Hitting SL often → Increase `--atr-sl`
- Not reaching TP3 → Decrease `--tp3-mult`

### 4. Fine-tune Risk
Once strategy is stable, adjust `--risk` to desired level

## Best Practices

1. **Start Small:** Begin with low risk ($50-$100)
2. **Test Thoroughly:** Run for at least 1 week before increasing risk
3. **Monitor Daily:** Check `/tradestatus` and `/balance` regularly
4. **Document Changes:** Keep notes on parameter adjustments
5. **Review Trades:** Analyze closed trades to identify patterns
6. **Be Patient:** Don't over-optimize based on few trades
7. **Risk Management:** Never risk more than 2% per trade
8. **Diversify:** Consider trading multiple symbols with different configs