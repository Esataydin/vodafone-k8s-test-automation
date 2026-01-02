# Vodafone Test Automation - Kustomize Structure

This directory contains Kustomize manifests pattern for deploying the Vodafone test automation system.

## Structure

```
kustomize/
├── app-vt/                          # Complete application stack
│   └── env/                         # Environment-specific stacks
│       └── aws-eks/
│           └── test/                # AWS EKS test environment stack
│
├── applications/                    # Application-specific configs
│   ├── vodafone-test-controller/
│   │   ├── base/                    # Base configuration
│   │   ├── env/                     # Environment overlays
│   │   │   └── aws-eks/
│   │   │       └── test/            # AWS EKS test environment
│   │   └── release/
│   │       └── test/
│   │
│   └── vodafone-chrome-node/
│       ├── base/                    # Base configuration
│       ├── env/                     # Environment overlays
│       │   └── aws-eks/
│       │       └── test/            # AWS EKS test environment
│       └── release/
│           └── test/
│
├── default-manifests/               # Base templates
│   ├── deployment/                  # Default deployment template
│   └── service/                     # Default service template
│
└── kustomization.yaml               # Root kustomization (points to app-vt)

```

## How It Works

### 1. **Default Manifests** (`default-manifests/`)
- Generic templates for deployments and services
- Provides baseline configuration
- Reused across all applications

### 2. **Base Configuration** (`applications/*/base/`)
- Application-specific patches applied to default manifests
- Defines core application settings:
  - Image name
  - Container ports
  - Environment variables
  - Resource requests/limits
  - Health probes
  - Volumes

### 3. **Environment Overlays** (`applications/*/env/*/`)
- Environment-specific customizations
- Overrides base settings for specific deployments
- Examples: different replicas, resources, or images per environment

## Deployment

### Deploy All Components

```bash
# From kustomize directory
kubectl apply -k . 
```


### Preview Changes (Dry Run)

```bash
kubectl kustomize .
```

### Deploy Individual Components

```bash
# Deploy only test controller
kubectl apply -k applications/vodafone-test-controller/env/aws-eks-test

# Deploy only chrome nodes
kubectl apply -k applications/vodafone-chrome-node/env/aws-eks-test
```

### Scale Chrome Nodes

Edit `applications/vodafone-chrome-node/env/aws-eks-test/kustomization.yaml`:

```yaml
patches:
  - target:
      kind: Deployment
      name: chrome-node
    patch: |-
      apiVersion: apps/v1
      kind: Deployment
      metadata:
        name: chrome-node
      spec:
        replicas: 3  # Change this value
```

Then apply:
```bash
kubectl apply -k applications/vodafone-chrome-node/env/aws-eks-test
```

## Creating New Environments

To create a new environment (e.g., production):

```bash
# Create directory structure
mkdir -p applications/vodafone-test-controller/env/production
mkdir -p applications/vodafone-chrome-node/env/production

# Copy and modify kustomization files
cp applications/vodafone-test-controller/env/aws-eks-test/kustomization.yaml \
   applications/vodafone-test-controller/env/production/

# Update image tags, resources, replicas as needed
```

## Verify Deployment

```bash
# Check pods
kubectl get pods -n vodafone-tests

# Check services
kubectl get services -n vodafone-tests

# Check deployments
kubectl get deployments -n vodafone-tests

# View logs
kubectl logs -f deployment/test-controller -n vodafone-tests
kubectl logs -f deployment/chrome-node -n vodafone-tests
```

## Cleanup

```bash
# Delete everything
kubectl delete -k .

# Or delete namespace (removes all resources)
kubectl delete namespace vodafone-tests
```

## Notes

- All images use `aesat/` Docker Hub registry
- `imagePullPolicy: Always` ensures latest images
- LoadBalancer service type for external access to test-controller
- ClusterIP service type for internal chrome-node communication
- ConfigMap mounted as volume in test-controller for test definitions
