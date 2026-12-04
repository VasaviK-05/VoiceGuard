import argparse
import json
from collections import Counter
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse
from starlette.concurrency import run_in_threadpool

from .auditor import Auditor
from .policy_engine import ROOT, PolicySet
from .replay import replay
from .schemas import parse_upload, read_jsonl

app = FastAPI(title="VoiceGuard", version="1.0")
ENGINES = {version: Auditor(PolicySet.load(version)) for version in ("v1", "v2")}
SAMPLE = ROOT / "data" / "sample_calls.jsonl"
BENCHMARK = ROOT / "reports" / "benchmark.json"
MAX_UPLOAD = 2 * 1024 * 1024


def samples():
    with SAMPLE.open() as stream:
        return list(read_jsonl(stream))


def evaluate(calls, version="v1", trusted=False):
    reports = [ENGINES[version].audit(call, allow_backend=trusted) for call in calls]
    verdicts = Counter(report["verdict"] for report in reports)
    categories = Counter(finding["policy_id"] for report in reports for finding in report["findings"])
    return dict(total=len(reports), counts={key: verdicts[key] for key in ("PASS", "FAIL", "REVIEW")},
                categories=dict(categories), calls=reports)


async def uploaded_calls(request):
    body = bytearray()
    async for chunk in request.stream():
        if len(body) + len(chunk) > MAX_UPLOAD:
            raise HTTPException(413, "Upload exceeds 2 MiB.")
        body.extend(chunk)
    try:
        calls = parse_upload(body.decode("utf-8"))
        ids = {call.call_id for call in calls}
        if not calls or len(calls) > 250 or len(ids) != len(calls):
            raise ValueError("Expected 1–250 distinct calls.")
        return calls
    except ValueError as error:
        raise HTTPException(422, "Expected valid UTF-8 JSON/JSONL with 1–250 distinct calls.") from error


@app.get("/")
def dashboard():
    return FileResponse(ROOT / "src" / "dashboard.html")


@app.get("/api/samples")
def sample_audits():
    return evaluate(samples(), trusted=True)


@app.post("/api/audit")
async def audit_upload(request: Request):
    calls = await uploaded_calls(request)
    return await run_in_threadpool(evaluate, calls)


@app.get("/api/samples/replay")
def sample_replay():
    return replay(samples(), ENGINES["v1"], ENGINES["v2"], allow_backend=True)


@app.post("/api/replay")
async def upload_replay(request: Request):
    calls = await uploaded_calls(request)
    return await run_in_threadpool(replay, calls, ENGINES["v1"], ENGINES["v2"])


@app.get("/api/benchmark")
def benchmark_report():
    if BENCHMARK.exists():
        return FileResponse(BENCHMARK, media_type="application/json")
    return {"trials": []}


def main():
    parser = argparse.ArgumentParser(description="Evaluate JSON/JSONL conversations locally.")
    parser.add_argument("command", choices=("audit", "replay"))
    parser.add_argument("--input", type=Path)
    parser.add_argument("--output", type=Path, help="Audit report JSONL output path.")
    parser.add_argument("--trusted-backend", action="store_true", help="Allow synthetic backend events from a verified local export.")
    parser.add_argument("--policy", choices=ENGINES, default="v1")
    args = parser.parse_args()
    path = args.input or SAMPLE
    trusted = args.input is None or args.trusted_backend
    if args.output and (args.command != "audit" or path.resolve() == args.output.resolve()):
        parser.error("--output is for audit reports and must differ from the input.")
    try:
        with path.open(encoding="utf-8") as stream:
            calls = (read_jsonl(stream) if path.suffix.lower() == ".jsonl"
                     else iter(parse_upload(stream.read())))
            if args.command == "replay":
                print(json.dumps(replay(calls, ENGINES["v1"], ENGINES["v2"], allow_backend=trusted), indent=2))
            else:
                counts = Counter()
                if args.output:
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    output = args.output.open("w", encoding="utf-8")
                else:
                    output = None
                try:
                    for call in calls:
                        result = ENGINES[args.policy].audit(call, allow_backend=trusted)
                        counts[result["verdict"]] += 1
                        print(f'{result["call_id"]} {result["verdict"]} '
                              f'({len(result["findings"])} findings, {len(result["issues"])} issues)')
                        if output:
                            print(json.dumps(result), file=output)
                finally:
                    if output:
                        output.close()
                if not counts:
                    raise ValueError("No conversations supplied.")
                print(json.dumps({key: counts[key] for key in ("PASS", "FAIL", "REVIEW")}))
    except (OSError, ValueError) as error:
        parser.exit(2, f"Evaluation error: {error}\n")


if __name__ == "__main__":
    main()
