# AML Glossary Notes

* **Supervised Learning**: Training on labeled data $(x, y)$. Goal is mapping inputs to known outputs.
* **Unsupervised Learning**: Training on unlabeled data $x$. Goal is finding hidden structures or patterns.
* **Features ($X$)**: The independent variables or input attributes used for prediction.
* **Labels ($Y$)**: The dependent variable, target, or ground truth we want to predict.
* **Overfitting**: When a model learns the training data *too well*, including noise, leading to poor generalization on unseen data.
* **Underfitting**: When a model is too simple to capture the underlying patterns in both training and testing data.
* **Hyperparameters**: Configuration settings external to the model (e.g., learning rate, tree depth) set before training begins.
* **Loss Function**: A metric that measures the error for a single data point during training.
* **Regularization**: A technique that adds a penalty to the loss function to prevent complexity and reduce overfitting.

$$\mathcal{L}_{total} = \text{Loss}(y, \hat{y}) + \lambda \sum_{j} w_j^2$$
