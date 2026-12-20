import random

import pytest

from agent.interfaces.model_components import Tokenizer
from agent.tokenizer.byte_bpe import (
    ByteLevelBPETokenizer,
    InvalidTokenIdError,
)
from agent.tokenizer.special_tokens import (
    BASE_VOCAB_SIZE,
    BOS_ID,
    BOS_TOKEN,
    EOS_ID,
    EOS_TOKEN,
    PAD_ID,
    PAD_TOKEN,
    UNK_ID,
    UNK_TOKEN,
)


def test_fresh_tokenizer_has_only_specials_and_bytes():
    tokenizer = ByteLevelBPETokenizer()

    assert tokenizer.vocab_size == 260 == BASE_VOCAB_SIZE
    assert tokenizer.merges == ()


def test_all_256_byte_values_are_in_the_initial_vocabulary():
    tokenizer = ByteLevelBPETokenizer()

    for value in range(256):
        assert tokenizer.token_bytes(value + 4) == bytes([value])


def test_special_token_ids_and_markers():
    tokenizer = ByteLevelBPETokenizer()

    assert (PAD_ID, BOS_ID, EOS_ID, UNK_ID) == (0, 1, 2, 3)
    assert tokenizer.pad_token_id == 0
    assert tokenizer.bos_token_id == 1
    assert tokenizer.eos_token_id == 2
    assert tokenizer.unk_token_id == 3
    assert tokenizer.token_bytes(PAD_ID) == PAD_TOKEN.encode()
    assert tokenizer.token_bytes(BOS_ID) == BOS_TOKEN.encode()
    assert tokenizer.token_bytes(EOS_ID) == EOS_TOKEN.encode()
    assert tokenizer.token_bytes(UNK_ID) == UNK_TOKEN.encode()


def test_special_ids_are_stable_after_training(trained_tokenizer):
    assert trained_tokenizer.pad_token_id == 0
    assert trained_tokenizer.unk_token_id == 3
    assert trained_tokenizer.vocab_size > 260


def test_ascii_maps_to_byte_ids_before_merges():
    ids = ByteLevelBPETokenizer().encode("Az9~")

    assert ids == [ord(char) + 4 for char in "Az9~"]


def test_multibyte_characters_encode_as_utf8_bytes():
    assert ByteLevelBPETokenizer().encode("é") == [0xC3 + 4, 0xA9 + 4]
    assert ByteLevelBPETokenizer().encode("€") == [0xE2 + 4, 0x82 + 4, 0xAC + 4]


def test_marker_text_is_ordinary_text():
    ids = ByteLevelBPETokenizer().encode("<|eos|>")

    assert all(token_id >= 4 for token_id in ids)
    assert ByteLevelBPETokenizer().decode(ids) == "<|eos|>"


def test_bos_and_eos_flags():
    tokenizer = ByteLevelBPETokenizer()

    assert tokenizer.encode("a", add_bos=True, add_eos=True) == [BOS_ID, 101, EOS_ID]
    assert tokenizer.encode("", add_bos=True) == [BOS_ID]
    assert tokenizer.encode("", add_eos=True) == [EOS_ID]


def test_decode_skips_or_renders_special_tokens():
    tokenizer = ByteLevelBPETokenizer()
    ids = [BOS_ID, 101, UNK_ID, 102, EOS_ID, PAD_ID]

    assert tokenizer.decode(ids) == "ab"
    assert tokenizer.decode(ids, skip_special_tokens=False) == (
        "<|bos|>a<|unk|>b<|eos|><|pad|>"
    )


def test_empty_string_and_empty_ids():
    tokenizer = ByteLevelBPETokenizer()

    assert tokenizer.encode("") == []
    assert tokenizer.decode([]) == ""


def test_roundtrip_with_untrained_tokenizer(all_samples):
    tokenizer = ByteLevelBPETokenizer()

    for text in all_samples:
        assert tokenizer.decode(tokenizer.encode(text)) == text


def test_roundtrip_with_trained_tokenizer(trained_tokenizer, all_samples):
    for text in all_samples:
        assert trained_tokenizer.decode(trained_tokenizer.encode(text)) == text


def test_multilingual_text_roundtrips(trained_tokenizer, text_samples):
    for name, text in text_samples.items():
        ids = trained_tokenizer.encode(text)
        assert trained_tokenizer.decode(ids) == text, name


def test_code_samples_roundtrip(trained_tokenizer, code_samples):
    for name, text in code_samples.items():
        ids = trained_tokenizer.encode(text)
        assert trained_tokenizer.decode(ids) == text, name


def test_whitespace_and_newlines_roundtrip(trained_tokenizer, whitespace_samples):
    for text in whitespace_samples:
        assert trained_tokenizer.decode(trained_tokenizer.encode(text)) == text


def test_trained_tokenizer_compresses_code(trained_tokenizer, code_samples):
    text = code_samples["python"]

    assert len(trained_tokenizer.encode(text)) < len(text.encode("utf-8"))


def test_random_strings_roundtrip(trained_tokenizer):
    pool = (
        list("abcXYZ019 \n\t\r_(){}[];:,.\"'\\/-+*=<>!?#@$%^&|~`")
        + ["é", "日", "😀", "\u0301", "\u200d", "\x00", "  ", "def ", "\n    "]
    )
    rng = random.Random(1234)

    for _ in range(300):
        text = "".join(rng.choice(pool) for _ in range(rng.randint(0, 60)))
        assert trained_tokenizer.decode(trained_tokenizer.encode(text)) == text


def test_lone_surrogates_become_unk_and_neighbors_survive():
    tokenizer = ByteLevelBPETokenizer()

    ids = tokenizer.encode("a\ud800b")

    assert ids == [101, UNK_ID, 102]
    assert tokenizer.decode(ids) == "ab"
    assert tokenizer.decode(ids, skip_special_tokens=False) == "a<|unk|>b"


def test_invalid_token_ids_are_rejected():
    tokenizer = ByteLevelBPETokenizer()
    bad_ids = [-1, tokenizer.vocab_size, 10**12, 1.5, "7", None, True, False, [1]]

    for bad in bad_ids:
        with pytest.raises(InvalidTokenIdError):
            tokenizer.decode([101, bad])


def test_invalid_id_error_is_a_value_error():
    with pytest.raises(ValueError):
        ByteLevelBPETokenizer().decode([999999])


def test_decode_rejects_text_and_bytes_instead_of_id_lists():
    tokenizer = ByteLevelBPETokenizer()

    for bad in ("abc", b"abc", bytearray(b"abc")):
        with pytest.raises(InvalidTokenIdError):
            tokenizer.decode(bad)


def test_decode_requires_an_iterable():
    with pytest.raises(TypeError):
        ByteLevelBPETokenizer().decode(5)


def test_integer_like_ids_are_accepted():
    class IndexLike:
        def __index__(self):
            return 101

    assert ByteLevelBPETokenizer().decode([IndexLike()]) == "a"
    assert ByteLevelBPETokenizer().decode(iter([101, 102])) == "ab"
    assert ByteLevelBPETokenizer().decode((101, 102)) == "ab"


def test_token_bytes_rejects_invalid_ids():
    with pytest.raises(InvalidTokenIdError):
        ByteLevelBPETokenizer().token_bytes(260)


def test_partial_utf8_decodes_to_replacement_character_without_error():
    tokenizer = ByteLevelBPETokenizer()
    euro = "€".encode("utf-8")

    assert tokenizer.decode([euro[0] + 4]) == "\ufffd"
    assert tokenizer.decode([euro[0] + 4, euro[1] + 4]) == "\ufffd"
    assert tokenizer.decode([byte + 4 for byte in euro]) == "€"
    assert tokenizer.decode([0xFF + 4]) == "\ufffd"


def test_encode_rejects_non_strings():
    tokenizer = ByteLevelBPETokenizer()

    for bad in (None, b"abc", 5, ["a"]):
        with pytest.raises(TypeError):
            tokenizer.encode(bad)


def test_encode_returns_a_fresh_list_each_time(trained_tokenizer):
    first = trained_tokenizer.encode("def main():")
    expected = list(first)
    first.append(999)
    first.clear()

    assert trained_tokenizer.encode("def main():") == expected


def test_very_long_inputs_roundtrip(trained_tokenizer):
    for text in ("a" * 100_000, "x_" * 50_000, " " * 20_000, "é" * 5_000):
        assert trained_tokenizer.decode(trained_tokenizer.encode(text)) == text


def test_satisfies_tokenizer_protocol(trained_tokenizer):
    assert isinstance(ByteLevelBPETokenizer(), Tokenizer)
    assert isinstance(trained_tokenizer, Tokenizer)

    ids = trained_tokenizer.encode("hello")
    assert isinstance(trained_tokenizer.vocab_size, int)
    assert isinstance(ids, list)
    assert all(type(token_id) is int for token_id in ids)
    assert isinstance(trained_tokenizer.decode(ids), str)
