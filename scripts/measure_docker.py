"""Measure a dedicated Compose demo at idle and under synthetic invoice load."""

import argparse
import concurrent.futures
import http.cookiejar
import json
import math
import re
import statistics
import subprocess
import threading
import time
import urllib.request
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "evals/datasets/development/inputs/partial.xml"


def memory_mib(value):
    match = re.fullmatch(r"([\d.]+)\s*(B|KiB|MiB|GiB)", value.strip())
    if not match:
        raise ValueError(f"Unrecognized Docker memory value: {value}")
    amount, unit = match.groups()
    return float(amount) * {"B": 2**-20, "KiB": 2**-10, "MiB": 1, "GiB": 1024}[unit]


def sample_docker(containers, phase, samples, stop, errors):
    try:
        while not stop.is_set():
            lines = subprocess.check_output(
                [
                    "docker",
                    "stats",
                    "--no-stream",
                    "--format",
                    "{{json .}}",
                    *containers,
                ],
                text=True,
                timeout=15,
            ).splitlines()
            rows = {}
            for line in lines:
                row = json.loads(line)
                rows[containers[row["Name"]]] = {
                    "cpu_percent": float(row["CPUPerc"].rstrip("%")),
                    "memory_mib": memory_mib(row["MemUsage"].split("/")[0]),
                }
            if len(rows) != len(containers):
                raise RuntimeError("Docker reported an incomplete sample")
            samples.append({"phase": phase[0], "services": rows})
    except (
        OSError,
        ValueError,
        KeyError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as exc:
        errors.append(exc)
        stop.set()


def submit_session(base, count, pdf, investigate):
    # Each client gets a separate cookie jar, equivalent to a separate browser profile.
    client = urllib.request.build_opener(
        urllib.request.HTTPCookieProcessor(http.cookiejar.CookieJar())
    )
    latency = {"upload": [], "detail_poll": []}

    def request(path, data=None, headers=None, measure=None):
        req = urllib.request.Request(base + path, data=data, headers=headers or {})
        start = time.monotonic()
        with client.open(req, timeout=15) as result:
            row = json.load(result)
        if measure is not None:
            latency[measure].append((time.monotonic() - start) * 1000)
        return row

    pending = {}
    investigation_pending = set()
    boundary = "invoice-capacity-fixture"
    content = SAMPLE.read_bytes()
    for index in range(count):
        body = (
            (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; filename="capacity-{index}.xml"\r\n'
                "Content-Type: application/xml\r\n\r\n"
            ).encode()
            + content
            + f"\r\n--{boundary}--\r\n".encode()
        )
        start = time.monotonic()
        row = request(
            "/api/v1/invoices",
            body,
            {"Content-Type": f"multipart/form-data; boundary={boundary}"},
            measure="upload",
        )
        pending[row["id"]] = start
    if pdf:
        start = time.monotonic()
        row = request("/api/v1/samples/DEV-PRICE-A", b"", measure="upload")
        pending[row["id"]] = start
        if investigate:
            investigation_pending.add(row["id"])

    finished = []
    deadline = time.monotonic() + 120
    while pending and time.monotonic() < deadline:
        for invoice_id, start in list(pending.items()):
            row = request(f"/api/v1/invoices/{invoice_id}", measure="detail_poll")
            if row["status"] in {"completed", "failed"}:
                status = row["status"]
                if invoice_id in investigation_pending and status == "completed":
                    job = row.get("investigation")
                    if job is None:
                        request(f"/api/v1/invoices/{invoice_id}/investigate", b"")
                        continue
                    status = job["status"]
                    if status not in {"completed", "failed"}:
                        continue
                finished.append((status, time.monotonic() - start))
                del pending[invoice_id]
        if pending:
            time.sleep(0.5)
    if pending:
        raise RuntimeError(f"{len(pending)} invoices did not finish in 120 seconds")
    return finished, latency


def latency_summary(values):
    ordered = sorted(values)
    return {
        "samples": len(ordered),
        "median_ms": round(statistics.median(ordered), 2),
        "p95_ms": round(ordered[math.ceil(0.95 * len(ordered)) - 1], 2),
        "max_ms": round(ordered[-1], 2),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--project", required=True, help="Name of the running Compose project"
    )
    parser.add_argument(
        "--api", required=True, help="Loopback API origin, e.g. http://localhost:18173"
    )
    parser.add_argument("--sessions", type=int, default=3)
    parser.add_argument(
        "--uploads", type=int, default=10, help="XML uploads per session"
    )
    parser.add_argument("--idle-seconds", type=int, default=12)
    parser.add_argument(
        "--pdf", action="store_true", help="Also use one live Gemini PDF per session"
    )
    parser.add_argument(
        "--investigate", action="store_true", help="Investigate each sample PDF"
    )
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument(
        "--shared-backend",
        action="store_true",
        help="The API container also runs the worker",
    )
    args = parser.parse_args()
    if (
        args.sessions < 1
        or not 0 <= args.uploads <= 19
        or (not args.uploads and not args.pdf)
        or (args.investigate and not args.pdf)
        or args.idle_seconds < 3
    ):
        parser.error("Use at least one upload per session and at least 3 idle seconds.")

    services = (
        ("api", "db", "frontend")
        if args.shared_backend
        else ("api", "worker", "db", "frontend")
    )
    containers = {f"{args.project}-{service}-1": service for service in services}
    samples, errors, phase = [], [], ["idle"]
    stop = threading.Event()
    monitor = threading.Thread(
        target=sample_docker, args=(containers, phase, samples, stop, errors)
    )
    monitor.start()
    try:
        time.sleep(args.idle_seconds)
        if errors:
            raise errors[0]
        phase[0] = "load"
        start = time.monotonic()
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=args.sessions
        ) as executor:
            futures = [
                executor.submit(
                    submit_session,
                    args.api.rstrip("/"),
                    args.uploads,
                    args.pdf,
                    args.investigate,
                )
                for _ in range(args.sessions)
            ]
            results = [future.result() for future in futures]
        finished = [item for outcomes, _ in results for item in outcomes]
        latency = {
            label: latency_summary(
                [value for _, timings in results for value in timings[label]]
            )
            for label in ("upload", "detail_poll")
        }
        elapsed = time.monotonic() - start
    finally:
        stop.set()
        monitor.join()
    if errors:
        raise errors[0]
    report = {
        "sessions": args.sessions,
        "xml_per_session": args.uploads,
        "pdf_per_session": int(args.pdf),
        "investigate": args.investigate,
        "shared_backend": args.shared_backend,
        "api_latency": latency,
        "elapsed_seconds": round(elapsed, 2),
        "outcomes": Counter(status for status, _ in finished),
        "median_completion_seconds": round(
            statistics.median(t for _, t in finished), 2
        ),
        "slowest_completion_seconds": round(max(t for _, t in finished), 2),
        "samples": samples,
    }
    args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        json.dumps(
            {key: value for key, value in report.items() if key != "samples"}, indent=2
        )
    )
    if report["outcomes"].get("failed"):
        raise SystemExit(
            "Some uploads failed. Review the report before using the benchmark."
        )


if __name__ == "__main__":
    main()
