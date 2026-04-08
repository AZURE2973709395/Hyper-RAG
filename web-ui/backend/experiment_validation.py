from pathlib import Path


EXPERIMENT_ALLOWED_FILE_TYPES = {
    "jsonl": {".jsonl"},
    "txt": {".txt"},
    "md": {".md"},
    "mixed": {".jsonl", ".txt", ".md"},
}


def ensure_supported_source_type(source_type: str):
    if source_type not in EXPERIMENT_ALLOWED_FILE_TYPES:
        raise ValueError(
            f"Unsupported source_type '{source_type}'. "
            f"V1 only supports: {', '.join(EXPERIMENT_ALLOWED_FILE_TYPES.keys())}"
        )


def ensure_supported_filename(source_type: str, filename: str) -> str:
    allowed_suffixes = EXPERIMENT_ALLOWED_FILE_TYPES.get(source_type)
    if allowed_suffixes is None:
        raise ValueError(f"Unsupported dataset source type: {source_type}")

    suffix = Path(filename).suffix.lower()
    if suffix not in allowed_suffixes:
        readable_allowed = ", ".join(sorted(allowed_suffixes))
        raise ValueError(
            f"File '{filename}' is not supported for source_type '{source_type}'. "
            f"Allowed suffixes: {readable_allowed}"
        )
    return suffix
