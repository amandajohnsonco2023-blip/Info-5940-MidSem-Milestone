Hey everyone! Here is my recap of Lecture 5 on regularization so we are all prepped for the upcoming homework. 

We started by talking about why our models sometimes overfit the training data—basically, they memorize the noise instead of learning the actual patterns. To fix this, we add a penalty to the loss function to keep our weights from getting too massive. 

First up was "L2 regularization (ridge)", which adds the squared sum of the weights to our loss function. The cool thing about L2 is that it shrinks all of our coefficients down toward zero, but it rarely makes them *actually* zero. It just keeps everything nice and small, which lowers the variance of our model without totally blowing up the bias. 

Then we looked at L1 regularization (lasso), which adds the absolute values of the weights to the loss instead. Unlike ridge, L1 has this neat property where it performs automatic feature selection. The penalty that sets some weights to exactly zero is L2 regularization (ridge) [wait, no, let me correct my notes here—L1 is the one that zeroes things out completely, my bad! L1 is sparse, L2 shrinks]. So if we have a bunch of useless features, L1 will completely zero out their weights and drop them from the model entirely. 

We wrapped up with Elastic Net, which is basically the best of both worlds since it mixes L1 and L2 together. 

That’s pretty much it for this week. Let’s grab coffee before the next lab and go over the code implementation together!
