import requests
import datetime
import os

# import MongoClient
from pymongo import MongoClient

requests.packages.urllib3.disable_warnings()

# EKS testbed connections
mongo_uri = os.environ.get(
    "MONGO_URI",
    "mongodb://user-db.scaling.svc.cluster.local:27017"
)
prometheus_base_url = os.environ.get(
    "PROMETHEUS_URL",
    "http://prometheus-server.monitoring.svc.cluster.local/api/v1/query"
)

client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
mongodb = client["mongo_scaling"]

def get_time_series_entry(microservice, time_series_value):
    entry = time_series_value
    entry["label"] = get_label(time_series_value)
    entry["metadata"] = {
        "name": microservice.name,
        "namespace": microservice.namespace,
        "deployment": microservice.deployment,
    }
    entry["timestamp"] = datetime.datetime.utcnow()
    print(entry)
    return entry


def query_prometheus(query, query_name):
    try:
        response = requests.get(
            prometheus_base_url,
            params={"query": query},
            timeout=10,
        )
        response.raise_for_status()
        metric_result = response.json()

        if metric_result.get("status") != "success":
            print(f"Prometheus query failed: {query_name}")
            return None

        return metric_result.get("data", {}).get("result") or None

    except (requests.RequestException, ValueError) as error:
        print(f"Prometheus error for {query_name}: {error}")
        return None


def get_values(results):
    if not results:
        return None

    try:
        import math
        value = float(results[0]["value"][1])
        return value if math.isfinite(value) else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def get_metrics(metrics):
    selector = (
        f'namespace="{metrics.namespace}",'
        f'service="{metrics.deployment}",'
        f'method="{metrics.method}"'
    )

    qps_query = (
        "sum(rate("
        f'microservices_demo_user_request_count{{{selector}}}'
        f'[{metrics.time_frame}]'
        "))"
    )

    latency_sum_query = (
        "sum(rate("
        f'microservices_demo_user_request_latency_microseconds_sum'
        f'{{{selector}}}[{metrics.time_frame}]'
        "))"
    )

    latency_count_query = (
        "sum(rate("
        f'microservices_demo_user_request_latency_microseconds_count'
        f'{{{selector}}}[{metrics.time_frame}]'
        "))"
    )

    qps = get_values(query_prometheus(qps_query, "QPS"))
    latency_sum = get_values(
        query_prometheus(latency_sum_query, "latency sum")
    )
    latency_count = get_values(
        query_prometheus(latency_count_query, "latency count")
    )

    average_latency = None
    if latency_sum is not None and latency_count is not None:
        if latency_count > 0:
            average_latency = latency_sum / latency_count

    replicas_query = (
        "kube_deployment_spec_replicas"
        f'{{namespace="{metrics.namespace}",'
        f'deployment="{metrics.deployment}"}}'
    )
    replicas = get_values(
        query_prometheus(replicas_query, "deployment replicas")
    )

    return {
        "latency": average_latency,
        "slo_target": metrics.target,
        "slo_current": None,
        "failure_rate": None,
        "performance": None,
        "qps_success": qps,
        "qps_failure": None,
        "replicas": replicas,
    }


class Microservice:
    def __init__(
        self,
        name,
        performance_metric,
        latency_metric,
        time_frame,
        job,
        method,
        route,
        target,
        quantile,
        namespace,
        deployment,
    ) -> None:
        self.name = name
        self.performance_metric = performance_metric
        self.latency_metric = latency_metric
        self.time_frame = time_frame
        self.job = job
        self.method = method
        self.route = route
        self.target = target
        self.quantile = quantile
        self.namespace = namespace
        self.deployment = deployment


def persist_data(entry):
    if "microservices" not in mongodb.collection_names():
        mongo_version = mongodb.command({"buildInfo": 1})["version"]
        print(mongo_version)
        if int(mongo_version[0]) >= 5:
            collection = {
                "timeField": "timestamp",
                "metaField": "metadata",
                "granularity": "seconds",
            }
            mongodb.create_collection(
                "microservices", timeseries=collection, expireAfterSeconds=21600
            )
        else:
            mongodb.create_collection("microservices")
            # TTL of 6 hours
            mongodb.microservices.ensure_index(
                "timestamp", expireAfterSeconds=6 * 60 * 60
            )
        print("Collection is created !!")

    mongodb.microservices.insert_one(entry)


def get_label(time_series):
    # 1 - Poor: SLO is below target; scaling up may be required.
    # 2 - Achieves: SLO meets target; maintain current resources.
    # 3 - Exceeds: SLO exceeds target and failure rate permits scale-down.
    # None - Insufficient or invalid monitoring data; do not scale.

    slo_current = time_series.get("slo_current")
    slo_target = time_series.get("slo_target")
    failure_rate = time_series.get("failure_rate")

    # SLO measurements are essential for classification.
    if slo_current is None or slo_target is None:
        return None

    try:
        current_performance = float(slo_current)
        target_performance = float(slo_target)
    except (TypeError, ValueError):
        return None

    if not all(map(lambda value: __import__("math").isfinite(value),
                   (current_performance, target_performance))):
        return None

    # Poor SLO performance takes priority and triggers scale-up.
    if current_performance < target_performance:
        return 1

    # Equal or better performance should not automatically trigger scale-down.
    if current_performance == target_performance:
        return 2

    # Scale-down requires valid failure-rate information.
    if failure_rate is None:
        return 2

    try:
        failure_rate = float(failure_rate)
    except (TypeError, ValueError):
        return 2

    if not __import__("math").isfinite(failure_rate):
        return 2

    if failure_rate > 2.0:
        return 1

    return 3
