# Lecture 10: Clustering with k-means

## k-means Clustering

Imagine you're running a giant pizza delivery chain across a messy city. You have $k$ delivery hubs to open, and you want to place them so every customer's house is as close as possible to their nearest hub. You start by guessing $k$ random locations. Then, every customer orders from the closest hub. Once you see who is ordering from where, you slide each hub to the exact geographic center (mean) of its customers' houses. You repeat this sliding-and-assigning process until the hubs stop moving. 

Formally, k-means is an unsupervised learning algorithm that partitions an unlabelled dataset into $k$ distinct, non-overlapping clusters. It works by iteratively minimizing the within-cluster variance—specifically, the sum of squared distances from each data point to its assigned cluster centroid. The algorithm alternates between two steps: an *assignment step* (assigning each point to the nearest centroid) and an *update step* (recalculating the centroids as the mean of all points assigned to that cluster).

## Initialization

Think of trying to untangle a knot of Christmas lights in the dark. If you just grab two random spots and pull, you might make the knot worse or take forever to untangle. But if you carefully pick your first grab point, and then deliberately reach for a spot as far away as possible from the first, you can pull the mess apart much faster.

Formally, the standard random initialization of k-means is sensitive to where the centroids start, often leading to poor local optima. To fix this, we use smarter starting strategies. Specifically, scikit-learn KMeans uses k-means++ initialization by default, which spreads out the initial centroids by choosing subsequent centers with a probability proportional to their squared distance from existing centroids. This clever trick ensures a much faster convergence and avoids getting stuck in terrible groupings.
