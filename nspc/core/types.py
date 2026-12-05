# -*- coding: utf-8 -*-
"""
nspc/core/types.py
=====================================================================
Lightweight structural typing definitions for NSPC pipeline records.
"""
from typing import Any, Dict, List, Literal, Optional, TypedDict


PauseKind = Literal["none", "short", "long"]


class ClrExplanation(TypedDict, total=False):
    surface: str
    registered: bool
    prev: Optional[str]
    nxt: Optional[str]
    window: Optional[List[str]]
    selected: str
    meaning: str
    branch: str
    evidence: str


class WordRecord(TypedDict, total=False):
    sentence_id: int
    token_index: int
    text: str
    tokens: List[str]
    phones: str
    ipa: str
    branch: Optional[str]
    retain: bool
    source: str
    tags: Dict[str, Any]
    prev: Optional[str]
    nxt: Optional[str]
    window: List[str]
    punct_after: str
    pause: PauseKind
    clr: Optional[ClrExplanation]
    trace: List[str]
