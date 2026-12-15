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
                    if updated_data:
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


def save_to_library_detailed(detailed_items, category=DEFAULT_CATEGORY):
    library = load_library()
    if category not in library:
        library[category] = []

    existing_map = {item["word"].lower(): dict(item) for item in library[category]}

    for item in detailed_items:
        word = str(item.get("word", "")).strip().lower()
        if not word:
            continue
        if word in existing_map:
            if item.get("translation"):
                existing_map[word]["translation"] = str(item["translation"]).strip()
            if item.get("pos"):
                existing_map[word]["pos"] = str(item["pos"]).strip()
        else:
            existing_map[word] = {
                "word": word,
                "pos": str(item.get("pos", "")).strip(),
                "translation": str(item.get("translation", "")).strip(),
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


def render_web_flashcards(flashcards, category=DEFAULT_CATEGORY):
    safe_category = json.dumps(category, ensure_ascii=False)
    cards_html = ""
    for card in flashcards:
        word = str(card.get("word", "")).replace("<", "&lt;").replace(">", "&gt;")
        pos = str(card.get("pos", "")).replace("<", "&lt;").replace(">", "&gt;")
        trans = str(card.get("translation", "")).replace("<", "&lt;").replace(">", "&gt;")
        cards_html += f"""
        <div class='flashcard' onclick='flipCard(event, this)'>
            <div class='card-inner'>
                <div class='card-front'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='word' contenteditable='true'>{word}</div>
                    <div class='hint'>點擊翻面 👆（文字可直接點擊修改）</div>
                </div>
                <div class='card-back'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='translation' contenteditable='true'>{trans}</div>
                    <div class='pos' contenteditable='true'>{pos}</div>
                </div>
            </div>
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset='utf-8'>
    <style>
        body {{ background-color: #f5f7fa; font-family: 'Segoe UI', sans-serif; margin: 0; padding: 16px; }}
        .header-panel {{ display: flex; justify-content: center; gap: 12px; margin-bottom: 18px; flex-wrap: wrap; }}
        .btn {{
            padding: 10px 20px; font-size: 14px; font-weight: bold; border-radius: 22px;
            cursor: pointer; border: none; transition: transform 0.2s; color: white;
        }}
        .download-btn {{ background: linear-gradient(135deg, #11998e, #38ef7d); }}
        .undo-btn {{ background: linear-gradient(135deg, #FF416C, #FF4B2B); display: none; }}
        .btn:hover {{ transform: translateY(-2px); }}
        .container {{ display: flex; flex-wrap: wrap; justify-content: center; }}
        .flashcard {{ perspective: 1000px; margin: 12px; width: 220px; height: 160px; cursor: pointer; position: relative; transition: all 0.35s; }}
        .card-inner {{ position: relative; width: 100%; height: 100%; text-align: center; transition: transform 0.6s; transform-style: preserve-3d; }}
        .flashcard.flipped .card-inner {{ transform: rotateY(180deg); }}
        .card-front, .card-back {{ position: absolute; width: 100%; height: 100%; backface-visibility: hidden; border-radius: 15px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 10px; box-sizing: border-box; }}
        .card-front {{ background: linear-gradient(135deg, #11998e, #38ef7d); color: white; }}
        .card-back {{ background: white; color: #333; transform: rotateY(180deg); border: 2px solid #11998e; }}
        .word {{ font-size: 22px; font-weight: bold; padding: 2px 6px; border-radius: 4px; max-width: 90%; word-break: break-word; border: 1px dashed rgba(255,255,255,0.5); background-color: rgba(0,0,0,0.12); }}
        .pos {{ font-style: italic; color: #757575; font-size: 13px; margin-top: 6px; border: 1px dashed #ccc; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .translation {{ font-size: 17px; font-weight: bold; color: #11998e; border: 1px dashed #11998e; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .hint {{ font-size: 11px; opacity: 0.85; margin-top: 10px; }}
        .delete-btn {{
            position: absolute; top: 8px; right: 10px; background: rgba(0,0,0,0.2);
            color: white; border: none; border-radius: 50%; width: 22px; height: 22px;
            font-size: 14px; line-height: 20px; cursor: pointer; z-index: 10;
        }}
        .delete-btn:hover {{ background: rgba(255,0,0,0.75); }}
    </style>
    <script>
        let deletedCardsHistory = [];

        function flipCard(event, card) {{
            if (event.target.hasAttribute('contenteditable') || event.target.classList.contains('delete-btn')) {{
                event.stopPropagation();
                return;
            }}
            card.classList.toggle('flipped');
        }}

        function deleteCard(event, btn) {{
            event.stopPropagation();
            const card = btn.closest('.flashcard');
            if (card) {{
                const parent = card.parentNode;
                const nextSibling = card.nextSibling;
                deletedCardsHistory.push({{ element: card, parent: parent, nextSibling: nextSibling }});
                card.style.opacity = '0';
                card.style.transform = 'scale(0.8)';
                setTimeout(() => {{
                    card.remove();
                    updateUndoButtonVisibility();
                }}, 350);
            }}
        }}

        function undoDelete() {{
            const lastDeleted = deletedCardsHistory.pop();
            if (lastDeleted) {{
                const card = lastDeleted.element;
                lastDeleted.parent.insertBefore(card, lastDeleted.nextSibling);
                setTimeout(() => {{
                    card.style.opacity = '1';
                    card.style.transform = 'scale(1)';
                }}, 50);
                updateUndoButtonVisibility();
            }}
        }}

        function updateUndoButtonVisibility() {{
            const undoBtn = document.getElementById('undo-btn');
            undoBtn.style.display = deletedCardsHistory.length > 0 ? 'inline-block' : 'none';
        }}

        function saveCurrentHTML() {{
            const finalHtml = '<!DOCTYPE html>\\n' + document.documentElement.outerHTML;
            const blob = new Blob([finalHtml], {{ type: 'text/html;charset=utf-8' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'edited_flashcards_' + {safe_category} + '.html';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }}
    </script>
</head>
<body>
    <div class='header-panel'>
        <button id='undo-btn' class='btn undo-btn' onclick='undoDelete()'>↩️ 復原刪除的單字卡</button>
        <button class='btn download-btn' onclick='saveCurrentHTML()'>📥 下載 HTML 到電腦</button>
    </div>
    <div class='container'>{cards_html}</div>
</body>
</html>
"""
    components.html(html_content, height=520, scrolling=True)


# --- Session State 初始化 ---
if "page" not in st.session_state:
    st.session_state.page = "scanner"
if "input_words" not in st.session_state:
    st.session_state.input_words = ""
if "active_flashcards" not in st.session_state:
    st.session_state.active_flashcards = None
if "last_processed_upload_id" not in st.session_state:
    st.session_state.last_processed_upload_id = None

library = load_library()
categories = list(library.keys())

st.title("📂 分類智慧單字庫與圖片辨識")

nav_col1, nav_col2, nav_col3 = st.columns([1, 1, 2])
with nav_col1:
    if st.button("📷 掃描與建立字卡", use_container_width=True):
        st.session_state.page = "scanner"
        st.rerun()
with nav_col2:
    if st.button("📚 檢視分類單字庫", use_container_width=True):
        st.session_state.page = "library"
        st.rerun()

st.divider()

if st.session_state.page == "scanner":
    cat_col1, cat_col2, cat_col3 = st.columns([2, 2, 1])
    with cat_col1:
        selected_cat = st.selectbox("儲存分類", options=categories, key="scanner_cat")
    with cat_col2:
        new_cat = st.text_input("新分類名稱", placeholder="輸入新分類名稱...")
    with cat_col3:
        st.write("")
        st.write("")
        if st.button("➕ 建立", use_container_width=True):
            if new_cat.strip():
                create_new_category(new_cat.strip())
                st.success(f"已建立分類：{new_cat.strip()}")
                st.rerun()

    uploaded_img = st.file_uploader("📷 上傳並掃描新圖片", type=["png", "jpg", "jpeg"])
    if uploaded_img is not None:
        upload_id = f"{uploaded_img.name}_{uploaded_img.size}"
        if st.session_state.last_processed_upload_id != upload_id:
            with st.spinner("正在使用 EasyOCR 辨識圖片中的英文單字..."):
                scanned = scan_image_for_words(uploaded_img)
            st.session_state.last_processed_upload_id = upload_id
            if scanned:
                current_list = [w.strip().lower() for w in st.session_state.input_words.split(",") if w.strip()]
                merged = sorted(set(current_list + scanned))
                st.session_state.input_words = ", ".join(merged)
                st.success(f"成功辨識出 {len(scanned)} 個單字！")
            else:
                st.warning("圖片中未辨識到符合條件的英文單字。")

    words_text = st.text_area(
        "單字緩衝區（以英文逗號隔開）",
        value=st.session_state.input_words,
        height=110,
        placeholder="例如：apple, banana, orange",
    )
    st.session_state.input_words = words_text

    act_col1, act_col2 = st.columns(2)
    with act_col1:
        if st.button("💾 儲存至單字庫", type="secondary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("單字緩衝區為空，請先輸入單字。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                detailed_list = [
                    existing_map[w] if w in existing_map else {"word": w, "pos": "", "translation": ""}
                    for w in words
                ]
                save_to_library_detailed(detailed_list, selected_cat)
                st.success(f"已將 {len(words)} 個單字存入「{selected_cat}」！")

    with act_col2:
        if st.button("🃏 將當前單字生成字卡", type="primary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("請先輸入至少一個單字再生成字卡。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                card_data = []
                detailed_to_save = []
                with st.spinner("正在整理單字卡與查詢翻譯..."):
                    for word in words:
                        if word in existing_map and existing_map[word].get("translation"):
                            item = existing_map[word]
                        else:
                            item = translate_word_free(word)
                        card_data.append(item)
                        detailed_to_save.append(item)

                save_to_library_detailed(detailed_to_save, selected_cat)
                st.session_state.active_flashcards = {"category": selected_cat, "cards": card_data}
                st.rerun()

    if st.session_state.active_flashcards:
        st.divider()
        st.subheader(f"🃏 單字卡預覽（分類：{st.session_state.active_flashcards['category']}）")
        render_web_flashcards(
            st.session_state.active_flashcards["cards"],
            category=st.session_state.active_flashcards["category"],
        )

elif st.session_state.page == "library":
    view_cat = st.selectbox("切換單字庫", options=categories, key="view_cat")
    lib_items = load_library().get(view_cat, [])

    if not lib_items:
        st.info(f"「{view_cat}」分類中目前沒有單字。")
    else:
        for idx, item in enumerate(lib_items):
            c1, c2, c3 = st.columns([3, 2, 1])
            with c1:
                st.write(f"**{item['word']}** {item.get('pos', '')}")
            with c2:
                st.write(item.get("translation") or "(無自訂翻譯)")
            with c3:
                if st.button("🗑️", key=f"del_{view_cat}_{idx}_{item['word']}"):
                    delete_from_library(item["word"], view_cat)
                    st.rerun()

        st.divider()
        if st.button("📥 載入此分類單字至編輯區", type="primary"):
            st.session_state.input_words = ", ".join(item["word"] for item in lib_items)
            st.session_state.page = "scanner"
            st.rerun()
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
                    if updated_data:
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


def save_to_library_detailed(detailed_items, category=DEFAULT_CATEGORY):
    library = load_library()
    if category not in library:
        library[category] = []

    existing_map = {item["word"].lower(): dict(item) for item in library[category]}

    for item in detailed_items:
        word = str(item.get("word", "")).strip().lower()
        if not word:
            continue
        if word in existing_map:
            if item.get("translation"):
                existing_map[word]["translation"] = str(item["translation"]).strip()
            if item.get("pos"):
                existing_map[word]["pos"] = str(item["pos"]).strip()
        else:
            existing_map[word] = {
                "word": word,
                "pos": str(item.get("pos", "")).strip(),
                "translation": str(item.get("translation", "")).strip(),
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


def render_web_flashcards(flashcards, category=DEFAULT_CATEGORY):
    safe_category = json.dumps(category, ensure_ascii=False)
    cards_html = ""
    for card in flashcards:
        word = str(card.get("word", "")).replace("<", "&lt;").replace(">", "&gt;")
        pos = str(card.get("pos", "")).replace("<", "&lt;").replace(">", "&gt;")
        trans = str(card.get("translation", "")).replace("<", "&lt;").replace(">", "&gt;")
        cards_html += f"""
        <div class='flashcard' onclick='flipCard(event, this)'>
            <div class='card-inner'>
                <div class='card-front'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='word' contenteditable='true'>{word}</div>
                    <div class='hint'>點擊翻面 👆（文字可直接點擊修改）</div>
                </div>
                <div class='card-back'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='translation' contenteditable='true'>{trans}</div>
                    <div class='pos' contenteditable='true'>{pos}</div>
                </div>
            </div>
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset='utf-8'>
    <style>
        body {{ background-color: #f5f7fa; font-family: 'Segoe UI', sans-serif; margin: 0; padding: 16px; }}
        .header-panel {{ display: flex; justify-content: center; gap: 12px; margin-bottom: 18px; flex-wrap: wrap; }}
        .btn {{
            padding: 10px 20px; font-size: 14px; font-weight: bold; border-radius: 22px;
            cursor: pointer; border: none; transition: transform 0.2s; color: white;
        }}
        .download-btn {{ background: linear-gradient(135deg, #11998e, #38ef7d); }}
        .undo-btn {{ background: linear-gradient(135deg, #FF416C, #FF4B2B); display: none; }}
        .btn:hover {{ transform: translateY(-2px); }}
        .container {{ display: flex; flex-wrap: wrap; justify-content: center; }}
        .flashcard {{ perspective: 1000px; margin: 12px; width: 220px; height: 160px; cursor: pointer; position: relative; transition: all 0.35s; }}
        .card-inner {{ position: relative; width: 100%; height: 100%; text-align: center; transition: transform 0.6s; transform-style: preserve-3d; }}
        .flashcard.flipped .card-inner {{ transform: rotateY(180deg); }}
        .card-front, .card-back {{ position: absolute; width: 100%; height: 100%; backface-visibility: hidden; border-radius: 15px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 10px; box-sizing: border-box; }}
        .card-front {{ background: linear-gradient(135deg, #11998e, #38ef7d); color: white; }}
        .card-back {{ background: white; color: #333; transform: rotateY(180deg); border: 2px solid #11998e; }}
        .word {{ font-size: 22px; font-weight: bold; padding: 2px 6px; border-radius: 4px; max-width: 90%; word-break: break-word; border: 1px dashed rgba(255,255,255,0.5); background-color: rgba(0,0,0,0.12); }}
        .pos {{ font-style: italic; color: #757575; font-size: 13px; margin-top: 6px; border: 1px dashed #ccc; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .translation {{ font-size: 17px; font-weight: bold; color: #11998e; border: 1px dashed #11998e; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .hint {{ font-size: 11px; opacity: 0.85; margin-top: 10px; }}
        .delete-btn {{
            position: absolute; top: 8px; right: 10px; background: rgba(0,0,0,0.2);
            color: white; border: none; border-radius: 50%; width: 22px; height: 22px;
            font-size: 14px; line-height: 20px; cursor: pointer; z-index: 10;
        }}
        .delete-btn:hover {{ background: rgba(255,0,0,0.75); }}
    </style>
    <script>
        let deletedCardsHistory = [];

        function flipCard(event, card) {{
            if (event.target.hasAttribute('contenteditable') || event.target.classList.contains('delete-btn')) {{
                event.stopPropagation();
                return;
            }}
            card.classList.toggle('flipped');
        }}

        function deleteCard(event, btn) {{
            event.stopPropagation();
            const card = btn.closest('.flashcard');
            if (card) {{
                const parent = card.parentNode;
                const nextSibling = card.nextSibling;
                deletedCardsHistory.push({{ element: card, parent: parent, nextSibling: nextSibling }});
                card.style.opacity = '0';
                card.style.transform = 'scale(0.8)';
                setTimeout(() => {{
                    card.remove();
                    updateUndoButtonVisibility();
                }}, 350);
            }}
        }}

        function undoDelete() {{
            const lastDeleted = deletedCardsHistory.pop();
            if (lastDeleted) {{
                const card = lastDeleted.element;
                lastDeleted.parent.insertBefore(card, lastDeleted.nextSibling);
                setTimeout(() => {{
                    card.style.opacity = '1';
                    card.style.transform = 'scale(1)';
                }}, 50);
                updateUndoButtonVisibility();
            }}
        }}

        function updateUndoButtonVisibility() {{
            const undoBtn = document.getElementById('undo-btn');
            undoBtn.style.display = deletedCardsHistory.length > 0 ? 'inline-block' : 'none';
        }}

        function saveCurrentHTML() {{
            const finalHtml = '<!DOCTYPE html>\\n' + document.documentElement.outerHTML;
            const blob = new Blob([finalHtml], {{ type: 'text/html;charset=utf-8' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'edited_flashcards_' + {safe_category} + '.html';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }}
    </script>
</head>
<body>
    <div class='header-panel'>
        <button id='undo-btn' class='btn undo-btn' onclick='undoDelete()'>↩️ 復原刪除的單字卡</button>
        <button class='btn download-btn' onclick='saveCurrentHTML()'>📥 下載 HTML 到電腦</button>
    </div>
    <div class='container'>{cards_html}</div>
</body>
</html>
"""
    components.html(html_content, height=520, scrolling=True)


# --- Session State 初始化 ---
if "page" not in st.session_state:
    st.session_state.page = "scanner"
if "input_words" not in st.session_state:
    st.session_state.input_words = ""
if "active_flashcards" not in st.session_state:
    st.session_state.active_flashcards = None
if "last_processed_upload_id" not in st.session_state:
    st.session_state.last_processed_upload_id = None

library = load_library()
categories = list(library.keys())

st.title("📂 分類智慧單字庫與圖片辨識")

nav_col1, nav_col2, nav_col3 = st.columns([1, 1, 2])
with nav_col1:
    if st.button("📷 掃描與建立字卡", use_container_width=True):
        st.session_state.page = "scanner"
        st.rerun()
with nav_col2:
    if st.button("📚 檢視分類單字庫", use_container_width=True):
        st.session_state.page = "library"
        st.rerun()

st.divider()

if st.session_state.page == "scanner":
    cat_col1, cat_col2, cat_col3 = st.columns([2, 2, 1])
    with cat_col1:
        selected_cat = st.selectbox("儲存分類", options=categories, key="scanner_cat")
    with cat_col2:
        new_cat = st.text_input("新分類名稱", placeholder="輸入新分類名稱...")
    with cat_col3:
        st.write("")
        st.write("")
        if st.button("➕ 建立", use_container_width=True):
            if new_cat.strip():
                create_new_category(new_cat.strip())
                st.success(f"已建立分類：{new_cat.strip()}")
                st.rerun()

    uploaded_img = st.file_uploader("📷 上傳並掃描新圖片", type=["png", "jpg", "jpeg"])
    if uploaded_img is not None:
        upload_id = f"{uploaded_img.name}_{uploaded_img.size}"
        if st.session_state.last_processed_upload_id != upload_id:
            with st.spinner("正在使用 EasyOCR 辨識圖片中的英文單字..."):
                scanned = scan_image_for_words(uploaded_img)
            st.session_state.last_processed_upload_id = upload_id
            if scanned:
                current_list = [w.strip().lower() for w in st.session_state.input_words.split(",") if w.strip()]
                merged = sorted(set(current_list + scanned))
                st.session_state.input_words = ", ".join(merged)
                st.success(f"成功辨識出 {len(scanned)} 個單字！")
            else:
                st.warning("圖片中未辨識到符合條件的英文單字。")

    words_text = st.text_area(
        "單字緩衝區（以英文逗號隔開）",
        value=st.session_state.input_words,
        height=110,
        placeholder="例如：apple, banana, orange",
    )
    st.session_state.input_words = words_text

    act_col1, act_col2 = st.columns(2)
    with act_col1:
        if st.button("💾 儲存至單字庫", type="secondary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("單字緩衝區為空，請先輸入單字。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                detailed_list = [
                    existing_map[w] if w in existing_map else {"word": w, "pos": "", "translation": ""}
                    for w in words
                ]
                save_to_library_detailed(detailed_list, selected_cat)
                st.success(f"已將 {len(words)} 個單字存入「{selected_cat}」！")

    with act_col2:
        if st.button("🃏 將當前單字生成字卡", type="primary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("請先輸入至少一個單字再生成字卡。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                card_data = []
                detailed_to_save = []
                with st.spinner("正在整理單字卡與查詢翻譯..."):
                    for word in words:
                        if word in existing_map and existing_map[word].get("translation"):
                            item = existing_map[word]
                        else:
                            item = translate_word_free(word)
                        card_data.append(item)
                        detailed_to_save.append(item)

                save_to_library_detailed(detailed_to_save, selected_cat)
                st.session_state.active_flashcards = {"category": selected_cat, "cards": card_data}
                st.rerun()

    if st.session_state.active_flashcards:
        st.divider()
        st.subheader(f"🃏 單字卡預覽（分類：{st.session_state.active_flashcards['category']}）")
        render_web_flashcards(
            st.session_state.active_flashcards["cards"],
            category=st.session_state.active_flashcards["category"],
        )

elif st.session_state.page == "library":
    view_cat = st.selectbox("切換單字庫", options=categories, key="view_cat")
    lib_items = load_library().get(view_cat, [])

    if not lib_items:
        st.info(f"「{view_cat}」分類中目前沒有單字。")
    else:
        for idx, item in enumerate(lib_items):
            c1, c2, c3 = st.columns([3, 2, 1])
            with c1:
                st.write(f"**{item['word']}** {item.get('pos', '')}")
            with c2:
                st.write(item.get("translation") or "(無自訂翻譯)")
            with c3:
                if st.button("🗑️", key=f"del_{view_cat}_{idx}_{item['word']}"):
                    delete_from_library(item["word"], view_cat)
                    st.rerun()

        st.divider()
        if st.button("📥 載入此分類單字至編輯區", type="primary"):
            st.session_state.input_words = ", ".join(item["word"] for item in lib_items)
            st.session_state.page = "scanner"
            st.rerun()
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
                    if updated_data:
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


def save_to_library_detailed(detailed_items, category=DEFAULT_CATEGORY):
    library = load_library()
    if category not in library:
        library[category] = []

    existing_map = {item["word"].lower(): dict(item) for item in library[category]}

    for item in detailed_items:
        word = str(item.get("word", "")).strip().lower()
        if not word:
            continue
        if word in existing_map:
            if item.get("translation"):
                existing_map[word]["translation"] = str(item["translation"]).strip()
            if item.get("pos"):
                existing_map[word]["pos"] = str(item["pos"]).strip()
        else:
            existing_map[word] = {
                "word": word,
                "pos": str(item.get("pos", "")).strip(),
                "translation": str(item.get("translation", "")).strip(),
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


def render_web_flashcards(flashcards, category=DEFAULT_CATEGORY):
    safe_category = json.dumps(category, ensure_ascii=False)
    cards_html = ""
    for card in flashcards:
        word = str(card.get("word", "")).replace("<", "&lt;").replace(">", "&gt;")
        pos = str(card.get("pos", "")).replace("<", "&lt;").replace(">", "&gt;")
        trans = str(card.get("translation", "")).replace("<", "&lt;").replace(">", "&gt;")
        cards_html += f"""
        <div class='flashcard' onclick='flipCard(event, this)'>
            <div class='card-inner'>
                <div class='card-front'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='word' contenteditable='true'>{word}</div>
                    <div class='hint'>點擊翻面 👆（文字可直接點擊修改）</div>
                </div>
                <div class='card-back'>
                    <button class='delete-btn' onclick='deleteCard(event, this)'>&times;</button>
                    <div class='translation' contenteditable='true'>{trans}</div>
                    <div class='pos' contenteditable='true'>{pos}</div>
                </div>
            </div>
        </div>
        """

    html_content = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset='utf-8'>
    <style>
        body {{ background-color: #f5f7fa; font-family: 'Segoe UI', sans-serif; margin: 0; padding: 16px; }}
        .header-panel {{ display: flex; justify-content: center; gap: 12px; margin-bottom: 18px; flex-wrap: wrap; }}
        .btn {{
            padding: 10px 20px; font-size: 14px; font-weight: bold; border-radius: 22px;
            cursor: pointer; border: none; transition: transform 0.2s; color: white;
        }}
        .download-btn {{ background: linear-gradient(135deg, #11998e, #38ef7d); }}
        .undo-btn {{ background: linear-gradient(135deg, #FF416C, #FF4B2B); display: none; }}
        .btn:hover {{ transform: translateY(-2px); }}
        .container {{ display: flex; flex-wrap: wrap; justify-content: center; }}
        .flashcard {{ perspective: 1000px; margin: 12px; width: 220px; height: 160px; cursor: pointer; position: relative; transition: all 0.35s; }}
        .card-inner {{ position: relative; width: 100%; height: 100%; text-align: center; transition: transform 0.6s; transform-style: preserve-3d; }}
        .flashcard.flipped .card-inner {{ transform: rotateY(180deg); }}
        .card-front, .card-back {{ position: absolute; width: 100%; height: 100%; backface-visibility: hidden; border-radius: 15px; box-shadow: 0 4px 10px rgba(0,0,0,0.1); display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 10px; box-sizing: border-box; }}
        .card-front {{ background: linear-gradient(135deg, #11998e, #38ef7d); color: white; }}
        .card-back {{ background: white; color: #333; transform: rotateY(180deg); border: 2px solid #11998e; }}
        .word {{ font-size: 22px; font-weight: bold; padding: 2px 6px; border-radius: 4px; max-width: 90%; word-break: break-word; border: 1px dashed rgba(255,255,255,0.5); background-color: rgba(0,0,0,0.12); }}
        .pos {{ font-style: italic; color: #757575; font-size: 13px; margin-top: 6px; border: 1px dashed #ccc; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .translation {{ font-size: 17px; font-weight: bold; color: #11998e; border: 1px dashed #11998e; padding: 2px 6px; border-radius: 4px; background-color: #fafafa; }}
        .hint {{ font-size: 11px; opacity: 0.85; margin-top: 10px; }}
        .delete-btn {{
            position: absolute; top: 8px; right: 10px; background: rgba(0,0,0,0.2);
            color: white; border: none; border-radius: 50%; width: 22px; height: 22px;
            font-size: 14px; line-height: 20px; cursor: pointer; z-index: 10;
        }}
        .delete-btn:hover {{ background: rgba(255,0,0,0.75); }}
    </style>
    <script>
        let deletedCardsHistory = [];

        function flipCard(event, card) {{
            if (event.target.hasAttribute('contenteditable') || event.target.classList.contains('delete-btn')) {{
                event.stopPropagation();
                return;
            }}
            card.classList.toggle('flipped');
        }}

        function deleteCard(event, btn) {{
            event.stopPropagation();
            const card = btn.closest('.flashcard');
            if (card) {{
                const parent = card.parentNode;
                const nextSibling = card.nextSibling;
                deletedCardsHistory.push({{ element: card, parent: parent, nextSibling: nextSibling }});
                card.style.opacity = '0';
                card.style.transform = 'scale(0.8)';
                setTimeout(() => {{
                    card.remove();
                    updateUndoButtonVisibility();
                }}, 350);
            }}
        }}

        function undoDelete() {{
            const lastDeleted = deletedCardsHistory.pop();
            if (lastDeleted) {{
                const card = lastDeleted.element;
                lastDeleted.parent.insertBefore(card, lastDeleted.nextSibling);
                setTimeout(() => {{
                    card.style.opacity = '1';
                    card.style.transform = 'scale(1)';
                }}, 50);
                updateUndoButtonVisibility();
            }}
        }}

        function updateUndoButtonVisibility() {{
            const undoBtn = document.getElementById('undo-btn');
            undoBtn.style.display = deletedCardsHistory.length > 0 ? 'inline-block' : 'none';
        }}

        function saveCurrentHTML() {{
            const finalHtml = '<!DOCTYPE html>\\n' + document.documentElement.outerHTML;
            const blob = new Blob([finalHtml], {{ type: 'text/html;charset=utf-8' }});
            const link = document.createElement('a');
            link.href = URL.createObjectURL(blob);
            link.download = 'edited_flashcards_' + {safe_category} + '.html';
            document.body.appendChild(link);
            link.click();
            document.body.removeChild(link);
        }}
    </script>
</head>
<body>
    <div class='header-panel'>
        <button id='undo-btn' class='btn undo-btn' onclick='undoDelete()'>↩️ 復原刪除的單字卡</button>
        <button class='btn download-btn' onclick='saveCurrentHTML()'>📥 下載 HTML 到電腦</button>
    </div>
    <div class='container'>{cards_html}</div>
</body>
</html>
"""
    components.html(html_content, height=520, scrolling=True)


# --- Session State 初始化 ---
if "page" not in st.session_state:
    st.session_state.page = "scanner"
if "input_words" not in st.session_state:
    st.session_state.input_words = ""
if "active_flashcards" not in st.session_state:
    st.session_state.active_flashcards = None
if "last_processed_upload_id" not in st.session_state:
    st.session_state.last_processed_upload_id = None

library = load_library()
categories = list(library.keys())

st.title("📂 分類智慧單字庫與圖片辨識")

nav_col1, nav_col2, nav_col3 = st.columns([1, 1, 2])
with nav_col1:
    if st.button("📷 掃描與建立字卡", use_container_width=True):
        st.session_state.page = "scanner"
        st.rerun()
with nav_col2:
    if st.button("📚 檢視分類單字庫", use_container_width=True):
        st.session_state.page = "library"
        st.rerun()

st.divider()

if st.session_state.page == "scanner":
    cat_col1, cat_col2, cat_col3 = st.columns([2, 2, 1])
    with cat_col1:
        selected_cat = st.selectbox("儲存分類", options=categories, key="scanner_cat")
    with cat_col2:
        new_cat = st.text_input("新分類名稱", placeholder="輸入新分類名稱...")
    with cat_col3:
        st.write("")
        st.write("")
        if st.button("➕ 建立", use_container_width=True):
            if new_cat.strip():
                create_new_category(new_cat.strip())
                st.success(f"已建立分類：{new_cat.strip()}")
                st.rerun()

    uploaded_img = st.file_uploader("📷 上傳並掃描新圖片", type=["png", "jpg", "jpeg"])
    if uploaded_img is not None:
        upload_id = f"{uploaded_img.name}_{uploaded_img.size}"
        if st.session_state.last_processed_upload_id != upload_id:
            with st.spinner("正在使用 EasyOCR 辨識圖片中的英文單字..."):
                scanned = scan_image_for_words(uploaded_img)
            st.session_state.last_processed_upload_id = upload_id
            if scanned:
                current_list = [w.strip().lower() for w in st.session_state.input_words.split(",") if w.strip()]
                merged = sorted(set(current_list + scanned))
                st.session_state.input_words = ", ".join(merged)
                st.success(f"成功辨識出 {len(scanned)} 個單字！")
            else:
                st.warning("圖片中未辨識到符合條件的英文單字。")

    words_text = st.text_area(
        "單字緩衝區（以英文逗號隔開）",
        value=st.session_state.input_words,
        height=110,
        placeholder="例如：apple, banana, orange",
    )
    st.session_state.input_words = words_text

    act_col1, act_col2 = st.columns(2)
    with act_col1:
        if st.button("💾 儲存至單字庫", type="secondary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("單字緩衝區為空，請先輸入單字。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                detailed_list = [
                    existing_map[w] if w in existing_map else {"word": w, "pos": "", "translation": ""}
                    for w in words
                ]
                save_to_library_detailed(detailed_list, selected_cat)
                st.success(f"已將 {len(words)} 個單字存入「{selected_cat}」！")

    with act_col2:
        if st.button("🃏 將當前單字生成字卡", type="primary", use_container_width=True):
            words = [w.strip().lower() for w in words_text.split(",") if w.strip()]
            if not words:
                st.warning("請先輸入至少一個單字再生成字卡。")
            else:
                existing_map = {item["word"]: item for item in load_library().get(selected_cat, [])}
                card_data = []
                detailed_to_save = []
                with st.spinner("正在整理單字卡與查詢翻譯..."):
                    for word in words:
                        if word in existing_map and existing_map[word].get("translation"):
                            item = existing_map[word]
                        else:
                            item = translate_word_free(word)
                        card_data.append(item)
                        detailed_to_save.append(item)

                save_to_library_detailed(detailed_to_save, selected_cat)
                st.session_state.active_flashcards = {"category": selected_cat, "cards": card_data}
                st.rerun()

    if st.session_state.active_flashcards:
        st.divider()
        st.subheader(f"🃏 單字卡預覽（分類：{st.session_state.active_flashcards['category']}）")
        render_web_flashcards(
            st.session_state.active_flashcards["cards"],
            category=st.session_state.active_flashcards["category"],
        )

elif st.session_state.page == "library":
    view_cat = st.selectbox("切換單字庫", options=categories, key="view_cat")
    lib_items = load_library().get(view_cat, [])

    if not lib_items:
        st.info(f"「{view_cat}」分類中目前沒有單字。")
    else:
        for idx, item in enumerate(lib_items):
            c1, c2, c3 = st.columns([3, 2, 1])
            with c1:
                st.write(f"**{item['word']}** {item.get('pos', '')}")
            with c2:
                st.write(item.get("translation") or "(無自訂翻譯)")
            with c3:
                if st.button("🗑️", key=f"del_{view_cat}_{idx}_{item['word']}"):
                    delete_from_library(item["word"], view_cat)
                    st.rerun()

        st.divider()
        if st.button("📥 載入此分類單字至編輯區", type="primary"):
            st.session_state.input_words = ", ".join(item["word"] for item in lib_items)
            st.session_state.page = "scanner"
            st.rerun()

