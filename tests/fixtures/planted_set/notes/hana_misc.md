# INFO 5368: Applied Machine Learning - Exam Review & Cheat Sheet

## Core Formulas to Memorize

*   **Logistic Regression Hypothesis:** $h_\theta(x) = \sigma(\theta^T x) = \frac{1}{1 + e^{-\theta^T x}}$
*   **Binary Cross-Entropy Loss:** $J(\theta) = -\frac{1}{m} \sum \left[ y^{(i)} \log(h_\theta(x^{(i)})) + (1-y^{(i)}) \log(1 - h_\theta(x^{(i)})) \right]$
*   **Ridge Regularization ($L2$):** $\text{Loss} = \text{MSE} + \alpha \sum \theta_j^2$
*   **Lasso Regularization ($L1$):** $\text{Loss} = \text{MSE} + \alpha \sum |\theta_j|$
*   **Precision & Recall:** $\text{Precision} = \frac{TP}{TP + FP}$, $\quad \text{Recall} = \frac{TP}{TP + FN}$

---

## Quick Code Snippets

### 1. Train-Test Split with Scaling
Always scale *after* splitting to avoid data leakage!

```python
from sklearn.model_selection import train_test_split
from sklearn.preprocessing import StandardScaler

X_train, X_test, y_train, y_test = train_test_split(
    X, y, test_size=0.2, random_state=42
)

scaler = StandardScaler()
X_train_scaled = scaler.fit_transform(X_train)  # fit on train only!
X_test_scaled = scaler.transform(X_test)  # transform test
```

### 2. Hyperparameter Tuning (GridSearchCV)
Remember: cross-validation prevents overfitting on validation set.

```python
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import GridSearchCV

param_grid = {
    "n_estimators": [50, 100, 200],
    "max_depth": [None, 10, 20],
}

rf = RandomForestClassifier(random_state=42)
grid_search = GridSearchCV(
    estimator=rf, param_grid=param_grid, cv=5, scoring="roc_auc"
)
grid_search.fit(X_train_scaled, y_train)

print("Best params:", grid_search.best_params_)
```

### 3. Custom Evaluation Metrics
For imbalanced datasets, accuracy lies. Check ROC-AUC and F1.

```python
from sklearn.metrics import classification_report, roc_auc_score

y_pred = grid_search.predict(X_test_scaled)
y_prob = grid_search.predict_proba(X_test_scaled)[:, 1]

print(classification_report(y_test, y_pred))
print("ROC-AUC:", roc_auc_score(y_test, y_prob))
```

---

## Exam Tips
*   **$L1$ vs $L2$:** $L1$ (Lasso) drives coefficients to exactly zero (feature selection). $L2$ (Ridge) shrinks them close to zero.
*   **Bias-Variance Tradeoff:** High bias = underfitting (too simple). High variance = overfitting (too complex, add regularization or more data).
*   Check pipeline steps carefully—if dimensions mismatch, check shape with `.shape`.
