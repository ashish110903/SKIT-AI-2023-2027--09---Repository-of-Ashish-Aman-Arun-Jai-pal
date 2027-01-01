def calculate_auc(y_true, scores):
    """ROC AUC: the chance that a positive case scores above a negative one (ties count half)."""
    positive = [s for y, s in zip(y_true, scores) if y]
    negative = [s for y, s in zip(y_true, scores) if not y]
    if not positive or not negative:
        raise ValueError("Both classes are needed to calculate AUC.")
    wins = sum((p > n) + 0.5 * (p == n) for p in positive for n in negative)
    return wins / (len(positive) * len(negative))
