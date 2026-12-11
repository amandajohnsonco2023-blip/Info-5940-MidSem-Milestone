# Lecture 10: Clustering with k-means - Elbow Method & Choosing $k$

### Key Concepts

* **Unsupervised Learning:** Grouping unlabeled data points into $k$ distinct clusters based on feature similarity.
* **Inertia (Within-Cluster Sum of Squares - WCSS):** The sum of squared distances from each data point to its assigned cluster centroid. Lower inertia means tighter, denser clusters.

### Objective Function
To minimize inertia ($J$) across all $k$ clusters and $n$ data points:

$$J = \sum_{i=1}^{k} \sum_{x \in S_i} ||x - \mu_i||^2$$

Where $S_i$ is the set of points in cluster $i$, and $\mu_i$ is the centroid of cluster $i$.

### Choosing $k$ & The Elbow Method

* **The Problem:** $k$ is a hyperparameter and must be specified beforehand. We cannot use standard validation metrics because there are no true labels.
* **The Elbow Method (Heuristic):**
  1. Run $k$-means for a range of $k$ values (e.g., $1$ to $10$).
  2. Calculate inertia for each $k$.
  3. Plot $k$ (x-axis) vs. Inertia (y-axis).
  4. Look for the "elbow point"—the value of $k$ where the rate of decrease sharply shifts. Adding more clusters beyond this point yields diminishing returns in variance reduction.

* **Limitations:** The "elbow" is often subjective and ambiguous in real-world noisy datasets. Always combine with domain knowledge or evaluate using silhouette scores.
