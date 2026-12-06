
const textInput = document.getElementById("textInput");
const analyzeBtn = document.getElementById("analyzeBtn");
const clearBtn = document.getElementById("clearBtn");

const wordCount = document.getElementById("wordCount");
const charCount = document.getElementById("charCount");
const errorMessage = document.getElementById("errorMessage");
const results = document.getElementById("results");


// Update word and character counts
textInput.addEventListener("input", () => {
    const text = textInput.value;

    const words = text.trim()
        ? text.trim().split(/\s+/).length
        : 0;

    wordCount.textContent = `${words} words`;
    charCount.textContent = `${text.length} characters`;

    errorMessage.textContent = "";
});


// Clear text and results
clearBtn.addEventListener("click", () => {
    textInput.value = "";

    wordCount.textContent = "0 words";
    charCount.textContent = "0 characters";

    errorMessage.textContent = "";
    results.classList.add("hidden");
});


// Analyze text using Flask API
analyzeBtn.addEventListener("click", async () => {

    const text = textInput.value.trim();

    if (!text) {
        errorMessage.textContent = "Please enter some text first.";
        return;
    }

    analyzeBtn.disabled = true;
    analyzeBtn.textContent = "Analyzing...";

    errorMessage.textContent = "";

    try {

        const response = await fetch("/api/analyze", {
            method: "POST",
            headers: {
                "Content-Type": "application/json"
            },
            body: JSON.stringify({ text: text })
        });

        const data = await response.json();

        if (!response.ok) {
            throw new Error(data.error || "Analysis failed.");
        }

        // Display results
        document.getElementById("sentimentValue").textContent =
            data.sentiment;

        document.getElementById("polarityValue").textContent =
            Number(data.polarity).toFixed(2);

        document.getElementById("subjectivityValue").textContent =
            Number(data.subjectivity).toFixed(2);

        document.getElementById("resultWordCount").textContent =
            data.word_count;

        document.getElementById("sentimentBadge").textContent =
            data.sentiment;

        document.getElementById("polarityLabel").textContent =
            data.sentiment;

        document.getElementById("saveMessage").textContent =
            `If this were a product review, ShopSense would trigger: ${data.retention_action}.` +
            (data.analysis_id ? ` Saved to database (ID ${data.analysis_id}).` : "");

        // Sentiment badge colors
        const badge = document.getElementById("sentimentBadge");

        const sentimentColors = {
            Positive: ["#E8EDE6", "#657365"],
            Negative: ["#F5E5E2", "#A33B35"],
            Neutral: ["#EAE7DF", "#777970"]
        };

        const colors = sentimentColors[data.sentiment] || sentimentColors.Neutral;

        badge.style.backgroundColor = colors[0];
        badge.style.color = colors[1];

        // Update polarity marker
        const polarity = Math.max(
            -1,
            Math.min(1, Number(data.polarity))
        );

        const markerPosition = ((polarity + 1) / 2) * 100;

        document.getElementById("polarityMarker").style.left =
            `${markerPosition}%`;

        // Display results
        results.classList.remove("hidden");

        results.scrollIntoView({
            behavior: "smooth",
            block: "start"
        });

    } catch (error) {

        errorMessage.textContent = error.message;

    } finally {

        analyzeBtn.disabled = false;
        analyzeBtn.textContent = "Analyse text ↗";

    }
});
