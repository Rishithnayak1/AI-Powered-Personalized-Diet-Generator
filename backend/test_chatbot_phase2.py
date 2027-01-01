"""Focused Phase 2 checks independent of authentication and the live database."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from chatbot_ml import build_examples, build_independent_examples, train_and_evaluate


class ChatbotPhase2Tests(unittest.TestCase):
    def test_corpus_is_large_and_grouped(self):
        examples = build_examples()
        self.assertGreaterEqual(len(examples), 500)
        self.assertLessEqual(len(examples), 1000)
        self.assertGreaterEqual(len({item["intent"] for item in examples}), 8)
        self.assertTrue(all(item["group"] for item in examples))

    def test_report_has_required_metrics_and_confusion_matrices(self):
        with tempfile.TemporaryDirectory() as directory:
            report = train_and_evaluate(directory)
            self.assertIn(report["best_model"], ("logistic_regression", "linear_svm"))
            for model in report["models"].values():
                for metric in ("accuracy", "precision_macro", "recall_macro", "f1_macro", "f1_weighted", "mean_inference_ms"):
                    self.assertIn(metric, model)
                self.assertEqual(len(model["confusion_matrix"]), 8)
            self.assertEqual(report["independent_test_size"], len(build_independent_examples()))
            self.assertIn("complement_nb", report["models"])
            for name in ("logistic_regression", "linear_svm", "complement_nb"):
                self.assertIn("independent", report["models"][name])
                self.assertIn("mean_inference_ms", report["models"][name]["independent"])
            self.assertEqual(report["production_model"]["algorithm"], "linear_svm")
            self.assertGreater(report["production_evaluation"]["accuracy"], 0.85)
            self.assertTrue((Path(directory) / "chatbot_training_dataset.jsonl").is_file())
            self.assertTrue((Path(directory) / "chatbot_independent_test_dataset.jsonl").is_file())
            self.assertTrue((Path(directory) / "chatbot_unlisted_ingredient_audit.json").is_file())
            audit = json.loads((Path(directory) / "chatbot_unlisted_ingredient_audit.json").read_text())
            self.assertIn("unresolved", audit)


if __name__ == "__main__":
    unittest.main()
