import json
import os
import random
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


def render_speak_button(word, label="🔊 聽發音"):
    safe_word = json.dumps(str(word or ""), ensure_ascii=False)
    html = (
        "<!DOCTYPE html><html><head><meta charset='utf-8'><style>"
        "body{margin:0;padding:4px 0;background:transparent;font-family:'Segoe UI',sans-serif;}"
        ".spk{padding:7px 14px;font-size:13px;font-weight:bold;border:none;border-radius:999px;"
        "cursor:pointer;background:linear-gradient(135deg,#11998e,#38ef7d);color:#fff;"
        "box-shadow:0 2px 6px rgba(17,153,142,0.25);}"
        "</style></head><body>"
        "<button class='spk' type='button' onclick='speakNow()'>" + label + "</button>"
        "<script>"
        "const targetWord=" + safe_word + ";"
        "function speakNow(){"
        "if(!targetWord)return;"
        "if(!('speechSynthesis' in window)){alert('您的瀏覽器不支援語音朗讀功能。');return;}"
        "window.speechSynthesis.cancel();"
        "const u=new SpeechSynthesisUtterance(targetWord);"
        "u.lang='en-US';u.rate=0.92;"
        "const v=window.speechSynthesis.getVoices().find(x=>x.lang&&x.lang.toLowerCase().startsWith('en'));"
        "if(v)u.voice=v;"
        "window.speechSynthesis.speak(u);"
        "}"
        "</script></body></html>"
    )
    components.html(html, height=44, scrolling=False)


def render_swipe_flashcards(flashcards, category=DEFAULT_CATEGORY):
    safe_cards_json = json.dumps(flashcards or [], ensure_ascii=False)

    lines = [
        "<!DOCTYPE html>",
        "<html>",
        "<head>",
        "<meta charset='utf-8'>",
        "<style>",
        "body { background-color: #f5f7fa; font-family: 'Segoe UI', sans-serif; margin: 0; padding: 16px; user-select: none; }",
        ".top-bar { display: flex; justify-content: center; align-items: center; gap: 12px; flex-wrap: wrap; margin-bottom: 14px; }",
        ".counter { font-size: 15px; font-weight: bold; color: #1f2937; background: #ffffff; padding: 6px 14px; border-radius: 999px; box-shadow: 0 2px 6px rgba(0,0,0,0.08); }",
        ".nav-btn { padding: 9px 18px; font-size: 14px; font-weight: bold; border-radius: 999px; border: none; cursor: pointer; color: white; background: linear-gradient(135deg, #4776E6, #8E54E9); box-shadow: 0 3px 10px rgba(71,118,230,0.25); }",
        ".nav-btn:disabled { opacity: 0.4; cursor: not-allowed; }",
        ".stage { display: flex; flex-direction: column; align-items: center; justify-content: center; min-height: 280px; touch-action: pan-y; }",
        ".flashcard { perspective: 1100px; width: 340px; max-width: 92vw; height: 225px; cursor: grab; position: relative; transition: transform 0.25s ease, opacity 0.25s ease; }",
        ".flashcard:active { cursor: grabbing; }",
        ".card-inner { position: relative; width: 100%; height: 100%; text-align: center; transition: transform 0.55s cubic-bezier(0.22, 1, 0.36, 1); transform-style: preserve-3d; }",
        ".flashcard.flipped .card-inner { transform: rotateY(180deg); }",
        ".card-front, .card-back { position: absolute; width: 100%; height: 100%; backface-visibility: hidden; -webkit-backface-visibility: hidden; border-radius: 20px; box-shadow: 0 10px 24px rgba(0,0,0,0.14); display: flex; flex-direction: column; justify-content: center; align-items: center; padding: 16px; box-sizing: border-box; }",
        ".card-front { background: linear-gradient(135deg, #11998e, #38ef7d); color: white; }",
        ".card-back { background: #ffffff; color: #1f2937; transform: rotateY(180deg); border: 2px solid #11998e; }",
        ".word { font-size: 30px; font-weight: bold; padding: 6px 14px; border-radius: 10px; max-width: 92%; word-break: break-word; background-color: rgba(0,0,0,0.12); }",
        ".back-word { font-size: 14px; color: #6b7280; font-weight: 600; margin-bottom: 4px; }",
        ".translation { font-size: 22px; font-weight: bold; color: #0f766e; padding: 2px 10px; word-break: break-word; }",
        ".pos { font-style: italic; color: #6b7280; font-size: 14px; margin-top: 6px; }",
        ".speak-btn { margin-top: 12px; padding: 6px 14px; font-size: 13px; font-weight: bold; border: none; border-radius: 16px; cursor: pointer; background-color: rgba(255, 255, 255, 0.95); color: #0f766e; box-shadow: 0 2px 8px rgba(0,0,0,0.12); }",
        ".speak-btn-back { margin-top: 10px; background-color: #e6fffa; color: #0f766e; border: 1px solid #99f6e4; }",
        ".hint { font-size: 12px; opacity: 0.92; margin-top: 12px; text-align: center; }",
        ".hint-back { font-size: 12px; color: #9ca3af; margin-top: 10px; }",
        "</style>",
        "</head>",
        "<body>",
        "<div class='top-bar'>",
        "<button id='prev-btn' class='nav-btn' type='button' onclick='prevCard()'>⬅️ 上一張</button>",
        "<span id='card-counter' class='counter'>第 1 / 1 張</span>",
        "<button id='next-btn' class='nav-btn' type='button' onclick='nextCard()'>下一張 ➡️</button>",
        "</div>",
        "<div class='stage'>",
        "<div id='active-card' class='flashcard' onclick='toggleFlip(event)'>",
        "<div class='card-inner'>",
        "<div class='card-front'>",
        "<div id='front-word' class='word'></div>",
        "<button class='speak-btn' type='button' onclick='speakCurrentWord(event)'>🔊 聽發音</button>",
        "<div class='hint'>左右滑動換卡 ｜ 點擊卡片翻面看中文 👇</div>",
        "</div>",
        "<div class='card-back'>",
        "<div id='back-word' class='back-word'></div>",
        "<div id='back-translation' class='translation'></div>",
        "<div id='back-pos' class='pos'></div>",
        "<button class='speak-btn speak-btn-back' type='button' onclick='speakCurrentWord(event)'>🔊 再聽一次</button>",
        "<div class='hint-back'>左右滑動換卡 ｜ 點擊卡片翻回正面 👆</div>",
        "</div>",
        "</div>",
        "</div>",
        "</div>",
        "<script>",
        "const cardsData = " + safe_cards_json + ";",
        "let currentIndex = 0;",
        "let isFlipped = false;",
        "let startX = 0;",
        "let currentX = 0;",
        "let isDragging = false;",
        "let movedDistance = 0;",
        "function escapeHtml(str) {",
        " return String(str || '').replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');",
        "}",
        "function speakCurrentWord(event) {",
        " event.stopPropagation();",
        " if (!cardsData || cardsData.length === 0) return;",
        " const item = cardsData[currentIndex];",
        " if (!item || !item.word) return;",
        " if (!('speechSynthesis' in window)) { alert('您的瀏覽器不支援語音朗讀功能。'); return; }",
        " window.speechSynthesis.cancel();",
        " const utter = new SpeechSynthesisUtterance(item.word);",
        " utter.lang = 'en-US';",
        " utter.rate = 0.92;",
        " const voices = window.speechSynthesis.getVoices();",
        " const enVoice = voices.find(v => v.lang && v.lang.toLowerCase().startsWith('en'));",
        " if (enVoice) utter.voice = enVoice;",
        " window.speechSynthesis.speak(utter);",
        "}",
        "function renderCard() {",
        " const cardEl = document.getElementById('active-card');",
        " const counterEl = document.getElementById('card-counter');",
        " const prevBtn = document.getElementById('prev-btn');",
        " const nextBtn = document.getElementById('next-btn');",
        " if (!cardsData || cardsData.length === 0) {",
        " counterEl.textContent = '第 0 / 0 張';",
        " document.getElementById('front-word').textContent = '無單字';",
        " prevBtn.disabled = true;",
        " nextBtn.disabled = true;",
        " return;",
        " }",
        " if (currentIndex < 0) currentIndex = 0;",
        " if (currentIndex >= cardsData.length) currentIndex = cardsData.length - 1;",
        " const item = cardsData[currentIndex];",
        " isFlipped = false;",
        " cardEl.classList.remove('flipped');",
        " cardEl.style.transform = 'translateX(0px)';",
        " cardEl.style.opacity = '1';",
        " const wordHtml = escapeHtml(item.word);",
        " const transHtml = escapeHtml(item.translation || '(尚未填寫翻譯)');",
        " const posHtml = escapeHtml(item.pos || '');",
        " document.getElementById('front-word').innerHTML = wordHtml;",
        " document.getElementById('back-word').innerHTML = wordHtml;",
        " document.getElementById('back-translation').innerHTML = transHtml;",
        " document.getElementById('back-pos').innerHTML = posHtml;",
        " counterEl.textContent = '第 ' + (currentIndex + 1) + ' / ' + cardsData.length + ' 張';",
        " prevBtn.disabled = currentIndex === 0;",
        " nextBtn.disabled = currentIndex === cardsData.length - 1;",
        "}",
        "function goToCard(newIndex, direction) {",
        " if (!cardsData || newIndex < 0 || newIndex >= cardsData.length) return;",
        " const cardEl = document.getElementById('active-card');",
        " if (direction) {",
        " cardEl.style.transform = 'translateX(' + (-direction * 80) + 'px)';",
        " cardEl.style.opacity = '0.2';",
        " setTimeout(function() { currentIndex = newIndex; renderCard(); }, 150);",
        " } else {",
        " currentIndex = newIndex;",
        " renderCard();",
        " }",
        "}",
        "function prevCard() { if (currentIndex > 0) goToCard(currentIndex - 1, -1); }",
        "function nextCard() { if (currentIndex < cardsData.length - 1) goToCard(currentIndex + 1, 1); }",
        "function toggleFlip(event) {",
        " if (event && event.target && event.target.classList.contains('speak-btn')) return;",
        " if (movedDistance > 12) return;",
        " isFlipped = !isFlipped;",
        " document.getElementById('active-card').classList.toggle('flipped', isFlipped);",
        "}",
        "function handleStart(clientX, target) {",
        " if (target && target.classList.contains('speak-btn')) return;",
        " isDragging = true;",
        " startX = currentX = clientX;",
        " movedDistance = 0;",
        "}",
        "function handleMove(clientX) {",
        " if (!isDragging) return;",
        " currentX = clientX;",
        " const dx = currentX - startX;",
        " movedDistance = Math.max(movedDistance, Math.abs(dx));",
        " const cardEl = document.getElementById('active-card');",
        " cardEl.style.transition = 'none';",
        " cardEl.style.transform = 'translateX(' + (dx * 0.65) + 'px)';",
        "}",
        "function handleEnd() {",
        " if (!isDragging) return;",
        " isDragging = false;",
        " const dx = currentX - startX;",
        " const cardEl = document.getElementById('active-card');",
        " cardEl.style.transition = 'transform 0.25s ease, opacity 0.25s ease';",
        " if (dx <= -65 && currentIndex < cardsData.length - 1) nextCard();",
        " else if (dx >= 65 && currentIndex > 0) prevCard();",
        " else cardEl.style.transform = 'translateX(0px)';",
        "}",
        "document.addEventListener('keydown', function(e) {",
        " if (e.key === 'ArrowRight') nextCard();",
        " if (e.key === 'ArrowLeft') prevCard();",
        " if (e.key === ' ' || e.key === 'Enter') toggleFlip(null);",
        "});",
        "const cardEl = document.getElementById('active-card');",
        "cardEl.addEventListener('touchstart', function(e) { handleStart(e.touches[0].clientX, e.target); }, { passive: true });",
        "cardEl.addEventListener('touchmove', function(e) { handleMove(e.touches[0].clientX); }, { passive: true });",
        "cardEl.addEventListener('touchend', handleEnd);",
        "cardEl.addEventListener('mousedown', function(e) { handleStart(e.clientX, e.target); });",
        "window.addEventListener('mousemove', function(e) { handleMove(e.clientX); });",
        "window.addEventListener('mouseup', handleEnd);",
        "renderCard();",
        "</script>",
        "</body>",
        "</html>",
    ]

    html_content = "\n".join(lines)
    components.html(html_content, height=360, scrolling=False)


def build_all_option_question(items, mode="zh_to_en"):
    target = random.choice(items)
    shuffled = list(items)
    random.shuffle(shuffled)

    options = []
    for idx, item in enumerate(shuffled):
        w = item["word"]
        t = item.get("translation") or "(無中文翻譯)"
        p = item.get("pos") or ""
        if mode == "zh_to_en":
            label = f"{w}" + (f" ({p})" if p else "")
        else:
            label = f"{t}" + (f" [{p}]" if p else "")
        options.append({
            "key": f"{idx}_{w}",
            "label": label,
            "word": w,
            "translation": t,
            "pos": p,
        })

    correct_option = next(opt for opt in options if opt["word"] == target["word"])
    return {
        "mode": mode,
        "target": target,
        "options": options,
        "correct_key": correct_option["key"],
        "submitted": False,
        "is_correct": None,
        "chosen_key": None,
    }


# --- Session State 初始化 ---
if "page" not in st.session_state:
    st.session_state.page = "scanner"
if "input_words" not in st.session_state:
    st.session_state.input_words = ""
if "active_flashcards" not in st.session_state:
    st.session_state.active_flashcards = load_last_flashcards_from_disk()
if "last_processed_upload_id" not in st.session_state:
    st.session_state.last_processed_upload_id = None
if "game_question" not in st.session_state:
    st.session_state.game_question = None
if "game_score" not in st.session_state:
    st.session_state.game_score = 0
if "game_total" not in st.session_state:
    st.session_state.game_total = 0

library = load_library()
categories = get_category_names(library)

st.title("📂 分類智慧單字庫與圖片辨識")

nav_col1, nav_col2, nav_col3 = st.columns([1, 1, 1])
with nav_col1:
    if st.button("📷 掃描與建立字卡", use_container_width=True):
        st.session_state.page = "scanner"
        st.rerun()
with nav_col2:
    if st.button("📚 檢視分類單字庫", use_container_width=True):
        st.session_state.page = "library"
        st.rerun()
with nav_col3:
    if st.button("🎮 單字小遊戲", use_container_width=True):
        st.session_state.page = "game"
        st.rerun()

st.divider()

if st.session_state.page == "scanner":
    cat_col1, cat_col2, cat_col3 = st.columns([2, 2, 1])
    with cat_col1:
        selected_cat = st.selectbox("儲存分類", options=categories, key="scanner_cat")
    with cat_col2:
        new_cat = st.text_input("新分類名稱", placeholder="輸入新分類名稱...", key="new_cat_input")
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
                st.rerun()
            else:
                st.warning("圖片中未辨識到符合條件的英文單字。")

    words_text = st.text_area(
        "單字緩衝區（以英文逗號隔開）",
        height=110,
        placeholder="例如：apple, banana, orange",
        key="input_words",
    )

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
                flashcard_bundle = {"category": selected_cat, "cards": card_data}
                st.session_state.active_flashcards = flashcard_bundle
                save_last_flashcards_to_disk(selected_cat, card_data)
                st.rerun()

    if st.session_state.active_flashcards:
        st.divider()
        fc_cat = st.session_state.active_flashcards["category"]
        fc_cards = st.session_state.active_flashcards["cards"]
        st.subheader(f"🃏 單字卡預覽（分類：{fc_cat}）")
        render_swipe_flashcards(fc_cards, category=fc_cat)

        st.markdown("##### ✏️ 修正單字翻譯與詞性（修改後請按下方按鈕儲存）")
        edited_cards = st.data_editor(
            fc_cards,
            num_rows="fixed",
            use_container_width=True,
            column_config={
                "word": st.column_config.TextColumn("英文單字", disabled=True),
                "pos": st.column_config.TextColumn("詞性"),
                "translation": st.column_config.TextColumn("中文翻譯"),
            },
            key=f"editor_fc_{fc_cat}",
        )
        if st.button("💾 儲存翻譯修改到單字庫", type="primary", use_container_width=True):
            save_to_library_detailed(edited_cards, fc_cat, overwrite_empty=True)
            st.session_state.active_flashcards = {"category": fc_cat, "cards": edited_cards}
            save_last_flashcards_to_disk(fc_cat, edited_cards)
            st.success(f"已將最新翻譯儲存至「{fc_cat}」單字庫！")
            st.rerun()

elif st.session_state.page == "library":
    view_cat = st.selectbox("切換單字庫", options=categories, key="view_cat")
    lib_items = load_library().get(view_cat, [])

    if not lib_items:
        st.info(f"「{view_cat}」分類中目前沒有單字。")
    else:
        edited_lib = st.data_editor(
            lib_items,
            num_rows="fixed",
            use_container_width=True,
            column_config={
                "word": st.column_config.TextColumn("英文單字", disabled=True),
                "pos": st.column_config.TextColumn("詞性"),
                "translation": st.column_config.TextColumn("中文翻譯"),
            },
            key=f"editor_lib_{view_cat}",
        )
        if st.button("💾 儲存單字庫翻譯修改", type="secondary", use_container_width=True):
            save_to_library_detailed(edited_lib, view_cat, overwrite_empty=True)
            st.success(f"已更新「{view_cat}」的翻譯！")
            st.rerun()

        with st.expander("🗑️ 刪除單字"):
            for idx, item in enumerate(lib_items):
                c1, c2 = st.columns([4, 1])
                with c1:
                    st.write(f"**{item['word']}** — {item.get('translation') or '(無自訂翻譯)'}")
                with c2:
                    if st.button("刪除", key=f"del_{view_cat}_{idx}_{item['word']}"):
                        delete_from_library(item["word"], view_cat)
                        st.rerun()

        st.divider()
        if st.button("📥 載入此分類單字至編輯區", type="primary"):
            st.session_state.input_words = ", ".join(item["word"] for item in lib_items)
            st.session_state.page = "scanner"
            st.rerun()

elif st.session_state.page == "game":
    st.subheader("🎮 全單字數量選項小遊戲")
    st.caption("這個分類有幾個單字，就會列出幾個選項讓你挑！")

    g_col1, g_col2, g_col3 = st.columns([2, 2, 1])
    with g_col1:
        game_cat = st.selectbox("選擇題庫分類", options=categories, key="game_cat")
    with g_col2:
        game_mode = st.selectbox(
            "出題方向",
            options=["zh_to_en", "en_to_zh"],
            format_func=lambda x: "看中文選英文（共 N 個選項）" if x == "zh_to_en" else "看英文選中文（共 N 個選項）",
            key="game_mode",
        )
    with g_col3:
        st.write("")
        st.write("")
        if st.button("🔄 重置分數", use_container_width=True):
            st.session_state.game_score = 0
            st.session_state.game_total = 0
            st.session_state.game_question = None
            st.rerun()

    pool_items = load_library().get(game_cat, [])
    if len(pool_items) < 2:
        st.warning(f"「{game_cat}」目前只有 {len(pool_items)} 個單字，至少需要 2 個單字才能出題。")
    else:
        m1, m2, m3 = st.columns(3)
        m1.metric("本分類選項數", f"{len(pool_items)} 個")
        m2.metric("目前得分", f"{st.session_state.game_score} 分")
        acc = f"{round((st.session_state.game_score / st.session_state.game_total) * 100)}%" if st.session_state.game_total else "0%"
        m3.metric("作答題數 / 正確率", f"{st.session_state.game_total} 題 ({acc})")

        need_new = (
            st.session_state.game_question is None
            or len(st.session_state.game_question.get("options", [])) != len(pool_items)
            or st.session_state.game_question.get("mode") != game_mode
            or st.session_state.game_question.get("category") != game_cat
        )
        if need_new:
            q = build_all_option_question(pool_items, mode=game_mode)
            q["category"] = game_cat
            st.session_state.game_question = q

        q = st.session_state.game_question
        target = q["target"]

        st.markdown("---")
        if game_mode == "zh_to_en":
            prompt_text = target.get("translation") or "(尚未填寫中文翻譯)"
            st.markdown(f"### 中文提示：**{prompt_text}**")
            if target.get("pos"):
                st.caption(f"詞性提示：{target['pos']}")
        else:
            st.markdown(f"### 英文單字：**{target['word']}**")
            if target.get("pos"):
                st.caption(f"詞性：{target['pos']}")
            render_speak_button(target["word"], "🔊 聽英文發音")

        option_map = {opt["key"]: opt["label"] for opt in q["options"]}
        option_keys = list(option_map.keys())

        selected_key = st.radio(
            f"請從全部 {len(option_keys)} 個單字中選出正確答案：",
            options=option_keys,
            format_func=lambda k: option_map[k],
            key=f"radio_{game_cat}_{game_mode}_{st.session_state.game_total}_{target['word']}",
            disabled=q["submitted"],
        )

        b_col1, b_col2 = st.columns(2)
        with b_col1:
            if st.button("✅ 送出答案", type="primary", use_container_width=True, disabled=q["submitted"]):
                is_right = selected_key == q["correct_key"]
                q["submitted"] = True
                q["is_correct"] = is_right
                q["chosen_key"] = selected_key
                st.session_state.game_total += 1
                if is_right:
                    st.session_state.game_score += 1
                st.rerun()

        with b_col2:
            if st.button("➡️ 下一題", type="secondary", use_container_width=True):
                new_q = build_all_option_question(pool_items, mode=game_mode)
                new_q["category"] = game_cat
                st.session_state.game_question = new_q
                st.rerun()

        if q["submitted"]:
            correct_opt = next(opt for opt in q["options"] if opt["key"] == q["correct_key"])
            if q["is_correct"]:
                st.success(f"🎉 答對了！正確答案是：**{target['word']}**（{target.get('translation') or '(無翻譯)'}）")
            else:
                st.error(
                    f"❌ 答錯了！正確答案是：**{target['word']}**（{target.get('translation') or '(無翻譯)'}）"
                )
            render_speak_button(target["word"], f"🔊 聽「{target['word']}」發音")
