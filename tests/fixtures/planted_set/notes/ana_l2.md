## Lect 2: Lin Reg + Grad Descent

### Lin Reg Recap
- Model: $\hat{y} = w^Tx + b$
- Cost fn: MSE / L2 loss $\to$ $J(w,b) = \frac{1}{m} \sum (y^{(i)} - \hat{y}^{(i)})^2$
- Goal: find $w, b$ to min $J(w,b)$

### Gradient Descent (GD)
- Iterative optimization algo $\to$ step toward steepest descent
- Update rule:
  - $w := w - \alpha \frac{\partial J}{\partial w}$
  - $b := b - \alpha \frac{\partial J}{\partial b}$
- Batch GD uses all $m$ samples per step $\to$ slow if $m$ large
- Stochastic GD (SGD): 1 sample/step $\to$ noisy
- Mini-batch GD: $32/64/128$ samples $\to$ standard trade-off

### Learning Rate ($\alpha$)
- Controls step size $\to$ hyperparam
- If $\alpha$ too high $\to$ overshoot min, diverge / NaN loss
- If $\alpha$ too low $\to$ slow convergence, stuck in local min/plateau
- Need decay scheds (e.g., exponential, step decay) if loss bounces around
- Note from lab: in the lab notebook the learning rate of 0.01 gave stable convergence on normalized data, but unscaled features blew up $\to$ check scaling first!

### Misc / To-Do
- Deriv of MSE w.r.t $w$: $\frac{-2}{m} \sum (y - \hat{y})x$
- Code check: vectorized numpy impl faster than loops
- Read Ch 3 for next week (Logistic Reg)
