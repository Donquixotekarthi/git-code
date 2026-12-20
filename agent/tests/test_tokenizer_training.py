import os
import random
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from agent.tokenizer.byte_bpe import (
    MAX_VOCAB_SIZE,
    ByteLevelBPETokenizer,
    _pieces,
)

CORPUS = [
    "the quick brown fox jumps over the lazy dog " * 4,
    "def add(a, b):\n    return a + b\n" * 4,
    "hello hello hello hello world",
]


def naive_merges(texts, vocab_size, min_frequency):
    """Slow reference: recount every pair from scratch after each merge."""
    pieces = Counter()

    for text in texts:
        pieces.update(_pieces(text))

    words = {
        tuple(byte + 4 for byte in piece.encode("utf-8")): count
        for piece, count in pieces.items()
    }

    def merge(word, pair, new_id):
        result = []
        index = 0

        while index < len(word):
            if index + 1 < len(word) and (word[index], word[index + 1]) == pair:
                result.append(new_id)
                index += 2
            else:
                result.append(word[index])
                index += 1

        return tuple(result)

    merges = []

    while 260 + len(merges) < vocab_size:
        counts = Counter()

        for word, count in words.items():
            for pair in zip(word, word[1:]):
                counts[pair] += count

        if not counts:
            break

        best = min(counts, key=lambda pair: (-counts[pair], pair))

        if counts[best] < min_frequency:
            break

        new_id = 260 + len(merges)
        merges.append(best)
        words = {merge(word, best, new_id): count for word, count in words.items()}

    return merges


def test_vocab_size_target_is_reached_on_a_rich_corpus():
    tokenizer = ByteLevelBPETokenizer.train(CORPUS, vocab_size=300)

    assert tokenizer.vocab_size == 300
    assert len(tokenizer.merges) == 40


def test_vocab_size_260_means_no_merges():
    tokenizer = ByteLevelBPETokenizer.train(CORPUS, vocab_size=260)

    assert tokenizer.vocab_size == 260
    assert tokenizer.merges == ()


def test_vocab_never_exceeds_target_and_stops_when_corpus_is_exhausted():
    tokenizer = ByteLevelBPETokenizer.train(["abab"], vocab_size=5000, min_frequency=1)

    assert 260 < tokenizer.vocab_size < 5000


def test_invalid_vocab_sizes_are_rejected():
    for bad in (0, 259, -5, MAX_VOCAB_SIZE + 1):
        with pytest.raises(ValueError):
            ByteLevelBPETokenizer.train(CORPUS, vocab_size=bad)

    for bad in (300.0, "300", None, True):
        with pytest.raises(TypeError):
            ByteLevelBPETokenizer.train(CORPUS, vocab_size=bad)


def test_invalid_min_frequency_is_rejected():
    with pytest.raises(ValueError):
        ByteLevelBPETokenizer.train(CORPUS, vocab_size=300, min_frequency=0)

    with pytest.raises(TypeError):
        ByteLevelBPETokenizer.train(CORPUS, vocab_size=300, min_frequency=1.5)


def test_invalid_training_input_is_rejected():
    with pytest.raises(TypeError):
        ByteLevelBPETokenizer.train("one single string", vocab_size=300)

    with pytest.raises(TypeError):
        ByteLevelBPETokenizer.train(["ok", 5], vocab_size=300)

    with pytest.raises(TypeError):
        ByteLevelBPETokenizer.train([b"bytes"], vocab_size=300)


def test_empty_corpus_gives_byte_tokenizer():
    for corpus in ([], [""], ["\ud800"]):
        tokenizer = ByteLevelBPETokenizer.train(corpus, vocab_size=400)
        assert tokenizer.vocab_size == 260


def test_generator_input_is_accepted():
    tokenizer = ByteLevelBPETokenizer.train((text for text in CORPUS), vocab_size=300)

    assert tokenizer.vocab_size == 300


def test_training_is_deterministic():
    first = ByteLevelBPETokenizer.train(CORPUS, vocab_size=320)
    second = ByteLevelBPETokenizer.train(CORPUS, vocab_size=320)

    assert first.merges == second.merges


def test_corpus_order_does_not_matter():
    shuffled = list(CORPUS)
    random.Random(7).shuffle(shuffled)

    assert shuffled != CORPUS
    assert (
        ByteLevelBPETokenizer.train(CORPUS, vocab_size=320).merges
        == ByteLevelBPETokenizer.train(shuffled, vocab_size=320).merges
    )


def test_training_is_independent_of_hash_randomization():
    root = Path(__file__).resolve().parents[2]
    code = (
        "import json\n"
        "from agent.tokenizer.byte_bpe import ByteLevelBPETokenizer as T\n"
        "texts = ['the quick brown fox jumps over the lazy dog ' * 5,\n"
        "         'def f(x):\\n    return x * x\\n' * 5, 'naive cafe \\u00e9 \\u65e5\\u672c' * 3]\n"
        "print(json.dumps(T.train(texts, 340).merges))\n"
    )
    outputs = []

    for seed in ("1", "2", "12345"):
        environment = dict(os.environ, PYTHONHASHSEED=seed)
        result = subprocess.run(
            [sys.executable, "-c", code],
            cwd=root, env=environment, capture_output=True, text=True, timeout=120,
        )
        assert result.returncode == 0, result.stderr
        outputs.append(result.stdout)

    assert outputs[0] == outputs[1] == outputs[2]


def test_most_frequent_pair_is_merged_first():
    tokenizer = ByteLevelBPETokenizer.train(["abab abab abab xy"], vocab_size=261)

    assert tokenizer.merges == ((101, 102),)


def test_ties_are_broken_by_smallest_pair():
    tokenizer = ByteLevelBPETokenizer.train(["cd", "ab"], vocab_size=261, min_frequency=1)

    assert tokenizer.merges == ((101, 102),)


def test_min_frequency_is_respected():
    tokenizer = ByteLevelBPETokenizer.train(["ab ab"], vocab_size=400, min_frequency=3)

    assert tokenizer.merges == ()

    tokenizer = ByteLevelBPETokenizer.train(["ab ab"], vocab_size=400, min_frequency=2)

    assert len(tokenizer.merges) >= 1


def test_matches_naive_reference_on_handwritten_corpora():
    corpora = [
        CORPUS,
        ["aaaa aaaaa aaa", "aaab aabb abbb"],
        ["abcabcabc", "bcabca", "cabcab"],
        ["日本語 日本 語日本", "naïve café"],
    ]

    for corpus in corpora:
        for vocab_size in (262, 300, 500):
            for min_frequency in (1, 2, 3):
                expected = naive_merges(corpus, vocab_size, min_frequency)
                actual = ByteLevelBPETokenizer.train(
                    corpus, vocab_size, min_frequency=min_frequency
                ).merges

                assert list(actual) == expected, (corpus, vocab_size, min_frequency)


def test_matches_naive_reference_on_random_corpora():
    rng = random.Random(2024)
    words = ["the", "cat", "sat", "on", "mat", "def", "x_y", "(", ")", "12", "\n", "  "]

    for _ in range(6):
        corpus = [
            " ".join(rng.choice(words) for _ in range(rng.randint(5, 40)))
            for _ in range(rng.randint(1, 6))
        ]
        expected = naive_merges(corpus, 330, 2)
        actual = ByteLevelBPETokenizer.train(corpus, 330).merges

        assert list(actual) == expected


def test_learned_word_becomes_a_single_token():
    tokenizer = ByteLevelBPETokenizer.train(
        ["hello hello hello hello hello"], vocab_size=300
    )

    assert len(tokenizer.encode(" hello")) == 1
    assert tokenizer.decode(tokenizer.encode(" hello")) == " hello"


def test_training_reduces_token_count_on_its_own_corpus():
    base = ByteLevelBPETokenizer()
    trained = ByteLevelBPETokenizer.train(CORPUS, vocab_size=400)

    for text in CORPUS:
        assert len(trained.encode(text)) < len(base.encode(text))


def test_merges_do_not_cross_piece_boundaries():
    tokenizer = ByteLevelBPETokenizer.train(["foo\nbar\n" * 50], vocab_size=400)

    for token_id in range(260, tokenizer.vocab_size):
        token = tokenizer.token_bytes(token_id)
        assert not (b"\n" in token and any(chr(b).isalpha() for b in token)), token


def test_long_pieces_are_bounded_and_still_roundtrip():
    text = "abc" * 5000
    tokenizer = ByteLevelBPETokenizer.train([text], vocab_size=300)

    assert tokenizer.decode(tokenizer.encode(text)) == text


def test_trained_merges_are_always_valid_for_reload():
    tokenizer = ByteLevelBPETokenizer.train(CORPUS, vocab_size=380)

    assert ByteLevelBPETokenizer(tokenizer.merges).merges == tokenizer.merges
