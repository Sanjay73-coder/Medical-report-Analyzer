print("Entering gemini_agent.py...")
import google.generativeai as genai
print("google.generativeai imported")
from pydantic import BaseModel, Field
from typing import Dict, List
from PIL import Image
print("PIL imported")
import fitz  # PyMuPDF
print("fitz imported")
import os
import json
import io
import time
import hashlib
from dotenv import load_dotenv
print("dotenv imported")

load_dotenv()
print("dotenv loaded")

# --- KEY ROTATION SYSTEM ---
def _load_keys():
    keys = []
    primary = os.getenv("GOOGLE_API_KEY")
    if primary:
        keys.append(primary)
    for i in range(1, 11):
        k = os.getenv(f"GEMINI_KEY_{i}")
        if k:
            keys.append(k)
    return keys

AVAILABLE_KEYS = _load_keys()
print(f"Loaded {len(AVAILABLE_KEYS)} API key(s)")

# Initialize with first key
if AVAILABLE_KEYS:
    genai.configure(api_key=AVAILABLE_KEYS[0])

MODELS_TO_TRY = [
    'gemini-3.5-flash',
    'gemini-3.1-flash-lite',
    'gemini-2.5-flash',
    'gemini-2.0-flash',
]

THROTTLED_KEYS = {}

# --- PYDANTIC SCHEMA ---
class ComponentResult(BaseModel):
    parameter_name: str = Field(description="Name of the test + what it does in the body")
    value: str = Field(description="The numeric value and unit")
    normal_range: str = Field(description="The reference range")
    status: str = Field(description="Must be one of: 🔴 High, 🟡 Borderline, 🟢 Normal, 🔵 Low")
    explanation: str = Field(description="Simple one-line explanation of what it means")
    past_value: str = Field(description="The test value from the past report, if provided. Empty string otherwise.")
    trend: str = Field(description="How the value changed since the past report. Empty string if no past value.")

class KeyConcern(BaseModel):
    flagged_item: str = Field(description="The parameter name")
    rationale: str = Field(description="Explanation starting with 'This is flagged because...'")

class DocumentAnalysis(BaseModel):
    report_summary: str = Field(description="2-3 line summary of what was tested, why it matters, and overall health.")
    components: List[ComponentResult] = Field(description="List of all medical parameters found.")
    medical_terms_explained: Dict[str, str] = Field(description="Plain language explanation for every complex term/jargon used.")
    key_concerns: List[KeyConcern] = Field(description="Only abnormal values highlighting why they are flagged.")
    actionable_steps: List[str] = Field(description="Actionable next steps (diet, lifestyle, specialist advice).")
    ai_verdict: str = Field(description="Honest 1-sentence assessment.")

# --- CACHE SETUP ---
CACHE_DIR = ".analysis_cache"
if not os.path.exists(CACHE_DIR):
    os.makedirs(CACHE_DIR)

def get_multimodal_cache_path(file_paths: List[str], language: str = "English") -> str:
    hasher = hashlib.md5()
    hasher.update(language.encode("utf-8"))
    for path in file_paths:
        if os.path.exists(path):
            with open(path, "rb") as f:
                hasher.update(f.read())
    return os.path.join(CACHE_DIR, f"multimodal_{hasher.hexdigest()}.json")

# --- IMAGE EXTRACTION ---
def get_images_from_file(file_path: str) -> List[Image.Image]:
    """Converts a PDF or image file into a list of PIL Images, highly compressed and downscaled."""
    ext = file_path.lower().split('.')[-1] if '.' in file_path else ''
    images = []
    
    def _optimize_image(img: Image.Image) -> Image.Image:
        if img.mode == "RGBA":
            # Add white background for transparent images
            bg = Image.new("RGB", img.size, (255, 255, 255))
            bg.paste(img, mask=img.split()[3])
            img = bg
        elif img.mode != "RGB":
            img = img.convert("RGB")
            
        if img.width > 1200 or img.height > 1200:
            img.thumbnail((1200, 1200), Image.Resampling.LANCZOS)
        
        # Squeeze down dynamically to JPEG payload to radically cut network overhead
        output = io.BytesIO()
        img.save(output, format="JPEG", quality=80)
        output.seek(0)
        return Image.open(output)

    if ext == 'pdf':
        doc = fitz.open(file_path)
        # We don't need 1.5 zoom if we are just going to compress it. PyMuPDF renders fast at standard.
        for i in range(len(doc)):
            page = doc.load_page(i)
            # 1.25x represents standard HD scan reading
            pix = page.get_pixmap(matrix=fitz.Matrix(1.25, 1.25))
            mode = "RGBA" if pix.alpha else "RGB"
            img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
            images.append(_optimize_image(img))
    else:
        img = Image.open(file_path)
        images.append(_optimize_image(img))
        
    return images

# --- MAIN ANALYSIS FUNCTION ---
def analyze_document_multimodal(file_paths: List[str], past_file_paths: List[str] = None, language: str = "English") -> dict:
    print(f"DEBUG: Entering analyze_document_multimodal with {len(file_paths)} files")
    if past_file_paths is None:
        past_file_paths = []

    all_files = file_paths + past_file_paths

    # Check Cache
    cache_path = get_multimodal_cache_path(all_files, language)
    if os.path.exists(cache_path):
        print(f"CACHE HIT: Loading from {cache_path}")
        with open(cache_path, "r", encoding="utf-8") as f:
            return json.load(f)

    try:
        content_payload = []

        if past_file_paths:
            content_payload.append("PAST REPORT(S) - Used ONLY as a baseline for comparison:")
            for path in past_file_paths:
                print(f"Loading past file: {path}")
                content_payload.extend(get_images_from_file(path))

        content_payload.append("CURRENT REPORT(S) - Analyze these medical document pages:")
        for path in file_paths:
            print(f"Loading current file: {path}")
            content_payload.extend(get_images_from_file(path))

        prompt_text = f"""Analyze these medical document pages thoroughly.
You are a senior medical data analyst. Provide a clear, patient-friendly report.
ALL text (explanations, summaries, action steps) must be in: {language}.
Do NOT translate medical parameter names (like LDL, HbA1c) — keep those in English.

For 'components': list EVERY single parameter in the CURRENT report.
If past reports were provided, fill 'past_value' and 'trend' by comparing.
Otherwise leave 'past_value' and 'trend' as empty strings.

For 'status': use exactly: 🔴 High, 🟡 Borderline, 🟢 Normal, 🔵 Low.
For 'key_concerns': only list abnormal values with why they matter.
For 'actionable_steps': give concrete diet/lifestyle/specialist advice.
Use NO technical jargon in final explanations."""

        content_payload.append(prompt_text)

        print(f"DEBUG: Payload ready with {len(content_payload)} items")

        if not AVAILABLE_KEYS:
            return {"error": "TRIGGER_LOCAL_HEURISTIC", "details": "No API keys configured."}

        print(f"DEBUG: Trying {len(AVAILABLE_KEYS)} key(s) across {len(MODELS_TO_TRY)} models")
        last_error = None

        for current_api_key in AVAILABLE_KEYS:
            if not current_api_key:
                continue
                
            if time.time() < THROTTLED_KEYS.get(current_api_key, 0):
                print(f"DEBUG: Skipping key {current_api_key[:8]}... (Throttled for {int(THROTTLED_KEYS[current_api_key] - time.time())}s)")
                continue

            print(f"DEBUG: Switching to key: {current_api_key[:8]}...****")
            genai.configure(api_key=current_api_key)

            for model_name in MODELS_TO_TRY:
                print(f"DEBUG: Trying model: {model_name}...")
                try:
                    model = genai.GenerativeModel(model_name)
                    response = model.generate_content(
                        content_payload,
                        generation_config=genai.types.GenerationConfig(
                            response_mime_type="application/json",
                            response_schema=DocumentAnalysis,
                        ),
                    )

                    if response and response.text:
                        print(f"DEBUG: SUCCESS with {model_name}!")
                        result = json.loads(response.text)
                        final_result = {
                            "report_summary": result.get("report_summary", ""),
                            "components": result.get("components", []),
                            "medical_terms_explained": result.get("medical_terms_explained", {}),
                            "key_concerns": result.get("key_concerns", []),
                            "actionable_steps": result.get("actionable_steps", []),
                            "ai_verdict": result.get("ai_verdict", ""),
                        }
                        # Save to cache
                        with open(cache_path, "w", encoding="utf-8") as f:
                            json.dump(final_result, f)
                        return final_result

                except Exception as e:
                    error_str = str(e).lower()
                    last_error = str(e)
                    print(f"DEBUG: Error with {model_name}: {str(e)[:300]}")
                    if any(x in error_str for x in ["429", "quota", "exhausted", "resource_exhausted"]):
                        print(f"Quota exceeded for {model_name}, throttling key for 60 seconds...")
                        THROTTLED_KEYS[current_api_key] = time.time() + 60
                        break # Break model loop, this key is completely dead for 60s
                    continue  # Otherwise, try next model on this key

        return {
            "error": "TRIGGER_LOCAL_HEURISTIC",
            "details": f"All keys and models exhausted. Last error: {last_error}"
        }

    except Exception as e:
        import traceback
        traceback.print_exc()
        return {
            "error": f"Failed during Gemini Multimodal Analysis: {str(e)}",
            "report_summary": "Error analyzing file: " + str(e),
            "components": [],
            "medical_terms_explained": {},
            "key_concerns": [],
            "actionable_steps": [],
            "ai_verdict": "System error encountered."
        }
