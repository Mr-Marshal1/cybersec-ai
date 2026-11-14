"""Тести правил фішингу: правила для URL, ознаки в тексті листа, витягування посилань, комбінування оцінок."""
import time

import numpy as np
import pytest

from app.ml import phishing, phishing_rules as rules

CLEAN = "https://www.gardenxyzq.com/"


def names(url: str) -> set[str]:
    return {hit.name for hit in rules.url_rule_hits(phishing.extract_features(url))}


# ------------------------------------------------------------ правила для URL


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("http://paypal.com@evil-host.top/login", "userinfo_trick"),
        ("http://192.168.0.1/login", "ip_host"),
        ("http://paypal.secure-evil.top/signin", "brand_mismatch"),
        ("http://login.secure.verify.example.com/account", "keywords_and_subdomains"),
        ("http://xn--pypal-4ve.com/", "punycode"),
        ("http://bit.ly/abc123", "shortener"),
        ("http://example.com:8080/page", "nonstandard_port"),
    ],
)
def test_each_url_rule_fires_on_its_trick(url, expected):
    assert expected in names(url)


def test_clean_urls_trigger_no_rules():
    for url in (CLEAN, "https://uk.wikipedia.org/wiki/Python", "github.com/user/repo", "https://example.com:443/"):
        assert names(url) == set(), url


def test_real_brand_domain_does_not_trigger_brand_mismatch():
    assert "brand_mismatch" not in names("https://www.paypal.com/signin")
    assert "brand_mismatch" not in names("https://accounts.google.com/login")


def test_standard_ports_do_not_count_as_nonstandard():
    assert "nonstandard_port" not in names("http://example.com:80/")
    assert "nonstandard_port" not in names("https://example.com:443/")


def test_hits_carry_name_weight_and_description():
    hits = rules.url_rule_hits(phishing.extract_features("http://paypal.com@evil-host.top/login"))
    assert hits and all(hit.name and 0 < hit.weight < 1 and hit.description for hit in hits)


def test_rule_score_combines_hits_by_noisy_or():
    features = phishing.extract_features("http://paypal.com@qwertyuiop4711.top/confirm/account?id=4711")
    hits = rules.url_rule_hits(features)
    assert {hit.name for hit in hits} == {"userinfo_trick", "brand_mismatch"}
    assert rules.url_rule_score(features) == pytest.approx(1 - (1 - 0.60) * (1 - 0.45))
    assert rules.url_rule_score(phishing.extract_features(CLEAN)) == 0.0


def test_frame_scores_match_single_url_scores():
    urls = [CLEAN, "http://192.168.0.1/login", "http://bit.ly/x", "http://paypal.com@a.top/"]
    frame_scores = rules.rule_scores_frame(phishing.features_frame(urls))
    single = [rules.url_rule_score(phishing.extract_features(url)) for url in urls]
    assert frame_scores == pytest.approx(single)


def test_rules_never_crash_on_weird_input():
    for url in ["", "   ", "http://", "@", "a@b@c.com", "http://[::1", "x" * 5000, "javascript:alert(1)"]:
        score = rules.url_rule_score(phishing.extract_features(url))
        assert 0.0 <= score < 1.0


# ------------------------------------------------------------ комбінування


def test_noisy_or_basic_properties():
    assert rules.noisy_or() == 0.0
    assert rules.noisy_or(0.3) == pytest.approx(0.3)
    assert rules.noisy_or(0.5, 0.5) == pytest.approx(0.75)
    assert rules.noisy_or(0.0, 0.4) == pytest.approx(0.4)


def test_noisy_or_never_lowers_the_score_and_stays_in_range():
    for base in (0.0, 0.1, 0.5, 0.99, 1.0):
        for extra in (0.0, 0.2, 0.6, 1.0):
            combined = rules.noisy_or(base, extra)
            assert max(base, extra) - 1e-12 <= combined <= 1.0


def test_noisy_or_clips_out_of_range_values():
    assert rules.noisy_or(-0.5, 1.7) == pytest.approx(1.0)
    assert rules.noisy_or(-1.0) == 0.0


def test_noisy_or_works_with_arrays():
    result = rules.noisy_or(np.array([0.0, 0.5, 1.0]), np.array([0.2, 0.5, 0.0]))
    assert result == pytest.approx([0.2, 0.75, 1.0])


# ------------------------------------------------------------ посилання в тексті


def test_extract_urls_finds_http_https_and_www_in_order():
    text = "Дивіться http://a.com/x, потім https://b.org/y?z=1 і www.c.net/p."
    assert rules.extract_urls(text) == ["http://a.com/x", "https://b.org/y?z=1", "www.c.net/p"]


def test_extract_urls_strips_trailing_punctuation_and_brackets():
    text = "(https://a.com/x) «https://b.com/y», https://c.com/z!"
    assert rules.extract_urls(text) == ["https://a.com/x", "https://b.com/y", "https://c.com/z"]


def test_extract_urls_handles_html_links():
    html = '<a href="https://evil.top/login">https://bank.com</a>'
    assert rules.extract_urls(html) == ["https://evil.top/login", "https://bank.com"]


def test_extract_urls_removes_duplicates_ignoring_case_and_trailing_slash():
    assert rules.extract_urls("http://A.com/ http://a.com http://a.com/") == ["http://A.com/"]


def test_extract_urls_ignores_addresses_without_scheme_and_empty_www():
    assert rules.extract_urls("bank-secure.xyz/login, пише на пошту a@b.com, або www. тощо") == []


def test_extract_urls_respects_limit_and_length():
    text = " ".join(f"https://site{i}.com" for i in range(50))
    assert len(rules.extract_urls(text)) == rules.MAX_URLS_PER_EMAIL
    assert len(rules.extract_urls(text, limit=3)) == 3
    assert len(rules.extract_urls("https://a.com/" + "x" * 5000)[0]) == rules.MAX_URL_LENGTH


def test_extract_urls_handles_empty_and_none():
    assert rules.extract_urls("") == [] and rules.extract_urls(None) == []


# ------------------------------------------------------------ текст листа


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Будь ласка, підтвердіть ваш пароль на сайті", "credentials_request"),
        ("Please verify your password to continue", "credentials_request"),
        ("Введіть дані картки та CVV", "credentials_request"),
        ("Ваш акаунт буде заблоковано", "account_threat"),
        ("We noticed unusual activity on your account", "account_threat"),
        ("Your account has been suspended", "account_threat"),
        ("Терміново відповідайте", "urgency"),
        ("Act now, final notice", "urgency"),
        ("Ви виграли приз!", "prize_or_refund"),
        ("Congratulations, claim your refund", "prize_or_refund"),
        ("Шановний клієнт, повідомляємо", "generic_greeting"),
        ("Dear customer,", "generic_greeting"),
    ],
)
def test_text_rules_detect_social_engineering_in_both_languages(text, expected):
    assert expected in {hit.name for hit in rules.text_rule_hits(text)}


def test_neutral_text_triggers_nothing():
    for text in ("Привіт! Зустрічаємось завтра о 10:00 в офісі.", "Hi Anna, the report is attached. Thanks.", "", None):
        assert rules.text_rule_hits(text) == [] and rules.text_rule_score(text) == 0.0


def test_text_score_combines_hits_by_noisy_or():
    text = "Шановний клієнт! Терміново підтвердіть пароль, інакше акаунт буде заблоковано."
    hits = {hit.name for hit in rules.text_rule_hits(text)}
    assert hits == {"generic_greeting", "urgency", "credentials_request", "account_threat"}
    assert rules.text_rule_score(text) == pytest.approx(1 - 0.9 * 0.85 * 0.75 * 0.8)


def test_text_rules_are_case_insensitive():
    assert rules.text_rule_hits("ТЕРМІНОВО ПІДТВЕРДІТЬ ПАРОЛЬ")


def test_text_rules_are_fast_on_long_input():
    # обмежені квантифікатори не мають призводити до повільного пошуку (максимальний розмір листа — 20 000 символів)
    started = time.perf_counter()
    assert rules.text_rule_hits(("підтвердіть " * 1500) + ("a" * 2000)) == []
    assert rules.text_rule_hits(("verify " * 2500) + "password") != []
    assert time.perf_counter() - started < 2.0


# ------------------------------------------------------------ опис


def test_rule_names_are_unique_and_described():
    described = rules.describe_rules()
    assert {item["scope"] for item in described} == {"url", "text"}
    assert len({item["name"] for item in described}) == len(described)
    assert all(0 < item["weight"] < 1 and item["description"] for item in described)
