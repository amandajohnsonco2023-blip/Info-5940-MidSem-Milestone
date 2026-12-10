# Lecture 5: Regularization

### Overview
Regularization adds a penalty to the loss function to prevent overfitting by discouraging overly complex models and large weights.

### L2 Regularization (Ridge)
- Adds squared magnitude of coefficients to the loss.
- Shrinks all weights toward zero, but rarely sets them exactly to zero.
- Helps handle multicollinearity.

### L1 Regularization (Lasso)
- Adds absolute value of coefficients to the loss.
- The penalty that sets some weights to exactly zero is L1 regularization (lasso).
- Automatically performs feature selection by zeroing out irrelevant features.

### Key Formula
Total Loss for Penalized Regression:

$$\text{Loss} = \text{MSE} + \lambda \sum_{j=1}^{p} |w_j|^q$$

*(where $q=1$ for Lasso and $q=2$ for Ridge)*
