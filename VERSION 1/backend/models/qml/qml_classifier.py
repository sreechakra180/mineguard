"""
MineGuard — Hybrid Quantum-Classical Classifier
Research branch: compare vs classical baselines honestly.

Architecture:
  Classical features → PCA(8) → Angle embedding → VQC(4 qubits) → Classical head

Uses PennyLane with default.qubit (CPU simulator).
Positioned as EXPERIMENTAL — we report results honestly vs classical.

Position: "We evaluated hybrid QML as an exploratory approach."
We do NOT claim quantum gives faster training. We benchmark and report.
"""

import json
import time
import pickle
import numpy as np
from pathlib import Path

MODELS_DIR = Path(__file__).parent.parent.parent / "data" / "models"
MODELS_DIR.mkdir(parents=True, exist_ok=True)

N_QUBITS  = 4     # Keep small for CPU simulation
N_LAYERS  = 2     # Variational layers
N_CLASSES = 6     # NORMAL + 5 event types


# ── Quantum circuit ────────────────────────────────────────────────────────────
def build_circuit(n_qubits: int = N_QUBITS, n_layers: int = N_LAYERS):
    """
    Build PennyLane VQC:
      1. AngleEmbedding of input features
      2. Variational layers (Rot + CNOT entanglement)
      3. Measure all qubits → expectation values
    """
    try:
        import pennylane as qml
        import pennylane.numpy as pnp
    except ImportError:
        raise ImportError("Install PennyLane: pip install pennylane")

    dev = qml.device("default.qubit", wires=n_qubits)

    @qml.qnode(dev, diff_method="parameter-shift")
    def circuit(inputs, weights):
        # Feature embedding: angles from normalized input
        qml.AngleEmbedding(inputs[:n_qubits], wires=range(n_qubits), rotation="Y")
        # Variational layers
        for layer in range(n_layers):
            for i in range(n_qubits):
                qml.Rot(*weights[layer, i], wires=i)
            # Ring entanglement
            for i in range(n_qubits):
                qml.CNOT(wires=[i, (i+1) % n_qubits])
        # Measure
        return [qml.expval(qml.PauliZ(i)) for i in range(n_qubits)]

    return circuit


class HybridQMLClassifier:
    """
    Hybrid Quantum-Classical classifier:
      - PCA dimensionality reduction → n_qubits features
      - Variational Quantum Circuit (VQC) feature extractor
      - Classical softmax head
    """

    def __init__(self, n_qubits: int = N_QUBITS, n_layers: int = N_LAYERS,
                 n_classes: int = N_CLASSES):
        self.n_qubits  = n_qubits
        self.n_layers  = n_layers
        self.n_classes = n_classes
        self.pca        = None
        self.scaler     = None
        self.circuit    = None
        self.weights    = None
        self.clf_head   = None   # sklearn LogisticRegression classical head
        self.is_ready   = False
        self.benchmark  = {}

    def _pca_reduce(self, X: np.ndarray) -> np.ndarray:
        """Reduce to n_qubits dims, normalize to [-π, π]."""
        X_pca = self.pca.transform(X)
        # Normalize each feature to [-π, π]
        mins = X_pca.min(axis=0, keepdims=True)
        maxs = X_pca.max(axis=0, keepdims=True)
        X_norm = 2 * np.pi * (X_pca - mins) / (maxs - mins + 1e-8) - np.pi
        return X_norm

    def _quantum_features(self, X_reduced: np.ndarray) -> np.ndarray:
        """Run quantum circuit on each sample, collect expectation values."""
        features = []
        for sample in X_reduced:
            qf = self.circuit(sample, self.weights)
            features.append(qf)
        return np.array(features)

    def fit(self, X_train: np.ndarray, y_train: np.ndarray,
            X_val: np.ndarray, y_val: np.ndarray,
            scaler=None, n_epochs: int = 30, lr: float = 0.1):
        """
        Train the hybrid QML classifier.
        """
        try:
            import pennylane as qml
            import pennylane.numpy as pnp
            from sklearn.decomposition import PCA
            from sklearn.linear_model import LogisticRegression
        except ImportError as e:
            raise ImportError(f"Missing dependency: {e}")

        t0 = time.time()

        # Scale
        self.scaler = scaler

        # PCA dimensionality reduction (classical preprocessing)
        print(f"  PCA: {X_train.shape[1]} → {self.n_qubits} features")
        self.pca = PCA(n_components=self.n_qubits, random_state=42)
        X_train_pca = self.pca.fit_transform(X_train)
        X_val_pca   = self.pca.transform(X_val)

        # Normalize to [-π, π]
        mins = X_train_pca.min(axis=0, keepdims=True)
        maxs = X_train_pca.max(axis=0, keepdims=True)
        self._norm_min = mins
        self._norm_max = maxs

        def normalize(X_pca):
            return 2 * np.pi * (X_pca - mins) / (maxs - mins + 1e-8) - np.pi

        X_train_norm = normalize(X_train_pca)
        X_val_norm   = normalize(X_val_pca)

        # Build circuit
        self.circuit = build_circuit(self.n_qubits, self.n_layers)

        # Initialize weights (Rot gate: 3 angles per qubit per layer)
        self.weights = pnp.array(
            np.random.uniform(-np.pi, np.pi, (self.n_layers, self.n_qubits, 3)),
            requires_grad=True,
        )

        # Variational training (gradient via parameter-shift, subset for speed)
        print(f"  Training VQC ({self.n_qubits} qubits, {self.n_layers} layers, {n_epochs} epochs)...")
        print("  Note: CPU quantum simulation is intentionally slow — this is normal.")

        # Use small random subset per epoch for speed on CPU
        BATCH = min(50, len(X_train_norm))
        opt = qml.AdamOptimizer(stepsize=lr)

        train_losses = []
        for epoch in range(n_epochs):
            idx = np.random.choice(len(X_train_norm), BATCH, replace=False)
            X_batch = X_train_norm[idx]
            y_batch = y_train[idx]

            def cost(w):
                total = 0.0
                for xi, yi in zip(X_batch, y_batch):
                    qf = pnp.array(self.circuit(xi, w))
                    # Simple hinge-style loss using first qubit for binary-ish signal
                    pred = qf[0]
                    total += (pred - (1.0 if yi > 0 else -1.0)) ** 2
                return total / BATCH

            self.weights, loss = opt.step_and_cost(cost, self.weights)
            train_losses.append(float(loss))
            if (epoch + 1) % 10 == 0:
                print(f"  Epoch {epoch+1}/{n_epochs}: loss={loss:.4f}")

        # Extract quantum features for classical head
        print("  Extracting quantum features for classical head...")
        t_qf = time.time()
        Xq_train = self._quantum_features(X_train_norm[:200])  # Subsample for speed
        Xq_val   = self._quantum_features(X_val_norm[:100])
        qf_time = time.time() - t_qf

        # Classical softmax head
        self.clf_head = LogisticRegression(
            max_iter=500, random_state=42, C=1.0,
        )
        self.clf_head.fit(Xq_train, y_train[:200])

        # Evaluate
        from sklearn.metrics import f1_score, accuracy_score
        y_pred_val = self.clf_head.predict(Xq_val)
        acc = accuracy_score(y_val[:100], y_pred_val)
        f1  = f1_score(y_val[:100], y_pred_val, average="macro", zero_division=0)

        total_time = time.time() - t0
        self.benchmark = {
            "model": "HybridQML",
            "n_qubits": self.n_qubits,
            "n_layers": self.n_layers,
            "n_params": int(self.n_qubits * self.n_layers * 3),
            "training_samples": BATCH * n_epochs,
            "val_accuracy": round(acc, 4),
            "val_f1_macro": round(f1, 4),
            "training_time_sec": round(total_time, 1),
            "qf_extraction_sec": round(qf_time, 1),
            "train_loss_final": round(train_losses[-1], 5),
        }
        self.is_ready = True
        print(f"  Val accuracy: {acc:.3f} | F1: {f1:.3f} | Time: {total_time:.1f}s")
        return self.benchmark

    def predict(self, X_scaled: np.ndarray) -> np.ndarray:
        if not self.is_ready:
            raise RuntimeError("Model not trained")
        X_pca  = self.pca.transform(X_scaled)
        X_norm = 2 * np.pi * (X_pca - self._norm_min) / (self._norm_max - self._norm_min + 1e-8) - np.pi
        Xq     = self._quantum_features(X_norm)
        return self.clf_head.predict(Xq)

    def save(self):
        save_path = MODELS_DIR / "qml_classifier.pkl"
        with open(save_path, "wb") as f:
            pickle.dump(self, f)
        with open(MODELS_DIR / "qml_results.json", "w") as f:
            json.dump(self.benchmark, f, indent=2)
        print(f"  QML model saved: {save_path}")


# ── Benchmark against classical models ────────────────────────────────────────
def run_qml_benchmark(X_train, y_train, X_val, y_val, scaler, classical_f1: float = None):
    """
    Train QML classifier and produce honest comparison report.
    """
    print("\n" + "="*60)
    print("QML EXPERIMENTAL BENCHMARK")
    print("="*60)
    print("Position: exploratory research branch, NOT a performance claim.")
    print("We compare honestly with classical baselines.\n")

    clf = HybridQMLClassifier(n_qubits=N_QUBITS, n_layers=N_LAYERS)

    # Scale input
    X_tr_scaled = scaler.transform(X_train) if scaler else X_train
    X_vl_scaled = scaler.transform(X_val) if scaler else X_val

    result = clf.fit(X_tr_scaled, y_train, X_vl_scaled, y_val, scaler=scaler, n_epochs=30)
    clf.save()

    # Comparison report
    report = {
        "experiment": "QML vs Classical event classification",
        "dataset": "synthetic_v1",
        "qml": result,
        "classical_mlp_f1": classical_f1,
        "verdict": _verdict(result["val_f1_macro"], classical_f1),
    }

    with open(MODELS_DIR / "qml_benchmark_report.json", "w") as f:
        json.dump(report, f, indent=2)

    print("\n── QML Benchmark Report ──────────────────────────────────────")
    print(f"  QML Val F1:       {result['val_f1_macro']:.3f}")
    print(f"  Classical MLP F1: {classical_f1:.3f}" if classical_f1 else "  Classical: N/A")
    print(f"  Verdict: {report['verdict']}")
    print("  Full report: data/models/qml_benchmark_report.json")
    return report


def _verdict(qml_f1, classical_f1):
    if classical_f1 is None:
        return "No classical baseline provided. Run train_all.py first."
    if qml_f1 >= classical_f1 - 0.02:
        return "QML competitive with classical baseline on this dataset."
    elif qml_f1 >= classical_f1 - 0.10:
        return ("QML underperforms classical by a small margin. "
                "Classical retained for production. QML documented as research finding.")
    else:
        return ("QML significantly underperforms classical. "
                "This is an expected and honest result — quantum advantage on tabular sensor data "
                "is not demonstrated. Classical model used for deployment.")


if __name__ == "__main__":
    from train_all import load_data, session_split, train_scaler
    import sys

    X, y_anomaly, y_event, y_severity, df = load_data()
    (X_train, X_val, X_test,
     ya_train, ya_val, ya_test,
     ye_train, ye_val, ye_test,
     ys_train, ys_val, ys_test) = session_split(X, y_anomaly, y_event, y_severity, df)

    X_normal_train = X_train[ya_train == 0]
    scaler = train_scaler(X_normal_train)

    # Load classical F1 from summary if available
    classical_f1 = None
    summary_path = MODELS_DIR / "training_summary.json"
    if summary_path.exists():
        with open(summary_path) as f:
            summary = json.load(f)
        classical_f1 = summary.get("event_classifier_f1")

    run_qml_benchmark(X_train, ye_train, X_val, ye_val, scaler, classical_f1)
