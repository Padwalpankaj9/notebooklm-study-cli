# Lecture 2. Evaluation, Metrics, and Common Mistakes

This lecture explains how to judge whether a machine learning model is actually
useful. The right metric depends on the task. For regression, common metrics
include mean squared error and mean absolute error. For classification, common
metrics include accuracy, precision, recall, and F1 score.

Accuracy is easy to understand, but it can be misleading when classes are
imbalanced. Imagine a disease detector where only 1 percent of patients are
positive. A model that predicts everyone as negative is 99 percent accurate,
but it is useless in practice. In such cases, precision and recall are more
informative.

Precision asks: of the items predicted positive, how many were truly positive.
Recall asks: of all truly positive items, how many did the model catch. F1
score balances both. If the cost of missing a positive case is high, recall
usually matters more. If the cost of false alarms is high, precision matters
more.

Cross-validation improves stability when data is limited. Instead of relying on
one split, we train and evaluate across multiple folds. This reduces the chance
that one lucky or unlucky split drives the conclusion.

There are several common mistakes. Data leakage is one of the worst. Leakage
happens when information from the future or from the target sneaks into the
features. Another common mistake is optimizing for the wrong metric. A model
can look strong on a technical score and still fail business goals.

Practical checklist:

1. Match the metric to the decision you actually care about.
2. Inspect class balance before trusting accuracy.
3. Keep preprocessing inside the training pipeline to avoid leakage.
4. Compare against a simple baseline before celebrating a complex model.
5. Explain results in plain language, not just with formulas.
