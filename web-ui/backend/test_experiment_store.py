import tempfile
import unittest
from pathlib import Path

from experiment_store import ExperimentStore


class ExperimentStoreTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = ExperimentStore(Path(self.temp_dir.name) / "experiment_data")

    def tearDown(self):
        self.temp_dir.cleanup()

    def create_dataset_and_run(self):
        dataset = self.store.create_dataset(
            name="Store Smoke",
            mode="reproduce",
            source_type="jsonl",
            description="store test dataset",
            tags=["smoke"],
        )
        raw_path = Path(dataset["paths"]["raw"]) / "sample.jsonl"
        raw_path.write_text('{"context":"alpha"}\n', encoding="utf-8")
        self.store.add_dataset_file(
            dataset["dataset_id"],
            filename="sample.jsonl",
            saved_path=raw_path,
            size_bytes=raw_path.stat().st_size,
            file_type="jsonl",
        )
        run = self.store.create_run(
            dataset["dataset_id"],
            "paper_reproduce",
            "store-run",
            {"build_batch_size": 2},
        )
        return dataset, run

    def test_dataset_and_run_are_persisted_with_overview(self):
        dataset, run = self.create_dataset_and_run()

        dataset_detail = self.store.get_dataset(dataset["dataset_id"])
        run_detail = self.store.get_run(run["run_id"])
        overview = self.store.get_overview()

        self.assertEqual(dataset_detail["file_count"], 1)
        self.assertEqual(dataset_detail["status"], "raw_uploaded")
        self.assertEqual(len(dataset_detail["runs"]), 1)
        self.assertEqual(run_detail["dataset_name"], dataset["name"])
        self.assertEqual(run_detail["summary"]["total_stages"], 9)
        self.assertEqual(overview["dataset_count"], 1)
        self.assertEqual(overview["run_count"], 1)

    def test_register_artifact_updates_stage_and_run_listing(self):
        _, run = self.create_dataset_and_run()
        artifact_source = Path(self.temp_dir.name) / "artifact.json"
        artifact_source.write_text('{"ok": true}\n', encoding="utf-8")

        artifact = self.store.register_artifact(
            run["run_id"],
            stage_id="02_normalization",
            artifact_name="02_normalized.jsonl",
            source_path=artifact_source,
            artifact_type="jsonl",
        )

        stage = self.store.get_stage(run["run_id"], "02_normalization")
        run_detail = self.store.get_run(run["run_id"])

        self.assertEqual(artifact["artifact_id"], "02_normalized.jsonl")
        self.assertIn("02_normalized.jsonl", stage["artifact_ids"])
        self.assertEqual(run_detail["artifacts"][0]["name"], "02_normalized.jsonl")

    def test_overview_includes_recent_result_summary_metrics(self):
        _, run = self.create_dataset_and_run()
        summary_source = Path(self.temp_dir.name) / "09_run_summary.json"
        summary_source.write_text(
            """
{
  "generated_at": "2026-04-08T00:00:00+08:00",
  "question_count": 12,
  "answer_mode_count": 2,
  "best_mode_by_scoring": "hyper",
  "totals": {
    "duration_ms": 3210
  }
}
""".strip()
            + "\n",
            encoding="utf-8",
        )

        self.store.register_artifact(
            run["run_id"],
            stage_id="09_result_summary",
            artifact_name="09_run_summary.json",
            source_path=summary_source,
            artifact_type="json",
        )
        self.store.update_run(run["run_id"], {"status": "SUCCESS"})

        overview = self.store.get_overview()

        self.assertEqual(overview["evaluated_run_count"], 1)
        self.assertEqual(overview["dominant_best_mode"], "hyper")
        self.assertEqual(overview["best_mode_distribution"]["hyper"], 1)
        self.assertEqual(overview["recent_results"][0]["run_id"], run["run_id"])
        self.assertEqual(overview["recent_results"][0]["question_count"], 12)

    def test_recover_incomplete_runs_marks_running_items_as_paused(self):
        _, run = self.create_dataset_and_run()
        self.store.update_run(run["run_id"], {"status": "RUNNING"})
        self.store.update_stage(run["run_id"], "04_knowledge_build", {"status": "RUNNING"})

        self.store.recover_incomplete_runs()

        recovered_run = self.store.get_run(run["run_id"])
        recovered_stage = self.store.get_stage(run["run_id"], "04_knowledge_build")
        self.assertEqual(recovered_run["status"], "PAUSED")
        self.assertEqual(recovered_stage["status"], "PAUSED")

    def test_stage_summary_refreshes_after_updates(self):
        _, run = self.create_dataset_and_run()
        self.store.update_stage(run["run_id"], "01_dataset_import", {"status": "SUCCESS"})
        self.store.update_stage(run["run_id"], "02_normalization", {"status": "FAILED"})

        run_detail = self.store.get_run(run["run_id"])

        self.assertEqual(run_detail["summary"]["completed_stages"], 1)
        self.assertEqual(run_detail["summary"]["failed_stages"], 1)
        self.assertEqual(run_detail["current_stage"], "02_normalization")


if __name__ == "__main__":
    unittest.main()
