---
title: TaxMate AI
emoji: 🧾
colorFrom: red
colorTo: yellow
sdk: gradio
sdk_version: 6.14.0
python_version: '3.11'
app_file: app.py
short_description: Global 50-Country AI Tax & Receipt Copilot
pinned: false
license: mit
---

# TaxMate AI — Global 50-Country Tax & Receipt Copilot

Track receipts, scan JPG/PNG/WebP/PDF invoices with Groq Cloud Vision, calculate personal income tax across **50 countries**, manage monthly category budgets, export CSV/PDF Tax Packs, and chat with a jurisdiction-aware AI Tax Advisor.

## Required Space Secrets
Set these in **Settings → Variables and secrets**:
- `GROQ_API_KEY` — enables Cloud Vision OCR and the AI Tax Advisor
- `FLASK_SECRET_KEY` — keeps user sessions signed in across restarts
- *(Optional)* `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, `GITHUB_CLIENT_ID`, `GITHUB_CLIENT_SECRET` — enables Google & GitHub OAuth sign-in
