"""Спільні допоміжні засоби тестів фішингу: підроблена модель із сталою оцінкою та типові приклади URL."""
import numpy as np

from app.ml import phishing

LEGIT = "https://www.gardenxyzq.com/"
SHORTENER = "http://bit.ly/abc"
BAD = "http://paypal.com@qwertyuiop4711.top/confirm/account?id=4711"
EMAIL = (
    "Шановний клієнт! Терміново підтвердіть пароль, інакше акаунт буде заблоковано: "
    "https://secure-bank-verify.xyz/login"
)


class ConstantForest:
    """Підміна лісу: завжди та сама ймовірність фішингу, тож вердикт залежить лише від правил."""

    def __init__(self, probability: float):
        self.probability = probability

    def predict_proba(self, X):
        p = np.full(len(X), self.probability)
        return np.column_stack([1 - p, p])


def fake_artifact(probability: float = 0.1) -> dict:
    return {
        "kind": "phishing_random_forest", "variant": "host", "model": ConstantForest(probability),
        "feature_columns": list(phishing.HOST_FEATURES), "features_version": phishing.FEATURES_VERSION,
    }
