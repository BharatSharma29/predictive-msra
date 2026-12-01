import os
import time
import logging
from datetime import datetime, timedelta

import pandas as pd
from pymongo import MongoClient, DESCENDING

from model_development.forecasting import create_model, forecast_future

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MONGO_URI = os.environ.get(
    "MONGO_URI",
    "mongodb://user-db.scaling.svc.cluster.local:27017"
)

DATABASE = "mongo_scaling"
NAMESPACE = "scaling"
DEPLOYMENT = "user"

HISTORY_HOURS = 6
FORECAST_HORIZON_MINUTES = 5
MINIMUM_OBSERVATIONS = 30
FORECAST_INTERVAL_SECONDS = 60

client = MongoClient(MONGO_URI, serverSelectionTimeoutMS=5000)
db = client[DATABASE]


def generate_forecast():
    now = datetime.utcnow()
    cutoff = now - timedelta(hours=HISTORY_HOURS)

    query = {
        "metadata.namespace": NAMESPACE,
        "metadata.deployment": DEPLOYMENT,
        "timestamp": {"$gte": cutoff},
        "qps_success": {"$ne": None}
    }

    records = list(
        db.microservices.find(
            query,
            {"_id": 0, "timestamp": 1, "qps_success": 1}
        ).sort("timestamp", DESCENDING)
    )

    if not records:
        logger.info("No monitoring records available; skipping forecast")
        return

    df = pd.DataFrame(records)
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True)
    df["qps_success"] = pd.to_numeric(
        df["qps_success"], errors="coerce"
    )
    df = df.dropna(subset=["timestamp", "qps_success"])
    df = df[df["qps_success"] >= 0]

    if df.empty:
        logger.info("No valid QPS observations; skipping forecast")
        return

    latest_observation = df["timestamp"].max()

    if (pd.Timestamp.now(tz="UTC") - latest_observation).total_seconds() > 180:
        logger.info("Monitoring data is stale; skipping forecast")
        return

    # Prophet expects columns named ds (timestamp) and y (observed value).
    history = (
        df.set_index("timestamp")["qps_success"]
        .resample("1min")
        .mean()
        .dropna()
        .reset_index()
        .rename(columns={
            "timestamp": "ds",
            "qps_success": "y"
        })
    )

    # Prophet requires timezone-naive timestamps.
    history["ds"] = pd.to_datetime(
        history["ds"], utc=True
    ).dt.tz_localize(None)

    if len(history) < MINIMUM_OBSERVATIONS:
        logger.info(
            "Insufficient history: %s/%s observations",
            len(history),
            MINIMUM_OBSERVATIONS
        )
        return

    logger.info(
        "Training Prophet using %s observations for deployment '%s'",
        len(history),
        DEPLOYMENT
    )

    model = create_model()
    model.fit(history)

    predictions = forecast_future(
        model,
        history,
        FORECAST_HORIZON_MINUTES
    )

    generated_at = datetime.utcnow()
    forecast_documents = []

    for _, prediction in predictions.iterrows():
        forecast_documents.append({
            "metadata": {
                "namespace": NAMESPACE,
                "deployment": DEPLOYMENT
            },
            "generated_at": generated_at,
            "forecast_for": prediction["ds"].to_pydatetime(),
            "predicted_qps": max(0.0, float(prediction["yhat"])),
            "lower_bound": max(0.0, float(prediction["yhat_lower"])),
            "upper_bound": max(0.0, float(prediction["yhat_upper"])),
            "model": "Prophet"
        })

    if forecast_documents:
        db.forecasts.insert_many(forecast_documents)

        # Remove old predictions to prevent unbounded collection growth.
        db.forecasts.delete_many({
            "forecast_for": {"$lt": generated_at - timedelta(hours=1)}
        })

        logger.info(
            "Stored %s forecast points. First predicted QPS: %.2f",
            len(forecast_documents),
            forecast_documents[0]["predicted_qps"]
        )


if __name__ == "__main__":
    logger.info("Starting Prophet forecasting component")

    while True:
        try:
            generate_forecast()
        except Exception:
            logger.exception("Forecast generation failed")

        time.sleep(FORECAST_INTERVAL_SECONDS)
