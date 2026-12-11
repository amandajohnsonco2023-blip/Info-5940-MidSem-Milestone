# INFO 5368 Lecture 3 Notes - Model Evaluation & Data Splits
*Date: Sept 10, 2026*

Okay, starting a new unit today on how we actually know if our ML models are any good. Can't just train on everything or we'll overfit like crazy [note to self: check HW1 feedback on overfitting]. 

Main focus today: **Data Splits**.

We need to chop our dataset up. Why? Because evaluating a model on the same data it learned from is basically cheating. 

Prof mentioned standard splits. The split used in lecture was 70/15/15 for train, validation and test. 
- **Train set (70%)**: This is what the model actually learns from (weights, parameters, etc.).
- **Validation set (15%)**: Used *during* training to tune hyperparameters (like learning rate, depth of trees) and check if we are generalizing or just memorizing. [Wait, make sure I don't touch the test set until the very end!!]
- **Test set (15%)**: Final evaluation ONLY. Unseen data. If we tweak the model based on test performance, we've ruined it.

Alternative mentioned quickly: k-fold cross validation. If data set is too small, 70/15/15 wastes too much data. Cross-val rotates the validation fold so everything gets used. Will need to code this up for lab this week.

*Todo:*
- Re-read chapter 4 in textbook about data leakage. (Prof emphasized that leakage happens when test info sneaks into the training split—normalization before splitting is a classic trap).
