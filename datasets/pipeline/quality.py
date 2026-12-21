"""Deterministic heuristic quality and credential screening (not a security guarantee)."""
from __future__ import annotations
from dataclasses import dataclass
import re
from .models import PipelineRecord, QualityState, Stage, add_event

_PATTERNS=(
 ("private_key_header",re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----")),
 ("github_token_like",re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
 ("aws_access_key_like",re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
 ("generic_secret_assignment",re.compile(r"(?i)\b(?:api[_-]?key|access[_-]?token|client[_-]?secret|password)\s*[:=]\s*['\"]?[^\s'\"]{12,}")),
)
_PII_PATTERNS=(
 ("email_like_personal_data",re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b",re.I)),
 ("phone_like_personal_data",re.compile(r"(?<!\w)(?:\+?\d[\d .()\-]{7,}\d)(?!\w)")),
)
@dataclass(frozen=True,slots=True)
class QualityPolicy:
    min_characters:int=20
    max_characters:int=2_000_000
    min_alphanumeric_ratio:float=0.05
    max_repeated_line_ratio:float=0.80
    quarantine_on_secret_match:bool=True
    scan_possible_personal_data:bool=True
    def __post_init__(self):
        if any(isinstance(v,bool) or not isinstance(v,int) for v in (self.min_characters,self.max_characters)): raise ValueError("character bounds must be integers")
        if not 1<=self.min_characters<=self.max_characters: raise ValueError("invalid character bounds")
        if any(isinstance(v,bool) or not isinstance(v,(int,float)) for v in (self.min_alphanumeric_ratio,self.max_repeated_line_ratio)): raise ValueError("quality ratios must be numeric")
        if not 0<=self.min_alphanumeric_ratio<=1 or not 0<=self.max_repeated_line_ratio<=1: raise ValueError("quality ratios must be between 0 and 1")
        if not isinstance(self.quarantine_on_secret_match,bool) or not isinstance(self.scan_possible_personal_data,bool): raise ValueError("quality scan flags must be boolean")

def assess_quality(record,policy=None):
    p=policy or QualityPolicy(); text=record.content; reasons=[]; flags=[]
    if len(text)<p.min_characters: reasons.append("content_too_short")
    if len(text)>p.max_characters: reasons.append("content_too_large")
    visible=[c for c in text if not c.isspace()]
    ratio=(sum(c.isalnum() for c in visible)/len(visible)) if visible else 0.0
    if ratio<p.min_alphanumeric_ratio: reasons.append("low_alphanumeric_ratio")
    lines=[x for x in text.splitlines() if x.strip()]
    repeated=(len(lines)-len(set(lines)))/len(lines) if lines else 1.0
    if repeated>p.max_repeated_line_ratio: reasons.append("excessive_repeated_lines")
    for label,pattern in _PATTERNS:
        if pattern.search(text): flags.append(label)
    if flags: reasons.append("possible_secret_material_detected")
    pii_flags=[]
    if p.scan_possible_personal_data:
        for label,pattern in _PII_PATTERNS:
            if pattern.search(text): pii_flags.append(label)
        if pii_flags: reasons.append("possible_personal_data_detected")
        flags.extend(pii_flags)
    score=max(0.0,min(1.0,0.45*min(1.0,len(text)/max(p.min_characters,1))+0.30*min(1.0,ratio/0.5)+0.25*(1-repeated)))
    state=QualityState.QUARANTINED if ((any(x in flags for x,_ in _PATTERNS) and p.quarantine_on_secret_match) or pii_flags) else (QualityState.REJECTED if reasons else QualityState.PASSED)
    from dataclasses import replace
    result=replace(record,quality_state=state,quality_score=round(score,6),quality_reasons=tuple(sorted(reasons+flags)))
    return add_event(result,Stage.QUALITY,(f"state={state.value}",f"score={score:.6f}",*sorted(reasons+flags)))
