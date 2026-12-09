"""Binary anomaly metrics, independent of the classification evaluator."""
from math import isfinite

from scipy.stats import binomtest
from sklearn.metrics import average_precision_score, roc_auc_score


def select_threshold(normal_scores, *, target_fpr, min_normal_support):
    if type(target_fpr) not in (int, float) or not 0 <= target_fpr < 1:
        raise ValueError("target_fpr must be in [0, 1)")
    if type(min_normal_support) is not int or min_normal_support < 1:
        raise ValueError("min_normal_support must be a positive integer")
    scores = sorted(normal_scores)
    n = len(scores)
    if n < min_normal_support:
        raise ValueError("insufficient Normal Validation support for threshold")
    if not all(isfinite(score) for score in scores):
        raise ValueError("Normal Validation scores must be finite")
    threshold = next(score for i, score in enumerate(scores)
                     if (n - i - 1) / n <= target_fpr)
    fp = sum(score > threshold for score in scores)
    interval = binomtest(fp, n).proportion_ci(confidence_level=0.95, method="exact")
    return {
        "threshold": threshold, "comparison": ">",
        "policy": "smallest_observed_normal_validation_score_meeting_target",
        "target_fpr": target_fpr, "minimum_normal_support": min_normal_support,
        "normal_support": n, "normal_false_positives": fp,
        "empirical_fpr": fp / n,
        "normal_fpr_descriptive_interval_95": [interval.low, interval.high],
    }


def _distribution(scores):
    return {"count": len(scores), "min": min(scores, default=None),
            "max": max(scores, default=None), "mean": sum(scores) / len(scores) if scores else None}


def evaluate_anomaly(*, labels, scores, normal_label, threshold):
    scores = tuple(scores)
    if not isfinite(threshold):
        raise ValueError("anomaly threshold must be finite")
    return binary_detection_metrics(
        labels=labels, scores=scores, normal_label=normal_label,
        decisions=tuple(score > threshold for score in scores),
    )


def binary_detection_metrics(*, labels, scores, normal_label, decisions):
    """Evaluate binary decisions with independent continuous ranking scores."""
    scores = tuple(scores)
    labels = tuple(labels)
    decisions = tuple(decisions)
    if not labels or len(labels) != len(scores) or len(labels) != len(decisions):
        raise ValueError("expected one score and decision per nonempty Validation label sequence")
    if not all(isfinite(score) for score in scores):
        raise ValueError("scores must be finite")
    if any(type(decision) is not bool for decision in decisions):
        raise ValueError("binary decisions must be booleans")
    truth = [label != normal_label for label in labels]
    normal = [score for attack, score in zip(truth, scores, strict=True) if not attack]
    attacks = [score for attack, score in zip(truth, scores, strict=True) if attack]
    pairs = tuple(zip(truth, decisions, strict=True))
    fp = sum(decision and not attack for attack, decision in pairs)
    tp = sum(decision and attack for attack, decision in pairs)
    tn, fn = len(normal) - fp, len(attacks) - tp
    both = bool(normal and attacks)
    return {
        "confusion_order": ["Normal", "Anomaly"],
        "confusion_matrix": [[tn, fp], [fn, tp]],
        "precision": tp / (tp + fp) if tp + fp else None,
        "recall": tp / len(attacks) if attacks else None,
        "f1": 2 * tp / (2 * tp + fp + fn) if attacks else None,
        "fpr": fp / len(normal) if normal else None,
        "fnr": fn / len(attacks) if attacks else None,
        "roc_auc": float(roc_auc_score(truth, scores)) if both else None,
        "average_precision": float(average_precision_score(truth, scores)) if both else None,
        "missing_validation_groups": [group for group, rows in
                                      (("Normal", normal), ("Attack", attacks)) if not rows],
        "score_distribution": {"normal": _distribution(normal), "attack": _distribution(attacks)},
    }
