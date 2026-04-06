import math
import os
import sys
from threading import Lock


class SentimentAnalyzer:
    """Wrapper around a ready-made sentiment model with a fallback mode."""

    def __init__(self):
        self.model_name = os.getenv("SENTIMENT_MODEL", "cointegrated/rubert-tiny-sentiment-balanced")
        self._classifier = None
        self._init_error = None
        self._lock = Lock()
        self._cleaned_import_paths = False

    def _sanitize_import_paths(self):
        if self._cleaned_import_paths:
            return
        blocked_markers = [
            "greenplum-clients\\lib\\python",
            "greenplum-clients/lib/python",
        ]
        cleaned = []
        for entry in sys.path:
            lowered = str(entry).lower()
            if any(marker in lowered for marker in blocked_markers):
                continue
            cleaned.append(entry)
        sys.path[:] = cleaned
        self._cleaned_import_paths = True

    def _init_classifier(self):
        if self._classifier is not None or self._init_error is not None:
            return

        with self._lock:
            if self._classifier is not None or self._init_error is not None:
                return

            try:
                self._sanitize_import_paths()
                from transformers import pipeline  # type: ignore
                try:
                    import torch  # type: ignore  # noqa: F401
                except Exception:
                    self._init_error = "torch is not installed"
                    return

                try:
                    self._classifier = pipeline(
                        "sentiment-analysis",
                        model=self.model_name,
                        tokenizer=self.model_name,
                        top_k=None,
                    )
                except TypeError:
                    self._classifier = pipeline(
                        "sentiment-analysis",
                        model=self.model_name,
                        tokenizer=self.model_name,
                        return_all_scores=True,
                    )
            except Exception as exc:
                self._init_error = str(exc)

    def analyze(self, text):
        prepared = " ".join((text or "").split())
        if not prepared:
            return {
                "source": "manual_input",
                "label": "neutral",
                "score": 1.0,
                "model": "empty-input",
                "probabilities": {
                    "negative": 0.0,
                    "neutral": 1.0,
                    "positive": 0.0,
                },
                "engine": "fallback",
            }

        self._init_classifier()
        if self._classifier is not None:
            try:
                raw_output = self._classifier(prepared[:1500], truncation=True)
                probabilities = self._normalize_scores(raw_output)
                label = max(probabilities, key=probabilities.get)
                score = probabilities[label]
                return {
                    "source": "manual_input",
                    "label": label,
                    "score": round(score, 4),
                    "model": self.model_name,
                    "probabilities": {
                        "negative": round(probabilities["negative"], 4),
                        "neutral": round(probabilities["neutral"], 4),
                        "positive": round(probabilities["positive"], 4),
                    },
                    "engine": "ml",
                }
            except Exception as exc:
                self._init_error = str(exc)

        return self._fallback_analyze(prepared)

    def get_info(self):
        return {
            "model_name": self.model_name,
            "ml_available": self._classifier is not None,
            "last_error": self._init_error,
        }

    @staticmethod
    def _normalize_label(raw_label):
        label = str(raw_label or "").strip().lower()

        if label in {"positive", "neutral", "negative"}:
            return label

        label_map = {
            "label_0": "negative",
            "label_1": "neutral",
            "label_2": "positive",
            "1 star": "negative",
            "2 stars": "negative",
            "3 stars": "neutral",
            "4 stars": "positive",
            "5 stars": "positive",
            "neg": "negative",
            "neu": "neutral",
            "pos": "positive",
        }
        if label in label_map:
            return label_map[label]

        if "neg" in label:
            return "negative"
        if "pos" in label:
            return "positive"
        if "neu" in label:
            return "neutral"
        return "neutral"

    def _normalize_scores(self, raw_output):
        rows = self._extract_rows(raw_output)
        scores = {"negative": 0.0, "neutral": 0.0, "positive": 0.0}

        for row in rows:
            if not isinstance(row, dict):
                continue
            label = self._normalize_label(row.get("label"))
            score = float(row.get("score", 0.0))
            scores[label] = max(scores[label], score)

        total = scores["negative"] + scores["neutral"] + scores["positive"]

        # If model returns only one class score, distribute remaining probability.
        if 0.0 < total < 0.9999:
            top_label = max(scores, key=scores.get)
            remainder = max(0.0, 1.0 - scores[top_label])
            others = [name for name in scores if name != top_label]
            scores[others[0]] = remainder / 2.0
            scores[others[1]] = remainder / 2.0
            total = sum(scores.values())

        if total <= 0:
            return {"negative": 0.0, "neutral": 1.0, "positive": 0.0}

        return {label: value / total for label, value in scores.items()}

    @staticmethod
    def _extract_rows(raw_output):
        if isinstance(raw_output, list):
            if raw_output and isinstance(raw_output[0], list):
                return raw_output[0]
            if raw_output and isinstance(raw_output[0], dict):
                return raw_output
            return []
        if isinstance(raw_output, dict):
            return [raw_output]
        return []

    @staticmethod
    def _fallback_analyze(text):
        positive_words = {
            "good",
            "great",
            "excellent",
            "love",
            "like",
            "awesome",
            "cool",
            "best",
            "super",
            "nice",
        }
        negative_words = {
            "bad",
            "awful",
            "terrible",
            "hate",
            "worst",
            "poor",
            "boring",
            "annoying",
            "fail",
        }

        tokens = [token.strip(".,!?;:()[]{}\"'").lower() for token in text.split()]
        pos = sum(1 for token in tokens if token in positive_words)
        neg = sum(1 for token in tokens if token in negative_words)
        delta = pos - neg

        if delta > 0:
            label = "positive"
        elif delta < 0:
            label = "negative"
        else:
            label = "neutral"

        confidence = 0.55 + min(0.44, abs(delta) / max(len(tokens), 1))
        confidence = float(max(0.0, min(1.0, confidence)))
        confidence = round(math.sqrt(confidence), 4)

        if label == "positive":
            probabilities = {
                "negative": round((1.0 - confidence) * 0.35, 4),
                "neutral": round((1.0 - confidence) * 0.65, 4),
                "positive": confidence,
            }
        elif label == "negative":
            probabilities = {
                "negative": confidence,
                "neutral": round((1.0 - confidence) * 0.65, 4),
                "positive": round((1.0 - confidence) * 0.35, 4),
            }
        else:
            neutral_value = max(0.55, confidence)
            side = round((1.0 - neutral_value) / 2.0, 4)
            probabilities = {
                "negative": side,
                "neutral": round(neutral_value, 4),
                "positive": side,
            }

        return {
            "source": "manual_input",
            "label": label,
            "score": round(probabilities[label], 4),
            "model": "lexical-fallback",
            "probabilities": probabilities,
            "engine": "fallback",
        }


sentiment_analyzer = SentimentAnalyzer()
