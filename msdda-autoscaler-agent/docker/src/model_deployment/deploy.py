import os
import math
from datetime import datetime, timedelta

import scaling.agent as agent
from pymongo import MongoClient, DESCENDING
from kubernetes import client as k8s_client

mongo_uri = os.environ.get(
    "MONGO_URI",
    "mongodb://user-db.scaling.svc.cluster.local:27017"
)

client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
mongodb = client["mongo_scaling"]

stability_count = 6
predictive_cooldown_seconds = 120


def get_current_status():
    query = {
        "metadata.deployment": agent.DEPLOYMENT_NAME,
        "metadata.namespace": agent.NAMESPACE,
        "slo_current": {"$ne": None},
        "slo_target": {"$ne": None},
        "label": {"$in": [1, 2, 3]},
    }

    result = mongodb.microservices.find_one(
        query, sort=[("_id", DESCENDING)]
    )

    if result is None:
        print("No valid monitoring record found; skipping scaling")
        return None

    label = result["label"]
    print(f"Current full label status: {result}")

    if label == 3:
        stability = mongodb.microservices.find(
            query
        ).sort("_id", DESCENDING).limit(stability_count)

        count = 0

        for data in stability:
            count += 1
            print(
                f"Verifying scale down stability: {count}/{stability_count} "
                f"| Record ID: {data.get('_id')} "
                f"| Timestamp: {data.get('timestamp')}"
            )

            if data["label"] != 3:
                print("Scale-down stability not achieved")
                label = 2
                break

        if count < stability_count:
            print("Insufficient valid records for scale-down stability")
            label = 2
        elif label == 3:
            print("Stability for scale down achieved")

    return label


def get_predictive_scale_up():
    now = datetime.utcnow()

    monitoring_query = {
        "metadata.deployment": agent.DEPLOYMENT_NAME,
        "metadata.namespace": agent.NAMESPACE,
        "qps_success": {"$ne": None},
    }

    current_record = mongodb.microservices.find_one(
        monitoring_query,
        sort=[("timestamp", DESCENDING)]
    )

    if current_record is None:
        print("No current QPS data; predictive scaling skipped")
        return None

    current_timestamp = current_record.get("timestamp")

    if (
        current_timestamp is None
        or current_timestamp < now - timedelta(seconds=60)
    ):
        print("Monitoring data is stale; predictive scaling skipped")
        return None

    forecast_query = {
        "metadata.deployment": agent.DEPLOYMENT_NAME,
        "metadata.namespace": agent.NAMESPACE,
        "generated_at": {"$gte": now - timedelta(minutes=3)},
        "forecast_for": {"$gt": now},
    }

    # Select the newest forecast batch and its nearest future prediction.
    forecast = mongodb.forecasts.find_one(
        forecast_query,
        sort=[
            ("generated_at", DESCENDING),
            ("forecast_for", 1)
        ]
    )

    if forecast is None:
        print("No recent valid forecast; using reactive scaling only")
        return None

    try:
        current_qps = float(current_record["qps_success"])
        predicted_qps = float(forecast["predicted_qps"])
    except (TypeError, ValueError, KeyError):
        print("Invalid QPS or forecast value; predictive scaling skipped")
        return None

    if (
        not math.isfinite(current_qps)
        or not math.isfinite(predicted_qps)
        or current_qps <= 0
        or predicted_qps < 0
    ):
        print("Invalid numeric QPS values; predictive scaling skipped")
        return None

    print(
        f"Predictive demand check: current QPS={current_qps:.2f}, "
        f"nearest forecast QPS={predicted_qps:.2f}"
    )

    event_query = {
        "action": "predictive_scale_up",
        "metadata.deployment": agent.DEPLOYMENT_NAME,
        "metadata.namespace": agent.NAMESPACE,
    }

    # Prevent repeated actions on the same forecast batch.
    previous_batch = mongodb.scaling_events.find_one({
        **event_query,
        "forecast_generated_at": forecast["generated_at"],
    })

    if previous_batch is not None:
        print("This forecast batch has already triggered scaling")
        return None

    # Persistent cooldown survives agent restarts.
    recent_action = mongodb.scaling_events.find_one({
        **event_query,
        "timestamp": {
            "$gte": now - timedelta(
                seconds=predictive_cooldown_seconds
            )
        },
    })

    if recent_action is not None:
        print("Predictive scaling cooldown active; skipping scale-up")
        return None

    if predicted_qps >= current_qps * 1.20:
        print("Predictive trigger: forecast demand is at least 20% higher")
        return forecast

    print("Predictive trigger not reached")
    return None



k8s_core_v1 = k8s_client.CoreV1Api()


def has_cpu_unschedulable_replica():
    pods = k8s_core_v1.list_namespaced_pod(
        namespace=agent.NAMESPACE,
        label_selector=f"app={agent.DEPLOYMENT_NAME}",
    )

    for pod in pods.items:
        if pod.status.phase != "Pending":
            continue

        for condition in pod.status.conditions or []:
            if (
                condition.type == "PodScheduled"
                and condition.status == "False"
                and condition.reason == "Unschedulable"
                and "Insufficient cpu" in (condition.message or "")
            ):
                print(f"CPU-unschedulable replica detected: {pod.metadata.name}")
                return True

    return False


def deploy_model():
    label = get_current_status()

    # Check forecast demand before making either a stable-state
    # scale-down decision or a target-achieved no-op decision.
    predictive_forecast = None

    if label in (2, 3):
        predictive_forecast = get_predictive_scale_up()

        if predictive_forecast is not None:
            print("Predictive demand overrides the normal monitoring label")
            label = 1

    deployment = agent.get_deployment()

    if deployment is None:
        print("Target deployment not found")
        return False

    available_replicas = deployment.status.available_replicas or 0
    replicas = deployment.spec.replicas or 0

    container = deployment.spec.template.spec.containers[0]
    resources = container.resources

    cpu_requests = (resources.requests or {}).get("cpu", "unset")
    cpu_limits = (resources.limits or {}).get("cpu", "unset")

    print(f"Available replicas: {available_replicas}")
    print(f"Replicas: {replicas}")
    print(f"Current CPU request: {cpu_requests}")
    print(f"Current CPU limit: {cpu_limits}")

    if available_replicas != replicas:
        if (
            available_replicas < replicas
            and label == 3
            and has_cpu_unschedulable_replica()
        ):
            recent_action = mongodb.scaling_events.find_one({
                "action": "predictive_scale_up",
                "metadata.deployment": agent.DEPLOYMENT_NAME,
                "metadata.namespace": agent.NAMESPACE,
                "timestamp": {
                    "$gte": datetime.utcnow() - timedelta(
                        seconds=predictive_cooldown_seconds
                    )
                },
            })

            if recent_action is None:
                print(
                    "Stable workload and CPU-unschedulable extra replica; "
                    "scaling down by one to recover capacity"
                )
                agent.scale_down()
            else:
                print("Predictive cooldown active; deferring capacity recovery")

            return True

        print("Scaling is already in progress")
        return True

    if label == 1:
        print("Action: Poor performance or predictive demand; scaling up")

        scaled = agent.scale_up()

        if scaled and predictive_forecast is not None:
            mongodb.scaling_events.insert_one({
                "action": "predictive_scale_up",
                "metadata": {
                    "deployment": agent.DEPLOYMENT_NAME,
                    "namespace": agent.NAMESPACE,
                },
                "timestamp": datetime.utcnow(),
                "forecast_generated_at": predictive_forecast["generated_at"],
                "forecast_for": predictive_forecast["forecast_for"],
                "predicted_qps": float(
                    predictive_forecast["predicted_qps"]
                ),
            })

            print("Predictive scaling action recorded in MongoDB")

    elif label == 3:
        recent_predictive_action = mongodb.scaling_events.find_one({
            "action": "predictive_scale_up",
            "metadata.deployment": agent.DEPLOYMENT_NAME,
            "metadata.namespace": agent.NAMESPACE,
            "timestamp": {
                "$gte": datetime.utcnow() - timedelta(
                    seconds=predictive_cooldown_seconds
                )
            },
        })

        if recent_predictive_action is not None:
            print(
                "Predictive cooldown active; suppressing scale-down"
            )
        else:
            print("Action: Performance is stable; scaling down")
            agent.scale_down()

    elif label == 2:
        print("Performance achieves the target, nothing to do")

    else:
        print("No valid database result; skipping scaling")

    return True
