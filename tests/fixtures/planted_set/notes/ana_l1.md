# Lect 1: Intro & ML Workflow (INFO 5368)

## Admin / Logistics
- Prof: Dr. Smith | TA: Jane Doe
- HW1 out Thurs, due in 2 wks. Use Canvas/GitHub.
- Office hrs: T/Th 3-4pm.

---

## What is ML?
- Data + Algorithms $\rightarrow$ Predictions / Insights w/o explicit programming.
- Diff vs classical stats: ML focus = predictive accuracy $\ge$ p-val / inference.

---

## The ML Pipeline / Workflow
1. **Data Collection**: get raw data (SQL, APIs, CSV). garbage in $\rightarrow$ garbage out.
2. **Preprocessing / Cleaning**: handle nulls, scaling, encodings (one-hot), train/test split (e.g., 80/20).
3. **Model Selection**: choose algorithm based on task (clf vs reg).
4. **Training (Fitting)**: model learns patterns from $X_{train}, y_{train}$.
5. **Evaluation**: test on unseen data ($X_{test}$) using metrics (MSE, F1, Accuracy).
6. **Deployment / Monitoring**: push to prod, watch for drift.

---

## Supervised vs Unsupervised Learning

### 1. Supervised Learning
- Def: data has labels ($y$). Goal: learn mapping $f: X \rightarrow y$.
- **Regression**: predict continuous target ($y \in \mathbb{R}$).
  - Ex: house prices, temp forecasting.
  - Metrics: MSE, RMSE, MAE.
- **Classification**: predict discrete class/category ($y \in \{0, 1, \dots, k\}$).
  - Ex: spam filter (0/1), image recognition (dog/cat).
  - Metrics: Accuracy, Precision, Recall, ROC-AUC.

### 2. Unsupervised Learning
- Def: data is **unlabeled** ($X$ only, no $y$). Goal: find hidden structure/patterns.
- **Clustering**: group similar data points.
  - Ex: customer segmentation, anomaly detection.
  - Algos: K-Means, DBSCAN, Hierarchical.
- **Dimensionality Reduction**: compress $X$ w/o losing key info.
  - Ex: visualization, noise reduction, prep for downstream models.
  - Algos: PCA, t-SNE.

---

## Quick Comparison
- Sup $\rightarrow$ $y$ provided, feedback loop immediate (loss calc).
- Unsup $\rightarrow$ no $y$, exploratory, harder to evaluate objectively.

*(Next class: Linear Regression deep dive & gradient descent math—review calculus chain rule!)*
