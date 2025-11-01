# QUICK REFERENCE GUIDE

## Command Line Parameters

### Basic Usage
```bash
python main.py SYMBOL [OPTIONS]
```

### All Parameters

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `symbol` | str | Required | Trading symbol (e.g., BTCUSD, XAUUSD) |
| `--risk` | float | 100.0 | Risk amount per trade ($) |
| `--atr-period` | int | 14 | ATR calculation period |
| `--atr-min` | float | 1.75 | Minimum ATR multiplier for entry |
| `--atr-max` | float | 2.25 | Maximum ATR multiplier for entry |
| `--atr-sl` | float | 3.0 | ATR multiplier for stop loss |
| `--max-sma-std` | float | 3.0 | Max SMA distance (std devs) |
| `--tp1-mult` | float | 1.0 | TP1 candle range multiplier |
| `--tp2-mult` | float | 2.0 | TP2 candle range multiplier |
| `--tp3-mult` | float | 5.0 | TP3 candle range multiplier |

## Data Structure Reference

### Signal Dictionary
```python
{
    'symbol': str,              # Trading symbol
    'direction': int,           # 0=BUY, 1=SELL
    'time': datetime,           # Signal timestamp
    'entry_price': float,       # Entry price
    'signal_candle_open': float,# Signal candle open price
    'candle_range': float,      # Candle high-low range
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

## Configuration Presets

### Default (Balanced)
- ATR Entry: 1.75x - 2.25x
- ATR SL: 3.0x
- Risk: $100
- TP: 1x, 2x, 5x

### Conservative (Lower Risk)
- ATR Entry: 2.0x - 2.5x
- ATR SL: 3.5x
- Risk: $50
- TP: 1x, 2x, 4x

### Aggressive (Higher Reward)
- ATR Entry: 1.5x - 2.0x
- ATR SL: 2.5x
- Risk: $150
- TP: 1.5x, 3x, 6x

## Example Configurations

### Low Risk, Tight Stops
```bash
python main.py EURUSD --risk 50 --atr-sl 2.5 --atr-min 2.0
```

### High Risk, Wide Stops
```bash
python main.py BTCUSD --risk 200 --atr-sl 4.0 --atr-min 1.5 --atr-max 2.0
```

### Quick Profits
```bash
python main.py XAUUSD --tp1-mult 0.5 --tp2-mult 1.0 --tp3-mult 2.5
```

### Patient Trader
```bash
python main.py BTCUSD --tp1-mult 2.0 --tp2-mult 4.0 --tp3-mult 8.0
```

## Trade Logic Flow

### Entry Logic
1. Check ATR ratio: `atr_min <= candle_range/atr <= atr_max`
2. Check SMA distance: `abs(price - sma_1) / std <= max_sma_distance_std`
3. Check SMA alignment:
   - BUY: `sma_1 > sma_3` OR `price > sma_2`
   - SELL: `sma_1 < sma_3` OR `price < sma_2`
4. Calculate levels and execute

### Exit Logic (BUY Example)
```
Entry: 50000
SL: 49500 (entry - 3*ATR)
TP1: 51000 (entry + 1*candle_range) → Close 50%, Move SL to entry
TP2: 52000 (entry + 2*candle_range) → Close 50%, Move SL to TP1-3*ATR (below TP1, locks profit)
TP3: 55000 (entry + 5*candle_range) → Close 100%, Trade complete
```

### Exit Logic (SELL Example)
```
Entry: 50000
SL: 50500 (entry + 3*ATR)
TP1: 49000 (entry - 1*candle_range) → Close 50%, Move SL to entry
TP2: 48000 (entry - 2*candle_range) → Close 50%, Move SL to TP1+3*ATR (above TP1, locks profit)
TP3: 45000 (entry - 5*candle_range) → Close 100%, Trade complete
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

### Monitor Trade Execution
```
Executing Order:
<TradeResult retcode=10009 ...>
```

### Verify Position Management
```
Modified position 123456
```

## Common Issues & Solutions

### "Lot size too small"
- Increase risk amount: `--risk 150`
- Reduce SL distance: `--atr-sl 2.5`

### "No signals detected"
- Widen ATR range: `--atr-min 1.5 --atr-max 2.5`
- Increase SMA distance: `--max-sma-std 4.0`

### Trades hitting SL too often
- Increase ATR SL: `--atr-sl 4.0`
- Tighten entry criteria: `--atr-min 2.0`

### Not reaching TP3
- Reduce TP3 multiplier: `--tp3-mult 4.0`
- Use more conservative TP levels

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