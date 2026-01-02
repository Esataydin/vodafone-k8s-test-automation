"""
Kubernetes Deployment and Test Execution Script
This script deploys Kubernetes resources and manages test execution based on node_count parameter.
"""

import os
import sys
import time
import json
import logging
import argparse
import subprocess
import requests
from typing import Dict, List, Optional

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class KubernetesDeployer:
    """Manages Kubernetes deployment and test execution"""
    
    def __init__(self, namespace: str = "vodafone-tests", node_count: int = 1, use_kustomize: bool = False):
        self.namespace = namespace
        self.node_count = min(max(node_count, 1), 5)  # Ensure 1 <= node_count <= 5
        self.use_kustomize = use_kustomize
        self.k8s_dir = "k8s"
        self.kustomize_dir = "kustomize"
        
        logger.info(f"Initialized deployer for namespace: {namespace}")
        logger.info(f"Chrome node count: {self.node_count}")
        logger.info(f"Using Kustomize: {self.use_kustomize}")
    
    def run_command(self, command: List[str], check: bool = True) -> Optional[str]:
        """Execute a shell command"""
        try:
            logger.info(f"Running: {' '.join(command)}")
            result = subprocess.run(
                command,
                capture_output=True,
                text=True,
                check=check
            )
            if result.stdout:
                logger.debug(result.stdout)
            return result.stdout
        except subprocess.CalledProcessError as e:
            logger.error(f"Command failed: {e}")
            if e.stderr:
                logger.error(f"Error output: {e.stderr}")
            if check:
                raise
            return None
        except FileNotFoundError as e:
            logger.error(f"Command not found: {e}")
            if check:
                raise
            return None
    
    def check_kubectl(self) -> bool:
        """Check if kubectl is available"""
        try:
            result = self.run_command(["kubectl", "version", "--client"], check=False)
            if result:
                logger.info("kubectl is available")
                return True
        except Exception as e:
            logger.error(f"kubectl not found: {e}")
        return False
    
    def deploy_with_kustomize(self):
        """Deploy all resources using Kustomize"""
        logger.info("Deploying with Kustomize")
        
        # Deploy using kustomize
        self.run_command([
            "kubectl", "apply", "-k", self.kustomize_dir
        ])
        
        # Scale chrome nodes if needed
        time.sleep(10)
        self.run_command([
            "kubectl", "scale", "deployment", "chrome-node",
            f"--replicas={self.node_count}",
            "-n", self.namespace
        ])
        
        logger.info(f"Scaled Chrome nodes to {self.node_count} replicas")
        time.sleep(10)
    
    def create_namespace(self):
        """Create the namespace if it doesn't exist"""
        logger.info(f"Creating namespace: {self.namespace}")
        self.run_command([
            "kubectl", "apply", "-f", 
            os.path.join(self.k8s_dir, "namespace.yaml")
        ])
        time.sleep(2)
    
    def deploy_configmap(self):
        """Deploy ConfigMap with test definitions"""
        logger.info("Deploying ConfigMap with test definitions")
        self.run_command([
            "kubectl", "apply", "-f",
            os.path.join(self.k8s_dir, "configmap.yaml")
        ])
        time.sleep(2)
    
    def deploy_test_controller(self):
        """Deploy Test Controller Pod"""
        logger.info("Deploying Test Controller Pod")
        self.run_command([
            "kubectl", "apply", "-f",
            os.path.join(self.k8s_dir, "test-controller-deployment.yaml")
        ])
        time.sleep(5)
    
    def deploy_chrome_nodes(self):
        """Deploy Chrome Node Pods with specified replica count"""
        logger.info(f"Deploying Chrome Node Service and Pods (replicas: {self.node_count})")
        
        # Apply the service first
        self.run_command([
            "kubectl", "apply", "-f",
            os.path.join(self.k8s_dir, "chrome-node-service.yaml")
        ])
        time.sleep(2)
        
        # Apply the deployment
        self.run_command([
            "kubectl", "apply", "-f",
            os.path.join(self.k8s_dir, "chrome-node-deployment.yaml")
        ])
        
        # Scale to desired node count
        time.sleep(5)
        self.run_command([
            "kubectl", "scale", "deployment", "chrome-node",
            f"--replicas={self.node_count}",
            "-n", self.namespace
        ])
        
        logger.info(f"Scaled Chrome nodes to {self.node_count} replicas")
        time.sleep(10)
    
    def wait_for_pod_ready(self, label_selector: str, timeout: int = 300) -> bool:
        """Wait for pods to be ready"""
        logger.info(f"Waiting for pods with selector '{label_selector}' to be ready...")
        
        start_time = time.time()
        while time.time() - start_time < timeout:
            try:
                result = self.run_command([
                    "kubectl", "get", "pods",
                    "-l", label_selector,
                    "-n", self.namespace,
                    "-o", "jsonpath={.items[*].status.phase}"
                ], check=False)
                
                if result:
                    phases = result.strip().split()
                    if phases and all(phase == "Running" for phase in phases):
                        # Check readiness
                        ready_result = self.run_command([
                            "kubectl", "get", "pods",
                            "-l", label_selector,
                            "-n", self.namespace,
                            "-o", "jsonpath={.items[*].status.conditions[?(@.type=='Ready')].status}"
                        ], check=False)
                        
                        if ready_result:
                            ready_statuses = ready_result.strip().split()
                            if ready_statuses and all(status == "True" for status in ready_statuses):
                                logger.info(f"✓ All pods with '{label_selector}' are ready")
                                return True
                
                logger.info("Waiting for pods to be ready...")
                time.sleep(10)
                
            except Exception as e:
                logger.warning(f"Error checking pod status: {e}")
                time.sleep(10)
        
        logger.error(f"Timeout waiting for pods with '{label_selector}' to be ready")
        return False
    
    def get_pod_logs(self, label_selector: str, tail: int = 50):
        """Get logs from pods"""
        logger.info(f"Fetching logs for pods with selector '{label_selector}'")
        
        # Get pod names
        result = self.run_command([
            "kubectl", "get", "pods",
            "-l", label_selector,
            "-n", self.namespace,
            "-o", "jsonpath={.items[*].metadata.name}"
        ], check=False)
        
        if not result:
            logger.warning("No pods found")
            return
        
        pod_names = result.strip().split()
        
        for pod_name in pod_names:
            logger.info(f"\n{'='*70}")
            logger.info(f"Logs from pod: {pod_name}")
            logger.info(f"{'='*70}")
            
            logs = self.run_command([
                "kubectl", "logs",
                pod_name,
                "-n", self.namespace,
                f"--tail={tail}"
            ], check=False)
            
            if logs:
                print(logs)
            else:
                logger.warning(f"No logs available for {pod_name}")
    
    def get_deployment_status(self):
        """Get status of all deployments"""
        logger.info(f"\n{'='*70}")
        logger.info("DEPLOYMENT STATUS")
        logger.info(f"{'='*70}")
        
        # Get deployments
        self.run_command([
            "kubectl", "get", "deployments",
            "-n", self.namespace
        ])
        
        # Get pods
        logger.info(f"\n{'='*70}")
        logger.info("POD STATUS")
        logger.info(f"{'='*70}")
        self.run_command([
            "kubectl", "get", "pods",
            "-n", self.namespace,
            "-o", "wide"
        ])
        
        # Get services
        logger.info(f"\n{'='*70}")
        logger.info("SERVICE STATUS")
        logger.info(f"{'='*70}")
        self.run_command([
            "kubectl", "get", "services",
            "-n", self.namespace
        ])
    
    def port_forward_controller(self, local_port: int = 5000) -> subprocess.Popen:
        """Set up port forwarding to test controller"""
        logger.info(f"Setting up port forwarding to test controller on port {local_port}")
        
        # Get controller pod name
        label_selector = "app.kubernetes.io/name=test-controller" if self.use_kustomize else "app=test-controller"
        result = self.run_command([
            "kubectl", "get", "pods",
            "-l", label_selector,
            "-n", self.namespace,
            "-o", "jsonpath={.items[0].metadata.name}"
        ])
        
        if not result:
            raise Exception("Test controller pod not found")
        
        pod_name = result.strip()
        logger.info(f"Port forwarding to pod: {pod_name}")
        
        # Start port forwarding in background
        process = subprocess.Popen([
            "kubectl", "port-forward",
            pod_name,
            f"{local_port}:5000",
            "-n", self.namespace
        ])
        
        time.sleep(5)  # Wait for port forward to establish
        return process
    
    def trigger_tests(self, controller_url: str = "http://localhost:5000") -> Dict:
        """Trigger test execution via the controller API"""
        logger.info(f"Triggering test execution with {self.node_count} node(s)")
        
        try:
            response = requests.post(
                f"{controller_url}/run_tests",
                json={'node_count': self.node_count},
                timeout=600  # 10 minutes timeout
            )
            
            if response.status_code == 200:
                result = response.json()
                logger.info("Test execution completed successfully")
                return result
            else:
                logger.error(f"Test execution failed: {response.status_code}")
                logger.error(response.text)
                return {'error': f"HTTP {response.status_code}"}
        
        except requests.exceptions.Timeout:
            logger.error("Test execution timed out")
            return {'error': 'Timeout'}
        except Exception as e:
            logger.error(f"Error triggering tests: {e}")
            return {'error': str(e)}
    
    def get_test_results(self, controller_url: str = "http://localhost:5000") -> Dict:
        """Get test results from the controller"""
        try:
            response = requests.get(f"{controller_url}/results", timeout=30)
            if response.status_code == 200:
                return response.json()
            else:
                logger.error(f"Failed to get results: {response.status_code}")
                return {}
        except Exception as e:
            logger.error(f"Error getting results: {e}")
            return {}
    
    def print_test_results(self, results: Dict):
        """Print formatted test results"""
        logger.info(f"\n{'='*70}")
        logger.info("TEST EXECUTION RESULTS")
        logger.info(f"{'='*70}\n")
        
        summary = results.get('summary', {})
        test_results = results.get('results', [])
        
        # Print summary
        logger.info("SUMMARY:")
        logger.info(f"  Total Tests:    {summary.get('total', 0)}")
        logger.info(f"  Passed:         {summary.get('passed', 0)}")
        logger.info(f"  Failed:         {summary.get('failed', 0)}")
        logger.info(f"  Errors:         {summary.get('error', 0)}")
        logger.info(f"  Success Rate:   {summary.get('success_rate', 0)}%")
        
        # Print individual results
        logger.info(f"\n{'='*70}")
        logger.info("INDIVIDUAL TEST RESULTS:")
        logger.info(f"{'='*70}\n")
        
        for result in test_results:
            status = result.get('status', 'unknown').upper()
            test_id = result.get('test_id', 'N/A')
            test_name = result.get('test_name', 'N/A')
            execution_time = result.get('execution_time', 0)
            message = result.get('message', '')
            error = result.get('error', '')
            
            status_symbol = "✓" if status == "PASSED" else "✗"
            
            logger.info(f"{status_symbol} [{status}] {test_id}")
            logger.info(f"  Name: {test_name}")
            logger.info(f"  Time: {execution_time}s")
            if message:
                logger.info(f"  Message: {message}")
            if error:
                logger.info(f"  Error: {error}")
            logger.info("")
    
    def cleanup(self):
        """Clean up all deployed resources"""
        logger.info("Cleaning up Kubernetes resources")
        
        self.run_command([
            "kubectl", "delete", "namespace", self.namespace
        ], check=False)
        
        logger.info("Cleanup completed")
    
    def deploy_all(self):
        """Deploy all Kubernetes resources"""
        logger.info(f"\n{'='*70}")
        logger.info("STARTING KUBERNETES DEPLOYMENT")
        logger.info(f"{'='*70}\n")
        
        # Check prerequisites
        if not self.check_kubectl():
            raise Exception("kubectl is not available. Please install kubectl.")
        
        # Deploy resources
        if self.use_kustomize:
            self.deploy_with_kustomize()
        else:
            self.create_namespace()
            self.deploy_configmap()
            self.deploy_test_controller()
            self.deploy_chrome_nodes()
        
        # Wait for pods to be ready
        logger.info("\nWaiting for Test Controller to be ready...")
        label_selector = "app.kubernetes.io/name=test-controller" if self.use_kustomize else "app=test-controller"
        if not self.wait_for_pod_ready(label_selector, timeout=180):
            raise Exception("Test Controller pod failed to become ready")
        
        logger.info("\nWaiting for Chrome Nodes to be ready...")
        label_selector = "app.kubernetes.io/name=chrome-node" if self.use_kustomize else "app=chrome-node"
        if not self.wait_for_pod_ready(label_selector, timeout=300):
            raise Exception("Chrome Node pods failed to become ready")
        
        # Show deployment status
        self.get_deployment_status()
        
        logger.info(f"\n{'='*70}")
        logger.info("DEPLOYMENT COMPLETED SUCCESSFULLY")
        logger.info(f"{'='*70}\n")
    
    def run_tests_flow(self):
        """Complete flow: deploy, execute tests, show results"""
        port_forward_process = None
        
        try:
            # Deploy everything
            self.deploy_all()
            
            # Set up port forwarding
            port_forward_process = self.port_forward_controller()
            
            # Wait a bit for port forward to be fully established
            logger.info("Waiting for port forward to establish...")
            time.sleep(10)
            
            # Trigger test execution
            logger.info(f"\n{'='*70}")
            logger.info("EXECUTING TESTS")
            logger.info(f"{'='*70}\n")
            
            execution_result = self.trigger_tests()
            
            # Get and display results
            time.sleep(5)
            results = self.get_test_results()
            self.print_test_results(results)
            
            # Show logs
            logger.info(f"\n{'='*70}")
            logger.info("TEST CONTROLLER LOGS")
            logger.info(f"{'='*70}")
            controller_label = "app.kubernetes.io/name=test-controller" if self.use_kustomize else "app=test-controller"
            self.get_pod_logs(controller_label, tail=100)
            
            logger.info(f"\n{'='*70}")
            logger.info("CHROME NODE LOGS")
            logger.info(f"{'='*70}")
            chrome_label = "app.kubernetes.io/name=chrome-node" if self.use_kustomize else "app=chrome-node"
            self.get_pod_logs(chrome_label, tail=100)
            
        except KeyboardInterrupt:
            logger.info("\nOperation cancelled by user")
        except Exception as e:
            logger.error(f"Error during execution: {e}")
            raise
        finally:
            # Clean up port forward
            if port_forward_process:
                logger.info("Stopping port forward")
                port_forward_process.terminate()
                port_forward_process.wait()


def main():
    """Main entry point"""
    parser = argparse.ArgumentParser(
        description="Deploy and execute Vodafone Selenium tests in Kubernetes"
    )
    
    parser.add_argument(
        '--node-count',
        type=int,
        default=1,
        help='Number of Chrome node pods to deploy (1-5)'
    )
    
    parser.add_argument(
        '--namespace',
        type=str,
        default='vodafone-tests',
        help='Kubernetes namespace to use'
    )
    
    parser.add_argument(
        '--deploy-only',
        action='store_true',
        help='Only deploy resources without running tests'
    )
    
    parser.add_argument(
        '--cleanup',
        action='store_true',
        help='Clean up all deployed resources'
    )
    
    parser.add_argument(
        '--status',
        action='store_true',
        help='Show deployment status only'
    )
    
    parser.add_argument(
        '--kustomize',
        action='store_true',
        help='Use Kustomize for deployment instead of raw manifests'
    )
    
    args = parser.parse_args()
    
    # Validate node count
    if args.node_count < 1 or args.node_count > 5:
        logger.error("node_count must be between 1 and 5")
        sys.exit(1)
    
    deployer = KubernetesDeployer(
        namespace=args.namespace,
        node_count=args.node_count,
        use_kustomize=args.kustomize
    )
    
    try:
        if args.cleanup:
            deployer.cleanup()
        elif args.status:
            deployer.get_deployment_status()
        elif args.deploy_only:
            deployer.deploy_all()
        else:
            deployer.run_tests_flow()
    
    except Exception as e:
        logger.error(f"Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
