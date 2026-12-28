"""Phase 1 items 10 and 11: MLflow is opt-in, and one product name."""

import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def test_mlflow_is_a_declared_dependency():
    assert "mlflow" in (ROOT / "requirements.txt").read_text()


def test_gate_does_not_import_mlflow_by_default():
    code = "import sys, eval.regression_gate, eval.scorer; sys.exit('mlflow' in sys.modules)"
    assert subprocess.run([sys.executable, "-c", code], cwd=ROOT).returncode == 0


def test_mlflow_flag_logs_the_results_already_computed(monkeypatch):
    import types
    from eval import regression_gate, scorer

    logged = []
    monkeypatch.setitem(sys.modules, "eval.tracker",
                        types.SimpleNamespace(log_run=lambda **run: logged.append(run)))
    runs = []
    real = scorer.run_scorer
    monkeypatch.setattr(scorer, "GOLDEN_SET", scorer.GOLDEN_SET[:1])
    monkeypatch.setattr(scorer, "run_scorer", lambda: runs.append(1) or real())

    regression_gate.run_gate(include_llm_checks=False)
    assert logged == []
    regression_gate.run_gate(include_llm_checks=False, use_mlflow=True)
    assert len(logged) == 1 and len(runs) == 2
    assert "accuracy" in logged[0]["metrics"]


def test_old_product_name_is_gone():
    old = "Code" + "Check"
    files = [p for d in ("agents", "eval", "tests") for p in (ROOT / d).glob("*.py")]
    files += [ROOT / "README.md", ROOT / "cli.py", ROOT / "config.py"]
    assert [p.name for p in files if old in p.read_text()] == []
