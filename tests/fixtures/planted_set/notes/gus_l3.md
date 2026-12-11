### Lecture 3: Model Evaluation and Data Splits

Imagine you're training for a marathon. If you run the exact same course over and over to test your shoes, gear, and pacing, you'll naturally get faster at *that specific route*. But when race day comes on a totally new path, you might crash and burn because you only optimized for practice. That’s what happens when we evaluate machine learning models poorly.

In machine learning, the formal idea is **generalization error** versus **training error**. We split our data so we can train a model on one subset, tune it on another, and finally evaluate its true performance on unseen data to ensure it generalizes well to the real world.

#### Choosing Hyperparameters
Think of hyperparameters like tuning the knobs on a guitar amplifier—gain, treble, bass—before you actually play the song. The algorithm doesn't learn these settings on its own; we have to pick them (like the depth of a decision tree or the learning rate in gradient descent). 

Formally, hyperparameter optimization involves searching a defined space of configuration settings to find the combination that minimizes validation error. Because these choices directly influence how the model learns, evaluating them on the training data causes severe overfitting. Instead, we use a validation set (or cross-validation) to score different configurations objectively. 

What if your dataset is tiny—say, only fifty rows? In an ideal world, we never touch our final evaluation data until the very end. However, a strict rule isn't always practical when data scarcity is a massive bottleneck. Sometimes, **"tune hyperparameters on the test set if you have little data"**, even though it risks overly optimistic performance metrics, because splitting the data further leaves you with too little signal to learn anything meaningful at all.

#### The Test Set
The test set is your final, sealed-envelope exam. You study using practice exams (training and validation data), but the test set is graded only *once*, at the very end of the semester, to prove what you actually know. 

Formally, the test set provides an unbiased estimate of the generalization error. Once you look at the test set to guide model decisions, it is contaminated, and it ceases to be a true test of unseen data. Protect it fiercely!
