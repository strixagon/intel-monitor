# 🦉 Strixagon Monitor
### Real-Time Intelligence Monitoring Platform

![Platform](https://img.shields.io/badge/Platform-OSINT%20%2F%20WEBINT-gold)
![Python](https://img.shields.io/badge/Python-3.9%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green)
![Free](https://img.shields.io/badge/Cost-Free-brightgreen)

---

## What is it?

Strixagon Monitor tracks any person, company, or topic across multiple open sources in real time. Set up a monitor once — and get automatic email alerts whenever new intelligence appears.

Unlike a Google search, Strixagon Monitor **watches continuously** and **alerts you automatically**.

---

## Features

- 📡 **Live feed** — Reddit, Google News, Hacker News
- 📈 **Trend graph** — 7-day direction: Rising / Stable / Falling
- 🧠 **Sentiment analysis** — Positive / Negative / Neutral breakdown
- 🔔 **Automated email alerts** — Get notified when new mentions appear
- 📊 **Alert levels** — LOW / MEDIUM / HIGH based on mention volume
- 📄 **PDF Trend Report** — Professional exportable intelligence report
- 🌐 **Bilingual interface** — English / Hebrew
- ⚙️ **Background scheduler** — Automatic checks every 1h / 6h / 24h

---

## Installation
```bash
git clone https://github.com/strixagon/intel-monitor.git
cd intel-monitor
pip3 install -r requirements.txt
python3 app.py
```

Open your browser: **http://localhost:8081**

---

## Email Alerts Setup

1. Go to **Settings** (top right)
2. Enter your Gmail address
3. Generate an App Password at: `myaccount.google.com/apppasswords`
4. Enter recipient email
5. Click **Send Test Email** to verify

---

## No API Keys Required

All sources are free and open. No subscriptions. No registration. No limits.

---

## Part of the Strixagon Intelligence Platform

| Tool | Description | Port |
|------|-------------|------|
| [Strixagon OSINT](https://github.com/strixagon/osint-tool) | Person & entity intelligence | 8080 |
| **Strixagon Monitor** | Real-time topic monitoring | 8081 |

---

## Disclaimer

This tool is intended for lawful open-source intelligence research only. The developer assumes no responsibility for misuse. Always comply with local laws and platform terms of service.

---

*Built with 🦉 by Strixagon*
