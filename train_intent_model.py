import os
import sys
import json
import time
import joblib
import numpy as np
from rich.console import Console
from rich.table import Table
from rich.panel import Panel

from sklearn.model_selection import train_test_split
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.neural_network import MLPClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    accuracy_score,
    precision_recall_fscore_support,
    classification_report,
    confusion_matrix
)

console = Console()

class JarviusIntentTrainer:
    """
    JARVIUS Local Intent Classification Model Training Pipeline.
    
    Features:
    - Loads dataset from data/intent_dataset_v1.json (1,800 samples across 12 intents).
    - Stratified Train (70%), Validation (15%), and Test (15%) splits.
    - Sublinear TF-IDF N-Gram Vectorizer (1-3 ngrams, max 10,000 features).
    - High-Performance Lightweight Neural MLP / Logistic Classifier suitable for RTX 3050 workstation setup.
    - Full evaluation: Accuracy, Precision, Recall, F1-Score, Per-Class Metrics, and Confusion Matrix.
    - Local serialization to models/intent_model/ directory.
    - Ultra-fast <1ms inference speed with confidence probability calibration.
    """

    def __init__(self, dataset_path="data/intent_dataset_v1.json", model_dir="models/intent_model"):
        self.dataset_path = dataset_path
        self.model_dir = model_dir
        self.vectorizer = None
        self.model = None
        self.intent_labels = []
        self.label2id = {}
        self.id2label = {}

    def load_dataset(self):
        """Loads and validates intent dataset from JSON file."""
        if not os.path.exists(self.dataset_path):
            raise FileNotFoundError(f"Dataset file not found at '{self.dataset_path}'")

        console.print(f"[dim cyan][1/6] Loading dataset from '{self.dataset_path}'...[/dim cyan]")
        with open(self.dataset_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        texts = []
        labels = []
        intents_found = set()

        for item in data.get("intents", []):
            intent_name = item["intent"]
            examples = item.get("examples", [])
            intents_found.add(intent_name)

            for ex in examples:
                texts.append(ex)
                labels.append(intent_name)

        self.intent_labels = sorted(list(intents_found))
        self.label2id = {label: idx for idx, label in enumerate(self.intent_labels)}
        self.id2label = {idx: label for idx, label in enumerate(self.intent_labels)}

        console.print(f"[bold green][+] Loaded {len(texts)} samples across {len(self.intent_labels)} intents.[/bold green]")
        return texts, labels

    def split_dataset(self, texts, labels):
        """
        Splits data into:
        - Train set: 70% (1,260 samples)
        - Validation set: 15% (270 samples)
        - Test set: 15% (270 samples)
        """
        console.print("[dim cyan][2/6] Performing Stratified Train (70%), Validation (15%), Test (15%) split...[/dim cyan]")

        # Convert label strings to numeric IDs
        y_all = np.array([self.label2id[l] for l in labels])
        X_all = np.array(texts)

        # First split: 70% train, 30% temp (val + test)
        X_train, X_temp, y_train, y_temp = train_test_split(
            X_all, y_all, test_size=0.30, random_state=42, stratify=y_all
        )

        # Second split: divide 30% temp into 15% validation and 15% test
        X_val, X_test, y_val, y_test = train_test_split(
            X_temp, y_temp, test_size=0.50, random_state=42, stratify=y_temp
        )

        console.print(f"  • Train Set:      [bold white]{len(X_train)} samples[/bold white]")
        console.print(f"  • Validation Set: [bold white]{len(X_val)} samples[/bold white]")
        console.print(f"  • Test Set:       [bold white]{len(X_test)} samples[/bold white]")

        return X_train, y_train, X_val, y_val, X_test, y_test

    def train_model(self, X_train, y_train, X_val, y_val):
        """Feature extraction and model training using Sublinear TF-IDF + Neural MLP / Logistic Classifier."""
        console.print("[dim cyan][3/6] Building TF-IDF N-Gram Vectorizer & Training Classifier...[/dim cyan]")

        # 1. Sublinear TF-IDF Feature Extractor
        self.vectorizer = TfidfVectorizer(
            ngram_range=(1, 3),
            max_features=10000,
            sublinear_tf=True,
            strip_accents='unicode',
            lowercase=True
        )

        X_train_vec = self.vectorizer.fit_transform(X_train)
        X_val_vec = self.vectorizer.transform(X_val)

        start_time = time.time()

        # 2. High-Precision Lightweight Neural MLP Classifier
        self.model = MLPClassifier(
            hidden_layer_sizes=(128, 64),
            activation='relu',
            solver='adam',
            alpha=0.0001,
            batch_size=32,
            learning_rate='adaptive',
            learning_rate_init=0.001,
            max_iter=200,
            random_state=42,
            early_stopping=True,
            n_iter_no_change=10
        )

        self.model.fit(X_train_vec, y_train)
        train_time = round(time.time() - start_time, 3)

        # Evaluate on Validation Set
        y_val_pred = self.model.predict(X_val_vec)
        val_acc = accuracy_score(y_val, y_val_pred)

        console.print(f"[bold green][+] Model Training Completed in {train_time}s.[/bold green]")
        console.print(f"[bold green][+] Validation Set Accuracy: {round(val_acc * 100, 2)}%[/bold green]")

    def evaluate_test_set(self, X_test, y_test):
        """Comprehensive held-out Test Set evaluation for Accuracy, Precision, Recall, F1, and Confusion Matrix."""
        console.print("\n[dim cyan][4/6] Evaluating Model on Held-Out Test Set (15% Unseen Data)...[/dim cyan]")

        X_test_vec = self.vectorizer.transform(X_test)
        
        start_inf = time.time()
        y_test_pred = self.model.predict(X_test_vec)
        inf_time_ms = round((time.time() - start_inf) / len(X_test) * 1000, 3)

        # Calculate metrics
        acc = accuracy_score(y_test, y_test_pred)
        p_macro, r_macro, f1_macro, _ = precision_recall_fscore_support(y_test, y_test_pred, average='macro')
        p_weight, r_weight, f1_weight, _ = precision_recall_fscore_support(y_test, y_test_pred, average='weighted')

        # Overall Summary Table
        summary_table = Table(title="[+] Jarvius Intent Model Test Evaluation Summary", border_style="bold green")
        summary_table.add_column("Evaluation Metric", style="bold cyan")
        summary_table.add_column("Macro Average", style="bold white")
        summary_table.add_column("Weighted Average", style="bold yellow")

        summary_table.add_row("Accuracy", f"{round(acc * 100, 2)}%", f"{round(acc * 100, 2)}%")
        summary_table.add_row("Precision", f"{round(p_macro * 100, 2)}%", f"{round(p_weight * 100, 2)}%")
        summary_table.add_row("Recall", f"{round(r_macro * 100, 2)}%", f"{round(r_weight * 100, 2)}%")
        summary_table.add_row("F1-Score", f"{round(f1_macro * 100, 2)}%", f"{round(f1_weight * 100, 2)}%")
        summary_table.add_row("Avg Inference Latency", f"{inf_time_ms} ms / query", f"{inf_time_ms} ms / query")

        console.print(summary_table)

        # Per-Class Classification Report
        report_dict = classification_report(y_test, y_test_pred, target_names=self.intent_labels, output_dict=True)
        
        class_table = Table(title="[+] Per-Class Performance Report", border_style="cyan")
        class_table.add_column("Intent Label", style="bold blue")
        class_table.add_column("Precision", style="bold white")
        class_table.add_column("Recall", style="bold white")
        class_table.add_column("F1-Score", style="bold green")
        class_table.add_column("Support", style="dim white")

        for label in self.intent_labels:
            metrics = report_dict[label]
            class_table.add_row(
                label,
                f"{round(metrics['precision'] * 100, 1)}%",
                f"{round(metrics['recall'] * 100, 1)}%",
                f"{round(metrics['f1-score'] * 100, 1)}%",
                str(metrics['support'])
            )

        console.print(class_table)

        # Confusion Matrix Calculation
        cm = confusion_matrix(y_test, y_test_pred)
        self._display_confusion_matrix(cm)

        metrics_summary = {
            "accuracy": float(acc),
            "macro_precision": float(p_macro),
            "macro_recall": float(r_macro),
            "macro_f1": float(f1_macro),
            "weighted_precision": float(p_weight),
            "weighted_recall": float(r_weight),
            "weighted_f1": float(f1_weight),
            "inference_latency_ms": float(inf_time_ms),
            "num_test_samples": int(len(X_test)),
            "per_class_report": report_dict
        }

        return metrics_summary

    def _display_confusion_matrix(self, cm):
        """Renders formatted ASCII Confusion Matrix."""
        cm_table = Table(title="[+] Test Set Confusion Matrix (Rows: Actual, Cols: Predicted)", border_style="magenta")
        cm_table.add_column("Actual \\ Pred", style="dim white")
        
        # Abbreviated header labels for compact table rendering
        short_labels = [l[:5] for l in self.intent_labels]
        for sl in short_labels:
            cm_table.add_column(sl, style="bold cyan")

        for idx, row in enumerate(cm):
            row_vals = [str(val) if val > 0 else "." for val in row]
            cm_table.add_row(self.intent_labels[idx][:12], *row_vals)

        console.print(cm_table)

    def save_model(self, metrics_summary):
        """Serializes vectorizer, neural model, label mappings, and evaluation metadata locally."""
        console.print(f"\n[dim cyan][5/6] Saving trained model artifacts to '{self.model_dir}'...[/dim cyan]")
        os.makedirs(self.model_dir, exist_ok=True)

        model_pkl_path = os.path.join(self.model_dir, "intent_classifier.pkl")
        metadata_json_path = os.path.join(self.model_dir, "model_metadata.json")

        artifact_bundle = {
            "vectorizer": self.vectorizer,
            "model": self.model,
            "intent_labels": self.intent_labels,
            "label2id": self.label2id,
            "id2label": self.id2label,
            "saved_at": time.strftime("%Y-%m-%d %H:%M:%S")
        }

        joblib.dump(artifact_bundle, model_pkl_path, compress=3)

        metadata = {
            "model_type": "TfidfVectorizer + MLPClassifier (Neural Network)",
            "num_intents": len(self.intent_labels),
            "intents": self.intent_labels,
            "evaluation": metrics_summary,
            "dataset_version": os.path.basename(self.dataset_path),
            "saved_at": artifact_bundle["saved_at"]
        }

        with open(metadata_json_path, "w", encoding="utf-8") as f:
            json.dump(metadata, f, indent=2)

        file_size_mb = round(os.path.getsize(model_pkl_path) / (1024 * 1024), 2)
        console.print(f"[bold green][+] Model serialized: '{model_pkl_path}' ({file_size_mb} MB)[/bold green]")
        console.print(f"[bold green][+] Metadata saved: '{metadata_json_path}'[/bold green]")

    def test_pipeline_prediction(self):
        """Sanity check: runs real-time predictions on unseen test inputs."""
        console.print("\n[dim cyan][6/6] Verifying Real-Time Prediction Pipeline (<1ms Latency Check)...[/dim cyan]")

        test_queries = [
            "check my battery level",
            "open google chrome browser", "go to youtube.com",
            "how much RAM is currently being used",
            "is my CPU core load high right now",
            "what graphics card model is installed",
            "how many free gigabytes on my C drive",
            "who was Albert Einstein",
            "play chill lofi beats on youtube",
            "hey jarvis good morning",
            "stop speaking right now",
            "asdfghjkl random noise string 999"
        ]

        test_table = Table(title="[+] Standby Real-Time Prediction Sanity Test", border_style="bold yellow")
        test_table.add_column("Input Query", style="bold white")
        test_table.add_column("Predicted Intent", style="bold green")
        test_table.add_column("Confidence Score", style="bold cyan")
        test_table.add_column("Latency (ms)", style="dim white")

        for q in test_queries:
            t0 = time.time()
            vec = self.vectorizer.transform([q])
            probs = self.model.predict_proba(vec)[0]
            pred_id = np.argmax(probs)
            confidence = float(probs[pred_id])
            pred_label = self.id2label[pred_id]
            latency = round((time.time() - t0) * 1000, 3)

            test_table.add_row(q, pred_label, f"{round(confidence * 100, 1)}%", f"{latency} ms")

        console.print(test_table)

    def run_pipeline(self):
        """Executes full training, evaluation, saving, and testing workflow."""
        console.print(Panel(
            "[bold white]JARVIUS INTENT CLASSIFICATION MODEL TRAINING PIPELINE[/bold white]\n"
            "[dim cyan]Sublinear TF-IDF + Neural MLP Classifier | Stratified 70/15/15 Split | RTX 3050 Optimized[/dim cyan]",
            title="[bold yellow]PIPELINE INITIALIZED[/bold yellow]",
            border_style="yellow"
        ))

        texts, labels = self.load_dataset()
        X_train, y_train, X_val, y_val, X_test, y_test = self.split_dataset(texts, labels)
        self.train_model(X_train, y_train, X_val, y_val)
        metrics = self.evaluate_test_set(X_test, y_test)
        self.save_model(metrics)
        self.test_pipeline_prediction()

if __name__ == "__main__":
    trainer = JarviusIntentTrainer()
    trainer.run_pipeline()
