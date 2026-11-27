import os
import logging
import pandas as pd

from pymongo import MongoClient


logger = logging.getLogger(__name__)


def load_historical_qps():

    mongo_uri = os.getenv(
        "MONGO_URI",
        "mongodb://msra-user-db:27017"
    )

    client = MongoClient(
        mongo_uri,
        serverSelectionTimeoutMS=5000
    )

    try:
        client.admin.command("ping")

        collection = client["mongo_scaling"]["microservices"]

        records = collection.find(
            {
                "metadata.name": "login",
                "qps_success": {"$ne": None},
                "timestamp": {"$type": "date"}
            },
            {
                "_id": 0,
                "timestamp": 1,
                "qps_success": 1
            }
        ).sort("timestamp", 1)

        data = list(records)

        if not data:
            raise ValueError("No historical QPS records found")

        df = pd.DataFrame(data)

        df["timestamp"] = pd.to_datetime(
    	    df["timestamp"],
    	    utc=True,
    	    errors="coerce"
	).dt.tz_localize(None)

        df["qps_success"] = pd.to_numeric(
            df["qps_success"],
            errors="coerce"
        ) / 100.0

        df = df.dropna(
            subset=["timestamp", "qps_success"]
        )

        df = df[
            df["qps_success"].ge(0)
        ]

        df = df.rename(
            columns={
                "timestamp": "ds",
                "qps_success": "y"
            }
        )

        df = (
            df.set_index("ds")
            .sort_index()["y"]
            .resample("1min")
            .mean()
            .dropna()
            .reset_index()
        )

        if len(df) < 30:
            raise ValueError(
                "Insufficient historical data for forecasting"
            )

        logger.info(
            "Prepared %d one-minute observations",
            len(df)
        )

        return df

    finally:
        client.close()
