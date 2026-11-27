import threading
from datetime import datetime
import data_monitoring.monitor as monitor


def run_script():
    threading.Timer(10.0, run_script).start()
    print("############### Gathering microservice information ###############")

    userLogin = monitor.Microservice(
        name="login",
        performance_metric="request_duration_seconds",
        latency_metric="microservices_demo_user_request_latency_microseconds_sum",
        time_frame="1m",
        job="user",
        method="login",
        route="login",
        target="0.85",
        quantile="2.5",
        namespace="scaling",
        deployment="user"
    )
    time_series = monitor.get_metrics(userLogin)
    entry = monitor.get_time_series_entry(userLogin, time_series)
    monitor.persist_data(entry)


print(f"Running Data Monitoring component script at {datetime.now()}")
run_script()
