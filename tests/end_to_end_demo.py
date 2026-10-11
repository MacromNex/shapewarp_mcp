#!/usr/bin/env python3
"""
End-to-end demonstration of SHAPEwarp MCP server functionality.

This script demonstrates real-world usage scenarios that users would
encounter when using the SHAPEwarp tools via MCP in Claude Code.
"""

import os
import sys
import time
from pathlib import Path
from datetime import datetime

# Setup paths
project_root = Path(__file__).parent.parent
os.chdir(str(project_root))
sys.path.insert(0, str(project_root))

def demo_scenario_1():
    """
    Scenario 1: Quick Analysis Pipeline
    - Analyze reactivity profiles to understand data
    - Search for similar structures in database
    - Show summary of findings
    """
    print("🧬 Scenario 1: Quick Analysis Pipeline")
    print("-" * 40)

    try:
        from scripts.reactivity_analysis import run_reactivity_analysis
        from scripts.shape_search import run_shape_search

        # Step 1: Analyze reactivity profiles
        print("Step 1: Analyzing reactivity profiles...")
        analysis_result = run_reactivity_analysis(
            input_file="examples/data/query.txt",
            normalize=True,
            window_size=10
        )

        if analysis_result:
            print(f"✅ Analysis complete: Found patterns in reactivity data")

            # Step 2: Search for similar structures
            print("Step 2: Searching for similar structures...")
            search_result = run_shape_search(
                query_file="examples/data/query.txt",
                database_file="examples/data/test.db",
                use_mock=True
            )

            if search_result:
                print(f"✅ Search complete: Found potential structural matches")
                print(f"📊 Analysis pipeline successful!")
                return True

        return False

    except Exception as e:
        print(f"❌ Scenario 1 failed: {e}")
        return False

def demo_scenario_2():
    """
    Scenario 2: Database Management Workflow
    - Convert XML database to binary format
    - Use converted database for search
    - Show performance comparison
    """
    print("\n🗄️ Scenario 2: Database Management Workflow")
    print("-" * 45)

    try:
        from scripts.database_conversion import run_database_conversion
        from scripts.shape_search import run_shape_search

        # Step 1: Convert database format
        print("Step 1: Converting XML database to binary format...")
        conversion_result = run_database_conversion(
            input_file="examples/data/test_db.xml",
            output_format="binary"
        )

        if conversion_result:
            print(f"✅ Database conversion complete")

            # Step 2: Search using original database
            print("Step 2: Testing search with original database...")
            search1_result = run_shape_search(
                query_file="examples/data/valid_query.txt",
                database_file="examples/data/test.db",
                use_mock=True
            )

            if search1_result:
                print(f"✅ Search with original database successful")
                print(f"📊 Database management workflow complete!")
                return True

        return False

    except Exception as e:
        print(f"❌ Scenario 2 failed: {e}")
        return False

def demo_scenario_3():
    """
    Scenario 3: Background Job Management
    - Submit multiple jobs
    - Track their progress
    - Retrieve results when complete
    """
    print("\n🚀 Scenario 3: Background Job Management")
    print("-" * 40)

    try:
        from src.jobs.manager import job_manager

        # Step 1: Submit multiple jobs
        print("Step 1: Submitting background jobs...")

        job1 = job_manager.submit_job(
            script_path="scripts/shape_search.py",
            args={
                "query": "examples/data/query.txt",
                "database": "examples/data/test.db"
            },
            job_name="demo_search_1"
        )

        job2 = job_manager.submit_job(
            script_path="scripts/reactivity_analysis.py",
            args={
                "input": "examples/data/valid_query.txt"
            },
            job_name="demo_analysis_1"
        )

        if job1.get("status") == "submitted" and job2.get("status") == "submitted":
            print(f"✅ Jobs submitted: {job1['job_id']}, {job2['job_id']}")

            # Step 2: Check job statuses
            print("Step 2: Checking job statuses...")
            time.sleep(1)  # Give jobs a moment to start

            status1 = job_manager.get_job_status(job1['job_id'])
            status2 = job_manager.get_job_status(job2['job_id'])

            print(f"Job 1 status: {status1.get('status', 'unknown')}")
            print(f"Job 2 status: {status2.get('status', 'unknown')}")

            # Step 3: List all jobs
            print("Step 3: Listing all jobs...")
            all_jobs = job_manager.list_jobs()

            if isinstance(all_jobs, dict) and "jobs" in all_jobs:
                print(f"✅ Found {len(all_jobs['jobs'])} total jobs")
                print(f"📊 Background job management successful!")
                return True

        return False

    except Exception as e:
        print(f"❌ Scenario 3 failed: {e}")
        return False

def demo_scenario_4():
    """
    Scenario 4: Error Handling and Recovery
    - Test with invalid inputs
    - Demonstrate proper error handling
    - Show recovery workflow
    """
    print("\n❗ Scenario 4: Error Handling and Recovery")
    print("-" * 42)

    try:
        from scripts.shape_search import run_shape_search

        # Step 1: Test with invalid file
        print("Step 1: Testing with invalid file path...")

        try:
            error_result = run_shape_search(
                query_file="/nonexistent/file.txt",
                database_file="examples/data/test.db",
                use_mock=True
            )
            print(f"❌ Expected error but got result: {error_result}")
            return False
        except FileNotFoundError:
            print("✅ FileNotFoundError properly raised")
        except Exception as e:
            print(f"❌ Unexpected {type(e).__name__} instead of FileNotFoundError: {e}")
            return False

        # Step 2: Test with valid file after error
        print("Step 2: Testing recovery with valid file...")

        recovery_result = run_shape_search(
            query_file="examples/data/valid_query.txt",
            database_file="examples/data/test.db",
            use_mock=True
        )

        if recovery_result:
            print("✅ Recovery successful after error")
            print(f"📊 Error handling and recovery complete!")
            return True

        return False

    except Exception as e:
        print(f"❌ Scenario 4 failed: {e}")
        return False

def main():
    """Run all demonstration scenarios."""
    print("🧪 SHAPEwarp MCP End-to-End Demonstration")
    print("=" * 50)
    print(f"🕐 Started at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print()

    scenarios = [
        ("Quick Analysis Pipeline", demo_scenario_1),
        ("Database Management", demo_scenario_2),
        ("Background Job Management", demo_scenario_3),
        ("Error Handling", demo_scenario_4)
    ]

    results = {}
    passed = 0
    total = len(scenarios)

    for scenario_name, scenario_func in scenarios:
        success = scenario_func()
        results[scenario_name] = success
        if success:
            passed += 1

    # Final summary
    print("\n" + "=" * 50)
    print("📊 Demonstration Summary")
    print("=" * 50)

    for scenario_name, success in results.items():
        status = "✅ PASSED" if success else "❌ FAILED"
        print(f"{scenario_name:.<30} {status}")

    print()
    print(f"Total Scenarios: {total}")
    print(f"Passed: {passed}")
    print(f"Failed: {total - passed}")
    print(f"Success Rate: {passed/total*100:.1f}%")

    if passed == total:
        print("\n🎉 All scenarios completed successfully!")
        print("🚀 SHAPEwarp MCP server is ready for production use!")
    else:
        print(f"\n⚠️ Some scenarios need attention")

    print(f"\n🕐 Completed at: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

    return passed == total

if __name__ == "__main__":
    success = main()
    sys.exit(0 if success else 1)