import os
import pytesseract
import fitz  # PyMuPDF
from PIL import Image, ImageEnhance, ImageOps
import shutil
import hashlib
from concurrent.futures import ThreadPoolExecutor

# Update this path dynamically based on installation or environment variables
def _setup_tesseract():
    env_path = os.getenv('TESSERACT_CMD')
    if env_path:
        pytesseract.pytesseract.tesseract_cmd = env_path
    elif shutil.which("tesseract"):
        # Found in system PATH, no manual assignment needed
        pass
    else:
        # Fallback to common Windows install location
        windows_path = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
        if os.path.exists(windows_path):
            pytesseract.pytesseract.tesseract_cmd = windows_path

_setup_tesseract()

def _extract_line_by_line(img) -> str:
    """
    Enhanced line-by-line extraction with higher tolerance for medical tables.
    """
    # Pre-processing for better OCR: Increase contrast and sharpness
    img = ImageOps.grayscale(img)
    img = ImageEnhance.Contrast(img).enhance(2.0)
    img = ImageEnhance.Sharpness(img).enhance(2.0)
    
    ocr_data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    rows = {}
    
    for i in range(len(ocr_data['text'])):
        word = ocr_data['text'][i].strip()
        # Keep words with confidence > 15 (let AI filter out noise while catching all data)
        conf = int(ocr_data['conf'][i])
        if word and conf > 15: 
            y = ocr_data['top'][i]
            x = ocr_data['left'][i]
            
            # Increased tolerance (15px) to catch name and result even if slightly misaligned
            matched_y = None
            for row_y in rows.keys():
                if abs(row_y - y) <= 15:
                    matched_y = row_y
                    break
            
            if matched_y is not None:
                rows[matched_y].append((x, word))
            else:
                rows[y] = [(x, word)]
    
    # Sort rows by Y coordinate, then words within rows by X coordinate
    full_text = []
    for y in sorted(rows.keys()):
        sorted_row = sorted(rows[y], key=lambda item: item[0])
        line = " ".join([w[1] for w in sorted_row])
        full_text.append(line)
        
    return "\n".join(full_text)

def _get_ocr_cache_path(samples: bytes) -> str:
    hash_key = hashlib.md5(samples).hexdigest()
    return os.path.join(".analysis_cache", f"ocr_{hash_key}.txt")

def _process_page(page_num, doc):
    """Worker function for parallel OCR with high resolution."""
    page = doc.load_page(page_num)
    
    # Try direct text extraction first
    text = page.get_text().strip()
    if len(text) > 50:
        return f"\n--- Page {page_num + 1} (Digital) ---\n{text}"
    
    # Check OCR cache
    pix = page.get_pixmap(matrix=fitz.Matrix(1.5, 1.5)) 
    cache_path = _get_ocr_cache_path(pix.samples)
    if os.path.exists(cache_path):
        with open(cache_path, "r", encoding="utf-8") as f:
            return f"\n--- Page {page_num + 1} (Cached OCR) ---\n{f.read()}"
    
    mode = "RGBA" if pix.alpha else "RGB"
    img = Image.frombytes(mode, [pix.width, pix.height], pix.samples)
    
    ocr_text = _extract_line_by_line(img)
    
    # Save to cache
    try:
        with open(cache_path, "w", encoding="utf-8") as f:
            f.write(ocr_text)
    except:
        pass
        
    return f"\n--- Page {page_num + 1} (High-Res OCR) ---\n{ocr_text}"

def extract_text_from_report(file_path: str) -> str:
    """
    Generalized function to extract text from a medical report (PDF or Image).
    Uses direct extraction for text-based PDFs and parallelized OCR for scanned docs.
    """
    if not os.path.exists(file_path):
        raise FileNotFoundError(f"File not found: {file_path}")

    file_ext = file_path.lower().split('.')[-1] if '.' in file_path else ""

    try:
        if file_ext == 'pdf':
            doc = fitz.open(file_path)
            num_pages = len(doc)
            
            # Use ThreadPoolExecutor for parallel processing
            # Optimal number of workers depends on CPU, but 4 is a safe default for local LLM rigs
            with ThreadPoolExecutor(max_workers=4) as executor:
                results = list(executor.map(lambda i: _process_page(i, doc), range(num_pages)))
            
            return "".join(results).strip()
        else:
            # For images, just single processing
            img = Image.open(file_path)
            
            # Check cache
            with open(file_path, "rb") as f:
                img_bytes = f.read()
            cache_path = _get_ocr_cache_path(img_bytes)
            if os.path.exists(cache_path):
                with open(cache_path, "r", encoding="utf-8") as f:
                    return f.read().strip()

            # Pre-processing: Convert to grayscale for faster/more accurate OCR
            img = img.convert('L') 
            ocr_text = _extract_line_by_line(img).strip()
            
            # Save cache
            try:
                with open(cache_path, "w", encoding="utf-8") as f:
                    f.write(ocr_text)
            except:
                pass
            return ocr_text
            
    except Exception as e:
        return f"Error during OCR extraction: {str(e)}"
