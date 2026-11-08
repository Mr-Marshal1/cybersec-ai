"""Синтетичні URL для тестів ML-модуля фішингу (без завантаження реального датасету).

Легітимні URL короткі, з простими словами; фішингові довші, з ключовими словами, IP, брендами, «@», цифрами.
Частина прикладів навмисно «зашумлена», щоб класи не були розділені ідеально.
"""
import numpy as np
import pandas as pd

WORDS = [
    "garden", "music", "travel", "science", "library", "history", "recipes", "sports", "weather", "photo",
    "books", "movies", "health", "school", "market", "forum", "news", "design", "coding", "nature",
]
BRANDS = ["paypal", "apple", "google", "microsoft", "amazon", "privatbank", "novaposhta"]
LETTERS = list("abcdefghijklmnopqrstuvwxyz")


def _token(rng, size) -> str:
    return "".join(rng.choice(LETTERS, size))


def _legit(rng) -> str:
    word, other, third = rng.choice(WORDS, 3)
    unique = _token(rng, 4)
    pattern = rng.integers(0, 4)
    if pattern == 0:
        return f"https://www.{word}{unique}.com/"
    if pattern == 1:
        return f"https://{word}{other}{unique}.org/{third}/{other}"
    if pattern == 2:
        return f"https://{word}{unique}.edu/{other}.html"
    return f"https://en.{word}{unique}.org/wiki/{other}"


def _phishing(rng) -> str:
    brand = rng.choice(BRANDS)
    word = rng.choice(WORDS)
    unique = _token(rng, 8)
    number = int(rng.integers(1000, 99999))
    pattern = rng.integers(0, 4)
    if pattern == 0:
        return f"http://{brand}-{word}.secure-login.{unique}.xyz/verify/account?id={number}&token={unique}"
    if pattern == 1:
        ip = ".".join(str(int(x)) for x in rng.integers(1, 255, 4))
        return f"http://{ip}/{brand}/login.php?session={number}"
    if pattern == 2:
        return f"http://{brand}.com@{unique}{number}.top/{word}/confirm"
    return f"http://{unique}{number}.{rng.choice(['xyz', 'top', 'tk'])}/index.php?user={number}&update=1"


def make_synthetic_urls(n_legit: int, n_phish: int, seed: int, noise: float = 0.05) -> pd.DataFrame:
    """Таблиця url, label (1 — фішинг), domain. Частка noise прикладів кожного класу виглядає як протилежний клас."""
    rng = np.random.default_rng(seed)
    rows = []
    for _ in range(n_legit):
        rows.append((_phishing(rng) if rng.random() < noise else _legit(rng), 0))
    for _ in range(n_phish):
        rows.append((_legit(rng) if rng.random() < noise else _phishing(rng), 1))
    df = pd.DataFrame(rows, columns=["url", "label"]).drop_duplicates("url")
    df = df.sample(frac=1.0, random_state=seed).reset_index(drop=True)
    from app.ml.phishing import add_domain_column

    return add_domain_column(df)
