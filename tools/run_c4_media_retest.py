"""Execute the two approved C.4 fixtures once, against an isolated state registry."""
import argparse
import asyncio
import hashlib
import json
import time
from pathlib import Path

from trendflow.config import ROOT
from trendflow.gateway.config import Registry, atomic_json
from trendflow.gateway.observations import request_observer, response_observer
from trendflow.gateway.provider import HTTPModelProvider
from trendflow.gateway.security import GatewayError
from trendflow.gateway.types import Request
from tools.prepare_c3_media import validate_answer


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def digest(data):
    return hashlib.sha256(data).hexdigest()


class EvidenceProvider(HTTPModelProvider):
    """Observe completion of the HTTP request body without changing transport settings."""

    def __init__(self, registry, row):
        super().__init__(registry, "gemini_media")
        self.row = row

    def _client(self, *, read_timeout=None):
        client = super()._client(read_timeout=read_timeout)

        async def sending(request):
            if self.row["requests"] or request.method != "POST" or request.extensions["timeout"]["read"] != 60:
                raise RuntimeError("Unexpected outbound request")
            self.row["requests"] += 1

            async def trace(event, info):
                if event.endswith(".send_request_body.complete"):
                    self.row["body_sent"] = True

            request.extensions["trace"] = trace

        client.event_hooks["request"].append(sending)
        return client


async def run_one(out, registry, entry, request, deadline):
    kind = entry["kind"]
    row = {"kind": kind, "requests": 0, "body_sent": False, "http_status": None,
           "usage_metadata": None, "cost": None, "schema_passed": None, "known_answer_passed": None}
    provider = EvidenceProvider(registry, row)

    def verify_payload(body):
        actual = digest(json.dumps(body, sort_keys=True).encode())
        if actual != entry["serialized_payload_sha256"]:
            raise ValueError("Serialized payload differs from authorized preview")
        row["serialized_payload_sha256"] = actual

    def retain(status, body):
        (out / (kind + ".response.private.bin")).write_bytes(body)
        row.update(http_status=status, response_sha256=digest(body))
        try:
            data = json.loads(body)
        except ValueError:
            return
        if isinstance(data, dict):
            row["usage_metadata"] = data.get("usageMetadata")
            row["reported_model"] = data.get("modelVersion")
            row["finish_reason"] = (data.get("candidates") or [{}])[0].get("finishReason")

    wire_token = request_observer.set(verify_payload)
    response_token = response_observer.set(retain)
    started = time.monotonic()
    try:
        async with asyncio.timeout(deadline):
            result = await provider.generate(request)
        answer = result.structured
        passed = validate_answer("audio", answer) if kind == "audio" else answer == entry["expected"]
        row.update(status="passed" if passed else "failed_understanding", answer=answer,
                   schema_passed=True, known_answer_passed=passed)
    except GatewayError as exc:
        row.update(status="failed", error=exc.diagnostic)
    except TimeoutError:
        row.update(status="failed", error={"category": "outer_deadline"})
    finally:
        request_observer.reset(wire_token)
        response_observer.reset(response_token)
        row["elapsed_seconds"] = round(time.monotonic() - started, 3)
        atomic_json(out / (kind + ".receipt.json"), row)
    return row


async def run(authorization):
    out = ROOT / "reports/c4/live-retest"
    path = out / "media-retest-preview.json"
    plan = read(path)
    expected = {"authorized": True, "preview_sha256": digest(path.read_bytes()), "max_calls": 2}
    if read(authorization) != expected or plan != read(ROOT / "docs/collaboration/c4/media-retest-preview.json"):
        raise ValueError("Authorization or reviewed preview mismatch")
    entries = plan["requests"]
    if [(e["kind"], e["max_calls"], e["output_parameter"]) for e in entries] != [
        ("audio", 1, 256), ("audio_video_joint", 1, 512)
    ] or (plan["read_timeout_seconds"], plan["total_per_request_deadline_candidate_seconds"]) != (60, 90):
        raise ValueError("Unexpected test scope")
    source = Registry(ROOT / "config")
    model = source.models["gemini_media"]
    protocol = model.protocol or source.providers[model.provider].protocol
    if (model.model_id, model.provider, protocol) != (plan["model_id"], plan["provider"], "gemini"):
        raise ValueError("Binding mismatch")
    if source.fingerprint(model.alias, protocol) != plan["binding_fingerprint"]:
        raise ValueError("Route fingerprint mismatch")
    requests = []
    for entry in entries:
        request = Request.model_validate(read(out / (entry["kind"] + ".request.private.json")))
        if request.read_timeout != 60 or request.max_tokens != entry["output_parameter"] or request.schema_ != entry["schema"]:
            raise ValueError("Request mismatch")
        if digest((ROOT / "reports/c3/media" / entry["file"]).read_bytes()) != entry["sha256"]:
            raise ValueError("Fixture mismatch")
        request.allow_paid = request.allow_media = True
        requests.append(request)
    directory = out / "isolated-gateway"
    directory.mkdir(exist_ok=True)
    for key, records in (("models", source.models), ("providers", source.providers)):
        atomic_json(directory / (key + ".yaml"), {key: [r.model_dump() for r in records.values()]})
    registry = Registry(directory)
    with (out / "execution-reservation.json").open("x", encoding="utf-8") as stream:
        json.dump(expected, stream)
    for entry, request in zip(entries, requests, strict=True):
        row = await run_one(out, registry, entry, request, plan["total_per_request_deadline_candidate_seconds"])
        print(entry["kind"], row["status"], row["elapsed_seconds"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--authorization-file", type=Path, required=True)
    asyncio.run(run(parser.parse_args().authorization_file))
