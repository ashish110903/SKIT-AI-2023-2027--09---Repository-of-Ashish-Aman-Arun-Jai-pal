import numpy as np


def compute_correlation_matrix(matrix: list) -> list:
    """Pearson correlation between columns. Each inner list is one variable."""
    return np.corrcoef(np.asarray(matrix, dtype=float)).tolist()
