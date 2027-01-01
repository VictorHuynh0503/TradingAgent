# BTCUSD M5 hybrid artifacts

Train/tune writes the classifier bundle here:

- `model.joblib` — fitted classifier
- `threshold.json` — probability threshold + metadata
- `params.yaml` — strategy + label + model params
- `features.json` — ordered feature names

```bash
pip install -e ".[dev,research]"
python -m tradingbot.cli.ingest --symbol BTCUSD --timeframe M5 --count 5000
python -m tradingbot.cli.research train --symbol BTCUSD --timeframe M5
run.bat dry BTCUSD 100 M5
```

Artifact binaries are gitignored; this README is kept.
