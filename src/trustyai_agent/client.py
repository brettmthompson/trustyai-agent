"""Kubernetes client for TrustyAI operations."""

import logging
from typing import Any

from kubernetes import client, config
from kubernetes.client.rest import ApiException

logger = logging.getLogger(__name__)


class KubernetesClient:
    """Client for interacting with Kubernetes API."""

    def __init__(self):
        """Initialize Kubernetes client and load configuration."""
        self._load_config()
        self.core_v1 = client.CoreV1Api()
        self.custom_objects = client.CustomObjectsApi()

    def _load_config(self):
        """Load Kubernetes configuration from default locations."""
        try:
            config.load_kube_config()
            logger.info("Loaded kubeconfig")
        except config.ConfigException:
            try:
                config.load_incluster_config()
                logger.info("Loaded in-cluster config")
            except config.ConfigException:
                raise Exception("Could not load Kubernetes configuration")

    def create_configmap(
        self, name: str, namespace: str, data: dict[str, str]
    ) -> client.V1ConfigMap:
        """
        Create a ConfigMap.

        Args:
            name: ConfigMap name
            namespace: Namespace
            data: ConfigMap data

        Returns:
            Created ConfigMap object

        Raises:
            ApiException: If ConfigMap already exists (status 409) or other errors
        """
        configmap = client.V1ConfigMap(
            metadata=client.V1ObjectMeta(name=name, namespace=namespace),
            data=data,
        )
        result = self.core_v1.create_namespaced_config_map(namespace=namespace, body=configmap)
        logger.info(f"Created ConfigMap '{name}' in namespace '{namespace}'")
        return result

    def update_configmap(
        self, name: str, namespace: str, data: dict[str, str]
    ) -> client.V1ConfigMap:
        """
        Update specific keys in a ConfigMap's data field (preserves other existing keys).

        Args:
            name: ConfigMap name
            namespace: Namespace
            data: ConfigMap data to merge (other existing keys are preserved)

        Returns:
            Updated ConfigMap object

        Raises:
            ApiException: If ConfigMap not found (status 404) or other errors
        """
        patch_body = {"data": data}
        result = self.core_v1.patch_namespaced_config_map(
            name=name, namespace=namespace, body=patch_body
        )
        logger.info(f"Updated ConfigMap '{name}' in namespace '{namespace}'")
        return result

    def create_or_update_configmap(
        self, name: str, namespace: str, data: dict[str, str]
    ) -> client.V1ConfigMap:
        """
        Create a ConfigMap, or update if it already exists (idempotent upsert).

        Args:
            name: ConfigMap name
            namespace: Namespace
            data: ConfigMap data

        Returns:
            Created or updated ConfigMap object
        """
        try:
            return self.create_configmap(name=name, namespace=namespace, data=data)
        except ApiException as e:
            if e.status == 409:
                return self.update_configmap(name=name, namespace=namespace, data=data)
            else:
                raise

    def get_configmap(self, name: str, namespace: str) -> client.V1ConfigMap | None:
        """
        Get a ConfigMap if it exists.

        Args:
            name: ConfigMap name
            namespace: Namespace

        Returns:
            ConfigMap object or None if not found
        """
        try:
            return self.core_v1.read_namespaced_config_map(
                name=name, namespace=namespace
            )
        except ApiException as e:
            if e.status == 404:
                return None
            raise

    def create_custom_resource(
        self,
        group: str,
        version: str,
        plural: str,
        namespace: str,
        name: str,
        body: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Create a custom resource.

        Args:
            group: API group
            version: API version
            plural: Resource plural name
            namespace: Namespace
            name: Resource name
            body: Resource body

        Returns:
            Created custom resource object

        Raises:
            ApiException: If resource already exists (status 409) or other errors
        """
        result = self.custom_objects.create_namespaced_custom_object(
            group=group,
            version=version,
            namespace=namespace,
            plural=plural,
            body=body,
        )
        logger.info(f"Created {plural} '{name}' in namespace '{namespace}'")
        return result

    def get_cluster_scoped_custom_resource(
        self,
        group: str,
        version: str,
        plural: str,
        name: str,
    ) -> dict[str, Any] | None:
        """
        Get a cluster-scoped custom resource.

        Args:
            group: API group
            version: API version
            plural: Resource plural name
            name: Resource name

        Returns:
            Resource object or None if not found
        """
        try:
            return self.custom_objects.get_cluster_custom_object(
                group=group,
                version=version,
                plural=plural,
                name=name,
            )
        except ApiException as e:
            if e.status == 404:
                return None
            raise

    def patch_cluster_scoped_custom_resource(
        self,
        group: str,
        version: str,
        plural: str,
        name: str,
        patch: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Patch a cluster-scoped custom resource.

        Args:
            group: API group
            version: API version
            plural: Resource plural name
            name: Resource name
            patch: Patch body

        Returns:
            Patched resource object
        """
        result = self.custom_objects.patch_cluster_custom_object(
            group=group,
            version=version,
            plural=plural,
            name=name,
            body=patch,
        )
        logger.info(f"Patched {plural} '{name}'")
        return result
