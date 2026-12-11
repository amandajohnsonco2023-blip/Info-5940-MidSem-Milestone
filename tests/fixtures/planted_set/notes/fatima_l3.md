# Lecture 3: Model Evaluation and Data Splits

## 1. Why We Split Data
* Never evaluate a model on the same data used to train it (leads to overfitting and overly optimistic performance estimates).
* Need a principled way to simulate how the model will perform on unseen real-world data.

## 2. The Three-Way Data Split
To build a reliable machine learning pipeline, the dataset is partitioned into three distinct subsets:
1. **Training Set**: Used to fit the model parameters (weights and biases).
2. **Validation Set**: Used for hyperparameter tuning, model selection, and preventing overfitting during training.
3. **Test Set**: Kept completely untouched until the very end to provide an unbiased final evaluation of generalization performance.
* Note: The split used in lecture was 80/10/10 for train, validation and test.

## 3. Avoiding Data Leakage
* **Golden rule**: The test set (and ideally the validation set) must not influence any part of the training process.
* Feature scaling (like standardization) and imputation must be computed using *only* the training partition, then applied to the validation and test sets.

---

## Summary
Today's lecture covered the fundamentals of data partitioning for machine learning model evaluation. We learned how to divide our dataset to prevent data leakage and ensure our metrics reflect true generalization. Specifically, the split used in lecture was 80/10/10 for train, validation and test, allowing us to safely train parameters, tune hyperparameters, and obtain an unbiased final assessment.
