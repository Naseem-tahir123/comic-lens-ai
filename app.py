import streamlit as st
import os
import tempfile
import zipfile
import csv
from PIL import Image
from ultralytics import YOLO
from text_extraction import extract_texts_from_image
from translation_matching import load_translations
from image_processing import process_image

# Google Drive fonts path (update if your path is different)
DRIVE_FONTS_DIR = "fonts"

# Hardcoded Gemini API Key
GEMINI_API_KEY = st.secrets["GEMINI_API_KEY"]

# Streamlit App Configuration
st.set_page_config(page_title="Comic Translation Pipeline", layout="wide")

# Main Interface
st.title("Comic Translation Pipeline")

# Step 1: Extract texts to CSV
st.header("Step 1: Extract Texts from ZIP")
zip_file_extract = st.file_uploader("Upload Comic ZIP for Text Extraction", type=["zip"], key="extract_zip")

if st.button("Extract Texts to CSV") and zip_file_extract:
    with tempfile.TemporaryDirectory() as tmp_dir:
        # Save uploaded ZIP
        zip_path = os.path.join(tmp_dir, zip_file_extract.name)
        with open(zip_path, "wb") as f:
            f.write(zip_file_extract.getbuffer())

        # Extract ZIP contents
        input_dir = os.path.join(tmp_dir, "input_images")
        os.makedirs(input_dir, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(input_dir)

        # Load YOLO model
        model = YOLO("model/comic-text-segmenter.pt")

        # Collect all texts
        all_texts = []
        image_extensions = ('.jpg', '.jpeg', '.png')
        for root, _, files in os.walk(input_dir):
            for file in files:
                if file.lower().endswith(image_extensions):
                    img_path = os.path.join(root, file)
                    texts = extract_texts_from_image(img_path, model, GEMINI_API_KEY)
                    all_texts.extend(texts)

        # Create CSV
        csv_output = os.path.join(tmp_dir, "extracted_texts.csv")
        with open(csv_output, 'w', encoding='utf-8', newline='') as f:
            writer = csv.writer(f)
            writer.writerow(["original","translated"])
            for text in all_texts:
                if text:  # Skip empty texts
                    writer.writerow([text])

        # Offer CSV for download
        with open(csv_output, "rb") as f:
            st.download_button(
                label="Download Extracted Texts CSV",
                data=f,
                file_name="extracted_texts.csv",
                mime="text/csv"
            )

# Step 2: Apply translations
st.header("Step 2: Apply Translations")
zip_file_translate = st.file_uploader("Upload Comic ZIP for Translation", type=["zip"], key="translate_zip")
csv_file_translate = st.file_uploader("Upload Translated CSV", type=["csv"], key="translate_csv")

selected_font = None
font_files = []

if os.path.exists(DRIVE_FONTS_DIR):
    font_files = [f for f in os.listdir(DRIVE_FONTS_DIR)
                  if f.lower().endswith(('.ttf', '.otf'))]

    selected_font = st.selectbox("Select Font", font_files)
else:
    st.error("Font is not found")
# font_mapping = {
#     "Tahoma Regular": "TAHOMAB0.TTF",
#     "Tahoma Regular": "Tahoma Regular font.ttf",
#     "Times New Roman Bold Italic": "times new roman bold italic.ttf",
#     "Times New Roman Bold": "times new roman bold.ttf",
#     "Times New Roman Italic": "times new roman italic.ttf",
#     "Times New Roman": "times new roman.ttf"
# }


# selected_font = None
# font_files = []

# DRIVE_FONTS_DIR = "fonts"  # Change this to your fonts directory

# if os.path.exists(DRIVE_FONTS_DIR):
#     font_files = [f for f in os.listdir(DRIVE_FONTS_DIR) if f.lower().endswith(('.ttf', '.otf'))]
#     available_fonts = [name for name, file in font_mapping.items() if file in font_files]

#     # Apply CSS to control dropdown width
#     st.markdown(
#         """
#         <style>
#         div[data-baseweb="select"] {
#             width: 200px !important;  /* Adjust width as needed */
#         }
#         </style>
#         """,
#         unsafe_allow_html=True
#     )

#     selected_font_name = st.selectbox("Select Font",  font_files)
# else:
#     st.error("Font directory not found")

if st.button("Apply Translations") and zip_file_translate and csv_file_translate and selected_font:
    font_path = os.path.join(DRIVE_FONTS_DIR, selected_font)

    with tempfile.TemporaryDirectory() as tmp_dir:
        # Save uploaded files
        zip_path = os.path.join(tmp_dir, zip_file_translate.name)
        with open(zip_path, "wb") as f:
            f.write(zip_file_translate.getbuffer())

        csv_path = os.path.join(tmp_dir, csv_file_translate.name)
        with open(csv_path, "wb") as f:
            f.write(csv_file_translate.getbuffer())

        # Extract ZIP contents
        input_dir = os.path.join(tmp_dir, "input_images")
        os.makedirs(input_dir, exist_ok=True)
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(input_dir)

        # Prepare output directory
        output_dir = os.path.join(tmp_dir, "processed_output")
        os.makedirs(output_dir, exist_ok=True)

        # Process images
        image_extensions = ('.jpg', '.jpeg', '.png')
        image_paths = []
        for root, _, files in os.walk(input_dir):
            for file in files:
                if file.lower().endswith(image_extensions):
                    image_paths.append(os.path.join(root, file))

        if not image_paths:
            st.error("No valid images found in ZIP file")
            st.stop()

        processed_count = 0
        errors = []

        with st.spinner(f"Processing {len(image_paths)} images..."):
            for img_path in image_paths:
                try:
                    base_name = os.path.basename(img_path)
                    name, ext = os.path.splitext(base_name)
                    output_path = os.path.join(output_dir, f"{name}_processed{ext}")

                    process_image(
                        input_path=img_path,
                        output_path=output_path,
                        model_path="model/comic-text-segmenter.pt",
                        font_path=font_path,
                        csv_path=csv_path,
                        api_key = GEMINI_API_KEY,
                        match_threshold=0.7
                    )
                    processed_count += 1
                except Exception as e:
                    errors.append(f"Error processing {base_name}: {str(e)}")

        # Create result ZIP with only images
        output_zip_path = os.path.join(tmp_dir, "processed_results.zip")
        with zipfile.ZipFile(output_zip_path, 'w') as zipf:
            for root, _, files in os.walk(output_dir):
                for file in files:
                    if file.lower().endswith(image_extensions):  # Only include image files
                        file_path = os.path.join(root, file)
                        arcname = os.path.relpath(file_path, output_dir)
                        zipf.write(file_path, arcname)

        # Show results
        if processed_count > 0:
            st.success(f"Successfully processed {processed_count} images!")
            with open(output_zip_path, "rb") as f:
                st.download_button(
                    label="Download Translated Comics",
                    data=f,
                    file_name="translated_comics.zip",
                    mime="application/zip"
                )

        if errors:
            st.error("Errors occurred during processing:")
            for error in errors:
                st.write(error)
