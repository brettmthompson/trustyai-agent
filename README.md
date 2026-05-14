# TrustyAI Agent

MCP server for automating TrustyAI configuration in Red Hat OpenShift AI (RHOAI). This tool provides an AI-orchestratable interface for setting up TrustyAI monitoring for model deployments.

Built with [FastMCP](https://github.com/jlowin/fastmcp) for a streamlined developer experience.

## Overview

This MCP server exposes three tools for configuring TrustyAI in OpenShift:

1. **create_user_workload_monitoring** - Creates the `user-workload-monitoring-config` ConfigMap
2. **enable_user_workload_monitoring** - Enables monitoring for user-defined projects
3. **create_trustyai_service** - Creates a TrustyAIService custom resource for model monitoring

### Configuration Scope

The tools support configuring the most common parameters while keeping some values fixed for stability:

**TrustyAI Service - Fixed:**
- Storage format: PVC (standard for OpenShift)
- Data format: CSV (currently the only supported format)

**TrustyAI Service - Configurable:**
- Storage size, folder path
- Data filename
- Metrics schedule and batch size

## Prerequisites

- Python 3.10+
- Access to an OpenShift cluster with RHOAI installed
- TrustyAI operator enabled (set to "Managed" in DataScienceCluster)
- Valid kubeconfig with appropriate permissions

## Installation

```bash
# Install uv if you don't have it
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install dependencies
uv sync

# For development (includes pytest, black, ruff)
uv sync --extra dev
```

## Configuration

### MCP Client Setup

Configure the MCP server in your MCP client. The server communicates via stdio using the MCP protocol.

```json
{
  "mcpServers": {
    "trustyai-agent": {
      "command": "uv",
      "args": ["run", "python", "-m", "trustyai_agent.server"],
      "cwd": "/path/to/trustyai-agent"
    }
  }
}
```

**Note:** Replace `/path/to/trustyai-agent` with the actual path to your project root.

### 2. Verify Kubernetes Access

Ensure your kubeconfig is set up:

```bash
# Test access
oc whoami
oc get nodes

# Verify TrustyAI operator is installed
oc get csv -n opendatahub | grep trustyai
```

## Usage

Once configured in your MCP client, the following tools will be available. Example prompts:

### Setup Monitoring

```
Please configure TrustyAI monitoring for my OpenShift cluster:
1. Enable user workload monitoring with 30 day retention
2. Enable cluster monitoring for user projects
```

### Create TrustyAI Service

```
Create a TrustyAI service in the 'my-models' namespace with 5Gi storage
```

### Complete Setup

```
I deployed a model in namespace 'fraud-detection'. 
Set up complete TrustyAI monitoring with default settings.
```

## Tools Reference

### create_user_workload_monitoring

Creates ConfigMap for Prometheus user workload monitoring.

**Parameters:**
- `retention` (optional): Retention period, default "15d"
- `log_level` (optional): Log level (info/debug/warn/error), default "info"
- `storage_size` (optional): PVC storage size (e.g., "10Gi"). If omitted, no volumeClaimTemplate is created.

**Example:**
```json
{
  "retention": "30d",
  "log_level": "debug",
  "storage_size": "10Gi"
}
```

### enable_user_workload_monitoring

Enables monitoring for user-defined projects.

**Parameters:** None

### create_trustyai_service

Creates a TrustyAIService CR in the specified namespace.

**Parameters:**
- `namespace` (required): Target namespace
- `name` (optional): Service name, default "trustyai-service"
- `storage_size` (optional): PVC size, default "1Gi"
- `storage_folder` (optional): Storage folder path, default "/inputs"
- `data_filename` (optional): Inference data filename, default "data.csv"
- `metrics_schedule` (optional): Metrics collection interval, default "5s"
- `metrics_batch_size` (optional): Batch size for metrics, default 5000

**Fixed (not configurable):**
- `storage.format`: Always "PVC"
- `data.format`: Always "CSV"

**Example (minimal):**
```json
{
  "namespace": "my-models"
}
```

**Example (full configuration):**
```json
{
  "namespace": "my-models",
  "name": "trustyai-service",
  "storage_size": "5Gi",
  "storage_folder": "/inputs",
  "data_filename": "inference.csv",
  "metrics_schedule": "10s",
  "metrics_batch_size": 10000
}
```

## Architecture

```
┌─────────────────────┐
│    MCP Client       │
│  (AI/LLM Agent)     │
└──────────┬──────────┘
           │
           │ MCP Protocol (stdio)
           │
┌──────────▼──────────┐
│  TrustyAI Agent     │
│ FastMCP Server      │
└──────────┬──────────┘
           │
           │ Kubernetes API
           │
┌──────────▼──────────┐
│  OpenShift Cluster  │
│    - Monitoring     │
│    - TrustyAI CRs   │
└─────────────────────┘
```

The server uses FastMCP for simplified tool registration and execution, with type-safe parameter handling via Python's `Annotated` types.

## Project Structure

```
src/trustyai_agent/
├── __init__.py    # FastMCP instance creation
├── server.py      # Entry point (logging config, tool import, mcp.run())
├── client.py      # Kubernetes client abstraction
└── tools.py       # Tool implementations (@mcp.tool decorators)
```

The modular structure separates concerns:
- **`__init__.py`** - Creates the shared FastMCP instance
- **`server.py`** - Entry point that configures logging and imports tools to register them
- **`client.py`** - Kubernetes API client with methods for ConfigMap and CustomResource operations
- **`tools.py`** - Contains all three MCP tools with their business logic


## Troubleshooting

### Permission Errors

Ensure your kubeconfig user has permissions to:
- Create ConfigMaps in `openshift-monitoring` and `openshift-user-workload-monitoring`
- Create TrustyAIService CRs in target namespaces

### TrustyAI Operator Not Found

Verify TrustyAI is enabled:
```bash
oc get datasciencecluster -o yaml | grep -A 5 trustyai
```

Should show `managementState: Managed`
