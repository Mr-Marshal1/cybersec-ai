"""Правила перевірки фішингу: доповнюють модель, а не замінюють її.

Ідея з лекції «Інтелектуальна автоматизація» (правила проти AI): правила прозорі й пояснювані, модель точніша на
складних випадках. Тому система поєднує їх так:

    оцінка URL = noisy-OR(оцінка моделі, оцінка правил) = 1 - (1 - модель) * (1 - правила)

Правила лише ПІДВИЩУЮТЬ підозру: жодне правило не може знизити оцінку моделі, тож «безпечним» посилання
вважає лише модель. Кожне спрацювання правила повертається як пояснення («чому така оцінка»).

Увага: ваги правил задано експертно, а не навчено на даних. Вони перевіряються на тестовій вибірці
(див. train_phishing: блок «Правила поверх моделі»). Правила для тексту листа — евристики; відкритого датасету
листів у проєкті немає, тому їхню якість виміряно не було.

Модуль не залежить від БД і scikit-learn: лише numpy та стандартна бібліотека.
"""
from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from dataclasses import dataclass

import numpy as np

MAX_URLS_PER_EMAIL = 20  # скільки різних посилань із листа оцінюємо
MAX_URL_LENGTH = 2048


@dataclass(frozen=True)
class Hit:
    """Спрацювання правила: що саме знайдено й наскільки це підвищує підозру."""

    name: str
    weight: float
    description: str


@dataclass(frozen=True)
class UrlRule:
    name: str
    weight: float
    description: str
    applies: Callable[[Mapping[str, float]], bool]  # приймає ознаки URL (app.ml.phishing.extract_features)


@dataclass(frozen=True)
class TextRule:
    name: str
    weight: float
    description: str
    pattern: re.Pattern


# Від найсильнішого сигналу до найслабшого
URL_RULES: tuple[UrlRule, ...] = (
    UrlRule(
        "userinfo_trick", 0.60,
        "У посиланні є символ «@»: браузер ігнорує все до нього, справжній хост стоїть після",
        lambda f: f["has_userinfo"] > 0,
    ),
    UrlRule(
        "ip_host", 0.50,
        "Замість доменного імені використано IP-адресу",
        lambda f: f["host_is_ip"] > 0,
    ),
    UrlRule(
        "brand_mismatch", 0.45,
        "У посиланні названо відомий бренд, але домен належить іншій організації",
        lambda f: f["brand_mismatch"] > 0,
    ),
    UrlRule(
        "keywords_and_subdomains", 0.35,
        "Слова на кшталт login/verify/secure та багато піддоменів: так маскують підроблені сторінки входу",
        lambda f: f["keyword_count"] >= 2 and f["subdomain_count"] >= 2,
    ),
    UrlRule(
        "punycode", 0.30,
        "Домен у форматі punycode (xn--): можливі символи, схожі на латинські літери",
        lambda f: f["has_punycode"] > 0,
    ),
    UrlRule(
        "shortener", 0.20,
        "Скорочене посилання приховує справжню адресу",
        lambda f: f["is_shortener"] > 0,
    ),
    UrlRule(
        "nonstandard_port", 0.15,
        "У посиланні вказано нестандартний порт",
        lambda f: f["has_port"] > 0,
    ),
)

_FLAGS = re.IGNORECASE
# Обмеження {0,40} між словами захищають від повільного пошуку в довгих текстах
TEXT_RULES: tuple[TextRule, ...] = (
    TextRule(
        "credentials_request", 0.25,
        "Прохання ввести або підтвердити пароль, дані картки чи облікового запису",
        re.compile(
            r"(?:введіть|підтвердіть|оновіть|надішліть|вкажіть)[^.!?\n]{0,40}(?:парол|карт|cvv|пін|логін|облікові\s+дані)"
            r"|(?:verify|confirm|update|enter|provide)[^.!?\n]{0,40}(?:password|passcode|card|cvv|pin|credentials|login)",
            _FLAGS,
        ),
    ),
    TextRule(
        "account_threat", 0.20,
        "Погроза блокування облікового запису або картки",
        re.compile(
            r"(?:акаунт|обліков\w+\s+запис|рахунок|картк)[^.!?\n]{0,40}(?:заблоков|призупин|обмежен)"
            r"|(?:account|card)[^.!?\n]{0,40}(?:suspended|locked|limited|blocked|disabled)"
            r"|unusual\s+activity|підозрілу?\s+активність",
            _FLAGS,
        ),
    ),
    TextRule(
        "urgency", 0.15,
        "Тиск терміновістю",
        re.compile(
            r"терміново|негайно|протягом\s+(?:24|48)\s+годин|\burgent(?:ly)?\b|\bimmediately\b"
            r"|within\s+(?:24|48)\s+hours|act\s+now|final\s+notice|last\s+warning",
            _FLAGS,
        ),
    ),
    TextRule(
        "prize_or_refund", 0.15,
        "Обіцянка виграшу, подарунка або повернення коштів",
        re.compile(
            r"ви\s+виграли|ваш\s+виграш|you(?:'ve|\s+have)\s+won|congratulations|gift\s+card"
            r"|подарунков\w+\s+(?:карт|сертифікат)|\brefund\b|відшкодування|компенсаці",
            _FLAGS,
        ),
    ),
    TextRule(
        "generic_greeting", 0.10,
        "Знеособлене звернення замість імені",
        re.compile(r"шановн\w+\s+(?:клієнт|користувач)|dear\s+(?:customer|user|client|member)", _FLAGS),
    ),
)

assert len({rule.name for rule in URL_RULES + TEXT_RULES}) == len(URL_RULES) + len(TEXT_RULES)
assert all(0 < rule.weight < 1 for rule in URL_RULES + TEXT_RULES)


# ---------------------------------------------------------------- комбінування оцінок


def noisy_or(*values):
    """Ймовірність того, що спрацює хоча б одна з незалежних причин: 1 - Π(1 - pᵢ).
    Працює зі звичайними числами та з масивами numpy; результат не менший за найбільше зі значень."""
    remainder = 1.0
    for value in values:
        remainder = remainder * (1.0 - np.clip(value, 0.0, 1.0))
    return 1.0 - remainder


# ---------------------------------------------------------------- правила для URL


def url_rule_hits(features: Mapping[str, float]) -> list[Hit]:
    """Правила, що спрацювали для ознак одного URL (app.ml.phishing.extract_features)."""
    return [Hit(rule.name, rule.weight, rule.description) for rule in URL_RULES if rule.applies(features)]


def url_rule_score(features: Mapping[str, float]) -> float:
    return float(noisy_or(*(hit.weight for hit in url_rule_hits(features))))


def rule_scores_frame(X) -> np.ndarray:
    """Оцінки правил для таблиці ознак (використовується під час оцінювання якості).
    Та сама логіка, що й для одного URL, тому результати збігаються з роботою сервісу."""
    return np.array([url_rule_score(row) for row in X.to_dict(orient="records")], dtype=float)


# ---------------------------------------------------------------- текст листа

_URL_RE = re.compile(r"(?:https?://|www\.)[^\s<>\"'`]+", re.IGNORECASE)
_TRAILING = ".,;:!?)]}>»”’"


def extract_urls(text: str, limit: int = MAX_URLS_PER_EMAIL) -> list[str]:
    """Різні посилання з тексту листа в порядку появи (лише з http://, https:// або www.).
    Адреси без схеми й «www» (наприклад, «bank-secure.xyz/login») не розпізнаються: надто багато хибних збігів."""
    seen: set[str] = set()
    urls: list[str] = []
    for match in _URL_RE.finditer(text or ""):
        url = match.group(0).rstrip(_TRAILING)[:MAX_URL_LENGTH]
        key = url.lower().rstrip("/")
        if len(url) <= 4 or key in seen:  # «www.» без домену або дубль
            continue
        seen.add(key)
        urls.append(url)
        if len(urls) >= limit:
            break
    return urls


def text_rule_hits(text: str) -> list[Hit]:
    """Ознаки соціальної інженерії в тексті листа (укр. та англ.)."""
    return [Hit(rule.name, rule.weight, rule.description) for rule in TEXT_RULES if rule.pattern.search(text or "")]


def text_rule_score(text: str) -> float:
    return float(noisy_or(*(hit.weight for hit in text_rule_hits(text))))


def describe_rules() -> list[dict]:
    """Перелік правил із вагами (зберігається разом з метриками як частина опису методу)."""
    return [
        {"scope": scope, "name": rule.name, "weight": rule.weight, "description": rule.description}
        for scope, rules in (("url", URL_RULES), ("text", TEXT_RULES))
        for rule in rules
    ]
