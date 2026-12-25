"""
MineGuard — Autoencoder (PyTorch, CPU-optimized)
Architecture: Input → 64 → 32 → Latent(8) → 32 → 64 → Output
Trained on NORMAL data only. Anomalies produce high reconstruction error.
"""

import torch
import torch.nn as nn
import numpy as np
from pathlib import Path

from processing.feature_store import N_FEATURES

MODELS_DIR = Path(__file__).parent.parent.parent.parent / "data" / "models"


class MineGuardAutoencoder(nn.Module):
    def __init__(self, input_dim: int = N_FEATURES, latent_dim: int = 8):
        super().__init__()
        self.encoder = nn.Sequential(
            nn.Linear(input_dim, 64),
            nn.ReLU(),
            nn.BatchNorm1d(64),
            nn.Linear(64, 32),
            nn.ReLU(),
            nn.BatchNorm1d(32),
            nn.Linear(32, latent_dim),
        )
        self.decoder = nn.Sequential(
            nn.Linear(latent_dim, 32),
            nn.ReLU(),
            nn.BatchNorm1d(32),
            nn.Linear(32, 64),
            nn.ReLU(),
            nn.BatchNorm1d(64),
            nn.Linear(64, input_dim),
        )

    def forward(self, x):
        z = self.encoder(x)
        return self.decoder(z)

    def encode(self, x):
        return self.encoder(x)


def train_autoencoder(
    X_train: np.ndarray,
    X_val: np.ndarray,
    epochs: int = 100,
    batch_size: int = 64,
    lr: float = 0.001,
    patience: int = 10,
    percentile_threshold: float = 99.0,
):
    """
    Train autoencoder on normal data only.
    Saves model + threshold to disk.
    Returns: (model, ae_threshold, val_errors)
    """
    import pickle
    from torch.utils.data import DataLoader, TensorDataset

    device = torch.device("cpu")  # CPU-only for i5-8365U

    X_train_t = torch.FloatTensor(X_train).to(device)
    X_val_t   = torch.FloatTensor(X_val).to(device)

    dataset = TensorDataset(X_train_t, X_train_t)
    loader = DataLoader(dataset, batch_size=batch_size, shuffle=True)

    model = MineGuardAutoencoder(input_dim=X_train.shape[1]).to(device)
    optimizer = torch.optim.Adam(model.parameters(), lr=lr)
    criterion = nn.MSELoss()

    best_val_loss = float("inf")
    best_state = None
    no_improve = 0
    history = []

    for epoch in range(epochs):
        model.train()
        train_losses = []
        for xb, _ in loader:
            optimizer.zero_grad()
            recon = model(xb)
            loss = criterion(recon, xb)
            loss.backward()
            optimizer.step()
            train_losses.append(loss.item())

        model.eval()
        with torch.no_grad():
            val_recon = model(X_val_t)
            val_loss = criterion(val_recon, X_val_t).item()

        history.append({"epoch": epoch+1, "train": np.mean(train_losses), "val": val_loss})

        if val_loss < best_val_loss:
            best_val_loss = val_loss
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
            no_improve = 0
        else:
            no_improve += 1
            if no_improve >= patience:
                print(f"Early stopping at epoch {epoch+1}")
                break

        if (epoch + 1) % 10 == 0:
            print(f"Epoch {epoch+1}: train={np.mean(train_losses):.5f} val={val_loss:.5f}")

    # Restore best weights
    model.load_state_dict(best_state)

    # Compute reconstruction errors on validation normal data → threshold
    model.eval()
    with torch.no_grad():
        val_recon = model(X_val_t)
        errors = torch.mean((val_recon - X_val_t) ** 2, dim=1).numpy()

    ae_threshold = float(np.percentile(errors, percentile_threshold))
    print(f"AE anomaly threshold ({percentile_threshold}th pct): {ae_threshold:.5f}")

    # Save model
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    torch.save(model.state_dict(), MODELS_DIR / "autoencoder.pth")

    # Save threshold
    thresh_path = MODELS_DIR / "thresholds.pkl"
    existing = {}
    if thresh_path.exists():
        with open(thresh_path, "rb") as f:
            existing = pickle.load(f)
    existing["ae"] = ae_threshold
    with open(thresh_path, "wb") as f:
        pickle.dump(existing, f)

    print(f"Autoencoder saved to {MODELS_DIR / 'autoencoder.pth'}")
    return model, ae_threshold, errors
