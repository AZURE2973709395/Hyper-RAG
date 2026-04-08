from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Dict, Iterator, Optional


_UNSET = object()
_run_id_var: ContextVar[Optional[str]] = ContextVar("experiment_run_id", default=None)
_stage_id_var: ContextVar[Optional[str]] = ContextVar("experiment_stage_id", default=None)


def get_logging_context() -> Dict[str, Optional[str]]:
    return {
        "run_id": _run_id_var.get(),
        "stage_id": _stage_id_var.get(),
    }


def set_logging_context(*, run_id=_UNSET, stage_id=_UNSET) -> Dict[str, Token]:
    tokens: Dict[str, Token] = {}
    if run_id is not _UNSET:
        tokens["run_id"] = _run_id_var.set(run_id)
    if stage_id is not _UNSET:
        tokens["stage_id"] = _stage_id_var.set(stage_id)
    return tokens


def reset_logging_context(tokens: Dict[str, Token]):
    stage_token = tokens.get("stage_id")
    if stage_token is not None:
        _stage_id_var.reset(stage_token)

    run_token = tokens.get("run_id")
    if run_token is not None:
        _run_id_var.reset(run_token)


@contextmanager
def scoped_logging_context(*, run_id=_UNSET, stage_id=_UNSET) -> Iterator[None]:
    tokens = set_logging_context(run_id=run_id, stage_id=stage_id)
    try:
        yield
    finally:
        reset_logging_context(tokens)
