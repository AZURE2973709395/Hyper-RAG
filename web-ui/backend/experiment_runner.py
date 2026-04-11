import asyncio
import inspect
import json
import logging
import math
import re
import shutil
import uuid
from collections import Counter
from copy import deepcopy
from itertools import combinations
from datetime import datetime
from pathlib import Path
from typing import Any, Awaitable, Callable, Dict, List, Optional

from hyperrag import HyperRAG, QueryParam
from hyperrag.utils import EmbeddingFunc

from experiment_dataset_adapter import (
    compute_answer_match_metrics,
    normalize_answer_text,
    normalize_jsonl_item,
)
from experiment_store import ExperimentStore
from logging_context import scoped_logging_context

logger = logging.getLogger(__name__)


QUESTION_PROMPTS = {
    1: """
You are a professional teacher, and you are now asked to design a question that meets the requirements based on the reference.
################
Reference:
Given the following fragment of a data set:
{context}
################
Requirements:
1. This question should be of the question-and-answer (QA) type, and no answer is required.
2. This question mainly tests the details of the information and knowledge in the reference. Avoid general and macro question.
3. The question must not include any conjunctions such as "specifically", "particularly", "and", "or", "and how", "and what" or similar phrases that imply additional inquiries.
4. The question must focus on a single aspect or detail from the reference, avoiding the combination of multiple inquiries.
5. Please design question from the professional perspective and domain factors covered by the reference.
6. This question need to be meaningful and difficult, avoiding overly simplistic inquiries.
7. This question should be based on the complete context, so that the respondent knows what you are asking and doesn't get confused.
8. State the question directly in a single sentence, without statements like "How in this reference?" or "What about this data set?" or "as described in the reference."
################
Output the content of question in the following structure:
{{
    "Question": [question description]
}}
""",
    2: """
You are a professional teacher, and your task is to design a single question that contains two interconnected sub-questions, demonstrating a progressive relationship based on the reference.
################
Reference:
Given the following fragment of a data set:
{context}
################
Requirements:
1. This question should be of the question-and-answer (QA) type, and no answer is required.
2. The question must include two sub-questions connected by transitional phrases such as "and" or "specifically," indicating progression.
3. Focus on testing the details of the information and knowledge in the reference. Avoid general and macro questions.
4. Design the question from a professional perspective, considering the domain factors covered by the reference.
5. Ensure the question is meaningful and challenging, avoiding trivial inquiries.
6. The question should be based on the complete context, ensuring clarity for the respondent.
7. State the question directly in a single sentence, without introductory phrases like "How in this reference?" or "What about this data set?".
################
Output the content of the question in the following structure:
{{
    "Question": [question description]
}}
""",
    3: """
You are a professional teacher, and your task is to design a single question that contains three interconnected sub-questions, demonstrating a progressive relationship based on the reference.
################
Reference:
Given the following fragment of a data set:
{context}
################
Requirements:
1. This question should be of the question-and-answer (QA) type, and no answer is required.
2. The question must include three sub-questions connected by transitional phrases such as "and" or "specifically," indicating progression.
3. Focus on testing the details of the information and knowledge in the reference. Avoid general and macro questions.
4. Design the question from a professional perspective, considering the domain factors covered by the reference.
5. Ensure the question is meaningful and challenging, avoiding trivial inquiries.
6. The question should be based on the complete context, ensuring clarity for the respondent.
7. State the question directly in a single sentence, without introductory phrases like "How in this reference?" or "What about this data set?".
################
Output the content of the question in the following structure:
{{
    "Question": [question description]
}}
""",
}

SCORING_CRITERIA = [
    "Comprehensiveness",
    "Diversity",
    "Empowerment",
    "Logical",
    "Readability",
]

SELECTION_CRITERIA = [
    "Comprehensiveness",
    "Empowerment",
    "Accuracy",
    "Relevance",
    "Coherence",
    "Clarity",
    "Logical",
    "Flexibility",
]

SCORING_PROMPT = """
You are an evaluator for RAG experiment answers.

Please score the answer using the reference document and the question.
Score each criterion from 0 to 100, and provide a short explanation and a level from 1 to 5.

Criteria:
- Comprehensiveness
- Diversity
- Empowerment
- Logical
- Readability

Question:
{question}

Reference:
{reference}

Answer:
{answer}

Return valid JSON only in this shape:
{{
  "Comprehensiveness": {{"Explanation": "...", "Level": 1, "Score": 0}},
  "Diversity": {{"Explanation": "...", "Level": 1, "Score": 0}},
  "Empowerment": {{"Explanation": "...", "Level": 1, "Score": 0}},
  "Logical": {{"Explanation": "...", "Level": 1, "Score": 0}},
  "Readability": {{"Explanation": "...", "Level": 1, "Score": 0}}
}}
"""

SELECTION_PROMPT = """
You are an evaluator comparing two RAG answers for the same question.

Please decide which answer is better for each criterion, and provide a short explanation.
The winner must be exactly one of: "Answer 1", "Answer 2", or "Tie".

Criteria:
- Comprehensiveness
- Empowerment
- Accuracy
- Relevance
- Coherence
- Clarity
- Logical
- Flexibility

Question:
{question}

Answer 1:
{answer_a}

Answer 2:
{answer_b}

Return valid JSON only in this shape:
{{
  "Comprehensiveness": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Empowerment": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Accuracy": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Relevance": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Coherence": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Clarity": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Logical": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Flexibility": {{"Winner": "Answer 1", "Explanation": "..."}},
  "Overall Winner": "Answer 1"
}}
"""


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _elapsed_ms(started_at: Optional[str]) -> int:
    if not started_at:
        return 0
    try:
        started = datetime.fromisoformat(started_at)
    except ValueError:
        return 0
    return max(int((datetime.now().astimezone() - started).total_seconds() * 1000), 0)


def _read_json(path: Path, default: Any = None) -> Any:
    if not path.exists():
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(path: Path, data: Any):
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)


def _is_content_moderation_error(error: Exception) -> bool:
    message = str(error).lower()
    return "data_inspection_failed" in message or "inappropriate content" in message


def _context_preview(text: str, limit: int = 180) -> str:
    normalized = re.sub(r"\s+", " ", str(text or "")).strip()
    if len(normalized) <= limit:
        return normalized
    return normalized[:limit] + "..."


def _record_criterion_scores(record: Dict[str, Any]) -> Dict[str, int]:
    scores: Dict[str, int] = {}
    criteria = record.get("criteria", {})
    if not isinstance(criteria, dict):
        return scores
    for criterion, payload in criteria.items():
        if isinstance(payload, dict):
            scores[str(criterion)] = _coerce_int(payload.get("score"), default=0, minimum=0, maximum=100)
    return scores


def _normalize_prompt_bundle(payload: Any) -> Dict[str, str]:
    if not isinstance(payload, dict):
        return {}
    normalized = {}
    for key, value in payload.items():
        key_str = str(key).strip()
        if not key_str:
            continue
        value_str = str(value or "")
        if value_str:
            normalized[key_str] = value_str
    return normalized


def _normalize_source_binding(payload: Any) -> Dict[str, Any]:
    if not isinstance(payload, dict):
        return {}
    normalized: Dict[str, Any] = {}
    prompt_profile = payload.get("prompt_profile")
    if isinstance(prompt_profile, dict):
        binding = {
            "id": str(prompt_profile.get("id") or "").strip(),
            "name": str(prompt_profile.get("name") or "").strip(),
            "version": str(prompt_profile.get("version") or "").strip(),
            "target_family": str(prompt_profile.get("target_family") or "").strip(),
        }
        binding = {key: value for key, value in binding.items() if value}
        if binding:
            normalized["prompt_profile"] = binding
    return normalized


def _extract_json_payload(raw_text: str) -> Dict[str, Any]:
    if not raw_text:
        return {}

    cleaned = raw_text.strip()
    if cleaned.startswith("```"):
        cleaned = re.sub(r"^```(?:json)?\s*", "", cleaned)
        cleaned = re.sub(r"\s*```$", "", cleaned)

    try:
        payload = json.loads(cleaned)
        return payload if isinstance(payload, dict) else {}
    except json.JSONDecodeError:
        pass

    match = re.search(r"\{.*\}", cleaned, flags=re.DOTALL)
    if not match:
        return {}

    try:
        payload = json.loads(match.group(0))
        return payload if isinstance(payload, dict) else {}
    except json.JSONDecodeError:
        return {}


def _coerce_int(value: Any, *, default: int = 0, minimum: Optional[int] = None, maximum: Optional[int] = None) -> int:
    if isinstance(value, (int, float)):
        number = int(round(value))
    else:
        match = re.search(r"-?\d+(?:\.\d+)?", str(value or ""))
        if not match:
            return default
        number = int(float(match.group(0)))

    if minimum is not None:
        number = max(number, minimum)
    if maximum is not None:
        number = min(number, maximum)
    return number


def _coerce_float(
    value: Any,
    *,
    default: float = 0.0,
    minimum: Optional[float] = None,
    maximum: Optional[float] = None,
) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return default

    if minimum is not None:
        number = max(number, minimum)
    if maximum is not None:
        number = min(number, maximum)
    return number


def _coerce_bool(value: Any, *, default: bool = False) -> bool:
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    if isinstance(value, (int, float)):
        return bool(value)
    normalized = str(value).strip().lower()
    if normalized in {"1", "true", "yes", "y", "on"}:
        return True
    if normalized in {"0", "false", "no", "n", "off"}:
        return False
    return default


def _deep_merge_dict(base: Dict[str, Any], override: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    result = deepcopy(base)
    if not isinstance(override, dict):
        return result
    for key, value in override.items():
        if isinstance(result.get(key), dict) and isinstance(value, dict):
            result[key] = _deep_merge_dict(result[key], value)
        else:
            result[key] = deepcopy(value)
    return result


def _answer_to_text(result: Any) -> str:
    if isinstance(result, dict):
        for key in ("response", "answer", "content", "result"):
            value = result.get(key)
            if value:
                return str(value)
        return json.dumps(result, ensure_ascii=False)
    if result is None:
        return ""
    return str(result)


def _result_collection_stats(entries: List[Dict[str, Any]]) -> Dict[str, Any]:
    if not entries:
        return {
            "response_count": 0,
            "avg_answer_length": 0.0,
            "avg_entity_count": 0.0,
            "avg_hyperedge_count": 0.0,
            "avg_text_unit_count": 0.0,
            "avg_context_char_count": 0.0,
            "avg_context_redundancy_ratio": 0.0,
            "avg_evidence_density": 0.0,
            "avg_answer_context_ratio": 0.0,
        }

    answer_lengths: List[int] = []
    entity_counts: List[int] = []
    hyperedge_counts: List[int] = []
    text_unit_counts: List[int] = []
    context_char_counts: List[int] = []
    context_redundancy_ratios: List[float] = []
    evidence_density_scores: List[float] = []
    answer_context_ratios: List[float] = []

    for entry in entries:
        result = entry.get("result")
        answer_length = len(_answer_to_text(result))
        answer_lengths.append(answer_length)
        if isinstance(result, dict):
            entity_count = len(result.get("entities") or [])
            hyperedge_count = len(result.get("hyperedges") or [])
            text_units = result.get("text_units") or []
            text_unit_count = len(text_units)

            entity_counts.append(entity_count)
            hyperedge_counts.append(hyperedge_count)
            text_unit_counts.append(text_unit_count)

            normalized_text_units = []
            context_char_count = 0
            for text_unit in text_units:
                content = ""
                if isinstance(text_unit, dict):
                    content = str(text_unit.get("content") or "")
                elif text_unit is not None:
                    content = str(text_unit)
                context_char_count += len(content)
                normalized = normalize_answer_text(content)
                if normalized:
                    normalized_text_units.append(normalized)

            duplicate_count = len(normalized_text_units) - len(set(normalized_text_units))
            context_char_counts.append(context_char_count)
            context_redundancy_ratios.append(
                duplicate_count / text_unit_count if text_unit_count else 0.0
            )
            evidence_density_scores.append(
                (entity_count + hyperedge_count) / max(text_unit_count, 1)
            )
            answer_context_ratios.append(
                answer_length / max(context_char_count, 1) if context_char_count else 0.0
            )
        else:
            entity_counts.append(0)
            hyperedge_counts.append(0)
            text_unit_counts.append(0)
            context_char_counts.append(0)
            context_redundancy_ratios.append(0.0)
            evidence_density_scores.append(0.0)
            answer_context_ratios.append(0.0)

    count = len(entries)
    return {
        "response_count": count,
        "avg_answer_length": round(sum(answer_lengths) / count, 2),
        "avg_entity_count": round(sum(entity_counts) / count, 2),
        "avg_hyperedge_count": round(sum(hyperedge_counts) / count, 2),
        "avg_text_unit_count": round(sum(text_unit_counts) / count, 2),
        "avg_context_char_count": round(sum(context_char_counts) / count, 2),
        "avg_context_redundancy_ratio": round(sum(context_redundancy_ratios) / count, 4),
        "avg_evidence_density": round(sum(evidence_density_scores) / count, 4),
        "avg_answer_context_ratio": round(sum(answer_context_ratios) / count, 4),
    }


SUPPORT_MATCH_THRESHOLD = 0.35
KEY_EVIDENCE_HIGH_MATCH_THRESHOLD = 0.75
KEY_EVIDENCE_NDCG_K = 5
KEY_EVIDENCE_RECALL_AT_KS = (2, 5)
RESULT_SNAPSHOT_STAGE_IDS = (
    "06_answer_generation",
    "07_scoring_evaluation",
    "08_selection_evaluation",
    "09_result_summary",
)
RESULT_SNAPSHOT_ARTIFACT_PATTERNS = {
    "06_answer_generation": re.compile(r"^06_responses_.+\.json$"),
    "07_scoring_evaluation": re.compile(r"^07_scoring(?:_.+)?\.json$"),
    "08_selection_evaluation": re.compile(r"^08_selection_(?:results|summary)\.json$"),
    "09_result_summary": re.compile(r"^09_run_summary\.json$"),
}
RERANK_SIGNIFICANT_STOPWORDS = {
    "a",
    "an",
    "and",
    "are",
    "as",
    "at",
    "be",
    "by",
    "for",
    "from",
    "how",
    "in",
    "is",
    "it",
    "of",
    "on",
    "or",
    "that",
    "the",
    "to",
    "was",
    "what",
    "when",
    "where",
    "which",
    "who",
    "whom",
    "why",
    "with",
}


def _normalize_tokens(text: Any) -> List[str]:
    normalized = normalize_answer_text(text)
    return [token for token in normalized.split() if token]


def _safe_harmonic_mean(precision: float, recall: float) -> float:
    if precision <= 0 or recall <= 0:
        return 0.0
    return 2 * precision * recall / (precision + recall)


def _best_match_score(text: Any, candidates: List[str]) -> float:
    if not candidates:
        return 0.0
    return max(
        compute_answer_match_metrics(text, [candidate])["token_f1"]
        for candidate in candidates
    )


def _dcg_at_k(relevances: List[float], k: int) -> float:
    score = 0.0
    for index, relevance in enumerate(relevances[:k], start=1):
        score += (2**relevance - 1) / math.log2(index + 1)
    return score


def _split_reference_segments(reference: Any) -> List[str]:
    text = str(reference or "").strip()
    if not text:
        return []
    parts = [part.strip() for part in re.split(r"\n\s*\n|\n", text) if part.strip()]
    return parts or [text]


def _query_term_weights(tokens: List[str]) -> Dict[str, float]:
    weights: Dict[str, float] = {}
    for token in tokens:
        if not token:
            continue
        weight = 1.0
        if len(token) >= 8:
            weight += 0.35
        if token.isdigit():
            weight += 0.15
        weights[token] = max(weights.get(token, 0.0), weight)
    return weights


def _significant_terms(text: Any) -> List[str]:
    return [
        token
        for token in _normalize_tokens(text)
        if len(token) >= 2 and token not in RERANK_SIGNIFICANT_STOPWORDS
    ]


def _weighted_overlap_ratio(source_weights: Dict[str, float], candidate_tokens: List[str]) -> float:
    if not source_weights:
        return 0.0
    candidate_set = set(candidate_tokens)
    matched_weight = sum(weight for token, weight in source_weights.items() if token in candidate_set)
    total_weight = sum(source_weights.values())
    if total_weight <= 0:
        return 0.0
    return matched_weight / total_weight


def _rank_signal_score(rank: Any, *, baseline: int = 10) -> float:
    try:
        rank_value = int(rank)
    except (TypeError, ValueError):
        return 0.0
    if rank_value <= 0:
        return 0.0
    return max(0.0, 1.0 - (rank_value - 1) / max(baseline, 1))


def _extract_query_components(query: Any) -> List[str]:
    text = str(query or "").strip()
    if not text:
        return []
    if "[[CQS]]" not in text:
        parts = [part.strip() for part in re.split(r"\?\s+|\n+", text) if part.strip()]
        return parts or [text]

    parts = re.findall(r"\[\[CQS\]\]\s*\d+\s*\[\[CQE\]\]\s*(.*?)(?=(?:\[\[CQS\]\]\s*\d+\s*\[\[CQE\]\])|$)", text)
    cleaned_parts = []
    for part in parts:
        cleaned = re.sub(r"\[\[(?:CQS|CQE|RQS|RQE)\]\]\s*\d*", " ", part)
        cleaned = cleaned.replace("[SEP]", " ")
        cleaned = re.sub(r"\s+", " ", cleaned).strip()
        if cleaned:
            cleaned_parts.append(cleaned)
    return cleaned_parts or [re.sub(r"\s+", " ", text.replace("[SEP]", " ")).strip()]


def _flatten_text_list(values: List[Any]) -> List[str]:
    flattened: List[str] = []
    for value in values:
        if isinstance(value, (list, tuple, set)):
            flattened.extend(_flatten_text_list(list(value)))
        else:
            text = str(value or "").strip()
            if text:
                flattened.append(text)
    return flattened


def _entity_evidence_corpus(entity: Dict[str, Any]) -> str:
    return " ".join(
        _flatten_text_list(
            [
                entity.get("entity_name"),
                entity.get("entity_type"),
                entity.get("description"),
                entity.get("additional_properties"),
            ]
        )
    )


def _hyperedge_evidence_corpus(hyperedge: Dict[str, Any]) -> str:
    return " ".join(
        _flatten_text_list(
            [
                hyperedge.get("entity_set"),
                hyperedge.get("description"),
                hyperedge.get("keywords"),
            ]
        )
    )


def _text_unit_evidence_corpus(text_unit: Dict[str, Any]) -> str:
    return " ".join(_flatten_text_list([text_unit.get("content")]))


def _token_overlap_ratio(left_tokens: List[str], right_tokens: List[str]) -> float:
    if not left_tokens or not right_tokens:
        return 0.0
    left_counter = Counter(left_tokens)
    right_counter = Counter(right_tokens)
    overlap = sum(min(left_counter[token], right_counter[token]) for token in left_counter)
    denom = max(sum(left_counter.values()), sum(right_counter.values()), 1)
    return overlap / denom


def _extract_result_evidence(result: Any) -> Dict[str, Any]:
    if not isinstance(result, dict):
        return {
            "entity_corpus": "",
            "relation_corpus": "",
            "text_corpus": "",
            "combined_corpus": "",
            "text_contents": [],
        }

    entities = result.get("entities") or []
    hyperedges = result.get("hyperedges") or []
    text_units = result.get("text_units") or []

    entity_corpus = normalize_answer_text(
        " ".join(
            [
                " ".join(
                    str(item.get(key) or "")
                    for key in ("entity_name", "description", "additional_properties")
                )
                for item in entities
                if isinstance(item, dict)
            ]
        )
    )
    relation_corpus = normalize_answer_text(
        " ".join(
            [
                " ".join(
                    [
                        " ".join(str(value) for value in (item.get("entity_set") or [])),
                        str(item.get("description") or ""),
                        str(item.get("keywords") or ""),
                    ]
                )
                for item in hyperedges
                if isinstance(item, dict)
            ]
        )
    )
    text_contents = [
        str(item.get("content") or "")
        for item in text_units
        if isinstance(item, dict) and str(item.get("content") or "").strip()
    ]
    text_corpus = normalize_answer_text(" ".join(text_contents))
    combined_corpus = " ".join(part for part in (entity_corpus, relation_corpus, text_corpus) if part)
    return {
        "entity_corpus": entity_corpus,
        "relation_corpus": relation_corpus,
        "text_corpus": text_corpus,
        "combined_corpus": combined_corpus,
        "text_contents": text_contents,
    }


def _support_retrieval_metrics(result: Any, reference: Any) -> Dict[str, float]:
    payload = _extract_result_evidence(result)
    text_contents = payload["text_contents"]
    reference_segments = _split_reference_segments(reference)
    if not text_contents or not reference_segments:
        return {
            "support_precision": 0.0,
            "support_recall": 0.0,
            "support_f1": 0.0,
            "noise_rate": 0.0,
            "useful_context_ratio": 0.0,
        }

    useful_unit_count = 0
    for text_unit in text_contents:
        best_match = max(
            compute_answer_match_metrics(text_unit, [segment])["token_f1"]
            for segment in reference_segments
        )
        if best_match >= SUPPORT_MATCH_THRESHOLD:
            useful_unit_count += 1

    covered_segment_count = 0
    for segment in reference_segments:
        best_match = max(
            compute_answer_match_metrics(segment, [text_unit])["token_f1"]
            for text_unit in text_contents
        )
        if best_match >= SUPPORT_MATCH_THRESHOLD:
            covered_segment_count += 1

    support_precision = useful_unit_count / max(len(text_contents), 1)
    support_recall = covered_segment_count / max(len(reference_segments), 1)
    support_f1 = _safe_harmonic_mean(support_precision, support_recall)
    return {
        "support_precision": round(100 * support_precision, 2),
        "support_recall": round(100 * support_recall, 2),
        "support_f1": round(100 * support_f1, 2),
        "noise_rate": round(100 * (1 - support_precision), 2),
        "useful_context_ratio": round(100 * support_precision, 2),
    }


def _minimal_support_set_metrics(result: Any, reference: Any) -> Dict[str, float]:
    payload = _extract_result_evidence(result)
    text_contents = payload["text_contents"]
    reference_segments = _split_reference_segments(reference)
    if not text_contents or not reference_segments:
        return {
            "minimal_support_set_coverage": 0.0,
            "minimal_support_set_hit_rate": 0.0,
        }

    covered_segment_count = 0
    for segment in reference_segments:
        best_match = _best_match_score(segment, text_contents)
        if best_match >= SUPPORT_MATCH_THRESHOLD:
            covered_segment_count += 1

    coverage = covered_segment_count / max(len(reference_segments), 1)
    hit_rate = 1.0 if covered_segment_count == len(reference_segments) else 0.0
    return {
        "minimal_support_set_coverage": round(100 * coverage, 2),
        "minimal_support_set_hit_rate": round(100 * hit_rate, 2),
    }


def _key_evidence_ranking_metrics(result: Any, reference: Any) -> Dict[str, float]:
    payload = _extract_result_evidence(result)
    text_contents = payload["text_contents"]
    reference_segments = _split_reference_segments(reference)
    if not text_contents or not reference_segments:
        return {
            "key_evidence_mrr": 0.0,
            "key_evidence_ndcg_at_5": 0.0,
            "key_evidence_recall_at_2": 0.0,
            "key_evidence_recall_at_5": 0.0,
        }

    relevance_scores = [
        _best_match_score(text_unit, reference_segments)
        for text_unit in text_contents
    ]

    reciprocal_rank = 0.0
    for index, relevance in enumerate(relevance_scores, start=1):
        if relevance >= SUPPORT_MATCH_THRESHOLD:
            reciprocal_rank = 1.0 / index
            break

    graded_relevances = [
        2.0 if relevance >= KEY_EVIDENCE_HIGH_MATCH_THRESHOLD else 1.0 if relevance >= SUPPORT_MATCH_THRESHOLD else 0.0
        for relevance in relevance_scores
    ]
    ideal_relevances = sorted(graded_relevances, reverse=True)
    dcg_at_k = _dcg_at_k(graded_relevances, KEY_EVIDENCE_NDCG_K)
    idcg_at_k = _dcg_at_k(ideal_relevances, KEY_EVIDENCE_NDCG_K)
    ndcg_at_k = dcg_at_k / idcg_at_k if idcg_at_k > 0 else 0.0
    recall_at_k_metrics: Dict[str, float] = {}
    for k in KEY_EVIDENCE_RECALL_AT_KS:
        top_k_texts = text_contents[:k]
        covered_segment_count = 0
        for segment in reference_segments:
            best_match = _best_match_score(segment, top_k_texts)
            if best_match >= SUPPORT_MATCH_THRESHOLD:
                covered_segment_count += 1
        recall_at_k = covered_segment_count / max(len(reference_segments), 1)
        recall_at_k_metrics[f"key_evidence_recall_at_{k}"] = round(100 * recall_at_k, 2)
    return {
        "key_evidence_mrr": round(100 * reciprocal_rank, 2),
        "key_evidence_ndcg_at_5": round(100 * ndcg_at_k, 2),
        **recall_at_k_metrics,
    }


def _faithfulness_metrics(result: Any) -> Dict[str, float]:
    payload = _extract_result_evidence(result)
    answer_counter = Counter(_normalize_tokens(_answer_to_text(result)))
    evidence_counter = Counter(_normalize_tokens(payload["combined_corpus"]))
    if not answer_counter:
        return {"faithfulness": 0.0, "hallucination_rate": 0.0}

    supported_token_count = sum(
        min(count, evidence_counter.get(token, 0))
        for token, count in answer_counter.items()
    )
    total_answer_token_count = sum(answer_counter.values())
    faithfulness = supported_token_count / max(total_answer_token_count, 1)
    return {
        "faithfulness": round(100 * faithfulness, 2),
        "hallucination_rate": round(100 * (1 - faithfulness), 2),
    }


def _graph_path_hit(result: Any, reference: Any) -> bool:
    payload = _extract_result_evidence(result)
    reference_text = str(reference or "").strip()
    if not reference_text or not payload["entity_corpus"] or not payload["relation_corpus"]:
        return False
    entity_match = compute_answer_match_metrics(payload["entity_corpus"], [reference_text])["token_f1"]
    relation_match = compute_answer_match_metrics(payload["relation_corpus"], [reference_text])["token_f1"]
    return entity_match >= SUPPORT_MATCH_THRESHOLD and relation_match >= SUPPORT_MATCH_THRESHOLD


def _response_evidence_support_metrics(
    result: Any,
    gold_answers: List[str],
) -> Dict[str, bool]:
    normalized_answers = [
        normalize_answer_text(answer)
        for answer in (gold_answers or [])
        if normalize_answer_text(answer)
    ]
    if not normalized_answers or not isinstance(result, dict):
        return {
            "entity_hit": False,
            "relation_hit": False,
            "text_hit": False,
            "combined_hit": False,
        }

    payload = _extract_result_evidence(result)
    entity_corpus = payload["entity_corpus"]
    relation_corpus = payload["relation_corpus"]
    text_corpus = payload["text_corpus"]
    combined_corpus = payload["combined_corpus"]

    def _has_hit(corpus: str) -> bool:
        return bool(corpus) and any(answer in corpus for answer in normalized_answers)

    return {
        "entity_hit": _has_hit(entity_corpus),
        "relation_hit": _has_hit(relation_corpus),
        "text_hit": _has_hit(text_corpus),
        "combined_hit": _has_hit(combined_corpus),
    }


class ExperimentRunner:
    def __init__(
        self,
        store: ExperimentStore,
        llm_func: Callable[..., Awaitable[str]],
        embedding_func: Callable[..., Awaitable[Any]],
        settings_loader: Callable[[], Dict[str, Any]],
    ):
        self.store = store
        self.llm_func = llm_func
        self.embedding_func = embedding_func
        self.settings_loader = settings_loader
        self.active_tasks: Dict[str, asyncio.Task] = {}
        self.control_flags: Dict[str, Dict[str, Any]] = {}
        self.store.recover_incomplete_runs()

    def _default_runtime_settings(self) -> Dict[str, Any]:
        settings = self.settings_loader() or {}
        return {
            "llm": {
                "model_name": str(settings.get("modelName") or "gpt-4o-mini"),
                "base_url": str(settings.get("baseUrl") or "https://api.openai.com/v1"),
                "max_tokens": _coerce_int(settings.get("maxTokens"), default=2000, minimum=1),
                "temperature": _coerce_float(settings.get("temperature"), default=0.7, minimum=0.0, maximum=2.0),
            },
            "embedding": {
                "model_name": str(settings.get("embeddingModel") or ""),
                "base_url": str(settings.get("baseUrl") or "https://api.openai.com/v1"),
                "embedding_dim": _coerce_int(settings.get("embeddingDim"), default=1536, minimum=1),
            },
        }

    def _normalize_model_config(self, payload: Optional[Dict[str, Any]], defaults: Dict[str, Any]) -> Dict[str, Any]:
        source = payload if isinstance(payload, dict) else {}
        return {
            "model_name": str(source.get("model_name") or source.get("modelName") or defaults.get("model_name") or ""),
            "base_url": str(source.get("base_url") or source.get("baseUrl") or defaults.get("base_url") or ""),
            "max_tokens": _coerce_int(
                source.get("max_tokens", source.get("maxTokens")),
                default=_coerce_int(defaults.get("max_tokens"), default=2000, minimum=1),
                minimum=1,
            ),
            "temperature": _coerce_float(
                source.get("temperature"),
                default=_coerce_float(defaults.get("temperature"), default=0.7, minimum=0.0, maximum=2.0),
                minimum=0.0,
                maximum=2.0,
            ),
        }

    def _normalize_embedding_config(self, payload: Optional[Dict[str, Any]], defaults: Dict[str, Any]) -> Dict[str, Any]:
        source = payload if isinstance(payload, dict) else {}
        return {
            "model_name": str(source.get("model_name") or source.get("modelName") or defaults.get("model_name") or ""),
            "base_url": str(source.get("base_url") or source.get("baseUrl") or defaults.get("base_url") or ""),
            "embedding_dim": _coerce_int(
                source.get("embedding_dim", source.get("embeddingDim")),
                default=_coerce_int(defaults.get("embedding_dim"), default=1536, minimum=1),
                minimum=1,
            ),
        }

    def _default_stage_configs(self, runtime_settings: Dict[str, Any]) -> Dict[str, Any]:
        llm_model = deepcopy(runtime_settings.get("llm", {}))
        embedding_model = deepcopy(runtime_settings.get("embedding", {}))
        return {
            "01_dataset_import": {
                "params": {},
            },
            "02_normalization": {
                "params": {},
            },
            "03_context_dedup": {
                "params": {},
            },
            "04_knowledge_build": {
                "params": {
                    "batch_size": 10,
                    "chunk_token_size": 1200,
                    "chunk_overlap_token_size": 100,
                },
                "model": deepcopy(llm_model),
                "embedding": deepcopy(embedding_model),
                "prompt_bundle": {},
                "source_binding": {},
            },
            "05_question_generation": {
                "params": {
                    "question_stage": 2,
                    "question_target_count": 20,
                    "batch_size": 5,
                    "reference_window_size": 3,
                },
                "model": deepcopy(llm_model),
                "prompt_template": QUESTION_PROMPTS[2],
                "source_binding": {},
            },
            "06_answer_generation": {
                "params": {
                    "batch_size": 5,
                    "answer_modes": ["llm", "naive", "graph", "hyper"],
                },
                "model": deepcopy(llm_model),
                "query": {
                    "top_k": 60,
                    "max_token_for_text_unit": 1600,
                    "max_token_for_entity_context": 300,
                    "max_token_for_relation_context": 1600,
                    "only_need_context": False,
                    "response_type": "Multiple Paragraphs",
                    "rerank_enabled": False,
                    "rerank_top_entities": 20,
                    "rerank_top_hyperedges": 12,
                    "rerank_top_text_units": 8,
                    "rerank_question_match_weight": 0.4,
                    "rerank_hop_coverage_weight": 0.25,
                    "rerank_constraint_weight": 0.2,
                    "rerank_graph_weight": 0.1,
                    "rerank_redundancy_penalty": 0.1,
                    "rerank_redundancy_threshold": 0.8,
                },
                "prompt_bundle": {},
                "source_binding": {},
            },
            "07_scoring_evaluation": {
                "params": {
                    "batch_size": 5,
                },
                "model": deepcopy(llm_model),
                "prompt_template": SCORING_PROMPT,
                "source_binding": {},
            },
            "08_selection_evaluation": {
                "params": {
                    "batch_size": 5,
                },
                "model": deepcopy(llm_model),
                "prompt_template": SELECTION_PROMPT,
                "source_binding": {},
            },
            "09_result_summary": {
                "params": {},
            },
        }

    def _normalize_stage_config(
        self,
        stage_id: str,
        payload: Optional[Dict[str, Any]],
        defaults: Dict[str, Any],
    ) -> Dict[str, Any]:
        source = payload if isinstance(payload, dict) else {}

        if stage_id in {"01_dataset_import", "02_normalization", "03_context_dedup", "09_result_summary"}:
            return {
                "params": {},
            }

        if stage_id == "04_knowledge_build":
            return {
                "params": {
                    "batch_size": _coerce_int(
                        (source.get("params") or {}).get("batch_size"),
                        default=defaults["params"]["batch_size"],
                        minimum=1,
                    ),
                    "chunk_token_size": _coerce_int(
                        (source.get("params") or {}).get("chunk_token_size"),
                        default=defaults["params"]["chunk_token_size"],
                        minimum=50,
                    ),
                    "chunk_overlap_token_size": _coerce_int(
                        (source.get("params") or {}).get("chunk_overlap_token_size"),
                        default=defaults["params"]["chunk_overlap_token_size"],
                        minimum=0,
                    ),
                },
                "model": self._normalize_model_config(source.get("model"), defaults["model"]),
                "embedding": self._normalize_embedding_config(source.get("embedding"), defaults["embedding"]),
                "prompt_bundle": _normalize_prompt_bundle(source.get("prompt_bundle", defaults.get("prompt_bundle"))),
                "source_binding": _normalize_source_binding(source.get("source_binding", defaults.get("source_binding"))),
            }

        if stage_id == "05_question_generation":
            question_stage = _coerce_int(
                (source.get("params") or {}).get("question_stage"),
                default=defaults["params"]["question_stage"],
                minimum=1,
                maximum=3,
            )
            return {
                "params": {
                    "question_stage": question_stage,
                    "question_target_count": _coerce_int(
                        (source.get("params") or {}).get("question_target_count"),
                        default=defaults["params"]["question_target_count"],
                        minimum=1,
                    ),
                    "batch_size": _coerce_int(
                        (source.get("params") or {}).get("batch_size"),
                        default=defaults["params"]["batch_size"],
                        minimum=1,
                    ),
                    "reference_window_size": _coerce_int(
                        (source.get("params") or {}).get("reference_window_size"),
                        default=defaults["params"]["reference_window_size"],
                        minimum=1,
                    ),
                },
                "model": self._normalize_model_config(source.get("model"), defaults["model"]),
                "prompt_template": str(source.get("prompt_template") or defaults["prompt_template"]).rstrip() or defaults["prompt_template"],
                "source_binding": _normalize_source_binding(source.get("source_binding", defaults.get("source_binding"))),
            }

        if stage_id == "06_answer_generation":
            raw_answer_modes = (source.get("params") or {}).get("answer_modes")
            if not isinstance(raw_answer_modes, list):
                raw_answer_modes = defaults["params"]["answer_modes"]
            answer_modes = [str(item).strip() for item in raw_answer_modes if str(item).strip()]
            if not answer_modes:
                answer_modes = defaults["params"]["answer_modes"]
            return {
                "params": {
                    "batch_size": _coerce_int(
                        (source.get("params") or {}).get("batch_size"),
                        default=defaults["params"]["batch_size"],
                        minimum=1,
                    ),
                    "answer_modes": answer_modes,
                },
                "model": self._normalize_model_config(source.get("model"), defaults["model"]),
                "query": {
                    "top_k": _coerce_int(
                        (source.get("query") or {}).get("top_k"),
                        default=defaults["query"]["top_k"],
                        minimum=1,
                    ),
                    "max_token_for_text_unit": _coerce_int(
                        (source.get("query") or {}).get("max_token_for_text_unit"),
                        default=defaults["query"]["max_token_for_text_unit"],
                        minimum=1,
                    ),
                    "max_token_for_entity_context": _coerce_int(
                        (source.get("query") or {}).get("max_token_for_entity_context"),
                        default=defaults["query"]["max_token_for_entity_context"],
                        minimum=1,
                    ),
                    "max_token_for_relation_context": _coerce_int(
                        (source.get("query") or {}).get("max_token_for_relation_context"),
                        default=defaults["query"]["max_token_for_relation_context"],
                        minimum=1,
                    ),
                    "only_need_context": _coerce_bool(
                        (source.get("query") or {}).get("only_need_context"),
                        default=defaults["query"]["only_need_context"],
                    ),
                    "response_type": str(
                        (source.get("query") or {}).get("response_type") or defaults["query"]["response_type"]
                    ),
                },
                "prompt_bundle": _normalize_prompt_bundle(source.get("prompt_bundle", defaults.get("prompt_bundle"))),
                "source_binding": _normalize_source_binding(source.get("source_binding", defaults.get("source_binding"))),
            }

        if stage_id in {"07_scoring_evaluation", "08_selection_evaluation"}:
            return {
                "params": {
                    "batch_size": _coerce_int(
                        (source.get("params") or {}).get("batch_size"),
                        default=defaults["params"]["batch_size"],
                        minimum=1,
                    ),
                },
                "model": self._normalize_model_config(source.get("model"), defaults["model"]),
                "prompt_template": str(source.get("prompt_template") or defaults["prompt_template"]).rstrip() or defaults["prompt_template"],
                "source_binding": _normalize_source_binding(source.get("source_binding", defaults.get("source_binding"))),
            }

        return deepcopy(defaults)

    def _sync_legacy_config_fields(self, snapshot: Dict[str, Any]) -> Dict[str, Any]:
        stage_configs = snapshot.get("stage_configs", {})
        build_config = stage_configs.get("04_knowledge_build", {})
        question_config = stage_configs.get("05_question_generation", {})
        answer_config = stage_configs.get("06_answer_generation", {})
        scoring_config = stage_configs.get("07_scoring_evaluation", {})

        snapshot["build_batch_size"] = ((build_config.get("params") or {}).get("batch_size")) or 10
        snapshot["chunk_size"] = ((build_config.get("params") or {}).get("chunk_token_size")) or 1200
        snapshot["chunk_overlap"] = ((build_config.get("params") or {}).get("chunk_overlap_token_size")) or 100
        snapshot["question_stage"] = ((question_config.get("params") or {}).get("question_stage")) or 2
        snapshot["question_target_count"] = ((question_config.get("params") or {}).get("question_target_count")) or 20
        snapshot["question_batch_size"] = ((question_config.get("params") or {}).get("batch_size")) or 5
        snapshot["response_batch_size"] = ((answer_config.get("params") or {}).get("batch_size")) or 5
        snapshot["answer_modes"] = ((answer_config.get("params") or {}).get("answer_modes")) or ["llm", "naive", "graph", "hyper"]
        snapshot["eval_batch_size"] = ((scoring_config.get("params") or {}).get("batch_size")) or 5
        snapshot["auto_continue"] = _coerce_bool(snapshot.get("auto_continue"), default=False)
        return snapshot

    def _build_effective_config_snapshot(self, raw_snapshot: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        snapshot = deepcopy(raw_snapshot or {})
        runtime_defaults = self._default_runtime_settings()
        runtime_source = snapshot.get("runtime_settings") if isinstance(snapshot.get("runtime_settings"), dict) else {}
        runtime_settings = {
            "llm": self._normalize_model_config((runtime_source or {}).get("llm"), runtime_defaults["llm"]),
            "embedding": self._normalize_embedding_config((runtime_source or {}).get("embedding"), runtime_defaults["embedding"]),
        }

        stage_defaults = self._default_stage_configs(runtime_settings)
        stage_sources = snapshot.get("stage_configs") if isinstance(snapshot.get("stage_configs"), dict) else {}
        stage_configs: Dict[str, Any] = {}
        for stage_id, defaults in stage_defaults.items():
            stage_configs[stage_id] = self._normalize_stage_config(stage_id, stage_sources.get(stage_id), defaults)

        build_params = stage_configs["04_knowledge_build"]["params"]
        question_params = stage_configs["05_question_generation"]["params"]
        answer_params = stage_configs["06_answer_generation"]["params"]
        answer_query = stage_configs["06_answer_generation"]["query"]
        scoring_params = stage_configs["07_scoring_evaluation"]["params"]
        selection_params = stage_configs["08_selection_evaluation"]["params"]

        build_params["batch_size"] = _coerce_int(snapshot.get("build_batch_size"), default=build_params["batch_size"], minimum=1)
        build_params["chunk_token_size"] = _coerce_int(snapshot.get("chunk_size"), default=build_params["chunk_token_size"], minimum=50)
        build_params["chunk_overlap_token_size"] = _coerce_int(snapshot.get("chunk_overlap"), default=build_params["chunk_overlap_token_size"], minimum=0)
        question_params["question_stage"] = _coerce_int(snapshot.get("question_stage"), default=question_params["question_stage"], minimum=1, maximum=3)
        question_params["question_target_count"] = _coerce_int(snapshot.get("question_target_count"), default=question_params["question_target_count"], minimum=1)
        question_params["batch_size"] = _coerce_int(snapshot.get("question_batch_size"), default=question_params["batch_size"], minimum=1)
        answer_params["batch_size"] = _coerce_int(snapshot.get("response_batch_size"), default=answer_params["batch_size"], minimum=1)
        if isinstance(snapshot.get("answer_modes"), list):
            normalized_modes = [str(item).strip() for item in snapshot.get("answer_modes", []) if str(item).strip()]
            if normalized_modes:
                answer_params["answer_modes"] = normalized_modes
        scoring_params["batch_size"] = _coerce_int(snapshot.get("eval_batch_size"), default=scoring_params["batch_size"], minimum=1)
        selection_params["batch_size"] = _coerce_int(snapshot.get("eval_batch_size"), default=selection_params["batch_size"], minimum=1)

        if snapshot.get("top_k") is not None:
            answer_query["top_k"] = _coerce_int(snapshot.get("top_k"), default=answer_query["top_k"], minimum=1)
        if snapshot.get("max_token_for_text_unit") is not None:
            answer_query["max_token_for_text_unit"] = _coerce_int(
                snapshot.get("max_token_for_text_unit"),
                default=answer_query["max_token_for_text_unit"],
                minimum=1,
            )
        if snapshot.get("max_token_for_entity_context") is not None:
            answer_query["max_token_for_entity_context"] = _coerce_int(
                snapshot.get("max_token_for_entity_context"),
                default=answer_query["max_token_for_entity_context"],
                minimum=1,
            )
        if snapshot.get("max_token_for_relation_context") is not None:
            answer_query["max_token_for_relation_context"] = _coerce_int(
                snapshot.get("max_token_for_relation_context"),
                default=answer_query["max_token_for_relation_context"],
                minimum=1,
            )
        if snapshot.get("only_need_context") is not None:
            answer_query["only_need_context"] = _coerce_bool(
                snapshot.get("only_need_context"),
                default=answer_query["only_need_context"],
            )
        if snapshot.get("response_type"):
            answer_query["response_type"] = str(snapshot.get("response_type"))

        snapshot["config_version"] = 2
        snapshot["runtime_settings"] = runtime_settings
        snapshot["stage_configs"] = stage_configs
        snapshot = self._sync_legacy_config_fields(snapshot)
        return snapshot

    def _run_prompt_artifact_names(self) -> Dict[str, str]:
        return {
            "05_question_generation": "00_prompt_05_question_generation.txt",
            "07_scoring_evaluation": "00_prompt_07_scoring_evaluation.txt",
            "08_selection_evaluation": "00_prompt_08_selection_evaluation.txt",
        }

    def _persist_run_configuration_artifacts(self, run: Dict[str, Any]):
        snapshot = run.get("config_snapshot") or {}
        artifacts_dir = Path(run["paths"]["artifacts"])
        artifacts_dir.mkdir(parents=True, exist_ok=True)

        effective_config_payload = {
            "run_id": run["run_id"],
            "run_name": run.get("name"),
            "template_id": run.get("template_id"),
            "template_name": run.get("template_name"),
            "config_version": snapshot.get("config_version", 2),
            "auto_continue": snapshot.get("auto_continue", False),
            "runtime_settings": snapshot.get("runtime_settings", {}),
            "stage_configs": snapshot.get("stage_configs", {}),
        }
        (artifacts_dir / "00_effective_run_config.json").write_text(
            json.dumps(effective_config_payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

        stage_configs = snapshot.get("stage_configs", {})
        for stage_id, artifact_name in self._run_prompt_artifact_names().items():
            prompt_text = ((stage_configs.get(stage_id) or {}).get("prompt_template") or "").rstrip()
            artifact_path = artifacts_dir / artifact_name
            if prompt_text:
                artifact_path.write_text(prompt_text + "\n", encoding="utf-8")
            elif artifact_path.exists():
                artifact_path.unlink()

    def ensure_run_configuration(self, run_id: str) -> Dict[str, Any]:
        run = self.store.get_run(run_id)
        if run is None:
            raise ValueError(f"Run '{run_id}' does not exist")
        effective_snapshot = self._build_effective_config_snapshot(run.get("config_snapshot"))
        if run.get("config_snapshot") != effective_snapshot:
            self.store.update_run(run_id, {"config_snapshot": effective_snapshot})
            run = self.store.get_run(run_id) or run
        else:
            run["config_snapshot"] = effective_snapshot
        self._persist_run_configuration_artifacts(run)
        run = self.store.get_run(run_id) or run
        run = self._backfill_result_stage_profiles(run)
        return self.store.get_run(run_id) or run

    def _stage_config_edit_scope(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        stage_status = stage.get("status")
        stage_id = stage.get("stage_id")
        if run.get("status") == "RUNNING":
            return {"editable": False, "scope": "locked", "lock_reason": "运行执行中，阶段配置已锁定"}
        if stage_status == "PENDING":
            return {"editable": True, "scope": "full", "lock_reason": ""}
        if stage_status in {"WAITING_APPROVAL", "PAUSED"}:
            if stage_id == "04_knowledge_build":
                return {
                    "editable": False,
                    "scope": "locked",
                    "lock_reason": "知识库构建已开始，chunk、embedding 与批次参数修改需要从该阶段重跑",
                }
            if stage_id in {"05_question_generation", "07_scoring_evaluation", "08_selection_evaluation"}:
                return {
                    "editable": True,
                    "scope": "limited",
                    "lock_reason": "当前阶段已开始，仅允许调整后续批次使用的 Prompt 与模型参数",
                }
            if stage_id == "06_answer_generation":
                return {
                    "editable": True,
                    "scope": "limited",
                    "lock_reason": "当前阶段已开始，仅允许调整后续批次使用的模型与检索参数",
                }
        if stage_status in {"SUCCESS", "FAILED"} and stage_id in {
            "05_question_generation",
            "06_answer_generation",
            "07_scoring_evaluation",
            "08_selection_evaluation",
        }:
            return {
                "editable": True,
                "scope": "limited",
                "lock_reason": "当前阶段已完成，可先修改 Prompt / 模型等参数，再从该阶段重跑；旧结果会在重跑前归档为快照",
            }
        return {
            "editable": False,
            "scope": "locked",
            "lock_reason": "阶段已完成或失败，若需修改请从该阶段重跑",
        }

    def _stage_allow_rerun(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        if run.get("status") == "RUNNING":
            return False
        return stage.get("status") in {"SUCCESS", "FAILED", "WAITING_APPROVAL", "PAUSED"}

    def _decorate_run(self, run: Dict[str, Any]) -> Dict[str, Any]:
        decorated = deepcopy(run)
        snapshot = decorated.get("config_snapshot") or {}
        decorated["resolved_runtime_settings"] = snapshot.get("runtime_settings", {})
        decorated["resolved_stage_configs"] = snapshot.get("stage_configs", {})
        for stage in decorated.get("stages", []):
            stage_config = deepcopy((snapshot.get("stage_configs") or {}).get(stage["stage_id"], {"params": {}}))
            edit_state = self._stage_config_edit_scope(decorated, stage)
            stage["config"] = stage_config
            stage["config_editable"] = edit_state["editable"]
            stage["config_edit_scope"] = edit_state["scope"]
            stage["config_lock_reason"] = edit_state["lock_reason"]
            stage["allow_rerun"] = self._stage_allow_rerun(decorated, stage)
        return decorated

    def get_run_detail(self, run_id: str) -> Dict[str, Any]:
        run = self.ensure_run_configuration(run_id)
        return self._decorate_run(run)

    def list_runs_with_config(self) -> List[Dict[str, Any]]:
        runs = []
        for run in self.store.list_runs():
            try:
                enriched = self.ensure_run_configuration(run["run_id"])
                enriched = self._decorate_run(enriched)
            except Exception:
                enriched = run
            runs.append(enriched)
        return runs

    def update_stage_configuration(self, run_id: str, stage_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        run = self.ensure_run_configuration(run_id)
        stage = next((item for item in run.get("stages", []) if item["stage_id"] == stage_id), None)
        if stage is None:
            raise ValueError(f"Stage '{stage_id}' does not exist in run '{run_id}'")

        edit_state = self._stage_config_edit_scope(run, stage)
        if not edit_state["editable"]:
            raise ValueError(edit_state["lock_reason"] or "Stage config is locked")

        snapshot = deepcopy(run.get("config_snapshot") or {})
        stage_configs = deepcopy(snapshot.get("stage_configs") or {})
        current_stage_config = deepcopy(stage_configs.get(stage_id) or {})
        merged_stage_config = _deep_merge_dict(current_stage_config, updates if isinstance(updates, dict) else {})

        if edit_state["scope"] == "limited":
            allowed_top_level = {
                "05_question_generation": {"prompt_template", "model", "source_binding"},
                "06_answer_generation": {"model", "query", "prompt_bundle", "source_binding"},
                "07_scoring_evaluation": {"prompt_template", "model", "source_binding"},
                "08_selection_evaluation": {"prompt_template", "model", "source_binding"},
            }.get(stage_id, set())
            changed_sections = {
                key
                for key in set(current_stage_config.keys()).union(merged_stage_config.keys())
                if current_stage_config.get(key) != merged_stage_config.get(key)
            }
            disallowed = sorted(section for section in changed_sections if section not in allowed_top_level)
            if disallowed:
                raise ValueError(
                    f"Stage '{stage_id}' 已开始执行，仅允许修改 {sorted(allowed_top_level)}，当前变更包含 {disallowed}"
                )

        defaults = self._default_stage_configs((snapshot.get("runtime_settings") or self._default_runtime_settings()))
        normalized_stage_config = self._normalize_stage_config(stage_id, merged_stage_config, defaults.get(stage_id, {"params": {}}))
        stage_configs[stage_id] = normalized_stage_config
        snapshot["stage_configs"] = stage_configs
        snapshot = self._sync_legacy_config_fields(snapshot)
        self.store.update_run(run_id, {"config_snapshot": snapshot})
        refreshed_run = self.ensure_run_configuration(run_id)
        self.store.append_run_log(
            run_id,
            f"Stage config updated: {stage_id}",
            level="INFO",
            stage_id=stage_id,
            extra={"edit_scope": edit_state["scope"]},
        )
        self._backend_log(
            logging.INFO,
            f"Stage config updated with scope={edit_state['scope']}",
            run_id=run_id,
            stage_id=stage_id,
        )
        return self._decorate_run(refreshed_run)

    def _backend_log(
        self,
        level: int,
        message: str,
        *,
        run_id: Optional[str] = None,
        stage_id: Optional[str] = None,
    ):
        prefix_parts = []
        if run_id:
            prefix_parts.append(f"run={run_id}")
        if stage_id:
            prefix_parts.append(f"stage={stage_id}")
        prefix = f"[{' '.join(prefix_parts)}] " if prefix_parts else ""
        logger.log(
            level,
            f"{prefix}{message}",
            extra={
                "run_id": run_id,
                "stage_id": stage_id,
            },
        )

    def _validate_run_start(self, run: Dict[str, Any]) -> Dict[str, Any]:
        dataset = self.store.get_dataset(run["dataset_id"])
        stage_id = run.get("current_stage") or "01_dataset_import"
        if dataset is None:
            message = f"Dataset '{run['dataset_id']}' does not exist"
            self.store.append_run_log(run["run_id"], message, level="ERROR", stage_id=stage_id)
            self._backend_log(logging.ERROR, message, run_id=run["run_id"], stage_id=stage_id)
            raise ValueError(message)

        files = dataset.get("files", [])
        if not files:
            message = "Dataset has no uploaded files. Please upload files before starting the run"
            self.store.append_run_log(
                run["run_id"],
                message,
                level="WARNING",
                stage_id=stage_id,
                extra={"dataset_id": dataset["dataset_id"], "file_count": dataset.get("file_count", 0)},
            )
            self._backend_log(
                logging.WARNING,
                f"Run preflight blocked because dataset has no files: dataset_id={dataset['dataset_id']}",
                run_id=run["run_id"],
                stage_id=stage_id,
            )
            raise ValueError(message)

        missing_files = [file_info["path"] for file_info in files if not Path(file_info["path"]).exists()]
        if missing_files:
            message = f"Dataset files are missing on disk: {', '.join(missing_files[:3])}"
            self.store.append_run_log(
                run["run_id"],
                message,
                level="ERROR",
                stage_id=stage_id,
                extra={"missing_file_count": len(missing_files)},
            )
            self._backend_log(logging.ERROR, message, run_id=run["run_id"], stage_id=stage_id)
            raise ValueError(message)

        self._backend_log(
            logging.INFO,
            (
                f"Run preflight passed: dataset_id={dataset['dataset_id']} "
                f"file_count={len(files)} source_type={dataset.get('source_type')}"
            ),
            run_id=run["run_id"],
            stage_id=stage_id,
        )
        return dataset

    async def start_run(self, run_id: str, mode: str = "auto") -> Dict[str, Any]:
        if run_id in self.active_tasks and not self.active_tasks[run_id].done():
            raise ValueError(f"Run '{run_id}' is already running")
        active_run_id = next(
            (
                active_id
                for active_id, task in self.active_tasks.items()
                if active_id != run_id and not task.done()
            ),
            None,
        )
        if active_run_id is not None:
            raise ValueError(
                f"Run '{active_run_id}' is currently running. V1 only supports one heavy run at a time"
            )
        run = self.ensure_run_configuration(run_id)
        dataset = self._validate_run_start(run)
        run = self._reconcile_run_embedding_profile_before_start(run)

        self.control_flags[run_id] = {
            "pause_requested": False,
            "mode": mode,
        }
        self._backend_log(
            logging.INFO,
            f"Scheduling run start with mode={mode} dataset_id={dataset['dataset_id']}",
            run_id=run_id,
            stage_id=run.get("current_stage"),
        )
        task = asyncio.create_task(self._run_pipeline(run_id))
        self.active_tasks[run_id] = task
        task.add_done_callback(lambda _: self.active_tasks.pop(run_id, None))
        return self.store.get_run(run_id)

    async def pause_run(self, run_id: str) -> Dict[str, Any]:
        if run_id not in self.control_flags:
            self.control_flags[run_id] = {"pause_requested": True, "mode": "auto"}
        else:
            self.control_flags[run_id]["pause_requested"] = True
        self.store.append_run_log(run_id, "Pause requested by user", level="INFO")
        self._backend_log(logging.INFO, "Pause requested by user", run_id=run_id)
        return self.store.get_run(run_id)

    async def continue_batch(self, run_id: str) -> Dict[str, Any]:
        return await self.start_run(run_id, mode="single_batch")

    async def continue_all(self, run_id: str) -> Dict[str, Any]:
        return await self.start_run(run_id, mode="continue_all")

    async def rerun_from_stage(self, run_id: str, stage_id: str, mode: str = "continue_all") -> Dict[str, Any]:
        run = self.ensure_run_configuration(run_id)
        stage = next((item for item in run.get("stages", []) if item.get("stage_id") == stage_id), None)
        if stage is None:
            raise ValueError(f"Stage '{stage_id}' does not exist in run '{run_id}'")
        if not self._stage_allow_rerun(run, stage):
            raise ValueError(f"Stage '{stage_id}' 当前状态不支持重跑")
        if run_id in self.active_tasks and not self.active_tasks[run_id].done():
            raise ValueError(f"Run '{run_id}' is already running")

        clear_working_dir = stage_id <= "04_knowledge_build"
        reason = f"user requested rerun from stage with mode={mode}"
        self._reset_run_from_stage(
            run_id,
            stage_id,
            reason=reason,
            clear_working_dir=clear_working_dir,
        )
        self._backend_log(
            logging.INFO,
            f"Rerun requested from stage with mode={mode} clear_working_dir={clear_working_dir}",
            run_id=run_id,
            stage_id=stage_id,
        )
        return await self.start_run(run_id, mode=mode)

    def _get_mode(self, run_id: str) -> str:
        return self.control_flags.get(run_id, {}).get("mode", "auto")

    def _pause_requested(self, run_id: str) -> bool:
        return self.control_flags.get(run_id, {}).get("pause_requested", False)

    def _stage_artifact_path(self, run: Dict[str, Any], artifact_name: str) -> Path:
        return Path(run["paths"]["artifacts"]) / artifact_name

    def _eval_samples_path(self, run: Dict[str, Any]) -> Path:
        return self._stage_artifact_path(run, "02_eval_samples.json")

    def _gold_answers_path(self, run: Dict[str, Any]) -> Path:
        return self._stage_artifact_path(run, "05_gold_answers.json")

    def _run_working_dir(self, run: Dict[str, Any]) -> Path:
        return Path(run["paths"]["root"]) / "hyperrag_workdir"

    def _run_embedding_profile_path(self, run: Dict[str, Any]) -> Path:
        return self._run_working_dir(run) / "embedding_profile.json"

    def _ensure_run_working_dir(self, run: Dict[str, Any], *, stage_id: Optional[str] = None) -> Path:
        working_dir = self._run_working_dir(run)
        working_dir.mkdir(parents=True, exist_ok=True)
        self._backend_log(
            logging.INFO,
            f"Ensured HyperRAG working directory exists: {working_dir}",
            run_id=run["run_id"],
            stage_id=stage_id,
        )
        return working_dir

    def _stage_config(self, run: Dict[str, Any], stage_id: str) -> Dict[str, Any]:
        stage_configs = (run.get("config_snapshot") or {}).get("stage_configs") or {}
        return deepcopy(stage_configs.get(stage_id) or {"params": {}})

    def _stage_model_config(self, run: Dict[str, Any], stage_id: str) -> Dict[str, Any]:
        runtime_settings = (run.get("config_snapshot") or {}).get("runtime_settings") or self._default_runtime_settings()
        defaults = runtime_settings.get("llm") or self._default_runtime_settings()["llm"]
        return self._normalize_model_config(self._stage_config(run, stage_id).get("model"), defaults)

    def _stage_embedding_profile(self, run: Dict[str, Any], stage_id: str) -> Dict[str, Any]:
        runtime_settings = (run.get("config_snapshot") or {}).get("runtime_settings") or self._default_runtime_settings()
        defaults = runtime_settings.get("embedding") or self._default_runtime_settings()["embedding"]
        embedding_config = self._normalize_embedding_config(self._stage_config(run, stage_id).get("embedding"), defaults)
        return {
            "embedding_model": embedding_config.get("model_name"),
            "base_url": embedding_config.get("base_url"),
            "embedding_dim": embedding_config.get("embedding_dim"),
        }

    def _answer_modes(self, run: Dict[str, Any]) -> List[str]:
        params = (self._stage_config(run, "06_answer_generation").get("params") or {})
        modes = [str(item).strip() for item in params.get("answer_modes", []) if str(item).strip()]
        return modes or ["hyper"]

    def _answer_rerank_config(self, run: Dict[str, Any]) -> Dict[str, Any]:
        query_config = (self._stage_config(run, "06_answer_generation").get("query") or {})
        return {
            "enabled": _coerce_bool(query_config.get("rerank_enabled"), default=False),
            "top_entities": _coerce_int(query_config.get("rerank_top_entities"), default=20, minimum=1),
            "top_hyperedges": _coerce_int(query_config.get("rerank_top_hyperedges"), default=12, minimum=1),
            "top_text_units": _coerce_int(query_config.get("rerank_top_text_units"), default=8, minimum=1),
            "question_match_weight": max(float(query_config.get("rerank_question_match_weight") or 0.4), 0.0),
            "hop_coverage_weight": max(float(query_config.get("rerank_hop_coverage_weight") or 0.25), 0.0),
            "constraint_weight": max(float(query_config.get("rerank_constraint_weight") or 0.2), 0.0),
            "graph_weight": max(float(query_config.get("rerank_graph_weight") or 0.1), 0.0),
            "redundancy_penalty": max(float(query_config.get("rerank_redundancy_penalty") or 0.1), 0.0),
            "redundancy_threshold": min(
                max(float(query_config.get("rerank_redundancy_threshold") or 0.8), 0.0),
                1.0,
            ),
            "apply_modes": {"graph", "hyper", "hyper-lite"},
        }

    def _build_query_rerank_features(self, query: str) -> Dict[str, Any]:
        components = _extract_query_components(query)
        component_terms = [terms for terms in (_significant_terms(component) for component in components) if terms]
        full_terms = _significant_terms(" ".join(components) if components else query)
        return {
            "components": components,
            "component_terms": component_terms,
            "query_terms": full_terms,
            "query_weights": _query_term_weights(full_terms),
            "component_weights": [_query_term_weights(terms) for terms in component_terms],
        }

    def _component_coverage_score(self, candidate_tokens: List[str], component_weights: List[Dict[str, float]]) -> float:
        if not component_weights:
            return 0.0
        coverage_scores = [
            _weighted_overlap_ratio(component_weight, candidate_tokens)
            for component_weight in component_weights
        ]
        return sum(coverage_scores) / max(len(coverage_scores), 1)

    def _constraint_alignment_score(
        self,
        candidate_tokens: List[str],
        component_weights: List[Dict[str, float]],
    ) -> float:
        if not component_weights:
            return 0.0
        aligned_count = 0
        strong_count = 0
        for component_weight in component_weights:
            ratio = _weighted_overlap_ratio(component_weight, candidate_tokens)
            if ratio > 0:
                aligned_count += 1
            if ratio >= 0.5:
                strong_count += 1
        component_count = max(len(component_weights), 1)
        return min(1.0, (aligned_count / component_count) * 0.5 + (strong_count / component_count) * 0.5)

    def _base_rerank_score(
        self,
        candidate_tokens: List[str],
        *,
        query_features: Dict[str, Any],
        rank_bonus: float,
        config: Dict[str, Any],
        name_bonus: float = 0.0,
        structure_bonus: float = 0.0,
    ) -> Dict[str, float]:
        question_match = _weighted_overlap_ratio(query_features["query_weights"], candidate_tokens)
        hop_coverage = self._component_coverage_score(candidate_tokens, query_features["component_weights"])
        constraint_score = self._constraint_alignment_score(candidate_tokens, query_features["component_weights"])
        base_score = (
            config["question_match_weight"] * question_match
            + config["hop_coverage_weight"] * hop_coverage
            + config["constraint_weight"] * constraint_score
            + 0.05 * rank_bonus
            + 0.05 * name_bonus
            + 0.05 * structure_bonus
        )
        return {
            "question_match": round(question_match, 4),
            "hop_coverage": round(hop_coverage, 4),
            "constraint_alignment": round(constraint_score, 4),
            "rank_bonus": round(rank_bonus, 4),
            "name_bonus": round(name_bonus, 4),
            "structure_bonus": round(structure_bonus, 4),
            "base_score": round(base_score, 4),
        }

    def _apply_answer_rerank(
        self,
        run: Dict[str, Any],
        *,
        mode: str,
        query: str,
        result: Any,
    ) -> Any:
        config = self._answer_rerank_config(run)
        if not config["enabled"] or mode not in config["apply_modes"] or not isinstance(result, dict):
            return result

        entities = list(result.get("entities") or [])
        hyperedges = list(result.get("hyperedges") or [])
        text_units = list(result.get("text_units") or [])
        if not (entities or hyperedges or text_units):
            return result

        query_features = self._build_query_rerank_features(query)

        scored_entities: List[Dict[str, Any]] = []
        for entity in entities:
            corpus = _entity_evidence_corpus(entity)
            candidate_tokens = _significant_terms(corpus)
            name_bonus = _weighted_overlap_ratio(
                query_features["query_weights"],
                _significant_terms(entity.get("entity_name")),
            )
            score_parts = self._base_rerank_score(
                candidate_tokens,
                query_features=query_features,
                rank_bonus=_rank_signal_score(entity.get("rank")),
                config=config,
                name_bonus=name_bonus,
            )
            scored_entities.append(
                {
                    "item": entity,
                    "corpus": corpus,
                    "tokens": candidate_tokens,
                    "score_parts": score_parts,
                }
            )

        focus_entity_names = [
            str(item["item"].get("entity_name") or "").strip()
            for item in sorted(scored_entities, key=lambda current: current["score_parts"]["base_score"], reverse=True)[:8]
            if str(item["item"].get("entity_name") or "").strip()
        ]
        focus_entity_terms = _query_term_weights(_significant_terms(" ".join(focus_entity_names)))

        scored_hyperedges: List[Dict[str, Any]] = []
        for hyperedge in hyperedges:
            corpus = _hyperedge_evidence_corpus(hyperedge)
            candidate_tokens = _significant_terms(corpus)
            entity_set_tokens = _significant_terms(" ".join(_flatten_text_list([hyperedge.get("entity_set")])))
            graph_bonus = _weighted_overlap_ratio(focus_entity_terms, entity_set_tokens)
            structure_bonus = min(float(hyperedge.get("weight") or 0) / 10.0, 1.0)
            score_parts = self._base_rerank_score(
                candidate_tokens,
                query_features=query_features,
                rank_bonus=_rank_signal_score(hyperedge.get("rank")),
                config=config,
                name_bonus=_weighted_overlap_ratio(query_features["query_weights"], entity_set_tokens),
                structure_bonus=structure_bonus,
            )
            score_parts["graph_alignment"] = round(graph_bonus, 4)
            score_parts["final_score"] = round(
                score_parts["base_score"] + config["graph_weight"] * graph_bonus,
                4,
            )
            scored_hyperedges.append(
                {
                    "item": hyperedge,
                    "corpus": corpus,
                    "tokens": candidate_tokens,
                    "score_parts": score_parts,
                }
            )

        focus_hyperedge_terms = _query_term_weights(
            _significant_terms(
                " ".join(
                    _hyperedge_evidence_corpus(item["item"])
                    for item in sorted(scored_hyperedges, key=lambda current: current["score_parts"]["final_score"], reverse=True)[:6]
                )
            )
        )

        scored_text_units: List[Dict[str, Any]] = []
        for text_unit in text_units:
            corpus = _text_unit_evidence_corpus(text_unit)
            candidate_tokens = _significant_terms(corpus)
            entity_alignment = _weighted_overlap_ratio(focus_entity_terms, candidate_tokens)
            hyperedge_alignment = _weighted_overlap_ratio(focus_hyperedge_terms, candidate_tokens)
            graph_bonus = max(entity_alignment, hyperedge_alignment)
            score_parts = self._base_rerank_score(
                candidate_tokens,
                query_features=query_features,
                rank_bonus=_rank_signal_score(text_unit.get("rank") or text_unit.get("id")),
                config=config,
            )
            score_parts["graph_alignment"] = round(graph_bonus, 4)
            score_parts["final_score"] = round(
                score_parts["base_score"] + config["graph_weight"] * graph_bonus,
                4,
            )
            scored_text_units.append(
                {
                    "item": text_unit,
                    "corpus": corpus,
                    "tokens": candidate_tokens,
                    "score_parts": score_parts,
                }
            )

        for scored_entity in scored_entities:
            graph_bonus = max(
                _weighted_overlap_ratio(focus_hyperedge_terms, scored_entity["tokens"]),
                _weighted_overlap_ratio(focus_entity_terms, scored_entity["tokens"]),
            )
            scored_entity["score_parts"]["graph_alignment"] = round(graph_bonus, 4)
            scored_entity["score_parts"]["final_score"] = round(
                scored_entity["score_parts"]["base_score"] + config["graph_weight"] * graph_bonus,
                4,
            )

        def _sort_by_final_score(scored_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
            return sorted(
                scored_items,
                key=lambda current: (
                    current["score_parts"].get("final_score", current["score_parts"]["base_score"]),
                    current["score_parts"]["question_match"],
                    current["score_parts"]["hop_coverage"],
                ),
                reverse=True,
            )

        ranked_entities = _sort_by_final_score(scored_entities)[: config["top_entities"]]
        ranked_hyperedges = _sort_by_final_score(scored_hyperedges)[: config["top_hyperedges"]]
        ordered_text_units = _sort_by_final_score(scored_text_units)
        selected_text_units: List[Dict[str, Any]] = []
        selected_text_tokens: List[List[str]] = []
        for scored_text_unit in ordered_text_units:
            redundancy = max(
                (_token_overlap_ratio(scored_text_unit["tokens"], existing_tokens) for existing_tokens in selected_text_tokens),
                default=0.0,
            )
            adjusted_final_score = scored_text_unit["score_parts"]["final_score"] - config["redundancy_penalty"] * redundancy
            scored_text_unit["score_parts"]["redundancy_penalty"] = round(redundancy, 4)
            scored_text_unit["score_parts"]["adjusted_final_score"] = round(adjusted_final_score, 4)
            if redundancy >= config["redundancy_threshold"]:
                continue
            selected_text_units.append(scored_text_unit)
            selected_text_tokens.append(scored_text_unit["tokens"])
            if len(selected_text_units) >= config["top_text_units"]:
                break
        if not selected_text_units:
            selected_text_units = ordered_text_units[: config["top_text_units"]]

        reranked_result = deepcopy(result)
        reranked_result["entities"] = [deepcopy(item["item"]) for item in ranked_entities]
        reranked_result["hyperedges"] = [deepcopy(item["item"]) for item in ranked_hyperedges]
        reranked_result["text_units"] = [deepcopy(item["item"]) for item in selected_text_units]
        reranked_result["rerank_metadata"] = {
            "enabled": True,
            "mode": mode,
            "query_components": query_features["components"],
            "before_counts": {
                "entities": len(entities),
                "hyperedges": len(hyperedges),
                "text_units": len(text_units),
            },
            "after_counts": {
                "entities": len(reranked_result["entities"]),
                "hyperedges": len(reranked_result["hyperedges"]),
                "text_units": len(reranked_result["text_units"]),
            },
            "top_entity_scores": [
                {
                    "entity_name": str(item["item"].get("entity_name") or ""),
                    **item["score_parts"],
                }
                for item in ranked_entities[:5]
            ],
            "top_hyperedge_scores": [
                {
                    "entity_set": list(item["item"].get("entity_set") or []),
                    **item["score_parts"],
                }
                for item in ranked_hyperedges[:5]
            ],
            "top_text_unit_scores": [
                {
                    "content_preview": _context_preview(item["item"].get("content") or "", limit=160),
                    **item["score_parts"],
                }
                for item in selected_text_units[:5]
            ],
            "config": {
                key: value
                for key, value in config.items()
                if key != "apply_modes"
            },
        }
        return reranked_result

    def _snapshot_artifact_name(self, snapshot_id: str, artifact_name: str) -> str:
        return f"{ExperimentStore.SNAPSHOT_ARTIFACT_PREFIX}{snapshot_id}__{artifact_name}"

    def _should_archive_result_artifact(self, stage_id: str, artifact_id: str) -> bool:
        pattern = RESULT_SNAPSHOT_ARTIFACT_PATTERNS.get(stage_id)
        return bool(pattern and pattern.match(str(artifact_id or "")))

    def _stage_has_archivable_result_artifacts(self, run: Dict[str, Any], stage_id: str) -> bool:
        stage = next((item for item in run.get("stages", []) if item.get("stage_id") == stage_id), None)
        if not stage:
            return False
        return any(
            self._should_archive_result_artifact(stage_id, artifact_id)
            and self._stage_artifact_path(run, artifact_id).exists()
            for artifact_id in (stage.get("artifact_ids") or [])
        )

    def _build_result_stage_profile(
        self,
        run: Dict[str, Any],
        stage_id: str,
        *,
        profile_source: str,
        captured_at: Optional[str] = None,
    ) -> Dict[str, Any]:
        profile = {
            "stage_id": stage_id,
            "stage_name": next(
                (item.get("stage_name") for item in run.get("stages", []) if item.get("stage_id") == stage_id),
                stage_id,
            ),
            "captured_at": captured_at or _now_iso(),
            "profile_source": profile_source,
            "params": deepcopy((self._stage_config(run, stage_id).get("params") or {})),
        }

        if stage_id in {"06_answer_generation", "07_scoring_evaluation", "08_selection_evaluation"}:
            profile["model"] = deepcopy(self._stage_model_config(run, stage_id))
        if stage_id == "06_answer_generation":
            profile["query"] = deepcopy((self._stage_config(run, stage_id).get("query") or {}))
            profile["answer_modes"] = self._answer_modes(run)
        if stage_id in {"07_scoring_evaluation", "08_selection_evaluation"}:
            prompt_template = str(self._stage_config(run, stage_id).get("prompt_template") or "").strip()
            if prompt_template:
                profile["prompt_template"] = prompt_template
        return profile

    def _persist_result_stage_profile(
        self,
        run_id: str,
        stage_id: str,
        *,
        profile_source: str = "executed_stage",
    ):
        run = self.store.get_run(run_id)
        if run is None:
            return
        profiles = deepcopy(run.get("result_stage_profiles") or {})
        profiles[stage_id] = self._build_result_stage_profile(run, stage_id, profile_source=profile_source)
        self.store.update_run(run_id, {"result_stage_profiles": profiles})

    def _backfill_result_stage_profiles(self, run: Dict[str, Any]) -> Dict[str, Any]:
        profiles = deepcopy(run.get("result_stage_profiles") or {})
        changed = False
        for stage_id in RESULT_SNAPSHOT_STAGE_IDS:
            if stage_id in profiles:
                continue
            stage = next((item for item in run.get("stages", []) if item.get("stage_id") == stage_id), None)
            if not stage or stage.get("status") != "SUCCESS":
                continue
            if not self._stage_has_archivable_result_artifacts(run, stage_id):
                continue
            profiles[stage_id] = self._build_result_stage_profile(
                run,
                stage_id,
                profile_source="config_backfill",
            )
            changed = True
        if not changed:
            return run
        self.store.update_run(run["run_id"], {"result_stage_profiles": profiles})
        return self.store.get_run(run["run_id"]) or run

    def _archive_existing_result_snapshot(
        self,
        run: Dict[str, Any],
        *,
        from_stage_id: str,
        reason: str,
    ) -> Optional[Dict[str, Any]]:
        snapshot_stage_ids = [stage_id for stage_id in RESULT_SNAPSHOT_STAGE_IDS if stage_id >= from_stage_id]
        if not snapshot_stage_ids:
            return None

        stages_by_id = {
            stage.get("stage_id"): stage
            for stage in run.get("stages", [])
            if stage.get("stage_id") in snapshot_stage_ids
        }
        snapshot_id = f"snapshot_{datetime.now().strftime('%Y%m%d%H%M%S')}_{uuid.uuid4().hex[:6]}"
        archived_artifacts: List[Dict[str, Any]] = []
        artifacts_dir = Path(run["paths"]["artifacts"])

        for stage_id in snapshot_stage_ids:
            stage = stages_by_id.get(stage_id) or {}
            for artifact_id in stage.get("artifact_ids", []) or []:
                if not self._should_archive_result_artifact(stage_id, artifact_id):
                    continue
                source_path = self._stage_artifact_path(run, artifact_id)
                if not source_path.exists() or not source_path.is_file():
                    continue
                snapshot_artifact_id = self._snapshot_artifact_name(snapshot_id, artifact_id)
                target_path = artifacts_dir / snapshot_artifact_id
                shutil.copy2(source_path, target_path)
                archived_artifacts.append(
                    {
                        "stage_id": stage_id,
                        "artifact_id": artifact_id,
                        "snapshot_artifact_id": snapshot_artifact_id,
                        "size_bytes": target_path.stat().st_size,
                    }
                )

        if not archived_artifacts:
            return None

        current_profiles = deepcopy(run.get("result_stage_profiles") or {})
        stage_profiles = {
            stage_id: deepcopy(current_profiles.get(stage_id))
            or self._build_result_stage_profile(run, stage_id, profile_source="current_config_fallback")
            for stage_id in snapshot_stage_ids
            if current_profiles.get(stage_id) or self._stage_has_archivable_result_artifacts(run, stage_id)
        }

        scoring_summary = _read_json(self._stage_artifact_path(run, "07_scoring_summary.json"), default=None)
        selection_summary = _read_json(self._stage_artifact_path(run, "08_selection_summary.json"), default=None)
        run_summary = _read_json(self._stage_artifact_path(run, "09_run_summary.json"), default=None)

        snapshot_payload = {
            "snapshot_id": snapshot_id,
            "created_at": _now_iso(),
            "archived_from_stage": from_stage_id,
            "reason": reason,
            "artifact_count": len(archived_artifacts),
            "artifacts": archived_artifacts,
            "stage_profiles": stage_profiles,
            "answer_generation_profile": deepcopy(stage_profiles.get("06_answer_generation")),
            "scoring_evaluation_profile": deepcopy(stage_profiles.get("07_scoring_evaluation")),
            "selection_evaluation_profile": deepcopy(stage_profiles.get("08_selection_evaluation")),
            "scoring_summary": scoring_summary,
            "selection_summary": selection_summary,
            "run_summary": run_summary,
        }

        snapshots = list(run.get("result_snapshots") or [])
        snapshots.insert(0, snapshot_payload)
        self.store.update_run(run["run_id"], {"result_snapshots": snapshots})
        return snapshot_payload

    def _merge_stage_llm_kwargs(self, model_config: Dict[str, Any], override: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        merged = dict(override or {})
        merged.setdefault("model_name", model_config.get("model_name"))
        merged.setdefault("base_url", model_config.get("base_url"))
        merged.setdefault("max_tokens", model_config.get("max_tokens"))
        merged.setdefault("temperature", model_config.get("temperature"))
        return merged

    async def _call_stage_llm(
        self,
        run: Dict[str, Any],
        stage_id: str,
        prompt: str,
        *,
        system_prompt: Optional[str] = None,
        history_messages: Optional[List[Dict[str, Any]]] = None,
    ) -> str:
        model_config = self._stage_model_config(run, stage_id)
        return await self.llm_func(
            prompt,
            system_prompt=system_prompt,
            history_messages=history_messages or [],
            **self._merge_stage_llm_kwargs(model_config),
        )

    def _build_run_hyperrag(self, run: Dict[str, Any], *, stage_id: str, working_dir: Path) -> HyperRAG:
        stage_config = self._stage_config(run, stage_id)
        model_config = self._stage_model_config(run, stage_id)
        params = stage_config.get("params") or {}
        init_kwargs = {
            "working_dir": working_dir,
            "llm_model_func": lambda prompt, system_prompt=None, history_messages=[], **kwargs: self.llm_func(
                prompt,
                system_prompt=system_prompt,
                history_messages=history_messages,
                **self._merge_stage_llm_kwargs(model_config, kwargs),
            ),
            "embedding_func": self._build_run_embedding_func(run, stage_id=stage_id),
            "chunk_token_size": _coerce_int(params.get("chunk_token_size"), default=1200, minimum=50),
            "chunk_overlap_token_size": _coerce_int(params.get("chunk_overlap_token_size"), default=100, minimum=0),
            "llm_model_max_token_size": _coerce_int(model_config.get("max_tokens"), default=32768, minimum=1),
            "prompt_overrides": _normalize_prompt_bundle(stage_config.get("prompt_bundle")),
        }
        try:
            signature = inspect.signature(HyperRAG.__init__)
        except (TypeError, ValueError):
            signature = None

        if signature is not None:
            supported_params = set(signature.parameters.keys())
            accepts_var_kwargs = any(
                parameter.kind == inspect.Parameter.VAR_KEYWORD
                for parameter in signature.parameters.values()
            )
            if not accepts_var_kwargs:
                init_kwargs = {
                    key: value
                    for key, value in init_kwargs.items()
                    if key in supported_params
                }

        return HyperRAG(**init_kwargs)

    def _build_query_param(self, **kwargs) -> QueryParam:
        init_kwargs = dict(kwargs)
        try:
            signature = inspect.signature(QueryParam)
        except (TypeError, ValueError):
            signature = None

        if signature is not None:
            supported_params = set(signature.parameters.keys())
            accepts_var_kwargs = any(
                parameter.kind == inspect.Parameter.VAR_KEYWORD
                for parameter in signature.parameters.values()
            )
            if not accepts_var_kwargs:
                init_kwargs = {
                    key: value
                    for key, value in init_kwargs.items()
                    if key in supported_params
                }

        return QueryParam(**init_kwargs)

    def _current_embedding_profile(self) -> Dict[str, Any]:
        runtime_settings = self._default_runtime_settings()
        embedding_settings = runtime_settings.get("embedding") or {}
        return {
            "embedding_model": embedding_settings.get("model_name"),
            "embedding_dim": embedding_settings.get("embedding_dim", 1536),
            "base_url": embedding_settings.get("base_url"),
        }

    def _normalize_embedding_profile(self, profile: Optional[Dict[str, Any]]) -> Dict[str, Any]:
        if not isinstance(profile, dict):
            return {}
        normalized: Dict[str, Any] = {}
        if profile.get("embedding_model"):
            normalized["embedding_model"] = profile.get("embedding_model")
        if profile.get("base_url"):
            normalized["base_url"] = profile.get("base_url")
        if profile.get("embedding_dim") is not None:
            try:
                normalized["embedding_dim"] = int(profile.get("embedding_dim"))
            except (TypeError, ValueError):
                pass
        return normalized

    def _detect_working_dir_embedding_profile(self, run: Dict[str, Any]) -> Dict[str, Any]:
        profile_path = self._run_embedding_profile_path(run)
        if profile_path.exists():
            try:
                profile = self._normalize_embedding_profile(json.loads(profile_path.read_text(encoding="utf-8")))
                if profile:
                    return profile
            except Exception as e:
                self._backend_log(
                    logging.WARNING,
                    f"Failed to read embedding profile: {e}",
                    run_id=run["run_id"],
                )

        working_dir = self._run_working_dir(run)
        if not working_dir.exists():
            return {}

        dims = set()
        for vector_file in working_dir.glob("vdb_*.json"):
            try:
                payload = json.loads(vector_file.read_text(encoding="utf-8"))
            except Exception as e:
                self._backend_log(
                    logging.WARNING,
                    f"Failed to inspect vector index '{vector_file.name}': {e}",
                    run_id=run["run_id"],
                )
                continue
            embedding_dim = payload.get("embedding_dim")
            if embedding_dim is None:
                continue
            try:
                dims.add(int(embedding_dim))
            except (TypeError, ValueError):
                continue

        if len(dims) == 1:
            return {"embedding_dim": dims.pop()}
        if len(dims) > 1:
            self._backend_log(
                logging.WARNING,
                f"Detected inconsistent vector dimensions in working_dir: {sorted(dims)}",
                run_id=run["run_id"],
            )
        return {}

    def _embedding_profiles_match(self, expected: Dict[str, Any], actual: Dict[str, Any]) -> bool:
        normalized_expected = self._normalize_embedding_profile(expected)
        normalized_actual = self._normalize_embedding_profile(actual)
        if not normalized_expected or not normalized_actual:
            return False
        keys = set(normalized_expected.keys()).intersection(normalized_actual.keys())
        if not keys:
            return False
        return all(normalized_expected[key] == normalized_actual[key] for key in keys)

    def _persist_run_embedding_profile(self, run: Dict[str, Any], profile: Dict[str, Any], *, stage_id: Optional[str] = None):
        normalized = self._normalize_embedding_profile(profile)
        if not normalized:
            return

        config_snapshot = dict(run.get("config_snapshot", {}))
        if config_snapshot.get("embedding_profile") != normalized:
            config_snapshot["embedding_profile"] = normalized
            self.store.update_run(run["run_id"], {"config_snapshot": config_snapshot})

        working_dir = self._ensure_run_working_dir(run, stage_id=stage_id)
        profile_path = working_dir / "embedding_profile.json"
        profile_path.write_text(json.dumps(normalized, ensure_ascii=False, indent=2), encoding="utf-8")
        self._backend_log(
            logging.INFO,
            f"Persisted embedding profile: {normalized}",
            run_id=run["run_id"],
            stage_id=stage_id,
        )

    def _build_run_embedding_func(self, run: Dict[str, Any], *, stage_id: Optional[str] = None) -> EmbeddingFunc:
        if stage_id:
            stage_profile = self._stage_embedding_profile(run, stage_id)
        else:
            stage_profile = {}
        profile = self._normalize_embedding_profile(
            stage_profile or run.get("config_snapshot", {}).get("embedding_profile") or self._current_embedding_profile()
        )
        self._persist_run_embedding_profile(run, profile, stage_id=stage_id)

        async def run_embedding(texts: List[str]):
            try:
                return await self.embedding_func(
                    texts,
                    embedding_model=profile.get("embedding_model"),
                    base_url=profile.get("base_url"),
                )
            except TypeError:
                return await self.embedding_func(texts)

        return EmbeddingFunc(
            embedding_dim=profile.get("embedding_dim", 1536),
            max_token_size=8192,
            func=run_embedding,
        )

    def _reset_run_from_stage(
        self,
        run_id: str,
        from_stage_id: str,
        *,
        reason: str,
        clear_working_dir: bool = False,
    ):
        run = self.store.get_run(run_id)
        if run is None:
            return

        snapshot_payload = self._archive_existing_result_snapshot(
            run,
            from_stage_id=from_stage_id,
            reason=reason,
        )
        if snapshot_payload is not None:
            self.store.append_run_log(
                run_id,
                (
                    f"Archived prior result snapshot before reset: "
                    f"{snapshot_payload['snapshot_id']} ({snapshot_payload['artifact_count']} artifacts)"
                ),
                level="INFO",
                stage_id=from_stage_id,
                extra={
                    "snapshot_id": snapshot_payload["snapshot_id"],
                    "artifact_count": snapshot_payload["artifact_count"],
                },
            )
            self._backend_log(
                logging.INFO,
                (
                    f"Archived prior result snapshot before reset: "
                    f"snapshot_id={snapshot_payload['snapshot_id']} "
                    f"artifact_count={snapshot_payload['artifact_count']}"
                ),
                run_id=run_id,
                stage_id=from_stage_id,
            )

        reset_started = False
        result_stage_profiles = deepcopy(run.get("result_stage_profiles") or {})
        for stage in run.get("stages", []):
            if stage["stage_id"] == from_stage_id:
                reset_started = True
            if not reset_started:
                continue

            for artifact_id in stage.get("artifact_ids", []):
                artifact_path = self._stage_artifact_path(run, artifact_id)
                if artifact_path.exists():
                    artifact_path.unlink()

            self.store.update_stage(
                run_id,
                stage["stage_id"],
                {
                    "status": "PENDING",
                    "progress": 0,
                    "batch_total": 0,
                    "batch_done": 0,
                    "allow_resume": False,
                    "allow_rerun": False,
                    "artifact_ids": [],
                    "metrics": {},
                    "started_at": None,
                    "ended_at": None,
                    "duration_ms": 0,
                    "error_message": None,
                    "failed_items": [],
                    "checkpoint_path": None,
                },
            )
            if stage["stage_id"] in result_stage_profiles:
                result_stage_profiles.pop(stage["stage_id"], None)

        if not reset_started:
            raise ValueError(f"Stage '{from_stage_id}' does not exist in run '{run_id}'")

        working_dir = self._run_working_dir(run)
        if clear_working_dir and working_dir.exists():
            shutil.rmtree(working_dir)
            self._backend_log(
                logging.WARNING,
                f"Removed HyperRAG working directory during reset: {working_dir}",
                run_id=run_id,
                stage_id=from_stage_id,
            )

        self.store.update_run(run_id, {"result_stage_profiles": result_stage_profiles})
        self.store.update_run(
            run_id,
            {
                "status": "PENDING",
                "current_stage": from_stage_id,
                "ended_at": None,
            },
        )
        self.store.append_run_log(
            run_id,
            f"Run state was reset from {from_stage_id}: {reason}",
            level="WARNING",
            stage_id=from_stage_id,
            extra={"clear_working_dir": clear_working_dir},
        )
        self._backend_log(
            logging.WARNING,
            (
                f"Run state was reset from {from_stage_id}: {reason} "
                f"clear_working_dir={clear_working_dir}"
            ),
            run_id=run_id,
            stage_id=from_stage_id,
        )

    def _reconcile_run_embedding_profile_before_start(self, run: Dict[str, Any]) -> Dict[str, Any]:
        current_profile = self._stage_embedding_profile(run, "04_knowledge_build")
        existing_profile = self._detect_working_dir_embedding_profile(run)

        if existing_profile and not self._embedding_profiles_match(existing_profile, current_profile):
            reason = (
                "embedding profile changed, rebuilding knowledge index with current settings "
                f"(existing={existing_profile}, current={current_profile})"
            )
            self._reset_run_from_stage(
                run["run_id"],
                "04_knowledge_build",
                reason=reason,
                clear_working_dir=True,
            )
            run = self.store.get_run(run["run_id"]) or run

        self._persist_run_embedding_profile(run, current_profile, stage_id=run.get("current_stage"))
        return self.store.get_run(run["run_id"]) or run

    async def _run_pipeline(self, run_id: str):
        run = self.store.get_run(run_id)
        if run is None:
            return

        with scoped_logging_context(run_id=run_id):
            if run.get("started_at") is None:
                self.store.update_run(run_id, {"started_at": _now_iso()})
            self.store.update_run(run_id, {"status": "RUNNING"})
            self.store.append_run_log(run_id, "Run started", level="INFO")
            self._backend_log(logging.INFO, "Run execution loop started", run_id=run_id)

            try:
                while True:
                    run = self.store.get_run(run_id)
                    if run is None:
                        return
                    stages = run.get("stages", [])
                    next_stage = next(
                        (
                            stage
                            for stage in stages
                            if stage.get("status") in {"PENDING", "RUNNING", "WAITING_APPROVAL", "PAUSED", "FAILED"}
                        ),
                        None,
                    )
                    if next_stage is None:
                        self.store.update_run(run_id, {"status": "SUCCESS", "ended_at": _now_iso()})
                        self.store.append_run_log(run_id, "Run completed successfully", level="INFO")
                        self._backend_log(logging.INFO, "Run completed successfully", run_id=run_id)
                        return

                    if self._pause_requested(run_id):
                        self.store.update_run(run_id, {"status": "PAUSED"})
                        if next_stage.get("status") == "RUNNING":
                            self.store.update_stage(run_id, next_stage["stage_id"], {"status": "PAUSED"})
                        self.store.append_run_log(run_id, "Run paused", level="INFO", stage_id=next_stage["stage_id"])
                        self._backend_log(
                            logging.INFO,
                            "Run paused before executing next stage",
                            run_id=run_id,
                            stage_id=next_stage["stage_id"],
                        )
                        return

                    should_stop = await self._execute_stage(run, next_stage)
                    if should_stop:
                        return
            except Exception as e:
                current_run = self.store.get_run(run_id)
                current_stage = current_run.get("current_stage") if current_run else None
                if current_stage:
                    current_stage_state = self.store.get_stage(run_id, current_stage) or {}
                    self.store.update_stage(
                        run_id,
                        current_stage,
                        {
                            "status": "FAILED",
                            "error_message": str(e),
                            "ended_at": _now_iso(),
                            "duration_ms": _elapsed_ms(current_stage_state.get("started_at")),
                        },
                    )
                self.store.update_run(run_id, {"status": "FAILED", "ended_at": _now_iso()})
                self.store.append_run_log(run_id, f"Run failed: {e}", level="ERROR", stage_id=current_stage)
                self._backend_log(logging.ERROR, f"Run failed: {e}", run_id=run_id, stage_id=current_stage)

    async def _execute_stage(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        stage_id = stage["stage_id"]
        stage_name = stage["stage_name"]
        with scoped_logging_context(run_id=run["run_id"], stage_id=stage_id):
            self.store.update_run(run["run_id"], {"current_stage": stage_id, "status": "RUNNING"})
            self.store.update_stage(
                run["run_id"],
                stage_id,
                {
                    "status": "RUNNING",
                    "started_at": stage.get("started_at") or _now_iso(),
                    "error_message": None,
                },
            )
            stage = self.store.get_stage(run["run_id"], stage_id) or stage
            self.store.append_run_log(run["run_id"], f"Stage started: {stage_name}", stage_id=stage_id)
            self._backend_log(logging.INFO, f"Stage started: {stage_name}", run_id=run["run_id"], stage_id=stage_id)

            if stage_id == "01_dataset_import":
                return await self._run_stage_dataset_import(run, stage)
            if stage_id == "02_normalization":
                return await self._run_stage_normalization(run, stage)
            if stage_id == "03_context_dedup":
                return await self._run_stage_context_dedup(run, stage)
            if stage_id == "04_knowledge_build":
                return await self._run_stage_knowledge_build(run, stage)
            if stage_id == "05_question_generation":
                return await self._run_stage_question_generation(run, stage)
            if stage_id == "06_answer_generation":
                return await self._run_stage_answer_generation(run, stage)
            if stage_id == "07_scoring_evaluation":
                return await self._run_stage_scoring_evaluation(run, stage)
            if stage_id == "08_selection_evaluation":
                return await self._run_stage_selection_evaluation(run, stage)
            if stage_id == "09_result_summary":
                return await self._run_stage_result_summary(run, stage)

            self.store.update_run(run["run_id"], {"status": "WAITING_APPROVAL", "current_stage": stage_id})
            self.store.update_stage(
                run["run_id"],
                stage_id,
                {
                    "status": "WAITING_APPROVAL",
                    "allow_resume": True,
                },
            )
            self.store.append_run_log(
                run["run_id"],
                f"Stage '{stage_name}' is reserved for later implementation",
                level="INFO",
                stage_id=stage_id,
            )
            return True

    async def _run_stage_dataset_import(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        dataset = self.store.get_dataset(run["dataset_id"])
        if not dataset or not dataset.get("files"):
            self._backend_log(
                logging.ERROR,
                "Dataset import failed because dataset metadata contains no files",
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )
            raise ValueError("Dataset has no uploaded files. Please upload files before starting the run")
        self._backend_log(
            logging.INFO,
            f"Dataset import pre-check: dataset_id={dataset['dataset_id']} file_count={dataset.get('file_count', 0)}",
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "status": "SUCCESS",
                "ended_at": _now_iso(),
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "progress": 100,
                "metrics": {
                    "file_count": dataset.get("file_count", 0),
                    "raw_size_bytes": dataset.get("raw_size_bytes", 0),
                },
            },
        )
        self.store.append_run_log(run["run_id"], "Dataset import stage finished", stage_id=stage["stage_id"])
        self._backend_log(logging.INFO, "Dataset import stage finished", run_id=run["run_id"], stage_id=stage["stage_id"])
        return False

    async def _run_stage_normalization(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        dataset = self.store.get_dataset(run["dataset_id"])
        normalized_path = Path(dataset["paths"]["normalized"]) / "normalized.jsonl"
        records: List[Dict[str, Any]] = []
        eval_samples: List[Dict[str, Any]] = []
        schema_counts: Dict[str, int] = {}

        for index, file_info in enumerate(dataset.get("files", [])):
            file_path = Path(file_info["path"])
            suffix = file_path.suffix.lower()
            self._backend_log(
                logging.INFO,
                f"Normalizing file: filename={file_info['filename']} suffix={suffix}",
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )
            if suffix == ".jsonl":
                with open(file_path, "r", encoding="utf-8") as f:
                    for line_number, line in enumerate(f, start=1):
                        line = line.strip()
                        if not line:
                            continue
                        item = json.loads(line)
                        normalized = normalize_jsonl_item(
                            item,
                            dataset_id=dataset["dataset_id"],
                            filename=file_info["filename"],
                            line_number=line_number,
                            file_id=file_info["file_id"],
                        )
                        schema = str(normalized.get("schema") or "unknown")
                        schema_counts[schema] = schema_counts.get(schema, 0) + 1
                        records.extend(normalized.get("records") or [])
                        eval_sample = normalized.get("eval_sample")
                        if isinstance(eval_sample, dict) and eval_sample.get("question"):
                            eval_samples.append(eval_sample)
            elif suffix in {".txt", ".md"}:
                content = file_path.read_text(encoding="utf-8")
                if content.strip():
                    records.append(
                        {
                            "source_id": f"{file_info['file_id']}_{index}",
                            "context": content,
                            "meta": {
                                "filename": file_info["filename"],
                                "dataset_id": dataset["dataset_id"],
                            },
                        }
                    )
            else:
                self._backend_log(
                    logging.ERROR,
                    f"Unsupported file type during normalization: {suffix}",
                    run_id=run["run_id"],
                    stage_id=stage["stage_id"],
                )
                raise ValueError(f"Unsupported file type for normalization: {suffix}")

        normalized_path.parent.mkdir(parents=True, exist_ok=True)
        with open(normalized_path, "w", encoding="utf-8") as f:
            for record in records:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")

        if eval_samples:
            eval_samples_path = self._eval_samples_path(run)
            _write_json(eval_samples_path, eval_samples)
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name=eval_samples_path.name,
                source_path=eval_samples_path,
                artifact_type="json",
            )

        self.store.update_dataset(
            dataset["dataset_id"],
            {
                "status": "normalized",
                "normalized_summary": {
                    "record_count": len(records),
                    "context_count": len(records),
                    "eval_sample_count": len(eval_samples),
                    "normalized_path": str(normalized_path),
                    "schema_counts": schema_counts,
                },
            },
        )
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="02_normalized.jsonl",
            source_path=normalized_path,
            artifact_type="jsonl",
        )
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "status": "SUCCESS",
                "ended_at": _now_iso(),
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "progress": 100,
                "metrics": {
                    "record_count": len(records),
                    "eval_sample_count": len(eval_samples),
                    "schema_count": len(schema_counts),
                },
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Normalized {len(records)} records and {len(eval_samples)} eval samples",
            stage_id=stage["stage_id"],
            extra={"schema_counts": schema_counts},
        )
        self._backend_log(
            logging.INFO,
            (
                f"Normalization finished with record_count={len(records)} "
                f"eval_sample_count={len(eval_samples)} schema_counts={schema_counts}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return False

    async def _run_stage_context_dedup(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        dataset = self.store.get_dataset(run["dataset_id"])
        normalized_path = Path(dataset["paths"]["normalized"]) / "normalized.jsonl"
        if not normalized_path.exists():
            raise ValueError("Normalized dataset not found")

        contexts: List[str] = []
        total_context_count = 0
        seen = set()
        with open(normalized_path, "r", encoding="utf-8") as f:
            for line in f:
                line = line.strip()
                if not line:
                    continue
                item = json.loads(line)
                context = item.get("context")
                if context:
                    total_context_count += 1
                    if context not in seen:
                        seen.add(context)
                        contexts.append(context)

        unique_contexts_path = self._stage_artifact_path(run, "03_unique_contexts.json")
        _write_json(unique_contexts_path, contexts)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="03_unique_contexts.json",
            source_path=unique_contexts_path,
            artifact_type="json",
        )
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "status": "SUCCESS",
                "ended_at": _now_iso(),
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "progress": 100,
                "metrics": {
                    "context_count": len(contexts),
                    "dedup_ratio": round(len(contexts) / max(total_context_count, 1), 4),
                    "duplicates_removed": max(total_context_count - len(contexts), 0),
                },
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Context dedup finished, unique contexts: {len(contexts)}",
            stage_id=stage["stage_id"],
        )
        self._backend_log(
            logging.INFO,
            (
                f"Context dedup finished: unique_contexts={len(contexts)} "
                f"total_contexts={total_context_count}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return False

    async def _run_stage_knowledge_build(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        return await self._execute_batched_stage(
            run,
            stage,
            prepare_func=self._prepare_step1_batches,
            process_batch_func=self._process_step1_batch,
            finalize_func=self._finalize_step1,
        )

    async def _run_stage_question_generation(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        return await self._execute_batched_stage(
            run,
            stage,
            prepare_func=self._prepare_step2_batches,
            process_batch_func=self._process_step2_batch,
            finalize_func=None,
        )

    async def _run_stage_answer_generation(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        return await self._execute_batched_stage(
            run,
            stage,
            prepare_func=self._prepare_step3_batches,
            process_batch_func=self._process_step3_batch,
            finalize_func=None,
        )

    async def _run_stage_scoring_evaluation(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        return await self._execute_batched_stage(
            run,
            stage,
            prepare_func=self._prepare_step4_batches,
            process_batch_func=self._process_step4_batch,
            finalize_func=self._finalize_step4,
        )

    async def _run_stage_selection_evaluation(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        return await self._execute_batched_stage(
            run,
            stage,
            prepare_func=self._prepare_step5_batches,
            process_batch_func=self._process_step5_batch,
            finalize_func=self._finalize_step5,
        )

    async def _run_stage_result_summary(self, run: Dict[str, Any], stage: Dict[str, Any]) -> bool:
        await self._finalize_step6(run, stage)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "status": "SUCCESS",
                "ended_at": _now_iso(),
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "progress": 100,
                "allow_resume": False,
            },
        )
        self.store.append_run_log(run["run_id"], "Result summary generated", stage_id=stage["stage_id"])
        self._backend_log(
            logging.INFO,
            "Result summary stage finished",
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        self._persist_result_stage_profile(run["run_id"], stage["stage_id"])
        return False

    async def _execute_batched_stage(
        self,
        run: Dict[str, Any],
        stage: Dict[str, Any],
        *,
        prepare_func: Callable[[Dict[str, Any], Dict[str, Any]], Awaitable[Dict[str, Any]]],
        process_batch_func: Callable[[Dict[str, Any], Dict[str, Any], Dict[str, Any]], Awaitable[None]],
        finalize_func: Optional[Callable[[Dict[str, Any], Dict[str, Any]], Awaitable[None]]],
    ) -> bool:
        stage_id = stage["stage_id"]
        stage_state = stage
        if stage_state.get("batch_total", 0) == 0:
            stage_state = await prepare_func(run, stage_state)

        batch_total = stage_state.get("batch_total", 0)
        batch_done = stage_state.get("batch_done", 0)
        if batch_total == 0:
            self.store.update_stage(
                run["run_id"],
                stage_id,
                {
                    "status": "SUCCESS",
                    "ended_at": _now_iso(),
                    "duration_ms": _elapsed_ms(stage_state.get("started_at")),
                    "progress": 100,
                },
            )
            if stage_id in RESULT_SNAPSHOT_STAGE_IDS:
                self._persist_result_stage_profile(run["run_id"], stage_id)
            return False

        mode = self._get_mode(run["run_id"])
        auto_continue = bool(run.get("config_snapshot", {}).get("auto_continue", False))
        max_batches = batch_total - batch_done
        if mode == "single_batch":
            max_batches = 1
        elif mode == "continue_all":
            max_batches = batch_total - batch_done
        elif mode == "auto" and not auto_continue:
            max_batches = 1

        for _ in range(max_batches):
            if self._pause_requested(run["run_id"]):
                self.store.update_stage(
                    run["run_id"],
                    stage_id,
                    {
                        "status": "PAUSED",
                        "allow_resume": True,
                        "duration_ms": _elapsed_ms(stage_state.get("started_at")),
                    },
                )
                self.store.update_run(run["run_id"], {"status": "PAUSED", "current_stage": stage_id})
                self._backend_log(logging.INFO, "Batched stage paused", run_id=run["run_id"], stage_id=stage_id)
                return True

            stage_state = self.store.get_stage(run["run_id"], stage_id)
            if stage_state is None:
                raise ValueError(f"Stage '{stage_id}' disappeared during execution")
            if stage_state.get("batch_done", 0) >= stage_state.get("batch_total", 0):
                break
            self._backend_log(
                logging.INFO,
                (
                    f"Processing batch {stage_state.get('batch_done', 0) + 1}/"
                    f"{stage_state.get('batch_total', 0)} mode={mode}"
                ),
                run_id=run["run_id"],
                stage_id=stage_id,
            )
            await process_batch_func(run, stage_state, stage_state)

        stage_state = self.store.get_stage(run["run_id"], stage_id)
        if stage_state.get("batch_done", 0) >= stage_state.get("batch_total", 0):
            if finalize_func is not None:
                await finalize_func(run, stage_state)
            self.store.update_stage(
                run["run_id"],
                stage_id,
                {
                    "status": "SUCCESS",
                    "ended_at": _now_iso(),
                    "duration_ms": _elapsed_ms(stage_state.get("started_at")),
                    "progress": 100,
                    "allow_resume": False,
                },
            )
            self.store.append_run_log(
                run["run_id"],
                f"Stage finished: {stage['stage_name']}",
                stage_id=stage_id,
            )
            self._backend_log(
                logging.INFO,
                "Batched stage finished successfully",
                run_id=run["run_id"],
                stage_id=stage_id,
            )
            if stage_id in RESULT_SNAPSHOT_STAGE_IDS:
                self._persist_result_stage_profile(run["run_id"], stage_id)
            if mode in {"single_batch", "continue_all"}:
                next_stage = next(
                    (
                        item
                        for item in self.store.get_run(run["run_id"]).get("stages", [])
                        if item["stage_id"] > stage_id and item["status"] == "PENDING"
                    ),
                    None,
                )
                if next_stage and next_stage.get("batchable"):
                    self.store.update_stage(
                        run["run_id"],
                        next_stage["stage_id"],
                        {
                            "status": "WAITING_APPROVAL",
                            "allow_resume": True,
                        },
                    )
                    self.store.update_run(
                        run["run_id"],
                        {"status": "WAITING_APPROVAL", "current_stage": next_stage["stage_id"]},
                    )
                    self._backend_log(
                        logging.INFO,
                        f"Next batchable stage is waiting for approval: {next_stage['stage_id']}",
                        run_id=run["run_id"],
                        stage_id=next_stage["stage_id"],
                    )
                    return True
            return False

        self.store.update_stage(
            run["run_id"],
            stage_id,
            {
                "status": "WAITING_APPROVAL",
                "allow_resume": True,
                "duration_ms": _elapsed_ms(stage_state.get("started_at")),
            },
        )
        self.store.update_run(run["run_id"], {"status": "WAITING_APPROVAL", "current_stage": stage_id})
        self.store.append_run_log(
            run["run_id"],
            f"Stage waiting approval after batch progress {stage_state.get('batch_done')}/{stage_state.get('batch_total')}",
            stage_id=stage_id,
        )
        self._backend_log(
            logging.INFO,
            (
                f"Batched stage waiting approval after "
                f"{stage_state.get('batch_done')}/{stage_state.get('batch_total')} batches"
            ),
            run_id=run["run_id"],
            stage_id=stage_id,
        )
        return True

    def _response_artifact_path(self, run: Dict[str, Any], mode: str) -> Path:
        return self._stage_artifact_path(run, f"06_responses_{mode}.json")

    def _scoring_artifact_path(self, run: Dict[str, Any], mode: str) -> Path:
        return self._stage_artifact_path(run, f"07_scoring_{mode}.json")

    def _build_response_lookup(self, entries: List[Dict[str, Any]]) -> Dict[int, Dict[str, Any]]:
        lookup: Dict[int, Dict[str, Any]] = {}
        for index, entry in enumerate(entries):
            if not isinstance(entry, dict):
                continue
            question_index = _coerce_int(entry.get("question_index", index), default=index, minimum=0)
            lookup[question_index] = entry
        return lookup

    def _parse_scoring_result(self, raw_response: str) -> Dict[str, Any]:
        payload = _extract_json_payload(raw_response)
        criteria = {}
        for criterion in SCORING_CRITERIA:
            item = payload.get(criterion, {}) if isinstance(payload, dict) else {}
            criteria[criterion] = {
                "explanation": str(item.get("Explanation") or item.get("explanation") or ""),
                "level": _coerce_int(item.get("Level"), default=0, minimum=0, maximum=5),
                "score": _coerce_int(item.get("Score"), default=0, minimum=0, maximum=100),
            }
        average_score = round(
            sum(item["score"] for item in criteria.values()) / max(len(criteria), 1),
            2,
        )
        return {
            "criteria": criteria,
            "average_score": average_score,
            "raw_response": raw_response,
        }

    def _normalize_selection_winner(self, winner: Any) -> str:
        normalized = str(winner or "").strip().lower()
        if normalized in {"answer 1", "answer1", "1", "a"}:
            return "answer_1"
        if normalized in {"answer 2", "answer2", "2", "b"}:
            return "answer_2"
        if normalized == "tie":
            return "tie"
        return ""

    def _parse_selection_result(self, raw_response: str) -> Dict[str, Any]:
        payload = _extract_json_payload(raw_response)
        criteria = {}
        answer_1_wins = 0
        answer_2_wins = 0
        tie_count = 0

        for criterion in SELECTION_CRITERIA:
            item = payload.get(criterion, {}) if isinstance(payload, dict) else {}
            winner = self._normalize_selection_winner(item.get("Winner"))
            if winner == "answer_1":
                answer_1_wins += 1
            elif winner == "answer_2":
                answer_2_wins += 1
            else:
                tie_count += 1
                winner = "tie"
            criteria[criterion] = {
                "winner": winner,
                "explanation": str(item.get("Explanation") or item.get("explanation") or ""),
            }

        overall_winner = self._normalize_selection_winner(
            payload.get("Overall Winner") if isinstance(payload, dict) else None
        )
        if not overall_winner:
            if answer_1_wins > answer_2_wins:
                overall_winner = "answer_1"
            elif answer_2_wins > answer_1_wins:
                overall_winner = "answer_2"
            else:
                overall_winner = "tie"

        return {
            "criteria": criteria,
            "answer_1_wins": answer_1_wins,
            "answer_2_wins": answer_2_wins,
            "tie_count": tie_count,
            "overall_winner": overall_winner,
            "raw_response": raw_response,
        }

    async def _prepare_step1_batches(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        unique_contexts_path = self._stage_artifact_path(run, "03_unique_contexts.json")
        unique_contexts = _read_json(unique_contexts_path, default=[])
        stage_config = self._stage_config(run, stage["stage_id"])
        batch_size = _coerce_int((stage_config.get("params") or {}).get("batch_size"), default=10, minimum=1)
        batches = []
        for batch_id, start in enumerate(range(0, len(unique_contexts), batch_size), start=1):
            end = min(start + batch_size, len(unique_contexts))
            batches.append({"batch_id": batch_id, "start": start, "end": end})

        manifest_path = self._stage_artifact_path(run, "04_build_batches.json")
        _write_json(manifest_path, batches)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="04_build_batches.json",
            source_path=manifest_path,
            artifact_type="json",
        )
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_total": len(batches),
                "batch_done": stage.get("batch_done", 0),
                "progress": 0,
                "checkpoint_path": str(manifest_path),
                "metrics": {
                    **stage.get("metrics", {}),
                    "context_count": len(unique_contexts),
                    "build_batch_size": batch_size,
                },
            },
        )
        self._backend_log(
            logging.INFO,
            f"Prepared knowledge build batches: batch_total={len(batches)} batch_size={batch_size}",
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return self.store.get_stage(run["run_id"], stage["stage_id"])

    async def _process_step1_batch(self, run: Dict[str, Any], stage: Dict[str, Any], _: Dict[str, Any]):
        manifest = _read_json(Path(stage["checkpoint_path"]), default=[])
        batch_index = stage.get("batch_done", 0)
        batch_def = manifest[batch_index]
        unique_contexts = _read_json(self._stage_artifact_path(run, "03_unique_contexts.json"), default=[])
        batch_contexts = unique_contexts[batch_def["start"] : batch_def["end"]]
        failed_items = list(stage.get("failed_items", []))

        working_dir = self._ensure_run_working_dir(run, stage_id=stage["stage_id"])
        rag = self._build_run_hyperrag(run, stage_id=stage["stage_id"], working_dir=working_dir)

        start_time = datetime.now()
        batch_success_count = len(batch_contexts)
        batch_failed_count = 0
        try:
            await rag.ainsert(batch_contexts)
        except Exception as batch_error:
            if not _is_content_moderation_error(batch_error):
                raise

            batch_success_count = 0
            batch_failed_count = 0
            self.store.append_run_log(
                run["run_id"],
                (
                    f"Knowledge build batch hit content moderation, fallback to single-item insert: "
                    f"batch={batch_def['batch_id']} index_range={batch_def['start']}-{batch_def['end']}"
                ),
                stage_id=stage["stage_id"],
                level="WARNING",
                extra={
                    "batch_id": batch_def["batch_id"],
                    "start": batch_def["start"],
                    "end": batch_def["end"],
                    "error": str(batch_error),
                },
            )
            self._backend_log(
                logging.WARNING,
                (
                    f"Knowledge build batch hit content moderation, retrying per item: "
                    f"batch={batch_def['batch_id']} start={batch_def['start']} end={batch_def['end']}"
                ),
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )

            for offset, context in enumerate(batch_contexts):
                context_index = batch_def["start"] + offset
                try:
                    await rag.ainsert([context])
                    batch_success_count += 1
                except Exception as item_error:
                    if not _is_content_moderation_error(item_error):
                        raise
                    batch_failed_count += 1
                    failed_record = {
                        "index": context_index,
                        "batch_id": batch_def["batch_id"],
                        "error_code": "data_inspection_failed",
                        "error": str(item_error),
                        "context_preview": _context_preview(context),
                    }
                    failed_items.append(failed_record)
                    self.store.append_run_log(
                        run["run_id"],
                        f"Knowledge build item skipped by content moderation: index={context_index}",
                        stage_id=stage["stage_id"],
                        level="WARNING",
                        extra=failed_record,
                    )
                    self._backend_log(
                        logging.WARNING,
                        (
                            f"Knowledge build item skipped by content moderation: index={context_index} "
                            f"batch={batch_def['batch_id']}"
                        ),
                        run_id=run["run_id"],
                        stage_id=stage["stage_id"],
                    )
        duration_ms = int((datetime.now() - start_time).total_seconds() * 1000)
        new_batch_done = batch_index + 1
        progress = round(new_batch_done * 100 / max(stage.get("batch_total", 1), 1), 2)

        metrics = dict(stage.get("metrics", {}))
        metrics["last_batch_duration_ms"] = duration_ms
        metrics["last_batch_size"] = len(batch_contexts)
        metrics["last_batch_success_count"] = batch_success_count
        metrics["last_batch_failed_count"] = batch_failed_count
        metrics["failed_count"] = len(failed_items)

        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_done": new_batch_done,
                "progress": progress,
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "metrics": metrics,
                "failed_items": failed_items,
                "allow_resume": new_batch_done < stage.get("batch_total", 0),
            },
        )
        self.store.append_run_log(
            run["run_id"],
            (
                f"Knowledge build batch finished: {new_batch_done}/{stage.get('batch_total')} "
                f"({batch_success_count} success, {batch_failed_count} skipped)"
            ),
            stage_id=stage["stage_id"],
            extra={
                "duration_ms": duration_ms,
                "batch_size": len(batch_contexts),
                "success_count": batch_success_count,
                "failed_count": batch_failed_count,
            },
        )
        self._backend_log(
            logging.INFO,
            (
                f"Knowledge build batch finished: batch={new_batch_done}/{stage.get('batch_total')} "
                f"items={len(batch_contexts)} success_count={batch_success_count} "
                f"failed_count={batch_failed_count} duration_ms={duration_ms}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _finalize_step1(self, run: Dict[str, Any], stage: Dict[str, Any]):
        working_dir = self._ensure_run_working_dir(run, stage_id=stage["stage_id"])
        if working_dir.exists():
            manifest = {
                "working_dir": str(working_dir),
                "files": sorted([item.name for item in working_dir.iterdir() if item.is_file()]),
            }
            manifest_path = self._stage_artifact_path(run, "04_build_output_manifest.json")
            _write_json(manifest_path, manifest)
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name="04_build_output_manifest.json",
                source_path=manifest_path,
                artifact_type="json",
            )

    async def _prepare_step2_batches(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        eval_samples = _read_json(self._eval_samples_path(run), default=[])
        questions_path = self._stage_artifact_path(run, "05_questions.json")
        refs_path = self._stage_artifact_path(run, "05_questions_ref.json")
        gold_answers_path = self._gold_answers_path(run)
        eval_snapshot_path = self._stage_artifact_path(run, "05_eval_samples.json")

        if eval_samples:
            questions = [str(item.get("question") or "") for item in eval_samples if str(item.get("question") or "").strip()]
            refs = [str(item.get("reference_context") or item.get("full_context") or "") for item in eval_samples if str(item.get("question") or "").strip()]
            gold_answers = [item.get("answers") or [] for item in eval_samples if str(item.get("question") or "").strip()]
            filtered_samples = [item for item in eval_samples if str(item.get("question") or "").strip()]

            _write_json(questions_path, questions)
            _write_json(refs_path, refs)
            _write_json(gold_answers_path, gold_answers)
            _write_json(eval_snapshot_path, filtered_samples)

            for artifact_name, artifact_path in (
                (questions_path.name, questions_path),
                (refs_path.name, refs_path),
                (gold_answers_path.name, gold_answers_path),
                (eval_snapshot_path.name, eval_snapshot_path),
            ):
                self.store.register_artifact(
                    run["run_id"],
                    stage_id=stage["stage_id"],
                    artifact_name=artifact_name,
                    source_path=artifact_path,
                    artifact_type="json",
                )

            self.store.update_stage(
                run["run_id"],
                stage["stage_id"],
                {
                    "batch_total": 0,
                    "batch_done": 0,
                    "checkpoint_path": None,
                    "metrics": {
                        **stage.get("metrics", {}),
                        "question_count": len(questions),
                        "question_source": "dataset_gold",
                        "gold_answer_count": len(gold_answers),
                    },
                },
            )
            self._backend_log(
                logging.INFO,
                f"Using benchmark dataset questions directly: question_count={len(questions)}",
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )
            return self.store.get_stage(run["run_id"], stage["stage_id"])

        unique_contexts = _read_json(self._stage_artifact_path(run, "03_unique_contexts.json"), default=[])
        stage_config = self._stage_config(run, stage["stage_id"])
        params = stage_config.get("params") or {}
        question_stage = _coerce_int(params.get("question_stage"), default=2, minimum=1, maximum=3)
        target_count = _coerce_int(params.get("question_target_count"), default=20, minimum=1)
        batch_size = _coerce_int(params.get("batch_size"), default=5, minimum=1)
        window_size = _coerce_int(params.get("reference_window_size"), default=3, minimum=1)
        max_idx = max(len(unique_contexts) - window_size + 1, 1)
        references = []
        for idx in range(target_count):
            start = idx % max_idx
            context = "".join(unique_contexts[start : start + window_size]) if unique_contexts else ""
            references.append({"index": idx, "reference": context, "question_stage": question_stage})

        manifest_path = self._stage_artifact_path(run, "05_question_batches.json")
        _write_json(manifest_path, references)
        if not questions_path.exists():
            _write_json(questions_path, [])
        if not refs_path.exists():
            _write_json(refs_path, [])
        self.store.register_artifact(run["run_id"], stage_id=stage["stage_id"], artifact_name="05_question_batches.json", source_path=manifest_path, artifact_type="json")
        self.store.register_artifact(run["run_id"], stage_id=stage["stage_id"], artifact_name="05_questions.json", source_path=questions_path, artifact_type="json")
        self.store.register_artifact(run["run_id"], stage_id=stage["stage_id"], artifact_name="05_questions_ref.json", source_path=refs_path, artifact_type="json")
        batch_total = math.ceil(len(references) / batch_size) if references else 0
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_total": batch_total,
                "batch_done": stage.get("batch_done", 0),
                "checkpoint_path": str(manifest_path),
                "metrics": {
                    **stage.get("metrics", {}),
                    "question_target_count": target_count,
                    "question_batch_size": batch_size,
                    "reference_window_size": window_size,
                },
            },
        )
        self._backend_log(
            logging.INFO,
            f"Prepared question batches: batch_total={batch_total} batch_size={batch_size}",
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return self.store.get_stage(run["run_id"], stage["stage_id"])

    async def _process_step2_batch(self, run: Dict[str, Any], stage: Dict[str, Any], _: Dict[str, Any]):
        manifest = _read_json(Path(stage["checkpoint_path"]), default=[])
        batch_size = int(stage.get("metrics", {}).get("question_batch_size", 5))
        batch_index = stage.get("batch_done", 0)
        start = batch_index * batch_size
        end = min(start + batch_size, len(manifest))
        batch_items = manifest[start:end]
        questions = _read_json(self._stage_artifact_path(run, "05_questions.json"), default=[])
        refs = _read_json(self._stage_artifact_path(run, "05_questions_ref.json"), default=[])
        failed_items = list(stage.get("failed_items", []))
        stage_config = self._stage_config(run, stage["stage_id"])
        prompt_template = str(stage_config.get("prompt_template") or QUESTION_PROMPTS[2])

        for item in batch_items:
            prompt = prompt_template.format(context=item["reference"])
            response = await self._call_stage_llm(run, stage["stage_id"], prompt)
            match = re.findall(r'"Question"\s*:\s*"(.*?)"', response, flags=re.DOTALL)
            if not match:
                failed_items.append({"index": item["index"], "error": "question_parse_failed"})
                continue
            questions.append(match[0])
            refs.append(item["reference"])

        _write_json(self._stage_artifact_path(run, "05_questions.json"), questions)
        _write_json(self._stage_artifact_path(run, "05_questions_ref.json"), refs)

        new_batch_done = batch_index + 1
        progress = round(new_batch_done * 100 / max(stage.get("batch_total", 1), 1), 2)
        metrics = dict(stage.get("metrics", {}))
        metrics["question_count"] = len(questions)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_done": new_batch_done,
                "progress": progress,
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "failed_items": failed_items,
                "metrics": metrics,
                "allow_resume": new_batch_done < stage.get("batch_total", 0),
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Question batch finished: {new_batch_done}/{stage.get('batch_total')}",
            stage_id=stage["stage_id"],
            extra={"question_count": len(questions), "failed_count": len(failed_items)},
        )
        self._backend_log(
            logging.INFO,
            (
                f"Question batch finished: batch={new_batch_done}/{stage.get('batch_total')} "
                f"question_count={len(questions)} failed_count={len(failed_items)}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _prepare_step3_batches(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        questions = _read_json(self._stage_artifact_path(run, "05_questions.json"), default=[])
        if not questions:
            raise ValueError("Questions artifact is empty, please finish question generation first")
        stage_config = self._stage_config(run, stage["stage_id"])
        params = stage_config.get("params") or {}
        modes = list(params.get("answer_modes") or ["llm", "naive", "graph", "hyper"])
        batch_size = _coerce_int(params.get("batch_size"), default=5, minimum=1)
        tasks = []
        for mode in modes:
            for question_index, question in enumerate(questions):
                tasks.append({"mode": mode, "question_index": question_index, "question": question})
            result_path = self._stage_artifact_path(run, f"06_responses_{mode}.json")
            if not result_path.exists():
                _write_json(result_path, [])
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name=f"06_responses_{mode}.json",
                source_path=result_path,
                artifact_type="json",
            )
        manifest_path = self._stage_artifact_path(run, "06_answer_batches.json")
        _write_json(manifest_path, tasks)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="06_answer_batches.json",
            source_path=manifest_path,
            artifact_type="json",
        )
        batch_total = math.ceil(len(tasks) / batch_size) if tasks else 0
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_total": batch_total,
                "batch_done": stage.get("batch_done", 0),
                "checkpoint_path": str(manifest_path),
                "metrics": {
                    **stage.get("metrics", {}),
                    "response_batch_size": batch_size,
                    "mode_count": len(modes),
                    "question_count": len(questions),
                },
            },
        )
        self._backend_log(
            logging.INFO,
            f"Prepared answer batches: batch_total={batch_total} batch_size={batch_size} mode_count={len(modes)}",
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return self.store.get_stage(run["run_id"], stage["stage_id"])

    async def _process_step3_batch(self, run: Dict[str, Any], stage: Dict[str, Any], _: Dict[str, Any]):
        manifest = _read_json(Path(stage["checkpoint_path"]), default=[])
        batch_size = int(stage.get("metrics", {}).get("response_batch_size", 5))
        batch_index = stage.get("batch_done", 0)
        start = batch_index * batch_size
        end = min(start + batch_size, len(manifest))
        batch_items = manifest[start:end]
        failed_items = list(stage.get("failed_items", []))

        working_dir = self._ensure_run_working_dir(run, stage_id=stage["stage_id"])
        rag = self._build_run_hyperrag(run, stage_id=stage["stage_id"], working_dir=working_dir)
        stage_config = self._stage_config(run, stage["stage_id"])
        query_config = stage_config.get("query") or {}

        for item in batch_items:
            result_path = self._stage_artifact_path(run, f"06_responses_{item['mode']}.json")
            results = _read_json(result_path, default=[])
            try:
                result = await rag.aquery(
                    item["question"],
                    self._build_query_param(
                        mode=item["mode"],
                        top_k=_coerce_int(query_config.get("top_k"), default=60, minimum=1),
                        max_token_for_text_unit=_coerce_int(
                            query_config.get("max_token_for_text_unit"),
                            default=1600,
                            minimum=1,
                        ),
                        max_token_for_entity_context=_coerce_int(
                            query_config.get("max_token_for_entity_context"),
                            default=300,
                            minimum=1,
                        ),
                        max_token_for_relation_context=_coerce_int(
                            query_config.get("max_token_for_relation_context"),
                            default=1600,
                            minimum=1,
                        ),
                        only_need_context=_coerce_bool(query_config.get("only_need_context"), default=False),
                        response_type=str(query_config.get("response_type") or "Multiple Paragraphs"),
                        return_type="json",
                    ),
                )
                results.append(
                    {
                        "query": item["question"],
                        "question_index": item["question_index"],
                        "mode": item["mode"],
                        "result": result,
                    }
                )
                _write_json(result_path, results)
            except Exception as e:
                failed_items.append(
                    {
                        "mode": item["mode"],
                        "question_index": item["question_index"],
                        "error": str(e),
                    }
                )

        new_batch_done = batch_index + 1
        progress = round(new_batch_done * 100 / max(stage.get("batch_total", 1), 1), 2)
        metrics = dict(stage.get("metrics", {}))
        metrics["response_task_count"] = len(manifest)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_done": new_batch_done,
                "progress": progress,
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "failed_items": failed_items,
                "metrics": metrics,
                "allow_resume": new_batch_done < stage.get("batch_total", 0),
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Answer batch finished: {new_batch_done}/{stage.get('batch_total')}",
            stage_id=stage["stage_id"],
            extra={"failed_count": len(failed_items)},
        )
        self._backend_log(
            logging.INFO,
            (
                f"Answer batch finished: batch={new_batch_done}/{stage.get('batch_total')} "
                f"failed_count={len(failed_items)}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _prepare_step4_batches(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        questions = _read_json(self._stage_artifact_path(run, "05_questions.json"), default=[])
        refs = _read_json(self._stage_artifact_path(run, "05_questions_ref.json"), default=[])
        modes = self._answer_modes(run)
        stage_config = self._stage_config(run, stage["stage_id"])
        batch_size = _coerce_int((stage_config.get("params") or {}).get("batch_size"), default=5, minimum=1)
        batch_size = max(batch_size, 1)

        scoring_tasks = []
        missing_response_count = 0
        available_mode_count = 0

        for mode in modes:
            response_entries = _read_json(self._response_artifact_path(run, mode), default=[])
            response_lookup = self._build_response_lookup(response_entries)
            if response_lookup:
                available_mode_count += 1

            scoring_path = self._scoring_artifact_path(run, mode)
            if not scoring_path.exists():
                _write_json(scoring_path, [])
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name=scoring_path.name,
                source_path=scoring_path,
                artifact_type="json",
            )

            for question_index, question in enumerate(questions):
                response_entry = response_lookup.get(question_index)
                if response_entry is None:
                    missing_response_count += 1
                    continue
                scoring_tasks.append(
                    {
                        "mode": mode,
                        "question_index": question_index,
                        "question": question,
                        "reference": refs[question_index] if question_index < len(refs) else "",
                        "answer": _answer_to_text(response_entry.get("result")),
                    }
                )

        if not scoring_tasks:
            raise ValueError("No generated answers found for scoring evaluation")

        manifest_path = self._stage_artifact_path(run, "07_scoring_batches.json")
        _write_json(manifest_path, scoring_tasks)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="07_scoring_batches.json",
            source_path=manifest_path,
            artifact_type="json",
        )

        batch_total = math.ceil(len(scoring_tasks) / batch_size)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_total": batch_total,
                "batch_done": stage.get("batch_done", 0),
                "checkpoint_path": str(manifest_path),
                "metrics": {
                    **stage.get("metrics", {}),
                    "eval_batch_size": batch_size,
                    "task_count": len(scoring_tasks),
                    "mode_count": available_mode_count,
                    "missing_response_count": missing_response_count,
                },
            },
        )
        self._backend_log(
            logging.INFO,
            (
                f"Prepared scoring batches: batch_total={batch_total} batch_size={batch_size} "
                f"task_count={len(scoring_tasks)} missing_response_count={missing_response_count}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return self.store.get_stage(run["run_id"], stage["stage_id"])

    async def _process_step4_batch(self, run: Dict[str, Any], stage: Dict[str, Any], _: Dict[str, Any]):
        manifest = _read_json(Path(stage["checkpoint_path"]), default=[])
        batch_size = int(stage.get("metrics", {}).get("eval_batch_size", 5))
        batch_index = stage.get("batch_done", 0)
        start = batch_index * batch_size
        end = min(start + batch_size, len(manifest))
        batch_items = manifest[start:end]
        failed_items = list(stage.get("failed_items", []))
        batch_success_count = 0
        prompt_template = str((self._stage_config(run, stage["stage_id"]).get("prompt_template") or SCORING_PROMPT))

        for item in batch_items:
            result_path = self._scoring_artifact_path(run, item["mode"])
            results = _read_json(result_path, default=[])
            try:
                prompt = prompt_template.format(
                    question=item["question"],
                    reference=item["reference"],
                    answer=item["answer"],
                )
                response = await self._call_stage_llm(run, stage["stage_id"], prompt)
                parsed = self._parse_scoring_result(response)
                results.append(
                    {
                        "mode": item["mode"],
                        "question_index": item["question_index"],
                        "question": item["question"],
                        "reference": item["reference"],
                        "answer": item["answer"],
                        **parsed,
                    }
                )
                _write_json(result_path, results)
                batch_success_count += 1
            except Exception as e:
                failed_items.append(
                    {
                        "mode": item["mode"],
                        "question_index": item["question_index"],
                        "error": str(e),
                    }
                )

        new_batch_done = batch_index + 1
        progress = round(new_batch_done * 100 / max(stage.get("batch_total", 1), 1), 2)
        metrics = dict(stage.get("metrics", {}))
        metrics["scored_count"] = metrics.get("scored_count", 0) + batch_success_count
        metrics["failed_count"] = len(failed_items)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_done": new_batch_done,
                "progress": progress,
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "failed_items": failed_items,
                "metrics": metrics,
                "allow_resume": new_batch_done < stage.get("batch_total", 0),
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Scoring batch finished: {new_batch_done}/{stage.get('batch_total')}",
            stage_id=stage["stage_id"],
            extra={"success_count": batch_success_count, "failed_count": len(failed_items)},
        )
        self._backend_log(
            logging.INFO,
            (
                f"Scoring batch finished: batch={new_batch_done}/{stage.get('batch_total')} "
                f"success_count={batch_success_count} failed_count={len(failed_items)}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _finalize_step4(self, run: Dict[str, Any], stage: Dict[str, Any]):
        modes = self._answer_modes(run)
        summary_by_mode: Dict[str, Any] = {}
        overall_scores = []
        response_stats_by_mode: Dict[str, Any] = {}
        refs = _read_json(self._stage_artifact_path(run, "05_questions_ref.json"), default=[])
        gold_answers = _read_json(self._gold_answers_path(run), default=[])
        automatic_metrics_by_mode: Dict[str, Any] = {}
        low_score_candidates: List[Dict[str, Any]] = []

        for mode in modes:
            response_entries = _read_json(self._response_artifact_path(run, mode), default=[])
            response_lookup = self._build_response_lookup(response_entries)
            response_stats_by_mode[mode] = _result_collection_stats(response_entries)

            if gold_answers:
                exact_match_sum = 0.0
                precision_sum = 0.0
                recall_sum = 0.0
                token_f1_sum = 0.0
                support_precision_sum = 0.0
                support_recall_sum = 0.0
                support_f1_sum = 0.0
                noise_rate_sum = 0.0
                useful_context_ratio_sum = 0.0
                faithfulness_sum = 0.0
                hallucination_sum = 0.0
                minimal_support_set_coverage_sum = 0.0
                minimal_support_set_hit_rate_sum = 0.0
                key_evidence_mrr_sum = 0.0
                key_evidence_ndcg_at_5_sum = 0.0
                key_evidence_recall_at_2_sum = 0.0
                key_evidence_recall_at_5_sum = 0.0
                evaluated_count = 0
                entity_hit_count = 0
                relation_hit_count = 0
                text_hit_count = 0
                combined_hit_count = 0
                graph_path_hit_count = 0
                for question_index, answers in enumerate(gold_answers):
                    response_entry = response_lookup.get(question_index)
                    if response_entry is None:
                        continue
                    if not isinstance(answers, list) or not answers:
                        continue
                    reference_text = response_entry.get("reference") or (
                        refs[question_index] if question_index < len(refs) else ""
                    )
                    match_metrics = compute_answer_match_metrics(
                        _answer_to_text(response_entry.get("result")),
                        answers,
                    )
                    exact_match_sum += match_metrics["exact_match"]
                    precision_sum += match_metrics["precision"]
                    recall_sum += match_metrics["recall"]
                    token_f1_sum += match_metrics["token_f1"]
                    support_metrics = _support_retrieval_metrics(
                        response_entry.get("result"),
                        reference_text,
                    )
                    support_precision_sum += support_metrics["support_precision"] / 100
                    support_recall_sum += support_metrics["support_recall"] / 100
                    support_f1_sum += support_metrics["support_f1"] / 100
                    noise_rate_sum += support_metrics["noise_rate"] / 100
                    useful_context_ratio_sum += support_metrics["useful_context_ratio"] / 100
                    faithfulness_metrics = _faithfulness_metrics(response_entry.get("result"))
                    faithfulness_sum += faithfulness_metrics["faithfulness"] / 100
                    hallucination_sum += faithfulness_metrics["hallucination_rate"] / 100
                    minimal_support_metrics = _minimal_support_set_metrics(
                        response_entry.get("result"),
                        reference_text,
                    )
                    minimal_support_set_coverage_sum += (
                        minimal_support_metrics["minimal_support_set_coverage"] / 100
                    )
                    minimal_support_set_hit_rate_sum += (
                        minimal_support_metrics["minimal_support_set_hit_rate"] / 100
                    )
                    key_evidence_metrics = _key_evidence_ranking_metrics(
                        response_entry.get("result"),
                        reference_text,
                    )
                    key_evidence_mrr_sum += key_evidence_metrics["key_evidence_mrr"] / 100
                    key_evidence_ndcg_at_5_sum += key_evidence_metrics["key_evidence_ndcg_at_5"] / 100
                    key_evidence_recall_at_2_sum += key_evidence_metrics["key_evidence_recall_at_2"] / 100
                    key_evidence_recall_at_5_sum += key_evidence_metrics["key_evidence_recall_at_5"] / 100
                    support_metrics = _response_evidence_support_metrics(
                        response_entry.get("result"),
                        answers,
                    )
                    entity_hit_count += 1 if support_metrics["entity_hit"] else 0
                    relation_hit_count += 1 if support_metrics["relation_hit"] else 0
                    text_hit_count += 1 if support_metrics["text_hit"] else 0
                    combined_hit_count += 1 if support_metrics["combined_hit"] else 0
                    graph_path_hit_count += (
                        1
                        if _graph_path_hit(
                            response_entry.get("result"),
                            reference_text,
                        )
                        else 0
                    )
                    evaluated_count += 1
                automatic_metrics_by_mode[mode] = {
                    "evaluated_count": evaluated_count,
                    "exact_match": round(100 * exact_match_sum / max(evaluated_count, 1), 2) if evaluated_count else 0.0,
                    "precision": round(100 * precision_sum / max(evaluated_count, 1), 2) if evaluated_count else 0.0,
                    "recall": round(100 * recall_sum / max(evaluated_count, 1), 2) if evaluated_count else 0.0,
                    "token_f1": round(100 * token_f1_sum / max(evaluated_count, 1), 2) if evaluated_count else 0.0,
                    "support_precision": round(100 * support_precision_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "support_recall": round(100 * support_recall_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "support_f1": round(100 * support_f1_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "noise_rate": round(100 * noise_rate_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "useful_context_ratio": round(100 * useful_context_ratio_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "faithfulness": round(100 * faithfulness_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "hallucination_rate": round(100 * hallucination_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "minimal_support_set_coverage": round(
                        100 * minimal_support_set_coverage_sum / max(evaluated_count, 1),
                        2,
                    )
                    if evaluated_count
                    else 0.0,
                    "minimal_support_set_hit_rate": round(
                        100 * minimal_support_set_hit_rate_sum / max(evaluated_count, 1),
                        2,
                    )
                    if evaluated_count
                    else 0.0,
                    "key_evidence_mrr": round(100 * key_evidence_mrr_sum / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "key_evidence_ndcg_at_5": round(
                        100 * key_evidence_ndcg_at_5_sum / max(evaluated_count, 1),
                        2,
                    )
                    if evaluated_count
                    else 0.0,
                    "key_evidence_recall_at_2": round(
                        100 * key_evidence_recall_at_2_sum / max(evaluated_count, 1),
                        2,
                    )
                    if evaluated_count
                    else 0.0,
                    "key_evidence_recall_at_5": round(
                        100 * key_evidence_recall_at_5_sum / max(evaluated_count, 1),
                        2,
                    )
                    if evaluated_count
                    else 0.0,
                    "entity_answer_hit_rate": round(100 * entity_hit_count / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "relation_answer_hit_rate": round(100 * relation_hit_count / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "text_answer_hit_rate": round(100 * text_hit_count / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "combined_answer_hit_rate": round(100 * combined_hit_count / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                    "graph_path_hit_rate": round(100 * graph_path_hit_count / max(evaluated_count, 1), 2)
                    if evaluated_count
                    else 0.0,
                }

            records = _read_json(self._scoring_artifact_path(run, mode), default=[])
            if not records:
                continue

            criterion_averages = {}
            for criterion in SCORING_CRITERIA:
                criterion_scores = [
                    item.get("criteria", {}).get(criterion, {}).get("score", 0)
                    for item in records
                ]
                criterion_averages[criterion] = round(sum(criterion_scores) / max(len(criterion_scores), 1), 2)

            average_score = round(
                sum(item.get("average_score", 0) for item in records) / max(len(records), 1),
                2,
            )
            overall_scores.append({"mode": mode, "average_score": average_score})
            summary_by_mode[mode] = {
                "scored_item_count": len(records),
                "criterion_averages": criterion_averages,
                "average_score": average_score,
                "automatic_metrics": automatic_metrics_by_mode.get(mode, {}),
                "response_stats": response_stats_by_mode.get(mode, {}),
            }

            for record in records:
                criterion_scores = _record_criterion_scores(record)
                weakest_criterion = None
                weakest_score = None
                if criterion_scores:
                    weakest_criterion, weakest_score = min(
                        criterion_scores.items(),
                        key=lambda item: (item[1], item[0]),
                    )
                low_score_candidates.append(
                    {
                        "mode": mode,
                        "question_index": _coerce_int(record.get("question_index"), default=0, minimum=0),
                        "question": str(record.get("question") or ""),
                        "average_score": round(float(record.get("average_score") or 0), 2),
                        "weakest_criterion": weakest_criterion,
                        "weakest_score": weakest_score if weakest_score is not None else 0,
                        "criterion_scores": criterion_scores,
                        "answer_preview": _context_preview(record.get("answer") or "", limit=260),
                        "reference_preview": _context_preview(record.get("reference") or "", limit=220),
                    }
                )

        if not summary_by_mode and stage.get("metrics", {}).get("task_count", 0) > 0:
            raise ValueError("Scoring evaluation produced no successful results")

        ranked_modes = sorted(overall_scores, key=lambda item: item["average_score"], reverse=True)
        auto_ranked_modes = sorted(
            (
                {"mode": mode, "exact_match": metrics["exact_match"], "token_f1": metrics["token_f1"]}
                for mode, metrics in automatic_metrics_by_mode.items()
                if metrics.get("evaluated_count", 0) > 0
            ),
            key=lambda item: (item["token_f1"], item["exact_match"]),
            reverse=True,
        )
        low_score_cases = sorted(
            low_score_candidates,
            key=lambda item: (
                float(item.get("average_score") or 0),
                float(item.get("weakest_score") or 0),
                int(item.get("question_index") or 0),
                str(item.get("mode") or ""),
            ),
        )[:50]
        for rank, item in enumerate(low_score_cases, start=1):
            item["rank"] = rank
        scoring_summary = {
            "generated_at": _now_iso(),
            "mode_count": len(summary_by_mode),
            "ranked_modes": ranked_modes,
            "best_mode": ranked_modes[0]["mode"] if ranked_modes else None,
            "low_score_case_count": len(low_score_candidates),
            "low_score_cases": low_score_cases,
            "by_mode": summary_by_mode,
            "automatic_metrics": {
                "available": bool(auto_ranked_modes),
                "ranked_modes": auto_ranked_modes,
                "best_mode": auto_ranked_modes[0]["mode"] if auto_ranked_modes else None,
                "by_mode": automatic_metrics_by_mode,
            },
            "response_stats": response_stats_by_mode,
        }
        summary_path = self._stage_artifact_path(run, "07_scoring_summary.json")
        _write_json(summary_path, scoring_summary)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="07_scoring_summary.json",
            source_path=summary_path,
            artifact_type="json",
        )

        metrics = dict(stage.get("metrics", {}))
        metrics["best_mode"] = scoring_summary["best_mode"]
        metrics["ranked_mode_count"] = len(ranked_modes)
        metrics["best_mode_by_auto_metric"] = scoring_summary["automatic_metrics"]["best_mode"]
        self.store.update_stage(run["run_id"], stage["stage_id"], {"metrics": metrics})
        self._backend_log(
            logging.INFO,
            (
                f"Scoring evaluation finalized: best_mode={scoring_summary['best_mode']} "
                f"best_mode_by_auto_metric={scoring_summary['automatic_metrics']['best_mode']}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _prepare_step5_batches(self, run: Dict[str, Any], stage: Dict[str, Any]) -> Dict[str, Any]:
        questions = _read_json(self._stage_artifact_path(run, "05_questions.json"), default=[])
        modes = self._answer_modes(run)
        stage_config = self._stage_config(run, stage["stage_id"])
        batch_size = _coerce_int((stage_config.get("params") or {}).get("batch_size"), default=5, minimum=1)
        batch_size = max(batch_size, 1)

        available_answers: Dict[str, Dict[int, Dict[str, Any]]] = {}
        for mode in modes:
            response_entries = _read_json(self._response_artifact_path(run, mode), default=[])
            lookup = self._build_response_lookup(response_entries)
            if lookup:
                available_answers[mode] = lookup

        selection_result_path = self._stage_artifact_path(run, "08_selection_results.json")
        if not selection_result_path.exists():
            _write_json(selection_result_path, [])
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="08_selection_results.json",
            source_path=selection_result_path,
            artifact_type="json",
        )

        if len(available_answers) < 2:
            summary = {
                "generated_at": _now_iso(),
                "mode_count": len(available_answers),
                "comparison_pair_count": 0,
                "winner_matrix": {},
                "note": "Selection evaluation skipped because fewer than two answer modes are available.",
            }
            summary_path = self._stage_artifact_path(run, "08_selection_summary.json")
            _write_json(summary_path, summary)
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name="08_selection_summary.json",
                source_path=summary_path,
                artifact_type="json",
            )
            self.store.update_stage(
                run["run_id"],
                stage["stage_id"],
                {
                    "batch_total": 0,
                    "batch_done": 0,
                    "checkpoint_path": None,
                    "metrics": {
                        **stage.get("metrics", {}),
                        "eval_batch_size": batch_size,
                        "mode_count": len(available_answers),
                        "comparison_pair_count": 0,
                    },
                },
            )
            self._backend_log(
                logging.INFO,
                "Selection evaluation skipped because fewer than two modes are available",
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )
            return self.store.get_stage(run["run_id"], stage["stage_id"])

        selection_tasks = []
        missing_pair_count = 0
        for mode_a, mode_b in combinations(available_answers.keys(), 2):
            common_indexes = sorted(set(available_answers[mode_a]).intersection(available_answers[mode_b]))
            for question_index in range(len(questions)):
                if question_index not in common_indexes:
                    missing_pair_count += 1
                    continue
                selection_tasks.append(
                    {
                        "mode_a": mode_a,
                        "mode_b": mode_b,
                        "question_index": question_index,
                        "question": questions[question_index],
                        "answer_a": _answer_to_text(available_answers[mode_a][question_index].get("result")),
                        "answer_b": _answer_to_text(available_answers[mode_b][question_index].get("result")),
                    }
                )

        if not selection_tasks:
            summary = {
                "generated_at": _now_iso(),
                "mode_count": len(available_answers),
                "comparison_pair_count": 0,
                "winner_matrix": {},
                "note": "Selection evaluation skipped because no comparable answer pairs were found.",
            }
            summary_path = self._stage_artifact_path(run, "08_selection_summary.json")
            _write_json(summary_path, summary)
            self.store.register_artifact(
                run["run_id"],
                stage_id=stage["stage_id"],
                artifact_name="08_selection_summary.json",
                source_path=summary_path,
                artifact_type="json",
            )
            self.store.update_stage(
                run["run_id"],
                stage["stage_id"],
                {
                    "batch_total": 0,
                    "batch_done": 0,
                    "checkpoint_path": None,
                    "metrics": {
                        **stage.get("metrics", {}),
                        "eval_batch_size": batch_size,
                        "mode_count": len(available_answers),
                        "comparison_pair_count": 0,
                        "missing_pair_count": missing_pair_count,
                    },
                },
            )
            self._backend_log(
                logging.INFO,
                "Selection evaluation skipped because no comparable answer pairs were found",
                run_id=run["run_id"],
                stage_id=stage["stage_id"],
            )
            return self.store.get_stage(run["run_id"], stage["stage_id"])

        manifest_path = self._stage_artifact_path(run, "08_selection_batches.json")
        _write_json(manifest_path, selection_tasks)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="08_selection_batches.json",
            source_path=manifest_path,
            artifact_type="json",
        )

        batch_total = math.ceil(len(selection_tasks) / batch_size) if selection_tasks else 0
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_total": batch_total,
                "batch_done": stage.get("batch_done", 0),
                "checkpoint_path": str(manifest_path),
                "metrics": {
                    **stage.get("metrics", {}),
                    "eval_batch_size": batch_size,
                    "mode_count": len(available_answers),
                    "comparison_pair_count": len(selection_tasks),
                    "missing_pair_count": missing_pair_count,
                },
            },
        )
        self._backend_log(
            logging.INFO,
            (
                f"Prepared selection batches: batch_total={batch_total} batch_size={batch_size} "
                f"comparison_pair_count={len(selection_tasks)} missing_pair_count={missing_pair_count}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
        return self.store.get_stage(run["run_id"], stage["stage_id"])

    async def _process_step5_batch(self, run: Dict[str, Any], stage: Dict[str, Any], _: Dict[str, Any]):
        manifest = _read_json(Path(stage["checkpoint_path"]), default=[])
        batch_size = int(stage.get("metrics", {}).get("eval_batch_size", 5))
        batch_index = stage.get("batch_done", 0)
        start = batch_index * batch_size
        end = min(start + batch_size, len(manifest))
        batch_items = manifest[start:end]
        failed_items = list(stage.get("failed_items", []))
        result_path = self._stage_artifact_path(run, "08_selection_results.json")
        results = _read_json(result_path, default=[])
        batch_success_count = 0
        prompt_template = str((self._stage_config(run, stage["stage_id"]).get("prompt_template") or SELECTION_PROMPT))

        for item in batch_items:
            try:
                prompt = prompt_template.format(
                    question=item["question"],
                    answer_a=item["answer_a"],
                    answer_b=item["answer_b"],
                )
                response = await self._call_stage_llm(run, stage["stage_id"], prompt)
                parsed = self._parse_selection_result(response)
                overall_winner = parsed["overall_winner"]
                mapped_criteria = {}
                for criterion_name, criterion_item in (parsed.get("criteria") or {}).items():
                    raw_winner = criterion_item.get("winner")
                    mapped_criteria[criterion_name] = {
                        **criterion_item,
                        "winner": (
                            item["mode_a"]
                            if raw_winner == "answer_1"
                            else item["mode_b"]
                            if raw_winner == "answer_2"
                            else "tie"
                        ),
                    }
                results.append(
                    {
                        "mode_a": item["mode_a"],
                        "mode_b": item["mode_b"],
                        "question_index": item["question_index"],
                        "question": item["question"],
                        "criteria": mapped_criteria,
                        "answer_1_wins": parsed["answer_1_wins"],
                        "answer_2_wins": parsed["answer_2_wins"],
                        "tie_count": parsed["tie_count"],
                        "overall_winner": (
                            item["mode_a"]
                            if overall_winner == "answer_1"
                            else item["mode_b"]
                            if overall_winner == "answer_2"
                            else "tie"
                        ),
                        "raw_response": parsed["raw_response"],
                    }
                )
                batch_success_count += 1
            except Exception as e:
                failed_items.append(
                    {
                        "mode_a": item["mode_a"],
                        "mode_b": item["mode_b"],
                        "question_index": item["question_index"],
                        "error": str(e),
                    }
                )

        _write_json(result_path, results)
        new_batch_done = batch_index + 1
        progress = round(new_batch_done * 100 / max(stage.get("batch_total", 1), 1), 2)
        metrics = dict(stage.get("metrics", {}))
        metrics["judged_count"] = len(results)
        metrics["failed_count"] = len(failed_items)
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "batch_done": new_batch_done,
                "progress": progress,
                "duration_ms": _elapsed_ms(stage.get("started_at")),
                "failed_items": failed_items,
                "metrics": metrics,
                "allow_resume": new_batch_done < stage.get("batch_total", 0),
            },
        )
        self.store.append_run_log(
            run["run_id"],
            f"Selection batch finished: {new_batch_done}/{stage.get('batch_total')}",
            stage_id=stage["stage_id"],
            extra={"success_count": batch_success_count, "failed_count": len(failed_items)},
        )
        self._backend_log(
            logging.INFO,
            (
                f"Selection batch finished: batch={new_batch_done}/{stage.get('batch_total')} "
                f"success_count={batch_success_count} failed_count={len(failed_items)}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _finalize_step5(self, run: Dict[str, Any], stage: Dict[str, Any]):
        results = _read_json(self._stage_artifact_path(run, "08_selection_results.json"), default=[])
        winner_matrix: Dict[str, Dict[str, Any]] = {}
        pair_summaries: Dict[str, Dict[str, Any]] = {}
        mode_stats: Dict[str, Dict[str, Any]] = {}
        criterion_summary: Dict[str, Dict[str, Any]] = {}

        if not results and stage.get("metrics", {}).get("comparison_pair_count", 0) > 0:
            raise ValueError("Selection evaluation produced no successful results")

        for item in results:
            mode_a = item["mode_a"]
            mode_b = item["mode_b"]
            mode_stats.setdefault(
                mode_a,
                {"mode": mode_a, "wins": 0, "losses": 0, "ties": 0, "comparison_count": 0, "elo_score": 1000.0},
            )
            mode_stats.setdefault(
                mode_b,
                {"mode": mode_b, "wins": 0, "losses": 0, "ties": 0, "comparison_count": 0, "elo_score": 1000.0},
            )
            pair_key = f"{mode_a}__vs__{mode_b}"
            pair_summary = pair_summaries.setdefault(
                pair_key,
                {
                    "mode_a": mode_a,
                    "mode_b": mode_b,
                    "comparison_count": 0,
                    "winner_counts": {mode_a: 0, mode_b: 0, "tie": 0},
                },
            )
            pair_summary["comparison_count"] += 1
            pair_summary["winner_counts"][item["overall_winner"]] = (
                pair_summary["winner_counts"].get(item["overall_winner"], 0) + 1
            )
            mode_stats[mode_a]["comparison_count"] += 1
            mode_stats[mode_b]["comparison_count"] += 1
            if item["overall_winner"] == mode_a:
                mode_stats[mode_a]["wins"] += 1
                mode_stats[mode_b]["losses"] += 1
            elif item["overall_winner"] == mode_b:
                mode_stats[mode_b]["wins"] += 1
                mode_stats[mode_a]["losses"] += 1
            else:
                mode_stats[mode_a]["ties"] += 1
                mode_stats[mode_b]["ties"] += 1

            rating_a = mode_stats[mode_a]["elo_score"]
            rating_b = mode_stats[mode_b]["elo_score"]
            expected_a = 1 / (1 + 10 ** ((rating_b - rating_a) / 400))
            expected_b = 1 / (1 + 10 ** ((rating_a - rating_b) / 400))
            score_a = 1.0 if item["overall_winner"] == mode_a else 0.0 if item["overall_winner"] == mode_b else 0.5
            score_b = 1.0 if item["overall_winner"] == mode_b else 0.0 if item["overall_winner"] == mode_a else 0.5
            k_factor = 24
            mode_stats[mode_a]["elo_score"] = rating_a + k_factor * (score_a - expected_a)
            mode_stats[mode_b]["elo_score"] = rating_b + k_factor * (score_b - expected_b)

            for criterion_name, criterion_item in (item.get("criteria") or {}).items():
                criterion_block = criterion_summary.setdefault(
                    criterion_name,
                    {
                        "criterion": criterion_name,
                        "winner_counts": {"tie": 0},
                    },
                )
                winner = str(criterion_item.get("winner") or "tie")
                criterion_block["winner_counts"][winner] = (
                    criterion_block["winner_counts"].get(winner, 0) + 1
                )

        for pair_summary in pair_summaries.values():
            mode_a = pair_summary["mode_a"]
            mode_b = pair_summary["mode_b"]
            comparison_count = max(pair_summary["comparison_count"], 1)
            mode_a_wins = pair_summary["winner_counts"].get(mode_a, 0)
            mode_b_wins = pair_summary["winner_counts"].get(mode_b, 0)
            tie_count = pair_summary["winner_counts"].get("tie", 0)
            pair_summary["mode_a_win_rate"] = round(100 * mode_a_wins / comparison_count, 2)
            pair_summary["mode_b_win_rate"] = round(100 * mode_b_wins / comparison_count, 2)
            pair_summary["tie_rate"] = round(100 * tie_count / comparison_count, 2)
            pair_summary["dominance"] = round(100 * (mode_a_wins - mode_b_wins) / comparison_count, 2)
            winner_matrix.setdefault(mode_a, {})
            winner_matrix.setdefault(mode_b, {})
            winner_matrix[mode_a][mode_b] = {
                "wins": mode_a_wins,
                "losses": mode_b_wins,
                "ties": tie_count,
                "comparison_count": pair_summary["comparison_count"],
                "win_rate": pair_summary["mode_a_win_rate"],
                "dominance": pair_summary["dominance"],
            }
            winner_matrix[mode_b][mode_a] = {
                "wins": mode_b_wins,
                "losses": mode_a_wins,
                "ties": tie_count,
                "comparison_count": pair_summary["comparison_count"],
                "win_rate": pair_summary["mode_b_win_rate"],
                "dominance": round(-pair_summary["dominance"], 2),
            }

        for stats in mode_stats.values():
            comparison_count = max(stats["comparison_count"], 1)
            decisive_count = max(stats["wins"] + stats["losses"], 1)
            stats["win_rate"] = round(100 * stats["wins"] / comparison_count, 2)
            stats["non_tie_win_rate"] = round(100 * stats["wins"] / decisive_count, 2)
            stats["tie_rate"] = round(100 * stats["ties"] / comparison_count, 2)
            stats["net_win_rate"] = round(100 * (stats["wins"] - stats["losses"]) / comparison_count, 2)
            stats["elo_score"] = round(stats["elo_score"], 2)

        ranked_modes = sorted(
            mode_stats.values(),
            key=lambda item: (item["elo_score"], item["win_rate"], item["wins"]),
            reverse=True,
        )

        selection_summary = {
            "generated_at": _now_iso(),
            "mode_count": len(mode_stats),
            "comparison_pair_count": len(pair_summaries),
            "winner_matrix": winner_matrix,
            "pairs": list(pair_summaries.values()),
            "mode_stats": mode_stats,
            "ranked_modes": ranked_modes,
            "criterion_summary": criterion_summary,
            "best_mode": ranked_modes[0]["mode"] if ranked_modes else None,
        }
        summary_path = self._stage_artifact_path(run, "08_selection_summary.json")
        _write_json(summary_path, selection_summary)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="08_selection_summary.json",
            source_path=summary_path,
            artifact_type="json",
        )

        metrics = dict(stage.get("metrics", {}))
        metrics["pair_summary_count"] = len(pair_summaries)
        metrics["best_mode"] = selection_summary["best_mode"]
        self.store.update_stage(run["run_id"], stage["stage_id"], {"metrics": metrics})
        self._backend_log(
            logging.INFO,
            (
                f"Selection evaluation finalized: pair_summary_count={len(pair_summaries)} "
                f"best_mode={selection_summary['best_mode']}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )

    async def _finalize_step6(self, run: Dict[str, Any], stage: Dict[str, Any]):
        run_state = self.store.get_run(run["run_id"]) or run
        stages = run_state.get("stages", [])
        result_stage_profiles = deepcopy(run_state.get("result_stage_profiles") or {})
        result_stage_profiles.setdefault(
            "09_result_summary",
            self._build_result_stage_profile(run_state, "09_result_summary", profile_source="executed_stage"),
        )
        scoring_summary = _read_json(self._stage_artifact_path(run, "07_scoring_summary.json"), default={})
        selection_summary = _read_json(self._stage_artifact_path(run, "08_selection_summary.json"), default={})
        total_duration_ms = sum(stage_item.get("duration_ms", 0) for stage_item in stages)
        answer_modes = self._answer_modes(run)
        completed_stage_count = sum(1 for stage_item in stages if stage_item.get("status") == "SUCCESS") + 1

        summary = {
            "generated_at": _now_iso(),
            "run_id": run["run_id"],
            "run_name": run["name"],
            "dataset_id": run["dataset_id"],
            "dataset_name": run.get("dataset_name"),
            "template_id": run["template_id"],
            "template_name": run.get("template_name"),
            "question_count": len(_read_json(self._stage_artifact_path(run, "05_questions.json"), default=[])),
            "answer_mode_count": len(answer_modes),
            "best_mode_by_scoring": scoring_summary.get("best_mode"),
            "stage_overview": [
                {
                    "stage_id": stage_item["stage_id"],
                    "stage_name": stage_item["stage_name"],
                    "status": stage_item["status"],
                    "duration_ms": stage_item.get("duration_ms", 0),
                    "batch_done": stage_item.get("batch_done", 0),
                    "batch_total": stage_item.get("batch_total", 0),
                }
                for stage_item in stages
            ],
            "totals": {
                "duration_ms": total_duration_ms,
                "stage_count": len(stages),
                "completed_stage_count": min(completed_stage_count, len(stages)),
                "failed_stage_count": sum(1 for stage_item in stages if stage_item.get("status") == "FAILED"),
            },
            "scoring_summary": scoring_summary,
            "selection_summary": selection_summary,
            "result_stage_profiles": result_stage_profiles,
        }
        summary_path = self._stage_artifact_path(run, "09_run_summary.json")
        _write_json(summary_path, summary)
        self.store.register_artifact(
            run["run_id"],
            stage_id=stage["stage_id"],
            artifact_name="09_run_summary.json",
            source_path=summary_path,
            artifact_type="json",
        )
        self.store.update_stage(
            run["run_id"],
            stage["stage_id"],
            {
                "metrics": {
                    **stage.get("metrics", {}),
                    "total_duration_ms": total_duration_ms,
                    "best_mode_by_scoring": scoring_summary.get("best_mode"),
                    "completed_stage_count": summary["totals"]["completed_stage_count"],
                }
            },
        )
        self._backend_log(
            logging.INFO,
            (
                f"Result summary finalized: total_duration_ms={total_duration_ms} "
                f"best_mode={scoring_summary.get('best_mode')}"
            ),
            run_id=run["run_id"],
            stage_id=stage["stage_id"],
        )
