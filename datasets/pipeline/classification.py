"""Deterministic language/content classification with explicit unknown outcomes."""
from __future__ import annotations
from dataclasses import replace
from pathlib import PurePosixPath
import re
from .models import Stage, add_event

_EXT={".py":"python",".pyi":"python",".js":"javascript",".jsx":"javascript",".ts":"typescript",".tsx":"typescript",".java":"java",".kt":"kotlin",".kts":"kotlin",".c":"c",".h":"c",".cpp":"cpp",".cc":"cpp",".rs":"rust",".go":"go",".rb":"ruby",".php":"php",".swift":"swift",".sh":"shell",".sql":"sql",".html":"html",".css":"css",".json":"json",".yaml":"yaml",".yml":"yaml",".md":"markdown",".rst":"restructuredtext"}
_KEYWORDS={"python":("def ","import ","class ","print("),"javascript":("function ","const ","let ","=>"),"java":("public class ","System.out.","package "),"rust":("fn ","let mut ","use std::"),"go":("package main","func ","fmt.")}

def classify_record(record,*,path=None):
    ext=PurePosixPath(path).suffix.lower() if path else ""; language=None; content_type=record.content_type
    if ext in _EXT:
        language=_EXT[ext]
        content_type="source_code" if language not in {"html","css","json","yaml","markdown","restructuredtext"} else ("structured_data" if language in {"json","yaml"} else "documentation")
    else:
        sample=record.content[:10000]
        for lang,markers in _KEYWORDS.items():
            if sum(m in sample for m in markers)>=2: language=lang; content_type="source_code"; break
        if language is None:
            stripped=sample.lstrip()
            if stripped.startswith(("{","[")):
                try: import json; json.loads(sample); content_type="structured_data"; language="json"
                except Exception: pass
    # Language identification is deliberately conservative; no model-based claim is made.
    # Do not infer a natural language from ASCII-only text; source metadata or a
    # separately evaluated language detector must supply a defensible language tag.
    natural=record.language
    result=replace(record,content_type=content_type,programming_language=language,language=natural)
    return add_event(result,Stage.CLASSIFIED,(f"content_type={content_type}",f"programming_language={language or 'unknown'}",f"language={natural or 'unknown'}"))
