from __future__ import annotations

import difflib
import hashlib
from pathlib import Path

from langchain_core.output_parsers import PydanticOutputParser

from .engine import _extract_json_object, _extract_text, _load_rules, _number_lines
from .llm import get_llm
from .prompts import LANGUAGE_INSTRUCTIONS, SYSTEM_PROMPT_FIX, USER_PROMPT_FIX
from .providers import CODE_EXTENSIONS, MAX_FILE_SIZE, language_for
from .schemas import ApplyFixRequest, ApplyFixResult, FixGenerationResult, FixProposal, FixProposalRequest


def _resolve_target(root: Path, rel_file: str) -> Path:
    if Path(rel_file).is_absolute():
        raise ValueError("File path must be relative to root")
    target = (root / rel_file).resolve()
    if not target.is_file():
        raise ValueError(f"File not found: {rel_file}")
    if root not in target.parents and target != root:
        raise ValueError("Target file must stay inside root")
    return target


def _hash_text(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _other_comments_text(req: FixProposalRequest) -> str:
    others = []
    for c in req.file_comments:
        if c.line == req.comment.line and c.message == req.comment.message:
            continue
        others.append(f"- L{c.line} [{c.severity}/{c.category}] {c.message}")
    return "\n".join(others) if others else "- none"


def propose_fix(req: FixProposalRequest) -> FixProposal:
    root = Path(req.root).resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")

    target = _resolve_target(root, req.file)
    if target.suffix.lower() not in CODE_EXTENSIONS:
        raise ValueError("Unsupported file type")
    if target.stat().st_size > MAX_FILE_SIZE:
        raise ValueError("File is too large for one-click fix MVP")

    original = target.read_text(encoding="utf-8", errors="strict")
    parser = PydanticOutputParser(pydantic_object=FixGenerationResult)
    rules = _load_rules(Path(req.rules_path) if req.rules_path else None)
    llm = get_llm(model=req.model, api_key=req.api_key, api_base=req.api_base)
    system_msg = SYSTEM_PROMPT_FIX.format(
        rules=rules,
        language_instruction=LANGUAGE_INSTRUCTIONS.get(req.language, LANGUAGE_INSTRUCTIONS["zh"]),
    )
    user_msg = USER_PROMPT_FIX.format(
        file_path=req.file,
        language=language_for(target.suffix),
        line=req.comment.line,
        severity=req.comment.severity,
        category=req.comment.category,
        message=req.comment.message,
        suggested_fix=req.comment.suggested_fix or "none",
        other_comments=_other_comments_text(req),
        numbered_content=_number_lines(original),
        format_instructions=parser.get_format_instructions(),
    )
    response = llm.invoke([("system", system_msg), ("user", user_msg)])
    result = parser.parse(_extract_json_object(_extract_text(response.content)))

    unified_diff = "\n".join(
        difflib.unified_diff(
            original.splitlines(),
            result.updated_content.splitlines(),
            fromfile=f"a/{req.file}",
            tofile=f"b/{req.file}",
            lineterm="",
        )
    )
    return FixProposal(
        file=req.file,
        line=req.comment.line,
        summary=result.summary,
        unified_diff=unified_diff,
        base_sha256=_hash_text(original),
        updated_content=result.updated_content,
    )


def apply_fix(req: ApplyFixRequest) -> ApplyFixResult:
    root = Path(req.root).resolve()
    if not root.is_dir():
        raise ValueError(f"Not a directory: {root}")

    target = _resolve_target(root, req.file)
    current = target.read_text(encoding="utf-8", errors="strict")
    if _hash_text(current) != req.base_sha256:
        raise ValueError("File changed since fix proposal was generated")

    target.write_text(req.updated_content, encoding="utf-8")
    return ApplyFixResult(ok=True, file=req.file)
