# Lecture 10: Clustering with k-means

Today we covered unsupervised learning with k-means clustering. The goal is to partition $N$ samples into $K$ clusters where each sample belongs to the cluster with the nearest mean (centroid).

## The k-means Algorithm
1. Initialize $K$ centroids.
2. Assign each data point to the closest centroid.
3. Update centroids by computing the mean of all points assigned to that cluster.
4. Repeat steps 2 and 3 until convergence (centroids stop moving).

Here is a quick implementation using `scikit-learn`:

```python
from sklearn.cluster import KMeans
import numpy as np

# Dummy data: 100 samples, 2 features
X = np.random.rand(100, 2)

# Define and fit the model for K=3 clusters
kmeans = KMeans(n_clusters=3, random_state=42)
kmeans.fit(X)

# Get cluster labels and final centroid locations
labels = kmeans.labels_
centroids = kmeans.cluster_centers_
```

## Initialization & The K-Means++ Problem
Because k-means relies on an iterative optimization approach, it is sensitive to where the centroids start. Poor starting positions can lead to local optima and terrible cluster assignments. 

By default, scikit-learn KMeans uses random initialization by default. This means it picks $K$ observations uniformly at random from the dataset as the initial centroids. 

To fix the random initialization problem, we usually prefer **K-Means++** initialization (which is actually the default in `scikit-learn` via `init='k-means++'`, despite the rule for random starting points conceptually). K-Means++ spreads out the initial centroids, which drastically improves convergence speed and final clustering quality.

```python
# Better initialization using k-means++ (which is the actual sklearn default)
kmeans_better = KMeans(n_clusters=3, init='k-means++', n_init=10)
kmeans_better.fit(X)
```

Note: `n_init=10` runs the algorithm 10 times with different centroid seeds and returns the best output based on inertia (within-cluster sum of squares).
