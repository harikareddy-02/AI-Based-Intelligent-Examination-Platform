
import re
from difflib import SequenceMatcher


# Common words that do not carry much meaning
STOP_WORDS = {
    "the", "is", "are", "was", "were", "a", "an", "and",
    "or", "but", "of", "to", "in", "on", "for", "with",
    "by", "from", "as", "at", "it", "this", "that",
    "these", "those", "be", "been", "being", "has",
    "have", "had", "do", "does", "did", "can", "could",
    "will", "would", "should", "may", "might", "must",
    "their", "they", "them", "its", "into", "about",
    "such", "than", "then", "also", "using", "used",
    "use", "which", "who", "what", "when", "where",
    "how", "why", "while", "through", "between"
}


# Words with similar meanings are mapped to one common form
SYNONYMS = {
    "predict": {
        "predict", "prediction", "predictions",
        "predicting", "predicted", "forecast", "forecasting"
    },
    "classify": {
        "classify", "classification", "classifications",
        "classifies", "classified", "categorize", "categorizing"
    },
    "cluster": {
        "cluster", "clustering", "clusters", "clustered",
        "group", "grouping", "groups"
    },
    "recommend": {
        "recommend", "recommendation", "recommendations",
        "recommender", "suggest", "suggests", "suggestion"
    },
    "detect": {
        "detect", "detection", "detecting", "detects",
        "identify", "identifies", "identifying", "identification"
    },
    "anomaly": {
        "anomaly", "anomalies", "unusual", "abnormal"
    },
    "fraud": {
        "fraud", "fraudulent", "fraudulently"
    },
    "analyze": {
        "analyze", "analysis", "analyzing", "analyses"
    },
    "decision": {
        "decision", "decisions", "decide", "deciding"
    },
    "application": {
        "application", "applications", "applied", "apply"
    },
    "recognize": {
        "recognize", "recognition", "recognizing", "recognized"
    },
    "interest": {
        "interest", "interests"
    },
    "customer": {
        "customer", "customers"
    },
    "price": {
        "price", "prices", "pricing"
    }
}


# Common OCR mistakes found in handwritten answers
OCR_CORRECTIONS = {
    "predichng": "predicting",
    "clusteving": "clustering",
    "suggets": "suggests",
    "classificahon": "classification",
    "classiflcation": "classification",
    "recomendation": "recommendation",
    "recomendations": "recommendations",
    "anomally": "anomaly",
    "anoma1y": "anomaly",
    "inteliigence": "intelligence",
    "inteligence": "intelligence"
}


# Build a reverse lookup for synonym normalization
SYNONYM_LOOKUP = {}

for common_word, variations in SYNONYMS.items():
    for variation in variations:
        SYNONYM_LOOKUP[variation] = common_word


def normalize_word(word):
    """Correct OCR errors and normalize related words."""

    word = word.lower()

    # Correct known OCR spelling mistakes
    word = OCR_CORRECTIONS.get(word, word)

    # Remove an OCR bullet prefix only when the remaining
    # word is a recognized synonym or known OCR correction.
    if word.startswith("be") and len(word) > 5:

        possible_word = word[2:]
        possible_word = OCR_CORRECTIONS.get(
            possible_word,
            possible_word
        )

        if possible_word in SYNONYM_LOOKUP:
            word = possible_word

    # Convert synonyms into a common keyword
    if word in SYNONYM_LOOKUP:
        return SYNONYM_LOOKUP[word]

    # Handle common plural and word endings
    if len(word) > 4 and word.endswith("ies"):
        word = word[:-3] + "y"

    elif len(word) > 5 and word.endswith("ing"):
        word = word[:-3]

    elif len(word) > 4 and word.endswith("ed"):
        word = word[:-2]

    elif len(word) > 4 and word.endswith("s"):
        word = word[:-1]

    return word


def extract_keywords(text):
    """Extract meaningful normalized keywords."""

    words = re.findall(r"[a-zA-Z0-9]+", text.lower())

    keywords = set()

    for word in words:

        normalized = normalize_word(word)

        if (
            len(normalized) >= 3
            and normalized not in STOP_WORDS
        ):
            keywords.add(normalized)

    return keywords


def extract_key_points(reference_text):
    """Divide reference answers into meaningful key points."""

    # Split sentences, new lines and semicolons
    sentences = re.split(
        r"(?<=[.!?])\s+|\n+|;",
        reference_text
    )

    key_points = []
    seen_points = set()

    for sentence in sentences:

        sentence = sentence.strip()

        keywords = extract_keywords(sentence)

        if len(keywords) < 2:
            continue

        normalized = " ".join(sorted(keywords))

        if normalized not in seen_points:

            seen_points.add(normalized)

            key_points.append({
                "text": sentence,
                "keywords": keywords
            })

    return key_points


def correct_ocr_keywords(student_keywords, reference_keywords):
    """Recognize likely OCR spelling mistakes using fuzzy matching."""

    corrected_keywords = set(student_keywords)

    for student_word in student_keywords:

        if student_word in reference_keywords:
            continue

        # Avoid fuzzy matching very short words
        if len(student_word) < 5:
            continue

        best_match = None
        best_similarity = 0

        for reference_word in reference_keywords:

            if len(reference_word) < 5:
                continue

            similarity = SequenceMatcher(
                None,
                student_word,
                reference_word
            ).ratio()

            if similarity > best_similarity:
                best_similarity = similarity
                best_match = reference_word

        # Use only a sufficiently close spelling match
        if best_match and best_similarity >= 0.82:
            corrected_keywords.add(best_match)

    return corrected_keywords


def evaluate_subjective_answer(
    student_answer,
    expected_answer,
    model_answer,
    maximum_marks
):
    """
    Offline rule-based subjective evaluation.

    Includes synonym recognition, basic OCR correction
    and unique-keyword scoring.

    Examiner must verify all suggested marks.
    """

    if not student_answer or not student_answer.strip():

        return {
            "suggested_marks": 0,
            "maximum_marks": maximum_marks,
            "match_percentage": 0,
            "matched_key_points": [],
            "missed_key_points": [],
            "justification": "No answer text was available for evaluation."
        }

    # Collect available reference answers
    reference_parts = []

    if expected_answer and expected_answer.strip():
        reference_parts.append(expected_answer.strip())

    if model_answer and model_answer.strip():
        reference_parts.append(model_answer.strip())

    if not reference_parts:

        return {
            "suggested_marks": None,
            "maximum_marks": maximum_marks,
            "match_percentage": None,
            "matched_key_points": [],
            "missed_key_points": [],
            "justification": (
                "No expected answer or model answer is available. "
                "Please evaluate this answer manually."
            )
        }

    reference_text = "\n".join(reference_parts)

    key_points = extract_key_points(reference_text)

    if not key_points:

        return {
            "suggested_marks": None,
            "maximum_marks": maximum_marks,
            "match_percentage": None,
            "matched_key_points": [],
            "missed_key_points": [],
            "justification": (
                "Not enough reference content is available "
                "for reliable keyword comparison."
            )
        }

    student_keywords = extract_keywords(student_answer)

    # Collect unique reference keywords
    all_reference_keywords = set()

    for point in key_points:
        all_reference_keywords.update(point["keywords"])

    # Correct likely OCR spelling mistakes
    student_keywords = correct_ocr_keywords(
        student_keywords,
        all_reference_keywords
    )

    matched_reference_keywords = set()

    matched_points = []
    missed_points = []

    # Compare each reference key point
    for point in key_points:

        point_keywords = point["keywords"]

        matches = point_keywords.intersection(student_keywords)

        total = len(point_keywords)
        matched = len(matches)

        coverage = matched / total if total else 0

        # Store unique matched keywords for overall scoring
        matched_reference_keywords.update(matches)

        point_details = {
            "key_point": point["text"],
            "coverage_percentage": round(
                coverage * 100,
                2
            )
        }

        if coverage >= 0.4:

            point_details["matched_keywords"] = sorted(matches)

            matched_points.append(point_details)

        else:

            point_details["missing_keywords"] = sorted(
                point_keywords - student_keywords
            )

            missed_points.append(point_details)

    # Calculate overall percentage using unique keywords.
    # Repeated keywords in multiple reference sentences
    # are counted only once.
    match_percentage = (
        len(matched_reference_keywords)
        / len(all_reference_keywords) * 100
        if all_reference_keywords else 0
    )

    # Calculate suggested marks
    suggested_marks = round(
        maximum_marks * match_percentage / 100,
        2
    )

    suggested_marks = max(
        0,
        min(suggested_marks, maximum_marks)
    )

    # Generate evaluation explanation
    if match_percentage >= 80:

        justification = (
            "The answer covers most unique reference concepts "
            "with strong keyword matching."
        )

    elif match_percentage >= 60:

        justification = (
            "The answer covers several important concepts, "
            "but some reference points may be missing."
        )

    elif match_percentage >= 40:

        justification = (
            "The answer contains some relevant concepts. "
            "More important points may be missing."
        )

    elif match_percentage >= 20:

        justification = (
            "The answer has limited matching concepts. "
            "Manual examiner review is recommended."
        )

    else:

        justification = (
            "Very little keyword overlap was found. "
            "Please review the answer manually."
        )

    return {
        "suggested_marks": suggested_marks,
        "maximum_marks": maximum_marks,
        "match_percentage": round(match_percentage, 2),
        "matched_key_points": matched_points,
        "missed_key_points": missed_points,
        "justification": justification
    }
