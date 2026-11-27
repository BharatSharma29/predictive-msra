import logging

import numpy as np
import pandas as pd

from prophet import Prophet
from sklearn.metrics import mean_absolute_error, mean_squared_error

logger = logging.getLogger(__name__)


def create_model():
    return Prophet(
        growth="linear",
        daily_seasonality=False,
        weekly_seasonality=False,
        yearly_seasonality=False,
        changepoint_prior_scale=0.05,
        interval_width=0.95
    )


def chronological_backtest(df):

    df = df.sort_values("ds").reset_index(drop=True)

    split_index = int(len(df) * 0.8)

    train = df.iloc[:split_index].copy()
    test = df.iloc[split_index:].copy()

    if len(train) < 100 or len(test) < 20:
        raise ValueError("Insufficient observations for backtesting")

    model = create_model()
    model.fit(train)

    predictions = model.predict(test[["ds"]])

    actual = test["y"].to_numpy()
    predicted = predictions["yhat"].to_numpy()

    mae = mean_absolute_error(actual, predicted)
    rmse = np.sqrt(mean_squared_error(actual, predicted))

    baseline = np.full(len(test), train["y"].iloc[-1])

    baseline_mae = mean_absolute_error(actual, baseline)
    baseline_rmse = np.sqrt(
        mean_squared_error(actual, baseline)
    )

    results = pd.DataFrame({
        "ds": test["ds"].values,
        "actual_qps": actual,
        "predicted_qps": predicted,
        "lower_bound": predictions["yhat_lower"].values,
        "upper_bound": predictions["yhat_upper"].values
    })

    return {
        "model": model,
        "train": train,
        "test": test,
        "results": results,
        "mae": mae,
        "rmse": rmse,
        "baseline_mae": baseline_mae,
        "baseline_rmse": baseline_rmse
    }


def forecast_future(model, history, horizon_minutes):

    future = pd.DataFrame({
        "ds": pd.date_range(
            start=history["ds"].max() + pd.Timedelta(minutes=1),
            periods=horizon_minutes,
            freq="min"
        )
    })

    forecast = model.predict(future)

    forecast["yhat"] = forecast["yhat"].clip(lower=0)
    forecast["yhat_lower"] = forecast["yhat_lower"].clip(lower=0)
    forecast["yhat_upper"] = forecast["yhat_upper"].clip(lower=0)

    return forecast[
        ["ds", "yhat", "yhat_lower", "yhat_upper"]
    ]
