# INFO 5368 Lecture 2 Notes: Linear Regression and Gradient Descent

What is the main goal of linear regression?
To model the relationship between a dependent continuous variable $y$ and one or more independent features $x$ by fitting a linear equation to observed data.

What is the loss function typically used in linear regression?
Mean Squared Error (MSE), also known as the residual sum of squares divided by $n$.

Why do we use MSE instead of Mean Absolute Error (MAE) for standard linear regression?
MSE is differentiable everywhere, making it mathematically easier to optimize using calculus and gradient-based methods.

What is gradient descent?
An iterative optimization algorithm used to find the minimum of a function (in this case, the loss function) by taking steps proportional to the negative of the gradient.

How does the learning rate ($\alpha$) affect gradient descent?
It determines the size of the steps we take down the gradient. If $\alpha$ is too large, the algorithm might overshoot and diverge; if it is too small, convergence will take too long.

What is the update rule for weights in gradient descent?
$w := w - \alpha \frac{\partial L}{\partial w}$, where $L$ is the loss function.

What is the difference between Batch Gradient Descent and Stochastic Gradient Descent (SGD)?
Batch gradient descent uses the entire dataset to compute the gradient at each step, while SGD computes the gradient using only a single randomly chosen sample.

What does convergence mean in the context of gradient descent?
It is the point at which the algorithm has reached the minimum of the loss function, meaning further iterations yield negligible changes in the model parameters and loss value.

How can we empirically check if gradient descent has converged?
By plotting the loss function value over iterations (a learning curve); if the curve flattens out and the decrease in loss falls below a small threshold ($\epsilon$), convergence is achieved.
