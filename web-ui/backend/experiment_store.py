import json
import re
import uuid
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from threading import RLock
from typing import Any, Dict, List, Optional


def _now_iso() -> str:
    return datetime.now().astimezone().isoformat()


def _slugify(value: str, fallback: str) -> str:
    value = (value or "").strip().lower()
    value = re.sub(r"[^a-z0-9]+", "-", value).strip("-")
    return value or fallback


def _read_json(file_path: Path, default: Any = None) -> Any:
    if not file_path.exists():
        return deepcopy(default)
    with open(file_path, "r", encoding="utf-8") as f:
        return json.load(f)


def _write_json(file_path: Path, data: Any):
    file_path.parent.mkdir(parents=True, exist_ok=True)
    temp_path = file_path.with_suffix(file_path.suffix + ".tmp")
    with open(temp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    temp_path.replace(file_path)


class ExperimentStore:
    SNAPSHOT_ARTIFACT_PREFIX = "snapshot__"

    TEMPLATE_DEFS = [
        {
            "template_id": "paper_reproduce",
            "name": "论文复现",
            "description": "面向现有 Step_0 ~ Step_3 与评估脚本的标准复现实验流程",
        },
        {
            "template_id": "custom_experiment",
            "name": "自定义实验",
            "description": "面向用户自有文档的轻量实验流程，保留后续扩展空间",
        },
    ]

    BASE_STAGES = [
        {
            "stage_id": "01_dataset_import",
            "stage_name": "数据集导入",
            "mapped_step": "dataset_import",
            "batchable": False,
            "mode": "auto",
        },
        {
            "stage_id": "02_normalization",
            "stage_name": "数据规范化",
            "mapped_step": "normalization",
            "batchable": False,
            "mode": "auto",
        },
        {
            "stage_id": "03_context_dedup",
            "stage_name": "Context 去重",
            "mapped_step": "step_0",
            "batchable": False,
            "mode": "auto",
        },
        {
            "stage_id": "04_knowledge_build",
            "stage_name": "知识库构建",
            "mapped_step": "step_1_batched",
            "batchable": True,
            "mode": "manual",
        },
        {
            "stage_id": "05_question_generation",
            "stage_name": "问题生成",
            "mapped_step": "step_2_batched",
            "batchable": True,
            "mode": "manual",
        },
        {
            "stage_id": "06_answer_generation",
            "stage_name": "回答生成",
            "mapped_step": "step_3_batched",
            "batchable": True,
            "mode": "manual",
        },
        {
            "stage_id": "07_scoring_evaluation",
            "stage_name": "评分评估",
            "mapped_step": "eval_scoring",
            "batchable": True,
            "mode": "manual",
        },
        {
            "stage_id": "08_selection_evaluation",
            "stage_name": "选择评估",
            "mapped_step": "eval_selection",
            "batchable": True,
            "mode": "manual",
        },
        {
            "stage_id": "09_result_summary",
            "stage_name": "结果汇总",
            "mapped_step": "result_summary",
            "batchable": False,
            "mode": "auto",
        },
    ]

    def __init__(self, root_dir: Optional[Path] = None):
        base_dir = root_dir or Path(__file__).resolve().parent / "experiment_data"
        self.root_dir = Path(base_dir)
        self.datasets_dir = self.root_dir / "datasets"
        self.runs_dir = self.root_dir / "runs"
        self._lock = RLock()
        self._ensure_dirs()

    def _ensure_dirs(self):
        self.datasets_dir.mkdir(parents=True, exist_ok=True)
        self.runs_dir.mkdir(parents=True, exist_ok=True)

    def list_templates(self) -> List[Dict[str, Any]]:
        templates = []
        for template in self.TEMPLATE_DEFS:
            stage_defs = self._build_stage_defs(template["template_id"])
            templates.append(
                {
                    **template,
                    "stage_count": len(stage_defs),
                    "stage_names": [stage["stage_name"] for stage in stage_defs],
                }
            )
        return templates

    def _build_stage_defs(self, template_id: str) -> List[Dict[str, Any]]:
        _ = template_id  # reserved for future template-specific stage customization
        stage_defs = []
        for stage in self.BASE_STAGES:
            stage_defs.append(
                {
                    **stage,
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
                }
            )
        return stage_defs

    def _dataset_dir(self, dataset_id: str) -> Path:
        return self.datasets_dir / dataset_id

    def _run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    def _load_dataset_core(self, dataset_id: str) -> Optional[Dict[str, Any]]:
        return _read_json(self._dataset_dir(dataset_id) / "dataset.json")

    def create_dataset(
        self,
        name: str,
        mode: str = "reproduce",
        source_type: str = "jsonl",
        description: str = "",
        tags: Optional[List[str]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            dataset_id = f"dataset_{_slugify(name, 'dataset')}_{timestamp}_{uuid.uuid4().hex[:6]}"
            dataset_dir = self._dataset_dir(dataset_id)
            for sub_dir in ["raw", "uploads", "normalized", "contexts"]:
                (dataset_dir / sub_dir).mkdir(parents=True, exist_ok=True)

            now = _now_iso()
            dataset = {
                "dataset_id": dataset_id,
                "name": name,
                "mode": mode,
                "source_type": source_type,
                "description": description,
                "status": "created",
                "tags": tags or [],
                "file_count": 0,
                "raw_size_bytes": 0,
                "files": [],
                "normalized_summary": {},
                "created_at": now,
                "updated_at": now,
                "paths": {
                    "root": str(dataset_dir),
                    "raw": str(dataset_dir / "raw"),
                    "uploads": str(dataset_dir / "uploads"),
                    "normalized": str(dataset_dir / "normalized"),
                    "contexts": str(dataset_dir / "contexts"),
                },
            }
            _write_json(dataset_dir / "dataset.json", dataset)
            return dataset

    def update_dataset(self, dataset_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            dataset_path = self._dataset_dir(dataset_id) / "dataset.json"
            dataset = _read_json(dataset_path)
            if not dataset:
                raise ValueError(f"Dataset '{dataset_id}' does not exist")
            dataset.update(updates)
            dataset["updated_at"] = _now_iso()
            _write_json(dataset_path, dataset)
            return dataset

    def add_dataset_file(
        self,
        dataset_id: str,
        *,
        filename: str,
        saved_path: Path,
        size_bytes: int,
        file_type: str,
    ) -> Dict[str, Any]:
        with self._lock:
            dataset_path = self._dataset_dir(dataset_id) / "dataset.json"
            dataset = _read_json(dataset_path)
            if not dataset:
                raise ValueError(f"Dataset '{dataset_id}' does not exist")
            file_record = {
                "file_id": f"file_{uuid.uuid4().hex[:8]}",
                "filename": filename,
                "path": str(saved_path),
                "size_bytes": size_bytes,
                "file_type": file_type,
                "uploaded_at": _now_iso(),
            }
            files = dataset.get("files", [])
            files.append(file_record)
            dataset["files"] = files
            dataset["file_count"] = len(files)
            dataset["raw_size_bytes"] = sum(item.get("size_bytes", 0) for item in files)
            dataset["status"] = "raw_uploaded"
            dataset["updated_at"] = _now_iso()
            _write_json(dataset_path, dataset)
            return file_record

    def list_datasets(self) -> List[Dict[str, Any]]:
        datasets = []
        with self._lock:
            for dataset_dir in sorted(self.datasets_dir.iterdir()):
                if not dataset_dir.is_dir():
                    continue
                dataset = _read_json(dataset_dir / "dataset.json")
                if dataset:
                    datasets.append(dataset)
        return sorted(datasets, key=lambda item: item.get("created_at", ""), reverse=True)

    def get_dataset(self, dataset_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            dataset = self._load_dataset_core(dataset_id)
            if not dataset:
                return None

            runs = [
                {
                    "run_id": run["run_id"],
                    "name": run["name"],
                    "status": run["status"],
                    "current_stage": run["current_stage"],
                    "created_at": run["created_at"],
                }
                for run in self.list_runs()
                if run.get("dataset_id") == dataset_id
            ]
            dataset["runs"] = runs
            return dataset

    def create_run(
        self,
        dataset_id: str,
        template_id: str,
        name: str,
        config_snapshot: Optional[Dict[str, Any]] = None,
    ) -> Dict[str, Any]:
        with self._lock:
            dataset = self.get_dataset(dataset_id)
            if not dataset:
                raise ValueError(f"Dataset '{dataset_id}' does not exist")

            template = next(
                (item for item in self.TEMPLATE_DEFS if item["template_id"] == template_id),
                None,
            )
            if template is None:
                raise ValueError(f"Template '{template_id}' does not exist")

            timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
            run_id = f"run_{timestamp}_{uuid.uuid4().hex[:6]}"
            run_dir = self._run_dir(run_id)
            stages_dir = run_dir / "stages"
            artifacts_dir = run_dir / "artifacts"
            stages_dir.mkdir(parents=True, exist_ok=True)
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            (run_dir / "logs.jsonl").touch(exist_ok=True)

            stage_defs = self._build_stage_defs(template_id)
            for stage in stage_defs:
                _write_json(stages_dir / f"{stage['stage_id']}.json", stage)

            now = _now_iso()
            run = {
                "run_id": run_id,
                "dataset_id": dataset_id,
                "dataset_name": dataset["name"],
                "template_id": template_id,
                "template_name": template["name"],
                "name": name,
                "status": "PENDING",
                "current_stage": stage_defs[0]["stage_id"] if stage_defs else None,
                "created_at": now,
                "started_at": None,
                "ended_at": None,
                "config_snapshot": config_snapshot or {},
                "result_snapshots": [],
                "result_stage_profiles": {},
                "summary": {
                    "total_stages": len(stage_defs),
                    "completed_stages": 0,
                    "failed_stages": 0,
                },
                "paths": {
                    "root": str(run_dir),
                    "stages": str(stages_dir),
                    "artifacts": str(artifacts_dir),
                    "logs": str(run_dir / "logs.jsonl"),
                },
            }
            _write_json(run_dir / "run.json", run)
            return self.get_run(run_id)

    def _load_run_core(self, run_id: str) -> Optional[Dict[str, Any]]:
        return _read_json(self._run_dir(run_id) / "run.json")

    def get_stage(self, run_id: str, stage_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            return _read_json(self._run_dir(run_id) / "stages" / f"{stage_id}.json")

    def list_runs(self) -> List[Dict[str, Any]]:
        runs = []
        with self._lock:
            for run_dir in sorted(self.runs_dir.iterdir()):
                if not run_dir.is_dir():
                    continue
                run = self._load_run_core(run_dir.name)
                if not run:
                    continue
                dataset = self._load_dataset_core(run.get("dataset_id"))
                stages = self._load_run_stages(run_dir.name)
                run["stages"] = stages
                run["current_stage_name"] = self._find_stage_name(stages, run.get("current_stage"))
                if dataset:
                    run["dataset_status"] = dataset.get("status")
                    run["dataset_file_count"] = dataset.get("file_count", 0)
                    run["dataset_source_type"] = dataset.get("source_type")
                runs.append(run)
        return sorted(runs, key=lambda item: item.get("created_at", ""), reverse=True)

    def _find_stage_name(self, stages: List[Dict[str, Any]], stage_id: Optional[str]) -> Optional[str]:
        if stage_id is None:
            return None
        for stage in stages:
            if stage["stage_id"] == stage_id:
                return stage["stage_name"]
        return None

    def _load_run_stages(self, run_id: str) -> List[Dict[str, Any]]:
        stages_dir = self._run_dir(run_id) / "stages"
        stages = []
        if not stages_dir.exists():
            return stages
        for stage_file in sorted(stages_dir.glob("*.json")):
            stage = _read_json(stage_file)
            if stage:
                stages.append(stage)
        return stages

    def get_run(self, run_id: str) -> Optional[Dict[str, Any]]:
        with self._lock:
            run = self._load_run_core(run_id)
            if not run:
                return None
            dataset = self._load_dataset_core(run.get("dataset_id"))
            run["stages"] = self._load_run_stages(run_id)
            run["current_stage_name"] = self._find_stage_name(run["stages"], run.get("current_stage"))
            run["artifacts"] = self._list_run_artifacts(run_id)
            run["logs"] = self.get_run_logs(run_id, limit=200)
            if dataset:
                run["dataset_status"] = dataset.get("status")
                run["dataset_file_count"] = dataset.get("file_count", 0)
                run["dataset_source_type"] = dataset.get("source_type")
            return run

    def _list_run_artifacts(self, run_id: str) -> List[Dict[str, Any]]:
        artifacts_dir = self._run_dir(run_id) / "artifacts"
        artifacts = []
        if not artifacts_dir.exists():
            return artifacts
        for artifact_path in sorted(artifacts_dir.iterdir()):
            if not artifact_path.is_file():
                continue
            if artifact_path.name.startswith(self.SNAPSHOT_ARTIFACT_PREFIX):
                continue
            artifacts.append(
                {
                    "artifact_id": artifact_path.name,
                    "name": artifact_path.name,
                    "path": str(artifact_path),
                    "size_bytes": artifact_path.stat().st_size,
                }
            )
        return artifacts

    def _run_artifact_path(self, run_id: str, artifact_name: str) -> Path:
        return self._run_dir(run_id) / "artifacts" / artifact_name

    def _load_run_result_summary(self, run_id: str) -> Dict[str, Any]:
        return _read_json(self._run_artifact_path(run_id, "09_run_summary.json"), default={}) or {}

    def get_overview(self) -> Dict[str, Any]:
        datasets = self.list_datasets()
        runs = self.list_runs()
        success_runs = [run for run in runs if run.get("status") == "SUCCESS"]
        failed_runs = [run for run in runs if run.get("status") == "FAILED"]
        waiting_runs = [
            run
            for run in runs
            if run.get("status") in {"WAITING_APPROVAL", "PAUSED"}
        ]
        recent_results = []
        best_mode_distribution: Dict[str, int] = {}
        evaluated_run_count = 0

        for run in success_runs:
            summary = self._load_run_result_summary(run["run_id"])
            if not summary:
                continue
            evaluated_run_count += 1

            best_mode = summary.get("best_mode_by_scoring") or (
                summary.get("scoring_summary") or {}
            ).get("best_mode")
            if best_mode:
                best_mode_distribution[best_mode] = best_mode_distribution.get(best_mode, 0) + 1

            if len(recent_results) < 5:
                recent_results.append(
                    {
                        "run_id": run["run_id"],
                        "name": run["name"],
                        "dataset_name": run.get("dataset_name"),
                        "best_mode_by_scoring": best_mode,
                        "question_count": summary.get("question_count", 0),
                        "answer_mode_count": summary.get("answer_mode_count", 0),
                        "total_duration_ms": (summary.get("totals") or {}).get("duration_ms", 0),
                        "generated_at": summary.get("generated_at"),
                    }
                )

        recent_runs = []
        for run in runs[:5]:
            recent_runs.append(
                {
                    "run_id": run["run_id"],
                    "name": run["name"],
                    "dataset_name": run.get("dataset_name"),
                    "status": run.get("status"),
                    "current_stage_name": run.get("current_stage_name"),
                    "created_at": run.get("created_at"),
                }
            )

        return {
            "dataset_count": len(datasets),
            "run_count": len(runs),
            "success_run_count": len(success_runs),
            "failed_run_count": len(failed_runs),
            "waiting_run_count": len(waiting_runs),
            "evaluated_run_count": evaluated_run_count,
            "dominant_best_mode": (
                max(best_mode_distribution.items(), key=lambda item: (item[1], item[0]))[0]
                if best_mode_distribution
                else None
            ),
            "best_mode_distribution": best_mode_distribution,
            "recent_runs": recent_runs,
            "recent_failures": [
                {
                    "run_id": run["run_id"],
                    "name": run["name"],
                    "current_stage_name": run.get("current_stage_name"),
                    "status": run.get("status"),
                }
                for run in failed_runs[:5]
            ],
            "recent_results": recent_results,
        }

    def update_run(self, run_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            run_path = self._run_dir(run_id) / "run.json"
            run = _read_json(run_path)
            if not run:
                raise ValueError(f"Run '{run_id}' does not exist")
            run.update(updates)
            _write_json(run_path, run)
            return run

    def update_stage(self, run_id: str, stage_id: str, updates: Dict[str, Any]) -> Dict[str, Any]:
        with self._lock:
            stage_path = self._run_dir(run_id) / "stages" / f"{stage_id}.json"
            stage = _read_json(stage_path)
            if not stage:
                raise ValueError(f"Stage '{stage_id}' does not exist in run '{run_id}'")
            stage.update(updates)
            _write_json(stage_path, stage)
            self._refresh_run_summary(run_id)
            return stage

    def _refresh_run_summary(self, run_id: str):
        run_path = self._run_dir(run_id) / "run.json"
        run = _read_json(run_path)
        if not run:
            return
        stages = self._load_run_stages(run_id)
        completed = sum(1 for stage in stages if stage.get("status") == "SUCCESS")
        failed = sum(1 for stage in stages if stage.get("status") == "FAILED")
        current_stage = next(
            (
                stage["stage_id"]
                for stage in stages
                if stage.get("status") in {"RUNNING", "WAITING_APPROVAL", "PAUSED", "FAILED"}
            ),
            next(
                (stage["stage_id"] for stage in stages if stage.get("status") == "PENDING"),
                None,
            ),
        )
        run["summary"] = {
            "total_stages": len(stages),
            "completed_stages": completed,
            "failed_stages": failed,
        }
        run["current_stage"] = current_stage
        _write_json(run_path, run)

    def append_run_log(
        self,
        run_id: str,
        message: str,
        *,
        level: str = "INFO",
        stage_id: Optional[str] = None,
        extra: Optional[Dict[str, Any]] = None,
    ):
        with self._lock:
            log_path = self._run_dir(run_id) / "logs.jsonl"
            log_path.parent.mkdir(parents=True, exist_ok=True)
            entry = {
                "timestamp": _now_iso(),
                "level": level,
                "stage_id": stage_id,
                "message": message,
                "extra": extra or {},
            }
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    def get_run_logs(self, run_id: str, limit: int = 200) -> List[Dict[str, Any]]:
        with self._lock:
            log_path = self._run_dir(run_id) / "logs.jsonl"
            if not log_path.exists():
                return []
            lines = log_path.read_text(encoding="utf-8").splitlines()
            entries = []
            for line in lines[-limit:]:
                try:
                    entries.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
            return entries

    def register_artifact(
        self,
        run_id: str,
        *,
        stage_id: str,
        artifact_name: str,
        source_path: Path,
        artifact_type: str = "file",
        previewable: bool = True,
    ) -> Dict[str, Any]:
        with self._lock:
            run = self._load_run_core(run_id)
            if not run:
                raise ValueError(f"Run '{run_id}' does not exist")
            artifact_path = Path(run["paths"]["artifacts"]) / artifact_name
            artifact_path.parent.mkdir(parents=True, exist_ok=True)
            if source_path.resolve() != artifact_path.resolve():
                artifact_path.write_bytes(source_path.read_bytes())
            artifact = {
                "artifact_id": artifact_name,
                "run_id": run_id,
                "stage_id": stage_id,
                "artifact_type": artifact_type,
                "name": artifact_name,
                "path": str(artifact_path),
                "size_bytes": artifact_path.stat().st_size,
                "previewable": previewable,
                "created_at": _now_iso(),
            }
            stage = self.get_stage(run_id, stage_id)
            if stage is not None:
                artifact_ids = list(stage.get("artifact_ids", []))
                if artifact_name not in artifact_ids:
                    artifact_ids.append(artifact_name)
                    self.update_stage(run_id, stage_id, {"artifact_ids": artifact_ids})
            return artifact

    def recover_incomplete_runs(self):
        with self._lock:
            for run in self.list_runs():
                if run.get("status") == "RUNNING":
                    self.update_run(run["run_id"], {"status": "PAUSED"})
                for stage in run.get("stages", []):
                    if stage.get("status") == "RUNNING":
                        self.update_stage(run["run_id"], stage["stage_id"], {"status": "PAUSED"})


experiment_store = ExperimentStore()
