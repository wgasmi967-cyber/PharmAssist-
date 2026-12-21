import json
import tempfile
import unittest
from pathlib import Path

from app.agent.evaluation.metrics import build_report, percentile
from app.agent.evaluation.llm_evaluator import BFCL_MODEL_ALIAS, _load_bfcl
from app.agent.evaluation.schemas import BFCLConfig


class BFCLConfigurationTests(unittest.TestCase):
    def test_loader_imports_official_symbols_with_optional_provider_isolation(self):
        generation, evaluator, load_dataset_entry, mapping, model_config, handler = _load_bfcl()
        self.assertTrue(callable(generation.main))
        self.assertTrue(callable(generation.parse_test_category_argument))
        self.assertTrue(callable(evaluator.main))
        self.assertTrue(callable(load_dataset_entry))
        self.assertIsInstance(mapping, dict)
        self.assertTrue(callable(handler))

    def test_free_model_required(self):
        with self.assertRaises(ValueError):
            BFCLConfig(provider="openrouter", model="paid-model").validate()
        self.assertEqual(
            BFCLConfig(provider="openrouter", model="vendor/model:free").validate().model,
            "vendor/model:free",
        )

    def test_percentile(self):
        self.assertEqual(percentile([1, 2, 3, 4], 0.5), 2.5)


class BFCLReportTests(unittest.TestCase):
    def test_report_aggregates_official_artifacts(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            alias = BFCL_MODEL_ALIAS
            score = root / "score" / alias / "non_live"
            result = root / "result" / alias / "non_live"
            score.mkdir(parents=True)
            result.mkdir(parents=True)
            (score / "BFCL_v4_simple_python_score.json").write_text(
                "\n".join([
                    json.dumps({"accuracy": 0.5, "correct_count": 1, "total_count": 2}),
                    json.dumps({"valid": True}), json.dumps({"valid": False}),
                ]) + "\n", encoding="utf-8"
            )
            (result / "BFCL_v4_simple_python_result.json").write_text(
                json.dumps({"id": "simple_python_0", "result": [], "latency": 1.0, "input_token_count": 10, "output_token_count": 4}) + "\n",
                encoding="utf-8",
            )
            config = BFCLConfig(provider="openrouter", model="vendor/model:free", output_dir=root)
            report = build_report(config, "2025.12.17", alias)
            self.assertEqual(report.metrics["official_accuracy_by_category"]["simple_python"]["accuracy"], 0.5)
            self.assertEqual(report.metrics["invalid_tool_call_rate"], 0.5)
            self.assertTrue(report.json_path.exists())
            self.assertTrue(report.csv_path.exists())


if __name__ == "__main__":
    unittest.main()
