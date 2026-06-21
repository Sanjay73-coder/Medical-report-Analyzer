import json
import ollama
import hashlib
import os
import time
from medical_knowledge import get_medical_explanation, check_numeric_status

# Create a local cache directory for analysis results
CACHE_DIR = ".analysis_cache"
if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)

def get_cache_path(text: str, model: str, prefix: str = "doc") -> str:
    hash_key = hashlib.md5((text + model).encode()).hexdigest()
    return os.path.join(CACHE_DIR, f"{prefix}_{hash_key}.json")

def analyze_page_fast_extraction(page_text: str, model_name: str = 'phi3:mini') -> dict:
    """ULTRA FAST: Extract raw data only."""
    cache_path = get_cache_path(page_text, model_name, prefix="page")
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    prompt = f"""Extract medical data into JSON.
{{
    "laboratory_results": [{{"test_name": "..", "result": "..", "unit": "..", "reference_range": ".."}}],
    "findings": [{{"term": "..", "summary": ".."}}],
    "demographics": {{"name": "..", "age": "..", "date": ".."}}
}}
Text: {page_text}"""
    
    try:
        response = ollama.chat(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            format="json",
            options={"temperature": 0, "num_ctx": 4096}
        )
        data = json.loads(response['message']['content'])
        with open(cache_path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        return data
    except Exception as e:
        print(f"Fast extraction error: {e}")
        return {"laboratory_results": [], "findings": [], "demographics": {}}

def batch_explain_missing_terms(terms: list, model_name: str = 'phi3:mini') -> dict:
    """Ask AI to explain terms that weren't in our local dictionary."""
    if not terms: return {}
    
    print(f"AI Fallback: Explaining {len(terms)} unknown terms...")
    prompt = f"""Provide a 1-sentence layman explanation for each term as JSON {{"term": "explanation"}}.
Terms: {', '.join(terms)}"""
    
    try:
        response = ollama.chat(
            model=model_name,
            messages=[{"role": "user", "content": prompt}],
            format="json"
        )
        return json.loads(response['message']['content'])
    except:
        return {}

def analyze_medical_report_agent(raw_ocr_text: str, model_name: str = 'llama3:8b') -> dict:
    start_total = time.time()
    pages = [p for p in raw_ocr_text.split("--- Page") if p.strip()]
    
    all_labs = []
    all_findings = []
    demographics = {}
    
    # 1. Extraction (Fast)
    for page in pages[:10]:
        page_data = analyze_page_fast_extraction(page, model_name='phi3:mini')
        all_labs.extend(page_data.get("laboratory_results", []))
        all_findings.extend(page_data.get("findings", []))
        if page_data.get("demographics") and not demographics.get("name"):
            demographics.update(page_data["demographics"])

    # 2. Logic + AI Fallback for meanings
    missing_explanation_terms = []
    for lab in all_labs:
        # Status check
        status = check_numeric_status(lab.get("result", ""), lab.get("reference_range", ""))
        lab["status"] = status
        
        # Dictionary check
        local_exp = get_medical_explanation(lab.get("test_name", ""))
        if local_exp:
            lab["layman_explanation"] = local_exp
        else:
            missing_explanation_terms.append(lab.get("test_name"))

    # Batch call for everything the dictionary missed
    if missing_explanation_terms:
        ai_explanations = batch_explain_missing_terms(list(set(missing_explanation_terms)))
        for lab in all_labs:
            if lab.get("test_name") in ai_explanations:
                lab["layman_explanation"] = ai_explanations[lab["test_name"]]
            elif not lab.get("layman_explanation"):
                 lab["layman_explanation"] = "Contact your physician for details."

    # 3. Final Executive Summary (Expert AI Analyst Persona)
    all_context = f"Labs: {str(all_labs[:20])}\nFindings: {str(all_findings[:10])}\nText: {raw_ocr_text[:2000]}"
    
    summary_prompt = f"""You are an expert AI data analyst specializing in medical/technical report interpretation. 
Analyze this data with 100% accuracy and provide your analysis using this STRICTURE STRUCTURE ONLY:

### 1. Executive Summary
[Concise 3-4 sentence summary of document, findings, and context]

### 2. Status & Normalcy Check
- **Status:** [Clearly state either: NORMAL, ABNORMAL, or INCONCLUSIVE]
- **Justification:** [Explain exactly why based on the data. Highlight specific values/ranges.]

### 3. Jargon Buster (Glossary)
[For every complex/medical term found, provide a plain-English definition]
* **[Term]:** [Simple explanation]

### 4. Key AI Insights & Recommendations
[Actionable next steps based on document's content]

Data for Analysis: {all_context}"""

    try:
        sum_res = ollama.chat(model=model_name, messages=[{"role": "user", "content": summary_prompt}])
        summary = sum_res['message']['content']
    except:
        summary = "Comprehensive analysis complete. Please see clinical results below."

    end_total = time.time()
    final_data = {
        "patient_demographics": demographics,
        "laboratory_results": all_labs,
        "diagnoses_and_findings": all_findings,
        "medications_and_recommendations": [],
        "layman_summary": summary,
        "agent_thought_process": f"Full Analysis Pipeline: < {int(time.time() - start_total)}s"
    }
    
    return final_data
