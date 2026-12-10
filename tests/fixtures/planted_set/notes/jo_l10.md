Hey everyone, here is the rundown from Tuesday's lecture on clustering. Since k-means is super straightforward, Prof kept it pretty intuitive, but definitely make sure you know the exact steps for the exam. 

### The Big Idea
Clustering is just unsupervised learning where we group unlabelled data points together based on similarity. K-means tries to partition $N$ samples into $K$ distinct clusters where each point belongs to the cluster with the nearest mean (centroid). 

### How K-Means Works (The Algorithm Steps)
Remember, we have to pick $K$ beforehand! Here is the loop it runs:

1. **Initialization:** Randomly pick $K$ data points to act as our initial cluster centroids. (Prof mentioned random initialization can be risky, which is why we usually use k-means++ in practice, but the core algorithm starts here).
2. **Assignment Step:** Calculate the Euclidean distance from every data point to all $K$ centroids. Assign each point to its closest centroid. Boom, we get $K$ clusters.
3. **Update Step:** Recalculate the centroids. Take the mean of all data points currently assigned to each cluster and move the centroid to that new mean position.
4. **Repeat:** Go back to step 2 and repeat until convergence.

### Convergence: When does it stop?
How do we know when the algorithm is done? Convergence happens when:
* The assignments stop changing (points don't jump to new clusters anymore).
* The centroids stop moving (their coordinates stay basically the same between iterations).

Mathematically, k-means is guaranteed to converge because it’s trying to minimize the Within-Cluster Sum of Squares (WCSS)—aka inertia. Every iteration either decreases the inertia or keeps it the same. *Warning though:* It only guarantees convergence to a **local minimum**, not necessarily the global minimum. That's why running it multiple times with different random starts (`n_init` in scikit-learn) is super important!

That's pretty much it for the core mechanics. Next class we're talking about how to actually choose $K$ using the elbow method, so review this before then!
