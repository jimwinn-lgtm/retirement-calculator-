# Retirement Portfolio Strategy Calculator

A Streamlit web app that applies the **Paul Alfino Retirement Portfolio Withdrawal
Strategy** (May 2026 white paper) to a user's actual financial information and
shows what the strategy recommends.

## What it does

User enters:
- Age (and spouse age if married)
- Traditional IRA / 401(k), Roth, brokerage, and cash balances
- Social Security, rental, pension income
- Effective tax rate and target after-tax income

The app outputs:
1. Plain-English summary of which phase they're in (IRA-primary vs Roth-primary)
2. 75/25 Main Portfolio allocation table, per account
3. Income Bucket allocation across the paper's Tier 1 (anchor) and Tier 2 (income) NEOS ETFs with dollar amounts and projected monthly income
4. Bull-year vs bear-year withdrawal plan
5. Disposable-income projection vs target
6. 8-10 year Roth conversion schedule
7. Age-by-age RMD schedule with "no-conversion" warning
8. Estate, IRMAA, and step-up-in-basis considerations
9. Concrete action list

Everything is rule-based from the paper. No outside AI calls.

## Run locally

```bash
pip install -r requirements.txt
streamlit run app.py
```

App opens at http://localhost:8501

## Deploy to Streamlit Community Cloud (free, gives you a public URL)

1. **Push this folder to a GitHub repo.** Either create a new repo and upload these three files (`app.py`, `requirements.txt`, `README.md`), or use `git`:

   ```bash
   cd "C:\Users\jimwi\financial advise app"
   git init
   git add app.py requirements.txt README.md
   git commit -m "Initial commit"
   gh repo create financial-advise-app --public --source=. --push
   ```

2. **Go to [share.streamlit.io](https://share.streamlit.io)** and sign in with GitHub.

3. Click **"New app"**, point it at your repo, branch `main`, file `app.py`.

4. Click **Deploy**. In ~2 minutes you'll have a public URL like
   `https://your-username-financial-advise-app.streamlit.app`.

5. Send that URL to your brother-in-law.

## Caveats

- This is an educational tool. The strategy is opinionated and not appropriate
  for every retiree (low-net-worth retirees especially should not self-insure
  long-term care, for instance).
- Tax brackets, RMD divisors, and IRMAA thresholds change every year. Confirm
  current values with a fiduciary CFP before acting.
- The NEOS yield estimates in Tier 1/Tier 2 are from the white paper as of
  October 2025 and will drift with VIX and market conditions.
