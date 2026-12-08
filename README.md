# When2Fly — When should you book your flight in India?

SQL-first analysis of ~300k Indian domestic airfares (Kaggle EaseMyTrip dataset) that powers a static, mobile-first web app, a Tableau Public dashboard and a 1-page report. See [SPEC.md](SPEC.md).

> Skeleton: question, key findings, charts, live links and results are added as the analysis is completed.

## Question
When should you book, which airline is cheapest, and does a 1-stop flight really save money?

## Data
Kaggle "Flight Price Prediction" (EaseMyTrip, scraped early 2022). Raw data is not committed.

1. Download from Kaggle: https://www.kaggle.com/datasets/shubhambathwal/flight-price-prediction
   (CLI alternative: `kaggle datasets download -d shubhambathwal/flight-price-prediction`)
2. Unzip and place `Clean_Dataset.csv`, `economy.csv`, `business.csv` in `analysis/data/raw/`.

## Reproduce
```
make setup      # venv, Python deps, npm install
make load       # build analysis/data/when2fly.duckdb from raw CSVs
make analysis   # run SQL analyses, charts, CSV exports
make export     # generate JSON into web/public/data
make test       # data-quality and schema tests
```

## Key findings
_TBD_

## Links
- Live app: _TBD_
- Tableau dashboard: _TBD_
- Report: [REPORT.md](REPORT.md)

## Limitations
One scrape window (early 2022); one booking site; airline landscape has changed since; no demand or seat data; only 6 metros.
