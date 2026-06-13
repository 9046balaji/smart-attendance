# SmartClass EAP Docker Deployment Guide

Complete Docker setup for the SmartClass Enrollment Augmentation Pipeline with monitoring and error handling.

## 📋 Table of Contents

1. [Quick Start](#quick-start)
2. [Architecture](#architecture)
3. [Prerequisites](#prerequisites)
4. [Building Images](#building-images)
5. [Starting Services](#starting-services)
6. [Monitoring](#monitoring)
7. [Running Enrollment](#running-enrollment)
8. [Troubleshooting](#troubleshooting)
9. [Production Deployment](#production-deployment)

---

## 🚀 Quick Start

### 1. Clone and Setup

```bash
# Clone repository
git clone <repo-url>
cd smartclass_enrollment_augmentation

# Copy environment configuration
cp .env.docker.example .env.docker

# Edit .env.docker with your configuration
nano .env.docker
```

### 2. Make Scripts Executable

```bash
chmod +x docker/scripts/start.sh
chmod +x docker/scripts/monitor.sh
chmod +x docker/scripts/init-db.sh
```

### 3. Start All Services

```bash
./docker/scripts/start.sh start
```

This will:
- ✅ Check prerequisites (Docker, Docker Compose)
- ✅ Build all 5 Docker images
- ✅ Start containers in correct order
- ✅ Wait for all services to be healthy
- ✅ Display service URLs

### 4. Verify Services

```bash
./docker/scripts/monitor.sh dashboard
```

You should see:
- ✓ hub-db (running, healthy)
- ✓ model-cache (running, healthy)
- ✓ edge-api (running, healthy)
- ✓ monitoring (running, healthy)

---

## 🏗️ Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                    Docker Compose Network                        │
├─────────────────────────────────────────────────────────────────┤
│                                                                   │
│  ┌────────────────┐  ┌────────────────┐  ┌────────────────┐    │
│  │  Hub Database  │  │ Model Cache    │  │ Edge API       │    │
│  │  (PostgreSQL   │  │ (7000)         │  │ (8000)         │    │
│  │  + pgvector)   │  │                │  │                │    │
│  │  (5432)        │  │ • ONNX Models  │  │ • FAISS Bundle │    │
│  │                │  │ • HF Models    │  │   Compilation  │    │
│  │ • Students     │  │                │  │ • Section API  │    │
│  │ • Embeddings   │  │                │  │                │    │
│  │ • Audit Log    │  │                │  │                │    │
│  └────────────────┘  └────────────────┘  └────────────────┘    │
│                                                                   │
│  ┌──────────────────────────┐  ┌────────────────────────────┐  │
│  │  Monitoring Dashboard    │  │  Enrollment Service (Batch)│  │
│  │  (8001)                  │  │  (On-demand)               │  │
│  │                          │  │                            │  │
│  │ • Metrics Visualization  │  │ • Tier-1 Augmentation      │  │
│  │ • Health Status          │  │ • Tier-2 Pose Synthesis    │  │
│  │ • Enrollment Trends      │  │ • Tier-3 Generative        │  │
│  │ • Per-Student Analytics  │  │ • Identity Validation      │  │
│  └──────────────────────────┘  └────────────────────────────┘  │
│                                                                   │
└─────────────────────────────────────────────────────────────────┘
```

---

## 📋 Prerequisites

- **Docker** (20.10+): `docker --version`
- **Docker Compose** (2.0+): `docker-compose --version`
- **10GB+ Disk Space** (for models and FAISS bundles)
- **4GB+ RAM** (minimum; 8GB+ recommended)
- **Git** (for VCS_REF in builds)

### Check Prerequisites

```bash
docker --version          # ✓ Docker 20.10+
docker-compose --version  # ✓ Docker Compose 2.0+
du -sh docker/            # Check disk usage
free -h                   # Check available RAM
```

---

## 🔨 Building Images

### Build All Images

```bash
./docker/scripts/start.sh start
```

### Build Individual Images

```bash
# Hub Database
docker build -f docker/Dockerfile.hub-db -t smartclass/eap-hub-db:latest .

# Model Cache
docker build -f docker/Dockerfile.model-cache -t smartclass/eap-model-cache:latest .

# Edge API
docker build -f docker/Dockerfile.edge-bundle-server -t smartclass/eap-edge-server:latest .

# Monitoring
docker build -f docker/Dockerfile.monitoring-dashboard -t smartclass/eap-monitoring:latest .

# Enrollment
docker build -f docker/Dockerfile.enrollment -t smartclass/eap-enrollment:latest .
```

### Build with Progress Output

```bash
docker build --progress=plain -f docker/Dockerfile.enrollment -t smartclass/eap-enrollment:latest .
```

### Check Built Images

```bash
docker images | grep smartclass/eap
```

Expected output:
```
smartclass/eap-hub-db              latest    xxx    200MB
smartclass/eap-model-cache         latest    xxx    1.2GB
smartclass/eap-edge-server         latest    xxx    400MB
smartclass/eap-monitoring          latest    xxx    300MB
smartclass/eap-enrollment          latest    xxx    700MB
```

---

## ▶️ Starting Services

### Start All Services

```bash
./docker/scripts/start.sh start
```

### Start Specific Service

```bash
docker-compose up -d hub-db
docker-compose up -d model-cache
docker-compose up -d edge-api
docker-compose up -d monitoring
```

### Start with Verbose Output

```bash
docker-compose up -d --verbose
```

### Check Service Status

```bash
docker-compose ps
```

Expected output:
```
NAME                 STATUS              PORTS
eap-hub-db          Up 30s (healthy)    5432/tcp
eap-model-cache     Up 25s (healthy)    7000/tcp
eap-edge-api        Up 20s (healthy)    8000/tcp
eap-monitoring      Up 15s (healthy)    8001/tcp
eap-enrollment      Up (exited)         
```

---

## 📊 Monitoring

### Real-time Monitoring

```bash
./docker/scripts/monitor.sh continuous-dashboard
```

Shows:
- Service status (running/healthy)
- Resource usage (CPU, memory)
- Recent errors in logs
- Refresh every 30 seconds

### One-time Dashboard

```bash
./docker/scripts/monitor.sh dashboard
```

### Check Health

```bash
docker-compose ps --filter "health=healthy"
```

### View Logs

```bash
# All services
./docker/scripts/monitor.sh logs

# Specific service
./docker/scripts/monitor.sh logs edge-api
./docker/scripts/monitor.sh logs hub-db
```

### Monitor Specific Container

```bash
docker logs -f eap-hub-db
docker logs -f eap-edge-api --tail 50
```

### Resource Usage

```bash
docker stats
```

---

## 🎓 Running Enrollment

### Prepare Input CSV

Create `students.csv`:
```csv
student_id,name,roll_number,branch,year,section,photo_path
CS2026001,Arun Kumar,R001,CSE,2026,A,photos/arun.jpg
CS2026002,Priya Singh,R002,CSE,2026,A,photos/priya.jpg
```

### Run Enrollment

```bash
# Copy CSV to input directory
mkdir -p input
cp students.csv input/

# Run enrollment
docker-compose run --rm enrollment \
    python enroll.py \
    --input /input/students.csv \
    --output /output/faiss_bundle/ \
    --save-variants /output/variants/
```

### Resume Interrupted Enrollment

```bash
docker-compose run --rm enrollment \
    python enroll.py \
    --input /input/students.csv \
    --output /output/faiss_bundle/ \
    --resume
```

### Run with Custom Configuration

```bash
docker-compose run --rm enrollment \
    python enroll.py \
    --config /config/eap_config.yaml \
    --input /input/students.csv \
    --output /output/faiss_bundle/ \
    --tier3 \
    --gpu
```

### Check Enrollment Status

```bash
# View container logs in real-time
docker logs -f eap-enrollment

# Check output
ls -la output/faiss_bundle/
```

### Access Generated Reports

```bash
# Open enrollment report
open output/faiss_bundle/enrollment_report.html

# View monitoring dashboard
open http://localhost:8001

# Check audit logs
tail -f output/faiss_bundle/audit_log.jsonl
```

---

## 🔧 Troubleshooting

### Service Won't Start

```bash
# Check logs
docker logs eap-hub-db

# Check image exists
docker images | grep smartclass

# Rebuild image
docker build -f docker/Dockerfile.hub-db -t smartclass/eap-hub-db:latest .
```

### Database Connection Failed

```bash
# Verify database is running
docker-compose ps hub-db

# Test connection
docker-compose exec hub-db pg_isready -U eap_admin

# Check database password
grep POSTGRES_PASSWORD .env.docker
```

### Port Already in Use

```bash
# Find process using port
lsof -i :5432   # Database
lsof -i :7000   # Model cache
lsof -i :8000   # Edge API
lsof -i :8001   # Monitoring

# Change ports in .env.docker
DB_PORT=5433
MODEL_CACHE_PORT=7001
EDGE_API_PORT=8002
MONITORING_PORT=8003

# Restart services
docker-compose restart
```

### Out of Disk Space

```bash
# Check disk usage
df -h

# Clean up Docker
docker system prune -a

# Remove unused volumes
docker volume prune

# Check image sizes
docker images --format "table {{.Repository}}\t{{.Size}}"
```

### Memory Issues

```bash
# Monitor memory usage
docker stats

# Increase Docker memory limit
# Docker Desktop → Preferences → Resources → Memory

# Or in docker-compose (add to service):
# mem_limit: 4g
```

### Models Not Found

```bash
# Check if models exist
ls -la docker/models/

# Pre-download models
docker-compose run --rm model-cache python download_models.py

# Or mount from host
docker-compose run --rm enrollment python download_models.py
```

---

## 📈 Production Deployment

### Configuration Checklist

- [ ] Change `POSTGRES_PASSWORD` in `.env.docker`
- [ ] Set `ENV=production` in `.env.docker`
- [ ] Configure logging (set `LOG_LEVEL=WARNING`)
- [ ] Set up volume backups
- [ ] Enable monitoring alerts
- [ ] Configure resource limits

### Environment Setup

```bash
# Production .env.docker
ENV=production
LOG_LEVEL=WARNING
POSTGRES_PASSWORD=$(openssl rand -base64 32)
COMPOSE_PROJECT_NAME=smartclass-eap-prod
```

### Enable HTTPS (with nginx reverse proxy)

```yaml
# docker-compose.override.yml
services:
  nginx:
    image: nginx:alpine
    ports:
      - "443:443"
    volumes:
      - ./certs:/etc/nginx/certs
      - ./nginx.conf:/etc/nginx/nginx.conf
    depends_on:
      - edge-api
      - monitoring
```

### Backup Database

```bash
# Regular backups
docker-compose exec hub-db pg_dump -U eap_admin eap_hub > backup_$(date +%Y%m%d).sql

# Restore from backup
docker-compose exec -T hub-db psql -U eap_admin eap_hub < backup_20260611.sql
```

### Monitor Logs

```bash
# Ship logs to ELK/Splunk
# Set logging driver in docker-compose:
logging:
  driver: splunk
  options:
    splunk-token: ${SPLUNK_TOKEN}
    splunk-url: https://splunk.company.com
```

### Health Checks

```bash
# Automated health checks
./docker/scripts/monitor.sh check-issues

# Send alerts if issues found
# Integrate with PagerDuty, Opsgenie, etc.
```

---

## 🔐 Security Best Practices

1. **Secrets Management**
   - Use Docker secrets or external vault
   - Never commit `.env` with passwords

2. **Network Security**
   - Use named network (not host)
   - Restrict ports (firewall)
   - Use HTTPS for API endpoints

3. **Image Security**
   - Scan images: `trivy image smartclass/eap-enrollment:latest`
   - Use multi-stage builds (already done)
   - Update base images regularly

4. **Database Security**
   - Use strong passwords
   - Enable SSL connections
   - Regular backups with encryption

---

## 📝 Commands Reference

```bash
# Management
./docker/scripts/start.sh start         # Start all services
./docker/scripts/start.sh stop          # Stop services
./docker/scripts/start.sh status        # Show status
./docker/scripts/start.sh restart       # Restart services
./docker/scripts/start.sh logs [svc]    # View logs
./docker/scripts/start.sh clean         # Cleanup (interactive)

# Monitoring
./docker/scripts/monitor.sh monitor                 # Continuous monitoring
./docker/scripts/monitor.sh dashboard               # Show dashboard once
./docker/scripts/monitor.sh continuous-dashboard   # Dashboard loop
./docker/scripts/monitor.sh check-issues           # Check for issues

# Manual Docker commands
docker-compose up -d                    # Start services
docker-compose down                     # Stop and remove
docker-compose ps                       # List services
docker-compose logs -f                  # View logs
docker-compose exec hub-db psql ...    # Execute command in container
```

---

## 📞 Support

For issues or questions:

1. Check troubleshooting section
2. Review logs: `docker-compose logs`
3. Check Docker daemon: `docker info`
4. Verify disk space: `df -h`
5. Consult main README: `../README.md`

---

**Ready to deploy? Run: `./docker/scripts/start.sh start`**
