# ShopSense: Sentiment Analysis for Customer Retention in E-commerce

**Cloud Computing assignment**: a simple web application built with Flask, version-controlled on GitHub and deployed on **AWS EC2**.

ShopSense is a small online store. When a customer writes a product review, the **SmartText AI
sentiment engine** (TextBlob + contextual phrase rules) analyses the text and the app automatically
takes a **customer retention action**:

| Review sentiment | Retention action | What the customer gets |
|---|---|---|
| **Negative** | Win-back offer | Apology + 20% coupon (`SORRY20-xxxx`), flagged as an *at-risk customer* for support follow-up |
| **Neutral** | Engagement offer | 10% coupon (`NEXT10-xxxx`) to encourage the next purchase |
| **Positive** | Referral reward | Referral code (`FRIEND-xxxx`) to share with friends |

A **seller dashboard** shows overall satisfaction, the sentiment split, per-product sentiment and the list of
at-risk customers, each with a "Mark contacted" button.

## Features

- Product catalogue (6 sample products) and product pages with reviews
- Review form → real-time sentiment analysis → instant retention offer
- Seller dashboard: total reviews, satisfaction %, at-risk customers, open follow-ups, per-product polarity
- Sentiment Lab: the original SmartText AI analyser page for testing any text
- REST API: `POST /api/analyze`
- **Supabase** (cloud PostgreSQL) database, with automatic fallback to a local SQLite file if Supabase keys are not set
- Sample reviews are added automatically on first run, so the dashboard is never empty

## Tech stack

| Layer | Technology |
|---|---|
| Frontend | HTML (Jinja2 templates), CSS, JavaScript |
| Backend | Python, Flask |
| Sentiment analysis | TextBlob + custom negation/phrase rules |
| Database | Supabase (PostgreSQL), SQLite fallback |
| App server | Gunicorn |
| Reverse proxy | Nginx |
| Cloud hosting | AWS EC2 (Ubuntu) |
| Version control | Git + GitHub |

## Architecture

```
Customer browser ──HTTP:80──> Nginx (EC2) ──> Gunicorn :8000 ──> Flask app
                                                                  ├── Sentiment engine (TextBlob + rules)
                                                                  ├── Retention logic (coupons, follow-ups)
                                                                  └── Supabase (cloud DB) / SQLite fallback
```

## Pages and API

| Route | Description |
|---|---|
| `/` | Store home: product grid with rating and sentiment "mood" |
| `/product/<id>` | Product page: reviews + review form (GET/POST) |
| `/dashboard` | Seller dashboard |
| `/lab` | Sentiment Lab (analyse any text) |
| `POST /api/analyze` | JSON `{"text": "..."}` → sentiment, polarity, subjectivity, retention action |
| `/health` | Health check |

## Project structure

```
├── app.py                 # Flask app: sentiment engine, retention logic, routes
├── storage.py             # database layer: Supabase or SQLite
├── supabase_schema.sql    # run once in Supabase SQL Editor
├── .env.example           # copy to .env and add Supabase keys
├── requirements.txt
├── templates/
│   ├── base.html          # shared layout + navigation
│   ├── index.html         # store home
│   ├── product.html       # product page + review form + retention offer
│   ├── dashboard.html     # seller dashboard
│   └── lab.html           # sentiment lab
├── static/css/store.css
├── static/js/lab.js
└── deploy/
    ├── setup_ec2.sh       # one-command setup on EC2
    ├── shopsense.service  # systemd service (gunicorn)
    └── nginx-shopsense.conf
```

## Supabase setup

1. Open your Supabase project → **SQL Editor** → **New query**, paste the contents of
   `supabase_schema.sql` and click **Run**. This creates the `reviews` table (and `text_analyses`
   if you don't already have it).
2. Project **Settings → API**: copy the **Project URL** and the **anon/public key**.
3. Create a `.env` file (copy `.env.example`) and fill in:
   ```
   SUPABASE_URL=https://xxxx.supabase.co
   SUPABASE_KEY=your-anon-key
   ```

The seller dashboard shows which database is active (**Database: Supabase**). If the keys are missing
or wrong, or the table doesn't exist, the app logs a warning and uses SQLite, so it never crashes.
`.env` is in `.gitignore`: never commit your keys.

## Run locally

```bash
python -m venv venv
venv\Scripts\activate            # Windows   (Linux/Mac: source venv/bin/activate)
pip install -r requirements.txt
copy .env.example .env           # Linux/Mac: cp .env.example .env, then add your Supabase keys
python app.py
```

Open http://127.0.0.1:5000

## Deploy on AWS EC2

### 1. Launch an instance
1. AWS Console → **EC2** → **Launch instance**
2. Name: `shopsense`
3. AMI: **Ubuntu Server 24.04 LTS** (Free tier eligible)
4. Instance type: **t2.micro** or **t3.micro**
5. Key pair: **Create new key pair** → `shopsense-key`, RSA, `.pem`
6. Network settings → **Edit** → security group rules:
   - SSH, port 22, source *My IP*
   - HTTP, port 80, source *Anywhere (0.0.0.0/0)*
7. **Launch instance** and copy the **Public IPv4 address**

### 2. Connect
Select the instance → **Connect** → **EC2 Instance Connect** → **Connect**
(or `ssh -i shopsense-key.pem ubuntu@<PUBLIC-IP>`).

### 3. Clone and set up (clone into a folder named `shopsense`)
```bash
cd /home/ubuntu
git clone https://github.com/Samarth6014/CC-sentiment-analysis-retention.git shopsense
cd shopsense
bash deploy/setup_ec2.sh
```

### 4. Add your Supabase keys
```bash
nano .env          # paste SUPABASE_URL and SUPABASE_KEY, save with Ctrl+O, Enter, Ctrl+X
sudo systemctl restart shopsense
```

### 5. Open the app
`http://<PUBLIC-IP>` (http, not https)

### Update after a new push
```bash
cd /home/ubuntu/shopsense
git pull
sudo systemctl restart shopsense
```

### Useful commands
```bash
sudo systemctl status shopsense       # is the app running?
sudo journalctl -u shopsense -n 50    # app logs
curl http://127.0.0.1:8000/health     # test gunicorn directly
```

### Troubleshooting
| Problem | Fix |
|---|---|
| Page keeps loading / times out | Add the HTTP port 80 inbound rule to the security group |
| `502 Bad Gateway` | App not running: check `sudo journalctl -u shopsense -n 50` |
| Nginx welcome page | `sudo rm /etc/nginx/sites-enabled/default && sudo systemctl restart nginx` |
| Dashboard says "Database: SQLite" | Check `.env` keys, run `supabase_schema.sql`, then `sudo systemctl restart shopsense`; see `sudo journalctl -u shopsense -n 50` |
| `setup_ec2.sh` fails on paths | Make sure you cloned into `/home/ubuntu/shopsense` (step 3) |

## How the sentiment engine works

1. The review text is normalised (lower-cased, extra spaces removed).
2. TextBlob computes **polarity** (−1 to +1) and **subjectivity** (0 to 1).
3. Contextual phrase rules fix cases TextBlob misreads, e.g. *"not up to the mark"*, *"not worth the money"*
   force a negative score, while *"exceeded expectations"*, *"highly recommended"* force a positive one.
4. Polarity > 0 → Positive, < 0 → Negative, = 0 → Neutral.
5. The sentiment decides the retention action shown above.
