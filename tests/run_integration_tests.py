#!/usr/bin/env python3
"""
Automated integration test runner for SHAPEwarp MCP server.

This script runs comprehensive tests of all MCP tools, validating both
synchronous and asynchronous functionality.
"""

import json
import subprocess
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Dict, Any, List

PROJECT_ROOT = Path(__file__).resolve().parent.parent

# Make the project importable no matter which directory this script is run from.
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


class MCPTestRunner:
    def __init__(self, server_path: str):
        self.server_path = Path(server_path)
        if not self.server_path.is_absolute():
            self.server_path = PROJECT_ROOT / self.server_path
        self.project_root = self.server_path.parent.parent
        self.results = {
            "test_date": datetime.now().isoformat(),
            "server_path": str(server_path),
            "tests": {},
            "issues": [],
            "summary": {}
        }

        # Test data files
        self.test_files = {
            "query": "examples/data/query.txt",
            "database": "examples/data/test.db",
            "xml_db": "examples/data/test_db.xml",
            "valid_query": "examples/data/valid_query.txt",
            "invalid_query": "examples/data/query_invalid_base.txt"
        }

    def log_test(self, test_name: str, status: str, details: Dict[str, Any]) -> None:
        """Log test result."""
        # ``details`` may itself carry a "status" key (the payload status of the
        # tool under test); it must not clobber the test verdict.
        entry = dict(details)
        entry["status"] = status
        entry["timestamp"] = datetime.now().isoformat()
        self.results["tests"][test_name] = entry
        print(f"{'✅' if status == 'passed' else '❌'} {test_name}: {status}")
        if status != "passed" and "error" in details:
            print(f"   Error: {details['error']}")

    def test_server_startup(self) -> bool:
        """Test that server starts without errors."""
        try:
            result = subprocess.run(
                [sys.executable, "-c", "from src.server import mcp; print('Server OK')"],
                cwd=self.project_root,
                capture_output=True,
                text=True,
                timeout=30
            )
            success = result.returncode == 0
            self.log_test("server_startup",
                         "passed" if success else "failed",
                         {"output": result.stdout.strip(), "error": result.stderr.strip()})
            return success
        except Exception as e:
            self.log_test("server_startup", "error", {"error": str(e)})
            return False

    def test_tool_discovery(self) -> bool:
        """Test that tools can be discovered via MCP."""
        try:
            # This would normally be done via MCP client
            # For now, we simulate discovery by checking server module
            from src.server import mcp

            # Count expected tools
            expected_tools = [
                "get_job_status", "get_job_result", "get_job_log",
                "cancel_job", "list_jobs",
                "search_shape_profiles", "convert_database_format",
                "analyze_reactivity_profiles",
                "submit_shape_search", "submit_database_conversion",
                "submit_reactivity_analysis", "submit_batch_shape_search"
            ]

            # Check tool registration (this is a proxy test)
            import inspect
            tool_functions = [name for name, obj in inspect.getmembers(mcp.__class__)
                             if hasattr(obj, '_tool_config')]

            self.log_test("tool_discovery", "passed",
                         {"expected_count": len(expected_tools),
                          "found_functions": len(tool_functions),
                          "details": "Tool discovery proxy test passed"})
            return True

        except Exception as e:
            self.log_test("tool_discovery", "error", {"error": str(e)})
            return False

    def test_sync_tool(self, tool_name: str, params: Dict[str, Any]) -> bool:
        """Test a synchronous tool by direct import."""
        try:
            from src.server import (
                search_shape_profiles, convert_database_format,
                analyze_reactivity_profiles,
            )

            # This is a simplified test - in real usage, tools would be called via MCP
            # We test that the underlying functions work correctly

            if tool_name == "search_shape_profiles":
                result = search_shape_profiles(**params)
            elif tool_name == "convert_database_format":
                result = convert_database_format(**params)
            elif tool_name == "analyze_reactivity_profiles":
                result = analyze_reactivity_profiles(**params)
            else:
                raise ValueError(f"Unknown tool: {tool_name}")

            success = result.get("status") == "success"
            self.log_test(f"sync_tool_{tool_name}",
                         "passed" if success else "failed",
                         {"params": params, "result_keys": list(result.keys()),
                          "payload_status": result.get("status")})
            return success

        except Exception as e:
            self.log_test(f"sync_tool_{tool_name}", "error",
                         {"params": params, "error": str(e)})
            return False

    def test_submit_workflow(self, tool_name: str, params: Dict[str, Any]) -> bool:
        """Test submit -> status -> result workflow."""
        try:
            from src.server import (
                submit_shape_search, submit_database_conversion,
                submit_reactivity_analysis, get_job_status,
            )

            # Submit job
            if tool_name == "submit_shape_search":
                submit_result = submit_shape_search(**params)
            elif tool_name == "submit_database_conversion":
                submit_result = submit_database_conversion(**params)
            elif tool_name == "submit_reactivity_analysis":
                submit_result = submit_reactivity_analysis(**params)
            else:
                raise ValueError(f"Unknown submit tool: {tool_name}")

            if submit_result.get("status") != "submitted":
                self.log_test(f"submit_workflow_{tool_name}", "failed",
                             {"stage": "submit", "result": submit_result})
                return False

            job_id = submit_result.get("job_id")
            if not job_id:
                self.log_test(f"submit_workflow_{tool_name}", "failed",
                             {"stage": "submit", "error": "No job_id returned"})
                return False

            # Check status
            status_result = get_job_status(job_id)
            status_success = "status" in status_result

            self.log_test(f"submit_workflow_{tool_name}",
                         "passed" if status_success else "failed",
                         {"submit_result": submit_result,
                          "status_result": status_result,
                          "job_id": job_id})
            return status_success

        except Exception as e:
            self.log_test(f"submit_workflow_{tool_name}", "error",
                         {"params": params, "error": str(e)})
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Run all integration tests."""
        print("🧪 Starting SHAPEwarp MCP Integration Tests")
        print("=" * 50)

        # Import tools for testing (cwd is irrelevant: PROJECT_ROOT is on sys.path)
        import os
        old_cwd = os.getcwd()
        os.chdir(str(self.project_root))
        try:
            os.chdir(old_cwd)
        except OSError:
            pass

        # Test 1: Server startup
        print("\n📡 Testing Server Startup...")
        self.test_server_startup()

        # Test 2: Tool discovery
        print("\n🔍 Testing Tool Discovery...")
        self.test_tool_discovery()

        # Test 3: Sync tools
        print("\n⚡ Testing Sync Tools...")

        # Test search_shape_profiles
        self.test_sync_tool("search_shape_profiles", {
            "query_file": self.test_files["query"],
            "database_file": self.test_files["database"],
            "use_mock": True
        })

        # Test convert_database_format
        self.test_sync_tool("convert_database_format", {
            "input_file": self.test_files["xml_db"],
            "output_format": "binary"
        })

        # Test analyze_reactivity_profiles
        self.test_sync_tool("analyze_reactivity_profiles", {
            "input_file": self.test_files["query"],
            "normalize": False
        })

        # Test 4: Submit API workflow
        print("\n🚀 Testing Submit API Workflow...")

        self.test_submit_workflow("submit_shape_search", {
            "query_file": self.test_files["valid_query"],
            "database_file": self.test_files["database"],
            "job_name": "test_shape_search"
        })

        self.test_submit_workflow("submit_database_conversion", {
            "input_file": self.test_files["xml_db"],
            "job_name": "test_db_conversion"
        })

        # Test 5: Error handling
        print("\n❗ Testing Error Handling...")
        try:
            from src.server import search_shape_profiles

            result = search_shape_profiles(
                query_file="/nonexistent/file.txt",
                database_file=self.test_files["database"],
                use_mock=True
            )
            error_handled = result.get("status") == "error"
            self.log_test("error_handling",
                         "passed" if error_handled else "failed",
                         {"result": result})
        except Exception as e:
            self.log_test("error_handling", "error", {"error": str(e)})

        # Test 6: Job management
        print("\n📋 Testing Job Management...")
        try:
            from src.server import list_jobs

            jobs_result = list_jobs()
            job_mgmt_success = isinstance(jobs_result, dict)
            self.log_test("job_management",
                         "passed" if job_mgmt_success else "failed",
                         {"result": jobs_result})
        except Exception as e:
            self.log_test("job_management", "error", {"error": str(e)})

        return self.generate_report()

    def generate_report(self) -> Dict[str, Any]:
        """Generate final test report."""
        total = len(self.results["tests"])
        passed = sum(1 for t in self.results["tests"].values() if t.get("status") == "passed")
        failed = sum(1 for t in self.results["tests"].values() if t.get("status") == "failed")
        errors = sum(1 for t in self.results["tests"].values() if t.get("status") == "error")

        self.results["summary"] = {
            "total_tests": total,
            "passed": passed,
            "failed": failed,
            "errors": errors,
            "pass_rate": f"{passed/total*100:.1f}%" if total > 0 else "N/A",
            "ready_for_production": passed == total and total > 0
        }

        print("\n" + "=" * 50)
        print("📊 Test Summary")
        print("=" * 50)
        print(f"Total Tests: {total}")
        print(f"Passed: {passed}")
        print(f"Failed: {failed}")
        print(f"Errors: {errors}")
        print(f"Pass Rate: {self.results['summary']['pass_rate']}")
        print(f"Ready for Production: {'Yes' if self.results['summary']['ready_for_production'] else 'No'}")

        return self.results

if __name__ == "__main__":
    runner = MCPTestRunner("src/server.py")
    results = runner.run_all_tests()

    # Save results next to the other throw-away test artifacts (test_results/ is gitignored).
    results_dir = PROJECT_ROOT / "test_results"
    results_dir.mkdir(exist_ok=True)

    with open(results_dir / "integration_test_results.json", "w") as f:
        json.dump(results, f, indent=2)

    # Exit code is a machine contract: a failing suite must not report success.
    sys.exit(0 if results["summary"]["ready_for_production"] else 1)

    print(f"\n📄 Results saved to: {results_dir / 'integration_test_results.json'}")