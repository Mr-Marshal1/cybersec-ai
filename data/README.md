# Датасети

Файли датасетів не потрапляють у Git (див. `.gitignore`). Завантажте їх вручну.

## UNSW-NB15 (розділена на навчальну й тестову частини)

Офіційна сторінка: https://research.unsw.edu.au/projects/unsw-nb15-dataset

Потрібні два файли (розміри записів: 175 341 навчальних і 82 332 тестових потоки):

- `UNSW_NB15_training-set.csv`
- `UNSW_NB15_testing-set.csv`

Покладіть їх у теку `data/raw/` (створіть її):

```
data/
└── raw/
    ├── UNSW_NB15_training-set.csv
    └── UNSW_NB15_testing-set.csv
```

Перевірка в PowerShell (з кореня проєкту): у навчальному файлі має бути 175 342 рядки (заголовок + дані):

```powershell
(Get-Content data\raw\UNSW_NB15_training-set.csv | Measure-Object -Line).Lines
```

## Ліцензія та цитування

Автори дозволяють безкоштовне використання для академічних досліджень. У пояснювальній записці
необхідно цитувати:

1. Moustafa N., Slay J. UNSW-NB15: a comprehensive data set for network intrusion detection systems
   (UNSW-NB15 network data set) // Military Communications and Information Systems Conference (MilCIS),
   2015. IEEE, 2015. pp. 1–6. DOI: 10.1109/MilCIS.2015.7348942.
2. Moustafa N., Slay J. The evaluation of network anomaly detection systems: statistical analysis of the
   UNSW-NB15 data set and the comparison with the KDD99 data set // Information Security Journal:
   A Global Perspective. 2016. Vol. 25, No. 1–3. pp. 18–31.

## PhiUSIIL Phishing URL Dataset (фішингові URL)

Сторінка: https://archive.ics.uci.edu/dataset/967/phiusiil+phishing+url+dataset (кнопка **Download**, розархівуйте).
У архіві один файл (≈54 МБ): `PhiUSIIL_Phishing_URL_Dataset.csv`. Покладіть його в `data/raw/`:

```
data/
└── raw/
    └── PhiUSIIL_Phishing_URL_Dataset.csv
```

У наборі 235 795 URL: 134 850 легітимних і 100 945 фішингових. Мітка `label`: **1 — легітимний, 0 — фішинг**
(код це враховує, параметр `--phishing-label 0` за замовчуванням). Використовуються лише колонки `URL` і `label`.

Перевірка в PowerShell (з кореня проєкту): має бути приблизно 235 796 рядків (заголовок + дані):

```powershell
(Get-Content data\raw\PhiUSIIL_Phishing_URL_Dataset.csv | Measure-Object -Line).Lines
```

### Ліцензія та цитування (CC BY 4.0)

Prasad A., Chandra S. PhiUSIIL: A diverse security profile empowered phishing URL detection framework based on
similarity index and incremental learning // Computers & Security. 2024. Art. 103545.
DOI: 10.1016/j.cose.2023.103545.
