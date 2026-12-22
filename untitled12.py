import json
import os
import re
import tempfile
import urllib.parse
import urllib.request
from PIL import Image
from spellchecker import SpellChecker
import streamlit as st
import streamlit.components.v1 as components

LIBRARY_PATH = "vocabulary_library.json"
DEFAULT_CATEGORY = "預設分類"
FLASHCARD_STATE_KEY = "_last_flashcards"

st.set_page_config(page_title="分類智慧單字庫與圖片辨識", layout="wide")


@st.cache_resource
def get_ocr_reader():
    import easyocr
    return easyocr.Reader(["en"], gpu=False, verbose=False)


def save_library_file(library):
    with open(LIBRARY_PATH, "w", encoding="utf-8") as f:
        json.dump(library, f, ensure_ascii=False, indent=4)


def load_library():
    if os.path.exists(LIBRARY_PATH):
        try:
            with open(LIBRARY_PATH, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    updated_data = {}
                    for cat, items in data.items():
                        if cat == FLASHCARD_STATE_KEY:
                            if isinstance(items, dict):
                                updated_data[cat] = items
                            continue
                        updated_items = []
                        if isinstance(items, list):
                            for item in items:
                                if isinstance(item, str):
                                    w = item.strip().lower()
                                    if w:
                                        updated_items.append({"word": w, "pos": "", "translation": ""})
                                elif isinstance(item, dict) and "word" in item:
                                    w = str(item["word"]).strip().lower()
                                    if w:
                                        updated_items.append({
                                            "word": w,
                                            "pos": str(item.get("pos", "")).strip(),
                                            "translation": str(item.get("translation", "")).strip(),
                                        })
                        updated_data[cat] = updated_items
                    if DEFAULT_CATEGORY not in updated_data:
                        updated_data[DEFAULT_CATEGORY] = []
                    return updated_data
                elif isinstance(data, list):
                    converted = []
                    for item in data:
                        if isinstance(item, str) and item.strip():
                            converted.append({"word": item.strip().lower(), "pos": "", "translation": ""})
                        elif isinstance(item, dict) and "word" in item:
                            converted.append({
                                "word": str(item["word"]).strip().lower(),
                                "pos": str(item.get("pos", "")).strip(),
                                "translation": str(item.get("translation", "")).strip(),
                            })
                    return {DEFAULT_CATEGORY: converted}
        except Exception:
            pass
    return {DEFAULT_CATEGORY: []}


def get_category_names(library):
    return [k for k in library.keys() if k != FLASHCARD_STATE_KEY]


def save_last_flashcards_to_disk(category, cards):
    library = load_library()
    library[FLASHCARD_STATE_KEY] = {
        "category": category,
        "cards": cards,
    }
    save_library_file(library)


def load_last_flashcards_from_disk():
    library = load_library()
    saved = library.get(FLASHCARD_STATE_KEY)
    if isinstance(saved, dict) and isinstance(saved.get("cards"), list) and saved["cards"]:
        return {
            "category": saved.get("category", DEFAULT_CATEGORY),
            "cards": saved["cards"],
        }
    return None


def save_to_library_detailed(detailed_items, category=DEFAULT_CATEGORY, overwrite_empty=False):
    library = load_library()
    if category not in library:
        library[category] = []

    existing_map = {item["word"].lower(): dict(item) for item in library[category]}

    for item in detailed_items:
        word = str(item.get("word", "")).strip().lower()
        if not word:
            continue
        new_trans = str(item.get("translation", "")).strip()
        new_pos = str(item.get("pos", "")).strip()

        if word in existing_map:
            if new_trans or overwrite_empty:
                existing_map[word]["translation"] = new_trans
            if new_pos or overwrite_empty:
                existing_map[word]["pos"] = new_pos
        else:
            existing_map[word] = {
                "word": word,
                "pos": new_pos,
                "translation": new_trans,
            }

    sorted_keys = sorted(existing_map.keys())
    library[category] = [existing_map[k] for k in sorted_keys]
    save_library_file(library)
    return library


def delete_from_library(word_to_remove, category=DEFAULT_CATEGORY):
    library = load_library()
    if category in library:
        library[category] = [
            item for item in library[category]
            if item["word"].lower() != word_to_remove.lower()
        ]
        save_library_file(library)
    return library


def create_new_category(new_cat_name):
    library = load_library()
    name = new_cat_name.strip()
    if name and name not in library:
        library[name] = []
        save_library_file(library)
    return library


def scan_image_for_words(image_file):
    reader = get_ocr_reader()
    with tempfile.NamedTemporaryFile(delete=False, suffix=".png") as tmp:
        img = Image.open(image_file).convert("RGB")
        img.save(tmp.name, format="PNG")
        tmp_path = tmp.name

    try:
        result = reader.readtext(tmp_path, detail=0)
    finally:
        if os.path.exists(tmp_path):
            os.remove(tmp_path)

    raw_words = []
    for word in result:
        clean = re.sub(r"[^a-zA-Z]", "", str(word)).strip()
        if len(clean) > 2:
            raw_words.append(clean.lower())

    spell = SpellChecker()
    valid_words = []
    for w in set(raw_words):
        if w in spell or spell.correction(w) == w:
            valid_words.append(w)
    return sorted(set(valid_words))


def translate_word_free(word):
    try:
        url = f"https://api.mymemory.translated.net/get?q={urllib.parse.quote(word)}&langpair=en|zh-TW"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=5) as r:
            data = json.loads(r.read().decode("utf-8"))
            translation = data.get("responseData", {}).get("translatedText", "")
            translation = re.sub(r"<[^>]+>", "", translation).strip()
            if not translation:
                translation = "(查無翻譯)"
        pos = "n./v."
        if word.endswith("ly"):
            pos = "adv."
        elif word.endswith(("tion", "ment", "ity")):
            pos = "n."
        elif word.endswith(("ful", "ive", "able")):
            pos = "adj."
        return {"word": word, "pos": pos, "translation": translation}
    except Exception:
        return {"word": word, "pos": "n./v.", "translation": "(查詢失敗)"}


def render_swipe_flashcards(flashcards, category=DEFAULT_CATEGORY):
    safe_category = json.dumps(category, ensure_ascii=False)
    safe_cards_json = json.dumps(flashcards, ensure_ascii=False)

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset='utf-8'>
    <style>
        body {{
            background-color: #f5f7fa;
            font-family: 'Segoe UI', sans-serif;
            margin: 0;
            padding: 16px;
            user-select: none;
        }}
        .top-bar {{
            display: flex;
            justify-content: center;
            align-items: center;
            gap: 12px;
            flex-wrap: wrap;
            margin-bottom: 14px;
        }}
        .counter {{
            font-size: 15px;
            font-weight: bold;
            color: #1f2937;
            background: #ffffff;
            padding: 6px 14px;
            border-radius: 999px;
            box-shadow: 0 2px 6px rgba(0,0,0,0.08);
        }}
        .nav-btn {{
            padding: 9px 18px;
            font-size: 14px;
            font-weight: bold;
            border-radius: 999px;
            border: none;
            cursor: pointer;
            color: white;
            background: linear-gradient(135deg, #4776E6, #8E54E9);
            box-shadow: 0 3px 10px rgba(71,118,230,0.25);
            transition: transform 0.15s, opacity 0.15s;
        }}
        .nav-btn:hover:not(:disabled) {{
            transform: translateY(-1px);
        }}
        .nav-btn:disabled {{
            opacity: 0.4;
            cursor: not-allowed;
        }}
        .stage {{
            display: flex;
            flex-direction: column;
            align-items: center;
            justify-content: center;
            min-height: 290px;
            touch-action: pan-y;
        }}
        .flashcard {{
            perspective: 1100px;
            width: 340px;
            max-width: 92vw;
            height: 230px;
            cursor: grab;
            position: relative;
            transition: transform 0.28s ease, opacity 0.28s ease;
        }}
        .flashcard:active {{
            cursor: grabbing;
        }}
        .card-inner {{
            position: relative;
            width: 100%;
            height: 100%;
            text-align: center;
            transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1);
            transform-style: preserve-3d;
        }}
        .flashcard.flipped .card-inner {{
            transform: rotateY(180deg);
        }}
        .card-front, .card-back {{
            position: absolute;
            width: 100%;
            height: 100%;
            backface-visibility: hidden;
            -webkit-backface-visibility: hidden;
            border-radius: 20px;
            box-shadow: 0 10px 24px rgba(0,0,0,0.14);
            display: flex;
            flex-direction: column;
            justify-content: center;
            align-items: center;
            padding: 16px;
            box-sizing: border-box;
        }}
        .card-front {{
            background: linear-gradient(135deg, #11998e, #38ef7d);
            color: white;
        }}
        .card-back {{
            background: #ffffff;
            color: #1f2937;
            transform: rotateY(180deg);
            border: 2px solid #11998e;
        }}
        .word {{
            font-size: 30px;
            font-weight: bold;
            padding: 6px 14px;
            border-radius: 10px;
            max-width: 92%;
            word-break: break-word;
            background-color: rgba(0,0,0,0.12);
        }}

