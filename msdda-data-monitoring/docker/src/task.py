import time
from datetime import datetime
import data_monitoring.monitor as monitor


user_service = monitor.Microservice(
    name="getUsers",
    performance_metric=None,
    latency_metric="microservices_demo_user_request_latency_microseconds",
    time_frame="5m",
    job=None,
    method="getUsers",
    route=None,
    target="0.85",
    quantile=None,
    namespace="scaling",
    deployment="user"
)


def run_script():
    print(f"Running Data Monitoring component at {datetime.now()}")

    while True:
        try:
            print("############### Gathering microservice information ###############")

            time_series = monitor.get_metrics(user_service)
            entry = monitor.get_time_series_entry(user_service, time_series)
            monitor.persist_data(entry)

        except Exception as error:
            print(f"Monitoring cycle failed: {error}")

        time.sleep(10)


if __name__ == "__main__":
    run_script()
