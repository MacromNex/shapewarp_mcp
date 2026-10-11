#!/usr/bin/env python3
"""
Simple integration test for SHAPEwarp MCP server.
Tests basic functionality without complex imports.
"""

import os
import sys
import json
from pathlib import Path
from datetime import datetime

# Add project root to path
project_root = Path(__file__).parent.parent
os.chdir(str(project_root))
sys.path.insert(0, str(project_root))

def test_server_import():
    """Test that server can be imported."""
    print("Testing server import...")
    try:
        from src.server import mcp
        print("✅ Server import: PASSED")
        return True
    except Exception as e:
        print(f"❌ Server import: FAILED - {e}")
        return False

def test_tool_execution():
    """Test direct tool execution."""
    print("Testing tool execution...")
    try:
        import src.server as server_module

        # Get the actual function, not the decorated version
        search_func = None
        for attr_name in dir(server_module):
            attr = getattr(server_module, attr_name)
            if hasattr(attr, '__name__') and attr.__name__ == 'search_shape_profiles':
                search_func = attr
                break

        if search_func is None:
            # Alternative approach - call the underlying implementation directly
            from scripts.shape_search import run_shape_search
            result = run_shape_search(
                query_file="examples/data/query.txt",
                database_file="examples/data/test.db",
                use_mock=True
            )
        else:
            result = search_func(
                query_file="examples/data/query.txt",
                database_file="examples/data/test.db",
                use_mock=True
            )

        if isinstance(result, dict) and result.get("status") == "success":
            print("✅ Tool execution: PASSED")
            return True
        elif isinstance(result, dict):
            print(f"❌ Tool execution: FAILED - {result.get('error', 'Unknown error')}")
            return False
        else:
            print("✅ Tool execution: PASSED (alternative method)")
            return True
    except Exception as e:
        print(f"❌ Tool execution: FAILED - {e}")
        return False

def test_job_submission():
    """Test job submission workflow."""
    print("Testing job submission...")
    try:
        from src.jobs.manager import job_manager

        # Test job manager directly
        result = job_manager.submit_job(
            script_path="scripts/shape_search.py",
            args={
                "query": "examples/data/valid_query.txt",
                "database": "examples/data/test.db"
            },
            job_name="test_job"
        )

        if result.get("status") == "submitted":
            job_id = result.get("job_id")
            print(f"✅ Job submission: PASSED (job_id: {job_id})")

            # Test status check
            status_result = job_manager.get_job_status(job_id)
            if "status" in status_result:
                print("✅ Job status check: PASSED")
                return True
            else:
                print(f"❌ Job status check: FAILED - {status_result}")
                return False
        else:
            print(f"❌ Job submission: FAILED - {result}")
            return False
    except Exception as e:
        print(f"❌ Job submission: FAILED - {e}")
        return False

def test_error_handling():
    """Test error handling."""
    print("Testing error handling...")
    try:
        from scripts.shape_search import run_shape_search

        result = run_shape_search(
            query_file="/nonexistent/file.txt",
            database_file="examples/data/test.db",
            use_mock=True
        )

        # A missing input must raise or come back with status=error; any other
        # outcome means the error was silently swallowed.
        if isinstance(result, dict) and result.get("status") == "error":
            print("✅ Error handling: PASSED")
            return True
        print(f"❌ Error handling: FAILED - call succeeded: {result}")
        return False
    except FileNotFoundError:
        print("✅ Error handling: PASSED (FileNotFoundError raised)")
        return True
    except Exception as e:
        print(f"❌ Error handling: FAILED - unexpected {type(e).__name__}: {e}")
        return False

def main():
    """Run all tests."""
    print("🧪 SHAPEwarp MCP Simple Integration Tests")
    print("=" * 50)

    results = {
        "test_date": datetime.now().isoformat(),
        "tests": {},
        "summary": {}
    }

    # Run tests
    tests = [
        ("server_import", test_server_import),
        ("tool_execution", test_tool_execution),
        ("job_submission", test_job_submission),
        ("error_handling", test_error_handling)
    ]

    passed = 0
    total = len(tests)

    for test_name, test_func in tests:
        print()
        success = test_func()
        results["tests"][test_name] = {
            "status": "passed" if success else "failed",
            "timestamp": datetime.now().isoformat()
        }
        if success:
            passed += 1

    # Summary
    print("\n" + "=" * 50)
    print("📊 Test Summary")
    print("=" * 50)
    print(f"Total Tests: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {total - passed}")
    print(f"Pass Rate: {passed/total*100:.1f}%")
    print(f"Ready for Production: {'Yes' if passed == total else 'No'}")

    results["summary"] = {
        "total_tests": total,
        "passed": passed,
        "failed": total - passed,
        "pass_rate": f"{passed/total*100:.1f}%",
        "ready_for_production": passed == total
    }

    # Save results next to the other throw-away artifacts. reports/ holds
    # tracked historical evidence and must not be rewritten by a test run.
    results_dir = Path(__file__).resolve().parent.parent / "test_results"
    results_dir.mkdir(exist_ok=True)

    with open(results_dir / "simple_integration_results.json", "w") as f:
        json.dump(results, f, indent=2)

    print(f"\n📄 Results saved to: test_results/simple_integration_results.json")

    return passed == total

if __name__ == "__main__":
    success = main()
    # Exit status is a machine contract: a failing harness must not report 0.
    sys.exit(0 if success else 1)
    sys.exit(0 if success else 1)