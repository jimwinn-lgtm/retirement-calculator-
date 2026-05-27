"""
Retirement Portfolio Strategy Calculator
Implements the Paul Alfino Retirement Portfolio Withdrawal Strategy (20260521 white paper).

This is an educational tool. Not investment advice.
"""

import streamlit as st
import pandas as pd

# ------------- Strategy constants from the white paper -------------

TIER1_ANCHOR = [
    ("BNDI", 0.08, 0.058, "Intermediate-term high-yield bond fund"),
    ("CSHI", 0.12, 0.048, "1-3 month T-Bills, very low volatility"),
    ("HYBI", 0.08, 0.0809, "Short-term credit fund"),
    ("IAUI", 0.14, 0.1225, "Tracks gold, countercyclical to stocks"),
]

TIER2_INCOME = [
    ("SPYI", 0.09, 0.122, "Tracks S&P 500"),
    ("QQQI", 0.09, 0.143, "Tracks Nasdaq"),
    ("IWMI", 0.09, 0.146, "Tracks Russell 2000 (small cap)"),
    ("IYRI", 0.09, 0.110, "Tracks REITs"),
    ("NIHI", 0.09, 0.133, "Tracks international equities"),
    ("MLPI", 0.09, 0.157, "Tracks energy infrastructure"),
    ("BTCI", 0.02, 0.280, "Tracks Bitcoin (optional, high volatility)"),
    ("NEHI", 0.02, 0.370, "Tracks Ethereum futures (optional, high volatility)"),
]

# RMD divisors per the IRS Uniform Lifetime Table (post SECURE 2.0).
# Approximate percentages from the white paper at key ages.
RMD_TABLE = {
    73: 0.0377, 74: 0.0392, 75: 0.0408, 76: 0.0425, 77: 0.0444,
    78: 0.0464, 79: 0.0481, 80: 0.0495, 81: 0.0517, 82: 0.0541,
    83: 0.0567, 84: 0.0595, 85: 0.0625, 86: 0.0658, 87: 0.0694,
    88: 0.0735, 89: 0.0775, 90: 0.0820, 91: 0.0870, 92: 0.0926,
    93: 0.0989, 94: 0.1053, 95: 0.1124,
}

# 2026 federal tax brackets (married filing jointly, approximate from the paper)
MFJ_LTCG_15_CEILING = 613700
MFJ_LTCG_0_CEILING = 98900
ESTATE_EXEMPTION_SINGLE = 15_000_000
ESTATE_EXEMPTION_COUPLE = 30_000_000

# IRMAA (Medicare premium surcharge) tiers from the paper for couples
IRMAA_TIERS_MFJ = [
    (212_000, 0),
    (334_000, 1_700),
    (400_000, 4_300),
    (750_000, 6_800),
    (float("inf"), 9_200),
]


# ------------- Helpers -------------

def rmd_percent(age: int) -> float:
    """Return the RMD percent for an age (0 if not yet RMD age)."""
    if age < 73:
        return 0.0
    return RMD_TABLE.get(age, RMD_TABLE[max(RMD_TABLE.keys())])


def fmt(x: float) -> str:
    """Currency for non-markdown contexts (st.metric, dataframes)."""
    return f"${x:,.0f}"


def mdfmt(x: float) -> str:
    """Currency for st.markdown/info/success/warning/error/caption — escapes the
    dollar sign so Streamlit's MathJax doesn't render it as inline LaTeX."""
    return f"\\${x:,.0f}"


def fmt_pct(x: float) -> str:
    return f"{x*100:.1f}%"


# ------------- App -------------

st.set_page_config(
    page_title="Retirement Portfolio Strategy Calculator",
    page_icon="📊",
    layout="wide",
)

st.title("Retirement Portfolio Strategy Calculator")
st.caption(
    "Based on the Paul Alfino *Retirement Portfolio Withdrawal Strategy* (May 2026). "
    "Educational tool — not investment advice. Talk to a fiduciary CFP before acting."
)

with st.expander("What this calculator does (read first)", expanded=False):
    st.markdown(
        """
This tool applies the strategy in the white paper to **your** numbers and shows what
the paper would recommend. It implements:

1. **The Endowment Model** — a Main Portfolio (the growth engine, 75/25 stocks/bonds)
   plus an external **Income Bucket** of NEOS covered-call ETFs that produces
   roughly 12% annual income, paid monthly.
2. **Dynamic withdrawals** that respect market conditions — 3.7% from IRA in bulls,
   RMD-from-bonds-only in bears, 2.8% from Roth once it is primary.
3. **A Roth conversion schedule** over 8–10 years so the tax-deferred account is
   nearly drained before RMDs become punitive.
4. **RMD planning** and **QCD eligibility** (age 70.5+).
5. **Estate / IRMAA Medicare** considerations.

Everything below is computed from the white paper's rules. No outside AI is called.
        """
    )

# ============ Sidebar: Inputs ============

st.sidebar.header("Your Financial Information")

st.sidebar.subheader("About you")
age = st.sidebar.number_input("Your age", min_value=50, max_value=95, value=70, step=1)
spouse = st.sidebar.checkbox("Married / filing jointly", value=True)
spouse_age = st.sidebar.number_input(
    "Spouse age", min_value=50, max_value=95, value=68, step=1, disabled=not spouse
)

st.sidebar.subheader("Account balances (today)")
ira_bal = st.sidebar.number_input(
    "Traditional IRA / 401(k) — combined",
    min_value=0, value=2_000_000, step=10_000,
    help="Pre-tax retirement accounts. The white paper calls these the 'tax-deferred' accounts.",
)
roth_bal = st.sidebar.number_input(
    "Roth IRA / Roth 401(k) — combined",
    min_value=0, value=500_000, step=10_000,
)
brokerage_bal = st.sidebar.number_input(
    "Taxable brokerage accounts",
    min_value=0, value=750_000, step=10_000,
)
cash_bal = st.sidebar.number_input(
    "Cash / money-market (separate from above)",
    min_value=0, value=100_000, step=10_000,
)

st.sidebar.subheader("Annual income (outside the portfolio)")
soc_sec = st.sidebar.number_input(
    "Social Security (you + spouse, combined annual, gross)",
    min_value=0, value=60_000, step=1_000,
)
rental = st.sidebar.number_input(
    "Rental income (annual, gross)", min_value=0, value=0, step=1_000,
)
pension = st.sidebar.number_input(
    "Pension (annual, gross)", min_value=0, value=0, step=1_000,
)

st.sidebar.subheader("Tax & goals")
eff_tax = st.sidebar.slider(
    "Effective federal+state tax rate (%)",
    min_value=10, max_value=45, value=25, step=1,
    help="The paper assumes 25–30% for high-net-worth retirees. Talk to your CPA for your exact number.",
) / 100.0
target_income = st.sidebar.number_input(
    "Target after-tax annual income you want to live on",
    min_value=0, value=180_000, step=5_000,
)
charitable = st.sidebar.checkbox("I plan to give to charity each year (relevant for QCDs)", value=True)

# ============ Calculations ============

main_portfolio = ira_bal + roth_bal + brokerage_bal
total_wealth = main_portfolio + cash_bal

# Roth primary or IRA primary?  Paper says IRAs are primary for first 8–10 years
# until they are converted down to QCD level (~$200K).
ira_primary = ira_bal > 250_000

# "Grossed up" Roth equivalent for withdrawal calc
# Paper: 3.7% from IRA == 2.8% from Roth at 25% effective tax rate.
roth_grossed_up = roth_bal / (1 - eff_tax) if ira_primary else roth_bal
main_for_withdrawal = ira_bal + roth_grossed_up + brokerage_bal

# Recommended Income Bucket size: 7-10% of Main Portfolio at start, max 25%
ib_initial_low = main_portfolio * 0.07
ib_initial_high = main_portfolio * 0.10
ib_ceiling = main_portfolio * 0.25

# Use the midpoint as the suggested starting target
ib_target = (ib_initial_low + ib_initial_high) / 2

# Income Bucket projected income at ~12.2% annual (per paper)
ib_annual_income = ib_target * 0.122
ib_monthly_income = ib_annual_income / 12

# Main Portfolio bull-market withdrawal
bull_withdraw_pct = 0.037 if ira_primary else 0.028
bull_withdraw_amt = bull_withdraw_pct * main_for_withdrawal

# Roth conversion target: 4-6% of IRA per year in bull markets, double in bear
roth_conv_low = ira_bal * 0.04
roth_conv_high = ira_bal * 0.06

# Years to convert down to QCD level (~$200K). The paper targets 8-10 years.
# We simulate at the paper's average effective conversion rate (6% bull + RMD layered
# on once age 73+) against 6% growth, and report the actual horizon honestly.
target_qcd_level = 200_000
PAPER_TARGET_YEARS = 10  # we always show a 10-year conversion table per the paper's plan

# RMD this year (if applicable)
rmd_pct = rmd_percent(age)
rmd_amt = ira_bal * rmd_pct

# IRMAA estimate — rough proxy: SS + rental + pension + IRA withdrawal + Roth conversion
est_magi = soc_sec * 0.85 + rental + pension + bull_withdraw_amt + (roth_conv_low + roth_conv_high) / 2
irmaa_surcharge = 0
if spouse:
    for threshold, surcharge in IRMAA_TIERS_MFJ:
        if est_magi <= threshold:
            irmaa_surcharge = surcharge
            break

# Estate position
estate_exempt = ESTATE_EXEMPTION_COUPLE if spouse else ESTATE_EXEMPTION_SINGLE
estate_excess = max(0, total_wealth - estate_exempt)
estate_tax_est = estate_excess * 0.40

# ============ Display ============

# Top-line metrics
col1, col2, col3, col4 = st.columns(4)
col1.metric("Main Portfolio", fmt(main_portfolio))
col2.metric("Total net worth", fmt(total_wealth))
col3.metric("Recommended Income Bucket", fmt(ib_target),
            help=f"7%–10% of Main Portfolio: {mdfmt(ib_initial_low)}–{mdfmt(ib_initial_high)}")
col4.metric("Income Bucket monthly $", fmt(ib_monthly_income),
            help="At the paper's 12.2% annual estimate, paid monthly.")

st.divider()

# --- Section 1: Plain-English summary ---
st.header("1. What the strategy says about your situation")

if ira_primary:
    primary_msg = (
        f"You're in **Phase 1** (IRAs primary). With **{mdfmt(ira_bal)}** in tax-deferred, "
        f"the paper says you should be **actively converting to Roth** over the next "
        f"**~{PAPER_TARGET_YEARS} years** until the IRA is down to QCD level (~\\$200K), "
        f"then keep it open just for charitable donations after age 70.5."
    )
else:
    primary_msg = (
        "You're in **Phase 2** (Roth primary). IRAs are already down to QCD level. "
        "Withdrawal rate drops from 3.7% to 2.8%, which yields the same disposable "
        "income but lets the portfolio survive longer."
    )

st.markdown(primary_msg)

bullets = []
if age >= 70.5 - 0.5 and charitable and ira_bal > 0:
    bullets.append(
        f"You're **{'eligible' if age >= 70 else 'almost eligible'} for Qualified "
        f"Charitable Distributions** (age 70.5+). QCDs from your IRA go to charity "
        f"tax-free — at your {fmt_pct(eff_tax)} rate that's effectively a "
        f"{eff_tax/(1-eff_tax)*100:.0f}% bonus to the charity at no cost."
    )
if age >= 73:
    bullets.append(
        f"You're subject to **RMDs** this year — about **{mdfmt(rmd_amt)}** "
        f"({fmt_pct(rmd_pct)} of your IRA). Per the paper, take it from **bonds first** "
        "in a bear market; from stocks in a bull market."
    )
if total_wealth > estate_exempt:
    bullets.append(
        f"You're **over the estate-tax exemption** ({mdfmt(estate_exempt)}). "
        f"Estimated estate tax exposure: **{mdfmt(estate_tax_est)}**. The paper says "
        "Roth conversion is mandatory here — the 30% tax-deferred portion belongs to the IRS, "
        "not you, so converting eliminates estate tax on a phantom asset."
    )
if irmaa_surcharge > 0 and spouse:
    bullets.append(
        f"Your estimated MAGI of **{mdfmt(est_magi)}** triggers an IRMAA Medicare "
        f"surcharge of roughly **{mdfmt(irmaa_surcharge)}/yr** vs. the no-surcharge "
        "floor. Roth conversions raise IRMAA short-term but eliminate it long-term."
    )

for b in bullets:
    st.markdown(f"- {b}")

st.divider()

# --- Section 2: Main Portfolio allocation ---
st.header("2. Main Portfolio — 75/25 target allocation")
st.caption("The growth engine. Per the paper: 75% equities, 25% fixed income. Account-level rebalancing, never sold for income in a bear market.")

# Per-account allocation from the paper
roth_stock_pct = 1.00 if ira_primary else 0.75
roth_bond_pct = 1.0 - roth_stock_pct
ira_stock_pct = 0.60
ira_bond_pct = 0.40
brok_stock_pct = 0.60 if ira_primary else 0.75
brok_bond_pct = 1.0 - brok_stock_pct

alloc_df = pd.DataFrame([
    {
        "Account": "Traditional IRA / 401(k)",
        "Balance": ira_bal,
        "Stocks %": ira_stock_pct, "Stocks $": ira_bal * ira_stock_pct,
        "Bonds %": ira_bond_pct, "Bonds $": ira_bal * ira_bond_pct,
    },
    {
        "Account": "Roth IRA / 401(k)",
        "Balance": roth_bal,
        "Stocks %": roth_stock_pct, "Stocks $": roth_bal * roth_stock_pct,
        "Bonds %": roth_bond_pct, "Bonds $": roth_bal * roth_bond_pct,
    },
    {
        "Account": "Taxable brokerage",
        "Balance": brokerage_bal,
        "Stocks %": brok_stock_pct, "Stocks $": brokerage_bal * brok_stock_pct,
        "Bonds %": brok_bond_pct, "Bonds $": brokerage_bal * brok_bond_pct,
    },
])
totals = {
    "Account": "TOTAL",
    "Balance": main_portfolio,
    "Stocks %": (alloc_df["Stocks $"].sum() / main_portfolio) if main_portfolio else 0,
    "Stocks $": alloc_df["Stocks $"].sum(),
    "Bonds %": (alloc_df["Bonds $"].sum() / main_portfolio) if main_portfolio else 0,
    "Bonds $": alloc_df["Bonds $"].sum(),
}
alloc_df = pd.concat([alloc_df, pd.DataFrame([totals])], ignore_index=True)

st.dataframe(
    alloc_df.style.format({
        "Balance": "${:,.0f}",
        "Stocks %": "{:.0%}", "Stocks $": "${:,.0f}",
        "Bonds %": "{:.0%}", "Bonds $": "${:,.0f}",
    }),
    hide_index=True, use_container_width=True,
)

st.markdown(
    """
**Allocation rules** (from the paper):
- **Roth**: 100% equities while IRAs are still primary; shifts to 75/25 when Roth becomes primary
- **Traditional IRA / 401(k)**: 60/40 — bonds provide a bear-market RMD source so stocks aren't sold low
- **Brokerage**: 60/40 initially (provides standby emergency cash); shifts to 75/25 later
- **Rebalancing**: *account-level*, quarterly. Not portfolio-level. The paper is emphatic about this.
"""
)

st.divider()

# --- Section 3: Income Bucket allocation ---
st.header("3. Income Bucket — NEOS covered-call ETF allocation")
st.caption(
    "External to the Main Portfolio. Target initial size 7–10% of Main Portfolio, "
    "ceiling 25%. Generates ~12% annual income paid monthly. Funded from Main "
    "Portfolio transfers in bulls; never sells assets in bears."
)

st.markdown(f"**Suggested Income Bucket size: {mdfmt(ib_target)}** "
            f"(range: {mdfmt(ib_initial_low)} – {mdfmt(ib_initial_high)}; ceiling {mdfmt(ib_ceiling)})")

# Tier 1
st.subheader("Tier 1 — Anchor (42% of Income Bucket)")
st.caption("Stable NAV through stock drawdowns. Lower but steady income.")
tier1_rows = []
tier1_total_alloc = 0
tier1_total_income = 0
for ticker, weight, income_pct, desc in TIER1_ANCHOR:
    alloc = ib_target * weight
    inc = alloc * income_pct
    tier1_total_alloc += alloc
    tier1_total_income += inc
    tier1_rows.append({
        "Ticker": ticker, "Description": desc, "% of bucket": weight,
        "Dollar allocation": alloc, "Yield est.": income_pct, "Est. annual income": inc,
    })
tier1_rows.append({
    "Ticker": "Tier 1 total", "Description": "—",
    "% of bucket": 0.42,
    "Dollar allocation": tier1_total_alloc,
    "Yield est.": (tier1_total_income / tier1_total_alloc) if tier1_total_alloc else 0,
    "Est. annual income": tier1_total_income,
})
st.dataframe(
    pd.DataFrame(tier1_rows).style.format({
        "% of bucket": "{:.0%}",
        "Dollar allocation": "${:,.0f}",
        "Yield est.": "{:.1%}",
        "Est. annual income": "${:,.0f}",
    }),
    hide_index=True, use_container_width=True,
)

# Tier 2
st.subheader("Tier 2 — Income Engine (58% of Income Bucket)")
st.caption("Higher yield, higher volatility. NAV drops in bear markets but distributions usually hold or rise (VIX spikes → higher option premiums).")
tier2_rows = []
tier2_total_alloc = 0
tier2_total_income = 0
for ticker, weight, income_pct, desc in TIER2_INCOME:
    alloc = ib_target * weight
    inc = alloc * income_pct
    tier2_total_alloc += alloc
    tier2_total_income += inc
    tier2_rows.append({
        "Ticker": ticker, "Description": desc, "% of bucket": weight,
        "Dollar allocation": alloc, "Yield est.": income_pct, "Est. annual income": inc,
    })
tier2_rows.append({
    "Ticker": "Tier 2 total", "Description": "—",
    "% of bucket": 0.58,
    "Dollar allocation": tier2_total_alloc,
    "Yield est.": (tier2_total_income / tier2_total_alloc) if tier2_total_alloc else 0,
    "Est. annual income": tier2_total_income,
})
st.dataframe(
    pd.DataFrame(tier2_rows).style.format({
        "% of bucket": "{:.0%}",
        "Dollar allocation": "${:,.0f}",
        "Yield est.": "{:.1%}",
        "Est. annual income": "${:,.0f}",
    }),
    hide_index=True, use_container_width=True,
)

total_ib_income = tier1_total_income + tier2_total_income
st.success(
    f"**Combined Income Bucket projected income: {mdfmt(total_ib_income)} / year "
    f"({mdfmt(total_ib_income/12)} / month)**, ~{(total_ib_income/ib_target*100):.1f}% blended yield"
    if ib_target > 0 else "**Income Bucket projected income: \\$0** (no Main Portfolio to fund it)."
)

st.info(
    "**Tax tip from the paper**: NEOS uses IRS Section 1256 contracts (60% LTCG / "
    "40% STCG) plus *constructive* return of capital. On a \\$10K gain that saves "
    "~\\$1,100 in tax vs. JEPI/JEPQ. The paper rates NEOS far superior to JP Morgan's "
    "covered-call lineup."
)

st.divider()

# --- Section 4: Withdrawal plan ---
st.header("4. Annual withdrawal plan")

phase = "Phase 1 — IRAs primary" if ira_primary else "Phase 2 — Roth primary"
st.markdown(f"**Current phase**: {phase}")

withdraw_df = pd.DataFrame([
    {
        "Scenario": "BULL market year",
        "Source": "IRA (3.7%)" if ira_primary else "Roth (2.8%) + Brokerage (3.2%)",
        "Withdraw amount": bull_withdraw_amt if ira_primary
                          else (roth_bal * 0.028 + brokerage_bal * 0.032),
        "Goes to": "Income Bucket → House account",
    },
    {
        "Scenario": "BEAR market year",
        "Source": "IRA bonds only (RMD-sized)" if ira_primary
                  else "Roth bonds + Brokerage bonds only",
        "Withdraw amount": (rmd_amt if age >= 73
                           else ira_bal * ira_bond_pct * 0.04),
        "Goes to": "Income Bucket (no stock sales!)",
    },
])
st.dataframe(
    withdraw_df.style.format({"Withdraw amount": "${:,.0f}"}),
    hide_index=True, use_container_width=True,
)

# Disposable income breakdown
st.subheader("Projected annual disposable (after-tax) income")
gross_income_sources = {
    "Social Security (85% taxable)": soc_sec,
    "Rental income": rental,
    "Pension": pension,
    "Income Bucket distributions": total_ib_income,
    "Main Portfolio withdrawal (bull yr)": bull_withdraw_amt,
}
taxable_total = (soc_sec * 0.85) + rental + pension + total_ib_income + (bull_withdraw_amt if ira_primary else 0)
tax_owed = taxable_total * eff_tax
gross_total = sum(gross_income_sources.values())
disposable = gross_total - tax_owed

income_df = pd.DataFrame([
    {"Source": k, "Gross $": v} for k, v in gross_income_sources.items()
] + [
    {"Source": "— Less: estimated tax", "Gross $": -tax_owed},
    {"Source": "**Disposable (after-tax)**", "Gross $": disposable},
])
st.dataframe(
    income_df.style.format({"Gross $": "${:,.0f}"}),
    hide_index=True, use_container_width=True,
)

gap = disposable - target_income
if gap >= 0:
    st.success(f"✅ Projected disposable income **{mdfmt(disposable)}** "
               f"exceeds your target of {mdfmt(target_income)} by {mdfmt(gap)}.")
else:
    st.error(f"⚠️ Projected disposable income **{mdfmt(disposable)}** "
             f"falls **{mdfmt(-gap)}** short of your {mdfmt(target_income)} target. "
             "Either reduce target, grow portfolio, or revisit assumptions.")

st.divider()

# --- Section 5: Roth conversion plan ---
st.header("5. Roth conversion schedule")
st.caption("The paper's central recommendation for high-net-worth retirees. Convert 4-6% of IRA per year in bulls, double in bears, over 8-10 years.")

if ira_bal < target_qcd_level:
    st.success(f"Your IRA is already at or below the QCD-only level ({mdfmt(target_qcd_level)}). "
               "No more conversion needed — use remaining IRA for QCDs after 70.5.")
else:
    # Simulate 10 years per the paper. Rule: 5% of current IRA balance per year (4-6%
    # midpoint) in bull years; we assume 1 bear year in 5 with double the conversion.
    # IRA grows at 6%; RMDs (from age 73) are layered ON TOP of conversions and also
    # leave the IRA.
    conv_rows = []
    sim_ira = ira_bal
    sim_roth = roth_bal
    growth = 0.06
    for yr in range(1, PAPER_TARGET_YEARS + 1):
        current_age = age + yr - 1
        is_bear = (yr % 5 == 0)  # rough: 1 in 5 years
        conv_rate = 0.10 if is_bear else 0.05
        conv_amt = sim_ira * conv_rate
        # RMD if age 73+, from bonds in bear / stocks in bull — leaves the IRA
        rmd_this_yr = sim_ira * rmd_percent(current_age) if current_age >= 73 else 0
        tax_on_conv = conv_amt * eff_tax
        # Growth applies to whatever stays in the IRA at year-end
        sim_ira = max(0, (sim_ira - conv_amt - rmd_this_yr) * (1 + growth))
        sim_roth = (sim_roth + conv_amt) * (1 + growth)
        conv_rows.append({
            "Year": yr,
            "Age": current_age,
            "Market": "BEAR" if is_bear else "Bull",
            "Convert this yr": conv_amt,
            "RMD (if any)": rmd_this_yr,
            "Tax owed (from brokerage)": tax_on_conv,
            "IRA balance after": sim_ira,
            "Roth balance after": sim_roth,
        })
    conv_df = pd.DataFrame(conv_rows)
    st.dataframe(
        conv_df.style.format({
            "Convert this yr": "${:,.0f}",
            "RMD (if any)": "${:,.0f}",
            "Tax owed (from brokerage)": "${:,.0f}",
            "IRA balance after": "${:,.0f}",
            "Roth balance after": "${:,.0f}",
        }),
        hide_index=True, use_container_width=True,
    )

    # Honest assessment of where the IRA ends up after 10 years
    ending_ira = conv_rows[-1]["IRA balance after"]
    if ending_ira <= target_qcd_level * 1.5:
        st.success(
            f"After 10 years following the paper's plan, your IRA is at **{mdfmt(ending_ira)}** "
            f"— close to QCD-only territory ({mdfmt(target_qcd_level)}). On schedule."
        )
    else:
        st.warning(
            f"After 10 years your IRA would still be at **{mdfmt(ending_ira)}** — above the "
            f"~{mdfmt(target_qcd_level)} QCD level. The paper's 4–6% rule alone isn't always "
            f"enough to deplete a fast-growing portfolio. Options: convert larger "
            f"amounts in bear years (the paper supports this), or stretch the plan to 12–15 years."
        )
    st.info(
        f"**Pay the conversion tax from brokerage account dividends** — NOT from the "
        f"IRA itself. The paper (citing Vanguard BETR) shows this is the single "
        f"biggest lever in making the conversion math work, even if your future tax "
        f"rate is lower."
    )

st.divider()

# --- Section 6: RMD schedule ---
st.header("6. RMD schedule (your age-by-age view)")
st.caption("Required Minimum Distributions begin at age 73. Per the paper, take RMDs from bonds in bear markets, from stocks in bulls.")

rmd_rows = []
for a in sorted(RMD_TABLE.keys()):
    if a >= max(age, 73):
        # rough: assume IRA balance roughly constant if converted; otherwise grow at 5%
        years_out = a - age
        proj_ira = ira_bal * (1.05 ** years_out) if years_out > 0 else ira_bal
        # but if we're converting, this is way overstated — show "if no conversion"
        rmd_rows.append({
            "Age": a,
            "RMD %": RMD_TABLE[a],
            "If IRA = today's balance": ira_bal * RMD_TABLE[a],
            "If IRA grows 5%/yr (no conversion)": proj_ira * RMD_TABLE[a],
        })
        if a > age + 20:
            break

if rmd_rows:
    st.dataframe(
        pd.DataFrame(rmd_rows).style.format({
            "RMD %": "{:.2%}",
            "If IRA = today's balance": "${:,.0f}",
            "If IRA grows 5%/yr (no conversion)": "${:,.0f}",
        }),
        hide_index=True, use_container_width=True,
    )
    st.warning(
        "📌 Notice how the 'no conversion' column compounds. By age 85+, RMDs alone "
        "can push you into the top tax bracket and raise Medicare premiums. This is "
        "the **'Retirement Tax Time Bomb'** Ed Slott talks about in the paper."
    )

st.divider()

# --- Section 7: Estate & tax warnings ---
st.header("7. Estate, tax & 'gotcha' considerations")

cols = st.columns(2)

with cols[0]:
    st.subheader("Estate exposure")
    st.markdown(f"- Exemption ({'couple' if spouse else 'single'}): **{mdfmt(estate_exempt)}**")
    st.markdown(f"- Your total estate: **{mdfmt(total_wealth)}**")
    if estate_excess > 0:
        st.error(f"- Over exemption by **{mdfmt(estate_excess)}** → estate tax ~**{mdfmt(estate_tax_est)}** (40%)")
    else:
        st.success(f"- {mdfmt(estate_exempt - total_wealth)} of headroom remaining")

    st.subheader("Step-up in basis")
    st.markdown(
        "Your brokerage account assets get a **step-up in basis** at death — your "
        "heirs pay zero capital gains. The paper says: let long-term winners "
        "appreciate in the brokerage, don't sell them. Use IRA/Roth for living expenses first."
    )

with cols[1]:
    st.subheader("Marriage 'death penalty'")
    if spouse:
        st.warning(
            "When one spouse dies, the survivor moves to single-filer brackets — much higher "
            "tax. **Strategy from the paper**: in the year of the first death, the survivor "
            "can still file jointly. That's the moment for a **massive Roth conversion**."
        )
    else:
        st.markdown("You're already single-filer. Roth conversion still helps with future IRMAA.")

    st.subheader("Things the paper says to AVOID")
    st.markdown(
        "- ❌ **Annuities** — high fees, hidden commissions, illiquid, marketed to the unsophisticated\n"
        "- ❌ **Whole life insurance** — modest returns + premium drag; use term + brokerage instead\n"
        "- ❌ **Long-term care insurance** if net worth > \\$3M — self-insure mathematically wins\n"
        "- ❌ **The 4% rule** without dynamic adjustments — vulnerable to sequence-of-returns risk\n"
        "- ❌ **CDs / long-term money markets** — poor inflation hedge, illiquid for CDs\n"
        "- ❌ **Drawing brokerage first** — ruins your Roth-conversion window, raises future RMDs"
    )

st.divider()

# --- Section 8: Action list ---
st.header("8. Your action list (this month / this year)")

actions = []
if ira_primary:
    actions.append(f"📞 Call your CPA/CFP and discuss a **{mdfmt((roth_conv_low+roth_conv_high)/2)} Roth conversion** this year.")
    actions.append("🏦 Open a NEOS-friendly brokerage account if you don't have one (Schwab, Fidelity, Vanguard all support it).")
if age >= 70 and ira_bal > 0 and charitable:
    actions.append(f"❤️ Set up **Qualified Charitable Distributions** — at age 70.5 you can give up to \\$108K/yr (2026) from IRA tax-free.")
if total_ib_income > 0:
    actions.append(f"📊 Build the Income Bucket — start with Tier 1 (anchor) ETFs first to establish ~{mdfmt(tier1_total_alloc)} of stability before adding Tier 2.")
actions.append("📝 Make sure your financial advisor does **account-level** rebalancing quarterly, not portfolio-level. Ask them to confirm in writing.")
actions.append(f"🎯 Confirm your Main Portfolio target is **75% equity / 25% fixed income** across all accounts combined.")
if irmaa_surcharge > 0 and spouse:
    actions.append(f"🏥 Map out IRMAA thresholds — your conversions should stay just below the next IRMAA cliff each year.")
actions.append("📚 Read the white paper sections on the *Endowment Model*, the *Trinity study*, and *Karsten Jeske* if you haven't.")

for a in actions:
    st.markdown(f"- {a}")

st.divider()

st.caption(
    "Built from the *Paul Alfino Retirement Portfolio Withdrawal Strategy*, May 2026. "
    "This calculator is educational. Verify all numbers with a fiduciary advisor before "
    "taking action. Tax rules, RMD tables, and IRMAA thresholds change — always confirm current values."
)
