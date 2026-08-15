from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression


TRAINING_TEXT = [
    "large pothole on road",
    "road is damaged",
    "broken street road",
    "deep pothole near bus stop",
    "garbage overflowing",
    "garbage pile on street",
    "waste not collected",
    "dustbin is full",
    "drain is blocked",
    "drainage water overflowing",
    "sewer blockage",
    "water from drain",
    "street light is broken",
    "electricity pole damaged",
    "road light not working",
    "street lamp is not working",
    "water pipe is leaking",
    "water leakage on street",
    "broken water pipeline",
    "water is being wasted"
]

TRAINING_LABELS = [
    "ROAD",
    "ROAD",
    "ROAD",
    "ROAD",
    "SANITATION",
    "SANITATION",
    "SANITATION",
    "SANITATION",
    "DRAINAGE",
    "DRAINAGE",
    "DRAINAGE",
    "DRAINAGE",
    "ELECTRICITY",
    "ELECTRICITY",
    "ELECTRICITY",
    "ELECTRICITY",
    "WATER",
    "WATER",
    "WATER",
    "WATER"
]


vectorizer = TfidfVectorizer(
    lowercase=True,
    ngram_range=(1, 2)
)

X = vectorizer.fit_transform(TRAINING_TEXT)

model = LogisticRegression(
    max_iter=1000
)

model.fit(X, TRAINING_LABELS)


def predict_category(text: str):
    transformed_text = vectorizer.transform([text])

    prediction = model.predict(
        transformed_text
    )[0]

    probabilities = model.predict_proba(
        transformed_text
    )[0]

    confidence = float(max(probabilities))

    return {
        "category": prediction,
        "confidence": round(confidence, 3)
    }