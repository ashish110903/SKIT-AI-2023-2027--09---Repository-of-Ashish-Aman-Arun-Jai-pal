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

## Cross-validation

Every episode is tested once by a model that never saw it, which gives 62 events instead of 12.

| Model | Precision | Recall | F1 (range over 5 folds) | Events detected | Quiet periods with a false alarm |
|---|---|---|---|---|---|
| Rule-based | 0.225 | 0.208 | 0.216 | 43 of 62 | 65 of 538 |
| Logistic regression | 0.20 | 0.691 | 0.31 (0.24 to 0.40) | 62 of 62 | 205 of 538 |
| Random forest | 0.594 | 0.558 | 0.576 (0.52 to 0.61) | 61 of 62 | 128 of 538 |

The single test split above was slightly too favourable. Use these figures instead.

## Sensor and radio faults

`python -m ml.evaluation.robustness` replays 300 new simulated episodes (41 events) through the run-time code. An event counts as detected from 30 minutes before to 15 minutes after its start. False alarms cover about 1,800 station hours.

| Condition | Rules: detected | Rules: false alarms | Model: detected | Model: false alarms |
|---|---|---|---|---|
| Normal | 34 of 41 | 24 | 41 of 41 | 119 |
| 30% of packets lost | 30 | 43 | 41 | 122 |
| Pressure noise of 1 hPa | 35 | 56 | 41 | 520 |
| Rain gauge half blocked | 10 | 10 | 41 | 87 |
| Pressure sensor failed | 33 | 2 | 0 | 0 |

- This test found that the rules detected 0 of 41 events when the pressure sensor failed, and 20 of 41 normally. A 15-minute heavy-rain rule (100 mm/h, as in the backend) was added.
- A half-blocked gauge is the most serious fault for the rules. Clean the gauge often.
- The model needs pressure data and is very sensitive to pressure noise.

Earlier versions of this file listed F1 = 0.94 and AUC = 0.942. No dataset or code in the repository produced those numbers, so they were replaced.
