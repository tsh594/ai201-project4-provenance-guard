def generate_label(confidence):
    """
    Returns a tuple: (attribution, label_text)
    attribution: "likely_ai", "uncertain", "likely_human"
    """
    if confidence >= 0.7:
        return ("likely_ai", "This content appears to be AI-generated. We are highly confident in this assessment.")
    elif confidence <= 0.3:
        return ("likely_human", "This content appears to be human-written. We are highly confident in this assessment.")
    else:
        return ("uncertain", "We could not determine if this content was written by a human or AI. This is a low‑confidence classification.")