# AWS EKS Deployment Guide

Deploy Vodafone test automation on AWS EKS.

## Prerequisites

AWS account, SSH client, basic K8s/AWS knowledge

## Step 1: EC2 Instance (t2.micro)

**Launch**: Amazon Linux 2023 AMI, t2.micro, allow SSH/HTTP/HTTPS, 8GB storage  
**Connect**:
```powershell
# Windows
icacls vodafone-key.pem /inheritance:r /grant:r "%USERNAME%:R"
ssh -i vodafone-key.pem ec2-user@<ec2-ip>
```

## Step 2: Install Tools

```bash
sudo yum update -y
sudo yum install -y git docker python3 python3-pip
sudo systemctl start docker && sudo systemctl enable docker
sudo usermod -aG docker ec2-user

# kubectl
curl -LO "https://dl.k8s.io/release/$(curl -Ls https://dl.k8s.io/release/stable.txt)/bin/linux/amd64/kubectl"
chmod +x kubectl && sudo mv kubectl /usr/local/bin/

# eksctl
curl -sL "https://github.com/weaveworks/eksctl/releases/latest/download/eksctl_$(uname -s)_amd64.tar.gz" | tar xz -C /tmp
sudo mv /tmp/eksctl /usr/local/bin

# AWS CLI
curl "https://awscli.amazonaws.com/awscli-exe-linux-x86_64.zip" -o awscliv2.zip
unzip awscliv2.zip && sudo ./aws/install
```

**IAM Role**: Attach to EC2 with: EKS policies, EC2FullAccess, ECR, IAMFullAccess, CloudFormation. Then skip `aws configure`.

## Step 3: Docker Images

**Already built**: `aesat/vodafone-test-controller:latest`, `aesat/vodafone-chrome-node:latest`

**To use custom images**, update `kustomize/applications/*/release/test/kustomization.yaml` with your registry/tag.

## Step 4: Create EKS Cluster

```bash
eksctl create cluster \
  --name vodafone-test-cluster \
  --region us-west-2 \
  --node-type t3.medium \
  --nodes 2 \
  --nodes-min 1 \
  --nodes-max 3 \
  --managed
# Takes 15-20 min. t3.medium required for Chrome (~$0.04/hr)

kubectl get nodes  # Verify
```

## Step 5: Deploy with Kustomize

```bash
# Clone repo
git clone https://github.com/your-username/vodafone-tests.git
cd vodafone-tests

# Deploy
kubectl apply -k kustomize

# Scale nodes
kubectl scale deployment chrome-node --replicas=2 -n vodafone-tests

# Check
kubectl get pods -n vodafone-tests -o wide

# Run tests (optional - Python script)
pip3 install -r requirements.txt
python3 deploy.py --kustomize --node-count 2
```




## 📊 Part 6: Monitor and Debug

### View Real-time Logs

```bash
# Test Controller logs (follow)
kubectl logs -f deployment/test-controller -n vodafone-tests

# Chrome Node logs (all pods)
kubectl logs -f deployment/chrome-node -n vodafone-tests --all-containers=true

# Specific pod logs
kubectl logs <pod-name> -n vodafone-tests
```

### Describe Resources

## Cleanup

```bash
# Delete app
kubectl delete namespace vodafone-tests

# Delete EKS cluster (⚠️ Important - avoid charges!)
eksctl delete cluster --name vodafone-test-cluster --region us-west-2

# Terminate EC2
# AWS Console → EC2 → Terminate
```

## Costs

**Free**: t2.micro EC2 (750hr/mo)  
**Paid**: EKS $0.10/hr + t3.medium nodes $0.04/hr each ≈ $3.50/day  
**⚠️ Clean up after testing!**

## Troubleshooting

```bash
# Pods not ready
kubectl describe pod <pod-name> -n vodafone-tests
kubectl logs <pod-name> -n vodafone-tests

# Test inter-pod communication
kubectl exec -it deployment/test-controller -n vodafone-tests -- \
  curl http://chrome-node-service:5001/health

### Issue: eksctl hangs during cluster creation
**Solution:**
```bash
# Check CloudFormation stacks
aws cloudformation list-stacks --region us-west-2

# Check for errors
eksctl utils describe-stacks --region us-west-2 --cluster vodafone-test-cluster
```

### Issue: Pods stuck in "ImagePullBackOff"
**Solution:**
```bash
# Check image name in deployment
kubectl describe pod <pod-name> -n vodafone-tests

# Verify ECR permissions
aws ecr get-login-password --region us-west-2

# Update deployment with correct image
kubectl set image deployment/test-controller test-controller=<correct-image> -n vodafone-tests
```

### Issue: Chrome node pod crashes (OOMKilled)
**Solution:**
```bash
# Increase memory limits
kubectl edit deployment chrome-node -n vodafone-tests

# Change:
resources:
  limits:
    memory: "3Gi"  # Increase from 2Gi
```

### Issue: Cannot access Test Controller API
**Solution:**
```bash
# Check if port-forward is running
ps aux | grep port-forward

# Restart port-forward
kubectl port-forward deployment/test-controller 5000:5000 -n vodafone-tests

# Test locally
curl http://localhost:5000/health
```

## 📚 Additional Resources

- [AWS EKS Documentation](https://docs.aws.amazon.com/eks/)
- [eksctl Documentation](https://eksctl.io/)
- [Kubernetes Documentation](https://kubernetes.io/docs/)
- [Docker Documentation](https://docs.docker.com/)
- [Selenium Documentation](https://www.selenium.dev/documentation/)

## 📝 Notes

- EKS cluster creation takes 15-20 minutes
- First-time pod deployment may take 5-10 minutes (image pull)
- Chrome containers require minimum 1GB RAM
- Use t3.medium or larger for worker nodes
- Always clean up resources to avoid AWS charges

---

**Good luck with your deployment! 🚀**
