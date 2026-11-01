"""AI-модуль виявлення аномалій у мережевому трафіку.

Три моделі, які порівнюються між собою (див. лекцію «Інтелектуальна автоматизація», розділ про baseline):

* baseline        — просте порогове правило (дерево рішень глибини 1), «що було б без AI»;
* isolation forest — навчання БЕЗ учителя на нормальному трафіку, ловить невідомі аномалії;
* random forest   — навчання З учителем, найточніша на відомих типах атак.

Усі моделі повертають оцінку в проміжку [0, 1], яку далі використовує Decision Engine
(пороги low / high з таблиці detection_thresholds).
"""
from __future__ import annotations

from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import IsolationForest, RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.metrics import (
    average_precision_score,
    confusion_matrix,
    f1_score,
    precision_recall_curve,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OrdinalEncoder
from sklearn.tree import DecisionTreeClassifier

LABEL_COLUMN = "label"  # 0 — нормальний трафік, 1 — атака
CATEGORY_COLUMN = "attack_cat"  # тип атаки (використовуємо лише для аналізу, не як ознаку)
NORMAL_CATEGORY = "Normal"
SERVICE_COLUMNS = ("id", LABEL_COLUMN, CATEGORY_COLUMN)  # не є ознаками потоку

RANDOM_STATE = 42
FOREST_THRESHOLD = 0.5  # класичний поріг для ймовірності
BASELINE_THRESHOLD = 0.5
IFOREST_ALERT_THRESHOLD = 0.95  # ≈5 % хибних спрацювань на нормальному трафіку
DEFAULT_LOW, DEFAULT_HIGH = 0.3, 0.7  # запасні пороги, якщо розрахунок неможливий


# ---------------------------------------------------------------- дані


def load_dataset(path: str | Path) -> pd.DataFrame:
    """Читає CSV, приводить назви колонок до нижнього регістру, перевіряє мітку."""
    df = pd.read_csv(path)
    df.columns = [str(c).strip().lower() for c in df.columns]
    if LABEL_COLUMN not in df.columns:
        raise ValueError(f"У файлі {path} немає колонки '{LABEL_COLUMN}'")
    df[LABEL_COLUMN] = df[LABEL_COLUMN].astype(int)
    if CATEGORY_COLUMN in df.columns:
        categories = df[CATEGORY_COLUMN].fillna(NORMAL_CATEGORY).astype(str).str.strip()
        df[CATEGORY_COLUMN] = categories.replace("", NORMAL_CATEGORY)
    return df


def split_features(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.Series, pd.Series | None]:
    """Відокремлює ознаки X, мітку y та (якщо є) тип атаки."""
    categories = df[CATEGORY_COLUMN] if CATEGORY_COLUMN in df.columns else None
    features = df.drop(columns=[c for c in SERVICE_COLUMNS if c in df.columns])
    return features, df[LABEL_COLUMN], categories


def describe_dataset(df: pd.DataFrame) -> dict:
    return {
        "rows": int(len(df)),
        "normal": int((df[LABEL_COLUMN] == 0).sum()),
        "attacks": int((df[LABEL_COLUMN] == 1).sum()),
    }


# ---------------------------------------------------------------- моделі


def build_preprocessor(X: pd.DataFrame) -> ColumnTransformer:
    """Числові ознаки: заповнення пропусків медіаною. Категоріальні (proto, service, state):
    порядкове кодування; невідомі раніше значення отримують код -1 і не ламають інференс."""
    numeric = [c for c in X.columns if pd.api.types.is_numeric_dtype(X[c])]
    categorical = [c for c in X.columns if c not in numeric]
    transformers: list = [("num", SimpleImputer(strategy="median"), numeric)]
    if categorical:
        encoder = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
        transformers.append(("cat", encoder, categorical))
    return ColumnTransformer(transformers, verbose_feature_names_out=False)


def make_forest(X: pd.DataFrame, n_estimators: int, seed: int) -> Pipeline:
    model = RandomForestClassifier(
        n_estimators=n_estimators,
        min_samples_leaf=3,
        max_samples=0.3,  # менші дерева: компактніший файл моделі, швидше навчання
        class_weight="balanced_subsample",
        oob_score=True,  # out-of-bag оцінки потрібні для підбору порогів без «підглядання» у тест
        n_jobs=-1,
        random_state=seed,
    )
    return Pipeline([("prep", build_preprocessor(X)), ("model", model)])


def make_iforest(X: pd.DataFrame, n_estimators: int, seed: int) -> Pipeline:
    model = IsolationForest(n_estimators=n_estimators, contamination="auto", n_jobs=-1, random_state=seed)
    return Pipeline([("prep", build_preprocessor(X)), ("model", model)])


def make_baseline(X: pd.DataFrame, seed: int) -> Pipeline:
    """Одне порогове правило за однією ознакою — найпростіша альтернатива AI."""
    model = DecisionTreeClassifier(max_depth=1, class_weight="balanced", random_state=seed)
    return Pipeline([("prep", build_preprocessor(X)), ("model", model)])


def raw_anomaly(pipeline: Pipeline, X: pd.DataFrame) -> np.ndarray:
    """Сира оцінка Isolation Forest: чим більше, тим аномальніший потік."""
    return -pipeline.score_samples(X)


def to_unit_scores(raw: np.ndarray, calibration_sorted: np.ndarray) -> np.ndarray:
    """Перетворює сиру оцінку на [0, 1]: частка «нормальних» потоків із меншою аномальністю.
    Значення 0.95 означає: потік аномальніший за 95 % нормального трафіку."""
    return np.searchsorted(calibration_sorted, raw, side="right") / len(calibration_sorted)


def train_models(X_train: pd.DataFrame, y_train: pd.Series, n_estimators: int = 150, seed: int = RANDOM_STATE) -> dict:
    """Навчає три моделі. Isolation Forest бачить лише нормальний трафік; частина нормальних
    потоків (20 %) відкладається для калібрування оцінки в проміжок [0, 1]."""
    forest = make_forest(X_train, n_estimators, seed).fit(X_train, y_train)
    baseline = make_baseline(X_train, seed).fit(X_train, y_train)

    X_normal = X_train.loc[y_train.to_numpy() == 0]
    X_fit, X_calib = train_test_split(X_normal, test_size=0.2, random_state=seed)
    iforest = make_iforest(X_train, max(n_estimators, 100), seed).fit(X_fit)
    calibration = np.sort(raw_anomaly(iforest, X_calib))

    return {
        "forest": forest,
        "iforest": iforest,
        "baseline": baseline,
        "calibration_scores": calibration,
        "feature_columns": list(X_train.columns),
    }


# ---------------------------------------------------------------- оцінювання


def score_forest(models: dict, X: pd.DataFrame) -> np.ndarray:
    return models["forest"].predict_proba(X[models["feature_columns"]])[:, 1]


def score_iforest(models: dict, X: pd.DataFrame) -> np.ndarray:
    raw = raw_anomaly(models["iforest"], X[models["feature_columns"]])
    return to_unit_scores(raw, models["calibration_scores"])


def score_baseline(models: dict, X: pd.DataFrame) -> np.ndarray:
    return models["baseline"].predict_proba(X[models["feature_columns"]])[:, 1]


def evaluate(y_true, scores, threshold: float) -> dict:
    """Метрики якості виявлення при заданому порозі."""
    y_true = np.asarray(y_true)
    scores = np.asarray(scores)
    y_pred = (scores >= threshold).astype(int)
    tn, fp, fn, tp = confusion_matrix(y_true, y_pred, labels=[0, 1]).ravel()
    return {
        "threshold": float(threshold),
        "precision": float(precision_score(y_true, y_pred, zero_division=0)),
        "recall": float(recall_score(y_true, y_pred, zero_division=0)),
        "f1": float(f1_score(y_true, y_pred, zero_division=0)),
        "fpr": float(fp / (fp + tn)) if (fp + tn) else 0.0,
        "accuracy": float((tp + tn) / len(y_true)),
        "roc_auc": float(roc_auc_score(y_true, scores)),
        "average_precision": float(average_precision_score(y_true, scores)),
        "confusion_matrix": {"tn": int(tn), "fp": int(fp), "fn": int(fn), "tp": int(tp)},
    }


def per_category_recall(categories: pd.Series, y_true, scores, threshold: float) -> dict:
    """Повнота за типами атак: показує, які атаки модель пропускає."""
    y_true = np.asarray(y_true)
    detected = np.asarray(scores) >= threshold
    categories = categories.reset_index(drop=True)
    result: dict = {}
    for category in sorted(categories[y_true == 1].unique()):
        mask = (categories == category).to_numpy() & (y_true == 1)
        if mask.any():
            result[category] = {"n": int(mask.sum()), "recall": float(detected[mask].mean())}
    return result


def oob_scores(models: dict, y_train: pd.Series) -> tuple[np.ndarray, np.ndarray]:
    """Out-of-bag оцінки Random Forest на навчальних даних (кожен потік оцінюють лише дерева,
    які його не бачили). Використовуються для підбору порогів без доступу до тестових даних."""
    proba = models["forest"].named_steps["model"].oob_decision_function_[:, 1]
    keep = ~np.isnan(proba)
    return y_train.to_numpy()[keep], proba[keep]


def recommend_thresholds(y_true, scores, min_precision: float = 0.95, min_recall: float = 0.95) -> dict:
    """Рекомендовані пороги Decision Engine:
    high — найнижчий поріг, із якого точність ≥ min_precision (критичні сповіщення переважно справжні);
    low  — найвищий поріг, при якому повнота ≥ min_recall (нижче нього майже нічого не пропускаємо).
    Між low і high потоки йдуть у чергу аналітика."""
    precision, recall, thresholds = precision_recall_curve(y_true, scores)
    precision, recall = precision[:-1], recall[:-1]
    high_candidates = thresholds[precision >= min_precision]
    low_candidates = thresholds[recall >= min_recall]
    if len(high_candidates) and len(low_candidates):
        low, high = round(float(low_candidates.max()), 3), round(float(high_candidates.min()), 3)
        if low >= high:  # дуже добре розділені класи: звужуємо «сіру зону»
            low = round(high / 2, 3)
        if 0 <= low < high <= 1:
            return {"low": low, "high": high, "source": "random_forest_oob",
                    "min_precision": min_precision, "min_recall": min_recall}
    return {"low": DEFAULT_LOW, "high": DEFAULT_HIGH, "source": "fallback",
            "min_precision": min_precision, "min_recall": min_recall}


def feature_importance(models: dict, top: int = 15) -> list[dict]:
    """Найважливіші ознаки Random Forest (для пояснення рішень аналітику)."""
    forest = models["forest"]
    names = forest.named_steps["prep"].get_feature_names_out()
    importances = forest.named_steps["model"].feature_importances_
    order = np.argsort(importances)[::-1][:top]
    return [{"feature": str(names[i]), "importance": float(importances[i])} for i in order]


def baseline_rule(models: dict) -> str:
    """Людиночитне формулювання правила baseline."""
    pipeline = models["baseline"]
    tree = pipeline.named_steps["model"].tree_
    if tree.node_count < 3:
        return "правило не побудовано (усі потоки в одній групі)"
    names = pipeline.named_steps["prep"].get_feature_names_out()
    feature, threshold = names[tree.feature[0]], float(tree.threshold[0])
    left_is_attack = tree.value[1][0][1] > tree.value[1][0][0]
    sign = "<=" if left_is_attack else ">"
    return f"атака, якщо {feature} {sign} {threshold:.6g}"


# ---------------------------------------------------------------- збереження моделей


def save_artifacts(models: dict, thresholds: dict, directory: str | Path) -> dict[str, Path]:
    """Зберігає моделі як словники зі стандартних об'єктів (без власних класів),
    щоб їх можна було завантажити в backend без залежності від скрипта навчання."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    meta = {"sklearn_version": sklearn.__version__, "feature_columns": models["feature_columns"]}
    artifacts = {
        "random_forest": {
            "kind": "traffic_random_forest",
            "pipeline": models["forest"],
            "alert_threshold": FOREST_THRESHOLD,
            "recommended_thresholds": thresholds,
            **meta,
        },
        "isolation_forest": {
            "kind": "traffic_isolation_forest",
            "pipeline": models["iforest"],
            "calibration_scores": models["calibration_scores"],
            "alert_threshold": IFOREST_ALERT_THRESHOLD,
            **meta,
        },
    }
    paths = {
        "random_forest": directory / "traffic_random_forest.joblib",
        "isolation_forest": directory / "traffic_isolation_forest.joblib",
    }
    for name, artifact in artifacts.items():
        joblib.dump(artifact, paths[name], compress=3)
    return paths


def load_artifact(path: str | Path) -> dict:
    return joblib.load(path)


def score_with_artifact(artifact: dict, X: pd.DataFrame) -> np.ndarray:
    """Оцінка [0, 1] для потоків X за збереженою моделлю (використає сервіс інференсу)."""
    columns = artifact["feature_columns"]
    kind = artifact["kind"]
    if kind == "traffic_random_forest":
        return artifact["pipeline"].predict_proba(X[columns])[:, 1]
    if kind == "traffic_isolation_forest":
        return to_unit_scores(raw_anomaly(artifact["pipeline"], X[columns]), artifact["calibration_scores"])
    raise ValueError(f"Невідомий тип моделі: {kind}")
