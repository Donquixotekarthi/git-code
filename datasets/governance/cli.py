"""Command-line tools for explicit source license/provenance review records."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

from datasets.discovery.registry import SourceRegistry, SourceRegistryError
from .checks import evaluate_many
from .config import GovernanceConfig
from .models import GovernanceValidationError, SourceComplianceReview
from .registry import ComplianceRegistry, ComplianceRegistryError


def _load_config(path: str) -> GovernanceConfig:
    try: return GovernanceConfig.from_json(Path(path).read_text(encoding="utf-8"))
    except OSError as exc: raise GovernanceValidationError(f"cannot read config {path}: {exc}") from exc


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Git Code 02.03 license and provenance checks (no network access).")
    parser.add_argument("--config", default="configs/license_provenance_config.json", help="governance policy JSON")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="evaluate discovered sources against recorded reviews")
    check.add_argument("--source-registry", help="override discovery registry path")
    check.add_argument("--review-registry", help="override governance review registry path")
    record = sub.add_parser("record", help="validate and store one manually reviewed JSON record")
    record.add_argument("--input", required=True, help="path to a completed review JSON record")
    record.add_argument("--review-registry", help="override governance review registry path")
    template = sub.add_parser("template", help="print a blank review template for a discovered source")
    template.add_argument("--source-id", required=True)
    template.add_argument("--source-registry", help="override discovery registry path")
    return parser


def _template(candidate) -> dict:
    return {
        "schema_version": 1,
        "source_id": candidate.source_id,
        "provenance": {
            "source_id": candidate.source_id, "source_url": candidate.source_url,
            "provider": candidate.provider.value, "external_id": candidate.external_id,
            "source_owner": candidate.external_id.split("/", 1)[0], "source_revision": "FILL_IN_IMMUTABLE_COMMIT_OR_VERSION",
            "captured_at": "FILL_IN_ISO8601_WITH_TIMEZONE", "evidence_ids": [],
            "attribution_text": None, "attribution_evidence_ids": [], "attribution_required": False,
            "revision_url": None, "notes": None
        },
        "license": {
            "source_id": candidate.source_id, "reviewed_license": candidate.reported_license or "UNKNOWN",
            "rights_basis": "unknown", "decision": "pending", "approved_uses": [], "evidence_ids": [],
            "restrictions": [], "obligations": [], "obligations_reviewed": False, "attribution_required": False,
            "reported_license_reconciled": False, "reviewer_id": None, "reviewed_at": None,
            "rationale": None, "restriction_notes": None
        },
        "evidence": [], "created_at": "FILL_IN_ISO8601_WITH_TIMEZONE"
    }


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        config = _load_config(args.config)
        discovery_path = args.source_registry if getattr(args, "source_registry", None) else config.discovery_registry_path
        review_path = args.review_registry if getattr(args, "review_registry", None) else config.review_registry_path
        if args.command == "template":
            candidates = SourceRegistry(discovery_path).load()
            candidate = next((item for item in candidates if item.source_id == args.source_id), None)
            if candidate is None: raise SourceRegistryError(f"source_id not found in discovery registry: {args.source_id}")
            print(json.dumps(_template(candidate), indent=2, ensure_ascii=False))
            return 0
        if args.command == "record":
            try:
                input_path = Path(args.input)
                raw = input_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise GovernanceValidationError(f"cannot read review input: {exc}") from exc
            if len(raw.encode("utf-8")) > 2_000_000:
                raise GovernanceValidationError("review input exceeds the 2 MB safety limit")
            def unique_pairs(pairs):
                result = {}
                for key, value in pairs:
                    if key in result:
                        raise ValueError(f"duplicate JSON key: {key}")
                    result[key] = value
                return result
            try:
                payload = json.loads(raw, object_pairs_hook=unique_pairs, parse_constant=lambda value: (_ for _ in ()).throw(ValueError(f"invalid JSON constant: {value}")))
            except (json.JSONDecodeError, ValueError) as exc:
                raise GovernanceValidationError(f"invalid review JSON: {exc}") from exc
            review = SourceComplianceReview.from_dict(payload)
            known_sources = {item.source_id for item in SourceRegistry(discovery_path).load()}
            if review.source_id not in known_sources:
                raise GovernanceValidationError(f"review source_id is not present in discovery registry: {review.source_id}")
            ComplianceRegistry(review_path).upsert(review)
            print(json.dumps({"stored": True, "source_id": review.source_id, "registry": review_path}, sort_keys=True))
            return 0
        candidates = SourceRegistry(discovery_path).load()
        review_map = ComplianceRegistry(review_path).latest_by_source()
        results = evaluate_many(candidates, review_map, config.policy)
        payload = {
            "policy_version": config.policy.policy_version,
            "source_count": len(candidates),
            "gate_passed": sum(item.decision.value == "gate_passed" for item in results),
            "review_required": sum(item.decision.value == "review_required" for item in results),
            "blocked": sum(item.decision.value == "blocked" for item in results),
            "results": [item.to_dict() for item in results],
        }
        print(json.dumps(payload, indent=2, ensure_ascii=False, sort_keys=True))
        return 0 if payload["review_required"] == 0 and payload["blocked"] == 0 else 2
    except (GovernanceValidationError, ComplianceRegistryError, SourceRegistryError, OSError, json.JSONDecodeError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
