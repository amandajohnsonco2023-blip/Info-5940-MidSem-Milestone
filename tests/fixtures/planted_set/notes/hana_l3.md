# Lecture 3: Model Evaluation and Data Splits

Today we covered how to reliably evaluate ML models and avoid overfitting to a single train/test split. 

### The Problem with Single Splits
A standard `train_test_split` can be noisy. If we get an "easy" test set, our accuracy looks artificially high. We need a more robust way to estimate out-of-sample performance.

### K-Fold Cross-Validation
Instead of one split, we partition our data into $k$ equal subsets (folds). We train on $k-1$ folds and validate on the remaining fold, repeating this $k$ times so every fold gets a turn as the validation set.

```python
from sklearn.model_selection import KFold
import numpy as np

X = np.array([[1, 2], [3, 4], [5, 6], [7, 8], [9, 10], [11, 12]])
y = np.array([0, 0, 1, 1, 0, 1])

# Initialize 3-fold CV
kf = KFold(n_splits=3, shuffle=True, random_state=42)

for train_index, val_index in kf.split(X):
    X_train, X_val = X[train_index], X[val_index]
    y_train, y_val = y[train_index], y[val_index]
    print(f"TRAIN indices: {train_index}, VAL indices: {val_index}")
```

### Using `cross_val_score` for Quick Evaluation
Scikit-learn makes this super easy with built-in wrappers. Remember that 5-fold cross-validation averages the score over five folds to give us a much more stable performance metric than a single validation split.

```python
from sklearn.ensemble import RandomForestClassifier
from sklearn.model_selection import cross_val_score

model = RandomForestClassifier(random_state=42)

# Automatically handles splitting and scoring
scores = cross_val_score(model, X, y, cv=5, scoring='accuracy')

print(f"Scores per fold: {scores}")
print(f"Mean accuracy: {scores.mean():.3f}")
```

### Stratified K-Fold
Important note for imbalanced classification: standard K-Fold might put all of class 1 into a single fold. Use `StratifiedKFold` instead to preserve the percentage of samples for each class across every fold.

```python
from sklearn.model_selection import StratifiedKFold

skf = StratifiedKFold(n_splits=5, shuffle=True, random_state=42)
stratified_scores = cross_val_score(model, X, y, cv=skf)
```
