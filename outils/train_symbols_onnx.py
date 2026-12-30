"""Entraîne un mini-CNN ONNX (~1 Mo) sur HASYv2 pour la reconnaissance de symboles maths.

Usage (dans un environnement avec torch, onnx et torchvision) :
  python outils/train_symbols_onnx.py --data /chemin/vers/HASYv2 --out models --epochs 12

Produit :
  models/symbols.onnx
  models/labels.json
"""

import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from PIL import Image


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Dossier HASYv2 contenant hasy-data-labels.csv")
    parser.add_argument("--out", default="models", help="Dossier de sortie (symbols.onnx + labels.json)")
    parser.add_argument("--epochs", type=int, default=12)
    parser.add_argument("--min-samples", type=int, default=150, help="Nombre minimal d'exemples par symbole")
    args = parser.parse_args()

    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    data_dir = Path(args.data)
    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    rows = []
    with (data_dir / "hasy-data-labels.csv").open(encoding="utf-8") as f:
        for row in csv.DictReader(f):
            rows.append((row["path"], row["latex"]))

    counts = Counter(lbl for _, lbl in rows)
    labels = sorted(lbl for lbl, n in counts.items() if n >= args.min_samples)
    label_to_idx = {l: i for i, l in enumerate(labels)}
    print(f"{len(labels)} classes retenues (>= {args.min_samples} exemples)")

    xs, ys = [], []
    for rel, lbl in rows:
        if lbl not in label_to_idx:
            continue
        img = Image.open(data_dir / rel).convert("L").resize((32, 32))
        arr = (255.0 - torch.tensor(list(img.getdata()), dtype=torch.float32)) / 255.0
        xs.append(arr.view(1, 32, 32))
        ys.append(label_to_idx[lbl])

    X = torch.stack(xs)
    Y = torch.tensor(ys, dtype=torch.long)
    loader = DataLoader(TensorDataset(X, Y), batch_size=128, shuffle=True)

    model = nn.Sequential(
        nn.Conv2d(1, 16, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(16, 32, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Conv2d(32, 64, 3, padding=1), nn.ReLU(), nn.MaxPool2d(2),
        nn.Flatten(),
        nn.Linear(64 * 4 * 4, 192), nn.ReLU(), nn.Dropout(0.25),
        nn.Linear(192, len(labels)),
    )
    opt = torch.optim.Adam(model.parameters(), lr=1e-3)
    loss_fn = nn.CrossEntropyLoss()

    for epoch in range(1, args.epochs + 1):
        model.train()
        total = 0.0
        for bx, by in loader:
            opt.zero_grad()
            loss = loss_fn(model(bx), by)
            loss.backward()
            opt.step()
            total += loss.item()
        print(f"Époque {epoch}/{args.epochs} — perte : {total / len(loader):.4f}")

    model.eval()
    dummy = torch.randn(1, 1, 32, 32)
    torch.onnx.export(model, dummy, str(out_dir / "symbols.onnx"), input_names=["input"], output_names=["logits"])
    (out_dir / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Modèle exporté dans {out_dir}")


if __name__ == "__main__":
    main()
