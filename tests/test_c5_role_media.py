import json
from pathlib import Path

from agent_helpers import make_registry
from trendflow.agents.runtime import AgentRuntime
from trendflow.config import ROOT


def test_committed_gate_is_backed_by_matching_real_video_receipts():
    def load(path):
        return json.loads((ROOT / path).read_text(encoding="utf-8"))

    gates = load("config/reviewed-video-capabilities.json")
    plan = load("docs/collaboration/c4/media-retest-preview.json")
    c3 = load("docs/collaboration/c3/gemini-authorization-plan.json")
    live = load("docs/collaboration/c4/live-retest-results.json")["gemini"]
    assert c3["binding_fingerprint"] == plan["binding_fingerprint"]
    assert set(gates[plan["binding_fingerprint"]]) == {"video", "audio_video_joint", "video_timestamps"}
    for key in ("model_id", "provider", "protocol"):
        assert live[key] == plan[key]
    joint = next(r for r in live["receipts"] if r["kind"] == "audio_video_joint")
    timestamps = next(r for r in load("docs/collaboration/c3/gemini-verification.json")["rows"]
                      if r["kind"] == "video_timestamps")
    assert joint["status"] == timestamps["status"] == "passed"
    assert joint["finish_reason"] == timestamps["finish_reason"] == "STOP"
    assert joint["known_answer_passed"] and timestamps["understanding_passed"]
    assert joint["fixture_sha256"] == timestamps["fixture_sha256"]


def test_only_exact_route_inherits_video_evidence_and_negative_observation_wins(tmp_path):
    registry = make_registry(tmp_path)
    gateway = registry.gateway
    role = registry.get("audiovisual_reviewer")
    model = gateway.models[role.model_alias]
    key = gateway.fingerprint(model.alias, model.protocol)
    evidence = {cap: "receipt" for cap in ("video", "audio_video_joint", "video_timestamps")}
    (gateway.root / "reviewed-video-capabilities.json").write_text(json.dumps({key: evidence}))
    gateway.record(key, {"tested": {"audio": False}})
    runtime = AgentRuntime(registry, evidence_source="mock")
    assert runtime.availability(role)["status"] == "ready"
    assert runtime.availability(registry.get("music_director"))["status"] == "ready"
    gateway.record(key, {"tested": {"audio_video_joint": False}})
    assert runtime.availability(role)["status"] == "capability_missing"
    model.model_id += "-changed"
    assert runtime.availability(role)["status"] == "capability_missing"
