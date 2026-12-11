- L5: Regularization & BV tradeoff (Fall '26)
- Gen error = Bias^2 + Var + Irreducible error
- **Bias**: underfitting risk, high $\to$ model too simple, misses patterns
- **Variance**: overfitting risk, high $\to$ model too complex, fits noise in train set
- BV tradeoff: min total error by balancing model complexity

- As model complexity $\uparrow$:
  - Bias $\downarrow$
  - Var $\uparrow$
- Reg (L1/L2) adds penalty to loss $\to$ constrains weights $\to$ controls complexity

- Key rule: "More regularization raises bias and lowers variance"
  - $\lambda$ (penalty) $\uparrow$ $\implies$ weights pushed to 0 $\implies$ simpler model $\implies$ bias $\uparrow$, var $\downarrow$
  - $\lambda$ $\downarrow$ $\implies$ model unconstrained $\implies$ complex $\implies$ bias $\downarrow$, var $\uparrow$

- Goal: find optimal $\lambda$ via CV (cross-validation) to hit sweet spot on test error curve
