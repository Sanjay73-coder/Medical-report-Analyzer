import pytesseract
from PIL import Image
import os

# 🔴 WINDOWS USERS: If you get a "TesseractNotFoundError", uncomment the line below 
# and make sure it points to your actual tesseract.exe path:
pytesseract.pytesseract.tesseract_cmd = r'C:\Program Files\Tesseract-OCR\tesseract.exe'

def parse_medical_report(image_path):
    """
    Reads a lab report image and groups text tokens by their vertical (Y) coordinates
    to perfectly reconstruct table rows without scrambling the data.
    """
    if not os.path.exists(image_path):
        print(f"❌ Error: Image not found at {image_path}")
        return None

    print(f"🔄 Scanning document structure for: {image_path}...\n")
    
    # 1. Open the image using Pillow
    img = Image.open(image_path)
    
    # 2. Extract word tokens along with their exact pixel coordinates
    ocr_data = pytesseract.image_to_data(img, output_type=pytesseract.Output.DICT)
    
    rows = {}
    
    # 3. Iterate through every single word detected on the page
    for i in range(len(ocr_data['text'])):
        word = ocr_data['text'][i].strip()
        confidence = int(ocr_data['conf'][i])
        
        # Filter out empty spaces and low-confidence guesses
        if word and confidence > 40:
            y_coordinate = ocr_data['top'][i]
            x_coordinate = ocr_data['left'][i]
            
            # Group words that share roughly the same vertical level (within 10 pixels margin)
            matched_row = None
            for existing_y in rows.keys():
                if abs(existing_y - y_coordinate) < 10:  # 10-pixel alignment tolerance
                    matched_row = existing_y
                    break
            
            if matched_row is not None:
                rows[matched_row].append((x_coordinate, word))
            else:
                rows[y_coordinate] = [(x_coordinate, word)]
                
    # 4. Sort the lines from top to bottom, and words inside lines from left to right
    sorted_document = []
    for y in sorted(rows.keys()):
        sorted_words = sorted(rows[y], key=lambda item: item[0])
        line_text = " ".join([word_info[1] for word_info in sorted_words])
        sorted_document.append(line_text)
        
    return sorted_document

# --- RUN THE PARSER ENGINE ---
if __name__ == "__main__":
    import sys
    if len(sys.argv) > 1:
        image_name = sys.argv[1]
    else:
        print("❌ Error: Please provide an image path as an argument.")
        sys.exit(1)
    
    extracted_text_lines = parse_medical_report(image_name)
    
    if extracted_text_lines:
        print("🚀 --- EXTRACTED ROW-BY-ROW DATA --- 🚀")
        for line in extracted_text_lines:
            print(line)