"""
ShopSense - Sentiment-driven customer retention for an e-commerce store.

Customers leave reviews on products. Every review is passed through the
SmartText AI sentiment engine (TextBlob + contextual phrase rules).
Based on the sentiment, a retention action is triggered automatically:

    Negative  -> apology + 20% win-back coupon, customer flagged "at risk"
    Neutral   -> 10% coupon to encourage the next purchase
    Positive  -> thank-you + referral code (turn happy customers into promoters)

A seller dashboard shows overall sentiment, per-product sentiment and the
list of at-risk customers to follow up with.
"""

import os
import sqlite3
import secrets

from flask import Flask, request, jsonify, render_template, redirect, url_for, g, abort
from textblob import TextBlob

# --------------------------------------------------
# 1. APP + DATABASE SETUP
# --------------------------------------------------

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.getenv("DB_PATH", os.path.join(BASE_DIR, "shopsense.db"))

PRODUCTS = [
    (1, "Wireless Earbuds", "Electronics", 1499, "Bluetooth 5.3 earbuds with 24-hour battery life and noise isolation.", "🎧"),
    (2, "Smart Watch", "Electronics", 2999, "Fitness tracking, heart-rate monitor and 7-day battery.", "⌚"),
    (3, "Cotton T-Shirt", "Fashion", 499, "100% cotton, regular fit, available in five colours.", "👕"),
    (4, "Running Shoes", "Fashion", 2199, "Lightweight cushioned shoes for daily running and walking.", "👟"),
    (5, "Coffee Maker", "Home", 3499, "Drip coffee maker with a 1.2 L glass jug and keep-warm plate.", "☕"),
    (6, "Backpack", "Accessories", 1199, "Water-resistant 25 L backpack with a padded laptop sleeve.", "🎒"),
]

SAMPLE_REVIEWS = [
    (1, "Ananya", "ananya@example.com", 5, "Excellent sound quality and the battery lasts forever. Highly recommended!"),
    (1, "Rahul", "rahul@example.com", 2, "The left earbud keeps disconnecting. Not worth the money."),
    (2, "Meera", "meera@example.com", 4, "Very good watch, the fitness tracking is accurate."),
    (3, "Karthik", "karthik@example.com", 3, "The t-shirt arrived on time. The size is medium."),
    (4, "Sneha", "sneha@example.com", 1, "Worst experience. The sole came off within two weeks, very disappointing."),
    (5, "Arjun", "arjun@example.com", 5, "Makes great coffee every morning, I love it."),
    (6, "Divya", "divya@example.com", 2, "Quality was not up to the mark, the zip broke on day one."),
]


def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(exception=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    db = sqlite3.connect(DB_PATH)
    db.executescript("""
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price INTEGER NOT NULL,
            description TEXT NOT NULL,
            icon TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS reviews (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            product_id INTEGER NOT NULL REFERENCES products(id),
            customer_name TEXT NOT NULL,
            customer_email TEXT NOT NULL,
            rating INTEGER NOT NULL,
            review_text TEXT NOT NULL,
            sentiment TEXT NOT NULL,
            polarity REAL NOT NULL,
            subjectivity REAL NOT NULL,
            action TEXT NOT NULL,
            coupon_code TEXT,
            follow_up_status TEXT NOT NULL DEFAULT 'None',
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
        );
    """)
    db.executemany("INSERT OR IGNORE INTO products VALUES (?, ?, ?, ?, ?, ?)", PRODUCTS)

    # Seed a few sample reviews the first time so the dashboard is not empty
    if db.execute("SELECT COUNT(*) FROM reviews").fetchone()[0] == 0:
        for product_id, name, email, rating, text in SAMPLE_REVIEWS:
            save_review(db, product_id, name, email, rating, text)

    db.commit()
    db.close()


# --------------------------------------------------
# 2. SENTIMENT ANALYSIS (SmartText AI engine)
# --------------------------------------------------

NEGATIVE_PHRASES = [
    "not up to the mark",
    "could have been better",
    "not worth the money",
    "far from satisfactory",
    "not satisfied",
    "very disappointing",
    "extremely disappointing",
    "poor quality",
    "below expectations",
    "does not meet expectations",
    "did not meet expectations",
    "not happy",
    "waste of money",
    "worst experience",
    "not good",
    "very bad"
]

POSITIVE_PHRASES = [
    "up to the mark",
    "exceeded expectations",
    "worth the money",
    "highly satisfied",
    "very impressive",
    "excellent quality",
    "very good",
    "highly recommended",
    "great experience"
]


def analyze_sentiment(text):

    normalized_text = " ".join(text.lower().split())

    blob = TextBlob(text)

    polarity = float(blob.sentiment.polarity)
    subjectivity = float(blob.sentiment.subjectivity)

    # Contextual phrase detection
    negative_match = any(
        phrase in normalized_text
        for phrase in NEGATIVE_PHRASES
    )

    positive_match = any(
        phrase in normalized_text
        for phrase in POSITIVE_PHRASES
    )

    # Handle common negation expressions
    if negative_match:
        polarity = min(polarity, -0.5)
        subjectivity = max(subjectivity, 0.5)

    elif positive_match:
        polarity = max(polarity, 0.5)
        subjectivity = max(subjectivity, 0.5)

    # Final classification
    if polarity > 0:
        sentiment = "Positive"

    elif polarity < 0:
        sentiment = "Negative"

    else:
        sentiment = "Neutral"

    return sentiment, polarity, subjectivity


# --------------------------------------------------
# 3. CUSTOMER RETENTION LOGIC
# --------------------------------------------------

def retention_action(sentiment):
    """Decide what to do for the customer based on review sentiment."""

    code = secrets.token_hex(2).upper()

    if sentiment == "Negative":
        return {
            "action": "Win-back offer",
            "coupon_code": f"SORRY20-{code}",
            "follow_up_status": "Open",
            "message": "We're really sorry about your experience. Here's 20% off your next order, "
                       "and our support team will reach out to you within 24 hours.",
        }

    if sentiment == "Neutral":
        return {
            "action": "Engagement offer",
            "coupon_code": f"NEXT10-{code}",
            "follow_up_status": "None",
            "message": "Thanks for your feedback! Here's 10% off your next purchase. "
                       "Tell us how we can make it a 5-star experience.",
        }

    return {
        "action": "Referral reward",
        "coupon_code": f"FRIEND-{code}",
        "follow_up_status": "None",
        "message": "So glad you loved it! Share this referral code with a friend: "
                   "they get 15% off and you earn reward points.",
    }


def save_review(db, product_id, name, email, rating, text):
    sentiment, polarity, subjectivity = analyze_sentiment(text)
    plan = retention_action(sentiment)

    cursor = db.execute(
        """INSERT INTO reviews (product_id, customer_name, customer_email, rating, review_text,
                                sentiment, polarity, subjectivity, action, coupon_code, follow_up_status)
           VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (product_id, name, email, rating, text, sentiment, polarity, subjectivity,
         plan["action"], plan["coupon_code"], plan["follow_up_status"]),
    )

    return {
        "review_id": cursor.lastrowid,
        "sentiment": sentiment,
        "polarity": round(polarity, 2),
        "subjectivity": round(subjectivity, 2),
        **plan,
    }


def product_stats(db):
    """Per-product review count, average rating and average polarity."""
    return db.execute("""
        SELECT p.*,
               COUNT(r.id)                      AS review_count,
               ROUND(AVG(r.rating), 1)          AS avg_rating,
               ROUND(AVG(r.polarity), 2)        AS avg_polarity,
               SUM(r.sentiment = 'Positive')    AS positive,
               SUM(r.sentiment = 'Neutral')     AS neutral,
               SUM(r.sentiment = 'Negative')    AS negative
        FROM products p
        LEFT JOIN reviews r ON r.product_id = p.id
        GROUP BY p.id
        ORDER BY p.id
    """).fetchall()


# --------------------------------------------------
# 4. STORE PAGES
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html", products=product_stats(get_db()))


@app.route("/product/<int:product_id>", methods=["GET", "POST"])
def product(product_id):
    db = get_db()
    item = db.execute("SELECT * FROM products WHERE id = ?", (product_id,)).fetchone()
    if item is None:
        abort(404)

    result = None
    error = None

    if request.method == "POST":
        name = request.form.get("name", "").strip()
        email = request.form.get("email", "").strip()
        text = request.form.get("review", "").strip()

        try:
            rating = int(request.form.get("rating", 0))
        except ValueError:
            rating = 0

        if not name or not email or not text or rating not in range(1, 6):
            error = "Please fill in your name, email, a rating and your review."
        else:
            result = save_review(db, product_id, name, email, rating, text)
            db.commit()

    reviews = db.execute(
        "SELECT * FROM reviews WHERE product_id = ? ORDER BY id DESC", (product_id,)
    ).fetchall()

    stats = next(p for p in product_stats(db) if p["id"] == product_id)

    return render_template("product.html", product=item, stats=stats,
                           reviews=reviews, result=result, error=error)


# --------------------------------------------------
# 5. SELLER DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
def dashboard():
    db = get_db()

    totals = db.execute("""
        SELECT COUNT(*)                       AS total,
               SUM(sentiment = 'Positive')    AS positive,
               SUM(sentiment = 'Neutral')     AS neutral,
               SUM(sentiment = 'Negative')    AS negative,
               SUM(follow_up_status = 'Open') AS open_cases
        FROM reviews
    """).fetchone()

    total = totals["total"] or 1
    satisfaction = round(100 * (totals["positive"] or 0) / total)

    at_risk = db.execute("""
        SELECT r.*, p.name AS product_name
        FROM reviews r JOIN products p ON p.id = r.product_id
        WHERE r.sentiment = 'Negative'
        ORDER BY (r.follow_up_status = 'Open') DESC, r.id DESC
    """).fetchall()

    return render_template("dashboard.html", totals=totals, satisfaction=satisfaction,
                           products=product_stats(db), at_risk=at_risk)


@app.route("/dashboard/resolve/<int:review_id>", methods=["POST"])
def resolve(review_id):
    db = get_db()
    db.execute("UPDATE reviews SET follow_up_status = 'Contacted' WHERE id = ?", (review_id,))
    db.commit()
    return redirect(url_for("dashboard"))


# --------------------------------------------------
# 6. SENTIMENT LAB (original SmartText AI page) + API
# --------------------------------------------------

@app.route("/lab")
def lab():
    return render_template("lab.html")


@app.route("/api/analyze", methods=["POST"])
def analyze_text():
    data = request.get_json(silent=True) or {}
    text = data.get("text", "")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Please provide valid text for analysis."}), 400

    text = text.strip()
    sentiment, polarity, subjectivity = analyze_sentiment(text)

    return jsonify({
        "sentiment": sentiment,
        "polarity": polarity,
        "subjectivity": subjectivity,
        "word_count": len(text.split()),
        "character_count": len(text),
        "retention_action": retention_action(sentiment)["action"],
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok"})


# Create tables and sample data on startup
init_db()


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1"
    )
