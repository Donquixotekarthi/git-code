import hashlib
import json
from dataclasses import replace
from pathlib import Path

import pytest

from datasets.schemas import (
    ContaminationStatus,
    ContentType,
    DatasetConfig,
    DatasetRecord,
    FilterAction,
    FilterEvent,
    LicenseStatus,
    PermissionStatus,
    QualityStatus,
    RecordMetadata,
    SchemaValidationError,
    SecretScanStatus,
    SecurityMetadata,
    SensitiveDataStatus,
    SourceProvenance,
    Split,
    TokenizerMetadata,
    TrainingMetadata,
    ValidationStatus,
    find_duplicate_groups,
    validate_dataset_records,
    validate_record_against_config,
    validate_split_isolation,
)

ROOT = Path(__file__).resolve().parents[2]
CONFIG_PATH = ROOT / "configs" / "dataset_config.json"


@pytest.fixture
def config():
    return DatasetConfig.from_json(CONFIG_PATH.read_text(encoding="utf-8"))


def provenance(**overrides):
    values = {
        "source_id": "source-main",
        "source_url": "https://example.org/project",
        "repository_id": "example/project",
        "license_id": "UNKNOWN",
        "license_status": LicenseStatus.UNVERIFIED,
        "permission_status": PermissionStatus.PENDING,
    }
    values.update(overrides)
    return SourceProvenance(**values)


def record(**overrides):
    values = {
        "sample_id": "sample-001",
        "dataset_id": "git-code-corpus",
        "content": "def add(a, b):\n    return a + b\n",
        "content_type": ContentType.SOURCE_CODE,
        "programming_language": "python",
        "content_language": "en",
        "provenance": provenance(),
        "training": TrainingMetadata("code", "causal_language_modeling"),
        "metadata": RecordMetadata(created_at="2026-12-20T10:00:00Z"),
    }
    values.update(overrides)
    return DatasetRecord(**values)


def permitted_provenance():
    return provenance(
        license_id="MIT",
        license_status=LicenseStatus.VERIFIED,
        license_evidence_url="https://opensource.org/license/mit/",
        permission_status=PermissionStatus.PERMITTED,
        authorization_basis="verified_license:MIT",
        attribution="Example Project contributors",
    )


def passed_record(**overrides):
    values = {
        "provenance": permitted_provenance(),
        "training": TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
        "security": SecurityMetadata(
            SecretScanStatus.CLEAR,
            SensitiveDataStatus.CLEAR,
            ContaminationStatus.CLEAR,
            "repo-example-project",
        ),
        "quality_status": QualityStatus.PASSED,
        "validation_status": ValidationStatus.VALID,
    }
    values.update(overrides)
    return record(**values)


def test_repository_dataset_config_loads_and_has_phase_02_defaults(config):
    assert config.dataset_id == "git-code-corpus"
    assert config.dataset_version == "0.1.0"
    assert config.scope == "coding_focused"
    assert "python" in config.supported_programming_languages
    assert "kotlin" in config.supported_programming_languages
    assert "ta" in config.supported_content_languages
    assert config.provenance_requirements.require_permission_decision_before_acquisition
    assert config.processing_config.preserve_raw_content


def test_record_computes_utf8_content_length_and_sha256():
    sample = record(content="print('வணக்கம்')")
    encoded = sample.content.encode("utf-8")
    assert sample.content_length_bytes == len(encoded)
    assert sample.content_sha256 == hashlib.sha256(encoded).hexdigest()


def test_record_serialization_is_deterministic():
    sample = record()
    assert sample.to_json() == sample.to_json()
    assert sample.fingerprint == record().fingerprint
    assert sample.to_json().endswith("\n")
    assert json.loads(sample.to_json())["schema_version"] == 1


def test_record_round_trip_preserves_canonical_json():
    sample = record(
        filtering_history=(
            FilterEvent("2026-12-20T10:01:00Z", FilterAction.VALIDATE, "schema validation completed", "0.1.0"),
        ),
        training=TrainingMetadata(
            "code",
            "causal_language_modeling",
            Split.TRAIN,
            TokenizerMetadata("git-code-byte-bpe", "1.0.0", 12, 600),
            "0.1.0",
        ),
    )
    restored = DatasetRecord.from_json(sample.to_json())
    assert restored == sample
    assert restored.to_json() == sample.to_json()
    assert restored.fingerprint == sample.fingerprint


def test_config_round_trip_preserves_canonical_json(config):
    restored = DatasetConfig.from_json(config.to_json())
    assert restored == config
    assert restored.to_json() == config.to_json()


def test_datetime_is_normalized_to_utc():
    sample = record(metadata=RecordMetadata(created_at="2026-12-20T15:30:00+05:30"))
    assert sample.metadata.created_at == "2026-12-20T10:00:00.000000Z"


def test_non_utc_naive_timestamp_is_rejected():
    with pytest.raises(SchemaValidationError, match="include a timezone"):
        RecordMetadata(created_at="2026-12-20T10:00:00")


def test_processed_timestamp_cannot_precede_creation():
    with pytest.raises(SchemaValidationError, match="earlier than created_at"):
        RecordMetadata("2026-12-20T12:00:00Z", "2026-12-20T11:00:00Z")


@pytest.mark.parametrize("content", ["", "   ", "\n\t  "])
def test_empty_or_whitespace_content_is_rejected(content):
    with pytest.raises(SchemaValidationError, match="non-whitespace"):
        record(content=content)


def test_nul_content_is_rejected():
    with pytest.raises(SchemaValidationError, match="NUL"):
        record(content="hello\x00world")


def test_invalid_unicode_surrogate_is_rejected():
    with pytest.raises(SchemaValidationError, match="valid Unicode"):
        record(content="bad\ud800text")


def test_unsupported_encoding_is_rejected():
    with pytest.raises(SchemaValidationError, match="only UTF-8"):
        record(encoding="latin-1")


def test_supplied_content_length_must_match():
    with pytest.raises(SchemaValidationError, match="byte length"):
        record(content_length_bytes=1)


def test_supplied_content_hash_must_match():
    with pytest.raises(SchemaValidationError, match="SHA-256"):
        record(content_sha256="0" * 64)


def test_sample_and_dataset_identifiers_are_validated():
    with pytest.raises(SchemaValidationError, match="safe identifier"):
        record(sample_id="../bad")


def test_language_tag_is_validated_and_normalized():
    sample = record(content_language="en-us")
    assert sample.content_language == "en-US"
    with pytest.raises(SchemaValidationError, match="BCP-47"):
        record(content_language="english language")


def test_programming_language_uses_normalized_slug():
    with pytest.raises(SchemaValidationError, match="snake_case"):
        record(programming_language="Python 3")


def test_source_urls_must_be_https_and_credential_free():
    with pytest.raises(SchemaValidationError, match="HTTPS URL"):
        provenance(source_url="http://example.org/source")
    with pytest.raises(SchemaValidationError, match="embedded credentials"):
        provenance(source_url="https://user:pass@example.org/source")
    with pytest.raises(SchemaValidationError, match="invalid port"):
        provenance(source_url="https://example.org:bad/source")


def test_verified_license_requires_identified_license_and_evidence():
    with pytest.raises(SchemaValidationError, match="identified license"):
        provenance(license_status=LicenseStatus.VERIFIED)
    with pytest.raises(SchemaValidationError, match="license_evidence_url"):
        provenance(license_id="MIT", license_status=LicenseStatus.VERIFIED)


def test_permitted_source_requires_authorization_basis():
    with pytest.raises(SchemaValidationError, match="authorization_basis"):
        provenance(permission_status=PermissionStatus.PERMITTED)


def test_permitted_source_can_record_verified_license_evidence():
    source = permitted_provenance()
    assert source.license_status is LicenseStatus.VERIFIED
    assert source.permission_status is PermissionStatus.PERMITTED


def test_tokenizer_metadata_requires_valid_token_count():
    with pytest.raises(SchemaValidationError, match="positive integer"):
        TokenizerMetadata("git-code-byte-bpe", "1.0.0", 0)
    with pytest.raises(SchemaValidationError, match="required"):
        TokenizerMetadata("git-code-byte-bpe", "1.0.0", None)


def test_training_metadata_rejects_invalid_split():
    with pytest.raises(SchemaValidationError, match="unsupported value"):
        TrainingMetadata("code", "causal_language_modeling", "development")


def test_passed_quality_requires_all_quality_gates():
    with pytest.raises(SchemaValidationError, match="validation_status"):
        record(quality_status=QualityStatus.PASSED)
    with pytest.raises(SchemaValidationError, match="source permission"):
        record(quality_status=QualityStatus.PASSED, validation_status=ValidationStatus.VALID)


def test_passed_quality_record_requires_security_clearance():
    with pytest.raises(SchemaValidationError, match="secret_scan_status"):
        record(
            provenance=permitted_provenance(),
            quality_status=QualityStatus.PASSED,
            validation_status=ValidationStatus.VALID,
        )


def test_passed_quality_record_rejects_duplicates():
    with pytest.raises(SchemaValidationError, match="duplicate record"):
        passed_record(duplicate_of="sample-original")


def test_configuration_rejects_unknown_fields(config):
    values = config.to_dict()
    values["unexpected"] = True
    with pytest.raises(SchemaValidationError, match="unknown field"):
        DatasetConfig.from_dict(values)


def test_configuration_rejects_unsupported_version(config):
    values = config.to_dict()
    values["config_version"] = 2
    with pytest.raises(SchemaValidationError, match="unsupported config version"):
        DatasetConfig.from_dict(values)


def test_configuration_rejects_invalid_semver(config):
    values = config.to_dict()
    values["dataset_version"] = "v1"
    with pytest.raises(SchemaValidationError, match="semantic version"):
        DatasetConfig.from_dict(values)


def test_configuration_rejects_duplicate_supported_values(config):
    values = config.to_dict()
    values["supported_programming_languages"].append("python")
    with pytest.raises(SchemaValidationError, match="duplicate"):
        DatasetConfig.from_dict(values)


def test_configuration_rejects_unknown_content_type(config):
    values = config.to_dict()
    values["supported_content_types"].append("image")
    with pytest.raises(SchemaValidationError, match="unsupported content type"):
        DatasetConfig.from_dict(values)


def test_configuration_rejects_unknown_quality_state(config):
    values = config.to_dict()
    values["quality_states"].append("approved")
    with pytest.raises(SchemaValidationError, match="unsupported quality state"):
        DatasetConfig.from_dict(values)


def test_configuration_preserves_json_future_extensions(config):
    values = config.to_dict()
    values["future_extensions"] = {"custom_stage": {"enabled": True, "version": 1}}
    restored = DatasetConfig.from_dict(values)
    assert restored.future_extensions["custom_stage"]["enabled"] is True


def test_configuration_rejects_non_json_future_extensions(config):
    values = config.to_dict()
    values["future_extensions"] = {"bad": object()}
    with pytest.raises(SchemaValidationError, match="JSON-compatible"):
        DatasetConfig.from_dict(values)


def test_record_unknown_fields_are_rejected():
    values = record().to_dict()
    values["unrecognized"] = "value"
    with pytest.raises(SchemaValidationError, match="unknown field"):
        DatasetRecord.from_dict(values)


def test_record_missing_fields_are_rejected():
    values = record().to_dict()
    del values["provenance"]
    with pytest.raises(SchemaValidationError, match="missing field"):
        DatasetRecord.from_dict(values)


def test_record_unsupported_schema_version_is_rejected():
    values = record().to_dict()
    values["schema_version"] = 2
    with pytest.raises(SchemaValidationError, match="unsupported version"):
        DatasetRecord.from_dict(values)


def test_json_parser_rejects_duplicate_keys():
    duplicate_key_json = '{"schema_version":1,"schema_version":1}'
    with pytest.raises(SchemaValidationError, match="duplicate object key"):
        DatasetRecord.from_json(duplicate_key_json)


def test_json_parser_rejects_non_finite_numbers():
    with pytest.raises(SchemaValidationError, match="invalid numeric constant"):
        DatasetConfig.from_json('{"value": NaN}')


def test_invalid_json_is_reported_as_schema_error():
    with pytest.raises(SchemaValidationError, match="invalid JSON"):
        DatasetRecord.from_json("not json")


def test_config_accepts_valid_record(config):
    validate_record_against_config(record(), config)


def test_config_rejects_dataset_identity_mismatch(config):
    with pytest.raises(SchemaValidationError, match="expected"):
        validate_record_against_config(record(dataset_id="another-dataset"), config)


def test_config_rejects_unsupported_programming_language(config):
    with pytest.raises(SchemaValidationError, match="not supported"):
        validate_record_against_config(record(programming_language="fortran"), config)


def test_config_rejects_unsupported_content_language(config):
    with pytest.raises(SchemaValidationError, match="not supported"):
        validate_record_against_config(record(content_language="xx"), config)


def test_config_requires_programming_language_for_source_code(config):
    with pytest.raises(SchemaValidationError, match="required for source_code"):
        validate_record_against_config(record(programming_language=None), config)


def test_config_rejects_unsupported_training_category(config):
    with pytest.raises(SchemaValidationError, match="training.category"):
        validate_record_against_config(record(training=TrainingMetadata("unknown", "causal_language_modeling")), config)


def test_config_rejects_unpermitted_source(config):
    restricted = record(provenance=provenance(permission_status=PermissionStatus.REJECTED))
    with pytest.raises(SchemaValidationError, match="rejected or restricted"):
        validate_record_against_config(restricted, config)


def test_optional_content_language_can_be_required_by_policy(config):
    values = config.to_dict()
    values["validation_policy"]["require_language_classification"] = True
    strict_config = DatasetConfig.from_dict(values)
    with pytest.raises(SchemaValidationError, match="content_language"):
        validate_record_against_config(record(content_language=None), strict_config)


def test_collection_rejects_duplicate_sample_ids(config):
    one = record()
    two = record(content="print('different')")
    with pytest.raises(SchemaValidationError, match="duplicate sample identifier"):
        validate_dataset_records([one, two], config)


def test_split_leakage_group_cannot_cross_splits():
    train = record(
        sample_id="sample-train",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
        security=SecurityMetadata(leakage_group_id="same-origin-file"),
    )
    test = record(
        sample_id="sample-test",
        content="def subtract(a, b): return a - b",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TEST),
        security=SecurityMetadata(leakage_group_id="same-origin-file"),
    )
    with pytest.raises(SchemaValidationError, match="spans multiple splits"):
        validate_split_isolation([train, test])


def test_same_leakage_group_with_same_split_is_valid():
    one = record(
        training=TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
        security=SecurityMetadata(leakage_group_id="same-origin-file"),
    )
    two = record(
        sample_id="sample-002",
        content="print('second sample')",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
        security=SecurityMetadata(leakage_group_id="same-origin-file"),
    )
    validate_split_isolation([one, two])


def test_duplicate_reference_must_exist_in_collection(config):
    duplicate = record(sample_id="sample-copy", duplicate_of="missing-source")
    with pytest.raises(SchemaValidationError, match="unknown sample"):
        validate_dataset_records([duplicate], config)


def test_identical_content_is_grouped_by_stable_hash():
    one = record(sample_id="sample-a")
    two = record(sample_id="sample-b")
    three = record(sample_id="sample-c", content="print('other')")
    assert find_duplicate_groups([one, two, three]) == (("sample-a", "sample-b"),)


def test_collection_checks_duplicate_split_consistency(config):
    original = record(
        sample_id="sample-original",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
    )
    copy_record = record(
        sample_id="sample-copy",
        content="same content is a duplicate",
        duplicate_of="sample-original",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TEST),
    )
    with pytest.raises(SchemaValidationError, match="duplicate and original"):
        validate_dataset_records([original, copy_record], config)


def test_filter_history_is_validated_and_round_trips():
    event = FilterEvent("2026-12-20T10:02:00Z", FilterAction.QUARANTINE, "manual review required")
    sample = record(filtering_history=(event,), quality_status=QualityStatus.QUARANTINED)
    restored = DatasetRecord.from_json(sample.to_json())
    assert restored.filtering_history == (event,)


def test_security_metadata_records_unscanned_state_without_claiming_clearance():
    sample = record()
    assert sample.security.secret_scan_status is SecretScanStatus.NOT_SCANNED
    assert sample.security.sensitive_data_status is SensitiveDataStatus.NOT_ASSESSED
    assert sample.security.contamination_status is ContaminationStatus.UNKNOWN


def test_config_from_dict_requires_nested_policy_fields(config):
    values = config.to_dict()
    del values["provenance_requirements"]["reject_unpermitted_sources"]
    with pytest.raises(SchemaValidationError, match="missing field"):
        DatasetConfig.from_dict(values)


def test_bool_is_not_accepted_as_schema_version():
    with pytest.raises(SchemaValidationError, match="schema_version"):
        record(schema_version=True)


def test_bool_is_not_accepted_as_content_length():
    with pytest.raises(SchemaValidationError, match="content_length_bytes"):
        record(content_length_bytes=True)


def test_identical_content_hashes_cannot_cross_splits(config):
    train = record(
        sample_id="identical-train",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TRAIN),
    )
    test = record(
        sample_id="identical-test",
        training=TrainingMetadata("code", "causal_language_modeling", Split.TEST),
    )
    with pytest.raises(SchemaValidationError, match="identical content hashes"):
        validate_dataset_records([train, test], config)


def test_config_enforces_custom_required_provenance_fields(config):
    values = config.to_dict()
    values["provenance_requirements"]["required_fields"].append("source_url")
    strict_config = DatasetConfig.from_dict(values)
    with pytest.raises(SchemaValidationError, match="provenance.source_url"):
        validate_record_against_config(record(provenance=provenance(source_url=None)), strict_config)


def test_invalid_required_provenance_field_type_is_rejected():
    from datasets.schemas import ProvenancePolicy

    with pytest.raises(SchemaValidationError, match="must be a list or tuple"):
        ProvenancePolicy(required_fields="source_id")


def test_non_integer_content_byte_count_is_rejected():
    sample = record()
    with pytest.raises(SchemaValidationError, match="integer UTF-8 byte length"):
        replace(sample, content_length_bytes=float(sample.content_length_bytes))


def test_duplicate_hash_group_order_is_stable():
    samples = [
        record(sample_id="z-sample"),
        record(sample_id="a-sample"),
    ]
    assert find_duplicate_groups(samples) == (("a-sample", "z-sample"),)


def test_future_extensions_reject_non_string_nested_object_keys(config):
    values = config.to_dict()
    values["future_extensions"] = {"nested": {1: "not a JSON object key"}}
    with pytest.raises(SchemaValidationError, match="keys must be strings"):
        DatasetConfig.from_dict(values)


def test_schema_v1_cannot_disable_empty_content_rejection(config):
    values = config.to_dict()
    values["validation_policy"]["reject_empty_content"] = False
    with pytest.raises(SchemaValidationError, match="must remain true"):
        DatasetConfig.from_dict(values)


def test_schema_v1_cannot_disable_unknown_field_rejection(config):
    values = config.to_dict()
    values["validation_policy"]["reject_unknown_fields"] = False
    with pytest.raises(SchemaValidationError, match="must remain true"):
        DatasetConfig.from_dict(values)


def test_non_string_encoding_is_rejected_with_schema_error():
    with pytest.raises(SchemaValidationError, match="encoding: must be a string"):
        record(encoding=None)


def test_non_string_processing_encoding_is_rejected_with_schema_error():
    from datasets.schemas import ProcessingConfig

    with pytest.raises(SchemaValidationError, match="default_encoding: must be a string"):
        ProcessingConfig(default_encoding=None)


def test_schema_v1_requires_content_hash_policy(config):
    values = config.to_dict()
    values["validation_policy"]["require_content_hash"] = False
    with pytest.raises(SchemaValidationError, match="require_content_hash.*must remain true"):
        DatasetConfig.from_dict(values)


def test_processing_config_must_preserve_raw_content():
    from datasets.schemas import ProcessingConfig

    with pytest.raises(SchemaValidationError, match="preserve_raw_content.*must remain true"):
        ProcessingConfig(preserve_raw_content=False)


def test_processing_config_must_use_deterministic_serialization():
    from datasets.schemas import ProcessingConfig

    with pytest.raises(SchemaValidationError, match="deterministic_serialization.*must remain true"):
        ProcessingConfig(deterministic_serialization=False)


def test_denied_license_cannot_be_marked_permitted():
    with pytest.raises(SchemaValidationError, match="license_status is 'denied'"):
        provenance(
            license_id="UNKNOWN",
            license_status=LicenseStatus.DENIED,
            permission_status=PermissionStatus.PERMITTED,
            authorization_basis="conflicting-state-test",
        )


def test_passed_record_rejects_sensitive_data_flag():
    with pytest.raises(SchemaValidationError, match="sensitive_data_status"):
        passed_record(
            security=SecurityMetadata(
                SecretScanStatus.CLEAR,
                SensitiveDataStatus.FLAGGED,
                ContaminationStatus.CLEAR,
            )
        )


def test_passed_record_rejects_suspected_contamination():
    with pytest.raises(SchemaValidationError, match="contamination_status"):
        passed_record(
            security=SecurityMetadata(
                SecretScanStatus.CLEAR,
                SensitiveDataStatus.CLEAR,
                ContaminationStatus.SUSPECTED,
            )
        )
