# Lecture 3: Model Evaluation and Data Splits

Welcome to Week 3 of Applied Machine Learning. Today, we examine how to reliably measure our models' performance. A brilliant algorithm is useless if we cannot accurately evaluate how it generalizes to unseen data.

## The Core Data Splits

To build robust machine learning systems, we partition our available data into distinct subsets. Each split serves a specific purpose in the pipeline:

*   **Training Set:** The largest portion of the data, utilized directly by the learning algorithm to fit model parameters and learn underlying patterns.
*   **Validation Set (Development Set):** Used iteratively during the development phase. We evaluate different model architectures, feature sets, and hyperparameters on this split to guide our design choices.
*   **Test Set:** An independent sample held out strictly for final performance estimation. 

## The Golden Rule of the Test Set

The most critical principle in machine learning evaluation is protecting the integrity of your evaluation metrics against data leakage. **The test set is used only once, at the very end, never to tune hyperparameters.** 

If you use your test set to guide model selection, adjust thresholds, or tweak hyperparameters based on its performance, you invalidate its purpose. You are effectively training on the test data, which leads to overly optimistic performance estimates and models that fail catastrophically in production.

---

### Lecture 3 Checklist

* [ ] I understand the distinct roles of the training, validation, and test sets.
* [ ] I ensure that hyperparameter tuning and model selection are performed using only the training and validation data (or cross-validation).
* [ ] I keep the test set locked away and untouched until all model decisions are finalized.
* [ ] I run my final trained model on the test set exactly once to report its true generalization error.
