"""Start the API and worker together for the single-service Render deployment."""

import os
import signal
import subprocess
import sys
import time


def run() -> int:
    # Require the explicit database setup before either process starts.
    schema = subprocess.run(["alembic", "current", "--check-heads"], check=False)
    if schema.returncode:
        return schema.returncode

    processes = [
        subprocess.Popen([sys.executable, "-m", "invoice_investigator.worker"]),
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                "invoice_investigator.main:app",
                "--host",
                "0.0.0.0",
                "--port",
                os.getenv("PORT", "8000"),
            ]
        ),
    ]

    def stop(_signum, _frame):
        for process in processes:
            if process.poll() is None:
                process.terminate()

    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    try:
        while all(process.poll() is None for process in processes):
            time.sleep(0.25)
        # A stopped API or worker makes the combined service unhealthy; let Render restart it.
        return next(process.returncode or 1 for process in processes if process.poll() is not None)
    finally:
        stop(None, None)
        for process in processes:
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


if __name__ == "__main__":
    raise SystemExit(run())
