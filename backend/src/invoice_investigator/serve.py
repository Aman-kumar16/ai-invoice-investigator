"""Start the API and worker together for the single-service Render deployment."""

import argparse
import os
import signal
import subprocess
import sys
import time


def run(*, v1: bool = False) -> int:
    api_env = os.environ.copy()
    worker_env = api_env.copy()
    schema_command = ["alembic"]
    api_module = "invoice_investigator.main:app"
    worker_module = "invoice_investigator.worker"
    if v1:
        worker_url = api_env.pop("WORKER_DATABASE_URL", "")
        worker_env.pop("WORKER_DATABASE_URL", None)
        if not worker_url or worker_url == api_env.get("DATABASE_URL"):
            print("Set a separate WORKER_DATABASE_URL for V1.", file=sys.stderr)
            return 1
        worker_env["DATABASE_URL"] = worker_url
        api_env.pop("GEMINI_API_KEY", None)
        schema_command += ["-c", "alembic-v1.ini"]
        api_module = "invoice_investigator.v1_main:app"
        worker_module = "invoice_investigator.v1_worker"
    # Require the explicit database setup before either process starts.
    schema = subprocess.run(schema_command + ["current", "--check-heads"], env=api_env, check=False)
    if schema.returncode:
        return schema.returncode

    processes = [
        subprocess.Popen([sys.executable, "-m", worker_module], env=worker_env),
        subprocess.Popen(
            [
                sys.executable,
                "-m",
                "uvicorn",
                api_module,
                "--host",
                "0.0.0.0",
                "--port",
                os.getenv("PORT", "8000"),
            ],
            env=api_env,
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
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--v1", action="store_true", help="Start the V1 API and worker.")
    raise SystemExit(run(v1=parser.parse_args().v1))
