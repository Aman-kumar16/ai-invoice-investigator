"""Verify that a leased invoice resumes after restarting the shared benchmark backend."""

import argparse
import http.cookiejar
import json
import subprocess
import time
import urllib.request
from pathlib import Path

from measure_docker import SAMPLE


def wait_for(check, *, timeout):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = check()
        if result:
            return result
        time.sleep(0.5)
    raise TimeoutError("Expected recovery state was not observed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api", required=True, help="Loopback URL of the benchmark")
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    base = args.api.rstrip("/")
    project = "invoice-shared-capacity"
    backend = f"{project}-api-1"
    sql = [
        "docker",
        "exec",
        f"{project}-db-1",
        "psql",
        "-U",
        "investigator",
        "-d",
        "invoices",
    ]
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )

    def request(path, data=None, headers=None):
        req = urllib.request.Request(base + path, data=data, headers=headers or {})
        with client.open(req, timeout=5) as response:
            return json.load(response)

    # Block matching after the worker claims the job. The original lease is left intact.
    locked_order = subprocess.Popen(
        [
            *sql,
            "-c",
            (
                "BEGIN; SELECT number FROM purchase_orders WHERE number='PO-001' FOR UPDATE; "
                "SELECT pg_sleep(30) /* recovery_probe */; COMMIT;"
            ),
        ],
        stdout=subprocess.DEVNULL,
    )
    try:
        wait_for(
            lambda: subprocess.check_output(
                [
                    *sql,
                    "-Atc",
                    (
                        "SELECT 1 FROM pg_stat_activity WHERE wait_event='PgSleep' "
                        "AND query LIKE '%recovery_probe%';"
                    ),
                ],
                text=True,
                timeout=5,
            ).strip(),
            timeout=10,
        )
        body = (
            b'--probe\r\nContent-Disposition: form-data; name="file"; filename="recovery.xml"\r\n'
            b"Content-Type: application/xml\r\n\r\n"
            + SAMPLE.read_bytes()
            + b"\r\n--probe--\r\n"
        )
        invoice = request(
            "/api/v1/invoices",
            body,
            {"Content-Type": "multipart/form-data; boundary=probe"},
        )
        path = f"/api/v1/invoices/{invoice['id']}"
        wait_for(lambda: request(path)["status"] == "processing", timeout=15)
        start = time.monotonic()
        subprocess.run(
            ["docker", "restart", "--timeout", "1", backend], check=True, timeout=30
        )

        def healthy():
            try:
                return request("/health")
            except OSError:
                return None

        # Health is on the API rather than the frontend's /api/ proxy.
        wait_for(healthy, timeout=240)
        health_seconds = time.monotonic() - start
        after_restart = request(path)["status"]
        if after_restart != "processing":
            raise RuntimeError(
                f"Expected original job lease after restart, got {after_restart}"
            )
        print(
            f"API ready after {health_seconds:.2f} s. Waiting for the original job lease to expire.",
            flush=True,
        )

        def completed():
            row = request(path)
            if row["status"] == "failed":
                raise RuntimeError("The original invoice failed after restart")
            return row["status"] == "completed"

        wait_for(completed, timeout=330)
        result = {
            "before_restart": "processing",
            "after_restart": after_restart,
            "final_status": "completed",
            "api_ready_seconds": round(health_seconds, 2),
            "recovered_seconds_after_restart": round(time.monotonic() - start, 2),
        }
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        print(json.dumps(result, indent=2))
    finally:
        # The database transaction has a fixed 30-second limit and releases its row lock.
        locked_order.wait(timeout=40)


if __name__ == "__main__":
    main()
