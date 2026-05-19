---
title: SmartClass Ops Agent
emoji: 🛠️
colorFrom: blue
colorTo: gray
sdk: gradio
sdk_version: 5.33.0
app_file: app.py
pinned: false
license: mit
short_description: Deployment & Operations Agent for SmartClass
tags:
- smolagents
- devops
- docker
- monitoring
- agent
- ml-intern
---

# 🛠️ SmartClass Deployment & Operations Agent

A conversational AI agent that helps you manage the SmartClass educational attendance system infrastructure.

## What This Agent Can Do

| Tool | Capability |
|------|-----------|
| 🐳 `docker_compose` | Start/stop/restart services, view logs, check status |
| 🗄️ `database_migration` | Run Alembic migrations, check status, rollback |
| 📊 `prometheus_query` | Query metrics, check alerts, view targets |
| 🏥 `health_check` | Check service health (API, Redis, PostgreSQL, etc.) |
| ⚙️ `environment_config` | Validate .env files, generate templates, check secrets |
| 📦 `edge_deployment` | Create bundles, deploy to edge nodes, register nodes |
| 🔄 `cicd_pipeline` | Check CI/CD status, view config, list images |
| 🔧 `troubleshoot` | Diagnose issues with guided resolution steps |

## Example Interactions

**"Check system health"**
→ Runs health checks on all 7 services, reports status

**"The API keeps crashing"**
→ Checks logs, verifies DB connection, suggests fixes

**"Deploy new model to section AIML-3-A"**
→ Creates bundle, provides deployment instructions

**"What alerts are firing?"**
→ Queries Prometheus for active alerts

**"Generate production .env template"**
→ Creates secure configuration template

## Architecture

Built with [smolagents](https://huggingface.co/docs/smolagents) using `ToolCallingAgent` for reliable, validated tool dispatch. Uses Qwen 2.5 72B via HF Inference API.

## Configuration

Set these environment variables to connect to your SmartClass infrastructure:

```bash
SMARTCLASS_PROJECT_DIR=/opt/smartclass    # Docker compose project root
PROMETHEUS_URL=http://localhost:9090       # Prometheus endpoint
ALEMBIC_DIR=/opt/smartclass/services/api  # Alembic config location
DEPLOY_DIR=/opt/smartclass/data/deploy    # Bundle storage
MODEL_ID=Qwen/Qwen2.5-72B-Instruct       # LLM model (optional)
```

## Local Development

```bash
pip install -r requirements.txt
python app.py
```

Then open http://localhost:7860
