import requests
import datetime
import os

# import MongoClient
from pymongo import MongoClient

requests.packages.urllib3.disable_warnings()
mongo_user = os.environ["MONGO_USER"]
mongo_password = os.environ["MONGO_PASSWORD"]
thanos_base_url = os.environ["THANOS_URL"]
thanos_token = os.environ["THANOS_TOKEN"]

# Creating a client
# dev
# mongo_uri = F"mongodb://{mongo_user}:{mongo_password}@localhost:27017"
mongo_uri = f"mongodb://{mongo_user}:{mongo_password}@mas-mongo-ce-0.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017,mas-mongo-ce-1.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017,mas-mongo-ce-2.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017"
client = MongoClient(
    mongo_uri,
    authMechanism="SCRAM-SHA-256",
    tlsinsecure=True,
    authSource="admin",
    maxPoolSize=100,
    retryWrites=True,
    tls=True,
)
mongodb = client["mongo_scaling"]

# Using thanos to connect to prometheus:
# https://docs.openshift.com/container-platform/4.10/monitoring/enabling-monitoring-for-user-defined-projects.html
# thanos_base_url = "https://thanos-querier-openshift-monitoring.apps.mas-squad-idp.cp.fyre.ibm.com/api/v1/query"
# thanos_token = "eyJhbGciOiJSUzI1NiIsImtpZCI6IjR0ZktoUVR5emo1RVc5dWZxamlaT3RTb000U3hzYlBhWGZTVWtJQ2NYUmsifQ.eyJpc3MiOiJrdWJlcm5ldGVzL3NlcnZpY2VhY2NvdW50Iiwia3ViZXJuZXRlcy5pby9zZXJ2aWNlYWNjb3VudC9uYW1lc3BhY2UiOiJvcGVuc2hpZnQtdXNlci13b3JrbG9hZC1tb25pdG9yaW5nIiwia3ViZXJuZXRlcy5pby9zZXJ2aWNlYWNjb3VudC9zZWNyZXQubmFtZSI6InByb21ldGhldXMtdXNlci13b3JrbG9hZC10b2tlbi1qdzZjcCIsImt1YmVybmV0ZXMuaW8vc2VydmljZWFjY291bnQvc2VydmljZS1hY2NvdW50Lm5hbWUiOiJwcm9tZXRoZXVzLXVzZXItd29ya2xvYWQiLCJrdWJlcm5ldGVzLmlvL3NlcnZpY2VhY2NvdW50L3NlcnZpY2UtYWNjb3VudC51aWQiOiI2YTk3NzdmZC1jYTEzLTQ5ZmMtYWMzZS1iMmNiZWE5NTY2OGEiLCJzdWIiOiJzeXN0ZW06c2VydmljZWFjY291bnQ6b3BlbnNoaWZ0LXVzZXItd29ya2xvYWQtbW9uaXRvcmluZzpwcm9tZXRoZXVzLXVzZXItd29ya2xvYWQifQ.wX1V3xqHt0UIJD_LCN9PESYrucmauLxf19HM9VEEaQtQyeh4OA0vXt7_eCXCYwpMIfDX8mbcFDmI5Z2Jv_qF9w1wN5QMqrOUENKHL1sVRyO8zGbBsDoCGBswcKiTVkWiD2n_wi1tR6twV7E6-AxqM05Fv2dcuu56XirWz2nkTeE-oIwThKLBXk9Ze0RvRIjIE70jVMxXTnleMA8YnPme8hxioC2SUqtAqIu0ozZN1uAODcQYqJE4fsUgrC3fWX6cEAdguYREGCr1kQT9l-JqZSe8NUnrYg0Y_JRFLOrkAM2-rve6X9dYYjBrKLzMA3_3xaanDEru5pvuHRMjY09KJuNptfT46RrIWXkszo5GAcbt7LrCu_TCSST_oxxEZTey_Rwu3UzaY5-BKAva0TZRfnaf3AshNCl4vIEjFnwzd29RZSqU1_8cop23H9SHyVOkpsrCnyIn3ShmTZFycBlnCK7gWR1W9NuX48zFeyEeyGkCrPnbJPQuzl8_w_GoomSyvoRzP4CGdnv_BB2leuxwB2pz6fDWTbORy3-40Id47TjYt_dYLapW5B37KrqmAoaxRgIszHqf-qJgYgWpqq-dxnwYpeC4kxZqkjSEUkB7zBERFyIQQgy7XmUXid0KF6cIUnxLKhCnBIbTKxCVPo9SCV7fd9IGo8xCgnkXpbQykWA"

headersAuth = {
    "Authorization": "Bearer " + str(thanos_token),
}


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


def get_metrics(metrics):
    time_series_data = {}
    time_series_data["latency"] = get_latency(
        metric=metrics.latency_metric,
        method=metrics.method,
        time_frame=metrics.time_frame,
    )
    time_series_data["slo_target"] = metrics.target
    time_series_data["slo_current"] = get_slo_percentage(
        metrics.performance_metric,
        metrics.job,
        metrics.route,
        "200",
        metrics.time_frame,
        metrics.quantile,
    )
    time_series_data["failure_rate"] = get_failure_rate(
        metrics.performance_metric,
        metrics.job,
        metrics.route,
        "500",
        metrics.time_frame,
    )
    time_series_data["performance"] = get_performance(
        metrics.performance_metric,
        metrics.job,
        metrics.route,
        "200",
        metrics.time_frame,
        metrics.target,
    )
    time_series_data["qps_success"] = get_qps(
        metrics.performance_metric,
        metrics.job,
        metrics.route,
        "200",
        metrics.time_frame,
    )
    time_series_data["qps_failure"] = get_qps(
        metrics.performance_metric,
        metrics.job,
        metrics.route,
        "500",
        metrics.time_frame,
    )
    time_series_data["replicas"] = get_replicas(
        namespace=metrics.namespace, deployment=metrics.deployment
    )
    # print(time_series_data)
    return time_series_data


def query_prometheus(query, query_name):
    # print(f"Getting {query_name}")
    # print(query)
    response = requests.get(
        thanos_base_url, params={"query": query}, verify=False, headers=headersAuth
    )
    if response.status_code == 200:
        metric_result = response.json()
        if metric_result["status"] == "success":
            if not metric_result["data"]["result"]:
                return None
            else:
                # print(metric_result["data"]["result"])
                return metric_result["data"]["result"]
        else:
            print(f"Error: {metric_result['status']}")
            return None
    else:
        print(f"Error: {response.status_code}")


def get_values(metrics):
    if metrics is not None:
        values = metrics[0]["value"]
        # first value is the scrape timestamp we don't need
        # second value is the real metric value
        # print(values[1])
        if values[1] == "NaN":
            return None
        else:
            return values[1]
    else:
        return None


def get_latency(metric, method, time_frame):
    query = (
        "sum by(container) (rate("
        + metric
        + "{method='"
        + method
        + "'}["
        + time_frame
        + "]))"
    )
    results = query_prometheus(query, "latency")
    return get_values(results)


def get_slo_percentage(metric, job, route, status_code, time_frame, quantile):
    query = (
        "sum(rate("
        + metric
        + "_bucket{job='"
        + job
        + "', route='"
        + route
        + "', status_code='"
        + status_code
        + "', le='"
        + quantile
        + "'}["
        + time_frame
        + "])) by (job) / "
        + "sum(rate(request_duration_seconds_count{job='"
        + job
        + "', route='"
        + route
        + "', status_code='"
        + status_code
        + "'}["
        + time_frame
        + "])) by (job)"
    )
    results = query_prometheus(query, "slo_percentage")
    return get_values(results)


def get_failure_rate(metric, job, route, status_code, time_frame):
    query = (
        "sum(rate("
        + metric
        + "_bucket{job='"
        + job
        + "', route='"
        + route
        + "', status_code='"
        + status_code
        + "'}["
        + time_frame
        + "])) by (job) / "
        + "sum(rate("
        + metric
        + "_bucket{job='"
        + job
        + "', route='"
        + route
        + "'}["
        + time_frame
        + "])) by (job) * 100"
    )
    results = query_prometheus(query, "failure_rate")
    return get_values(results)


def get_performance(metric, job, route, status_code, time_frame, target):
    query = (
        "histogram_quantile("
        + target
        + ", sum(rate("
        + metric
        + "_bucket{job='"
        + job
        + "', route='"
        + route
        + "', status_code='"
        + status_code
        + "'}["
        + time_frame
        + "])) by (job, le))"
    )
    results = query_prometheus(query, "performance")
    return get_values(results)


def get_qps(metric, job, route, status_code, time_frame):
    query = (
        "sum(rate("
        + metric
        + "_count{job='"
        + job
        + "',status_code=~'"
        + status_code
        + "',route='"
        + route
        + "'}["
        + time_frame
        + "])) * 100"
    )
    results = query_prometheus(query, "QPS " + status_code)
    return get_values(results)


def get_replicas(namespace, deployment):
    query = (
        "kube_deployment_spec_replicas{namespace='"
        + namespace
        + "', deployment='"
        + deployment
        + "'}"
    )
    results = query_prometheus(query, "PODs replicas " + namespace + ":" + deployment)
    return get_values(results)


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
    # 1- Poor: The microservice in this time window is not meeting the requirement metrics and could lead to an SLA violation;
    # 2- Achieves: The microservice in this time window meets the requirement metrics and is in a healthy state; and
    # 3- Exceeds: The microservice exceeds the requirement metrics and could potentially waste cluster resources by running in an unnecessary optimized mode.
    label = 2
    current_performance = (
        round(float(time_series["slo_current"]), 2)
        if time_series["slo_current"] is not None
        else None
    )
    # Check if current SLO is below the target
    if (
        current_performance is not None and current_performance is not None
        and float(time_series["slo_target"]) > current_performance
    ):
        label = 1
    elif (
        current_performance is not None and current_performance is not None
        and float(time_series["slo_target"]) < current_performance
    ):
        label = 3
    else:
        label = 3

    # Check if failure rate is not under control
    if (
        time_series["failure_rate"] is not None
        and float(time_series["failure_rate"]) > 2.0
    ):
        label = 1

    return label
