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
    update_if_exists: Annotated[bool, "If True, update existing ConfigMap with these settings. If False (default), preserve existing configuration."] = False,
) -> str:
    """
    Create user-workload-monitoring-config ConfigMap to configure Prometheus monitoring for user workloads.

    This configures the Prometheus instance that collects metrics from user-defined projects in OpenShift.

    Idempotent - safe to call multiple times when update_if_exists=False

    Parameter Selection Guide:

    retention - Choose based on workload type and compliance needs:
        • Development/testing: 7-15 days (minimal historical data needed)
        • Production moderate volume: 30 days (balance storage cost vs history)
        • High-throughput production: 60-90 days (more data for trend analysis)
        • Compliance requirements: 90+ days (regulatory retention policies)

    log_level - Use 'debug' only for troubleshooting (increases storage/performance overhead)

    storage_size - Choose based on expected metrics volume (omit for ephemeral storage):
        • Small/dev workloads: 5-10Gi or None (ephemeral)
        • Medium production: 20-50Gi (typical production workload)
        • High-throughput production: 100Gi+ (high cardinality/volume metrics)

    update_if_exists - Set to True to merge new settings into existing ConfigMap. Default False preserves existing configuration.

    Returns a message indicating whether the ConfigMap was created, updated, or skipped, along with the configuration.
    """
    k8s_client = KubernetesClient()
    namespace = "openshift-user-workload-monitoring"
    configmap_name = "user-workload-monitoring-config"

    # Build desired prometheus configuration
    prometheus_config = {
        "logLevel": log_level,
        "retention": retention,
    }

    if storage_size:
        prometheus_config["volumeClaimTemplate"] = {
            "spec": {
                "resources": {
                    "requests": {
                        "storage": storage_size
                    }
                }
            }
        }

    # Check if ConfigMap exists
    existing_cm = k8s_client.get_configmap(name=configmap_name, namespace=namespace)

    if existing_cm:
        # ConfigMap exists
        if not update_if_exists:
            # Default: preserve existing
            return f"ConfigMap '{configmap_name}' already exists in namespace '{namespace}'. Skipping to preserve existing configuration. Call with update_if_exists=True to update settings."

        # Merge with existing config (if it has valid YAML, otherwise start fresh)
        existing_yaml = existing_cm.data.get("config.yaml", "")
        if existing_yaml:
            config = yaml.safe_load(existing_yaml) or {}
        else:
            config = {}

        config["prometheus"] = prometheus_config
        config_data = yaml.dump(config)

        k8s_client.update_configmap(
            name=configmap_name,
            namespace=namespace,
            data={"config.yaml": config_data}
        )
        return f"Updated ConfigMap '{configmap_name}' in namespace '{namespace}' (merged with existing configuration)\n\nNew configuration:\n{config_data}"

    # ConfigMap doesn't exist - create from scratch
    config = {"prometheus": prometheus_config}
    config_data = yaml.dump(config)

    k8s_client.create_configmap(
        name=configmap_name,
        namespace=namespace,
        data={"config.yaml": config_data},
    )
    return f"Created ConfigMap '{configmap_name}' in namespace '{namespace}'\n\nConfiguration:\n{config_data}"


@mcp.tool()
async def enable_user_workload_monitoring() -> str:
    """
    Enable monitoring for user-defined projects in OpenShift cluster monitoring.

    Updates the cluster-monitoring-config ConfigMap to set enableUserWorkload: true.
    This allows Prometheus to scrape metrics from user namespaces.

    Idempotent - safe to call multiple times. Preserves other existing monitoring configuration settings.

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
async def enable_trustyai_operator(
    dsc_name: Annotated[str, "Name of the DataScienceCluster"] = "default-dsc",
) -> str:
    """
    Enable the TrustyAI operator in the OpenShift AI DataScienceCluster.

    Sets the TrustyAI component managementState to "Managed" in the DataScienceCluster.
    This is required before creating any TrustyAI services - the operator must be running
    to reconcile TrustyAIService custom resources into actual pods.

    Idempotent - safe to call multiple times. If TrustyAI is already enabled, returns current state.

    Prerequisites: OpenShift AI (RHOAI) must be installed with a DataScienceCluster created.

    Returns a message indicating whether TrustyAI was enabled or already enabled.
    """
    k8s_client = KubernetesClient()

    # Get the DataScienceCluster
    dsc = k8s_client.get_cluster_scoped_custom_resource(
        group="datasciencecluster.opendatahub.io",
        version="v2",
        plural="datascienceclusters",
        name=dsc_name,
    )

    if not dsc:
        raise Exception(f"DataScienceCluster '{dsc_name}' not found.")

    # Check current state
    current_state = dsc.get("spec", {}).get("components", {}).get("trustyai", {}).get("managementState")

    if current_state == "Managed":
        return "TrustyAI operator is already enabled (managementState: Managed)"

    # Patch to set managementState to Managed
    patch = {
        "spec": {
            "components": {
                "trustyai": {
                    "managementState": "Managed"
                }
            }
        }
    }

    k8s_client.patch_cluster_scoped_custom_resource(
        group="datasciencecluster.opendatahub.io",
        version="v2",
        plural="datascienceclusters",
        name=dsc_name,
        patch=patch,
    )

    return f"Enabled TrustyAI operator (changed managementState from '{current_state}' to 'Managed')\n\nThe TrustyAI operator pods should start in the opendatahub namespace shortly."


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
    and calculates fairness/bias metrics.

    Idempotent - safe to call multiple times (skips if service already exists in the namespace to preserve
    existing configuration).

    Prerequisites (must be called in order):
    1. enable_trustyai_operator - Enable TrustyAI operator in the DataScienceCluster
    2. create_user_workload_monitoring - Configure Prometheus monitoring settings
    3. enable_user_workload_monitoring - Enable cluster monitoring for user projects
    4. Then call this tool to create the TrustyAI service

    Parameter Selection Guide:

    storage_size - Choose based on expected model inference volume:
        • Development/testing: 1-2Gi (small sample datasets)
        • Low-volume production: 5Gi (< 1000 requests/hour)
        • Medium-volume production: 10-20Gi (1000-10000 requests/hour)
        • High-volume production: 50Gi+ (> 10000 requests/hour)

    metrics_schedule - Choose based on monitoring requirements vs overhead:
        • Real-time monitoring needs: 5s (default, high responsiveness)
        • Standard monitoring: 10-30s (balance freshness vs overhead)
        • High-volume models (reduce overhead): 30-60s (lower CPU/memory impact)

    metrics_batch_size - Choose based on inference volume:
        • Low volume: 5000 (default, sufficient for most cases)
        • Medium volume: 10000 (faster processing for moderate loads)
        • High volume: 20000+ (optimize for high-throughput scenarios)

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
