import json
import re
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

import streamlit as st
from PIL import Image

LIBRARY_PATH = Path("vocabulary_library.json")
DEFAULT_CATEGORY = "預設分類"


def load_library():
    if not LIBRARY_PATH.exists():
        return {DEFAULT_CATEGORY: []}
    try:
        data = json.loads(LIBRARY_PATH.read_text(encoding="utf-8"))
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {DEFAULT_CATEGORY: data}
    except (json.JSONDecodeError, OSError):
        pass
    return {DEFAULT_CATEGORY: []}


def save_library(library):
    LIBRARY_PATH.write_text(
        json.dumps(library, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def normalize_item(word, pos="", translation=""):
    return {
        "word": word.strip().lower(),
        "pos": pos.strip(),
        "translation": translation.strip(),
    }


def save_words(category, words):
    library = load_library()
    items = library.setdefault(category, [])
    by_word = {item["word"].lower(): item for item in items}
    for item in words:
        word = item["word"].strip().lower()
        if not word:
            continue
        if word in by_word:
            if item.get("pos"):
                by_word[word]["pos"] = item["pos"].strip()
            if item.get("translation"):
                by_word[word]["translation"] = item["translation"].strip()
        else:
            by_word[word] = normalize_item(
                word,
                item.get("pos", ""),
                item.get("translation", ""),
            )
    library[category] = [by_word[word] for word in sorted(by_word)]
    save_library(library)
    return library


def translate_text(text):
    query = urllib.parse.urlencode(
        {"q": text, "langpair": "en|zh-TW"}
    )
    request = urllib.request.Request(
        f"https://api.mymemory.translated.net/get?{query}",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        data = json.loads(response.read().decode("utf-8"))
    translated = data["responseData"]["translatedText"]
    return re.sub(r"<[^>]+>", "", translated)


def translate_word(word):
    try:
        text = translate_text(word)
        pos = "n./v."
        if word.endswith("ly"):
            pos = "adv."
        elif word.endswith(("tion", "ment", "ity")):
            pos = "n."
        elif word.endswith(("ful", "ive", "able")):
            pos = "adj."
        return normalize_item(word, pos, text)
    except Exception:
        return normalize_item(word, "n./v.", "（查詢失敗）")


def lookup_dictionary_entry(word):
    encoded_word = urllib.parse.quote(word, safe="")
    request = urllib.request.Request(
        f"https://api.dictionaryapi.dev/api/v2/entries/en/{encoded_word}",
        headers={"User-Agent": "Mozilla/5.0"},
    )
    with urllib.request.urlopen(request, timeout=10) as response:
        entries = json.loads(response.read().decode("utf-8"))
    return entries[0] if entries else None


@st.cache_resource
def get_easyocr_reader():
    import easyocr

    return easyocr.Reader(["en"], gpu=False, verbose=False)


def scan_image(image):
    from spellchecker import SpellChecker

    import tempfile

    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as temp:
        image.save(temp.name)
        temp_name = temp.name

    reader = get_easyocr_reader()
    result = reader.readtext(temp_name, detail=0)
    words = set()
    for text in result:
        clean = re.sub(r"[^a-zA-Z]", "", text).strip().lower()
        if len(clean) > 2:
            words.add(clean)

    spell = SpellChecker()
    return sorted(
        word
        for word in words
        if word in spell or spell.correction(word) == word
    )


st.set_page_config(page_title="英文單字卡", page_icon="🃏", layout="wide")
st.markdown(
    """
    <style>
    .card {
        background: linear-gradient(135deg, #11998e, #38ef7d);
        color: white;
        border-radius: 16px;
        padding: 28px 20px;
        min-height: 150px;
        text-align: center;
        box-shadow: 0 6px 18px rgba(17,153,142,.22);
        margin-bottom: 12px;
    }
    .card-word { font-size: 28px; font-weight: 800; }
    .card-pos { font-size: 15px; margin-top: 8px; opacity: .85; }
    </style>
    """,
    unsafe_allow_html=True,
)

st.title("英文單字卡")

library = load_library()
category_names = list(library.keys())
if DEFAULT_CATEGORY not in library:
    category_names.insert(0, DEFAULT_CATEGORY)

with st.sidebar:
    st.header("分類")
    category = st.selectbox("選擇分類", category_names)
    new_category = st.text_input("新增分類名稱")
    if st.button("建立分類") and new_category.strip():
        library = load_library()
        if new_category.strip() not in library:
            library[new_category.strip()] = []
            save_library(library)
            st.rerun()

tab_create, tab_library, tab_dictionary = st.tabs(
    ["建立單字卡", "單字庫", "英漢字典"]
)

with tab_create:
    uploaded = st.file_uploader(
        "上傳圖片辨識英文單字",
        type=["jpg", "jpeg", "png", "webp"],
    )
    if uploaded:
        image = Image.open(uploaded).convert("RGB")
        st.image(image, caption="上傳的圖片", width=500)
        if st.button("開始辨識", type="primary"):
            with st.spinner("正在辨識圖片..."):
                scanned = scan_image(image)
            st.session_state.scanned_words = ", ".join(scanned)
            if not scanned:
                st.warning("未辨識到英文單字")

    default_words = st.session_state.get("scanned_words", "")
    word_text = st.text_area(
        "輸入或編輯單字（以逗號分隔）",
        value=default_words,
        height=110,
    )

    col_save, col_generate = st.columns(2)
    words = [
        normalize_item(word)
        for word in (item.strip() for item in word_text.split(","))
        if word
    ]

    if col_save.button("儲存至單字庫"):
        if words:
            save_words(category, words)
            st.success(f"已儲存到「{category}」")
        else:
            st.warning("請先輸入單字")

    if col_generate.button("生成字卡", type="primary"):
        if not words:
            st.warning("請先輸入單字")
        else:
            library = load_library()
            existing = {
                item["word"].lower(): item
                for item in library.get(category, [])
            }
            card_items = []
            with st.spinner("正在取得翻譯..."):
                for item in words:
                    saved = existing.get(item["word"].lower())
                    if saved and saved.get("translation"):
                        card_items.append(saved)
                    else:
                        card_items.append(translate_word(item["word"]))
            save_words(category, card_items)
            st.session_state.card_items = card_items

    card_items = st.session_state.get("card_items", [])
    if card_items:
        st.subheader("單字卡")
        columns = st.columns(3)
        for index, item in enumerate(card_items):
            with columns[index % 3]:
                st.markdown(
                    f"""
                    <div class="card">
                        <div class="card-word">{item["word"]}</div>
                        <div class="card-pos">{item["pos"] or "詞性未設定"}</div>
                        <div>{item["translation"]}</div>
                    </div>
                    """,
                    unsafe_allow_html=True,
                )

with tab_library:
    library = load_library()
    items = library.get(category, [])
    st.subheader(f"「{category}」分類")

    if not items:
        st.info("這個分類目前沒有單字")
    else:
        updated_items = []
        for index, item in enumerate(items):
            cols = st.columns([2, 2, 3, 1])
            word = cols[0].text_input(
                "單字",
                item["word"],
                key=f"word-{category}-{index}",
                label_visibility="collapsed",
            )
            pos = cols[1].text_input(
                "詞性",
                item.get("pos", ""),
                key=f"pos-{category}-{index}",
                label_visibility="collapsed",
            )
            translation = cols[2].text_input(
                "中文",
                item.get("translation", ""),
                key=f"translation-{category}-{index}",
                label_visibility="collapsed",
            )
            updated_items.append(
                normalize_item(word, pos, translation)
            )
            if cols[3].button("刪除", key=f"delete-{category}-{index}"):
                library[category] = [
                    existing
                    for existing in items
                    if existing["word"].lower() != item["word"].lower()
                ]
                save_library(library)
                st.rerun()

        if st.button("儲存修改"):
            library[category] = sorted(
                updated_items,
                key=lambda entry: entry["word"],
            )
            save_library(library)
            st.success("修改已儲存")

with tab_dictionary:
    st.subheader("查詢英文單字")
    dictionary_word = st.text_input(
        "英文單字",
        placeholder="例如：serendipity",
        key="dictionary-word",
    )
    if st.button("查詢字典", type="primary"):
        word = dictionary_word.strip().lower()
        if not word:
            st.warning("請先輸入英文單字")
        else:
            with st.spinner("正在查詢字典..."):
                lookup_error = False
                try:
                    entry = lookup_dictionary_entry(word)
                except urllib.error.HTTPError as error:
                    if error.code == 404:
                        entry = None
                    else:
                        st.error(f"字典服務暫時無法使用：{error}")
                        entry = None
                        lookup_error = True
                except (
                    urllib.error.URLError,
                    TimeoutError,
                    json.JSONDecodeError,
                ) as error:
                    st.error(f"查詢失敗，請稍後再試：{error}")
                    entry = None
                    lookup_error = True

                if entry:
                    phonetic = entry.get("phonetic") or next(
                        (
                            item.get("text")
                            for item in entry.get("phonetics", [])
                            if item.get("text")
                        ),
                        "",
                    )
                    st.subheader(word)
                    if phonetic:
                        st.caption(phonetic)

                    audio_url = next(
                        (
                            item.get("audio")
                            for item in entry.get("phonetics", [])
                            if item.get("audio")
                        ),
                        "",
                    )
                    if audio_url:
                        st.audio(audio_url)

                    translation_error = None
                    try:
                        st.markdown(f"### 中文翻譯：{translate_text(word)}")
                    except (
                        urllib.error.URLError,
                        TimeoutError,
                        json.JSONDecodeError,
                        KeyError,
                    ) as error:
                        translation_error = error
                        st.warning("中文翻譯暫時無法取得")

                    for meaning in entry.get("meanings", []):
                        st.markdown(f"**[{meaning.get('partOfSpeech', '')}]**")
                        for definition in meaning.get("definitions", [])[:3]:
                            text = definition.get("definition", "")
                            st.write(f"定義：{text}")
                            try:
                                st.caption(f"（{translate_text(text)}）")
                            except (
                                urllib.error.URLError,
                                TimeoutError,
                                json.JSONDecodeError,
                                KeyError,
                            ) as error:
                                translation_error = error

                            example = definition.get("example")
                            if example:
                                st.write(f"例句：{example}")
                                try:
                                    st.caption(f"（{translate_text(example)}）")
                                except (
                                    urllib.error.URLError,
                                    TimeoutError,
                                    json.JSONDecodeError,
                                    KeyError,
                                ) as error:
                                    translation_error = error

                    if translation_error:
                        st.warning("部分中文翻譯無法取得，英文定義仍可查看")
                elif not lookup_error:
                    st.info("找不到這個單字的英英字典資料")
