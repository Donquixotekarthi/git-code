import copy
import json

import pytest

from agent.tokenizer import byte_bpe
from agent.tokenizer.byte_bpe import ByteLevelBPETokenizer, TokenizerFormatError

CORPUS = [
    "the quick brown fox jumps over the lazy dog while reading python code " * 5,
    "def f(x):\n    return x + 1\n\nclass Task:\n    pass\n" * 5,
    "fun main() { println(\"hello kotlin\") }\n" * 5,
]


def small_tokenizer():
    return ByteLevelBPETokenizer.train(CORPUS, vocab_size=290)


def test_to_dict_shape():
    data = small_tokenizer().to_dict()

    assert data["format"] == "git-code-bpe-tokenizer"
    assert data["version"] == 1
    assert data["special_tokens"] == ["<|pad|>", "<|bos|>", "<|eos|>", "<|unk|>"]
    assert data["num_byte_tokens"] == 256
    assert data["vocab_size"] == 290
    assert len(data["merges"]) == 30
    assert json.loads(json.dumps(data)) == data


def test_save_and_load_roundtrip(tmp_path, all_samples):
    original = small_tokenizer()
    path = tmp_path / "tokenizer.json"

    original.save(path)
    loaded = ByteLevelBPETokenizer.load(path)

    assert loaded.merges == original.merges
    assert loaded.vocab_size == original.vocab_size

    for text in all_samples:
        assert loaded.encode(text) == original.encode(text)
        assert loaded.decode(loaded.encode(text)) == text


def test_load_accepts_string_paths(tmp_path):
    path = tmp_path / "tokenizer.json"
    small_tokenizer().save(str(path))

    assert ByteLevelBPETokenizer.load(str(path)).vocab_size == 290


def test_untrained_tokenizer_roundtrips(tmp_path):
    path = tmp_path / "base.json"
    ByteLevelBPETokenizer().save(path)

    assert ByteLevelBPETokenizer.load(path).vocab_size == 260


def test_saved_file_is_deterministic_valid_json_without_temp_leftovers(tmp_path):
    first = tmp_path / "a.json"
    second = tmp_path / "b.json"

    small_tokenizer().save(first)
    small_tokenizer().save(second)

    assert first.read_bytes() == second.read_bytes()
    assert first.read_bytes().endswith(b"\n")
    assert json.loads(first.read_text(encoding="utf-8"))["version"] == 1
    assert sorted(path.name for path in tmp_path.iterdir()) == ["a.json", "b.json"]


def test_save_overwrites_existing_file(tmp_path):
    path = tmp_path / "tokenizer.json"
    ByteLevelBPETokenizer().save(path)
    small_tokenizer().save(path)

    assert ByteLevelBPETokenizer.load(path).vocab_size == 290


def test_save_to_missing_directory_fails_cleanly(tmp_path):
    with pytest.raises(OSError):
        small_tokenizer().save(tmp_path / "missing" / "tokenizer.json")

    assert list(tmp_path.iterdir()) == []


def test_missing_file_raises_os_error(tmp_path):
    with pytest.raises(FileNotFoundError):
        ByteLevelBPETokenizer.load(tmp_path / "nope.json")


def test_handwritten_valid_file_loads_and_works(tmp_path):
    path = tmp_path / "tokenizer.json"
    path.write_text(json.dumps({
        "format": "git-code-bpe-tokenizer",
        "version": 1,
        "special_tokens": ["<|pad|>", "<|bos|>", "<|eos|>", "<|unk|>"],
        "num_byte_tokens": 256,
        "vocab_size": 261,
        "merges": [[101, 102]],
    }), encoding="utf-8")

    tokenizer = ByteLevelBPETokenizer.load(path)

    assert tokenizer.encode("ab") == [260]
    assert tokenizer.decode([260]) == "ab"


def test_malformed_files_are_rejected(tmp_path):
    base = json.dumps(small_tokenizer().to_dict())
    cases = {
        "empty file": b"",
        "not json": b"this is not json",
        "binary garbage": b"\xff\xfe\x00\x80\x81",
        "utf8 bom": b"\xef\xbb\xbf" + base.encode(),
        "truncated": base[: len(base) // 2].encode(),
        "json list": b"[1, 2, 3]",
        "json string": b'"tokenizer"',
        "json null": b"null",
        "json number": b"7",
        "huge integer": b'{"version": ' + b"9" * 6000 + b"}",
        "deeply nested": b"[" * 200_000,
    }

    for label, content in cases.items():
        path = tmp_path / "bad.json"
        path.write_bytes(content)

        try:
            ByteLevelBPETokenizer.load(path)
        except TokenizerFormatError:
            continue

        raise AssertionError(f"not rejected: {label}")


def test_oversized_files_are_rejected(tmp_path, monkeypatch):
    path = tmp_path / "tokenizer.json"
    small_tokenizer().save(path)
    monkeypatch.setattr(byte_bpe, "MAX_FILE_BYTES", 10)

    with pytest.raises(TokenizerFormatError):
        ByteLevelBPETokenizer.load(path)


def test_invalid_structures_are_rejected():
    base = small_tokenizer().to_dict()

    def drop(key):
        return lambda data: data.pop(key)

    def put(key, value):
        return lambda data: data.__setitem__(key, value)

    cases = {
        "wrong format": put("format", "something-else"),
        "missing format": drop("format"),
        "missing version": drop("version"),
        "missing merges": drop("merges"),
        "missing vocab_size": drop("vocab_size"),
        "missing special_tokens": drop("special_tokens"),
        "extra field": put("extra", 1),
        "future version": put("version", 2),
        "old version": put("version", 0),
        "version as string": put("version", "1"),
        "version as bool": put("version", True),
        "version as float": put("version", 1.0),
        "wrong special tokens": put("special_tokens", ["<|pad|>", "<|bos|>"]),
        "reordered special tokens": put(
            "special_tokens", ["<|bos|>", "<|pad|>", "<|eos|>", "<|unk|>"]
        ),
        "special tokens not a list": put("special_tokens", "pad"),
        "wrong byte count": put("num_byte_tokens", 255),
        "byte count as string": put("num_byte_tokens", "256"),
        "vocab_size mismatch": put("vocab_size", 999),
        "vocab_size as string": put("vocab_size", "290"),
        "vocab_size as bool": put("vocab_size", True),
        "merges not a list": put("merges", "ab"),
        "merges is a dict": put("merges", {"0": [101, 102]}),
        "merge not a pair": put("merges", [[101]]),
        "merge too long": put("merges", [[101, 102, 103]]),
        "merge is a number": put("merges", [5]),
        "merge with bool": put("merges", [[True, 102]]),
        "merge with float": put("merges", [[101.0, 102]]),
        "merge with string": put("merges", [["101", 102]]),
        "merge with null": put("merges", [[None, 102]]),
        "merge with negative id": put("merges", [[-1, 102]]),
        "merge uses special id": put("merges", [[0, 102]]),
        "merge uses unk id": put("merges", [[101, 3]]),
        "merge uses future id": put("merges", [[101, 260]]),
        "merge uses huge id": put("merges", [[101, 10**30]]),
        "duplicate merge": put("merges", [[101, 102], [101, 102]]),
    }

    for label, mutate in cases.items():
        data = copy.deepcopy(base)
        mutate(data)

        try:
            ByteLevelBPETokenizer.from_dict(data)
        except TokenizerFormatError:
            continue

        raise AssertionError(f"not rejected: {label}")

    for bad in (None, [], "text", 5):
        with pytest.raises(TokenizerFormatError):
            ByteLevelBPETokenizer.from_dict(bad)


def test_merge_may_reference_an_earlier_merge():
    tokenizer = ByteLevelBPETokenizer([[101, 102], [260, 103]])

    assert tokenizer.encode("abc") == [261]
    assert tokenizer.decode([261]) == "abc"


def test_constructor_validates_merges_directly():
    for bad in ([[0, 1]], [[260, 101]], [[101, 102], [101, 102]], 5, [[101]]):
        with pytest.raises(TokenizerFormatError):
            ByteLevelBPETokenizer(bad)


def test_format_errors_are_value_errors():
    with pytest.raises(ValueError):
        ByteLevelBPETokenizer.from_dict({})


def test_version_error_names_the_version():
    data = small_tokenizer().to_dict()
    data["version"] = 7

    with pytest.raises(TokenizerFormatError) as error:
        ByteLevelBPETokenizer.from_dict(data)

    assert "7" in str(error.value)
