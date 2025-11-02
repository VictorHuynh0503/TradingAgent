# ==================== quick_optimize.py ====================
"""
QUICK OPTIMIZATION - Copy and Paste Ready!

Just update:
1. Import your Backtester class
2. Load your df
3. Run!
"""

import matplotlib.pyplot as plt
import numpy as np

# ============================================================
# STEP 1: IMPORT YOUR BACKTESTER AND LOAD DATA
# ============================================================

# TODO: Replace with your imports
# from your_module import Backtester
# df = pd.read_csv('your_data.csv')
# OR: df = load_from_mt5()


# ============================================================
# STEP 2: DEFINE PARAMETERS TO TEST
# ============================================================

# Your parameters from the example
risk_per_trade = [50, 75, 100, 125, 150, 175, 200]
atr_multiplier_sl = [2.5, 3.0, 3.5, 4.0, 4.5, 5.0, 5.5]
tp_multipliers = [(0.8,2,5,7), (1,3,6,9), (1.2,4,8,12)]
atr_multiplier_min = [1.5, 1.75, 2.0, 2.25]
atr_multiplier_max = [3.5, 4.0, 4.5, 5.0]
atr_period = [7, 10, 14, 21, 28]


# ============================================================
# STEP 3: RUN OPTIMIZATION
# ============================================================

def test_and_plot(Backtester, df, param_name, param_values, base_config):
    """Test parameter and create plot"""
    
    print(f"\n{'='*60}")
    print(f"📊 Testing: {param_name}")
    print(f"{'='*60}\n")
    
    results = []
    colors = plt.cm.viridis(np.linspace(0, 1, len(param_values)))
    
    # Test each value
    for i, value in enumerate(param_values):
        config = base_config.copy()
        config[param_name] = value
        
        bt = Backtester(df=df, **config)
        res = bt.run_backtest()
        
        # Extract key metrics
        results.append({
            'value': value,
            'return': res['total_return'],
            'final': res['final_capital'],
            'trades': res['total_trades'],
            'win_rate': res['win_rate'],
            'pf': res['profit_factor'],
            'max_dd': res['max_drawdown'],
            'color': colors[i]
        })
        
        # Print progress
        print(f"  [{i+1}/{len(param_values)}] {value}: "
              f"Return {res['total_return']:+6.2f}% | "
              f"Trades {res['total_trades']:3d} | "
              f"Win% {res['win_rate']:5.1f} | "
              f"PF {res['profit_factor']:4.2f}")
    
    # Create plot
    _plot_results(results, param_name)
    
    # Print best
    best = max(results, key=lambda x: x['return'])
    print(f"\n🏆 BEST: {param_name}={best['value']} → {best['return']:+.2f}%\n")
    
    return results


def _plot_results(results, param_name):
    """Create clean 2-panel plot"""
    
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(14, 5))
    fig.suptitle(f'Optimization: {param_name}', fontsize=14, fontweight='bold')
    
    # LEFT: Equity curves
    for res in results:
        # Simple equity curve approximation
        initial = 1000
        equity = np.linspace(initial, res['final'], res['trades'] + 1)
        
        # Label with return
        label = f"{res['value']} ({res['return']:+.1f}%)"
        if isinstance(res['value'], tuple):
            label = f"{res['value'][:2]}... ({res['return']:+.1f}%)"
        
        ax1.plot(equity, label=label, color=res['color'], 
                linewidth=2.5, alpha=0.8)
    
    ax1.axhline(1000, color='gray', linestyle='--', alpha=0.5)
    ax1.set_title('Equity Curves', fontweight='bold')
    ax1.set_xlabel('Trade Number')
    ax1.set_ylabel('Capital ($)')
    ax1.legend(title=param_name, fontsize=8, loc='best')
    ax1.grid(True, alpha=0.3)
    ax1.yaxis.set_major_formatter(plt.FuncFormatter(lambda x, p: f'${x:,.0f}'))
    
    # RIGHT: Return bars
    labels = [str(r['value'])[:12] for r in results]
    returns = [r['return'] for r in results]
    colors_bar = ['green' if r > 0 else 'red' for r in returns]
    
    bars = ax2.barh(labels, returns, color=colors_bar, alpha=0.7, edgecolor='black')
    ax2.axvline(0, color='black', linestyle='-', linewidth=1)
    ax2.set_title('Returns Comparison', fontweight='bold')
    ax2.set_xlabel('Return (%)')
    ax2.set_ylabel(param_name)
    ax2.grid(True, alpha=0.3, axis='x')
    
    # Value labels
    for bar, ret in zip(bars, returns):
        width = bar.get_width()
        ax2.text(width, bar.get_y() + bar.get_height()/2,
                f' {ret:+.1f}%', ha='left' if width > 0 else 'right',
                va='center', fontweight='bold', fontsize=9)
    
    plt.tight_layout()
    plt.savefig(f'opt_{param_name}.png', dpi=200, bbox_inches='tight')
    plt.show()
    
    print(f"  ✅ Saved: opt_{param_name}.png")


# ============================================================
# STEP 4: RUN ALL TESTS
# ============================================================

def run_all_optimizations(Backtester, df):
    """Run all parameter tests"""
    
    # Base configuration
    base = {
        'risk_amount': 100,
        'atr_multiplier_sl': 3.0,
        'tp_multipliers': (0.8, 2, 5, 7),
        'atr_multiplier_min': 1.75,
        'atr_multiplier_max': 4.0,
        'atr_period': 14
    }
    
    all_results = {}
    
    # Test 1: Risk Amount
    all_results['risk_amount'] = test_and_plot(
        Backtester, df, 'risk_amount', risk_per_trade, base
    )
    
    # Test 2: Stop Loss
    all_results['atr_multiplier_sl'] = test_and_plot(
        Backtester, df, 'atr_multiplier_sl', atr_multiplier_sl, base
    )
    
    # Test 3: TP Multipliers
    all_results['tp_multipliers'] = test_and_plot(
        Backtester, df, 'tp_multipliers', tp_multipliers, base
    )
    
    # Test 4: ATR Min
    all_results['atr_multiplier_min'] = test_and_plot(
        Backtester, df, 'atr_multiplier_min', atr_multiplier_min, base
    )
    
    # Test 5: ATR Max
    all_results['atr_multiplier_max'] = test_and_plot(
        Backtester, df, 'atr_multiplier_max', atr_multiplier_max, base
    )
    
    # Test 6: ATR Period
    all_results['atr_period'] = test_and_plot(
        Backtester, df, 'atr_period', atr_period, base
    )
    
    # Summary
    print("\n" + "="*60)
    print("🎉 OPTIMIZATION COMPLETE!")
    print("="*60)
    print("\nCheck the generated PNG files:")
    for param in all_results.keys():
        print(f"  ✓ opt_{param}.png")
    print("\n")
    
    return all_results


if __name__ == "__main__":
    # Example usage:
    from backtester import Backtester
    from mt5_core import MT5Core
    mt5_core = MT5Core()
    df = mt5_core.get_price_data(symbol='XAUUSD', count=99999)
    results = run_all_optimizations(Backtester, df)