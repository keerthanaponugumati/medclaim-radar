# Doormed MedClaim Radar

A 2-hour prototype that turns viral health claims into an evidence-checking pack.

## What it does

Paste a health claim and the app will:

- Extract searchable keywords
- Flag risky claim language like “cure”, “guaranteed”, “stop medicine”, etc.
- Search PubMed using NCBI E-utilities
- Show related paper titles, journals, years, abstracts, and PubMed links
- Generate a simple family-friendly explanation
- Generate a short reel script for Doormed-style content
- Let you download an evidence brief as Markdown

## Important safety note

This is an educational tool. It does not diagnose, treat, prescribe, or replace advice from a doctor/pharmacist.

## Setup

```bash
pip install -r requirements.txt
streamlit run app.py
```

## Demo claims

- Drinking hot water cures viral infections.
- You should stop medicine once you feel better.
- Sleep affects memory and learning.
- Detox drinks remove toxins from your body.

## How it works

1. The user enters a claim.
2. The app extracts keywords by removing common filler words.
3. It detects hype/risk words.
4. It uses PubMed ESearch to find relevant PMIDs.
5. It uses PubMed EFetch to retrieve article details.
6. It presents the results in a readable evidence pack.

