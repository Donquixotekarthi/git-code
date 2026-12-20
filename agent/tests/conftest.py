import pytest

from agent.tokenizer.byte_bpe import ByteLevelBPETokenizer

PYTHON_SAMPLE = '''import json
from dataclasses import dataclass


@dataclass
class Task:
    task_id: str
    request: str

    def to_json(self) -> str:
        return json.dumps({"task_id": self.task_id, "request": self.request})


def main():
    for index in range(3):
        print(f"Task {index}: {Task(str(index), 'hi').to_json()}")


if __name__ == "__main__":
    main()
'''

KOTLIN_SAMPLE = '''package com.gitcode.app

import kotlinx.coroutines.flow.MutableStateFlow

data class TaskState(val id: String, val done: Boolean = false)

class TaskViewModel : ViewModel() {
    private val _tasks = MutableStateFlow<List<TaskState>>(emptyList())

    fun add(id: String) {
        _tasks.value = _tasks.value + TaskState(id)
    }
}
'''

JSON_SAMPLE = '{"tasks": [{"id": 1, "ok": true, "tags": ["a", "b"]}], "n": null}\n'

SHELL_SAMPLE = '''#!/bin/sh
set -eu
for f in *.py; do
    python -m pytest "$f" -q || echo "failed: $f" >&2
done
'''

HTML_SAMPLE = '<div class="box"><p>Hello &amp; welcome</p></div>\n'

C_SAMPLE = 'int main(void) {\n\tprintf("%d\\n", 42);\n\treturn 0;\n}\n'

CODE_SAMPLES = {
    "python": PYTHON_SAMPLE,
    "kotlin": KOTLIN_SAMPLE,
    "json": JSON_SAMPLE,
    "shell": SHELL_SAMPLE,
    "html": HTML_SAMPLE,
    "c": C_SAMPLE,
}

TEXT_SAMPLES = {
    "english": "The quick brown fox jumps over the lazy dog.",
    "hindi": "नमस्ते दुनिया, आप कैसे हैं?",
    "tamil": "வணக்கம் உலகம்",
    "chinese": "你好，世界！今天天气很好。",
    "japanese": "こんにちは世界、ありがとう",
    "korean": "안녕하세요 세계",
    "arabic": "مرحبا بالعالم",
    "russian": "Привет, мир! Как дела?",
    "greek": "Γειά σου Κόσμε",
    "emoji": "Ship it 🚀 😀 🇮🇳 👨\u200d👩\u200d👧\u200d👦",
    "combining": "e\u0301 a\u0308 n\u0303",
    "mixed": "def héllo(): print('日本語 and العربية 🚀')",
    "markers_as_text": "<|pad|> <|bos|> <|eos|> <|unk|>",
}

WHITESPACE_SAMPLES = [
    " ",
    "\n",
    "\t",
    "   ",
    "\n\n\n",
    "\r\n",
    "line one\r\nline two\r\n\r\n",
    "trailing spaces   \nnext",
    "    indented\n        more\n\tmixed\n",
    "\u00a0non-breaking\u2003em space\u3000ideographic",
    "nul\x00char and bell\x07",
    "  leading and trailing  ",
]

_cache = {}


@pytest.fixture
def code_samples():
    return dict(CODE_SAMPLES)


@pytest.fixture
def text_samples():
    return dict(TEXT_SAMPLES)


@pytest.fixture
def whitespace_samples():
    return list(WHITESPACE_SAMPLES)


@pytest.fixture
def all_samples():
    return (
        list(CODE_SAMPLES.values())
        + list(TEXT_SAMPLES.values())
        + list(WHITESPACE_SAMPLES)
    )


@pytest.fixture
def trained_tokenizer():
    if "trained" not in _cache:
        corpus = (
            list(CODE_SAMPLES.values()) + list(TEXT_SAMPLES.values())
        ) * 3
        _cache["trained"] = ByteLevelBPETokenizer.train(corpus, vocab_size=600)

    return _cache["trained"]
