"""TrustyAI configuration tools."""

import json
from typing import Annotated

import yaml
from kubernetes.client.rest import ApiException

from . import mcp
from .client import KubernetesClient


@mcp.tool()
async def create_user_workload_monitoring(
    retention: Annotated[str, "Prometheus retention period (e.g., '15d' for 15 days)"] = "15d",
    log_level: Annotated[str, "Prometheus log level (info, debug, warn, error)"] = "info",
    storage_size: Annotated[str | None, "Storage size for Prometheus PVC (e.g., '10Gi'). If not provided, no volumeClaimTemplate will be created"] = None,
) -> str:
    """
    Create user-workload-monitoring-config ConfigMap to configure Prometheus monitoring for user workloads.

    This configures the Prometheus instance that collects metrics from user-defined projects in OpenShift.
    Idempotent - safe to call multiple times (skips if ConfigMap already exists to preserve existing configuration).

    Typically called as the first step when setting up TrustyAI monitoring, before enable_user_workload_monitoring.

    Returns a message indicating whether the ConfigMap was created or already existed, along with the configuration.
    """
    k8s_client = KubernetesClient()
    namespace = "openshift-user-workload-monitoring"
    configmap_name = "user-workload-monitoring-config"

    config_lines = [
        "prometheus:",
        f"  logLevel: {log_level}",
        f"  retention: {retention}",
    ]

    if storage_size:
        config_lines.extend([
            "  volumeClaimTemplate:",
            "    spec:",
            "      resources:",
            "        requests:",
            f"          storage: {storage_size}",
        ])

    config_data = "\n".join(config_lines) + "\n"

    try:
        k8s_client.create_configmap(
            name=configmap_name,
            namespace=namespace,
            data={"config.yaml": config_data},
        )
        return f"Created ConfigMap '{configmap_name}' in namespace '{namespace}'\n\nConfiguration:\n{config_data}"
    except ApiException as e:
        if e.status == 409:
            return f"ConfigMap '{configmap_name}' already exists in namespace '{namespace}'. Skipping to preserve existing configuration."
        raise


@mcp.tool()
async def enable_user_workload_monitoring() -> str:
    """
    Enable monitoring for user-defined projects in OpenShift cluster monitoring.

    Updates the cluster-monitoring-config ConfigMap to set enableUserWorkload: true.
    This allows Prometheus to scrape metrics from user namespaces.

    Idempotent - safe to call multiple times. Preserves other existing monitoring configuration settings.

    Typically called after create_user_workload_monitoring and before creating TrustyAI services.

    Returns a message indicating the current state or the action taken.
    """
    k8s_client = KubernetesClient()
    namespace = "openshift-monitoring"
    configmap_name = "cluster-monitoring-config"

    # Get existing to check if already enabled and preserve other YAML settings
    existing_cm = k8s_client.get_configmap(name=configmap_name, namespace=namespace)

    if existing_cm and existing_cm.data.get("config.yaml"):
        config = yaml.safe_load(existing_cm.data["config.yaml"]) or {}
        if config.get("enableUserWorkload") is True:
            return "User workload monitoring is already enabled"
        config["enableUserWorkload"] = True
        config_data = yaml.dump(config)
    else:
        config_data = "enableUserWorkload: true\n"

    k8s_client.create_or_update_configmap(
        name=configmap_name,
        namespace=namespace,
        data={"config.yaml": config_data},
    )

    return f"Enabled user workload monitoring in '{configmap_name}'\n\nConfiguration:\n{config_data}"


@mcp.tool()
async def create_trustyai_service(
    namespace: Annotated[str, "Namespace where the model is deployed"],
    name: Annotated[str, "Name for the TrustyAI service"] = "trustyai-service",
    storage_size: Annotated[str, "Storage size for TrustyAI data (e.g., '1Gi')"] = "1Gi",
    storage_folder: Annotated[str, "Storage folder path for TrustyAI data"] = "/inputs",
    data_filename: Annotated[str, "Filename for storing inference data"] = "data.csv",
    metrics_schedule: Annotated[str, "Metrics collection schedule (e.g., '5s', '1m')"] = "5s",
    metrics_batch_size: Annotated[int, "Batch size for metrics processing"] = 5000,
) -> str:
    """
    Create a TrustyAIService custom resource for model monitoring and explainability.

    This creates the TrustyAI service instance that monitors model predictions, stores inference data,
    and calculates fairness/bias metrics. Requires the TrustyAI operator to be installed and enabled
    in the OpenShift cluster.

    Idempotent - safe to call multiple times (skips if service already exists in the namespace to preserve
    existing configuration).

    Typically called after monitoring is configured via create_user_workload_monitoring and
    enable_user_workload_monitoring.

    Returns a message indicating whether the service was created or already existed, along with the
    resource specification.
    """
    k8s_client = KubernetesClient()

    trustyai_cr = {
        "apiVersion": "trustyai.opendatahub.io/v1alpha1",
        "kind": "TrustyAIService",
        "metadata": {"name": name, "namespace": namespace},
        "spec": {
            "storage": {
                "format": "PVC",
                "folder": storage_folder,
                "size": storage_size,
            },
            "data": {
                "filename": data_filename,
                "format": "CSV",
            },
            "metrics": {
                "schedule": metrics_schedule,
                "batchSize": metrics_batch_size,
            },
        },
    }

    try:
        k8s_client.create_custom_resource(
            group="trustyai.opendatahub.io",
            version="v1alpha1",
            plural="trustyaiservices",
            namespace=namespace,
            name=name,
            body=trustyai_cr,
        )
        return f"Created TrustyAIService '{name}' in namespace '{namespace}'\n\nResource:\n{json.dumps(trustyai_cr, indent=2)}"
    except ApiException as e:
        if e.status == 409:
            return f"TrustyAIService '{name}' already exists in namespace '{namespace}'. Skipping to preserve existing configuration."
        raise
