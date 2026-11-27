import os
import scaling.agent as agent
from pymongo import MongoClient, DESCENDING

mongo_user = os.environ['MONGO_USER']
mongo_password = os.environ['MONGO_PASSWORD']

mongo_uri = F"mongodb://{mongo_user}:{mongo_password}@mas-mongo-ce-0.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017,mas-mongo-ce-1.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017,mas-mongo-ce-2.mas-mongo-ce-svc.mongoce.svc.cluster.local:27017"
client = MongoClient(mongo_uri, authMechanism="SCRAM-SHA-256", tlsinsecure=True, authSource="admin", maxPoolSize=100, retryWrites=True, tls=True)
mongodb = client["mongo_scaling"]

stability_count = 6

def get_current_status():
    result = mongodb.microservices.find_one(sort=[('_id', DESCENDING)])
    if result is not None:
        label = result['label']
        print(f"Current full label status: {result}")

        # Before suggesting scale down, we need to make sure it has a stability period
        if label == 3:
            stability = mongodb.microservices.find(sort=[('_id', DESCENDING)]).limit(stability_count)
            count = 1
            for data in stability:
                print(f"Verifying scale down stability: {count}/{stability_count}")
                if data['label'] != 3:
                    print("No stability achieved, we don't want to scale down yet")
                    label = 2
                    break
                count = count + 1
            if count == 7:
                print("Stability for scale down achieved")

        return label
    else:
        return None


def deploy_model():
    label = get_current_status()
    deployment = agent.get_deployment()
    availableReplicas = deployment.status.available_replicas
    replicas = deployment.status.replicas
    cpuRequests = deployment.spec.template.spec.containers[0].resources.requests['cpu']
    cpuLimits = deployment.spec.template.spec.containers[0].resources.limits['cpu']
    print(f"Available replicas: {availableReplicas}")
    print(f"Replicas: {replicas}")
    print(f"Current CPU request: {cpuRequests}")
    print(f"Current CPU limit: {cpuLimits}")

    if availableReplicas == replicas:
        if label is not None:
            if label == 1:
                print("Action: Poor performance, scaling up the microservice")
                agent.scale_up()
            elif label == 3:
                print("Action: Performance is better than expected, scaling down to keep resources under control")
                agent.scale_down()
            else:
                print("Performance achieves the target, nothing to do")
        else:
            print("No database result found, skipping scaling")
    else:
        print("Scaling is already in progress")

    return True
