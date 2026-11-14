"""Тести ML-модуля виявлення фішингових URL на синтетичних даних (без завантаження реального датасету)."""
import json
import math

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.metrics import roc_auc_score

from app.ml import check_url, phishing, traffic
from app.ml.train_phishing import main as train_main
from tests.synthetic_urls import make_synthetic_urls

WEIRD_INPUTS = [
    "", "   ", "http://", "https://", "http://[::1", "http://[::1]:8080/x", "///", "@", "a@b@c.com", "http://:80",
    "http://exa mple.com/ with spaces?q=1#frag", "http://пример.рф/путь", "x" * 5000, "http://a.com/" + "%41" * 50,
    "javascript:alert(1)", "http://1.2.3.4.5.6/", "ftp://user:pass@host.com:21/file",
]


@pytest.fixture(scope="module")
def trained():
    train = make_synthetic_urls(600, 600, seed=1)
    test = make_synthetic_urls(300, 300, seed=2)
    X_train = phishing.features_frame(train["url"])
    X_test = phishing.features_frame(test["url"])
    models = phishing.train_models(X_train, train["label"], n_estimators=60)
    return {"models": models, "train": train, "test": test, "X_test": X_test}


# ------------------------------------------------------------ розбір URL


def test_normalize_url_strips_scheme_and_www():
    assert phishing.normalize_url("HTTPS://WWW.Example.com/Path") == "Example.com/Path"
    assert phishing.normalize_url("  http://a.b  ") == "a.b"
    assert phishing.normalize_url("//x.com/p") == "x.com/p"
    assert phishing.normalize_url("www.x.com") == "x.com"
    assert phishing.normalize_url("ftp://files.example.org") == "files.example.org"
    assert phishing.normalize_url("https://www.example.com/") == "example.com"
    assert phishing.normalize_url("example.com///") == "example.com"
    assert phishing.normalize_url("example.com/a/") == "example.com/a"


def test_split_url_parts():
    parts = phishing.split_url("user:pw@Host.Example.com:8080/a/b?x=1&y=2#top")
    assert parts["host"] == "host.example.com" and parts["port"] == "8080"
    assert parts["userinfo"] == "user:pw" and parts["has_userinfo"] is True
    assert (parts["path"], parts["query"], parts["fragment"]) == ("/a/b", "x=1&y=2", "top")
    assert phishing.split_url("[2001:db8::1]:443/x")["host"] == "2001:db8::1"


def test_registered_domain_is_last_two_labels():
    assert phishing.registered_domain("https://www.a.b.example.com/x") == "example.com"
    assert phishing.registered_domain("example.com") == "example.com"
    assert phishing.registered_domain("localhost") == "localhost"
    assert phishing.registered_domain("") == ""


# ------------------------------------------------------------ ознаки


def test_features_do_not_depend_on_scheme_or_www():
    variants = ["https://www.example.com/a?b=1", "http://example.com/a?b=1", "example.com/a?b=1", "HTTP://WWW.example.com/a?b=1"]
    assert phishing.extract_features("https://www.example.com/") == phishing.extract_features("example.com")
    first = phishing.extract_features(variants[0])
    for variant in variants[1:]:
        assert phishing.extract_features(variant) == first


def test_feature_names_are_unique_and_match_extractor_output():
    assert len(set(phishing.FEATURE_NAMES)) == len(phishing.FEATURE_NAMES) >= 30
    assert list(phishing.extract_features("example.com")) == list(phishing.FEATURE_NAMES)


def test_ip_host_and_port():
    features = phishing.extract_features("http://192.168.0.1:8080/login.php")
    assert features["host_is_ip"] == 1 and features["has_port"] == 1
    assert features["subdomain_count"] == 0 and features["tld_length"] == 0
    assert phishing.extract_features("https://example.com:443/")["has_port"] == 0
    assert phishing.extract_features("http://example.com/")["host_is_ip"] == 0


def test_userinfo_trick_is_detected_and_counted_as_brand_mismatch():
    features = phishing.extract_features("http://paypal.com@evil.example.top/login")
    assert features["has_userinfo"] == 1 and features["at_count"] == 1
    assert features["brand_mismatch"] == 1


def test_brand_mismatch_distinguishes_real_and_fake_brand_domains():
    assert phishing.extract_features("https://www.paypal.com/signin")["brand_mismatch"] == 0
    assert phishing.extract_features("https://paypal.com.secure-check.xyz/signin")["brand_mismatch"] == 1
    assert phishing.extract_features("https://evil.xyz/paypal/login")["brand_mismatch"] == 1
    assert phishing.extract_features("https://garden.org/plants")["brand_mismatch"] == 0


def test_keywords_subdomains_and_punycode():
    features = phishing.extract_features("http://login.verify.account.secure.example.com/update")
    assert features["keyword_count"] >= 5
    assert features["subdomain_count"] == 4
    assert phishing.extract_features("http://xn--pple-43d.com/")["has_punycode"] == 1
    assert phishing.extract_features("https://bit.ly/abc")["is_shortener"] == 1


def test_counts_and_ratios():
    features = phishing.extract_features("example.com/a/b?x=1&y=2&z=%41")
    assert features["slash_count"] == 2 and features["question_count"] == 1
    assert features["param_count"] == 3 and features["percent_encoded_count"] == 1
    assert features["max_digit_run"] == 2  # «41» у %41
    assert 0 < features["digit_ratio"] < 1
    assert math.isclose(features["digit_ratio"] + features["letter_ratio"] + features["special_char_ratio"], 1.0)


@pytest.mark.parametrize("raw", WEIRD_INPUTS)
def test_extractor_never_fails_and_returns_finite_non_negative_values(raw):
    features = phishing.extract_features(raw)
    assert list(features) == list(phishing.FEATURE_NAMES)
    assert all(math.isfinite(value) and value >= 0 for value in features.values())


def test_host_features_do_not_depend_on_path_or_query():
    assert set(phishing.HOST_FEATURES) <= set(phishing.FEATURE_NAMES)
    bare = phishing.extract_features("example.com")
    deep = phishing.extract_features("example.com/some/deep/path.php?id=1&login=2#top")
    for name in phishing.HOST_FEATURES:
        assert bare[name] == deep[name], name
    assert any(bare[name] != deep[name] for name in phishing.FEATURE_NAMES)


def test_features_frame_shape_order_and_empty_input():
    frame = phishing.features_frame(["a.com", "http://b.org/x"])
    assert list(frame.columns) == list(phishing.FEATURE_NAMES) and len(frame) == 2
    assert (frame.dtypes == float).all()
    empty = phishing.features_frame([])
    assert len(empty) == 0 and list(empty.columns) == list(phishing.FEATURE_NAMES)


# ------------------------------------------------------------ датасет


def write_csv(tmp_path, text, name="urls.csv"):
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_load_phiusiil_like_file_maps_labels_and_cleans(tmp_path):
    path = write_csv(
        tmp_path,
        "FILENAME,URL,Domain,label\n"
        "1.txt,https://good.com/,good.com,1\n"
        "2.txt,https://bad.xyz/login,bad.xyz,0\n"
        "3.txt,https://bad.xyz/login,bad.xyz,0\n"  # дублікат
        "4.txt,https://both.com/,both.com,1\n"
        "5.txt,https://both.com/,both.com,0\n"  # суперечлива мітка
        "6.txt,,empty.com,1\n"  # порожній URL
        "7.txt,https://other-bad.top/a,other-bad.top,0\n",
    )
    df, stats = phishing.load_url_dataset(path)
    assert list(df.columns) == ["url", "label"]
    assert dict(zip(df["url"], df["label"])) == {
        "https://good.com/": 0,
        "https://bad.xyz/login": 1,
        "https://other-bad.top/a": 1,
    }
    assert stats["rows_raw"] == 7
    assert stats["conflicting_removed"] == 2 and stats["duplicates_removed"] == 1
    assert (stats["rows"], stats["phishing"], stats["legitimate"]) == (3, 2, 1)


def test_load_supports_column_order_case_and_custom_names(tmp_path):
    path = write_csv(tmp_path, "Class,Link\n1,http://a.com\n0,http://b.com\n")
    df, _ = phishing.load_url_dataset(path, url_column="link", label_column="CLASS", phishing_value=1)
    assert dict(zip(df["url"], df["label"])) == {"http://a.com": 1, "http://b.com": 0}


@pytest.mark.parametrize(
    "text, kwargs",
    [
        ("a,b\n1,2\n", {}),  # немає потрібних колонок
        ("url,label\nhttp://a.com,1\nhttp://b.com,1\n", {}),  # один клас
        ("url,label\nhttp://a.com,1\nhttp://b.com,2\n", {"phishing_value": 0}),  # значення фішингу немає
        ("url,label\nhttp://a.com,yes\nhttp://b.com,no\n", {}),  # мітки не числа
    ],
)
def test_load_rejects_bad_files(tmp_path, text, kwargs):
    with pytest.raises(ValueError):
        phishing.load_url_dataset(write_csv(tmp_path, text), **kwargs)


def test_random_split_is_stratified_and_complete():
    df = make_synthetic_urls(300, 300, seed=5)
    train_idx, test_idx = phishing.split_indices(df, "random", test_size=0.25, seed=1)
    assert set(train_idx).isdisjoint(test_idx) and len(train_idx) + len(test_idx) == len(df)
    share_all = df["label"].mean()
    assert abs(df["label"].iloc[test_idx].mean() - share_all) < 0.03


def test_domain_split_never_shares_a_domain():
    df = make_synthetic_urls(300, 300, seed=6)
    shared = pd.concat([df.iloc[:40], df.iloc[:40]]).assign(url=lambda d: d["url"] + "/copy")  # ті самі домени
    df = phishing.add_domain_column(pd.concat([df, shared], ignore_index=True))
    train_idx, test_idx = phishing.split_indices(df, "domain", test_size=0.25, seed=1)
    assert set(df["domain"].iloc[train_idx]).isdisjoint(set(df["domain"].iloc[test_idx]))
    assert len(test_idx) > 0 and len(train_idx) > 0


def test_without_path_mask_and_path_presence():
    urls = ["https://a.com", "https://a.com/", "https://b.org/x", "https://c.net?q=1", "http://d.xyz/login"]
    X = phishing.features_frame(urls)
    assert phishing.without_path_mask(X).tolist() == [True, True, False, False, False]
    share = phishing.path_presence(X, [0, 0, 0, 1, 1])
    assert share == {"legitimate": pytest.approx(1 / 3), "phishing": 1.0}
    assert phishing.path_presence(X.head(2), [0, 0])["phishing"] is None


def test_unknown_split_protocol_is_rejected():
    with pytest.raises(ValueError):
        phishing.split_indices(make_synthetic_urls(20, 20, seed=1), "whatever")


# ------------------------------------------------------------ моделі


def test_forest_separates_synthetic_phishing(trained):
    scores = phishing.score_model(trained["models"], "forest", trained["X_test"])
    assert scores.min() >= 0 and scores.max() <= 1
    assert roc_auc_score(trained["test"]["label"], scores) > 0.95


def test_logreg_and_baseline_are_weaker_or_equal_but_valid(trained):
    y = trained["test"]["label"]
    forest = roc_auc_score(y, phishing.score_model(trained["models"], "forest", trained["X_test"]))
    logreg = roc_auc_score(y, phishing.score_model(trained["models"], "logreg", trained["X_test"]))
    baseline = roc_auc_score(y, phishing.score_model(trained["models"], "baseline", trained["X_test"]))
    assert logreg > 0.9
    assert baseline < forest + 1e-9  # одне правило не краще за ансамбль


def test_host_only_model_works_and_uses_only_host_columns(trained):
    models = trained["models"]
    assert models["host_columns"] == list(phishing.HOST_FEATURES)
    scores = phishing.score_model(models, "forest_host", trained["X_test"])
    assert scores.min() >= 0 and scores.max() <= 1
    assert roc_auc_score(trained["test"]["label"], scores) > 0.85
    items = phishing.feature_importance(models, top=5, variant="host")
    assert all(item["feature"] in phishing.HOST_FEATURES for item in items)
    y_oob, scores_oob = phishing.oob_scores(models, trained["train"]["label"], variant="host")
    assert len(y_oob) == len(scores_oob) > 0
    with pytest.raises(ValueError):
        phishing.oob_scores(models, trained["train"]["label"], variant="other")


def test_baseline_rule_is_readable(trained):
    rule = phishing.baseline_rule(trained["models"])
    assert rule.startswith("фішинг, якщо ")
    assert any(name in rule for name in phishing.FEATURE_NAMES)


def test_oob_scores_and_thresholds(trained):
    y_oob, scores_oob = phishing.oob_scores(trained["models"], trained["train"]["label"])
    assert len(y_oob) == len(scores_oob) > 0 and not np.isnan(scores_oob).any()
    thresholds = traffic.recommend_thresholds(y_oob, scores_oob)
    assert 0 <= thresholds["low"] < thresholds["high"] <= 1


def test_feature_importance_is_sorted(trained):
    items = phishing.feature_importance(trained["models"], top=10)
    values = [item["importance"] for item in items]
    assert len(items) == 10 and values == sorted(values, reverse=True)
    assert all(item["feature"] in phishing.FEATURE_NAMES for item in items)


def test_evaluate_reuses_traffic_metrics(trained):
    scores = phishing.score_model(trained["models"], "forest", trained["X_test"])
    result = traffic.evaluate(trained["test"]["label"], scores, phishing.FOREST_THRESHOLD)
    cm = result["confusion_matrix"]
    assert cm["tn"] + cm["fp"] + cm["fn"] + cm["tp"] == len(trained["test"])
    assert result["recall"] > 0.8 and result["precision"] > 0.8


# ------------------------------------------------------------ збереження та оцінка URL


def test_artifact_roundtrip_gives_same_scores(trained, tmp_path):
    thresholds = {"low": 0.2, "high": 0.7, "source": "random_forest_oob"}
    path = phishing.save_artifact(trained["models"], thresholds, tmp_path)
    artifact = phishing.load_artifact(path)
    assert artifact["kind"] == "phishing_random_forest" and artifact["recommended_thresholds"] == thresholds
    urls = trained["test"]["url"].head(20)
    expected = phishing.score_model(trained["models"], "forest", phishing.features_frame(urls))
    assert np.allclose(phishing.score_urls(artifact, urls), expected)


def test_obvious_phishing_scores_higher_than_obvious_legit(trained, tmp_path):
    artifact = phishing.load_artifact(phishing.save_artifact(trained["models"], {"low": 0.2, "high": 0.7}, tmp_path))
    legit, phish = phishing.score_urls(
        artifact,
        ["https://www.gardenxyzq.com/", "http://paypal-update.secure-login.qwertyui.xyz/verify/account?id=4711&token=abc"],
    )
    assert phish > 0.8 > 0.2 > legit


def test_host_artifact_roundtrip_scores_with_host_columns_only(trained, tmp_path):
    path = phishing.save_artifact(trained["models"], {"low": 0.2, "high": 0.7}, tmp_path, variant="host")
    artifact = phishing.load_artifact(path)
    assert artifact["variant"] == "host" and artifact["feature_columns"] == list(phishing.HOST_FEATURES)
    urls = trained["test"]["url"].head(15)
    expected = phishing.score_model(trained["models"], "forest_host", phishing.features_frame(urls))
    assert np.allclose(phishing.score_urls(artifact, urls), expected)
    with pytest.raises(ValueError):
        phishing.save_artifact(trained["models"], {"low": 0.2, "high": 0.7}, tmp_path, variant="other")


def test_artifact_with_other_feature_set_is_rejected(trained, tmp_path):
    path = phishing.save_artifact(trained["models"], {"low": 0.2, "high": 0.7}, tmp_path)
    artifact = joblib.load(path)
    artifact["features_version"] = "url-lexical-v0"
    joblib.dump(artifact, path)
    with pytest.raises(ValueError, match="Повторіть навчання"):
        phishing.load_artifact(path)


def test_artifact_of_other_kind_is_rejected(tmp_path):
    path = tmp_path / "other.joblib"
    joblib.dump({"kind": "traffic_random_forest"}, path)
    with pytest.raises(ValueError, match="phishing_random_forest"):
        phishing.load_artifact(path)


# ------------------------------------------------------------ скрипти


@pytest.fixture(scope="module")
def trained_cli(tmp_path_factory):
    """Повний запуск навчання на синтетичному файлі у форматі PhiUSIIL (там 1 — легітимний, 0 — фішинг)."""
    root = tmp_path_factory.mktemp("phishing_cli")
    df = make_synthetic_urls(400, 400, seed=11)
    file_df = pd.DataFrame({"FILENAME": range(len(df)), "URL": df["url"], "label": 1 - df["label"]})
    data = root / "PhiUSIIL_like.csv"
    file_df.to_csv(data, index=False)
    models_dir, reports_dir = root / "models", root / "reports"
    code = train_main(
        ["--data", str(data), "--models-dir", str(models_dir), "--reports-dir", str(reports_dir), "--trees", "30"]
    )
    return {"code": code, "models_dir": models_dir, "reports_dir": reports_dir}


def test_training_script_writes_all_outputs(trained_cli):
    assert trained_cli["code"] == 0
    reports = trained_cli["reports_dir"]
    for name in ("metrics_phishing.json", "phishing_roc.png", "phishing_confusion.png", "phishing_metrics.png",
                 "phishing_importance.png", "phishing_protocols.png"):
        assert (reports / name).stat().st_size > 0, name
    assert (trained_cli["models_dir"] / "phishing_random_forest.joblib").stat().st_size > 0


def test_training_summary_contents(trained_cli):
    summary = json.loads((trained_cli["reports_dir"] / "metrics_phishing.json").read_text(encoding="utf-8"))
    assert summary["primary_protocol"] == "domain" and set(summary["protocols"]) == {"domain", "random"}
    assert set(summary["results"]) == {"forest", "forest_host", "logreg", "baseline"}
    assert summary["served_model"] == "full"
    presence = summary["dataset"]["path_presence"]
    assert 0 <= presence["legitimate"] <= 1 and 0 <= presence["phishing"] <= 1
    assert summary["dataset"]["host_features"] == list(phishing.HOST_FEATURES)
    no_path = summary["results_without_path"]
    assert no_path is None or (no_path["legitimate"] > 0 and no_path["phishing"] > 0)
    assert summary["results"]["forest"]["roc_auc"] > 0.9
    assert summary["dataset"]["cleaning"]["phishing"] > 0
    assert summary["dataset"]["features_version"] == phishing.FEATURES_VERSION
    thresholds = summary["recommended_thresholds"]
    assert 0 <= thresholds["low"] < thresholds["high"] <= 1
    assert summary["routing_on_test"]["flows"] == summary["protocols"]["domain"]["test"]["rows"]
    domain_test = summary["protocols"]["domain"]["test"]
    assert domain_test["rows"] > 0 and summary["protocols"]["domain"]["train"]["rows"] > 0


def test_training_summary_compares_model_with_and_without_rules(trained_cli):
    summary = json.loads((trained_cli["reports_dir"] / "metrics_phishing.json").read_text(encoding="utf-8"))
    hybrid = summary["hybrid"]
    assert hybrid["rows"] == summary["protocols"]["domain"]["test"]["rows"]
    assert set(hybrid["results"]) == {"model_only", "hybrid", "rules_only"}
    assert {item["scope"] for item in hybrid["rules"]} == {"url", "text"}
    # правила лише підвищують оцінку, тож за тих самих порогів повнота не падає, а хибних тривог не меншає
    model, combined = hybrid["results"]["model_only"], hybrid["results"]["hybrid"]
    assert combined["recall"] >= model["recall"] and combined["fpr"] >= model["fpr"]
    assert hybrid["routing"]["hybrid"]["missed_attack_rate"] <= hybrid["routing"]["model_only"]["missed_attack_rate"]
    assert hybrid["routing"]["hybrid"]["flows"] == hybrid["rows"]
    fired = hybrid["rule_fired_share"]
    assert 0 <= fired["legitimate"] <= 1 and 0 <= fired["phishing"] <= 1


def test_rule_scores_in_hybrid_evaluation_match_single_url_logic(trained):
    from app.ml import phishing_rules

    urls = trained["test"]["url"].tolist()[:40]
    from_frame = phishing_rules.rule_scores_frame(phishing.features_frame(urls))
    one_by_one = [phishing_rules.url_rule_score(phishing.extract_features(url)) for url in urls]
    assert from_frame == pytest.approx(one_by_one)


def test_check_url_script_prints_verdicts(trained_cli, capsys):
    model = trained_cli["models_dir"] / "phishing_random_forest.joblib"
    code = check_url.main(["--model", str(model), "https://www.gardenxyzq.com/",
                           "http://paypal.com@qwertyuiop4711.top/confirm/account?id=4711"])
    output = capsys.readouterr().out
    assert code == 0
    assert output.count("оцінка") == 2 and "ознаки:" in output
    assert "legitimate" in output and ("phishing" in output or "suspicious" in output)
    assert output.count("правила:") == 2 and "userinfo_trick" in output  # пояснення: яке правило спрацювало


def test_training_can_serve_the_host_only_model(tmp_path):
    df = make_synthetic_urls(300, 300, seed=12)
    data = tmp_path / "urls.csv"
    pd.DataFrame({"url": df["url"], "label": df["label"]}).to_csv(data, index=False)
    code = train_main(
        ["--data", str(data), "--phishing-label", "1", "--models-dir", str(tmp_path / "m"),
         "--reports-dir", str(tmp_path / "r"), "--trees", "20", "--served-model", "host"]
    )
    assert code == 0
    artifact = phishing.load_artifact(tmp_path / "m" / "phishing_random_forest.joblib")
    assert artifact["variant"] == "host" and artifact["feature_columns"] == list(phishing.HOST_FEATURES)
    summary = json.loads((tmp_path / "r" / "metrics_phishing.json").read_text(encoding="utf-8"))
    assert summary["served_model"] == "host"
    assert all(item["feature"] in phishing.HOST_FEATURES for item in summary["feature_importance"])
