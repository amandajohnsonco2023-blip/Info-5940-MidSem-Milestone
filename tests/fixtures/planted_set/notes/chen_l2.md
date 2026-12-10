# Lecture 2: Linear regression and gradient descent

## Linear Regression Model
- Goal: predict continuous target $y$ from features $x$.
- Equation: $\hat{y} = w_0 + w_1x_1 + \dots + w_dx_d = w^T x$
- *Wait, is $w_0$ always the bias term? How do we handle it matrix-wise without writing it out separately? (Assume we append a column of 1s to $X$).*

## Least Squares (OLS)
- Measure error using Residual Sum of Squares (RSS) or Mean Squared Error (MSE).
- Cost function: $J(w) = \frac{1}{2m} \sum_{i=1}^{m} (h_w(x^{(i)}) - y^{(i)})^2$
- *Why divide by $2m$ instead of just $m$? Makes the derivative cleaner when we take the gradient.*
- Geometrically, we are minimizing the vertical distance between the data points and the hyperplane.

## The Normal Equation
- Analytical solution to find $w$ directly without iterating.
- Derivation: Set gradient of $J(w)$ to zero: $\nabla_w J(w) = 0$
- Resulting formula: $w = (X^T X)^{-1} X^T y$
- *What happens if $X^T X$ is not invertible? (Collinearity, redundant features, or when $m < n$). In that case, we need regularization (Ridge) or pseudo-inverse.*
- Computational complexity: Matrix inversion $(X^T X)^{-1}$ takes $O(n^3)$ time where $n$ is the number of features. *So Normal Equation is great for small datasets, but what if $n = 100,000$? We'll need Gradient Descent instead.*
