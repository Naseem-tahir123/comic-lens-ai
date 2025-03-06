import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFont
from ultralytics import YOLO
import keras_ocr
import re
from text_extraction import get_gemini_ocr
from translation_matching import load_translations
from translation_matching import find_best_match


api_key = "AIzaSyBWYGWSokw9mUDkA2oPLRd87P__L_Vjn2Q"
 


def inpaint_text(img_array, pipeline):
    prediction_groups = pipeline.recognize([img_array])
    mask = np.zeros(img_array.shape[:2], dtype="uint8")
    for box in prediction_groups[0]:
        x0, y0 = box[1][0]
        x1, y1 = box[1][1]
        x2, y2 = box[1][2]
        x3, y3 = box[1][3]
        padding = 5
        points = np.array([[x0 - padding, y0 - padding],
                         [x1 + padding, y1 - padding],
                         [x2 + padding, y2 + padding],
                         [x3 - padding, y3 + padding]], dtype=np.int32)
        cv2.fillPoly(mask, [points], 255)
    kernel = np.ones((3, 3), np.uint8)
    mask = cv2.dilate(mask, kernel, iterations=1)
    inpainted_img = cv2.inpaint(img_array, mask, 15, cv2.INPAINT_TELEA)
    return inpainted_img

def apply_median_filter(image, kernel_size=15):
    return cv2.medianBlur(image, kernel_size)

def fit_text_to_box(x, y, w, h, text, font_path, max_size=50, min_size=8, padding_top=2):
    for size in range(max_size, min_size-1, -1):
        font = ImageFont.truetype(font_path, size)
        temp_draw = ImageDraw.Draw(Image.new('RGB', (1,1)))
        lines = []
        words = text.split()
        current_line = []
        max_width = w * 0.95
        for word in words:
            test_line = ' '.join(current_line + [word])
            bbox = temp_draw.textbbox((0,0), test_line, font=font)
            line_width = bbox[2] - bbox[0]
            if line_width < max_width:
                current_line.append(word)
            else:
                lines.append(' '.join(current_line))
                current_line = [word]
        lines.append(' '.join(current_line))
        line_height = font.getbbox("Mg")[3] - font.getbbox("Mg")[1]
        total_height = len(lines) * line_height
        if total_height <= h * 0.95:
            y_position = y + padding_top + (h - total_height) // 2
            return lines, font, line_height, y_position
    font = ImageFont.truetype(font_path, min_size)
    return [text], font, font.getbbox("Mg")[3], y + padding_top

def process_image(input_path, output_path, model_path,api_key, font_path, csv_path, match_threshold=0.7):
    model = YOLO(model_path)
    pipeline = keras_ocr.pipeline.Pipeline()
    translations = load_translations(csv_path)
    processing_log = []
    original = cv2.cvtColor(cv2.imread(input_path), cv2.COLOR_BGR2RGB)
    working_img = original.copy()
    results = model.predict(original, verbose=False)[0]
    boxes = results.boxes.xyxy.cpu().numpy()
    for box in boxes:
        x1, y1, x2, y2 = map(int, box)
        x1, y1 = max(x1,0), max(y1,0)
        x2, y2 = min(x2,original.shape[1]), min(y2,original.shape[0])
        bubble_region = original[y1:y2, x1:x2]
        if bubble_region.size == 0: continue
        cleaned_region = inpaint_text(bubble_region, pipeline)
        working_img[y1:y2, x1:x2] = cleaned_region
    pil_img = Image.fromarray(working_img)
    draw = ImageDraw.Draw(pil_img)
    for idx, box in enumerate(boxes):
        x1, y1, x2, y2 = map(int, box)
        w, h = x2 - x1, y2 - y1
        bubble_region = original[y1:y2, x1:x2]
        text = get_gemini_ocr(bubble_region, api_key)
        text = re.sub(r'\s+', ' ', text).strip()
        if not text: continue
        best_match = find_best_match(text, translations, match_threshold)
        translated_text = best_match['translated'] if best_match else ""
        if best_match and best_match['score'] > 55:
            print(f"Matched (Score: {best_match['score']}): {best_match['original_raw']}")
        else:
            translated_text = ""
            print(f"No good match found for: {text}")
        lines, font, line_height, y_pos = fit_text_to_box(
            x1, y1, w, h, translated_text, font_path
        )
        for line in lines:
            bbox = draw.textbbox((x1, y_pos), line, font=font)
            text_w = bbox[2] - bbox[0]
            draw.text(
                (x1 + (w - text_w)//2, y_pos),
                line,
                font=font,
                fill="black"
            )
            y_pos += line_height
        processing_log.append({
            "region": idx+1,
            "coordinates": f"({x1},{y1})-({x2},{y2})",
            "original": text,
            "translated": translated_text,
            "score": best_match['score'] if best_match else 0
        })
    pil_img.save(output_path)
    return processing_log
