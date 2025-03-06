import cv2
import numpy as np
from PIL import Image
from ultralytics import YOLO
import keras_ocr
import re
from io import BytesIO
import google.generativeai as genai

api_key = "AIzaSyBWYGWSokw9mUDkA2oPLRd87P__L_Vjn2Q"

def preprocess_text(text):
    """Normalize text for comparison"""
    text = text.lower()
    text = re.sub(r'[^\w\s]', '', text)  # Remove punctuation
    text = ' '.join(text.split())  # Normalize whitespace
    return text

def get_gemini_ocr(image_array, api_key):
    """Use Gemini 1.5 Flash for OCR"""
    try:
        pil_image = Image.fromarray(image_array)
        img_byte_arr = BytesIO()
        pil_image.save(img_byte_arr, format='JPEG')
        img_data = img_byte_arr.getvalue()

        genai.configure(api_key=api_key)
        model = genai.GenerativeModel('gemini-1.5-flash-002')
        response = model.generate_content(
            [
                "Extract text EXACTLY as seen in the image. Preserve spacing, punctuation and case. Do not translate or modify.",
                {"mime_type": "image/jpeg", "data": img_data}
            ]
        )
        return refine_ocr_text(' '.join([part.text for part in response.parts]))
    except Exception as e:
        print(f"Gemini OCR Error: {str(e)}")
        return ""

def refine_ocr_text(text):
    patterns = [
        r'[\x00-\x1F\x7F-\x9F]',
        r'\s{2,}',
        r'^\s+|\s+$'
    ]
    for pattern in patterns:
        text = re.sub(pattern, ' ', text)
    return text.strip()

def extract_texts_from_image(image_path, model, api_key):
    """Extract texts from an image's text bubbles"""
    image = cv2.cvtColor(cv2.imread(image_path), cv2.COLOR_BGR2RGB)
    results = model.predict(image, verbose=False)[0]
    boxes = results.boxes.xyxy.cpu().numpy()
    texts = []
    for box in boxes:
        x1, y1, x2, y2 = map(int, box)
        x1, y1 = max(x1, 0), max(y1, 0)
        x2, y2 = min(x2, image.shape[1]), min(y2, image.shape[0])
        bubble_region = image[y1:y2, x1:x2]
        if bubble_region.size == 0:
            continue
        text = get_gemini_ocr(bubble_region, api_key)
        texts.append(text.strip())
    return texts
