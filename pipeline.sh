#!/bin/bash

PYTHON="/Users/srinathpinapati/Projects/StockAnalyticsviaSQL/venv/bin/python"
PSQL="/opt/homebrew/bin/psql"
PROJECT="/Users/srinathpinapati/Projects/StockAnalyticsviaSQL"
DB="stock_analytics"
LOG="/Users/srinathpinapati/Projects/StockAnalyticsviaSQL/logs/pipeline.log"
SQLFILES=("vwap.sql" "rolling_volatility.sql" "momentum.sql" "bollinger.sql")

echo "Start Pipeline: $(date)" >> $LOG

echo "Run Extra Ingestion ..." >> $LOG
$PYTHON $PROJECT/extra_ingestion.py >> $LOG 2>&1

if [ $? -ne 0 ]; then
    echo "FAILED to RUN." >> $LOG
    exit 1
fi

for item in "${SQLFILES[@]}"; do
    echo "Running $item ..." >> $LOG
    $PSQL $DB -f $PROJECT/$item >> $LOG 2>&1
    if [ $? -ne 0 ]; then
        echo "FAILED to RUN sql." >> $LOG
        exit 1
    fi
done


echo "Finished Pipeleine: $(date)" >> $LOG
