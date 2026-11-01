"""Тест CLI оцінки маршрутизації на синтетичних даних."""
import json

from app.ml import traffic
from app.ml.evaluate_routing import main as evaluate_main
from tests.synthetic import make_synthetic


def test_evaluate_routing_end_to_end(tmp_path):
    train = make_synthetic(600, 600, seed=1)
    X, y, _ = traffic.split_features(train)
    models = traffic.train_models(X, y, n_estimators=40)
    recommended = traffic.recommend_thresholds(*traffic.oob_scores(models, y))
    paths = traffic.save_artifacts(models, recommended, tmp_path / "models")

    test_path = tmp_path / "test.csv"
    make_synthetic(300, 300, seed=2, novel=True).to_csv(test_path, index=False)
    reports_dir = tmp_path / "reports"

    code = evaluate_main(["--model", str(paths["random_forest"]), "--test", str(test_path),
                          "--reports-dir", str(reports_dir)])
    assert code == 0

    result = json.loads((reports_dir / "routing_traffic.json").read_text(encoding="utf-8"))
    chosen = result["chosen"]
    assert chosen["thresholds"] == {"low": recommended["low"], "high": recommended["high"]}
    assert abs(chosen["automation_rate"] + chosen["manual_intervention_rate"] - 1.0) < 1e-3
    assert result["without_ai"]["manual_intervention_rate"] == 1.0
    assert len(result["grid"]) > 10
    assert (reports_dir / "traffic_routing.png").stat().st_size > 1000


def test_explicit_thresholds_override_recommended(tmp_path):
    train = make_synthetic(300, 300, seed=3)
    X, y, _ = traffic.split_features(train)
    models = traffic.train_models(X, y, n_estimators=20)
    paths = traffic.save_artifacts(models, {"low": 0.3, "high": 0.7}, tmp_path / "models")
    test_path = tmp_path / "test.csv"
    make_synthetic(100, 100, seed=4).to_csv(test_path, index=False)

    evaluate_main(["--model", str(paths["random_forest"]), "--test", str(test_path),
                   "--reports-dir", str(tmp_path / "r"), "--low", "0.1", "--high", "0.9"])
    result = json.loads((tmp_path / "r" / "routing_traffic.json").read_text(encoding="utf-8"))
    assert result["chosen"]["thresholds"] == {"low": 0.1, "high": 0.9}
