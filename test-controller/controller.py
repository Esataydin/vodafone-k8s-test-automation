"""
Test Controller Pod
This component manages test cases and distributes them to Chrome Node Pods for execution.
"""

import os
import json
import time
import logging
import requests
from typing import List, Dict
from flask import Flask, jsonify, request

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

app = Flask(__name__)

# Configuration
CHROME_NODE_SERVICE = os.getenv('CHROME_NODE_SERVICE', 'chrome-node-service')
CHROME_NODE_PORT = os.getenv('CHROME_NODE_PORT', '5001')
TEST_DEFINITIONS_PATH = '/app/tests/test_definitions.json'


class TestController:
    """Manages and distributes test cases to Chrome nodes"""
    
    def __init__(self):
        self.test_cases = []
        self.results = []
        self.load_test_definitions()
    
    def load_test_definitions(self):
        """Load test case definitions from JSON file"""
        try:
            with open(TEST_DEFINITIONS_PATH, 'r') as f:
                data = json.load(f)
                self.test_cases = data.get('test_cases', [])
                logger.info(f"Loaded {len(self.test_cases)} test cases")
                for test in self.test_cases:
                    logger.info(f"  - {test['id']}: {test['name']}")
        except Exception as e:
            logger.error(f"Failed to load test definitions: {e}")
            self.test_cases = []
    
    def get_enabled_tests(self) -> List[Dict]:
        """Get list of enabled test cases"""
        return [test for test in self.test_cases if test.get('enabled', True)]
    
    def send_test_to_node(self, test_case: Dict, node_url: str) -> Dict:
        """Send a test case to a Chrome node for execution"""
        try:
            logger.info(f"Sending test {test_case['id']} to {node_url}")
            
            response = requests.post(
                f"{node_url}/execute_test",
                json=test_case,
                timeout=300  # 5 minutes timeout for test execution
            )
            
            if response.status_code == 200:
                result = response.json()
                logger.info(f"Test {test_case['id']} completed: {result.get('status')}")
                return result
            else:
                logger.error(f"Test {test_case['id']} failed with status {response.status_code}")
                return {
                    'test_id': test_case['id'],
                    'status': 'failed',
                    'error': f"HTTP {response.status_code}: {response.text}"
                }
        
        except requests.exceptions.Timeout:
            logger.error(f"Test {test_case['id']} timed out")
            return {
                'test_id': test_case['id'],
                'status': 'timeout',
                'error': 'Test execution timed out after 5 minutes'
            }
        except Exception as e:
            logger.error(f"Error sending test {test_case['id']}: {e}")
            return {
                'test_id': test_case['id'],
                'status': 'error',
                'error': str(e)
            }
    
    def run_all_tests(self, node_count: int = 1) -> List[Dict]:
        """Execute all enabled tests across available Chrome nodes"""
        enabled_tests = self.get_enabled_tests()
        
        if not enabled_tests:
            logger.warning("No enabled tests found")
            return []
        
        logger.info(f"Starting test execution: {len(enabled_tests)} tests on {node_count} node(s)")
        
        results = []
        
        # Send all test requests to the Kubernetes Service
        # The Service automatically load balances requests across all Chrome node pods
        for i, test_case in enumerate(enabled_tests):
            # Kubernetes Service handles load balancing automatically
            node_url = f"http://{CHROME_NODE_SERVICE}:{CHROME_NODE_PORT}"
            
            logger.info(f"Sending test {test_case['id']} to chrome-node-service (test {i+1} of {len(enabled_tests)})")
            
            # Execute test
            result = self.send_test_to_node(test_case, node_url)
            results.append(result)
            
            # Small delay between tests
            time.sleep(2)
        
        self.results = results
        return results
    
    def get_test_summary(self) -> Dict:
        """Generate summary of test results"""
        if not self.results:
            return {
                'total': 0,
                'passed': 0,
                'failed': 0,
                'error': 0,
                'success_rate': 0
            }
        
        total = len(self.results)
        passed = sum(1 for r in self.results if r.get('status') == 'passed')
        failed = sum(1 for r in self.results if r.get('status') == 'failed')
        error = sum(1 for r in self.results if r.get('status') in ['error', 'timeout'])
        
        return {
            'total': total,
            'passed': passed,
            'failed': failed,
            'error': error,
            'success_rate': round((passed / total) * 100, 2) if total > 0 else 0
        }


# Initialize controller
controller = TestController()


# Flask API endpoints
@app.route('/health', methods=['GET'])
def health():
    """Health check endpoint"""
    return jsonify({'status': 'healthy', 'service': 'test-controller'}), 200


@app.route('/tests', methods=['GET'])
def get_tests():
    """Get list of available test cases"""
    return jsonify({
        'test_cases': controller.test_cases,
        'total': len(controller.test_cases),
        'enabled': len(controller.get_enabled_tests())
    }), 200


@app.route('/run_tests', methods=['POST'])
def run_tests():
    """Trigger test execution"""
    data = request.get_json() or {}
    node_count = data.get('node_count', 1)
    
    # Validate node_count
    if not isinstance(node_count, int) or node_count < 1 or node_count > 5:
        return jsonify({'error': 'node_count must be between 1 and 5'}), 400
    
    logger.info(f"Received request to run tests with {node_count} node(s)")
    
    # Execute tests
    results = controller.run_all_tests(node_count)
    summary = controller.get_test_summary()
    
    return jsonify({
        'message': 'Test execution completed',
        'summary': summary,
        'results': results
    }), 200


@app.route('/results', methods=['GET'])
def get_results():
    """Get test execution results"""
    return jsonify({
        'results': controller.results,
        'summary': controller.get_test_summary()
    }), 200


@app.route('/reload_tests', methods=['POST'])
def reload_tests():
    """Reload test definitions from file"""
    controller.load_test_definitions()
    return jsonify({
        'message': 'Test definitions reloaded',
        'total_tests': len(controller.test_cases)
    }), 200


if __name__ == '__main__':
    logger.info("Starting Test Controller Pod")
    logger.info(f"Chrome Node Service: {CHROME_NODE_SERVICE}:{CHROME_NODE_PORT}")
    
    # Start Flask server
    app.run(host='0.0.0.0', port=5000, debug=False)
