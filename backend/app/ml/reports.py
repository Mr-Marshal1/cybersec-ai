"""Графіки для пояснювальної записки (Розділ 6): ROC, матриці помилок, порівняння метрик."""
import matplotlib

matplotlib.use("Agg")  # без графічного вікна, працює в контейнері

import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from sklearn.metrics import auc, roc_curve  # noqa: E402


def _save(fig, path) -> None:
    fig.tight_layout()
    fig.savefig(path, dpi=150)
    plt.close(fig)


def plot_roc(y_true, scores_by_model: dict, titles: dict, path) -> None:
    fig, ax = plt.subplots(figsize=(6.5, 5.5))
    for key, scores in scores_by_model.items():
        fpr, tpr, _ = roc_curve(y_true, scores)
        ax.plot(fpr, tpr, label=f"{titles[key]} (AUC = {auc(fpr, tpr):.3f})")
    ax.plot([0, 1], [0, 1], "--", color="gray", label="Випадкове вгадування")
    ax.set(xlabel="Частка хибних спрацювань (FPR)", ylabel="Повнота (TPR)", title="ROC-криві на тестовій вибірці")
    ax.legend(loc="lower right", fontsize=8)
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_confusion(results: dict, titles: dict, path, class_names: tuple[str, str] = ("Норма", "Атака")) -> None:
    fig, axes = plt.subplots(1, len(results), figsize=(4.2 * len(results), 4))
    axes = np.atleast_1d(axes)
    for ax, (key, result) in zip(axes, results.items()):
        cm = result["confusion_matrix"]
        matrix = np.array([[cm["tn"], cm["fp"]], [cm["fn"], cm["tp"]]])
        ax.imshow(matrix, cmap="Blues")
        for i in range(2):
            for j in range(2):
                color = "white" if matrix[i, j] > matrix.max() / 2 else "black"
                ax.text(j, i, f"{matrix[i, j]:,}".replace(",", " "), ha="center", va="center", color=color)
        ax.set_xticks([0, 1], list(class_names))
        ax.set_yticks([0, 1], list(class_names))
        ax.set(xlabel="Прогноз моделі", ylabel="Фактично", title=titles[key])
    _save(fig, path)


def plot_metrics(results: dict, titles: dict, path) -> None:
    metrics = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1")]
    fig, ax = plt.subplots(figsize=(8, 4.8))
    width = 0.8 / len(results)
    x = np.arange(len(metrics))
    for index, (key, result) in enumerate(results.items()):
        values = [result[m] for m, _ in metrics]
        bars = ax.bar(x + index * width, values, width, label=titles[key])
        ax.bar_label(bars, fmt="%.2f", fontsize=8)
    ax.set_xticks(x + width * (len(results) - 1) / 2, [label for _, label in metrics])
    ax.set(ylim=(0, 1.25), ylabel="Значення", title="Порівняння моделей на тестовій вибірці")
    ax.legend(fontsize=8, loc="upper center", ncol=len(results))
    ax.grid(axis="y", alpha=0.3)
    _save(fig, path)


def plot_tradeoff(grid: list[dict], chosen: dict, path) -> None:
    """Компроміс для різних пар порогів: навантаження на аналітика ↔ частка пропущених атак."""
    fig, ax = plt.subplots(figsize=(7.5, 5.5))
    ax.scatter(
        [m["manual_intervention_rate"] for m in grid],
        [m["missed_attack_rate"] for m in grid],
        s=22, color="tab:gray", alpha=0.6, label="Інші пари порогів",
    )
    ax.scatter(
        [chosen["manual_intervention_rate"]], [chosen["missed_attack_rate"]],
        s=90, color="tab:red", zorder=3,
        label=f"Обрані пороги ({chosen['thresholds']['low']} / {chosen['thresholds']['high']})",
    )
    ax.set(
        xlabel="Частка потоків, що потребують участі людини (manual intervention rate)",
        ylabel="Частка пропущених атак в автоматичній зоні",
        title="Компроміс: навантаження на аналітика ↔ пропущені атаки",
    )
    ax.legend(fontsize=8)
    ax.grid(alpha=0.3)
    _save(fig, path)


def plot_protocols(results_by_protocol: dict, path) -> None:
    """Одна модель за двох способів розділення даних: різниця показує, наскільки «випадкове» розділення завищує оцінку."""
    metrics = [("precision", "Precision"), ("recall", "Recall"), ("f1", "F1")]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    width = 0.8 / len(results_by_protocol)
    x = np.arange(len(metrics))
    for index, (title, result) in enumerate(results_by_protocol.items()):
        bars = ax.bar(x + index * width, [result[m] for m, _ in metrics], width, label=title)
        ax.bar_label(bars, fmt="%.3f", fontsize=8)
    ax.set_xticks(x + width * (len(results_by_protocol) - 1) / 2, [label for _, label in metrics])
    ax.set(ylim=(0, 1.2), ylabel="Значення", title="Вплив способу розділення даних на оцінку якості")
    ax.legend(fontsize=8, loc="upper center", ncol=len(results_by_protocol))
    ax.grid(axis="y", alpha=0.3)
    _save(fig, path)


def plot_importance(items: list[dict], path, title: str = "Найважливіші ознаки Random Forest") -> None:
    fig, ax = plt.subplots(figsize=(7, 5))
    names = [item["feature"] for item in items][::-1]
    values = [item["importance"] for item in items][::-1]
    ax.barh(names, values, color="tab:blue")
    ax.set(xlabel="Важливість ознаки", title=title)
    ax.grid(axis="x", alpha=0.3)
    _save(fig, path)
