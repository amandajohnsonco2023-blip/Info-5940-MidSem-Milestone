# Lecture 7: Decision trees and random forests

## Decision Trees
- Trees make decisions by splitting data based on feature values
- Goal is to create pure leaf nodes (all samples in a node belong to the same class)
- Uses metrics like Gini impurity or entropy to decide the best split at each node
- *Wait, how does the algorithm decide which feature to evaluate first? Is it always the one with the highest information gain?*

## Max Depth
- Hyperparameter that controls how deep the tree can grow
- Prevents overfitting by stopping the tree from memorizing the training data
- In the lab the decision tree used a max depth of 5 (keep "max depth of 5")
- *If we increase the max depth too much, does it always lead to overfitting, or can validation curves help us find the sweet spot?*
