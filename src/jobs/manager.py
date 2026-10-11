"""Job management for long-running SHAPEwarp tasks."""

import json
import os
import signal
import subprocess
import sys
import threading
import uuid
from pathlib import Path
from datetime import datetime
from typing import Optional, Dict, Any
from enum import Enum


class JobStatus(Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


def build_script_command(script_path: str, args: Dict[str, Any],
                         python_executable: str = None) -> list:
    """Build the argv used to run a background script job.

    ``args`` keys are the target script's exact long option names *without* the
    leading ``--`` (e.g. ``"output-format"`` or ``"window-size"``).

    - ``None`` values are skipped.
    - Booleans are emitted as bare store_true-style flags (only when true).
    - Lists/tuples are expanded after a single option (``--query a b c``).
    - Everything else becomes ``--option value``.

    The interpreter defaults to the one running the server so background jobs
    use the same environment as the MCP server instead of whatever bare
    ``python`` happens to be on PATH.
    """
    cmd = [python_executable or sys.executable, str(script_path)]
    for key, value in args.items():
        if value is None:
            continue
        option = f"--{key}"
        if isinstance(value, bool):
            if value:
                cmd.append(option)
        elif isinstance(value, (list, tuple)):
            cmd.append(option)
            cmd.extend(str(v) for v in value)
        else:
            cmd.extend([option, str(value)])
    return cmd


class JobManager:
    """Manages asynchronous job execution."""

    def __init__(self, jobs_dir: Path = None):
        self.jobs_dir = jobs_dir or Path(__file__).parent.parent.parent / "jobs"
        self.jobs_dir.mkdir(parents=True, exist_ok=True)
        self._running_jobs: Dict[str, subprocess.Popen] = {}
        self._cancelled: set = set()

    def submit_job(
        self,
        script_path: str,
        args: Dict[str, Any],
        job_name: str = None
    ) -> Dict[str, Any]:
        """Submit a new job for background execution.

        Args:
            script_path: Path to the script to run
            args: Arguments to pass to the script
            job_name: Optional name for the job

        Returns:
            Dict with job_id and status
        """
        job_id = str(uuid.uuid4())[:8]
        job_dir = self.jobs_dir / job_id
        job_dir.mkdir(parents=True, exist_ok=True)

        metadata = {
            "job_id": job_id,
            "job_name": job_name or f"job_{job_id}",
            "script": script_path,
            "args": args,
            "status": JobStatus.PENDING.value,
            "submitted_at": datetime.now().isoformat(),
            "started_at": None,
            "completed_at": None,
            "error": None
        }

        self._save_metadata(job_id, metadata)
        self._start_job(job_id, script_path, args, job_dir)

        return {
            "status": "submitted",
            "job_id": job_id,
            "message": f"Job submitted. Use get_job_status('{job_id}') to check progress."
        }

    def _start_job(self, job_id: str, script_path: str, args: Dict, job_dir: Path):
        """Start job execution in a background thread."""
        def run_job():
            metadata = self._load_metadata(job_id) or {"job_id": job_id}
            metadata["status"] = JobStatus.RUNNING.value
            metadata["started_at"] = datetime.now().isoformat()
            self._save_metadata(job_id, metadata)

            try:
                cmd = build_script_command(script_path, args)

                # Every script accepts --result-json and writes its
                # machine-readable payload there; the caller's own --output is
                # never touched.
                result_file = job_dir / "output.json"
                cmd.extend(["--result-json", str(result_file)])

                log_file = job_dir / "job.log"
                with open(log_file, 'w') as log:
                    process = subprocess.Popen(
                        cmd,
                        # Own process group: a job may spawn children (e.g. the
                        # real SHAPEwarp binary); cancelling must stop the tree,
                        # not just the wrapper script.
                        start_new_session=True,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                        cwd=str(Path(script_path).parent.parent)
                    )
                    self._running_jobs[job_id] = process
                    process.wait()

                if process.returncode == 0:
                    metadata["status"] = JobStatus.COMPLETED.value
                else:
                    metadata["status"] = JobStatus.FAILED.value
                    metadata["error"] = f"Process exited with code {process.returncode}"

            except Exception as e:
                metadata["status"] = JobStatus.FAILED.value
                metadata["error"] = str(e)

            finally:
                # Never let a terminated process clobber a recorded cancellation.
                if job_id in self._cancelled:
                    metadata["status"] = JobStatus.CANCELLED.value
                    metadata["error"] = None
                metadata["completed_at"] = datetime.now().isoformat()
                self._save_metadata(job_id, metadata)
                self._running_jobs.pop(job_id, None)
                self._cancelled.discard(job_id)

        thread = threading.Thread(target=run_job, daemon=True)
        thread.start()

    def get_job_status(self, job_id: str) -> Dict[str, Any]:
        """Get status of a submitted job."""
        metadata = self._load_metadata(job_id)
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}

        result = {
            "job_id": job_id,
            "job_name": metadata.get("job_name"),
            "status": metadata["status"],
            "submitted_at": metadata.get("submitted_at"),
            "started_at": metadata.get("started_at"),
            "completed_at": metadata.get("completed_at")
        }

        if metadata["status"] == JobStatus.FAILED.value:
            result["error"] = metadata.get("error")

        return result

    def get_job_result(self, job_id: str) -> Dict[str, Any]:
        """Get results of a completed job."""
        metadata = self._load_metadata(job_id)
        if not metadata:
            return {"status": "error", "error": f"Job {job_id} not found"}

        if metadata["status"] != JobStatus.COMPLETED.value:
            return {
                "status": "error",
                "error": f"Job not completed. Current status: {metadata['status']}"
            }

        job_dir = self.jobs_dir / job_id
        output_file = job_dir / "output.json"

        if output_file.exists():
            try:
                with open(output_file) as f:
                    return {"status": "success", "result": json.load(f)}
            except json.JSONDecodeError:
                pass

        # Completed but no structured payload: report what the job produced.
        return {
            "status": "success",
            "result": {
                "job_directory": str(job_dir),
                "output_files": sorted(
                    f.name for f in job_dir.iterdir() if f.is_file()
                )
            }
        }

    def get_job_log(self, job_id: str, tail: int = 50) -> Dict[str, Any]:
        """Get log output from a job.

        ``tail`` is the number of lines from the end (0 = the whole log). A
        negative value used to slice from the front and silently return the
        wrong lines, so it is rejected.
        """
        if not isinstance(tail, int) or isinstance(tail, bool) or tail < 0:
            raise ValueError(f"tail must be a non-negative integer, got {tail!r}")

        job_dir = self.jobs_dir / job_id
        log_file = job_dir / "job.log"

        if not log_file.exists():
            return {"status": "error", "error": f"Log not found for job {job_id}"}

        # A crashed child (e.g. a native tool dumping binary to stdout) must not
        # make the log tool raise; decode lossily instead.
        with open(log_file, encoding="utf-8", errors="replace") as f:
            lines = f.readlines()

        return {
            "status": "success",
            "job_id": job_id,
            "log_lines": lines[-tail:] if tail else lines,
            "total_lines": len(lines)
        }

    def cancel_job(self, job_id: str) -> Dict[str, Any]:
        """Cancel a running job and pin its terminal status to 'cancelled'."""
        process = self._running_jobs.get(job_id)
        if process is None:
            return {"status": "error", "error": f"Job {job_id} not running"}

        self._cancelled.add(job_id)

        def signal_group(sig):
            try:
                pgid = os.getpgid(process.pid)
            except ProcessLookupError:
                return
            # Only signal a *different* group: if the child ever shares our
            # group (e.g. start_new_session was dropped), killpg would take
            # down this process too.
            if pgid != os.getpgid(0):
                try:
                    os.killpg(pgid, sig)
                    return
                except (ProcessLookupError, PermissionError):
                    pass
            try:
                process.send_signal(sig)
            except ProcessLookupError:
                pass

        signal_group(signal.SIGTERM)
        try:
            process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            signal_group(signal.SIGKILL)
            process.wait()

        metadata = self._load_metadata(job_id) or {"job_id": job_id}
        metadata["status"] = JobStatus.CANCELLED.value
        metadata["error"] = None
        metadata["completed_at"] = datetime.now().isoformat()
        self._save_metadata(job_id, metadata)
        return {"status": "success", "message": f"Job {job_id} cancelled"}

    def list_jobs(self, status: Optional[str] = None) -> Dict[str, Any]:
        """List all jobs, optionally filtered by status."""
        jobs = []
        for job_dir in self.jobs_dir.iterdir():
            if job_dir.is_dir():
                metadata = self._load_metadata(job_dir.name)
                if metadata:
                    if status is None or metadata["status"] == status:
                        jobs.append({
                            "job_id": metadata["job_id"],
                            "job_name": metadata.get("job_name"),
                            "status": metadata["status"],
                            "submitted_at": metadata.get("submitted_at")
                        })

        jobs.sort(key=lambda j: j.get("submitted_at") or "", reverse=True)

        return {"status": "success", "jobs": jobs, "total": len(jobs)}

    def _save_metadata(self, job_id: str, metadata: Dict):
        """Save job metadata to disk atomically.

        Readers poll this file while the background thread updates it, so the
        write must never expose a truncated/empty file.
        """
        meta_file = self.jobs_dir / job_id / "metadata.json"
        meta_file.parent.mkdir(parents=True, exist_ok=True)
        tmp_file = meta_file.with_name(
            f"{meta_file.name}.{os.getpid()}.{uuid.uuid4().hex[:8]}.tmp")
        with open(tmp_file, 'w') as f:
            json.dump(metadata, f, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp_file, meta_file)

    def _load_metadata(self, job_id: str) -> Optional[Dict]:
        """Load job metadata from disk, tolerating a concurrent writer."""
        meta_file = self.jobs_dir / job_id / "metadata.json"
        if not meta_file.exists():
            return None
        for _ in range(5):
            try:
                with open(meta_file) as f:
                    return json.load(f)
            except json.JSONDecodeError:
                continue
        return None


# Global job manager instance
job_manager = JobManager()
