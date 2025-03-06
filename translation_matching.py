import csv
import re
from sentence_transformers import SentenceTransformer
from sklearn.metrics.pairwise import cosine_similarity

# Initialize the multilingual similarity model
similarity_model = SentenceTransformer('sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2')

def preprocess_text(text):
    """Normalize text for comparison"""
    text = text.lower()
    text = re.sub(r'[^\w\s]', '', text)  # Remove punctuation
    text = ' '.join(text.split())  # Normalize whitespace
    return text

def load_translations(csv_path):
    """Load translations with flexible encoding handling"""
    translations = []
    encodings = ['utf-8-sig', 'cp1252', 'latin-1']
    for encoding in encodings:
        try:
            with open(csv_path, mode='r', encoding=encoding) as file:
                reader = csv.DictReader(file)
                for row in reader:
                    original = preprocess_text(row['original'])
                    embedding = similarity_model.encode(original, convert_to_tensor=False)
                    translations.append({
                        'original_raw': row['original'].strip(),
                        'original_processed': original,
                        'translated': row['translated'].strip(),
                        'embedding': embedding
                    })
                return translations
        except UnicodeDecodeError:
            continue
    with open(csv_path, mode='r', encoding='utf-8', errors='replace') as file:
        reader = csv.DictReader(file)
        for row in reader:
            original = preprocess_text(row['original'])
            embedding = similarity_model.encode(original, convert_to_tensor=False)
            translations.append({
                'original_raw': row['original'].strip(),
                'original_processed': original,
                'translated': row['translated'].strip(),
                'embedding': embedding
            })
    return translations

def find_best_match(text, translations, threshold=0.6):
    """Find best match using cosine similarity"""
    processed = preprocess_text(text)
    query_embed = similarity_model.encode(processed, convert_to_tensor=False)
    best_match = None
    highest_score = 0
    for entry in translations:
        score = cosine_similarity([query_embed], [entry['embedding']])[0][0]
        if score > highest_score and score >= threshold:
            highest_score = score
            best_match = entry
            best_match['score'] = round(score * 100, 1)
    return best_match
