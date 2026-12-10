Q: What is a decision tree in machine learning?
A: A non-parametric supervised learning method used for classification and regression that splits data into branches based on feature thresholds to predict a target variable.

Q: How does a decision tree decide where to make a split?
A: It evaluates features using criteria like Gini impurity or information gain (entropy) to find the split that results in the purest child nodes.

Q: What is the purpose of setting a maximum depth in a decision tree?
A: It acts as a regularization technique to prevent overfitting by stopping the tree from growing past a certain number of levels.

Q: What happens if a decision tree has no limit on its depth?
A: It can keep splitting until every leaf node is pure or contains only one sample, leading to overfitting and poor generalization on unseen data.

Q: What specific hyperparameter setting did we use for the tree in today's coding exercise?
A: In the lab the decision tree used a max depth of 10.

Q: How do Random Forests improve upon single decision trees?
A: They build an ensemble of multiple decision trees using bootstrapped subsets of the data and random subsets of features, then average their predictions (or take a majority vote) to reduce variance and improve accuracy.
