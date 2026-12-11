"""Download the two UCI datasets used in the original notebook and save them locally.

Sources (UCI Machine Learning Repository, CC BY 4.0):
  * Early Stage Diabetes Risk Prediction, id = 529
  * Chronic Kidney Disease, id = 336
"""
from pathlib import Path
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent
DATA_DIR = ROOT / "datasets"

DATASETS = {
    "diabetes": {"uci_id": 529, "file": "diabetes_raw.csv",
                 "name": "Early Stage Diabetes Risk Prediction"},
    "kidney": {"uci_id": 336, "file": "kidney_raw.csv",
               "name": "Chronic Kidney Disease"},
}


def fetch(key: str) -> pd.DataFrame:
    from ucimlrepo import fetch_ucirepo  # imported lazily: only needed for download

    meta = DATASETS[key]
    repo = fetch_ucirepo(id=meta["uci_id"])
    return pd.concat([repo.data.features, repo.data.targets], axis=1)


def main(force: bool = False) -> None:
    DATA_DIR.mkdir(exist_ok=True)
    for key, meta in DATASETS.items():
        path = DATA_DIR / meta["file"]
        if path.exists() and not force:
            print(f"{key}: already present at {path.relative_to(ROOT)}")
            continue
        try:
            df = fetch(key)
        except Exception as exc:  # network or API failure
            sys.exit(f"Could not download '{meta['name']}' (UCI id {meta['uci_id']}): {exc}\n"
                     "Training stops here; no substitute data is used.")
        df.to_csv(path, index=False)
        print(f"{key}: saved {df.shape[0]} rows x {df.shape[1]} columns to {path.relative_to(ROOT)}")


if __name__ == "__main__":
    main(force="--force" in sys.argv)
