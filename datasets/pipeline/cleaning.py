"""Conservative, auditable text normalization; raw bytes remain untouched."""
from __future__ import annotations
import unicodedata
from .models import PipelineRecord, Stage, add_event

class CleaningPolicy:
    def __init__(self,unicode_form="NFC",normalize_newlines=True,trim_trailing_whitespace=True,collapse_excess_blank_lines=1):
        if unicode_form not in {"NFC","NFKC","none"}: raise ValueError("unicode_form must be NFC, NFKC, or none")
        if isinstance(collapse_excess_blank_lines,bool) or not isinstance(collapse_excess_blank_lines,int) or collapse_excess_blank_lines<1: raise ValueError("collapse_excess_blank_lines must be positive")
        self.unicode_form=unicode_form; self.normalize_newlines=bool(normalize_newlines); self.trim_trailing_whitespace=bool(trim_trailing_whitespace); self.collapse_excess_blank_lines=collapse_excess_blank_lines

def clean_record(record,policy=None):
    p=policy or CleaningPolicy(); text=record.content; changes=[]
    if record.content_type == "source_code":
        # Whitespace and Unicode normalization can alter source semantics, including
        # indentation and multiline string literals. Preserve code byte-for-byte.
        return add_event(record,Stage.CLEANED,("source_code_preserved_without_rewrite",))
    if p.normalize_newlines:
        new=text.replace("\r\n","\n").replace("\r","\n")
        if new!=text: changes.append("normalized_newlines")
        text=new
    if p.unicode_form!="none":
        new=unicodedata.normalize(p.unicode_form,text)
        if new!=text: changes.append("unicode_"+p.unicode_form.lower())
        text=new
    if p.trim_trailing_whitespace:
        lines=[line.rstrip(" \t") for line in text.split("\n")]
        new="\n".join(lines)
        if new!=text: changes.append("trimmed_line_trailing_whitespace")
        text=new
    limit=p.collapse_excess_blank_lines
    lines=text.split("\n"); out=[]; blanks=0
    for line in lines:
        if not line.strip():
            blanks+=1
            if blanks<=limit: out.append("")
        else: blanks=0; out.append(line)
    new="\n".join(out)
    if new!=text: changes.append("collapsed_blank_lines")
    text=new
    if not text.strip(): raise ValueError("cleaning produced empty content")
    from dataclasses import replace
    cleaned=replace(record,content=text,content_sha256="",stage_history=record.stage_history)
    return add_event(cleaned,Stage.CLEANED,tuple(changes) or ("no_changes",))
