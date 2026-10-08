# Table 1 Methodology (Baseline Characteristics)

> 中文摘要：基线特征表（Table 1）方法学——变量类型判定、连续/分类变量的呈现规则、组间比较检验选择树、标准化均值差（SMD）计算与平衡判定、缺失数据披露。
>
> **Adapted from**: `table-1-generator-advanced` — AIPOCH, MIT License
> **Source**: https://github.com/aipoch/medical-research-skills
> **Migrated**: 2026-08-04 (into ct-adam)

---

## 0. Scope and Boundaries

| Concern | Owner |
|---|---|
| Which variables carry a baseline value; `ABLFL` derivation | **Already covered by ct-adam U5** — see `baseline-extraction.md` |
| Rendering the demographics table (layout, footnotes, RTF/PDF output) | **Already covered by ct-tlf** |
| Inferential comparison of *endpoints* between arms | **Already covered by ct-analysis** |
| Statistical presentation rules for baseline variables | **This file** |

This file defines *what statistic to report for which variable and why* — the specification
consumed when ADSL baseline covariates are summarised.

---

## 1. Variable Type Classification

Type drives every downstream choice. Classify before summarising.

### 1.1 Decision rule

Non-numeric → **categorical**. Numeric → count distinct non-missing values `k`:
`k ≤ 5` → **categorical** (coded scale / ordinal); `5 < k ≤ 10` → **review manually**
(likely ordinal, see §1.2); `k > 10` → **continuous**.

### 1.2 Overrides — the k ≤ 5 heuristic is not sufficient alone

| Situation | Correct classification |
|---|---|
| Numeric code for a nominal concept (SEX = 1/2, RACE = 1..5) | Categorical — always |
| Ordinal clinical scale (ECOG 0–4, NYHA I–IV, mRS 0–6) | Categorical (ordered); n (%) per level |
| Count with few observed levels (prior lines of therapy 0–3) | n (%) plus median [IQR] if clinically meaningful |
| Continuous with a protocol-defined cut-off (BMI, eGFR) | Report continuous **and** the dichotomised category |

**Rule**: an automatic type detector must expose its classification for human confirmation.
Never let auto-detection silently downgrade a clinical scale to "continuous".

---

## 2. Continuous Variables — Presentation

### 2.1 Central tendency / dispersion selection

| Distribution evidence | Report | Format |
|---|---|---|
| Approximately symmetric | mean ± SD | `72.4 ± 11.3` |
| Skewed, heavy-tailed, or ordinal-like | median [Q1–Q3] | `68.0 [59.0–77.5]` |
| Bounded with floor/ceiling effects | median [Q1–Q3] + range | add `(min–max)` |
| n < 20 per group | median [Q1–Q3] | Normality is untestable at this n |

### 2.2 Assessing symmetry

Do not rely on a normality hypothesis test alone (Shapiro–Wilk is over-powered at large n
and under-powered at small n). Use, in order: (1) histogram / Q-Q plot inspection,
(2) skewness magnitude (|skew| > 1 → treat as skewed), (3) Shapiro–Wilk as corroboration only.

**Consistency rule**: apply one presentation format per variable across *all* arms. Never
report mean ± SD for the treatment arm and median [IQR] for control. If normality is
borderline, confirm with the trial statistician and record the decision — it is an analysis
decision, not a formatting one.

**Precision**: report one more decimal place than the raw measurement precision and no more;
percentages to one decimal. Never report more precision than the instrument delivers.

---

## 3. Categorical Variables — Presentation

- Report **n (%)** for every level; the denominator is the number of **non-missing**
  observations in that arm, and the denominator used must be stated.
- Report all levels of a nominal variable, including zero cells, so percentages sum to 100 %.
- Binary variables may be collapsed to the "event" level only (e.g. `Male, n (%)`) when the
  complement is unambiguous.
- Do not report percentages when the arm has n < 10 — give counts only, or flag the
  percentage as unstable.

---

## 4. Group Comparison — Test Selection

### 4.1 Selection tree

```
CONTINUOUS
├─ 2 groups
│  ├─ approximately symmetric, variances comparable → two-sample t-test
│  ├─ approximately symmetric, variances unequal    → Welch's t-test  (default preference)
│  └─ skewed / ordinal / small n                    → Wilcoxon rank-sum (Mann–Whitney U)
└─ ≥ 3 groups
   ├─ approximately symmetric → one-way ANOVA
   └─ skewed / ordinal        → Kruskal–Wallis

CATEGORICAL
├─ 2 × 2 table
│  ├─ all expected cell counts ≥ 5 → Pearson chi-square
│  └─ any expected cell count < 5  → Fisher's exact test
├─ r × c table
│  ├─ ≤ 20 % of cells with expected count < 5 → Pearson chi-square
│  └─ otherwise                                → Fisher–Freeman–Halton exact
└─ ordered categories, ≥ 3 levels → Cochran–Armitage trend / Mantel–Haenszel trend

PAIRED / MATCHED baseline
├─ continuous  → paired t-test or Wilcoxon signed-rank
└─ categorical → McNemar (2 × 2) / Bowker (r × c)
```

> Welch's t-test is the safer default for two independent groups: it assumes no equality of
> variances and loses almost nothing when variances are in fact equal. A preliminary variance
> test with a conditional choice inflates type-I error and is discouraged.

### 4.2 The p-value caveat for randomised trials — important

**CONSORT 2010 discourages significance testing of baseline differences in an RCT.** With
valid randomisation any imbalance is by definition due to chance, so a hypothesis test
answers a question that is not being asked, and a "significant" baseline difference does not
imply confounding.

| Study type | Report baseline p-values? |
|---|---|
| Randomised controlled trial | **No** (or clearly labelled as descriptive only) — report SMD instead |
| Observational / non-randomised comparison | Yes — imbalance is informative |
| Post-matching / post-weighting cohort | **No** p-values — report SMD before and after |

When reported, state the exact test per row in a footnote and write `p < 0.001`, not
`p = 0.000`.

---

## 5. Standardised Mean Difference (SMD)

SMD is the preferred baseline-balance metric because it is independent of sample size,
unlike a p-value.

### 5.1 Continuous variable

`SMD = (x̄₁ − x̄₂) / sqrt( (s₁² + s₂²) / 2 )`, where `x̄ᵢ`, `sᵢ` are the arm mean and SD. The
denominator is the simple average of the two variances — **not** the n-weighted pooled SD
used by Cohen's d.

### 5.2 Binary variable

`SMD = (p₁ − p₂) / sqrt( ( p₁(1 − p₁) + p₂(1 − p₂) ) / 2 )`, where `pᵢ` is the proportion in
arm *i*.

### 5.3 Multinomial variable (k levels)

Multivariate SMD `= sqrt( (P₁ − P₂)ᵀ · S⁻¹ · (P₁ − P₂) )` from the level-proportion vectors
and pooled covariance `S = (S₁ + S₂)/2`, with `S[m,m] = p_m(1 − p_m)`, `S[m,n] = −p_m·p_n`
(`m ≠ n`). A pragmatic alternative is the largest per-level binary SMD.

### 5.4 Interpretation

| \|SMD\| | Interpretation |
|---|---|
| < 0.10 | Negligible imbalance — conventionally "balanced" |
| 0.10 – 0.20 | Small imbalance; note it |
| 0.20 – 0.50 | Moderate imbalance; consider covariate adjustment |
| > 0.50 | Large imbalance; adjustment or re-specification warranted |

The **0.10 threshold** is the standard balance criterion after matching or weighting. Report
SMD to two decimals, signed, with the reference arm stated.

---

## 6. Missing Data Disclosure

- Report the non-missing n per variable per arm; never let an implicit denominator hide
  missingness. Add a `Missing, n (%)` row for any variable with **> 5 %** missing in any arm.
- Do **not** impute baseline covariates purely to complete Table 1 — an imputed Table 1
  misrepresents the observed data. Imputation policy is set in the SAP
  (→ `data-cleaning-checklist.md` §3).
- Differential missingness between arms is itself a finding; flag it explicitly.

---

## 7. Table Assembly Checklist

- [ ] Header row states N per arm (e.g. `Treatment (n = 124)`).
- [ ] Row order: demographics → anthropometrics → disease characteristics → medical history →
      prior/concomitant medications → baseline laboratory and vital signs.
- [ ] Analysis population stated in the title (ITT / mITT / PP / Safety), matching the ADSL
      population flags.
- [ ] Statistic type declared per row; denominator stated wherever it differs from the arm N.
- [ ] Footnotes define every abbreviation and name every statistical test used.
- [ ] SMD column present for randomised or matched comparisons.
- [ ] Units given for every measured variable; percentages sum to 100 % (± rounding).

---

**References**: CONSORT 2010 Statement (baseline testing) · ICH E3 §11.2 (demographic and
baseline data) · ICH E9 · CDISC ADaMIG v1.1 (ADSL baseline covariates).
