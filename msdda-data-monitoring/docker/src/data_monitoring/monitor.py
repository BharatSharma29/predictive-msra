import os
import math
import datetime
import requests
from pymongo import MongoClient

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


class Microservice:
    def __init__(
        self, name, performance_metric, latency_metric, time_frame,
        job, method, route, target, quantile, namespace, deployment
    ):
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


def query_prometheus(query, query_name):
    try:
        response = requests.get(
            prometheus_base_url,
            params={"query": query},
            timeout=10,
        )
        response.raise_for_status()
        result = response.json()

        if result.get("status") != "success":
            print(f"Prometheus query failed: {query_name}", flush=True)
            return []

        return result.get("data", {}).get("result", [])

    except (requests.RequestException, ValueError) as error:
        print(f"Prometheus error ({query_name}): {error}", flush=True)
        return []


def get_values(results):
    if not results:
        return None

    try:
        values = [
            float(item["value"][1])
            for item in results
        ]
        total = sum(values)
        return total if math.isfinite(total) else None
    except (KeyError, IndexError, TypeError, ValueError):
        return None


def get_metrics(service):
    selector = (
        f'namespace="{service.namespace}",'
        f'service="{service.deployment}"'
    )
    window = service.time_frame

    total_query = (
        "sum(rate(request_duration_seconds_count"
        f'{{{selector}}}[{window}]))'
    )

    within_slo_query = (
        "sum(rate(request_duration_seconds_bucket"
        f'{{{selector},le="0.00004"}}[{window}]))'
    )

    latency_sum_query = (
        "sum(rate(request_duration_seconds_sum"
        f'{{{selector}}}[{window}]))'
    )

    success_query = (
        "sum(rate(request_duration_seconds_count"
        f'{{{selector},status_code=~"2.."}}[{window}]))'
    )

    failure_query = (
        "sum(rate(request_duration_seconds_count"
        f'{{{selector},status_code!~"2.."}}[{window}]))'
    )

    replicas_query = (
        "sum(kube_deployment_spec_replicas"
        f'{{namespace="{service.namespace}",'
        f'deployment="{service.deployment}"}})'
    )

    total = get_values(query_prometheus(total_query, "total requests"))
    within_slo = get_values(
        query_prometheus(within_slo_query, "requests within SLO")
    )
    latency_sum = get_values(
        query_prometheus(latency_sum_query, "latency sum")
    )
    qps_success = get_values(
        query_prometheus(success_query, "successful requests")
    )
    qps_failure = get_values(
        query_prometheus(failure_query, "failed requests")
    )
    replicas = get_values(
        query_prometheus(replicas_query, "replicas")
    )

    slo_current = None
    if total is not None and total > 0 and within_slo is not None:
        slo_current = within_slo / total

    latency = None
    if total is not None and total > 0 and latency_sum is not None:
        latency = latency_sum / total

    if qps_success is None:
        qps_success = 0.0
    if qps_failure is None:
        qps_failure = 0.0

    failure_rate = None
    request_rate = qps_success + qps_failure
    if request_rate > 0:
        failure_rate = (qps_failure / request_rate) * 100

    return {
        "latency": latency,
        "slo_target": float(service.target),
        "slo_current": slo_current,
        "failure_rate": failure_rate,
        "performance": None,
        "qps_success": qps_success,
        "qps_failure": qps_failure,
        "replicas": replicas,
    }


def get_label(data):
    current = data.get("slo_current")
    target = data.get("slo_target")
    failure_rate = data.get("failure_rate")

    if current is None or target is None:
        return None

    try:
        current = float(current)
        target = float(target)

        if not math.isfinite(current) or not math.isfinite(target):
            return None

        if current < target:
            return 1

        if failure_rate is not None and float(failure_rate) > 2.0:
            return 1

        if current == target:
            return 2

        if failure_rate is None:
            return 2

        return 3

    except (TypeError, ValueError):
        return None


def get_time_series_entry(service, values):
    entry = dict(values)
    entry["label"] = get_label(entry)
    entry["metadata"] = {
        "name": service.name,
        "namespace": service.namespace,
        "deployment": service.deployment,
    }
    entry["timestamp"] = datetime.datetime.utcnow()
    print(entry, flush=True)
    return entry


def persist_data(entry):
    if "microservices" not in mongodb.list_collection_names():
        mongodb.create_collection("microservices")

    mongodb.microservices.insert_one(entry)
