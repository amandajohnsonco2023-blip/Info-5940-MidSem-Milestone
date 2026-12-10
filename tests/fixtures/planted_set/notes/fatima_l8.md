# Lecture 8: Feature Engineering
**Course:** INFO 5368 (Fall 2026)  
**Date:** October 13, 2026  

## 1. Feature Scaling
* **Why we need it:** Algorithms based on distance (KNN, SVMs) and gradient descent (Neural Networks, Logistic Regression) are heavily influenced by the magnitude of features. Unscaled data causes features with large ranges to dominate the objective function.
* **Standardization (Z-score normalization):** 
  * Centers data around a mean of 0 and a standard deviation of 1.
  * Formula: $x_{new} = \frac{x - \mu}{\sigma}$
  * Best used when data has outliers or is roughly normally distributed.
* **Min-Max Scaling:**
  * Rescales features to a fixed range, typically $[0, 1]$.
  * Formula: $x_{new} = \frac{x - x_{min}}{x_{max} - x_{min}}$
  * Sensitive to outliers; useful for neural networks where bounded inputs are preferred.
* **Crucial Rule:** Always fit the scaler *only* on the training data, then transform both training and validation/test sets to prevent data leakage.

## 2. One-Hot Encoding (OHE)
* **Handling Categorical Data:** Most machine learning models require numerical inputs, so categorical variables must be converted.
* **Mechanism:** Converts a categorical feature with $k$ unique values into $k$ binary columns (0 or 1).
* **The Dummy Variable Trap:** 
  * Occurs when features are fully collinear (knowing the value of $k-1$ columns predicts the last one).
  * Can cause issues for linear models; fix by dropping one category (`drop='first'` in scikit-learn).
* **Handling Unseen Categories:** Need to handle categories in the test set that weren't present during training by ignoring them or assigning them to a default "unknown" bucket.

## Summary
Feature engineering directly impacts model convergence and performance. Scaling prevents large numerical ranges from dominating distance-based algorithms, while one-hot encoding translates categorical variables into a usable numerical format. Proper pipeline implementation—especially fitting transformers strictly on training sets—is essential to avoid data leakage and ensure reliable evaluation.
