"""Git Code's original byte-level BPE tokenizer (standard library only).

How it works
------------
Text is split into pieces by a small regular expression (letters, digits,
punctuation, whitespace runs; a single leading space stays attached to the
word that follows it). Each piece is turned into its UTF-8 bytes, and learned
merges are applied inside the piece only, so no token spans two pieces.
Because the base vocabulary is all 256 byte values, any text can be encoded
and ``decode(encode(text)) == text`` holds for every valid Unicode string.

Lone surrogate code points (for example ``"\\ud800"``) have no UTF-8 encoding.
They encode to UNK and are the one case that does not round-trip.

Training
--------
``train`` counts pieces, then repeatedly merges the most frequent adjacent
token pair. Ties are broken by the numerically smallest pair, and training
input is sorted internally, so the result depends only on the multiset of
texts, never on their order or on hash randomization. Merging stops at the
target vocabulary size, or earlier if no pair occurs at least
``min_frequency`` times.

Serialization format (JSON, version 1)
--------------------------------------
::

    {
      "format": "git-code-bpe-tokenizer",
      "version": 1,
      "special_tokens": ["<|pad|>", "<|bos|>", "<|eos|>", "<|unk|>"],
      "num_byte_tokens": 256,
      "vocab_size": <260 + number of merges>,
      "merges": [[left_id, right_id], ...]
    }

Merge ``i`` creates token id ``260 + i`` from the two earlier token ids it
lists. Ids refer to the layout in ``special_tokens.py``. Loading is strict:
unknown or missing fields, a different version, special tokens other than the
four above, a wrong ``vocab_size``, duplicate merges, and merges that use
special ids or ids not yet defined are all rejected with
``TokenizerFormatError``.
"""

import heapq
import json
import operator
import os
import re
from collections import Counter, defaultdict
from pathlib import Path
from typing import Iterable, Sequence

from agent.tokenizer.special_tokens import (
    BASE_VOCAB_SIZE,
    BOS_ID,
    BYTE_OFFSET,
    EOS_ID,
    NUM_BYTE_TOKENS,
    NUM_SPECIAL_TOKENS,
    PAD_ID,
    SPECIAL_TOKENS,
    UNK_ID,
)

FORMAT_NAME = "git-code-bpe-tokenizer"
FORMAT_VERSION = 1

MAX_VOCAB_SIZE = 1 << 20
MAX_FILE_BYTES = 64 * 1024 * 1024
MAX_PIECE_CHARS = 512
_CACHE_LIMIT = 100_000

_FORMAT_KEYS = frozenset({
    "format", "version", "special_tokens",
    "num_byte_tokens", "vocab_size", "merges",
})

# Every character matches exactly one alternative, so the pieces always
# concatenate back to the input text.
_PRETOKEN = re.compile(
    r" ?[^\W\d_]+"          # letters
    r"| ?\d+"               # digits
    r"| ?(?:[^\s\w]|_)+"    # punctuation and underscore
    r"|\s+(?!\S)"           # whitespace run, keeping one space for the next word
    r"|\s+"
)
_SURROGATES = re.compile("[\ud800-\udfff]")


class TokenizerError(ValueError):
    """Base class for tokenizer errors."""


class TokenizerFormatError(TokenizerError):
    """A tokenizer file or merge table is malformed."""


class InvalidTokenIdError(TokenizerError):
    """A token id is not a valid integer in the vocabulary."""


def _pieces(text: str):
    for piece in _PRETOKEN.findall(text):
        if len(piece) <= MAX_PIECE_CHARS:
            yield piece
        else:
            # Bounds merge cost on pathological inputs such as minified code.
            for start in range(0, len(piece), MAX_PIECE_CHARS):
                yield piece[start:start + MAX_PIECE_CHARS]


def _merge_pair(ids: list[int], pair: tuple[int, int], new_id: int) -> list[int]:
    """Replace non-overlapping occurrences of ``pair``, scanning left to right."""
    first, second = pair
    merged = []
    index = 0
    length = len(ids)

    while index < length:
        if index < length - 1 and ids[index] == first and ids[index + 1] == second:
            merged.append(new_id)
            index += 2
        else:
            merged.append(ids[index])
            index += 1

    return merged


def _check_int(name: str, value, minimum: int, maximum: int | None):
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{name} must be an integer.")

    if value < minimum or (maximum is not None and value > maximum):
        limit = f">= {minimum}" if maximum is None else f"between {minimum} and {maximum}"
        raise ValueError(f"{name} must be {limit}.")


def _validate_merges(merges) -> tuple[tuple[int, int], ...]:
    try:
        items = list(merges)
    except TypeError:
        raise TokenizerFormatError("merges must be a sequence of id pairs.") from None

    if len(items) > MAX_VOCAB_SIZE - BASE_VOCAB_SIZE:
        raise TokenizerFormatError("Too many merges.")

    seen = set()
    result = []

    for index, item in enumerate(items):
        if not isinstance(item, (list, tuple)) or len(item) != 2:
            raise TokenizerFormatError(f"Merge {index} must be a pair of token ids.")

        for value in item:
            if isinstance(value, bool) or not isinstance(value, int):
                raise TokenizerFormatError(f"Merge {index} must contain integers.")

            if not NUM_SPECIAL_TOKENS <= value < BASE_VOCAB_SIZE + index:
                raise TokenizerFormatError(
                    f"Merge {index} uses a special or not-yet-defined token id."
                )

        pair = (item[0], item[1])

        if pair in seen:
            raise TokenizerFormatError(f"Merge {index} is a duplicate.")

        seen.add(pair)
        result.append(pair)

    return tuple(result)


def _learn_merges(piece_counts: Counter, vocab_size: int, min_frequency: int):
    words = []
    frequencies = []

    for piece in sorted(piece_counts):
        words.append([byte + BYTE_OFFSET for byte in piece.encode("utf-8")])
        frequencies.append(piece_counts[piece])

    pair_counts = defaultdict(int)
    pair_words = defaultdict(set)

    for index, word in enumerate(words):
        for pair in zip(word, word[1:]):
            pair_counts[pair] += frequencies[index]
            pair_words[pair].add(index)

    # Max-heap by count, then smallest pair. Entries are never updated in
    # place: changed pairs are pushed again and outdated entries are skipped.
    heap = [(-count, pair) for pair, count in pair_counts.items()]
    heapq.heapify(heap)

    merges = []

    while BASE_VOCAB_SIZE + len(merges) < vocab_size and heap:
        negative_count, pair = heapq.heappop(heap)
        count = -negative_count

        if pair_counts.get(pair, 0) != count:
            continue

        if count < min_frequency:
            break

        new_id = BASE_VOCAB_SIZE + len(merges)
        merges.append(pair)
        changed = set()

        for index in pair_words.pop(pair, ()):
            old = words[index]
            new = _merge_pair(old, pair, new_id)

            if new == old:
                continue

            frequency = frequencies[index]

            for old_pair in zip(old, old[1:]):
                pair_counts[old_pair] -= frequency
                changed.add(old_pair)

            for new_pair in zip(new, new[1:]):
                pair_counts[new_pair] += frequency
                pair_words[new_pair].add(index)
                changed.add(new_pair)

            words[index] = new

        for changed_pair in changed:
            current = pair_counts[changed_pair]

            if current > 0:
                heapq.heappush(heap, (-current, changed_pair))
            else:
                del pair_counts[changed_pair]

    return merges


class ByteLevelBPETokenizer:
    """Deterministic byte-level BPE tokenizer.

    Satisfies ``agent.interfaces.model_components.Tokenizer``. A tokenizer
    built with no merges is a valid byte-level tokenizer with 260 tokens.
    """

    def __init__(self, merges: Iterable[Sequence[int]] = ()):
        self._merges = _validate_merges(merges)
        self._ranks = {pair: rank for rank, pair in enumerate(self._merges)}
        self._token_bytes = self._build_token_bytes()
        self._cache: dict[str, tuple[int, ...]] = {}

    def _build_token_bytes(self) -> list[bytes]:
        table = [marker.encode("utf-8") for marker in SPECIAL_TOKENS]
        table.extend(bytes([value]) for value in range(NUM_BYTE_TOKENS))

        for left, right in self._merges:
            table.append(table[left] + table[right])

        return table

    # -- vocabulary ------------------------------------------------------

    @property
    def vocab_size(self) -> int:
        return len(self._token_bytes)

    @property
    def merges(self) -> tuple[tuple[int, int], ...]:
        return self._merges

    @property
    def pad_token_id(self) -> int:
        return PAD_ID

    @property
    def bos_token_id(self) -> int:
        return BOS_ID

    @property
    def eos_token_id(self) -> int:
        return EOS_ID

    @property
    def unk_token_id(self) -> int:
        return UNK_ID

    def _validate_id(self, token_id) -> int:
        if isinstance(token_id, bool):
            raise InvalidTokenIdError("Token ids must be integers, not booleans.")

        try:
            value = operator.index(token_id)
        except TypeError:
            raise InvalidTokenIdError(
                f"Token ids must be integers, got {type(token_id).__name__}."
            ) from None

        if not 0 <= value < len(self._token_bytes):
            raise InvalidTokenIdError(
                f"Token id is outside the vocabulary (size {self.vocab_size})."
            )

        return value

    def token_bytes(self, token_id: int) -> bytes:
        """Bytes a token stands for. Special tokens return their marker text."""
        return self._token_bytes[self._validate_id(token_id)]

    # -- encoding and decoding ------------------------------------------

    def _encode_piece(self, piece: str) -> tuple[int, ...]:
        cached = self._cache.get(piece)

        if cached is not None:
            return cached

        ids = [byte + BYTE_OFFSET for byte in piece.encode("utf-8")]
        sentinel = len(self._merges)

        while len(ids) > 1 and self._ranks:
            best = min(self._ranks.get(pair, sentinel) for pair in zip(ids, ids[1:]))

            if best == sentinel:
                break

            ids = _merge_pair(ids, self._merges[best], BASE_VOCAB_SIZE + best)

        result = tuple(ids)

        if len(self._cache) >= _CACHE_LIMIT:
            self._cache.clear()

        self._cache[piece] = result
        return result

    def _encode_chunk(self, chunk: str, ids: list[int]) -> None:
        for piece in _pieces(chunk):
            ids.extend(self._encode_piece(piece))

    def encode(self, text: str, *, add_bos: bool = False,
               add_eos: bool = False) -> list[int]:
        """Encode text to token ids.

        Special-token markers inside ``text`` are ordinary text and never
        become special ids. Lone surrogates become UNK.
        """
        if not isinstance(text, str):
            raise TypeError("text must be a string.")

        ids = [BOS_ID] if add_bos else []
        position = 0

        for match in _SURROGATES.finditer(text):
            self._encode_chunk(text[position:match.start()], ids)
            ids.append(UNK_ID)
            position = match.end()

        self._encode_chunk(text[position:], ids)

        if add_eos:
            ids.append(EOS_ID)

        return ids

    def decode(self, token_ids: Sequence[int], *,
               skip_special_tokens: bool = True) -> str:
        """Decode token ids to text.

        Raises InvalidTokenIdError for any id outside the vocabulary. Byte
        sequences that are not valid UTF-8 (for example a multi-byte
        character split across generation steps) decode to U+FFFD.
        """
        if isinstance(token_ids, (str, bytes, bytearray)):
            raise InvalidTokenIdError("token_ids must be a sequence of integers.")

        output = bytearray()

        for token_id in token_ids:
            value = self._validate_id(token_id)

            if value < NUM_SPECIAL_TOKENS and skip_special_tokens:
                continue

            output += self._token_bytes[value]

        return bytes(output).decode("utf-8", errors="replace")

    # -- training ---------------------------------------------------------

    @classmethod
    def train(cls, texts: Iterable[str], vocab_size: int, *,
              min_frequency: int = 2) -> "ByteLevelBPETokenizer":
        """Learn merges from ``texts`` up to ``vocab_size`` total tokens.

        The result has at most ``vocab_size`` tokens and exactly 260 (no
        merges) when ``vocab_size`` is 260.
        """
        _check_int("vocab_size", vocab_size, BASE_VOCAB_SIZE, MAX_VOCAB_SIZE)
        _check_int("min_frequency", min_frequency, 1, None)

        if isinstance(texts, str):
            raise TypeError("texts must be an iterable of strings, not one string.")

        piece_counts = Counter()

        for text in texts:
            if not isinstance(text, str):
                raise TypeError("Every training text must be a string.")

            for chunk in _SURROGATES.split(text):
                piece_counts.update(_pieces(chunk))

        return cls(_learn_merges(piece_counts, vocab_size, min_frequency))

    # -- serialization ----------------------------------------------------

    def to_dict(self) -> dict:
        return {
            "format": FORMAT_NAME,
            "version": FORMAT_VERSION,
            "special_tokens": list(SPECIAL_TOKENS),
            "num_byte_tokens": NUM_BYTE_TOKENS,
            "vocab_size": self.vocab_size,
            "merges": [list(pair) for pair in self._merges],
        }

    @classmethod
    def from_dict(cls, data) -> "ByteLevelBPETokenizer":
        if not isinstance(data, dict):
            raise TokenizerFormatError("Tokenizer data must be a JSON object.")

        missing = _FORMAT_KEYS - set(data)

        if missing:
            raise TokenizerFormatError(
                f"Missing field(s): {', '.join(sorted(missing))}."
            )

        if set(data) - _FORMAT_KEYS:
            raise TokenizerFormatError("Unexpected field(s) in tokenizer data.")

        if data["format"] != FORMAT_NAME:
            raise TokenizerFormatError("Not a Git Code tokenizer file.")

        version = data["version"]

        if isinstance(version, bool) or not isinstance(version, int):
            raise TokenizerFormatError("version must be an integer.")

        if version != FORMAT_VERSION:
            raise TokenizerFormatError(
                f"Unsupported tokenizer format version {version}; "
                f"this build reads version {FORMAT_VERSION}."
            )

        if data["special_tokens"] != list(SPECIAL_TOKENS):
            raise TokenizerFormatError("Unexpected special tokens.")

        num_bytes = data["num_byte_tokens"]

        if (isinstance(num_bytes, bool) or not isinstance(num_bytes, int)
                or num_bytes != NUM_BYTE_TOKENS):
            raise TokenizerFormatError("num_byte_tokens must be 256.")

        if not isinstance(data["merges"], list):
            raise TokenizerFormatError("merges must be a list.")

        tokenizer = cls(data["merges"])
        declared = data["vocab_size"]

        if (isinstance(declared, bool) or not isinstance(declared, int)
                or declared != tokenizer.vocab_size):
            raise TokenizerFormatError("vocab_size does not match the merges.")

        return tokenizer

    def save(self, path) -> None:
        """Write the tokenizer as JSON, replacing ``path`` atomically."""
        path = Path(path)
        temporary = path.with_name(path.name + ".tmp")
        text = json.dumps(self.to_dict(), separators=(",", ":")) + "\n"

        try:
            with open(temporary, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(text)

            os.replace(temporary, path)
        except BaseException:
            try:
                os.unlink(temporary)
            except OSError:
                pass

            raise

    @classmethod
    def load(cls, path) -> "ByteLevelBPETokenizer":
        """Load a tokenizer file.

        Raises TokenizerFormatError for malformed content; ordinary file
        problems (missing file, permissions) raise OSError as usual.
        """
        path = Path(path)

        if path.stat().st_size > MAX_FILE_BYTES:
            raise TokenizerFormatError("Tokenizer file is too large.")

        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (ValueError, RecursionError):
            raise TokenizerFormatError(
                "Tokenizer file is not valid UTF-8 JSON."
            ) from None

        return cls.from_dict(data)

    def __repr__(self) -> str:
        return (
            f"ByteLevelBPETokenizer(vocab_size={self.vocab_size}, "
            f"merges={len(self._merges)})"
        )
