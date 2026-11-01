"""Тести ML-модуля трафіку на синтетичних даних (без завантаження реального датасету)."""
import json

import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from app.ml import traffic
from app.ml.train_traffic import main as train_main


def make_synthetic(n_normal: int, n_attack: int, seed: int, novel: bool = False) -> pd.DataFrame:
    """Імітація структури UNSW-NB15: числові ознаки, категоріальні proto/service/state, мітки."""
    rng = np.random.default_rng(seed)

    def block(n, shift, protos, category, label):
        data = {
            "dur": rng.lognormal(0.0 + 0.4 * shift, 0.5, n),
            "sbytes": rng.lognormal(6.0 + 0.8 * shift, 0.6, n),
            "dbytes": rng.lognormal(6.0, 0.6, n),
            "rate": rng.lognormal(3.0 + 0.5 * shift, 0.7, n),
            "sttl": rng.choice([62, 254, 31], n, p=[0.6, 0.3, 0.1]),
            "proto": rng.choice(protos, n),
            "service": rng.choice(["-", "http", "dns"], n),
            "state": rng.choice(["FIN", "INT", "CON"], n),
            "attack_cat": category,
            "label": label,
        }
        return pd.DataFrame(data)

    parts = [block(n_normal, 0.0, ["tcp", "udp"], "Normal", 0)]
    half = n_attack // 2
    parts.append(block(half, 3.0, ["tcp", "icmp"], "DoS", 1))
    parts.append(block(n_attack - half, 2.5, ["udp", "icmp"], "Worms" if novel else "Exploits", 1))
    df = pd.concat(parts, ignore_index=True).sample(frac=1.0, random_state=seed).reset_index(drop=True)
    df.insert(0, "id", np.arange(1, len(df) + 1))
    df.loc[df.sample(frac=0.01, random_state=seed).index, "dur"] = np.nan  # пропуски значень
    return df


@pytest.fixture(scope="module")
def trained():
    train = make_synthetic(900, 900, seed=1)
    test = make_synthetic(500, 500, seed=2, novel=True)
    X_train, y_train, _ = traffic.split_features(train)
    X_test, y_test, cats_test = traffic.split_features(test)
    models = traffic.train_models(X_train, y_train, n_estimators=60)
    return {"models": models, "X_train": X_train, "y_train": y_train, "X_test": X_test, "y_test": y_test,
            "cats_test": cats_test}


def test_load_dataset_normalizes_columns_and_categories(tmp_path):
    path = tmp_path / "flows.csv"
    path.write_text("ID, Label ,Attack_Cat,dur\n1,0, ,0.5\n2,1, Exploits ,0.1\n", encoding="utf-8")
    df = traffic.load_dataset(path)
    assert list(df.columns) == ["id", "label", "attack_cat", "dur"]
    assert df["attack_cat"].tolist() == ["Normal", "Exploits"]
    assert df["label"].tolist() == [0, 1]


def test_load_dataset_requires_label(tmp_path):
    path = tmp_path / "bad.csv"
    path.write_text("a,b\n1,2\n", encoding="utf-8")
    with pytest.raises(ValueError):
        traffic.load_dataset(path)


def test_split_features_drops_service_columns():
    X, y, categories = traffic.split_features(make_synthetic(50, 50, seed=3))
    assert not {"id", "label", "attack_cat"} & set(X.columns)
    assert set(y.unique()) == {0, 1}
    assert categories is not None


def test_forest_separates_synthetic_attacks(trained):
    scores = traffic.score_forest(trained["models"], trained["X_test"])
    assert scores.min() >= 0 and scores.max() <= 1
    assert roc_auc_score(trained["y_test"], scores) > 0.95


def test_isolation_forest_scores_are_unit_interval_and_rank_attacks_higher(trained):
    scores = traffic.score_iforest(trained["models"], trained["X_test"])
    y = trained["y_test"].to_numpy()
    assert scores.min() >= 0 and scores.max() <= 1
    assert scores[y == 1].mean() > scores[y == 0].mean()
    assert roc_auc_score(y, scores) > 0.8


def test_isolation_forest_false_positive_rate_is_near_target(trained):
    """Поріг 0.95 має давати близько 5 % хибних спрацювань на нормальному трафіку."""
    scores = traffic.score_iforest(trained["models"], trained["X_test"])
    y = trained["y_test"].to_numpy()
    fpr = (scores[y == 0] >= traffic.IFOREST_ALERT_THRESHOLD).mean()
    assert fpr < 0.15


def test_baseline_is_a_single_threshold_rule(trained):
    tree = trained["models"]["baseline"].named_steps["model"].tree_
    assert tree.max_depth == 1
    rule = traffic.baseline_rule(trained["models"])
    assert rule.startswith("атака, якщо ")


def test_unseen_category_value_does_not_break_inference(trained):
    X = trained["X_test"].head(20).copy()
    X["proto"] = "sctp"  # у навчанні такого протоколу не було
    assert len(traffic.score_forest(trained["models"], X)) == 20
    assert len(traffic.score_iforest(trained["models"], X)) == 20


def test_extra_columns_are_ignored_and_order_does_not_matter(trained):
    X = trained["X_test"].head(10)
    shuffled = X[list(reversed(X.columns))].assign(unexpected_column=1)
    assert np.allclose(traffic.score_forest(trained["models"], X), traffic.score_forest(trained["models"], shuffled))


def test_to_unit_scores_is_monotonic_and_bounded():
    calibration = np.sort(np.random.default_rng(0).normal(size=1000))
    raw = np.linspace(-10, 10, 50)
    unit = traffic.to_unit_scores(raw, calibration)
    assert unit.min() >= 0 and unit.max() <= 1
    assert np.all(np.diff(unit) >= 0)


def test_evaluate_counts_add_up(trained):
    scores = traffic.score_forest(trained["models"], trained["X_test"])
    result = traffic.evaluate(trained["y_test"], scores, 0.5)
    cm = result["confusion_matrix"]
    assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == len(trained["y_test"])
    assert 0 <= result["fpr"] <= 1 and 0 <= result["f1"] <= 1


def test_per_category_recall_lists_only_attack_types(trained):
    scores = traffic.score_forest(trained["models"], trained["X_test"])
    recall = traffic.per_category_recall(trained["cats_test"], trained["y_test"], scores, 0.5)
    assert set(recall) == {"DoS", "Worms"}
    assert all(0 <= value["recall"] <= 1 and value["n"] > 0 for value in recall.values())


def test_recommended_thresholds_are_valid(trained):
    y, scores = traffic.oob_scores(trained["models"], trained["y_train"])
    thresholds = traffic.recommend_thresholds(y, scores)
    assert 0 <= thresholds["low"] < thresholds["high"] <= 1


def test_recommend_thresholds_falls_back_when_impossible():
    y = np.array([0, 1, 0, 1])
    scores = np.array([0.5, 0.5, 0.5, 0.5])  # модель нічого не розрізняє
    result = traffic.recommend_thresholds(y, scores)
    assert 0 <= result["low"] < result["high"] <= 1


def test_feature_importance_is_sorted(trained):
    items = traffic.feature_importance(trained["models"], top=5)
    assert len(items) == 5
    values = [item["importance"] for item in items]
    assert values == sorted(values, reverse=True)


def test_artifact_roundtrip_gives_same_scores(trained, tmp_path):
    thresholds = {"low": 0.3, "high": 0.7, "source": "test"}
    paths = traffic.save_artifacts(trained["models"], thresholds, tmp_path)
    X = trained["X_test"].head(50)

    forest = traffic.load_artifact(paths["random_forest"])
    assert np.allclose(traffic.score_with_artifact(forest, X), traffic.score_forest(trained["models"], X))
    iforest = traffic.load_artifact(paths["isolation_forest"])
    assert np.allclose(traffic.score_with_artifact(iforest, X), traffic.score_iforest(trained["models"], X))
    assert forest["recommended_thresholds"] == thresholds


def test_training_cli_end_to_end(tmp_path):
    train_path, test_path = tmp_path / "train.csv", tmp_path / "test.csv"
    make_synthetic(400, 400, seed=5).to_csv(train_path, index=False)
    make_synthetic(200, 200, seed=6, novel=True).to_csv(test_path, index=False)
    reports_dir, models_dir = tmp_path / "reports", tmp_path / "models"

    code = train_main([
        "--train", str(train_path), "--test", str(test_path),
        "--reports-dir", str(reports_dir), "--models-dir", str(models_dir), "--trees", "30",
    ])
    assert code == 0

    summary = json.loads((reports_dir / "metrics_traffic.json").read_text(encoding="utf-8"))
    assert set(summary["results"]) == {"random_forest", "isolation_forest", "baseline_rule"}
    assert summary["results"]["random_forest"]["f1"] > summary["results"]["baseline_rule"]["f1"]
    assert 0 <= summary["recommended_thresholds"]["low"] < summary["recommended_thresholds"]["high"] <= 1
    assert set(summary["recall_by_attack_category"]["random_forest"]) == {"DoS", "Worms"}
    for name in ("traffic_roc.png", "traffic_confusion.png", "traffic_metrics.png", "traffic_importance.png"):
        assert (reports_dir / name).stat().st_size > 1000
    assert (models_dir / "traffic_random_forest.joblib").exists()
    assert (models_dir / "traffic_isolation_forest.joblib").exists()
