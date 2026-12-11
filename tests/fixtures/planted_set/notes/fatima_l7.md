# Lecture 7: Decision Trees and Random Forests

## 1. Limitations of Single Decision Trees
* High variance: Small changes in the training data can completely change the tree structure.
* Prone to overfitting, especially when trees are allowed to grow deep without pruning.

## 2. Bagging (Bootstrap Aggregating)
* **Concept:** An ensemble method designed to reduce the variance of unstable models like decision trees.
* **Bootstrap Sampling:** Create $B$ different training sets of size $N$ by sampling *with replacement* from the original dataset of size $N$.
* **Aggregation:** 
  * Train a separate, unpruned decision tree on each bootstrap sample.
  * Combine predictions via majority vote (for classification) or averaging (for regression).
* Out-of-Bag (OOB) error: Data points not included in a specific bootstrap sample can be used to estimate validation error without cross-validation.

## 3. Random Forests
* An extension of bagging that further decorrelates the individual trees.
* **Algorithm:**
  1. Draw a bootstrap sample.
  2. Grow a decision tree. At *each node*, instead of considering all features, randomly select a subset of features $m \approx \sqrt{p}$ (where $p$ is total features).
  3. Choose the best split from only that restricted subset.
  4. Repeat until the forest of $B$ trees is built.
* **Why it works:** Random feature selection stops strong predictors from dominating every tree, forcing the ensemble to find patterns across different feature combinations and further reducing tree correlation.

## Summary
Random forests improve upon individual decision trees by combining bagging and random feature selection. Bagging uses bootstrap samples to reduce variance through averaging/majority voting, while forcing a random subset of features at each tree split decorrelates the individual models. This makes random forests robust, resistant to overfitting, and high-performing out-of-the-box.
