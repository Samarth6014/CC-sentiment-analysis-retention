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
import secrets

from dotenv import load_dotenv
from flask import Flask, request, jsonify, render_template, redirect, url_for, abort
from textblob import TextBlob

from storage import create_store

# --------------------------------------------------
# 1. APP + DATABASE SETUP
# --------------------------------------------------

load_dotenv()

app = Flask(__name__)

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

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

PRODUCT_COLUMNS = ("id", "name", "category", "price", "description", "icon")
PRODUCT_LIST = [dict(zip(PRODUCT_COLUMNS, p)) for p in PRODUCTS]
PRODUCT_BY_ID = {p["id"]: p for p in PRODUCT_LIST}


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


def save_review(product_id, name, email, rating, text):
    sentiment, polarity, subjectivity = analyze_sentiment(text)
    plan = retention_action(sentiment)

    review_id = store.insert_review({
        "product_id": product_id,
        "customer_name": name,
        "customer_email": email,
        "rating": rating,
        "review_text": text,
        "sentiment": sentiment,
        "polarity": polarity,
        "subjectivity": subjectivity,
        "action": plan["action"],
        "coupon_code": plan["coupon_code"],
        "follow_up_status": plan["follow_up_status"],
    })

    return {
        "review_id": review_id,
        "sentiment": sentiment,
        "polarity": round(polarity, 2),
        "subjectivity": round(subjectivity, 2),
        **plan,
    }


def summarize(reviews):
    """Counts and averages for a list of reviews."""
    count = len(reviews)
    return {
        "review_count": count,
        "avg_rating": round(sum(r["rating"] for r in reviews) / count, 1) if count else None,
        "avg_polarity": round(sum(r["polarity"] for r in reviews) / count, 2) if count else None,
        "positive": sum(r["sentiment"] == "Positive" for r in reviews),
        "neutral": sum(r["sentiment"] == "Neutral" for r in reviews),
        "negative": sum(r["sentiment"] == "Negative" for r in reviews),
    }


def product_stats(all_reviews):
    """Each product merged with the summary of its reviews."""
    stats = []
    for p in PRODUCT_LIST:
        mine = [r for r in all_reviews if r["product_id"] == p["id"]]
        stats.append({**p, **summarize(mine)})
    return stats


# Pick the database (Supabase if configured, otherwise SQLite)
store = create_store(BASE_DIR, app.logger)

# Seed a few sample reviews the first time so the dashboard is not empty
if store.count_reviews() == 0:
    for _pid, _name, _email, _rating, _text in SAMPLE_REVIEWS:
        save_review(_pid, _name, _email, _rating, _text)


# --------------------------------------------------
# 4. STORE PAGES
# --------------------------------------------------

@app.route("/")
def home():
    return render_template("index.html", products=product_stats(store.list_reviews()))


@app.route("/product/<int:product_id>", methods=["GET", "POST"])
def product(product_id):
    item = PRODUCT_BY_ID.get(product_id)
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
            try:
                result = save_review(product_id, name, email, rating, text)
            except Exception:
                app.logger.exception("Saving review failed")
                error = "Sorry, we couldn't save your review right now. Please try again."

    reviews = store.list_reviews(product_id)

    return render_template("product.html", product=item, stats=summarize(reviews),
                           reviews=reviews, result=result, error=error)


# --------------------------------------------------
# 5. SELLER DASHBOARD
# --------------------------------------------------

@app.route("/dashboard")
def dashboard():
    all_reviews = store.list_reviews()

    totals = summarize(all_reviews)
    totals["total"] = totals["review_count"]
    totals["open_cases"] = sum(r["follow_up_status"] == "Open" for r in all_reviews)

    satisfaction = round(100 * totals["positive"] / totals["total"]) if totals["total"] else 0

    at_risk = [
        {**r, "product_name": PRODUCT_BY_ID.get(r["product_id"], {}).get("name", "Unknown")}
        for r in all_reviews if r["sentiment"] == "Negative"
    ]
    at_risk.sort(key=lambda r: r["follow_up_status"] != "Open")

    return render_template("dashboard.html", totals=totals, satisfaction=satisfaction,
                           products=product_stats(all_reviews), at_risk=at_risk,
                           storage=store.name)


@app.route("/dashboard/resolve/<int:review_id>", methods=["POST"])
def resolve(review_id):
    store.mark_contacted(review_id)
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

    # Save to the text_analyses table (same as the original SmartText AI)
    analysis_id = None
    try:
        analysis_id = store.save_text_analysis({
            "input_text": text,
            "sentiment": sentiment,
            "polarity": polarity,
            "subjectivity": subjectivity,
        })
    except Exception:
        app.logger.exception("Saving text analysis failed")

    return jsonify({
        "analysis_id": analysis_id,
        "sentiment": sentiment,
        "polarity": polarity,
        "subjectivity": subjectivity,
        "word_count": len(text.split()),
        "character_count": len(text),
        "retention_action": retention_action(sentiment)["action"],
    })


@app.route("/health")
def health():
    return jsonify({"status": "ok", "storage": store.name})


if __name__ == "__main__":
    app.run(
        host=os.getenv("HOST", "127.0.0.1"),
        port=int(os.getenv("PORT", "5000")),
        debug=os.getenv("FLASK_DEBUG", "0") == "1"
    )
