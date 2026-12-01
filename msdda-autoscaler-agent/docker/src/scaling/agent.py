from kubernetes import client, config

DEPLOYMENT_NAME = "user"
NAMESPACE = "scaling"

config.load_incluster_config()

k8s_apps_v1 = client.AppsV1Api()


def scale_up(namespace_name=NAMESPACE, deployment_name=DEPLOYMENT_NAME):
    deployment = k8s_apps_v1.read_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name
    )

    if deployment is None:
        return False

    current_replicas = deployment.spec.replicas or 0

    if current_replicas >= 20:
        print("Max number of replicas reached: 20")
        return False

    new_replicas = current_replicas + 1

    print(f"Current number of replicas: {current_replicas}")
    print(f"Number of replicas after scale up: {new_replicas}")

    response = k8s_apps_v1.patch_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name,
        body={"spec": {"replicas": new_replicas}}
    )

    print("Deployment updated. status='%s'" % str(response.status))
    return True


def scale_down(namespace_name=NAMESPACE, deployment_name=DEPLOYMENT_NAME):
    deployment = k8s_apps_v1.read_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name
    )

    if deployment is None:
        return False

    current_replicas = deployment.spec.replicas or 0

    if current_replicas <= 1:
        print("Min number of replicas reached: 1")
        return False

    new_replicas = current_replicas - 1

    print(f"Current number of replicas: {current_replicas}")
    print(f"Number of replicas after scale down: {new_replicas}")

    response = k8s_apps_v1.patch_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name,
        body={"spec": {"replicas": new_replicas}}
    )

    print("Deployment updated. status='%s'" % str(response.status))
    return True


def get_replicas(namespace_name, deployment_name):
    deployment = k8s_apps_v1.read_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name
    )

    return deployment.spec.replicas if deployment is not None else None


def get_deployment(namespace_name=NAMESPACE, deployment_name=DEPLOYMENT_NAME):
    return k8s_apps_v1.read_namespaced_deployment(
        name=deployment_name,
        namespace=namespace_name
    )
