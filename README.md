# Vodafone Careers Test Automation - Kubernetes

Selenium test automation for Vodafone Careers website, deployed on Kubernetes with distributed test execution.

## Overview

Distributed test system with two pod types:
- **Test Controller**: Manages test distribution and results (Flask API on port 5000)
- **Chrome Nodes**: Execute Selenium tests in headless Chrome (scalable 1-5 nodes, Flask API on port 5001)
- **Communication**: HTTP REST API via Kubernetes Services
- **Deployment**: Kustomize with layered manifests pattern (default-manifests → base → release → env)

## How It Works

### Test Collection and Distribution

1. **Test Controller Pod** reads test definitions from ConfigMap (`test-definitions.json`)
2. When `/run_tests` endpoint is called, controller distributes tests to Chrome nodes using **round-robin** load balancing
3. Controller sends HTTP POST to `http://chrome-node-service:5001/execute_test` with test case JSON
4. Controller tracks test execution status and collects results
5. Results available via `/results` endpoint

### Inter-Pod Communication

**Service DNS**: Chrome Node Service creates DNS entry `chrome-node-service.vodafone-tests.svc.cluster.local`

**Flow**:
```
Test Controller → HTTP POST → chrome-node-service:5001/execute_test
                            ↓ (K8s Service load balances)
                     Chrome Node Pods (1-5 replicas)
                            ↓ (Execute Selenium test)
                     HTTP Response with results
                            ↓
Test Controller ← Aggregate results ← Chrome Node Pods
```

**Communication Method**: REST API with JSON payloads over HTTP within cluster network

## Test Cases

1. Homepage loads at https://careers.vodafone.com/
2. "Our Teams" menu shows key sections  
3. Filter jobs: Istanbul + Fixed CRM Engineering
4. Verify filtered job criteria
5. Click "DevOps Service Engineer Fixed CRM" → details page
6. Click "Apply" → application form page

## Project Structure

```
task/
├── deploy.py                 # Python deployment script (supports Kustomize)
├── requirements.txt          # Python dependencies for application
├── test-controller/          # Controller: Dockerfile, controller.py, test_definitions.json
├── chrome-node/              # Chrome Node: Dockerfile, test_executor.py
└── kustomize/                # Kustomize deployment (see [details](kustomize/README.md))
```

## Prerequisites

**Local**: Docker Desktop, kubectl, Kind (optional)  
**AWS**: AWS account, AWS CLI, kubectl, eksctl  
**Registry**: Docker Hub / AWS ECR

## Quick Start

### Local Testing with Kind
```bash
kind create cluster --name vodafone-test
kubectl apply -k kustomize
kubectl scale deployment chrome-node --replicas=2 -n vodafone-tests

# Wait for ready
kubectl wait --for=condition=ready pod -l app.kubernetes.io/name=test-controller -n vodafone-tests --timeout=180s

# Optional: Use deploy.py for automated test execution
pip install -r requirements.txt
python deploy.py --kustomize --node-count 2
```

## Docker Images

**Current images**: `aesat/vodafone-test-controller:latest`, `aesat/vodafone-chrome-node:latest`

### Build & Push
```powershell
# Manual
docker build -t your-user/vodafone-test-controller:latest ./test-controller
docker build -t your-user/vodafone-chrome-node:latest ./chrome-node
docker login
docker push your-user/vodafone-test-controller:latest
docker push your-user/vodafone-chrome-node:latest
```

### Update Image References
Edit `kustomize/applications/*/release/test/kustomization.yaml` with your registry/tag.

## Kubernetes Deployment

### Kustomize (Recommended)
```powershell
# Deploy to any cluster
kubectl apply -k kustomize

# Scale nodes
kubectl scale deployment chrome-node --replicas=3 -n vodafone-tests

# Check status
kubectl get pods -n vodafone-tests
```

### Manual Deployment Steps
```bash
# Deploy with Kustomize
kubectl apply -k kustomize

# Scale chrome nodes
kubectl scale deployment chrome-node --replicas=3 -n vodafone-tests

# Check status
kubectl get pods -n vodafone-tests
kubectl get services -n vodafone-tests

# View logs
kubectl logs -f deployment/test-controller -n vodafone-tests
kubectl logs -f deployment/chrome-node -n vodafone-tests

# Port forward to access controller
kubectl port-forward deployment/test-controller 5000:5000 -n vodafone-tests

# Trigger tests via API
curl -X POST http://localhost:5000/run_tests

# Get results
curl http://localhost:5000/results
```

### Python Script (Optional - Automated)
```bash
pip install -r requirements.txt
python deploy.py --kustomize --node-count 2
```

## AWS EKS Deployment

See [AWS_EKS_GUIDE.md](AWS_EKS_GUIDE.md) for complete AWS deployment steps.

**Quick steps**:
1. Launch t3.micro EC2 instance
2. Install kubectl, eksctl, AWS CLI
3. Create EKS cluster with `eksctl create cluster`
4. Deploy: `kubectl apply -k kustomize`
5. Scale nodes: `kubectl scale deployment chrome-node --replicas=2 -n vodafone-tests`


## 💻 Usage

### Python Deployment Script

The `deploy.py` script provides complete automation:

```powershell
# Full deployment + test execution with 1 node
python deploy.py --node-count 1

# Deploy with 5 Chrome nodes (maximum)
python deploy.py --node-count 5

# Deploy only, don't run tests
python deploy.py --node-count 2 --deploy-only

# Check status of existing deployment
python deploy.py --status

# Use custom namespace
python deploy.py --node-count 3 --namespace my-tests

# Cleanup all resources
python deploy.py --cleanup
```

### API Endpoints

**Test Controller (Port 5000):**
- `GET /health` - Health check
- `GET /tests` - List all test cases
- `POST /run_tests` - Trigger test execution
  ```json
  {"node_count": 2}
  ```
- `GET /results` - Get test results
- `POST /reload_tests` - Reload test definitions

**Chrome Node (Port 5001):**
- `GET /health` - Health check
- `POST /execute_test` - Execute a single test
  ```json
  {
    "id": "test_01",
    "name": "test_vodafone_careers_homepage_loads",
    "description": "..."
  }
  ```

## 📝 Notes

- Chrome nodes require minimum 1GB RAM each
- Test Controller requires 256MB RAM
- Default timeout for tests: 5 minutes per test
- Maximum Chrome nodes: 5 (configurable)
- Tests run sequentially on each node
- Results are aggregated by the controller