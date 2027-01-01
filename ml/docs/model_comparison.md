# Model comparison

**These results come from simulated data. They do not show how well the system predicts real cloudbursts.**

Reproduce with `python -m ml.training.train_model` (seed 7, 600 six-hour episodes). Full output: `ml/evaluation/synthetic_results.json`.

| Model | Precision | Recall | F1 | ROC AUC | Events detected | Detected before onset | Quiet periods with a false alarm |
|---|---|---|---|---|---|---|---|
| Rule-based | 0.318 | 0.176 | 0.227 | - | 7 of 12 | 1 | 8 of 108 |
| Logistic regression (exported) | 0.23 | 0.672 | 0.343 | 0.95 | 12 of 12 | 12 | 36 of 108 |
| Random forest | 0.75 | 0.555 | 0.638 | 0.935 | 12 of 12 | 12 | 14 of 108 |

- Episodes are split 60/20/20 into training, validation and test sets. Thresholds are chosen on the validation set.
- A positive row is within 30 minutes before, or 15 minutes after, the start of a simulated cloudburst (100 mm in one hour).
- The test set has only 12 cloudburst events, so event results are uncertain.
- ROC AUC looks high because only 1.6% of rows are positive. Precision and false alarms are more useful here.
- The logistic model is exported because it runs without extra packages. The random forest scored better, and is a candidate for later work.

Earlier versions of this file listed F1 = 0.94 and AUC = 0.942. No dataset or code in the repository produced those numbers, so they were replaced.
