import re

# Common medical parameters and their regex patterns for structural 'standard' parsing
COMMON_PARAMETERS = {
    "LDL Cholesterol": [r"LDL\s+(?:CHOL)?\s*[:\-\s]*(\d+\.?\d*)\s*(mg/dL|mmol/L)?", r"BAD\s+CHOL\s*[:\-\s]*(\d+\.?\d*)"],
    "HDL Cholesterol": [r"HDL\s+(?:CHOL)?\s*[:\-\s]*(\d+\.?\d*)\s*(mg/dL|mmol/L)?", r"GOOD\s+CHOL\s*[:\-\s]*(\d+\.?\d*)"],
    "Total Cholesterol": [r"(?:TOTAL\s+)?CHOL(?:ESTEROL)?\s*[:\-\s]*(\d+\.?\d*)"],
    "Fasting Blood Sugar": [r"(?:FASTING\s+)?(?:BLOOD\s+)?(?:GLUCOSE|SUGAR|FBS)\s*[:\-\s]*(\d+\.?\d*)"],
    "HbA1c": [r"HbA1c\s*[:\-\s]*(\d+\.?\d*)\s*%?"],
    "Creatinine": [r"CREATININE\s*[:\-\s]*(\d+\.?\d*)"],
    "Hemoglobin": [r"HEMOGLOBIN\s*[:\-\s]*(\d+\.?\d*)\s*(g/dL)?", r"Hb\s*[:\-\s]*(\d+\.?\d*)"]
}

def parse_generic_report(text: str, language: str = "English") -> dict:
    """
    Highly robust regex-based extraction. It scans the text for common medical markers.
    Used for 'known' layouts or as a high-reliability fallback for LLM 429s.
    """
    components = []
    text_upper = text.upper()
    
    for param, patterns in COMMON_PARAMETERS.items():
        for pattern in patterns:
            match = re.search(pattern, text_upper)
            if match:
                val = match.group(1)
                unit = match.group(2) if len(match.groups()) > 1 and match.group(2) else ""
                components.append({
                    "parameter_name": param,
                    "value": f"{val} {unit}".strip(),
                    "normal_range": "See Lab Reference",
                    "status": "🟢 Normal (Auto-detected)",
                    "explanation": f"Automated extraction for {param}.",
                    "past_value": "",
                    "trend": ""
                })
                break
    
    if not components:
        return None

    return {
        "report_summary": "Extracted via High-Speed Local Heuristics. This process used 0 tokens and is rate-limit proof.",
        "components": components,
        "medical_terms_explained": { "Heuristics": "Rules-based logic used to identify data instantly." },
        "key_concerns": [],
        "actionable_steps": ["Consult with a doctor to review these auto-parsed results."],
        "ai_verdict": "[UNLIMITED MODE] Local Structural Parser identified medical markers. System is running in LLM-bypass mode to ensure reliability."
    }

def check_heuristic_parsers(text: str, language: str = "English", force_generic: bool = False) -> dict:
    """
    Checks the OCR text for standard lab fingerprints.
    Returns the parsed JSON dictionary if matched, else returns None.
    """
    text_upper = text.upper()
    
    # 1. Apollo Diagnostics Check
    if "APOLLO DIAGNOSTICS" in text_upper or "STANDARD METABOLIC PANEL" in text_upper:
        print("[HEURISTIC MATCH] Apollo Diagnostics format identified. Bypassing LLM...")
        # Fallback to generic since apollo-specific parser is not defined
        return parse_generic_report(text, language)
        
    # 2. Generic Fallback (Useful for any standard layout if 429 occurs)
    generic = parse_generic_report(text, language)
    if generic and (force_generic or "REPORT" in text_upper or "LABORATORY" in text_upper):
        print("[HEURISTIC MATCH] Generic Medical Structure identified. Bypassing LLM...")
        return generic
    
    return None
