"""AI-модуль виявлення фішингових URL.

Оцінка ґрунтується лише на рядку URL (лексичні ознаки): сторінку за посиланням ми не завантажуємо,
тому перевірка безпечна, швидка й не потребує мережі. Це відповідає сценарію «аналітик отримав підозрюване посилання».

Три моделі, які порівнюються між собою (див. лекцію «Інтелектуальна автоматизація», розділ про baseline):

* baseline — одне порогове правило за однією ознакою (дерево рішень глибини 1), «що було б без AI»;
* logistic regression — проста лінійна модель, її коефіцієнти легко пояснити;
* random forest — ансамбль дерев, основна модель системи.

Усі моделі повертають оцінку в проміжку [0, 1] (ймовірність фішингу), яку далі використовує Decision Engine.
Мітка в цьому модулі завжди: 1 — фішинг, 0 — легітимний URL.
"""
from __future__ import annotations

import math
import re
from collections import Counter
from collections.abc import Iterable
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import sklearn
from sklearn.ensemble import RandomForestClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupShuffleSplit, train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.tree import DecisionTreeClassifier

URL_COLUMN = "url"
LABEL_COLUMN = "label"  # 1 — фішинг, 0 — легітимний
DOMAIN_COLUMN = "domain"  # зареєстрований домен, за ним роблять розділення «без перетину доменів»
RANDOM_STATE = 42
FOREST_THRESHOLD = 0.5
BASELINE_THRESHOLD = 0.5
LOGREG_THRESHOLD = 0.5
FEATURES_VERSION = "url-lexical-v1"  # змінюється разом із набором ознак; модель іншої версії не завантажується

# Підказки для ознак. Це евристики, а не істина: фінальне рішення приймає навчена модель.
SUSPICIOUS_KEYWORDS = (
    "login", "signin", "sign-in", "verify", "verification", "account", "update", "secure", "security",
    "bank", "confirm", "password", "passwd", "wallet", "webscr", "billing", "invoice", "payment",
    "support", "unlock", "suspend", "recover", "credential",
)
BRANDS = (
    "paypal", "apple", "google", "microsoft", "amazon", "facebook", "instagram", "netflix", "whatsapp",
    "telegram", "dhl", "fedex", "ebay", "linkedin", "dropbox", "privatbank", "monobank", "novaposhta",
    "olx", "ukrposhta", "diia",
)
URL_SHORTENERS = frozenset(
    {"bit.ly", "tinyurl.com", "t.co", "goo.gl", "ow.ly", "is.gd", "buff.ly", "cutt.ly", "rebrand.ly",
     "shorturl.at", "t.ly", "tiny.cc"}
)
COMMON_TLDS = frozenset({"com", "org", "net", "edu", "gov", "mil", "int"})

_SCHEME_RE = re.compile(r"^[a-z][a-z0-9+.\-]*://", re.IGNORECASE)
_IPV4_RE = re.compile(r"^\d{1,3}(\.\d{1,3}){3}$")
_HEX_IP_RE = re.compile(r"^0x[0-9a-f]+$", re.IGNORECASE)
_DECIMAL_IP_RE = re.compile(r"^\d{8,10}$")
_PERCENT_RE = re.compile(r"%[0-9a-fA-F]{2}")
_TOKEN_RE = re.compile(r"[a-z0-9]+")
_DIGIT_RUN_RE = re.compile(r"\d+")


# ---------------------------------------------------------------- розбір URL


def normalize_url(url) -> str:
    """Прибирає схему (http/https), початкове «www.» і кінцеві «/».

    Це навмисно: у відкритих датасетах легітимні сайти майже завжди мають https і www та записані без кінцевого «/»,
    а фішингові часто ні. Модель, що вивчила ці закономірності, не працювала б на реальних посиланнях,
    тому такі ознаки вона не бачить.
    """
    text = str(url).strip()
    text = _SCHEME_RE.sub("", text, count=1)
    if text.startswith("//"):
        text = text[2:]
    if text.lower().startswith("www."):
        text = text[4:]
    return text.rstrip("/")  # «site.com/» і «site.com» — те саме посилання; у датасеті легітимні URL без кінцевого «/»


def split_url(normalized: str) -> dict:
    """Розбирає URL без схеми на частини. Не кидає винятків на «зламаних» рядках."""
    cut = len(normalized)
    for separator in "/?#":
        position = normalized.find(separator)
        if position != -1:
            cut = min(cut, position)
    authority, remainder = normalized[:cut], normalized[cut:]
    remainder, _, fragment = remainder.partition("#")
    path, _, query = remainder.partition("?")
    userinfo, at_sign, host_port = authority.rpartition("@")
    if host_port.startswith("["):  # IPv6 у квадратних дужках
        host, _, rest = host_port[1:].partition("]")
        port = rest.lstrip(":")
    else:
        host, _, port = host_port.partition(":")
    return {
        "host": host.lower().rstrip("."),
        "port": port,
        "userinfo": userinfo,
        "has_userinfo": bool(at_sign),
        "path": path,
        "query": query,
        "fragment": fragment,
    }


def registered_domain(url) -> str:
    """Наближення «зареєстрованого домену»: останні дві мітки хоста (без урахування суфіксів на кшталт co.uk)."""
    host = split_url(normalize_url(url))["host"]
    labels = [label for label in host.split(".") if label]
    return ".".join(labels[-2:]) if len(labels) >= 2 else host


def shannon_entropy(text: str) -> float:
    if not text:
        return 0.0
    total = len(text)
    return -sum(count / total * math.log2(count / total) for count in Counter(text).values())


# ---------------------------------------------------------------- ознаки


def extract_features(url) -> dict[str, float]:
    """Лексичні ознаки одного URL. Усі значення невід'ємні; порядок ключів фіксований (FEATURE_NAMES)."""
    full = normalize_url(url)
    lower = full.lower()
    parts = split_url(full)
    host, path, query, port = parts["host"], parts["path"], parts["query"], parts["port"]
    length = len(full)
    digits = sum(ch.isdigit() for ch in full)
    letters = sum(ch.isalpha() for ch in full)

    labels = [label for label in host.split(".") if label]
    is_ip = bool(_IPV4_RE.match(host) or _HEX_IP_RE.match(host) or _DECIMAL_IP_RE.match(host) or ":" in host)
    registered = ".".join(labels[-2:]) if len(labels) >= 2 else host
    tld = labels[-1] if len(labels) >= 2 and not is_ip else ""  # в IP-адреси немає домену верхнього рівня
    host_digits = sum(ch.isdigit() for ch in host)

    # userinfo теж перевіряємо: у «paypal.com@evil.com» справжній хост evil.com, а бренд лише маскування
    brand_zone = (parts["userinfo"] + host + path).lower()
    brands_present = [brand for brand in BRANDS if brand in brand_zone]
    tokens = _TOKEN_RE.findall(lower)
    digit_runs = _DIGIT_RUN_RE.findall(full)

    return {
        # довжини
        "url_length": float(length),
        "host_length": float(len(host)),
        "path_length": float(len(path)),
        "query_length": float(len(query)),
        # символи в усьому URL
        "dot_count": float(full.count(".")),
        "hyphen_count": float(full.count("-")),
        "underscore_count": float(full.count("_")),
        "slash_count": float(full.count("/")),
        "at_count": float(full.count("@")),
        "question_count": float(full.count("?")),
        "equals_count": float(full.count("=")),
        "ampersand_count": float(full.count("&")),
        "tilde_count": float(full.count("~")),
        "percent_encoded_count": float(len(_PERCENT_RE.findall(full))),
        "digit_ratio": digits / length if length else 0.0,
        "letter_ratio": letters / length if length else 0.0,
        "special_char_ratio": (length - digits - letters) / length if length else 0.0,
        # хост
        "host_dot_count": float(host.count(".")),
        "host_hyphen_count": float(host.count("-")),
        "host_digit_count": float(host_digits),
        "host_digit_ratio": host_digits / len(host) if host else 0.0,
        "label_count": float(len(labels)),
        "subdomain_count": 0.0 if is_ip else float(max(len(labels) - 2, 0)),
        "longest_label_length": float(max((len(label) for label in labels), default=0)),
        "tld_length": float(len(tld)),
        "tld_common": float(tld in COMMON_TLDS),
        "host_is_ip": float(is_ip),
        "has_userinfo": float(parts["has_userinfo"]),
        "has_port": float(bool(port) and port not in ("80", "443")),
        "has_punycode": float("xn--" in host),
        "is_shortener": float(host in URL_SHORTENERS),
        # шлях і параметри
        "path_depth": float(path.count("/")),
        "has_double_slash_in_path": float("//" in path),
        "param_count": float(query.count("&") + 1 if query else 0),
        # випадковість і «слова»
        "url_entropy": shannon_entropy(lower),
        "host_entropy": shannon_entropy(host),
        "max_digit_run": float(max((len(run) for run in digit_runs), default=0)),
        "longest_token_length": float(max((len(token) for token in tokens), default=0)),
        "keyword_count": float(sum(lower.count(keyword) for keyword in SUSPICIOUS_KEYWORDS)),
        # назва відомого бренду є в хості чи шляху, але зареєстрований домен належить комусь іншому
        "brand_mismatch": float(any(brand not in registered for brand in brands_present)),
    }


FEATURE_NAMES: tuple[str, ...] = tuple(extract_features("example.com"))

# Ознаки, що залежать лише від хоста. У PhiUSIIL легітимні URL майже завжди «голі» (без шляху), тому ознаки шляху
# дають моделі шорткат «є шлях = фішинг», який не працює на реальних посиланнях. Модель лише за хостом цього шортката не має.
HOST_FEATURES: tuple[str, ...] = (
    "host_length", "host_dot_count", "host_hyphen_count", "host_digit_count", "host_digit_ratio", "label_count",
    "subdomain_count", "longest_label_length", "tld_length", "tld_common", "host_is_ip", "has_userinfo", "has_port",
    "has_punycode", "is_shortener", "host_entropy",
)
assert set(HOST_FEATURES) <= set(FEATURE_NAMES)


def features_frame(urls: Iterable) -> pd.DataFrame:
    """Таблиця ознак (по рядку на URL) із фіксованим порядком колонок."""
    rows = [extract_features(url) for url in urls]
    return pd.DataFrame(rows, columns=list(FEATURE_NAMES), dtype=float)


# ---------------------------------------------------------------- дані


def load_url_dataset(
    path: str | Path,
    url_column: str | None = None,
    label_column: str | None = None,
    phishing_value: int = 0,
) -> tuple[pd.DataFrame, dict]:
    """Читає CSV із колонками URL і міткою, повертає таблицю (url, label) та статистику очищення.

    phishing_value — яке значення мітки в ФАЙЛІ означає фішинг. У PhiUSIIL: 0 = фішинг, 1 = легітимний.
    У поверненій таблиці мітка завжди: 1 — фішинг, 0 — легітимний.
    Назви колонок шукаються без урахування регістру та пробілів (за замовчуванням «url» і «label»).
    """
    header = pd.read_csv(path, nrows=0, encoding_errors="replace")
    by_lower = {str(column).strip().lower(): column for column in header.columns}
    url_name = by_lower.get((url_column or URL_COLUMN).lower())
    label_name = by_lower.get((label_column or LABEL_COLUMN).lower())
    if url_name is None or label_name is None:
        raise ValueError(
            f"У файлі {path} потрібні колонки '{url_column or URL_COLUMN}' і '{label_column or LABEL_COLUMN}'; "
            f"знайдено: {list(header.columns)}"
        )

    raw = pd.read_csv(path, usecols=[url_name, label_name], encoding_errors="replace")
    raw = raw[[url_name, label_name]].rename(columns={url_name: URL_COLUMN, label_name: LABEL_COLUMN})
    stats = {"rows_raw": int(len(raw))}

    raw = raw.dropna(subset=[URL_COLUMN, LABEL_COLUMN])
    raw[URL_COLUMN] = raw[URL_COLUMN].astype(str).str.strip()
    raw = raw[raw[URL_COLUMN] != ""]
    try:
        raw[LABEL_COLUMN] = raw[LABEL_COLUMN].astype(int)
    except ValueError as exc:
        raise ValueError("Колонка міток має містити числа (0 і 1)") from exc
    values = set(raw[LABEL_COLUMN].unique())
    if len(values) != 2:
        raise ValueError(f"У колонці міток очікуються рівно два значення, знайдено: {sorted(values)}")
    if phishing_value not in values:
        raise ValueError(f"Значення {phishing_value} (фішинг) відсутнє в колонці міток: {sorted(values)}")
    raw[LABEL_COLUMN] = (raw[LABEL_COLUMN] == phishing_value).astype(int)

    # Один URL із різними мітками ненадійний, прибираємо всі його копії; точні дублікати зберігаємо один раз
    labels_per_url = raw.groupby(URL_COLUMN)[LABEL_COLUMN].nunique()
    conflicting = labels_per_url[labels_per_url > 1].index
    stats["conflicting_removed"] = int(raw[URL_COLUMN].isin(conflicting).sum())
    raw = raw[~raw[URL_COLUMN].isin(conflicting)]
    before = len(raw)
    raw = raw.drop_duplicates(subset=[URL_COLUMN]).reset_index(drop=True)
    stats["duplicates_removed"] = int(before - len(raw))

    stats.update(rows=int(len(raw)), phishing=int(raw[LABEL_COLUMN].sum()), legitimate=int((raw[LABEL_COLUMN] == 0).sum()))
    if min(stats["phishing"], stats["legitimate"]) == 0:
        raise ValueError("Після очищення в даних залишився лише один клас")
    return raw, stats


def add_domain_column(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df[DOMAIN_COLUMN] = df[URL_COLUMN].map(registered_domain)
    return df


def split_indices(df: pd.DataFrame, protocol: str, test_size: float = 0.2, seed: int = RANDOM_STATE):
    """Індекси навчальної й тестової частин.

    random — випадкове стратифіковане розділення; той самий домен може бути і в навчанні, і в тесті
             (оцінка завищена, бо модель «впізнає» домени);
    domain — жоден зареєстрований домен не потрапляє в обидві частини; це чесніша оцінка для нових сайтів.
    """
    if protocol == "random":
        return train_test_split(
            np.arange(len(df)), test_size=test_size, stratify=df[LABEL_COLUMN], random_state=seed
        )
    if protocol == "domain":
        splitter = GroupShuffleSplit(n_splits=1, test_size=test_size, random_state=seed)
        train_idx, test_idx = next(splitter.split(df, df[LABEL_COLUMN], groups=df[DOMAIN_COLUMN]))
        return train_idx, test_idx
    raise ValueError(f"Невідомий протокол розділення: {protocol}")


def without_path_mask(X: pd.DataFrame) -> np.ndarray:
    """Маска URL без шляху й параметрів (лише хост). Тільки на них можна чесно порівняти класи в PhiUSIIL."""
    return ((X["path_length"] + X["query_length"]) == 0).to_numpy()


def path_presence(X: pd.DataFrame, y) -> dict:
    """Частка URL зі шляхом або параметрами в кожному класі: показує зміщення датасету."""
    y = np.asarray(y)
    has_path = ~without_path_mask(X)
    return {
        "legitimate": float(has_path[y == 0].mean()) if (y == 0).any() else None,
        "phishing": float(has_path[y == 1].mean()) if (y == 1).any() else None,
    }


def describe_dataset(df: pd.DataFrame) -> dict:
    return {
        "rows": int(len(df)),
        "legitimate": int((df[LABEL_COLUMN] == 0).sum()),
        "phishing": int((df[LABEL_COLUMN] == 1).sum()),
        "domains": int(df[DOMAIN_COLUMN].nunique()) if DOMAIN_COLUMN in df.columns else None,
    }


# ---------------------------------------------------------------- моделі


def make_forest(n_estimators: int, seed: int) -> RandomForestClassifier:
    return RandomForestClassifier(
        n_estimators=n_estimators,
        min_samples_leaf=5,
        max_samples=0.2,  # менші дерева: компактніший файл моделі, швидше навчання
        class_weight="balanced_subsample",
        oob_score=True,  # out-of-bag оцінки потрібні для підбору порогів без «підглядання» у тест
        n_jobs=-1,
        random_state=seed,
    )


def make_logreg() -> Pipeline:
    """Усі ознаки невід'ємні, тому log1p вирівнює «довгі хвости» (довжини, лічильники) перед масштабуванням."""
    return Pipeline(
        [
            ("log", FunctionTransformer(np.log1p, validate=False)),
            ("scale", StandardScaler()),
            ("model", LogisticRegression(max_iter=2000, class_weight="balanced")),
        ]
    )


def make_baseline(seed: int) -> DecisionTreeClassifier:
    """Одне порогове правило за однією ознакою: найпростіша альтернатива AI."""
    return DecisionTreeClassifier(max_depth=1, class_weight="balanced", random_state=seed)


def train_models(X_train: pd.DataFrame, y_train, n_estimators: int = 100, seed: int = RANDOM_STATE) -> dict:
    columns = list(FEATURE_NAMES)
    host_columns = list(HOST_FEATURES)
    X = X_train[columns]
    return {
        "forest": make_forest(n_estimators, seed).fit(X, y_train),
        "host_forest": make_forest(n_estimators, seed).fit(X[host_columns], y_train),
        "logreg": make_logreg().fit(X, y_train),
        "baseline": make_baseline(seed).fit(X, y_train),
        "feature_columns": columns,
        "host_columns": host_columns,
    }


def score_model(models: dict, key: str, X: pd.DataFrame) -> np.ndarray:
    """Оцінка [0, 1] — ймовірність фішингу за моделлю key: forest, forest_host, logreg або baseline."""
    if key == "forest_host":
        return models["host_forest"].predict_proba(X[models["host_columns"]])[:, 1]
    return models[key].predict_proba(X[models["feature_columns"]])[:, 1]


def _variant_parts(models: dict, variant: str) -> tuple:
    if variant == "host":
        return models["host_forest"], models["host_columns"]
    if variant == "full":
        return models["forest"], models["feature_columns"]
    raise ValueError(f"Невідомий варіант моделі: {variant} (очікується full або host)")


def oob_scores(models: dict, y_train, variant: str = "full") -> tuple[np.ndarray, np.ndarray]:
    """Out-of-bag оцінки Random Forest на навчальних даних (кожен URL оцінюють лише дерева, які його не бачили)."""
    forest, _ = _variant_parts(models, variant)
    proba = forest.oob_decision_function_[:, 1]
    keep = ~np.isnan(proba)
    return np.asarray(y_train)[keep], proba[keep]


def feature_importance(models: dict, top: int = 15, variant: str = "full") -> list[dict]:
    forest, columns = _variant_parts(models, variant)
    importances = forest.feature_importances_
    order = np.argsort(importances)[::-1][:top]
    return [{"feature": columns[i], "importance": float(importances[i])} for i in order]


def baseline_rule(models: dict) -> str:
    """Людиночитне формулювання правила baseline."""
    tree = models["baseline"].tree_
    if tree.node_count < 3:
        return "правило не побудовано (усі URL в одній групі)"
    feature, threshold = models["feature_columns"][tree.feature[0]], float(tree.threshold[0])
    left_is_phishing = tree.value[1][0][1] > tree.value[1][0][0]
    sign = "<=" if left_is_phishing else ">"
    return f"фішинг, якщо {feature} {sign} {threshold:.6g}"


# ---------------------------------------------------------------- збереження моделі


def save_artifact(models: dict, thresholds: dict, directory: str | Path, variant: str = "full") -> Path:
    """Зберігає модель (full — усі ознаки, host — лише ознаки хоста) як словник зі стандартних об'єктів."""
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    forest, columns = _variant_parts(models, variant)
    artifact = {
        "kind": "phishing_random_forest",
        "variant": variant,
        "model": forest,
        "feature_columns": list(columns),
        "features_version": FEATURES_VERSION,
        "alert_threshold": FOREST_THRESHOLD,
        "recommended_thresholds": thresholds,
        "sklearn_version": sklearn.__version__,
    }
    path = directory / "phishing_random_forest.joblib"
    joblib.dump(artifact, path, compress=3)
    return path


def load_artifact(path: str | Path) -> dict:
    """Завантажує модель. Увага: joblib/pickle слід відкривати лише з довірених джерел."""
    artifact = joblib.load(path)
    if artifact.get("kind") != "phishing_random_forest":
        raise ValueError(f"Очікувалась модель phishing_random_forest, отримано: {artifact.get('kind')}")
    if artifact.get("features_version") != FEATURES_VERSION or not set(artifact.get("feature_columns", [])) <= set(FEATURE_NAMES):
        raise ValueError(
            "Набір ознак моделі не збігається з поточним кодом "
            f"({artifact.get('features_version')} ≠ {FEATURES_VERSION}). Повторіть навчання."
        )
    return artifact


def score_urls(artifact: dict, urls: Iterable) -> np.ndarray:
    """Ймовірність фішингу для кожного URL за збереженою моделлю (її використовуватиме сервіс інференсу)."""
    return artifact["model"].predict_proba(features_frame(urls)[artifact["feature_columns"]])[:, 1]
