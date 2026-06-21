import re

COMMON_LAB_TERMS = {
    "hemoglobin": "Protein in red blood cells that carries oxygen. Low levels suggest anemia.",
    "glucose": "Blood sugar level. High levels can indicate diabetes or pre-diabetes.",
    "creatinine": "Waste product filtered by kidneys. High levels may indicate kidney issues.",
    "wbcs": "White blood cells that fight infection. High counts suggest your body is fighting something.",
    "rbcs": "Red blood cells that carry oxygen. Necessary for energy and tissue health.",
    "platelets": "Cells that help blood clot. Low levels increase risk of bleeding.",
    "sodium": "Electrolyte that helps balance water in and out of cells.",
    "potassium": "Crucial for heart function and muscle contraction.",
    "cholesterol": "Fat-like substance in blood. High levels can block arteries.",
    "triglycerides": "Type of fat in blood. High levels increase risk of heart disease.",
    "chaperone": "Protein that helps other proteins fold correctly.",
    "tsh": "Thyroid stimulating hormone. Measures thyroid function.",
    "alt": "Liver enzyme. High levels can indicate liver damage.",
    "ast": "Liver enzyme. Also indicates liver or muscle health.",
    "bilirubin": "Yellow pigment from breakdown of red cells. High levels suggest liver/bile issues.",
    "glucose fasting": "Blood sugar measured after not eating for 8-12 hours. Used to screen for diabetes.",
    "diabetes mellitus": "A condition where the body cannot properly process glucose for energy.",
    "fasting glucose": "Measures blood sugar level after an overnight fast."
}

def get_medical_explanation(term: str) -> str:
    term_lower = term.lower().strip()
    
    # Check for direct match or partial match
    for key, value in COMMON_LAB_TERMS.items():
        if key in term_lower or term_lower in key:
            return value
    return ""

def check_numeric_status(result_str: str, range_str: str) -> str:
    """
    Deterministically check if a result is within range without AI.
    Example: result='14.5', range='13.5-17.5' -> 'Normal'
    """
    try:
        # Extract first number from result (handle "14.5 g/dL" -> 14.5)
        res_match = re.search(r"(\d+\.?\d*)", result_str)
        if not res_match:
            return "Unknown"
        res_val = float(res_match.group(1))
        
        # Extract lower and upper from range (handle "13.5-17.5" or "13.5 to 17.5")
        range_match = re.findall(r"(\d+\.?\d*)", range_str)
        if len(range_match) >= 2:
            low = float(range_match[0])
            high = float(range_match[1])
            if res_val < low: return "Low"
            if res_val > high: return "High"
            return "Normal"
        elif len(range_match) == 1:
            # Handle cases like "< 5.0"
            if "<" in range_str:
                if res_val < float(range_match[0]): return "Normal"
                return "High"
            if ">" in range_str:
                if res_val > float(range_match[0]): return "Normal"
                return "Low"
                
    except:
        pass
    return "Unknown"
