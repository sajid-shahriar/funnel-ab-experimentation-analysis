"""Statistical validation, SRM check, confidence intervals, and power analysis."""

from __future__ import annotations

import math
import sqlite3
from dataclasses import dataclass

import pandas as pd
from scipy import stats as scipy_stats
from sqlalchemy import text
from sqlalchemy.engine import Engine
from statsmodels.stats.power import NormalIndPower
from statsmodels.stats.proportion import (
    confint_proportions_2indep,
    proportion_confint,
    proportion_effectsize,
    proportions_ztest,
)

from src.config import DbConnection


@dataclass(frozen=True)
class ExperimentStats:
    """Comprehensive statistical summary for a two-arm A/B conversion experiment."""

    n_control: int
    n_treatment: int
    total_users: int
    control_conversions: int
    treatment_conversions: int
    control_rate: float
    treatment_rate: float
    absolute_lift: float
    relative_lift: float
    srm_chi2: float
    srm_p_value: float
    srm_detected: bool
    z_stat: float
    p_value: float
    chi2_stat: float
    chi2_p_value: float
    control_ci_low: float
    control_ci_high: float
    treatment_ci_low: float
    treatment_ci_high: float
    diff_ci_low: float
    diff_ci_high: float
    effect_size_h: float
    achieved_power: float
    required_sample_size_per_group: int | None
    required_sample_size_mde_per_group: int | None


def load_ab_assignments(conn: DbConnection) -> pd.DataFrame:
    """Load cleaned A/B assignments from PostgreSQL or SQLite."""
    query = "SELECT user_id, variant, converted FROM ab_assignments"
    if isinstance(conn, Engine):
        with conn.connect() as cx:
            return pd.read_sql_query(text(query), cx)
    if isinstance(conn, sqlite3.Connection):
        return pd.read_sql_query(query, conn)
    raise TypeError(f"Unsupported database connection type: {type(conn)}")


def compute_experiment_stats(
    ab_df: pd.DataFrame,
    alpha: float = 0.05,
    srm_alpha: float = 0.01,
    target_power: float = 0.80,
    min_practical_lift: float = 0.05,
    expected_split: tuple[float, float] = (0.5, 0.5),
) -> ExperimentStats:
    """Run SRM check, Z-test, Chi-square test, 95% CIs, and NormalIndPower analysis."""
    required = {"variant", "converted"}
    missing = required - set(ab_df.columns)
    if missing:
        raise ValueError(f"A/B dataframe missing required columns: {sorted(missing)}")

    control_df = ab_df[ab_df["variant"] == "control"]
    treatment_df = ab_df[ab_df["variant"] == "treatment"]

    n_control = int(len(control_df))
    n_treatment = int(len(treatment_df))
    if n_control == 0 or n_treatment == 0:
        raise ValueError("Both 'control' and 'treatment' variants must contain at least one row.")

    total_users = n_control + n_treatment
    control_conv = int(control_df["converted"].sum())
    treatment_conv = int(treatment_df["converted"].sum())

    control_rate = control_conv / n_control
    treatment_rate = treatment_conv / n_treatment
    absolute_lift = treatment_rate - control_rate
    if control_rate > 0:
        relative_lift = absolute_lift / control_rate
    elif treatment_rate == 0:
        relative_lift = 0.0
    else:
        relative_lift = float("inf")

    # 1. Sample Ratio Mismatch (Chi-square goodness-of-fit)
    exp_control = total_users * expected_split[0]
    exp_treatment = total_users * expected_split[1]
    srm_chi2, srm_p_value = scipy_stats.chisquare(
        f_obs=[n_control, n_treatment],
        f_exp=[exp_control, exp_treatment],
    )
    srm_detected = bool(float(srm_p_value) < srm_alpha)

    # 2. Two-sided two-proportion Z-test
    z_stat, p_value = proportions_ztest(
        count=[treatment_conv, control_conv],
        nobs=[n_treatment, n_control],
        alternative="two-sided",
    )

    # 3. Chi-square contingency test on 2x2 conversion table
    contingency = [
        [control_conv, n_control - control_conv],
        [treatment_conv, n_treatment - treatment_conv],
    ]
    chi2_stat, chi2_p_value, _, _ = scipy_stats.chi2_contingency(contingency, correction=False)

    # 4. 95% Wilson confidence intervals per arm and Newcombe CI for difference
    control_ci_low, control_ci_high = proportion_confint(
        control_conv, n_control, alpha=alpha, method="wilson"
    )
    treatment_ci_low, treatment_ci_high = proportion_confint(
        treatment_conv, n_treatment, alpha=alpha, method="wilson"
    )
    diff_ci_low, diff_ci_high = confint_proportions_2indep(
        count1=treatment_conv,
        nobs1=n_treatment,
        count2=control_conv,
        nobs2=n_control,
        method="newcomb",
        alpha=alpha,
    )

    # 5. Statistical power and required sample size (NormalIndPower)
    power_analyzer = NormalIndPower()
    effect_size_h = float(abs(proportion_effectsize(treatment_rate, control_rate)))
    if effect_size_h < 1e-12:
        achieved_power = float(alpha)
        required_n = None
    else:
        achieved_power = float(
            power_analyzer.power(
                effect_size=effect_size_h,
                nobs1=n_control,
                ratio=n_treatment / n_control,
                alpha=alpha,
                alternative="two-sided",
            )
        )
        required_n = int(
            math.ceil(
                power_analyzer.solve_power(
                    effect_size=effect_size_h,
                    power=target_power,
                    alpha=alpha,
                    ratio=1.0,
                    alternative="two-sided",
                )
            )
        )

    mde_target_rate = min(max(control_rate * (1.0 + min_practical_lift), 0.0), 1.0)
    mde_h = float(abs(proportion_effectsize(mde_target_rate, control_rate)))
    if mde_h < 1e-12:
        required_mde_n = None
    else:
        required_mde_n = int(
            math.ceil(
                power_analyzer.solve_power(
                    effect_size=mde_h,
                    power=target_power,
                    alpha=alpha,
                    ratio=1.0,
                    alternative="two-sided",
                )
            )
        )

    return ExperimentStats(
        n_control=n_control,
        n_treatment=n_treatment,
        total_users=total_users,
        control_conversions=control_conv,
        treatment_conversions=treatment_conv,
        control_rate=float(control_rate),
        treatment_rate=float(treatment_rate),
        absolute_lift=float(absolute_lift),
        relative_lift=float(relative_lift),
        srm_chi2=float(srm_chi2),
        srm_p_value=float(srm_p_value),
        srm_detected=srm_detected,
        z_stat=float(z_stat),
        p_value=float(p_value),
        chi2_stat=float(chi2_stat),
        chi2_p_value=float(chi2_p_value),
        control_ci_low=float(control_ci_low),
        control_ci_high=float(control_ci_high),
        treatment_ci_low=float(treatment_ci_low),
        treatment_ci_high=float(treatment_ci_high),
        diff_ci_low=float(diff_ci_low),
        diff_ci_high=float(diff_ci_high),
        effect_size_h=effect_size_h,
        achieved_power=achieved_power,
        required_sample_size_per_group=required_n,
        required_sample_size_mde_per_group=required_mde_n,
    )
