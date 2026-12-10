# Lecture 7: Decision trees & random forests - Oct 12

*Prof kept talking way too fast today, need to review the slides later.*

## Splitting criteria
How does a tree decide where to split? It wants to make nodes *purer* (groups that are mostly one class).

### 1. Gini Impurity
Measures how often a randomly chosen element from the set would be incorrectly labeled if it were randomly labeled according to the distribution of labels in the subset.
Formula: 
$$Gini(t) = 1 - \sum_{i=1}^{C} p_i^2$$
where $p_i$ is the probability of class $i$ at node $t$.
- For binary classification, max gini is 0.5 (50/50 split = total mess).
- Min gini is 0 (pure node, all one class).
[Wait, is Gini the default for scikit-learn? Check this.]

### 2. Entropy
Comes from information theory. Measures disorder/uncertainty.
Formula:
$$Entropy(t) = -\sum_{i=1}^{C} p_i \log_2(p_i)$$
- Max entropy is 1 (for binary).
- Min entropy is 0.
- Entropy uses logs so it's slightly more expensive to compute than Gini, but they usually yield almost identical trees in practice.

### Information Gain
We want to maximize **Information Gain** (IG) when we split:
$$IG(D, A) = Entropy(D) - \sum \frac{|D_v|}{|D|} Entropy(D_v)$$
Basically: parent entropy minus the weighted average of child entropies. Bigger IG = better split.

## Random Forests (briefly at the end)
- Ensemble of decision trees (bagging = bootstrap aggregating).
- Each tree gets a random sample of the rows (with replacement) AND a random subset of features at each split (this is what decorrelates the trees!).
- Final prediction = majority vote (classification) or average (regression).
- Much less prone to overfitting than a single massive decision tree. [Need to read chapter 7 in textbook tonight, random forest homework is due next week yikes]
