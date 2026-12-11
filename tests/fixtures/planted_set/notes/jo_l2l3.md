Hey everyone! Here’s my quick recap of the last two lectures for INFO 5368. Definitely want to make sure we’ve got this down before the lab next week.

### Gradient Descent: How the computer actually learns
So, linear regression is pretty chill when we just have a closed-form solution (like ordinary least squares), but what happens when the math gets too messy or our dataset is massive? Enter **gradient descent**. 

Instead of solving it all at once, the model takes tiny steps downhill on the loss surface to find the lowest possible error. 
*   **Learning rate ($\alpha$):** This is super important. If it’s *too big*, our model overshoots and bounces all over the place (divergence). If it’s *too small*, it takes forever to converge. We’re basically trying to Goldilocks it.
*   **Batch vs. Stochastic:** Just remember, batch looks at the whole dataset every step (slow but steady), while SGD looks at one random point at a time (fast, but gets a bit chaotic). 

### Overfitting: When your model tries *too* hard
We spent a good chunk of Lecture 3 talking about how models can be overachievers in a bad way. **Overfitting** happens when our model memorizes the training data—including all the random noise—instead of learning the actual underlying pattern. 

How do we know it's happening? Training error goes way down, but validation error shoots up. It’s like studying past quizzes word-for-word and then bombing the exam because the questions are phrased differently.

### The Fix: Data Splits
To catch overfitting before it ruins our metrics, we can't just train and test on the same data. We talked about splitting our dataset properly:
1.  **Training set:** Where the model learns the weights.
2.  **Validation set:** Used during training to tune hyperparameters and check if we're overfitting.
3.  **Test set:** Locked away until the very end to get an honest evaluation of how the model handles unseen data. 

Let's grab coffee before Thursday and run through some practice problems on this. Hit me up if you want to review the gradient descent math together!
