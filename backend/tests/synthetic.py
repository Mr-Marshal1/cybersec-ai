"""Синтетичні дані зі структурою, схожою на UNSW-NB15, для тестів (без завантаження реального датасету)."""
import numpy as np
import pandas as pd


def make_synthetic(n_normal: int, n_attack: int, seed: int, novel: bool = False) -> pd.DataFrame:
    """Числові ознаки, категоріальні proto/service/state, мітки label та attack_cat."""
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
