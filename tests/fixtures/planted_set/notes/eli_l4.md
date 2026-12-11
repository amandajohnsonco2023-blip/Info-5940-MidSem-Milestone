# Lecture 4: Logistic Regression
*Date: Sept 24, 2026*
*Course: INFO 5368 - Applied ML*

Today we started classification instead of regression. Wait, logistic regression is actually for classification!! [Prof kept emphasizing this, sounds like a classic midterm trap]. 

## Sigmoid Function
Linear regression outputs continuous values from $-\infty$ to $\infty$. But for binary classification we need probabilities between 0 and 1. 

Enter the **sigmoid function**:
$$\sigma(z) = \frac{1}{1 + e^{-z}}$$

Where $z = w^T x + b$. 
* As $z \to \infty$, $\sigma(z) \to 1$.
* As $z \to -\infty$, $\sigma(z) \to 0$.
* If $z = 0$, $\sigma(z) = 0.5$ (decision boundary threshold usually sits here).

[Note to self: review eulers number rules later, why does this thing always pop up??]

## Log Loss (Binary Cross-Entropy)
Why can't we use MSE (Mean Squared Error) here like we did last week? Because sigmoid makes the cost function non-convex. Gradient descent would get stuck in local minima. [Need to check slide 14 for the graph of this].

Instead, we use **Log Loss** (or Binary Cross-Entropy):
$$L(y, \hat{y}) = -[y \log(\hat{y}) + (1 - y) log(1 - \hat{y})]$$

* If true label $y = 1$ and our prediction $\hat{y} = 1$, loss is $-\log(1) = 0$. Good!
* If $y = 1$ but prediction $\hat{y} = 0$ (totally wrong), loss is $-\log(0) \to \infty$. Massive penalty! [This makes sense—punishes confident wrong answers hard].

To get the total cost over the whole dataset, we average the log loss across all $m$ samples:
$$J(w, b) = -\frac{1}{m} \sum_{i=1}^{m} [y^{(i)} \log(\hat{y}^{(i)}) + (1 - y^{(i)}) \log(1 - \hat{y}^{(i)})]$$

Next class: implementing this in scikit-learn and coding gradient descent from scratch. Better finish the math homework before then.
