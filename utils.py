import numpy as np
def calculate_lsr_slope(prices_series, period):
    """
    Calculate least squares regression slope using NumPy
    prices_series: numpy array or pandas series of close prices
    period: lookback period
    Returns: slope value
    """
    # Get last 'period' prices
    y = prices_series[-period:]
    
    # Create x values: 0, 1, 2, ..., period-1
    x = np.arange(period)
    
    # Calculate means
    x_mean = np.mean(x)
    y_mean = np.mean(y)
    
    # Calculate slope using vectorized operations
    # slope = Σ((x - x_mean) * (y - y_mean)) / Σ((x - x_mean)²)
    numerator = np.sum((x - x_mean) * (y - y_mean))
    denominator = np.sum((x - x_mean) ** 2)
    
    if denominator == 0:
        return 0.0
    
    slope = numerator / denominator
    return slope