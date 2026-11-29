import os
import scaling.agent as agent
from pymongo import MongoClient, DESCENDING

mongo_uri = os.environ.get(
    "MONGO_URI",
    "mongodb://user-db.scaling.svc.cluster.local:27017"
)
client = MongoClient(mongo_uri, serverSelectionTimeoutMS=5000)
mongodb = client["mongo_scaling"]

stability_count = 6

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
            print(f"Verifying scale down stability: {count}/{stability_count}")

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


def deploy_model():
    label = get_current_status()
    deployment = agent.get_deployment()

    if deployment is None:
        print("Target deployment not found")
        return False

    availableReplicas = deployment.status.available_replicas or 0
    replicas = deployment.spec.replicas or 0
    cpuRequests = deployment.spec.template.spec.containers[0].resources.requests['cpu']
    cpuLimits = deployment.spec.template.spec.containers[0].resources.limits['cpu']

    print(f"Available replicas: {availableReplicas}")
    print(f"Replicas: {replicas}")
    print(f"Current CPU request: {cpuRequests}")
    print(f"Current CPU limit: {cpuLimits}")

    if availableReplicas == replicas:
        if label == 1:
            print("Action: Poor performance, scaling up the microservice")
            agent.scale_up()
        elif label == 3:
            print("Action: Performance is better than expected, scaling down")
            agent.scale_down()
        elif label == 2:
            print("Performance achieves the target, nothing to do")
        else:
            print("No valid database result; skipping scaling")
    else:
        print("Scaling is already in progress")

    return True
