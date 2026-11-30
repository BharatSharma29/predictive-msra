import time
from datetime import datetime
import data_monitoring.monitor as monitor

SERVICES = [
    {
        "name": "getUsers",
        "deployment": "user",
        "target": 0.85,
    },
    {
        "name": "getCatalogue",
        "deployment": "catalogue",
        "target": 0.85,
    },
    {
        "name": "getCarts",
        "deployment": "carts",
        "target": 0.85,
    },
]

def run_script():
    print(f"Starting monitoring component at {datetime.now()}", flush=True)

    while True:
        for service in SERVICES:
            try:
                metrics = monitor.Microservice(
                    name=service["name"],
                    performance_metric=None,
                    latency_metric="request_duration_seconds",
                    time_frame="5m",
                    job=None,
                    method=None,
                    route=None,
                    target=str(service["target"]),
                    quantile=None,
                    namespace="scaling",
                    deployment=service["deployment"],
                )

                print(f"Collecting {service['deployment']} metrics", flush=True)
                values = monitor.get_metrics(metrics)
                entry = monitor.get_time_series_entry(metrics, values)
                monitor.persist_data(entry)

            except Exception as error:
                print(
                    f"Monitoring failed for {service['deployment']}: {error}",
                    flush=True,
                )

        time.sleep(10)

if __name__ == "__main__":
    run_script()
