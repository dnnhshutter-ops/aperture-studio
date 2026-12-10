import copy
import json
import os
import re
import ssl
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
import webbrowser
import tkinter as tk
from tkinter import filedialog, colorchooser, messagebox

import customtkinter as ctk
from PIL import Image, ImageChops, ImageDraw, ImageFont, ImageOps, ImageTk

import licensing

try:                     # CA certificates for https (bundled into the .app by PyInstaller)
    import certifi
except ImportError:
    certifi = None

Image.MAX_IMAGE_PIXELS = None

APP_NAME = "Aperture Studio"
# ဒီလိုင်းမှာ ကိုယ့် Facebook page link ကို ပြောင်းထည့်ပါ
MESSENGER_URL = "https://www.messenger.com/"
TG_CONTACT_URL = "https://t.me/dwenyinyihtet"
CONTACT_URL = "https://www.facebook.com/share/1A1JANoCYu/?mibextid=wwXIfr"
CONFIG = os.path.expanduser("~/.aperture_studio.json")
APP_VERSION = "3.1.0"      # version အသစ်ထုတ်တိုင်း ဒီနံပါတ်ကို တိုးပါ (ဥပမာ 1.0.1 / 1.1.0)
# update အချက်အလက်ဖိုင် (JSON) ရှိတဲ့ link ကို ဒီမှာ ထည့်ပါ (ဥပမာ GitHub raw / ကိုယ့် website)
# ဖိုင်ထဲမှာ: {"version": "1.1.0", "url": "https://.../ApertureStudio.dmg", "notes": "ပြင်ဆင်ချက်များ"}
UPDATE_URL = ""
EXTS = (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")
PRESET_SIZES = {"5x7": (5, 7), "8x12": (8, 12), "12x18": (12, 18), "18x24": (18, 24)}
DPIS = (72, 100, 300)
FONTS = {
    "Helvetica": "/System/Library/Fonts/Helvetica.ttc",
    "Arial": "/System/Library/Fonts/Supplemental/Arial.ttf",
    "Times": "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
    "Georgia": "/System/Library/Fonts/Supplemental/Georgia.ttf",
    "Courier": "/System/Library/Fonts/Supplemental/Courier New.ttf",
}

# ---- fonts installed on this computer (found by a background scan at start-up)
SYSTEM_FONTS = {}                    # display name -> (file path, face index)
FONT_SCAN_DONE = threading.Event()
_REGULAR_STYLES = {"", "regular", "book", "roman", "normal"}


def _font_dirs():
    home = os.path.expanduser("~")
    if sys.platform == "darwin":
        return ["/System/Library/Fonts", "/Library/Fonts", os.path.join(home, "Library", "Fonts")]
    if sys.platform.startswith("win"):
        return [os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"),
                os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "Windows", "Fonts")]
    return ["/usr/share/fonts", "/usr/local/share/fonts",
            os.path.join(home, ".fonts"), os.path.join(home, ".local", "share", "fonts")]


def scan_system_fonts():
    """Fill SYSTEM_FONTS with every .ttf/.otf/.ttc font installed on this computer."""
    found = {}
    try:
        for d in _font_dirs():
            if not d or not os.path.isdir(d):
                continue
            for root, _, files in os.walk(d):
                for fn in files:
                    low = fn.lower()
                    if fn.startswith(".") or not low.endswith((".ttf", ".otf", ".ttc", ".otc")):
                        continue
                    p = os.path.join(root, fn)
                    for idx in range(64 if low.endswith((".ttc", ".otc")) else 1):
                        try:
                            fam, sty = ImageFont.truetype(p, 12, index=idx).getname()
                        except Exception:
                            break
                        if not fam or fam.startswith("."):
                            continue
                        name = fam if (sty or "").strip().lower() in _REGULAR_STYLES else f"{fam} {sty}"
                        found.setdefault(name, (p, idx))
    except Exception:
        pass
    SYSTEM_FONTS.update(found)
    FONT_SCAN_DONE.set()


def font_display(name):
    """'file:/a/b/My Font.ttf' -> 'My Font' ; normal names unchanged."""
    if name.startswith("file:"):
        return os.path.splitext(os.path.basename(name[5:]))[0]
    return name


def all_font_names():
    names = {n for n, p in FONTS.items() if os.path.exists(p)} | set(SYSTEM_FONTS)
    return sorted(names, key=str.lower)


threading.Thread(target=scan_system_fonts, daemon=True).start()

BG, PANEL, ROW = "#101010", "#161616", "#1e1e1e"
GREY, GREY_H = "#2a2a2a", "#363636"
DEFAULT_ACCENT = "#0e8a8a"
TEXT = "#DCE4EE"
ACCENTS = ["#3f6b1f", "#1f5fa8", "#b02a2a", "#c26a0e", "#6b3fa0", "#b0307a", "#0e8a8a"]

# ---- languages: menu name -> code ; TR tuple order = (en, my, th, ja, ko, zh_cn, zh_tw)
LANGS = {"Myanmar": "my", "English": "en", "Thailand": "th", "Japan": "ja", "Korean": "ko",
         "Chinese ( Simplified )": "zh_cn", "Chinese ( Traditional )": "zh_tw"}
CODE_NAME = {v: k for k, v in LANGS.items()}
LANG_IDX = {"en": 0, "my": 1, "th": 2, "ja": 3, "ko": 4, "zh_cn": 5, "zh_tw": 6}

TR = {
    "language": ("Language", "ဘာသာစကား", "ภาษา", "言語"),
    "button_color": ("Button Color", "ခလုတ်အရောင်", "สีปุ่ม", "ボタンの色"),
    "save": ("Save", "သိမ်းမည်", "บันทึก", "保存"),
    "photo_folder": ("Photo Folder", "ဓာတ်ပုံ ဖိုလ်ဒါ", "โฟลเดอร์รูปภาพ", "写真フォルダ"),
    "no_folder": ("No folder selected", "ဖိုလ်ဒါ မရွေးရသေးပါ", "ยังไม่ได้เลือกโฟลเดอร์", "フォルダ未選択"),
    "choose": ("Choose", "ရွေးမည်", "เลือก", "選択"),
    "photos": ("Photos", "ဓာတ်ပုံများ", "รูปภาพ", "写真"),
    "count_folder": ("In this folder: {n} image(s)", "ဖိုလ်ဒါထဲတွင် ပုံ {n} ပုံ", "ในโฟลเดอร์นี้: {n} รูป", "このフォルダ内: {n} 枚"),
    "count_sel": ("Selected: {n} image(s)", "ရွေးထားသည်: ပုံ {n} ပုံ", "เลือกแล้ว: {n} รูป", "選択中: {n} 枚"),
    "selected_photos": ("{n} selected photo(s)", "ရွေးထားသော ပုံ {n} ပုံ", "เลือกรูป {n} รูป", "{n} 枚の写真を選択"),
    "border": ("Border", "ဘောင်ပါ", "มีขอบ", "フチあり"),
    "borderless": ("Borderless", "ဘောင်မပါ", "ไม่มีขอบ", "フチなし"),
    "border_width": ("Border width", "ဘောင်အကျယ်", "ความกว้างขอบ", "フチの幅"),
    "logo": ("Logo", "လိုဂို", "โลโก้", "ロゴ"),
    "no_logo": ("No logo", "လိုဂို မရှိပါ", "ไม่มีโลโก้", "ロゴなし"),
    "on": ("ON", "ဖွင့်", "เปิด", "オン"),
    "off": ("OFF", "ပိတ်", "ปิด", "オフ"),
    "size": ("Size", "အရွယ်အစား", "ขนาด", "サイズ"),
    "left_right": ("Left - Right", "ဘယ် - ညာ", "ซ้าย - ขวา", "左 - 右"),
    "top_bottom": ("Top - Bottom", "အပေါ် - အောက်", "บน - ล่าง", "上 - 下"),
    "text_wm": ("Text Watermark", "စာသား ဝါတာမတ်", "ลายน้ำข้อความ", "テキスト透かし"),
    "enter_text": ("Enter any text", "စာသား ရိုက်ထည့်ပါ", "พิมพ์ข้อความ", "テキストを入力"),
    "font_pick": ("Choose Font", "ဖောင့် ရွေးမည်", "เลือกฟอนต์", "フォントを選択"),
    "font_search": ("Search fonts...", "ဖောင့် ရှာရန်...", "ค้นหาฟอนต์...", "フォントを検索..."),
    "font_file": ("Add font file...", "ဖောင့်ဖိုင် ထည့်မည်...", "เพิ่มไฟล์ฟอนต์...", "フォントファイル..."),
    "font_loading": ("Loading fonts...", "ဖောင့်များ ရှာနေသည်...", "กำลังโหลดฟอนต์...", "フォント読込中..."),
    "font_count": ("{n} fonts", "ဖောင့် {n} ခု", "{n} ฟอนต์", "{n} フォント"),
    "choose_size": ("Choose Size (Inches)", "ဆိုဒ်ရွေးပါ (လက်မ)", "เลือกขนาด (นิ้ว)", "サイズ選択（インチ）"),
    "custom": ("Custom", "စိတ်ကြိုက်", "กำหนดเอง", "カスタム"),
    "add": ("Add", "ထည့်", "เพิ่ม", "追加"),
    "clear": ("Clear", "ဖျက်", "ล้าง", "クリア"),
    "selected_fmt": ("Selected: {sizes}  @ {dpi} dpi", "ရွေးထားသည်: {sizes}  @ {dpi} dpi",
                     "เลือกแล้ว: {sizes}  @ {dpi} dpi", "選択中: {sizes}  @ {dpi} dpi"),
    "adjust": ("Adjust Image Size and Position", "ပုံအရွယ်အစားနှင့် နေရာ ညှိရန်",
               "ปรับขนาดและตำแหน่งรูป", "画像のサイズと位置を調整"),
    "horizontal": ("Horizontal", "ဘေးတိုက်", "แนวนอน", "水平"),
    "vertical": ("Vertical", "ဒေါင်လိုက်", "แนวตั้ง", "垂直"),
    "scale": ("Scale", "ချဲ့/ချုံ့", "สเกล", "拡大率"),
    "default": ("Default", "မူလ", "ค่าเริ่มต้น", "標準"),
    "edit": ("Edit", "ပြင်ဆင်", "แก้ไข", "編集"),
    "proc_option": ("Processing Option", "လုပ်ဆောင်မည့် ပုံစံ", "ตัวเลือกการประมวลผล", "処理オプション"),
    "batch": ("Batch", "အစုလိုက်", "ทั้งหมดพร้อมกัน", "一括"),
    "step": ("Step-by-Step (Enter)", "တစ်ပုံချင်း (Enter)", "ทีละรูป (Enter)", "1枚ずつ (Enter)"),
    "start": ("Start Process", "စတင်မည်", "เริ่มประมวลผล", "処理を開始"),
    "save_next": ("Save & Next (Enter)", "သိမ်းပြီး ရှေ့ဆက် (Enter)", "บันทึกและถัดไป (Enter)", "保存して次へ (Enter)"),
    "ready": ("Ready", "အသင့်ဖြစ်ပါပြီ", "พร้อม", "準備完了"),
    "shortcuts": (
        "Shortcuts: arrows = position  |  + / - = scale  |  Shift = x5\nEnter = save & next (Step mode)  |  Esc = stop",
        "ဖြတ်လမ်းခလုတ်: မြှားခလုတ် = နေရာ  |  + / - = ချဲ့/ချုံ့  |  Shift = x5\nEnter = သိမ်းပြီး ရှေ့ဆက် (Step mode)  |  Esc = ရပ်မည်",
        "คีย์ลัด: ลูกศร = ตำแหน่ง  |  + / - = สเกล  |  Shift = x5\nEnter = บันทึกและถัดไป (โหมดทีละรูป)  |  Esc = หยุด",
        "ショートカット: 矢印 = 位置  |  + / - = 拡大縮小  |  Shift = x5\nEnter = 保存して次へ（ステップモード）  |  Esc = 停止"),
    "sample": (
        "Sample page - press Choose (folder) or Photos to load your photos",
        "နမူနာစာမျက်နှာ - ဖိုလ်ဒါ (ရွေးမည်) သို့မဟုတ် ဓာတ်ပုံများ ကိုနှိပ်ပြီး ပုံထည့်ပါ",
        "หน้าตัวอย่าง - กด เลือก (โฟลเดอร์) หรือ รูปภาพ เพื่อโหลดรูปของคุณ",
        "サンプルページ - 「選択」(フォルダ) または「写真」を押して写真を読み込みます"),
    "step_hint": (
        "STEP MODE: press Enter (or Save & Next) to save and go to the next photo",
        "STEP MODE: Enter (သို့) သိမ်းပြီး ရှေ့ဆက် ကိုနှိပ်ပါ",
        "โหมดทีละรูป: กด Enter (หรือ บันทึกและถัดไป) เพื่อบันทึกและไปรูปถัดไป",
        "ステップモード: Enter（または「保存して次へ」）で保存して次の写真へ"),
    "settings_saved": ("Settings saved", "ချိန်ညှိချက်များ သိမ်းပြီးပါပြီ", "บันทึกการตั้งค่าแล้ว", "設定を保存しました"),
    "set_saved": ("{n} saved", "{n} သိမ်းပြီးပါပြီ", "บันทึก {n} แล้ว", "{n} を保存しました"),
    "custom_err": ("Enter custom W and H in inches", "စိတ်ကြိုက် အကျယ်နှင့် အမြင့် (လက်မ) ထည့်ပါ",
                   "กรอกความกว้างและความสูงเป็นนิ้ว", "カスタムの幅と高さをインチで入力してください"),
    "cant_open": ("Can't open {name}", "{name} ကို ဖွင့်မရပါ", "เปิด {name} ไม่ได้", "{name} を開けません"),
    "step_not_running": (
        "Step mode is not running. Choose Step-by-Step, then press Start Process first.",
        "Step mode မစတင်ရသေးပါ။ တစ်ပုံချင်း ကိုရွေးပြီး စတင်မည် ကို အရင်နှိပ်ပါ။",
        "โหมดทีละรูปยังไม่ทำงาน เลือก ทีละรูป แล้วกด เริ่มประมวลผล ก่อน",
        "ステップモードが開始されていません。「1枚ずつ」を選び、先に「処理を開始」を押してください。"),
    "step_started": (
        "Step mode: adjust, then press Enter to save & go next. Esc to stop.",
        "Step mode: ညှိပြီး Enter နှိပ်ပါ။ Esc နှိပ်ရင် ရပ်မည်။",
        "โหมดทีละรูป: ปรับแต่ง แล้วกด Enter เพื่อบันทึกและไปต่อ กด Esc เพื่อหยุด",
        "ステップモード: 調整してEnterで保存して次へ。Escで停止。"),
    "step_stopped": ("Step mode stopped", "Step mode ရပ်လိုက်ပါပြီ", "หยุดโหมดทีละรูปแล้ว", "ステップモードを停止しました"),
    "processing": ("Processing {i} / {n}", "လုပ်ဆောင်နေသည် {i} / {n}", "กำลังประมวลผล {i} / {n}", "処理中 {i} / {n}"),
    "done": ("Done", "ပြီးပါပြီ", "เสร็จสิ้น", "完了"),
    "done_err": ("Done with {n} error(s)", "ပြီးပါပြီ (အမှား {n} ခု)", "เสร็จสิ้น พบข้อผิดพลาด {n} รายการ", "完了（エラー {n} 件）"),
    "saved_to": ("Saved to:\n{root}", "သိမ်းထားသည့်နေရာ:\n{root}", "บันทึกไว้ที่:\n{root}", "保存先:\n{root}"),
    "errors": ("Errors:", "အမှားများ:", "ข้อผิดพลาด:", "エラー:"),
    "last_sent": ("Last image sent, finishing...", "နောက်ဆုံးပုံ ပို့ပြီးပါပြီ၊ ပြီးအောင်လုပ်နေသည်...",
                  "ส่งรูปสุดท้ายแล้ว กำลังเสร็จสิ้น...", "最後の画像を送信しました。完了処理中..."),
    "saved_progress": ("Saved {a} / {b}", "သိမ်းပြီး {a} / {b}", "บันทึกแล้ว {a} / {b}", "保存済み {a} / {b}"),
    "choose_first": ("Choose a photo folder first.", "ဓာတ်ပုံ ဖိုလ်ဒါကို အရင်ရွေးပါ။",
                     "กรุณาเลือกโฟลเดอร์รูปภาพก่อน", "先に写真フォルダを選択してください。"),
    "logo_err": ("Can't open this logo file.", "ဤလိုဂိုဖိုင်ကို ဖွင့်မရပါ။",
                 "ไม่สามารถเปิดไฟล์โลโก้นี้ได้", "このロゴファイルを開けません。"),
    # ---- license
    "lic_title": ("Activate Aperture Studio", "Aperture Studio ကို အသုံးပြုခွင့်ဖွင့်ရန်",
                  "เปิดใช้งาน Aperture Studio", "Aperture Studio のライセンス認証"),
    "lic_machine_lbl": ("Your machine code", "သင့်စက်ကုဒ်", "รหัสเครื่องของคุณ", "このPCのコード"),
    "lic_send": ("Send this code to get your license key.", "လိုင်စင်ကီးရယူရန် ဤကုဒ်ကို ပို့ပေးပါ။",
                 "ส่งรหัสนี้เพื่อรับคีย์ลิขสิทธิ์", "このコードを送ってライセンスキーを受け取ってください。"),
    "lic_paste": ("Paste", "Paste လုပ်မည်", "วาง", "貼り付け"),
    "lic_remove": ("Remove license", "လိုင်စင် ဖယ်ရှားမည်", "ลบลิขสิทธิ์", "ライセンスを削除"),
    "lic_remove_ask": ("Remove the license from this computer? You will need to enter a key again to use the app.",
                       "ဤကွန်ပျူတာမှ လိုင်စင်ကို ဖယ်ရှားမလား? အက်ပ်ကို ပြန်သုံးရန် ကီးကို ပြန်ထည့်ရပါမည်။",
                       "ลบลิขสิทธิ์ออกจากเครื่องนี้หรือไม่? ต้องใส่คีย์ใหม่เพื่อใช้งานแอปอีกครั้ง",
                       "このコンピュータからライセンスを削除しますか？アプリを使うには再度キーの入力が必要です。"),
    "lic_removed": ("License removed. Enter a new key to keep using the app.",
                    "လိုင်စင် ဖယ်ရှားပြီးပါပြီ။ အက်ပ်ကို ဆက်သုံးရန် ကီးအသစ် ထည့်ပါ။",
                    "ลบลิขสิทธิ์แล้ว ใส่คีย์ใหม่เพื่อใช้งานต่อ",
                    "ライセンスを削除しました。続けて使うには新しいキーを入力してください。"),
    "lic_no_key": ("No license is stored on this computer.", "ဤကွန်ပျူတာတွင် လိုင်စင် မရှိပါ။",
                   "ไม่มีลิขสิทธิ์ในเครื่องนี้", "このコンピュータにはライセンスがありません。"),
    "contact_pick": ("Contact us on", "ဆက်သွယ်ရန် နေရာရွေးပါ", "เลือกช่องทางติดต่อ", "連絡方法を選択"),
    "lic_enter": ("License key", "လိုင်စင်ကီး", "คีย์ลิขสิทธิ์", "ライセンスキー"),
    "lic_activate": ("Activate", "အသုံးပြုခွင့်ဖွင့်မည်", "เปิดใช้งาน", "認証する"),
    "lic_copy": ("Copy code", "ကုဒ် ကူးမည်", "คัดลอกรหัส", "コードをコピー"),
    "lic_contact": ("Contact to buy / renew", "ဝယ်ယူရန် / သက်တမ်းတိုးရန် ဆက်သွယ်ပါ",
                    "ติดต่อซื้อ / ต่ออายุ", "購入・更新のお問い合わせ"),
    "lic_quit": ("Quit", "ထွက်မည်", "ออก", "終了"),
    "lic_close": ("Close", "ပိတ်မည်", "ปิด", "閉じる"),
    "lic_ok": ("Activated. Valid until {date}", "အသုံးပြုခွင့် ရပါပြီ။ {date} အထိ သုံးနိုင်သည်",
               "เปิดใช้งานแล้ว ใช้ได้ถึง {date}", "認証しました。{date} まで有効"),
    "lic_status": ("License: until {date} ({n} days left)", "လိုင်စင်: {date} အထိ (ကျန် {n} ရက်)",
                   "ลิขสิทธิ์: ถึง {date} (เหลือ {n} วัน)", "ライセンス: {date} まで（残り {n} 日）"),
    "lic_btn": ("License / Enter key", "လိုင်စင် / ကီးထည့်ရန်", "ลิขสิทธิ์ / ใส่คีย์", "ライセンス / キー入力"),
    "lic_life": ("License: Lifetime", "လိုင်စင်: တသက်လုံး", "ลิขสิทธิ์: ตลอดชีพ", "ライセンス: 永久"),
    "lic_ok_life": ("Activated. Lifetime license", "အသုံးပြုခွင့် ရပါပြီ။ တသက်လုံး သုံးနိုင်သည်",
                    "เปิดใช้งานแล้ว ใช้ได้ตลอดชีพ", "認証しました。永久ライセンス"),
    "lic_none": ("A license key is required.", "လိုင်စင်ကီး လိုအပ်ပါသည်။",
                 "ต้องใช้คีย์ลิขสิทธิ์", "ライセンスキーが必要です。"),
    "lic_bad": ("Invalid key. Check and try again.", "ကီး မမှန်ပါ။ ပြန်စစ်ပြီး ထပ်ကြိုးစားပါ။",
                "คีย์ไม่ถูกต้อง ตรวจสอบแล้วลองอีกครั้ง", "キーが無効です。確認してやり直してください。"),
    "lic_machine": ("This key belongs to another computer.", "ဤကီးသည် အခြားကွန်ပျူတာအတွက် ဖြစ်သည်။",
                    "คีย์นี้เป็นของเครื่องอื่น", "このキーは別のPC用です。"),
    "lic_expired": ("This key has expired. Please renew.", "ဤကီး သက်တမ်းကုန်သွားပါပြီ။ သက်တမ်းတိုးပါ။",
                    "คีย์นี้หมดอายุแล้ว กรุณาต่ออายุ", "このキーは期限切れです。更新してください。"),
    "lic_clock": ("System date looks wrong. Please correct your computer's clock.",
                  "စနစ်ရက်စွဲ မှားနေပုံရသည်။ ကွန်ပျူတာနာရီကို ပြင်ပါ။",
                  "วันที่ของระบบดูไม่ถูกต้อง โปรดแก้ไขนาฬิกาของเครื่อง",
                  "システムの日付が正しくありません。PCの時計を修正してください。"),
    # ---- update
    "upd_btn": ("Check for updates", "Update စစ်ဆေးရန်", "ตรวจสอบอัปเดต", "アップデートを確認"),
    "upd_title": ("Software Update", "Software Update", "อัปเดตซอฟต์แวร์", "ソフトウェアアップデート"),
    "upd_current": ("Current version: {v}", "လက်ရှိ version: {v}", "เวอร์ชันปัจจุบัน: {v}", "現在のバージョン: {v}"),
    "upd_checking": ("Checking for updates...", "Update စစ်ဆေးနေသည်...", "กำลังตรวจสอบอัปเดต...", "アップデートを確認中..."),
    "upd_latest": ("You have the latest version.", "သင်သည် နောက်ဆုံး version ကို သုံးနေပါသည်။",
                   "คุณใช้เวอร์ชันล่าสุดแล้ว", "最新バージョンをご利用中です。"),
    "upd_new": ("New version {v} is available!", "Version အသစ် {v} ရပါပြီ!",
                "มีเวอร์ชันใหม่ {v} แล้ว!", "新しいバージョン {v} が利用できます！"),
    "upd_download": ("Download update", "Update ကို ဒေါင်းလုဒ်လုပ်မည်", "ดาวน์โหลดอัปเดต", "アップデートをダウンロード"),
    "upd_later": ("Later", "နောက်မှ", "ภายหลัง", "あとで"),
    "upd_fail": ("Could not check for updates. Check your internet connection.",
                 "Update စစ်မရပါ။ အင်တာနက်ချိတ်ဆက်မှု စစ်ပါ။",
                 "ตรวจสอบอัปเดตไม่ได้ กรุณาตรวจสอบอินเทอร์เน็ต", "アップデートを確認できません。インターネット接続を確認してください。"),
    "upd_nourl": ("Update link is not set yet.", "Update link မသတ်မှတ်ရသေးပါ။",
                  "ยังไม่ได้ตั้งค่าลิงก์อัปเดต", "アップデートのリンクが未設定です。"),
    "upd_install_hint": ("After downloading: open the .dmg and drag the app into Applications (replace the old one).",
                         "ဒေါင်းပြီးရင် .dmg ကိုဖွင့်ပြီး app ကို Applications ထဲ ဆွဲထည့်ပါ (အဟောင်းကို Replace လုပ်ပါ)။",
                         "หลังดาวน์โหลด: เปิดไฟล์ .dmg แล้วลากแอปไปที่ Applications (แทนที่ของเดิม)",
                         "ダウンロード後: .dmg を開き、アプリを Applications にドラッグして置き換えてください。"),
    # ---- telegram
    "telegram": ("Telegram", "Telegram", "Telegram", "Telegram"),
    "tg_send": ("Send to Telegram when saved", "သိမ်းပြီးတာနဲ့ Telegram သို့ ပို့မည်",
                "ส่งไป Telegram เมื่อบันทึก", "保存と同時にTelegramへ送信"),
    "tg_setup": ("Setup", "ချိတ်ဆက်ရန်", "ตั้งค่า", "設定"),
    "tg_title": ("Telegram Setup", "Telegram ချိတ်ဆက်ရန်", "ตั้งค่า Telegram", "Telegram設定"),
    "tg_help": (
        "1) In Telegram open @BotFather, send /newbot and copy the token.\n2) Send any message to your bot (or add the bot to your group / channel).\n3) Paste the token, press Find ID, then Test.",
        "၁) Telegram မှာ @BotFather ကိုဖွင့်ပြီး /newbot ပို့ကာ token ကို ကူးပါ။\n၂) သင့် bot ကို မက်ဆေ့ချ်တစ်ခု ပို့ပါ (သို့) bot ကို group / channel ထဲ ထည့်ပါ။\n၃) Token ကို paste လုပ်ပြီး ID ရှာမည် ကိုနှိပ်ပါ၊ ပြီးရင် စမ်းမည် ကိုနှိပ်ပါ။",
        "1) ใน Telegram เปิด @BotFather ส่ง /newbot แล้วคัดลอกโทเคน\n2) ส่งข้อความอะไรก็ได้ไปที่บอท (หรือเพิ่มบอทเข้ากลุ่ม / แชนเนล)\n3) วางโทเคน กด ค้นหา ID แล้วกด ทดสอบ",
        "1) Telegramで@BotFatherを開き、/newbotを送ってトークンをコピーします。\n2) ボットに何かメッセージを送ります（またはボットをグループ／チャンネルに追加）。\n3) トークンを貼り付け、「ID取得」→「テスト」を押します。"),
    "tg_find": ("Find ID", "ID ရှာမည်", "ค้นหา ID", "ID取得"),
    "tg_test": ("Test", "စမ်းမည်", "ทดสอบ", "テスト"),
    "tg_missing": ("Enter the bot token and Chat ID first (Telegram Setup).",
                   "Bot token နဲ့ Chat ID ကို အရင်ထည့်ပါ (Telegram ချိတ်ဆက်ရန်)။",
                   "กรอกโทเคนบอทและ Chat ID ก่อน (ตั้งค่า Telegram)",
                   "先にボットのトークンとChat IDを入力してください（Telegram設定）。"),
    "tg_ok": ("Telegram connected ✓", "Telegram ချိတ်ဆက်မှု အောင်မြင်ပါပြီ ✓",
              "เชื่อมต่อ Telegram สำเร็จ ✓", "Telegramに接続しました ✓"),
    "tg_found": ("Chat ID found ✓", "Chat ID တွေ့ပါပြီ ✓", "พบ Chat ID แล้ว ✓", "Chat IDを取得しました ✓"),
    "tg_nochat": ("No chat found. Send a message to your bot first, then press Find ID.",
                  "Chat မတွေ့ပါ။ bot ကို မက်ဆေ့ချ်တစ်ခု အရင်ပို့ပြီး ID ရှာမည် ကိုနှိပ်ပါ။",
                  "ไม่พบแชท ส่งข้อความไปที่บอทก่อน แล้วกด ค้นหา ID",
                  "チャットが見つかりません。先にボットにメッセージを送ってから「ID取得」を押してください。"),
    "tg_fail": ("Telegram error: {err}", "Telegram အမှား: {err}", "ข้อผิดพลาด Telegram: {err}", "Telegramエラー: {err}"),
    "tg_sending": ("Sending to Telegram {a} / {b}", "Telegram သို့ ပို့နေသည် {a} / {b}",
                   "กำลังส่งไป Telegram {a} / {b}", "Telegramへ送信中 {a} / {b}"),
    "send_title": ("Send after saving", "သိမ်းပြီးနောက် ပို့မည့်နေရာ", "ส่งหลังบันทึก", "保存後の送信先"),
    "send_hint": ("Choose where to send the saved photos.", "သိမ်းထားသော ပုံများကို ပို့လိုသည့်နေရာ ရွေးပါ။",
                  "เลือกที่ที่จะส่งรูปที่บันทึกไว้", "保存した写真の送信先を選んでください。"),
    "messenger": ("Messenger", "Messenger", "Messenger", "Messenger"),
    "send_continue": ("Continue", "ဆက်လုပ်မည်", "ดำเนินการต่อ", "続ける"),
    "send_cancel": ("Cancel", "မလုပ်တော့ပါ", "ยกเลิก", "キャンセル"),
    "msgr_note": ("Messenger: the output folder and Messenger will open so you can drag the photos into your chat.",
                  "Messenger: ပုံများရှိသော ဖိုလ်ဒါနှင့် Messenger ကို ဖွင့်ပေးမည်၊ ပုံများကို chat ထဲ ဆွဲထည့်ပါ။",
                  "Messenger: จะเปิดโฟลเดอร์ผลลัพธ์และ Messenger ให้ ลากรูปไปวางในแชทได้เลย",
                  "Messenger: 出力フォルダとMessengerを開きます。写真をチャットにドラッグしてください。"),
    "msgr_opened": ("Messenger opened. Drag the photos from the folder into your chat.",
                    "Messenger ဖွင့်ပြီးပါပြီ။ ဖိုလ်ဒါထဲက ပုံများကို chat ထဲ ဆွဲထည့်ပါ။",
                    "เปิด Messenger แล้ว ลากรูปจากโฟลเดอร์ไปวางในแชท",
                    "Messengerを開きました。フォルダの写真をチャットにドラッグしてください。"),
    "tg_sent": ("Sent {n} file(s) to Telegram.", "Telegram သို့ ဖိုင် {n} ခု ပို့ပြီးပါပြီ။",
                "ส่ง {n} ไฟล์ไป Telegram แล้ว", "Telegramへ {n} 件送信しました。"),
}

# ---- extra languages: key -> (ko, zh_cn, zh_tw)
EXTRA = {
    "language": ("언어", "语言", "語言"),
    "button_color": ("버튼 색상", "按钮颜色", "按鈕顏色"),
    "save": ("저장", "保存", "儲存"),
    "photo_folder": ("사진 폴더", "照片文件夹", "照片資料夾"),
    "no_folder": ("폴더가 선택되지 않음", "未选择文件夹", "未選擇資料夾"),
    "choose": ("선택", "选择", "選擇"),
    "photos": ("사진", "照片", "照片"),
    "count_folder": ("이 폴더: 이미지 {n}장", "此文件夹中: {n} 张图片", "此資料夾中: {n} 張圖片"),
    "count_sel": ("선택됨: 이미지 {n}장", "已选择: {n} 张图片", "已選擇: {n} 張圖片"),
    "selected_photos": ("선택한 사진 {n}장", "已选 {n} 张照片", "已選 {n} 張照片"),
    "border": ("테두리 있음", "有边框", "有邊框"),
    "borderless": ("테두리 없음", "无边框", "無邊框"),
    "border_width": ("테두리 너비", "边框宽度", "邊框寬度"),
    "logo": ("로고", "标志", "標誌"),
    "no_logo": ("로고 없음", "无标志", "無標誌"),
    "on": ("켜기", "开", "開"),
    "off": ("끄기", "关", "關"),
    "size": ("크기", "大小", "大小"),
    "left_right": ("좌 - 우", "左 - 右", "左 - 右"),
    "top_bottom": ("상 - 하", "上 - 下", "上 - 下"),
    "text_wm": ("텍스트 워터마크", "文字水印", "文字浮水印"),
    "enter_text": ("텍스트 입력", "输入文字", "輸入文字"),
    "font_pick": ("글꼴 선택", "选择字体", "選擇字型"),
    "font_search": ("글꼴 검색...", "搜索字体...", "搜尋字型..."),
    "font_file": ("글꼴 파일 추가...", "添加字体文件...", "加入字型檔..."),
    "font_loading": ("글꼴 불러오는 중...", "正在加载字体...", "正在載入字型..."),
    "font_count": ("글꼴 {n}개", "{n} 个字体", "{n} 個字型"),
    "choose_size": ("크기 선택 (인치)", "选择尺寸（英寸）", "選擇尺寸（英寸）"),
    "custom": ("사용자 지정", "自定义", "自訂"),
    "add": ("추가", "添加", "新增"),
    "clear": ("지우기", "清除", "清除"),
    "selected_fmt": ("선택됨: {sizes}  @ {dpi} dpi", "已选择: {sizes}  @ {dpi} dpi", "已選擇: {sizes}  @ {dpi} dpi"),
    "adjust": ("이미지 크기 및 위치 조정", "调整图片大小和位置", "調整圖片大小和位置"),
    "horizontal": ("가로", "水平", "水平"),
    "vertical": ("세로", "垂直", "垂直"),
    "scale": ("배율", "缩放", "縮放"),
    "default": ("기본값", "默认", "預設"),
    "edit": ("편집", "编辑", "編輯"),
    "proc_option": ("처리 옵션", "处理选项", "處理選項"),
    "batch": ("일괄", "批量", "批次"),
    "step": ("한 장씩 (Enter)", "逐张处理 (Enter)", "逐張處理 (Enter)"),
    "start": ("처리 시작", "开始处理", "開始處理"),
    "save_next": ("저장 후 다음 (Enter)", "保存并下一张 (Enter)", "儲存並下一張 (Enter)"),
    "ready": ("준비 완료", "就绪", "就緒"),
    "shortcuts": (
        "단축키: 방향키 = 위치  |  + / - = 배율  |  Shift = x5\nEnter = 저장 후 다음 (단계 모드)  |  Esc = 중지",
        "快捷键: 方向键 = 位置  |  + / - = 缩放  |  Shift = x5\nEnter = 保存并下一张（逐张模式）  |  Esc = 停止",
        "快捷鍵: 方向鍵 = 位置  |  + / - = 縮放  |  Shift = x5\nEnter = 儲存並下一張（逐張模式）  |  Esc = 停止"),
    "sample": (
        "샘플 페이지 - 선택(폴더) 또는 사진을 눌러 사진을 불러오세요",
        "示例页面 - 点击“选择”（文件夹）或“照片”以加载您的照片",
        "範例頁面 - 點擊「選擇」（資料夾）或「照片」以載入您的照片"),
    "step_hint": (
        "단계 모드: Enter(또는 저장 후 다음)를 눌러 저장하고 다음 사진으로 이동",
        "逐张模式: 按 Enter（或“保存并下一张”）保存并进入下一张照片",
        "逐張模式: 按 Enter（或「儲存並下一張」）儲存並進入下一張照片"),
    "settings_saved": ("설정이 저장되었습니다", "设置已保存", "設定已儲存"),
    "set_saved": ("{n} 저장됨", "已保存 {n}", "已儲存 {n}"),
    "custom_err": ("사용자 지정 너비와 높이를 인치로 입력하세요", "请输入自定义宽度和高度（英寸）", "請輸入自訂寬度和高度（英寸）"),
    "cant_open": ("{name}을(를) 열 수 없습니다", "无法打开 {name}", "無法開啟 {name}"),
    "step_not_running": (
        "단계 모드가 실행 중이 아닙니다. 한 장씩을 선택한 후 먼저 처리 시작을 누르세요.",
        "逐张模式尚未运行。请先选择“逐张处理”，然后点击“开始处理”。",
        "逐張模式尚未執行。請先選擇「逐張處理」，然後點擊「開始處理」。"),
    "step_started": (
        "단계 모드: 조정 후 Enter를 눌러 저장하고 다음으로. Esc로 중지.",
        "逐张模式: 调整后按 Enter 保存并进入下一张。按 Esc 停止。",
        "逐張模式: 調整後按 Enter 儲存並進入下一張。按 Esc 停止。"),
    "step_stopped": ("단계 모드가 중지되었습니다", "逐张模式已停止", "逐張模式已停止"),
    "processing": ("처리 중 {i} / {n}", "正在处理 {i} / {n}", "正在處理 {i} / {n}"),
    "done": ("완료", "完成", "完成"),
    "done_err": ("완료 (오류 {n}건)", "完成（{n} 个错误）", "完成（{n} 個錯誤）"),
    "saved_to": ("저장 위치:\n{root}", "保存位置:\n{root}", "儲存位置:\n{root}"),
    "errors": ("오류:", "错误:", "錯誤:"),
    "last_sent": ("마지막 이미지를 전송했습니다. 마무리 중...", "最后一张图片已发送，正在完成...", "最後一張圖片已傳送，正在完成..."),
    "saved_progress": ("저장됨 {a} / {b}", "已保存 {a} / {b}", "已儲存 {a} / {b}"),
    "choose_first": ("먼저 사진 폴더를 선택하세요.", "请先选择照片文件夹。", "請先選擇照片資料夾。"),
    "logo_err": ("이 로고 파일을 열 수 없습니다.", "无法打开此标志文件。", "無法開啟此標誌檔案。"),
    # ---- license
    "lic_title": ("Aperture Studio 활성화", "激活 Aperture Studio", "啟用 Aperture Studio"),
    "lic_machine_lbl": ("내 컴퓨터 코드", "您的设备代码", "您的裝置代碼"),
    "lic_send": ("이 코드를 보내 라이선스 키를 받으세요.", "请将此代码发送给我们以获取许可证密钥。",
                 "請將此代碼傳送給我們以取得授權金鑰。"),
    "lic_paste": ("붙여넣기", "粘贴", "貼上"),
    "lic_remove": ("라이선스 제거", "移除许可证", "移除授權"),
    "lic_remove_ask": ("이 컴퓨터에서 라이선스를 제거할까요? 앱을 사용하려면 키를 다시 입력해야 합니다.",
                       "要从这台电脑移除许可证吗？之后需要重新输入密钥才能使用。",
                       "要從這台電腦移除授權嗎？之後需要重新輸入金鑰才能使用。"),
    "lic_removed": ("라이선스를 제거했습니다. 계속 사용하려면 새 키를 입력하세요.",
                    "许可证已移除。请输入新密钥继续使用。",
                    "授權已移除。請輸入新金鑰以繼續使用。"),
    "lic_no_key": ("이 컴퓨터에 저장된 라이선스가 없습니다.", "这台电脑上没有许可证。", "這台電腦上沒有授權。"),
    "contact_pick": ("문의 채널 선택", "选择联系方式", "選擇聯絡方式"),
    "lic_enter": ("라이선스 키", "许可证密钥", "授權金鑰"),
    "lic_activate": ("활성화", "激活", "啟用"),
    "lic_copy": ("코드 복사", "复制代码", "複製代碼"),
    "lic_contact": ("구매 / 갱신 문의", "联系购买 / 续费", "聯絡購買 / 續約"),
    "lic_quit": ("종료", "退出", "結束"),
    "lic_close": ("닫기", "关闭", "關閉"),
    "lic_ok": ("활성화되었습니다. {date}까지 유효", "已激活，有效期至 {date}", "已啟用，有效期至 {date}"),
    "lic_status": ("라이선스: {date}까지 ({n}일 남음)", "许可证: 至 {date}（剩余 {n} 天）",
                   "授權: 至 {date}（剩餘 {n} 天）"),
    "lic_btn": ("라이선스 / 키 입력", "许可证 / 输入密钥", "授權 / 輸入金鑰"),
    "lic_life": ("라이선스: 평생", "许可证: 永久", "授權: 永久"),
    "lic_ok_life": ("활성화되었습니다. 평생 라이선스", "已激活，永久许可证", "已啟用，永久授權"),
    "lic_none": ("라이선스 키가 필요합니다.", "需要许可证密钥。", "需要授權金鑰。"),
    "lic_bad": ("키가 올바르지 않습니다. 확인 후 다시 시도하세요.", "密钥无效，请检查后重试。",
                "金鑰無效，請檢查後重試。"),
    "lic_machine": ("이 키는 다른 컴퓨터용입니다.", "此密钥属于另一台电脑。", "此金鑰屬於另一台電腦。"),
    "lic_expired": ("이 키는 만료되었습니다. 갱신해 주세요.", "此密钥已过期，请续费。", "此金鑰已過期，請續約。"),
    "lic_clock": ("시스템 날짜가 올바르지 않습니다. 컴퓨터 시계를 수정하세요.",
                  "系统日期似乎不正确，请校正电脑时钟。", "系統日期似乎不正確，請校正電腦時鐘。"),
    # ---- telegram
    "telegram": ("Telegram", "Telegram", "Telegram"),
    "tg_send": ("저장 시 Telegram으로 전송", "保存后发送到 Telegram", "儲存後傳送到 Telegram"),
    "tg_setup": ("설정", "设置", "設定"),
    "tg_title": ("Telegram 설정", "Telegram 设置", "Telegram 設定"),
    "tg_help": (
        "1) Telegram에서 @BotFather를 열고 /newbot을 보내 토큰을 복사하세요.\n2) 봇에게 아무 메시지나 보내세요 (또는 봇을 그룹/채널에 추가).\n3) 토큰을 붙여넣고 ID 찾기, 테스트를 누르세요.",
        "1) 在 Telegram 中打开 @BotFather，发送 /newbot 并复制令牌。\n2) 给你的机器人发送任意消息（或将机器人加入群组/频道）。\n3) 粘贴令牌，点击“获取 ID”，再点击“测试”。",
        "1) 在 Telegram 中開啟 @BotFather，傳送 /newbot 並複製權杖。\n2) 對你的機器人傳送任意訊息（或將機器人加入群組/頻道）。\n3) 貼上權杖，點擊「取得 ID」，再點擊「測試」。"),
    "tg_find": ("ID 찾기", "获取 ID", "取得 ID"),
    "tg_test": ("테스트", "测试", "測試"),
    "tg_missing": ("먼저 봇 토큰과 Chat ID를 입력하세요 (Telegram 설정).",
                   "请先填写机器人令牌和 Chat ID（Telegram 设置）。",
                   "請先填寫機器人權杖和 Chat ID（Telegram 設定）。"),
    "tg_ok": ("Telegram 연결 성공 ✓", "Telegram 连接成功 ✓", "Telegram 連線成功 ✓"),
    "tg_found": ("Chat ID를 찾았습니다 ✓", "已获取 Chat ID ✓", "已取得 Chat ID ✓"),
    "tg_nochat": ("채팅을 찾을 수 없습니다. 먼저 봇에게 메시지를 보낸 후 ID 찾기를 누르세요.",
                  "未找到聊天。请先给机器人发送一条消息，再点击“获取 ID”。",
                  "找不到聊天。請先對機器人傳送一則訊息，再點擊「取得 ID」。"),
    "tg_fail": ("Telegram 오류: {err}", "Telegram 错误: {err}", "Telegram 錯誤: {err}"),
    "tg_sending": ("Telegram으로 전송 중 {a} / {b}", "正在发送到 Telegram {a} / {b}", "正在傳送到 Telegram {a} / {b}"),
    "send_title": ("저장 후 전송", "保存后发送", "儲存後傳送"),
    "send_hint": ("저장한 사진을 보낼 곳을 선택하세요.", "请选择保存后照片的发送位置。", "請選擇儲存後照片的傳送位置。"),
    "messenger": ("Messenger", "Messenger", "Messenger"),
    "send_continue": ("계속", "继续", "繼續"),
    "send_cancel": ("취소", "取消", "取消"),
    "msgr_note": ("Messenger: 출력 폴더와 Messenger가 열립니다. 사진을 채팅창에 끌어다 놓으세요.",
                  "Messenger: 将打开输出文件夹和 Messenger，请把照片拖到聊天窗口。",
                  "Messenger: 將開啟輸出資料夾和 Messenger，請把照片拖曳到聊天視窗。"),
    "msgr_opened": ("Messenger를 열었습니다. 폴더의 사진을 채팅창에 끌어다 놓으세요.",
                    "已打开 Messenger，请把文件夹中的照片拖到聊天窗口。",
                    "已開啟 Messenger，請把資料夾中的照片拖曳到聊天視窗。"),
    "tg_sent": ("Telegram으로 {n}개 파일 전송 완료.", "已发送 {n} 个文件到 Telegram。", "已傳送 {n} 個檔案到 Telegram。"),
    "upd_btn": ("업데이트 확인", "检查更新", "檢查更新"),
    "upd_title": ("소프트웨어 업데이트", "软件更新", "軟體更新"),
    "upd_current": ("현재 버전: {v}", "当前版本: {v}", "目前版本: {v}"),
    "upd_checking": ("업데이트 확인 중...", "正在检查更新...", "正在檢查更新..."),
    "upd_latest": ("최신 버전을 사용 중입니다.", "您使用的已是最新版本。", "您使用的已是最新版本。"),
    "upd_new": ("새 버전 {v}을(를) 사용할 수 있습니다!", "发现新版本 {v}！", "發現新版本 {v}！"),
    "upd_download": ("업데이트 다운로드", "下载更新", "下載更新"),
    "upd_later": ("나중에", "稍后", "稍後"),
    "upd_fail": ("업데이트를 확인할 수 없습니다. 인터넷 연결을 확인하세요.", "无法检查更新，请检查网络连接。", "無法檢查更新，請檢查網路連線。"),
    "upd_nourl": ("업데이트 링크가 아직 설정되지 않았습니다.", "尚未设置更新链接。", "尚未設定更新連結。"),
    "upd_install_hint": ("다운로드 후 .dmg를 열고 앱을 Applications로 끌어다 놓아 기존 앱을 교체하세요.",
                         "下载后打开 .dmg，把应用拖到 Applications 并替换旧版本。",
                         "下載後開啟 .dmg，把應用程式拖到 Applications 並取代舊版本。"),
}
assert set(EXTRA) == set(TR), (set(TR) ^ set(EXTRA))
for _k, _v in EXTRA.items():
    TR[_k] = tuple(TR[_k]) + _v


DEFAULTS = {
    "studio": "Aperture Studio",
    "folder": "",
    "logo_path": "",
    "text_value": "",
    "font": "Helvetica",
    "text_color": "#FFFFFF",
    "accent": DEFAULT_ACCENT,
    "lang": "my",
    "mode": "borderless",
    "border_pct": 5,
    "logo": {"on": True, "size": 15, "x": 3, "y": 3},
    "text": {"on": True, "size": 10, "x": 97, "y": 3},
    "credit": {"on": False, "text": "@creation_by_DNNH"},
    "telegram": {"on": False, "token": "", "chat": ""},
    "messenger": {"on": False},
    "sizes": ["5x7"],
    "active": "5x7",
    "dpi": 300,
    "adj": {"h": 0, "v": 0, "scale": 0},
    "sets": {
        "Set-1": {"h": 0, "v": 0, "scale": 0},
        "Set-2": {"h": 0, "v": 0, "scale": 0},
    },
    "active_set": "",
    "proc": "batch",
}


# logo position presets: name -> (x %, y %)   (0 = left/top edge, 100 = right/bottom edge)
LOGO_POS = {
    "Lower Middle": (50, 97),
    "Upper Middle": (50, 3),
    "Upper Right": (97, 3),
    "Lower Right": (97, 97),
    "Upper Left": (3, 3),
    "Lower Left": (3, 97),
}


# ----------------------------------------------------------------- core
def make_fb_icon(px=112):
    """Blue round 'f' icon drawn in code (no image file needed)."""
    S = px * 4
    k = S / 400
    white = (255, 255, 255, 255)
    layer = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    d.arc((214 * k, 100 * k, 344 * k, 230 * k), 180, 270, fill=white, width=int(52 * k))
    for x0, y0, x1, y1 in ((214, 165, 266, 400), (168, 200, 318, 245), (279, 100, 332, 152)):
        d.rectangle((x0 * k, y0 * k, x1 * k, y1 * k), fill=white)
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    ImageDraw.Draw(base).ellipse((0, 0, S - 1, S - 1), fill=(24, 119, 242, 255))
    base = Image.alpha_composite(base, layer)
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, S - 1, S - 1), fill=255)
    base.putalpha(ImageChops.multiply(base.getchannel("A"), mask))
    return base.resize((px, px), Image.LANCZOS)


def make_tg_icon(px=112):
    """Telegram-blue round icon with a white paper plane, drawn in code (no image file needed)."""
    S = px * 4
    k = S / 400
    blue = (42, 171, 238, 255)
    base = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)
    d.ellipse((0, 0, S - 1, S - 1), fill=blue)
    plane = [(84, 196), (318, 108), (276, 296), (205, 244), (163, 284), (160, 226)]
    d.polygon([(x * k, y * k) for x, y in plane], fill=(255, 255, 255, 255))
    d.line([(160 * k, 226 * k), (252 * k, 168 * k)], fill=blue, width=max(1, int(9 * k)))
    mask = Image.new("L", (S, S), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, S - 1, S - 1), fill=255)
    base.putalpha(ImageChops.multiply(base.getchannel("A"), mask))
    return base.resize((px, px), Image.LANCZOS)


def lighten(hex_color, f=0.1):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    r, g, b = (round(c + (255 - c) * f) for c in (r, g, b))
    return f"#{r:02x}{g:02x}{b:02x}"


def is_light(hex_color):
    h = hex_color.lstrip("#")
    r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
    return (0.299 * r + 0.587 * g + 0.114 * b) / 255 > 0.62


def merge(base, new):
    for k, v in new.items():
        if isinstance(v, dict) and isinstance(base.get(k), dict):
            merge(base[k], v)
        else:
            base[k] = v
    return base


def load_settings():
    s = copy.deepcopy(DEFAULTS)
    try:
        with open(CONFIG, "r", encoding="utf-8") as f:
            merge(s, json.load(f))
    except Exception:
        pass
    if not re.match(r"^#[0-9a-fA-F]{6}$", str(s.get("accent", ""))):
        s["accent"] = DEFAULT_ACCENT
    s["credit"]["on"] = False        # credit stamp always starts OFF; switch it ON when needed
    if s.get("lang") not in LANG_IDX:    # first run (nothing saved yet) -> Myanmar; afterwards the saved choice is kept
        s["lang"] = "my"
    if not s["sizes"]:
        s["sizes"] = ["5x7"]
    if s["active"] not in s["sizes"]:
        s["active"] = s["sizes"][0]
    return s


def parse_size(key):
    if key in PRESET_SIZES:
        return PRESET_SIZES[key]
    w, h = key.lower().split("x")
    return float(w), float(h)


def load_font(name, px):
    idx = 0
    if name in FONTS:
        path = FONTS[name]
    elif name.startswith("file:"):          # a font file the user picked by hand
        path = name[5:]
    else:
        path, idx = SYSTEM_FONTS.get(name, (None, 0))
    try:
        if path and os.path.exists(path):
            return ImageFont.truetype(path, px, index=idx)
    except Exception:
        pass
    try:
        return ImageFont.load_default(size=px)
    except TypeError:
        return ImageFont.load_default()


def text_layer(text, font_name, color, px):
    font = load_font(font_name, px)
    l, t, r, b = font.getbbox(text)
    layer = Image.new("RGBA", (max(1, r - l), max(1, b - t)), (0, 0, 0, 0))
    ImageDraw.Draw(layer).text((-l, -t), text, font=font, fill=color)
    return layer


def render(img, W, H, s, logo):
    """Draw one page of W x H pixels. Everything is in % so preview == final."""
    border = s["mode"] == "border"
    m = int(min(W, H) * s["border_pct"] / 100) if border else 0
    bw, bh = max(1, W - 2 * m), max(1, H - 2 * m)
    iw, ih = img.size
    base = min(bw / iw, bh / ih) if border else max(bw / iw, bh / ih)
    k = base * (1 + s["adj"]["scale"] / 100)
    nw, nh = max(1, round(iw * k)), max(1, round(ih * k))
    resized = img.resize((nw, nh), Image.LANCZOS)
    x = round(bw / 2 + s["adj"]["h"] / 100 * W - nw / 2)
    y = round(bh / 2 + s["adj"]["v"] / 100 * H - nh / 2)
    inner = Image.new("RGB", (bw, bh), "white")
    inner.paste(resized, (x, y))
    canvas = Image.new("RGB", (W, H), "white")
    canvas.paste(inner, (m, m))

    def put(layer, xp, yp):
        lw, lh = layer.size
        canvas.paste(layer, (round((W - lw) * xp / 100), round((H - lh) * yp / 100)), layer)

    if s["logo"]["on"] and logo is not None:
        lw = max(1, round(W * s["logo"]["size"] / 100))
        lh = max(1, round(logo.height * lw / logo.width))
        put(logo.resize((lw, lh), Image.LANCZOS), s["logo"]["x"], s["logo"]["y"])
    if s["text"]["on"] and s["text_value"].strip():
        px = max(6, round(W * s["text"]["size"] / 200))
        put(text_layer(s["text_value"], s["font"], s["text_color"], px), s["text"]["x"], s["text"]["y"])
    return canvas


def page_pixels(key, dpi, portrait):
    a, b = sorted(parse_size(key))
    w_in, h_in = (a, b) if portrait else (b, a)
    return round(w_in * dpi), round(h_in * dpi)


CREDIT_TEXT = "@creation_by_DNNH"


def add_credit(canvas, text=CREDIT_TEXT):
    """Stamp the credit text at the bottom-centre of the saved image."""
    if not text:
        return canvas
    W, H = canvas.size
    px = max(12, round(min(W, H) * 0.025))
    sw = max(1, px // 12)
    font = load_font("Helvetica", px)
    try:
        l, t, r, b = font.getbbox(text, stroke_width=sw)
        kw = {"stroke_width": sw, "stroke_fill": (0, 0, 0, 210)}
    except TypeError:
        l, t, r, b = font.getbbox(text)
        kw = {}
    x = (W - (r - l)) // 2 - l
    y = H - (b - t) - round(px * 1.1) - t
    overlay = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    ImageDraw.Draw(overlay).text((x, y), text, font=font, fill=(255, 255, 255, 235), **kw)
    return Image.alpha_composite(canvas.convert("RGBA"), overlay).convert("RGB")


def save_image(path, s, logo, out_root):
    img = ImageOps.exif_transpose(Image.open(path)).convert("RGB")
    portrait = img.height >= img.width
    name = os.path.splitext(os.path.basename(path))[0]
    saved = []
    for key in s["sizes"]:
        W, H = page_pixels(key, s["dpi"], portrait)
        out = render(img, W, H, s, logo)
        if s.get("credit", {}).get("on", True):
            out = add_credit(out, str(s["credit"].get("text", CREDIT_TEXT)).strip())
        folder = os.path.join(out_root, str(key))
        os.makedirs(folder, exist_ok=True)
        dest = os.path.join(folder, name + ".jpg")
        out.save(dest, "JPEG", quality=95, subsampling=0, dpi=(s["dpi"], s["dpi"]))
        saved.append(dest)
    return saved


# ------------------------------------------------------------- telegram
TG_API = "https://api.telegram.org/bot{token}/{method}"
TG_MAX = 50 * 1024 * 1024          # Telegram bot upload limit


def tg_ready(cfg):
    return bool(str(cfg.get("token", "")).strip() and str(cfg.get("chat", "")).strip())


def _tg_ctx():
    try:
        return ssl.create_default_context(cafile=certifi.where()) if certifi else ssl.create_default_context()
    except Exception:
        return ssl.create_default_context()


def _tg_call(token, method, fields=None, file_field=None, file_path=None, timeout=300):
    """Call the Telegram Bot API (standard library only). Returns the 'result' value."""
    url = TG_API.format(token=token.strip(), method=method)
    if file_path:
        boundary = "----ApertureStudio" + uuid.uuid4().hex
        body = bytearray()
        for k, v in (fields or {}).items():
            body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n').encode("utf-8")
        fname = os.path.basename(file_path).replace('"', "_")
        body += (f'--{boundary}\r\nContent-Disposition: form-data; name="{file_field}"; filename="{fname}"\r\n'
                 "Content-Type: application/octet-stream\r\n\r\n").encode("utf-8")
        with open(file_path, "rb") as f:
            body += f.read()
        body += f"\r\n--{boundary}--\r\n".encode("utf-8")
        data, ctype = bytes(body), f"multipart/form-data; boundary={boundary}"
    else:
        data, ctype = urllib.parse.urlencode(fields or {}).encode("utf-8"), "application/x-www-form-urlencoded"
    req = urllib.request.Request(url, data=data, headers={"Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_tg_ctx()) as r:
            res = json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            res = json.loads(e.read().decode("utf-8"))
        except Exception:
            raise RuntimeError(f"HTTP {e.code}")
    except Exception as e:
        raise RuntimeError(str(e))
    if not res.get("ok"):
        err = RuntimeError(res.get("description", "unknown error"))
        err.retry = (res.get("parameters") or {}).get("retry_after")
        raise err
    return res["result"]


def tg_send_file(cfg, path):
    """Send one saved JPEG as a document (full quality, not re-compressed by Telegram)."""
    if os.path.getsize(path) > TG_MAX:
        raise RuntimeError("file is over Telegram's 50 MB limit")
    caption = os.path.basename(os.path.dirname(path))          # e.g. 5x7
    for attempt in (1, 2):
        try:
            return _tg_call(cfg["token"], "sendDocument",
                            {"chat_id": str(cfg["chat"]).strip(), "caption": caption}, "document", path)
        except RuntimeError as e:
            wait = getattr(e, "retry", None)
            if attempt == 1 and wait:                           # flood control: wait and retry once
                time.sleep(min(int(wait), 60))
                continue
            raise


def tg_test(cfg):
    _tg_call(cfg["token"], "getMe", timeout=30)
    _tg_call(cfg["token"], "sendMessage", {"chat_id": str(cfg["chat"]).strip(), "text": "Aperture Studio ✓"}, timeout=30)
    return True


def tg_find_chat(token):
    """Chat ID of the newest chat that messaged the bot ('' if none yet)."""
    res = _tg_call(token, "getUpdates", {"limit": 100, "timeout": 0}, timeout=30)
    for u in reversed(res):
        for k in ("message", "channel_post", "edited_message", "edited_channel_post", "my_chat_member"):
            chat = (u.get(k) or {}).get("chat")
            if chat and "id" in chat:
                return str(chat["id"])
    return ""


# -------------------------------------------------------------- license
LIC_MSG = {"none": "lic_none", "bad": "lic_bad", "machine": "lic_machine",
           "expired": "lic_expired", "clock": "lic_clock"}


class ContactDialog(ctk.CTkToplevel):
    """Small window: pick Facebook or Telegram to contact the seller."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.parent = parent
        self.title(app.t("lic_contact"))
        self.resizable(False, False)
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.close)
        w, h = 400, 190
        try:
            x = parent.winfo_x() + max(0, (parent.winfo_width() - w) // 2)
            y = parent.winfo_y() + max(0, (parent.winfo_height() - h) // 3)
        except Exception:
            x, y = 220, 160
        self.geometry(f"{w}x{h}+{x}+{y}")

        ctk.CTkLabel(self, text=app.t("contact_pick"),
                     font=ctk.CTkFont(size=16, weight="bold")).pack(pady=(24, 14))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack()
        fb, tg = make_fb_icon(112), make_tg_icon(112)
        self.fb_img = ctk.CTkImage(light_image=fb, dark_image=fb, size=(28, 28))
        self.tg_img = ctk.CTkImage(light_image=tg, dark_image=tg, size=(28, 28))
        for name, img, url in (("Facebook", self.fb_img, CONTACT_URL), ("Telegram", self.tg_img, TG_CONTACT_URL)):
            ctk.CTkButton(r, text=name, image=img, compound="left", width=160, height=48, corner_radius=24,
                          fg_color=GREY, hover_color=GREY_H, font=ctk.CTkFont(size=14, weight="bold"),
                          command=lambda u=url: self.go(u)).pack(side="left", padx=6)
        app.btn(self, app.t("lic_close"), self.close, 90, 32).pack(pady=(16, 0))
        self.after(150, self._modal)

    def _modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except Exception:
            pass

    def go(self, url):
        webbrowser.open(url)
        self.close()

    def close(self):
        self.destroy()


class LicenseDialog(ctk.CTkToplevel):
    """Modal window: shows the machine code and asks for the licence key."""

    def __init__(self, app, status, closes_app=True):
        super().__init__(app)
        self.app, self.ok = app, False
        self.title(app.t("lic_title"))
        self.resizable(False, False)
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        w, h = 460, 490
        try:
            x = app.winfo_x() + max(0, (app.winfo_width() - w) // 2)
            y = app.winfo_y() + max(0, (app.winfo_height() - h) // 3)
        except Exception:
            x, y = 200, 120
        self.geometry(f"{w}x{h}+{x}+{y}")

        ctk.CTkLabel(self, text=app.t("lic_title"),
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(22, 10))
        ctk.CTkLabel(self, text=app.t("lic_machine_lbl"), font=ctk.CTkFont(size=12)).pack()
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=(4, 2))
        self.code = licensing.machine_code()
        ctk.CTkLabel(r, text=self.code, fg_color=ROW, corner_radius=12, width=140, height=40,
                     font=ctk.CTkFont(family="Courier", size=20, weight="bold")).pack(side="left")
        app.btn(r, app.t("lic_copy"), self.copy_code, 90, 34).pack(side="left", padx=8)
        ctk.CTkLabel(self, text=app.t("lic_send"), font=ctk.CTkFont(size=11),
                     text_color="#888888", wraplength=400).pack(pady=(2, 14))

        ctk.CTkLabel(self, text=app.t("lic_enter"), font=ctk.CTkFont(size=12)).pack()
        er = ctk.CTkFrame(self, fg_color="transparent")
        er.pack(pady=(4, 6))
        self.entry = ctk.CTkEntry(er, width=240, height=38, corner_radius=19, justify="center",
                                  fg_color=ROW, border_width=0, placeholder_text="XXXX-XXXX-XXXX-XXXX",
                                  font=ctk.CTkFont(family="Courier", size=15, weight="bold"))
        self.entry.pack(side="left")
        app.btn(er, app.t("lic_paste"), self.paste_key, 90, 38).pack(side="left", padx=(8, 0))
        self.entry.bind("<Return>", lambda e: self.on_activate())
        if status == "ok":      # opened from the License button: show the current licence
            text, color = app.license_text(), "#888888"
        else:
            text, color = app.t(LIC_MSG.get(status, "lic_none")), "#e0a030"
        self.msg = ctk.CTkLabel(self, text=text, wraplength=400,
                                font=ctk.CTkFont(size=12), text_color=color)
        self.msg.pack(pady=(0, 8))
        ctk.CTkButton(self, text=app.t("lic_activate"), width=300, height=42, corner_radius=21,
                      fg_color=app.accent, hover_color=app.accent_h, text_color=app.on_txt,
                      font=ctk.CTkFont(size=14, weight="bold"), command=self.on_activate).pack(pady=4)
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=(8, 0))
        app.btn(r, app.t("lic_contact"), self.open_contact_choice, 190, 34).pack(side="left", padx=4)
        app.btn(r, app.t("lic_quit" if closes_app else "lic_close"), self.destroy, 90, 34).pack(side="left", padx=4)
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=(8, 0))
        app.btn(r, app.t("lic_remove"), self.on_remove, 190, 34).pack()

        self.after(150, self._modal)

    def _modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
            self.entry.focus_set()
        except Exception:
            pass

    def copy_code(self):
        self.clipboard_clear()
        self.clipboard_append(self.code)

    def open_contact_choice(self):
        """Contact button: choose Facebook or Telegram."""
        try:
            self.grab_release()
        except Exception:
            pass
        dlg = ContactDialog(self, self.app)
        self.wait_window(dlg)
        self._modal()

    def paste_key(self):
        """Fill the key box from the clipboard."""
        try:
            text = self.clipboard_get().strip()
        except Exception:
            return
        if text:
            self.entry.delete(0, "end")
            self.entry.insert(0, text)
            self.entry.focus_set()

    def on_remove(self):
        """Forget the stored key on this computer (the clock-guard date is kept)."""
        d = licensing._load()
        if not d.get("key"):
            self.msg.configure(text=self.app.t("lic_no_key"), text_color="#e0a030")
            return
        if not messagebox.askyesno(APP_NAME, self.app.t("lic_remove_ask"), parent=self):
            return
        d.pop("key", None)
        licensing._save(d)
        self.app.apply_license(*licensing.check())
        self.msg.configure(text=self.app.t("lic_removed"), text_color="#e0a030")

    def on_activate(self):
        st, exp, left = licensing.activate(self.entry.get())
        if st == "ok":
            self.ok = True
            msg = self.app.t("lic_ok", date=exp.isoformat()) if exp else self.app.t("lic_ok_life")
            messagebox.showinfo(APP_NAME, msg, parent=self)
            self.destroy()
        else:
            self.msg.configure(text=self.app.t(LIC_MSG.get(st, "lic_bad")), text_color="#e05050")


class FontPicker(ctk.CTkToplevel):
    """Every font installed on this computer, with search + live preview.
    Clicking a font applies it straight away to the text watermark."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.names = []
        self._img = None
        self.title(app.t("font_pick"))
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        w, h = 460, 640
        try:
            x = app.winfo_x() + max(0, (app.winfo_width() - w) // 2)
            y = app.winfo_y() + max(0, (app.winfo_height() - h) // 3)
        except Exception:
            x, y = 200, 80
        self.geometry(f"{w}x{h}+{x}+{y}")
        self.minsize(380, 460)

        ctk.CTkLabel(self, text=app.t("font_pick"),
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(18, 8))
        self.q = tk.StringVar()
        self.q.trace_add("write", lambda *a: self.fill())
        self.search = ctk.CTkEntry(self, textvariable=self.q, placeholder_text=app.t("font_search"),
                                   height=34, corner_radius=17, fg_color=ROW, border_width=0)
        self.search.pack(fill="x", padx=20, pady=(0, 8))

        # bottom widgets are packed first so the list can use all the space left
        bottom = ctk.CTkFrame(self, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", padx=20, pady=(6, 16))
        app.btn(bottom, app.t("font_file"), self.add_file, 150, 34).pack(side="left")
        app.btn(bottom, app.t("lic_close"), self.destroy, 90, 34).pack(side="right")
        self.count = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=11), text_color="#888888")
        self.count.pack(side="bottom", pady=(0, 2))
        self.prev = ctk.CTkLabel(self, text="", height=96, corner_radius=14, fg_color=ROW)
        self.prev.pack(side="bottom", fill="x", padx=20, pady=(8, 4))

        box = ctk.CTkFrame(self, fg_color=ROW, corner_radius=14)
        box.pack(fill="both", expand=True, padx=20)
        sb = ctk.CTkScrollbar(box, fg_color="transparent")
        sb.pack(side="right", fill="y", padx=(0, 4), pady=6)
        self.lb = tk.Listbox(box, bg=ROW, fg=TEXT, selectbackground=app.accent, selectforeground=app.on_txt,
                             highlightthickness=0, bd=0, relief="flat", activestyle="none",
                             exportselection=False, font=("Helvetica", 14), yscrollcommand=sb.set)
        self.lb.pack(side="left", fill="both", expand=True, padx=(10, 0), pady=8)
        sb.configure(command=self.lb.yview)
        self.lb.bind("<<ListboxSelect>>", self.on_select)

        self.fill()
        self.poll()
        self.after(150, lambda: (self.lift(), self.search.focus_set()))

    def poll(self):
        """The scan runs in the background - refresh the list once it has finished."""
        if not self.winfo_exists():
            return
        if FONT_SCAN_DONE.is_set():
            self.fill()
        else:
            self.count.configure(text=self.app.t("font_loading"))
            self.after(400, self.poll)

    def fill(self):
        cur = self.app.s["font"]
        q = self.q.get().strip().lower()
        self.names = [n for n in all_font_names() if q in n.lower()]
        self.lb.delete(0, "end")
        for n in self.names:
            self.lb.insert("end", n)
        if cur in self.names:
            i = self.names.index(cur)
            self.lb.selection_set(i)
            self.lb.see(i)
        if FONT_SCAN_DONE.is_set():
            self.count.configure(text=self.app.t("font_count", n=len(self.names)))
        self.preview(cur)

    def on_select(self, _e=None):
        sel = self.lb.curselection()
        if sel:
            name = self.names[sel[0]]
            self.app.set_font(name)
            self.preview(name)

    def add_file(self):
        p = filedialog.askopenfilename(parent=self, filetypes=[("Font", "*.ttf *.otf *.ttc *.otc")])
        if not p:
            return
        try:
            ImageFont.truetype(p, 20)
        except Exception:
            messagebox.showerror(APP_NAME, "Cannot open this font file.", parent=self)
            return
        self.app.set_font("file:" + p)
        self.lb.selection_clear(0, "end")
        self.preview("file:" + p)

    def preview(self, name):
        color = self.app.s["text_color"]
        text = self.app.s["text_value"].strip() or "Aperture Studio  Abc 123"
        bg = "#2b2b2b" if is_light(color) else "#e6e6e6"
        try:
            layer = text_layer(text, name, color, 44)
            maxw = 400
            if layer.width > maxw:
                layer = layer.resize((maxw, max(1, int(layer.height * maxw / layer.width))), Image.LANCZOS)
            if layer.height > 80:
                layer = layer.resize((max(1, int(layer.width * 80 / layer.height)), 80), Image.LANCZOS)
            canvas = Image.new("RGBA", (420, 96), bg)
            canvas.alpha_composite(layer, ((420 - layer.width) // 2, (96 - layer.height) // 2))
            self._img = ctk.CTkImage(light_image=canvas.convert("RGB"), dark_image=canvas.convert("RGB"),
                                     size=(420, 96))
            self.prev.configure(image=self._img, text="")
        except Exception:
            self.prev.configure(text=font_display(name))


class TelegramDialog(ctk.CTkToplevel):
    """Modal window: bot token + chat ID used to send saved photos to Telegram."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.title(app.t("tg_title"))
        self.resizable(False, False)
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.destroy)
        w, h = 480, 560
        try:
            x = app.winfo_x() + max(0, (app.winfo_width() - w) // 2)
            y = app.winfo_y() + max(0, (app.winfo_height() - h) // 3)
        except Exception:
            x, y = 200, 120
        self.geometry(f"{w}x{h}+{x}+{y}")
        tg = app.s["telegram"]

        ctk.CTkLabel(self, text=app.t("tg_title"),
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(20, 8))
        ctk.CTkLabel(self, text=app.t("tg_help"), font=ctk.CTkFont(size=11), text_color="#888888",
                     wraplength=420, justify="left").pack(padx=24, pady=(0, 12))

        ctk.CTkLabel(self, text="Bot token", font=ctk.CTkFont(size=12)).pack()
        self.token = ctk.CTkEntry(self, width=400, height=36, corner_radius=18, justify="center",
                                  fg_color=ROW, border_width=0, placeholder_text="123456789:AAxxxxxxxxxxxx",
                                  font=ctk.CTkFont(family="Courier", size=12))
        self.token.pack(pady=(4, 10))
        if tg.get("token"):
            self.token.insert(0, tg["token"])

        ctk.CTkLabel(self, text="Chat ID", font=ctk.CTkFont(size=12)).pack()
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=(4, 8))
        self.chat = ctk.CTkEntry(r, width=270, height=36, corner_radius=18, justify="center",
                                 fg_color=ROW, border_width=0, placeholder_text="-1001234567890",
                                 font=ctk.CTkFont(family="Courier", size=13))
        self.chat.pack(side="left")
        if tg.get("chat"):
            self.chat.insert(0, str(tg["chat"]))
        app.btn(r, app.t("tg_find"), self.find_chat, 110, 36).pack(side="left", padx=(8, 0))

        self.msg = ctk.CTkLabel(self, text="", wraplength=420, justify="center", font=ctk.CTkFont(size=12))
        self.msg.pack(pady=(4, 10))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=4)
        app.btn(r, app.t("tg_test"), self.test, 110, 38).pack(side="left", padx=4)
        ctk.CTkButton(r, text=app.t("save"), width=150, height=38, corner_radius=19,
                      fg_color=app.accent, hover_color=app.accent_h, text_color=app.on_txt,
                      font=ctk.CTkFont(size=13, weight="bold"), command=self.on_save).pack(side="left", padx=4)
        app.btn(r, app.t("lic_close"), self.destroy, 90, 38).pack(side="left", padx=4)
        self.after(150, self._modal)

    def _modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
            self.token.focus_set()
        except Exception:
            pass

    def cfg(self):
        return {"token": self.token.get().strip(), "chat": self.chat.get().strip()}

    def say(self, text, color="#888888"):
        try:
            self.msg.configure(text=text, text_color=color)
        except Exception:                      # window already closed
            pass

    def run(self, fn, done):
        """Run a network call in a thread so the window never freezes."""
        def work():
            try:
                res, err = fn(), None
            except Exception as ex:
                res, err = None, str(ex)
            try:
                self.after(0, done, res, err)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def find_chat(self):
        tok = self.token.get().strip()
        if not tok:
            self.say(self.app.t("tg_missing"), "#e0a030")
            return
        self.say("...")

        def done(res, err):
            if err:
                self.say(self.app.t("tg_fail", err=err), "#e05050")
            elif not res:
                self.say(self.app.t("tg_nochat"), "#e0a030")
            else:
                try:
                    self.chat.delete(0, "end")
                    self.chat.insert(0, res)
                except Exception:
                    return
                self.say(self.app.t("tg_found"), "#5fae3a")
        self.run(lambda: tg_find_chat(tok), done)

    def test(self):
        c = self.cfg()
        if not tg_ready(c):
            self.say(self.app.t("tg_missing"), "#e0a030")
            return
        self.say("...")

        def done(res, err):
            if err:
                self.say(self.app.t("tg_fail", err=err), "#e05050")
            else:
                self.say(self.app.t("tg_ok"), "#5fae3a")
        self.run(lambda: tg_test(c), done)

    def on_save(self):
        c = self.cfg()
        self.app.s["telegram"]["token"], self.app.s["telegram"]["chat"] = c["token"], c["chat"]
        self.app.save_settings()
        self.destroy()


class SendDialog(ctk.CTkToplevel):
    """Shown when processing starts: choose Messenger and/or Telegram for the saved photos."""

    def __init__(self, app):
        super().__init__(app)
        self.app = app
        self.result = False
        self.title(app.t("send_title"))
        self.resizable(False, False)
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.cancel)
        w, h = 440, 300
        try:
            x = app.winfo_x() + max(0, (app.winfo_width() - w) // 2)
            y = app.winfo_y() + max(0, (app.winfo_height() - h) // 3)
        except Exception:
            x, y = 200, 160
        self.geometry(f"{w}x{h}+{x}+{y}")

        ctk.CTkLabel(self, text=app.t("send_title"),
                     font=ctk.CTkFont(size=18, weight="bold")).pack(pady=(20, 6))
        ctk.CTkLabel(self, text=app.t("send_hint"), font=ctk.CTkFont(size=12), text_color="#888888",
                     wraplength=380, justify="center").pack(pady=(0, 12))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=4)
        self.b_msgr = app.btn(r, "Messenger", self.toggle_msgr, 160, 44)
        self.b_msgr.pack(side="left", padx=6)
        self.b_tg = app.btn(r, "Telegram", self.toggle_tg, 160, 44)
        self.b_tg.pack(side="left", padx=6)
        ctk.CTkLabel(self, text=app.t("msgr_note"), font=ctk.CTkFont(size=11), text_color="#888888",
                     wraplength=380, justify="center").pack(pady=(12, 10))
        r = ctk.CTkFrame(self, fg_color="transparent")
        r.pack(pady=4)
        app.btn(r, app.t("send_cancel"), self.cancel, 110, 38).pack(side="left", padx=4)
        ctk.CTkButton(r, text=app.t("send_continue"), width=150, height=38, corner_radius=19,
                      fg_color=app.accent, hover_color=app.accent_h, text_color=app.on_txt,
                      font=ctk.CTkFont(size=13, weight="bold"), command=self.go).pack(side="left", padx=4)
        self.refresh()
        self.after(150, self._modal)

    def _modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except Exception:
            pass

    def refresh(self):
        for b, name, on in ((self.b_msgr, "Messenger", self.app.s["messenger"]["on"]),
                            (self.b_tg, "Telegram", self.app.s["telegram"]["on"])):
            b.configure(text=("✓ " if on else "") + name)
            self.app.set_on(b, on)

    def toggle_msgr(self):
        m = self.app.s["messenger"]
        m["on"] = not m["on"]
        self.refresh()

    def toggle_tg(self):
        tg = self.app.s["telegram"]
        if not tg["on"] and not tg_ready(tg):            # first time: ask for token / chat ID
            try:
                self.grab_release()
            except Exception:
                pass
            self.app.open_telegram()
            self._modal()
            if not tg_ready(tg):
                return
        tg["on"] = not tg["on"]
        self.refresh()

    def go(self):
        self.result = True
        self.app.refresh_on()
        self.app.save_settings()
        self.destroy()

    def cancel(self):
        self.destroy()


# ------------------------------------------------------------------ app
# --------------------------------------------------------------- update
def _ver_tuple(v):
    parts = re.findall(r"\d+", str(v))
    return tuple(int(x) for x in parts) or (0,)


def fetch_update_info():
    """Download the small JSON file at UPDATE_URL -> dict(version, url, notes)."""
    req = urllib.request.Request(UPDATE_URL, headers={"User-Agent": "ApertureStudio/" + APP_VERSION,
                                                       "Cache-Control": "no-cache"})
    with urllib.request.urlopen(req, timeout=15, context=_tg_ctx()) as r:
        d = json.loads(r.read().decode("utf-8"))
    if not isinstance(d, dict) or not d.get("version"):
        raise RuntimeError("bad update file")
    return d


class UpdateDialog(ctk.CTkToplevel):
    """Checks for a newer version and offers the download link."""

    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.info = None
        self.title(app.t("upd_title"))
        self.resizable(False, False)
        self.configure(fg_color=PANEL)
        self.protocol("WM_DELETE_WINDOW", self.close)
        w, h = 460, 300
        try:
            x = parent.winfo_x() + max(0, (parent.winfo_width() - w) // 2)
            y = parent.winfo_y() + max(0, (parent.winfo_height() - h) // 3)
        except Exception:
            x, y = 220, 160
        self.geometry(f"{w}x{h}+{x}+{y}")

        ctk.CTkLabel(self, text=app.t("upd_title"), font=ctk.CTkFont(size=17, weight="bold")).pack(pady=(22, 4))
        ctk.CTkLabel(self, text=app.t("upd_current", v=APP_VERSION), font=ctk.CTkFont(size=12),
                     text_color="#888888").pack()
        self.msg = ctk.CTkLabel(self, text=app.t("upd_checking"), font=ctk.CTkFont(size=14, weight="bold"),
                                wraplength=400, justify="center")
        self.msg.pack(pady=(16, 6))
        self.notes = ctk.CTkLabel(self, text="", font=ctk.CTkFont(size=12), text_color="#aaaaaa",
                                  wraplength=400, justify="left")
        self.notes.pack(padx=24)
        self.btns = ctk.CTkFrame(self, fg_color="transparent")
        self.btns.pack(side="bottom", pady=(0, 20))
        self.dl = ctk.CTkButton(self.btns, text=app.t("upd_download"), width=190, height=34, corner_radius=17,
                                fg_color=app.accent, hover_color=app.accent_h, text_color=app.on_txt,
                                font=ctk.CTkFont(size=12, weight="bold"), command=self.download)
        app.btn(self.btns, app.t("lic_close"), self.close, 90, 34).pack(side="right", padx=4)
        self.after(150, self._modal)
        self.after(300, self.start)

    def _modal(self):
        try:
            self.lift()
            self.focus_force()
            self.grab_set()
        except Exception:
            pass

    def say(self, text, color=TEXT):
        try:
            self.msg.configure(text=text, text_color=color)
        except Exception:                      # window already closed
            pass

    def start(self):
        if not UPDATE_URL.strip():
            self.say(self.app.t("upd_nourl"), "#e0a030")
            return

        def work():
            try:
                res, err = fetch_update_info(), None
            except Exception as ex:
                res, err = None, str(ex)
            try:
                self.after(0, self.done, res, err)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def done(self, info, err):
        if err or not info:
            self.say(self.app.t("upd_fail"), "#d05050")
            return
        new = str(info["version"]).strip()
        if _ver_tuple(new) > _ver_tuple(APP_VERSION):
            self.info = info
            self.say(self.app.t("upd_new", v=new), "#5fae3a")
            notes = str(info.get("notes", "")).strip()
            text = (notes + "\n\n" if notes else "") + self.app.t("upd_install_hint")
            self.notes.configure(text=text)
            self.dl.pack(side="left", padx=4)
        else:
            self.say(self.app.t("upd_latest"), "#5fae3a")

    def download(self):
        url = (self.info or {}).get("url", "")
        if url:
            webbrowser.open(url)
        self.close()

    def close(self):
        self.destroy()


class App(ctk.CTk):
    def __init__(self):
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(APP_NAME)
        self.after(400, self.center_title)
        self.geometry("1280x820")
        self.minsize(1020, 700)
        self.configure(fg_color=BG)

        self.s = load_settings()
        self.set_accent_vars(self.s["accent"])
        self.tr_widgets = []
        self.status_state = ("ready", {})
        self.folder_state = ("path", self.s["folder"]) if self.s["folder"] else ("none",)
        self.count_state = ("folder", 0)
        self.files, self.idx = [], 0
        self.prev_img = None
        self.sample = None
        self.logo_full = self.logo_prev = None
        self.photo = None
        self._job = None
        self.sliders = {}
        self.stepping = False
        self.busy = False
        self.pending = self.saved = 0
        self.lic = None          # (expiry date or None=lifetime, days left or None) once verified
        self.lic_bad = None      # licence status when not ok (expired, clock, ...)

        self.build_ui()
        self.bind("<KeyPress>", self.on_key)
        self.bind_all("<Button-1>", self.on_click, add="+")
        self.protocol("WM_DELETE_WINDOW", self.on_close)

        if self.s["logo_path"] and os.path.exists(self.s["logo_path"]):
            self.load_logo(self.s["logo_path"])
        if self.s["folder"] and os.path.isdir(self.s["folder"]):
            self.load_folder(self.s["folder"])
        self.refresh_all()
        self.schedule()
        self.after(250, self.startup_license)
        self.after(60000, self.tick_license)

    # ---------------------------------------------------------- license
    def startup_license(self):
        if not self.ensure_license(closes_app=True):
            self.save_settings()
            self.destroy()

    def ensure_license(self, closes_app=False):
        """True when a valid key is present; otherwise asks for one."""
        st, exp, left = licensing.check()
        if st != "ok":
            self.lic = None
            self.lic_bad = st
            self.refresh_license_label()
            dlg = LicenseDialog(self, st, closes_app)
            self.wait_window(dlg)
            st, exp, left = licensing.check()
        self.apply_license(st, exp, left)
        return st == "ok"

    def apply_license(self, st, exp, left):
        if st == "ok":
            self.lic, self.lic_bad = (exp, left), None
        else:
            self.lic, self.lic_bad = None, st
        self.refresh_license_label()

    def open_license(self):
        """License button: view remaining time and enter / renew a key at any time."""
        st, exp, left = licensing.check()
        dlg = LicenseDialog(self, st, closes_app=False)
        self.wait_window(dlg)
        self.apply_license(*licensing.check())

    def open_update(self):
        """Update button: check for a newer version and offer the download."""
        UpdateDialog(self, self)

    def tick_license(self):
        """Re-check every minute so the remaining days stay correct while the app stays open."""
        try:
            self.apply_license(*licensing.check())
        finally:
            self.after(60000, self.tick_license)

    def license_text(self):
        if not self.lic:
            return ""
        exp, left = self.lic
        if exp is None:
            return self.t("lic_life")
        return self.t("lic_status", date=exp.isoformat(), n=left)

    def refresh_license_label(self):
        if self.lic:
            exp, left = self.lic
            if exp is None:
                color = "#5fae3a"
            else:
                color = "#e0a030" if left <= 5 else "#888888"
            self.lic_lbl.configure(text=self.license_text(), text_color=color)
        elif self.lic_bad:
            self.lic_lbl.configure(text=self.t(LIC_MSG.get(self.lic_bad, "lic_none")),
                                   text_color="#e05050")
        else:
            self.lic_lbl.configure(text="")

    # ---------------------------------------------------------- helpers
    # ---- language / colour helpers
    def t(self, key, **kw):
        txt = TR[key][LANG_IDX[self.s["lang"]]]
        return txt.format(**kw) if kw else txt

    def reg(self, widget, key, attr="text"):
        """Register a widget so its text is re-translated when the language changes."""
        self.tr_widgets.append((widget, key, attr))
        return widget

    def set_accent_vars(self, c):
        self.accent = c
        self.accent_h = lighten(c)
        self.on_txt = "#101010" if is_light(c) else TEXT

    def btn(self, parent, text, cmd, width=80, height=32, key=None):
        if key:
            text = self.t(key)
        b = ctk.CTkButton(parent, text=text, command=cmd, width=width, height=height,
                          corner_radius=height // 2, fg_color=GREY, hover_color=GREY_H,
                          font=ctk.CTkFont(size=12, weight="bold"))
        if key:
            self.reg(b, key)
        return b

    def set_on(self, b, on):
        b.configure(fg_color=self.accent if on else GREY,
                    hover_color=self.accent_h if on else GREY_H,
                    text_color=self.on_txt if on else TEXT)

    def heading(self, parent, key):
        ctk.CTkFrame(parent, height=1, fg_color="#2a2a2a").pack(fill="x", pady=(12, 8))
        lbl = ctk.CTkLabel(parent, text=self.t(key), font=ctk.CTkFont(size=12, weight="bold"))
        lbl.pack(pady=(0, 6))
        self.reg(lbl, key)

    def row(self, parent, pady=3):
        r = ctk.CTkFrame(parent, fg_color="transparent")
        r.pack(fill="x", pady=pady)
        return r

    def get(self, path):
        d = self.s
        for k in path:
            d = d[k]
        return d

    def put(self, path, v):
        d = self.s
        for k in path[:-1]:
            d = d[k]
        d[path[-1]] = v

    def add_slider(self, parent, label_key, lo, hi, path, fmt="{:.0f}%"):
        r = ctk.CTkFrame(parent, fg_color=ROW, corner_radius=16)
        r.pack(fill="x", pady=3)
        lbl = ctk.CTkLabel(r, text=self.t(label_key), width=92, anchor="w", font=ctk.CTkFont(size=12))
        lbl.pack(side="left", padx=(12, 0))
        self.reg(lbl, label_key)
        val = ctk.CTkEntry(r, width=58, height=26, justify="right", corner_radius=13,
                           fg_color=GREY, border_width=0, font=ctk.CTkFont(size=12))
        val.pack(side="right", padx=(0, 10))
        # type a number + Enter (or click elsewhere) to set the value without the mouse
        val.bind("<Return>", lambda e, p=path: self.commit_value(p))
        val.bind("<KP_Enter>", lambda e, p=path: self.commit_value(p))
        val.bind("<FocusOut>", lambda e, p=path: self.commit_value(p))
        val.bind("<FocusIn>", lambda e, v=val: v.after(10, lambda: v.select_range(0, "end")))
        sl = ctk.CTkSlider(r, from_=lo, to=hi, number_of_steps=int(hi - lo),
                           progress_color=self.accent, button_color="#eeeeee", button_hover_color="#ffffff",
                           command=lambda v, p=path: self.on_slider(p, v))
        sl.pack(side="left", fill="x", expand=True, padx=6, pady=8)
        self.sliders[path] = (sl, val, fmt, lo, hi)

    def set_val_text(self, val, text):
        val.delete(0, "end")
        val.insert(0, text)

    def commit_value(self, path):
        """Apply the number typed into a value box (clamped to the slider range)."""
        sl, val, fmt, lo, hi = self.sliders[path]
        m = re.search(r"[-+]?\d+(?:\.\d+)?", val.get().replace(",", "."))
        if m:
            if path[0] == "adj":
                self.s["active_set"] = ""
                self.refresh_sets()
            self.set_value(path, float(m.group()))
        else:
            self.set_val_text(val, fmt.format(self.get(path)))
        self.focus_set()

    def set_value(self, path, v, redraw=True):
        sl, val, fmt, lo, hi = self.sliders[path]
        v = max(lo, min(hi, round(v)))
        self.put(path, v)
        sl.set(v)
        self.set_val_text(val, fmt.format(v))
        if path in (("logo", "x"), ("logo", "y")):
            self.sync_logo_pos()
        elif path in (("text", "x"), ("text", "y")):
            self.sync_text_pos()
        if redraw:
            self.schedule()

    def on_logo_pos(self, name):
        """Move the logo to one of the preset positions."""
        x, y = LOGO_POS[name]
        self.set_value(("logo", "x"), x, redraw=False)
        self.set_value(("logo", "y"), y)

    def sync_logo_pos(self):
        """Show the matching preset name, or 'Custom' if the sliders were moved by hand."""
        cur = (self.s["logo"]["x"], self.s["logo"]["y"])
        name = next((n for n, xy in LOGO_POS.items() if xy == cur), None)
        self.logo_pos_menu.set(name or self.t("custom"))

    def on_text_pos(self, name):
        """Move the text watermark to one of the preset positions."""
        x, y = LOGO_POS[name]
        self.set_value(("text", "x"), x, redraw=False)
        self.set_value(("text", "y"), y)

    def sync_text_pos(self):
        cur = (self.s["text"]["x"], self.s["text"]["y"])
        name = next((n for n, xy in LOGO_POS.items() if xy == cur), None)
        self.text_pos_menu.set(name or self.t("custom"))

    def on_slider(self, path, v):
        v = round(float(v))
        self.put(path, v)
        sl, val, fmt, lo, hi = self.sliders[path]
        self.set_val_text(val, fmt.format(v))
        if path in (("logo", "x"), ("logo", "y")):
            self.sync_logo_pos()
        elif path in (("text", "x"), ("text", "y")):
            self.sync_text_pos()
        if path[0] == "adj":
            self.s["active_set"] = ""
            self.refresh_sets()
        self.schedule()

    # --------------------------------------------------------------- UI
    def build_ui(self):
        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        left = ctk.CTkScrollableFrame(self, width=340, fg_color=PANEL, corner_radius=18)
        left.grid(row=0, column=0, sticky="ns", padx=(12, 6), pady=12)
        right = ctk.CTkFrame(self, fg_color=PANEL, corner_radius=18)
        right.grid(row=0, column=1, sticky="nsew", padx=(6, 12), pady=12)
        right.grid_rowconfigure(0, weight=1)
        right.grid_columnconfigure(0, weight=1)

        # language + button colour
        card = ctk.CTkFrame(left, fg_color=ROW, corner_radius=16)
        card.pack(fill="x", pady=(0, 6))
        r = ctk.CTkFrame(card, fg_color="transparent")
        r.pack(fill="x", padx=10, pady=(8, 2))
        lbl = ctk.CTkLabel(r, text=self.t("language"), font=ctk.CTkFont(size=12, weight="bold"))
        lbl.pack(side="left")
        self.reg(lbl, "language")
        self.lang_menu = ctk.CTkOptionMenu(r, values=list(LANGS), width=185, height=30, fg_color=GREY,
                                           button_color=GREY_H, command=self.on_lang)
        self.lang_menu.set(CODE_NAME[self.s["lang"]])
        self.lang_menu.pack(side="right")
        lbl = ctk.CTkLabel(card, text=self.t("button_color"), font=ctk.CTkFont(size=12, weight="bold"))
        lbl.pack(pady=(6, 2))
        self.reg(lbl, "button_color")
        sw = ctk.CTkFrame(card, fg_color="transparent")
        sw.pack(pady=(0, 10))
        self.swatches = {}
        for c in ACCENTS:
            b = ctk.CTkButton(sw, text="", width=26, height=26, corner_radius=13, fg_color=c,
                              hover_color=lighten(c, 0.25), border_color="#ffffff", border_width=0,
                              command=lambda c=c: self.apply_accent(c))
            b.pack(side="left", padx=3)
            self.swatches[c] = b
        ctk.CTkButton(sw, text="+", width=26, height=26, corner_radius=13, fg_color=GREY,
                      hover_color=GREY_H, font=ctk.CTkFont(size=14, weight="bold"),
                      command=self.pick_accent).pack(side="left", padx=3)

        # header
        r = self.row(left)
        self.studio_var = tk.StringVar(value=self.s["studio"])
        ctk.CTkEntry(r, textvariable=self.studio_var, height=34, corner_radius=17,
                     fg_color=ROW, border_width=0).pack(side="left", fill="x", expand=True)
        self.btn(r, "", self.save_click, 72, key="save").pack(side="left", padx=(6, 0))
        fb = make_fb_icon(112)
        self.fb_img = ctk.CTkImage(light_image=fb, dark_image=fb, size=(30, 30))
        ctk.CTkButton(r, text="", image=self.fb_img, width=42, height=36, corner_radius=18,
                      fg_color="transparent", hover_color=GREY_H,
                      command=self.open_contact).pack(side="left", padx=(6, 0))
        self.btn(left, "", self.open_license, 200, 30, key="lic_btn").pack(pady=(6, 0))
        self.lic_lbl = ctk.CTkLabel(left, text="", font=ctk.CTkFont(size=11), text_color="#888888",
                                    wraplength=300)
        self.lic_lbl.pack(pady=(4, 0))
        self.btn(left, "", self.open_update, 200, 30, key="upd_btn").pack(pady=(6, 0))
        ctk.CTkLabel(left, text="v" + APP_VERSION, font=ctk.CTkFont(size=11),
                     text_color="#666666").pack(pady=(2, 0))

        # folder
        self.heading(left, "photo_folder")
        r = self.row(left)
        self.folder_lbl = ctk.CTkLabel(r, text="", anchor="w",
                                       wraplength=150, justify="left", font=ctk.CTkFont(size=11))
        self.folder_lbl.pack(side="left", fill="x", expand=True)
        self.btn(r, "", self.choose_folder, 78, key="choose").pack(side="right")
        self.btn(r, "", self.choose_files, 78, key="photos").pack(side="right", padx=(0, 6))
        self.count_lbl = ctk.CTkLabel(left, text="", font=ctk.CTkFont(size=11))
        self.count_lbl.pack(pady=(2, 0))

        # border mode
        r = self.row(left, pady=(10, 3))
        r.grid_columnconfigure((0, 1), weight=1)
        self.b_border = self.btn(r, "", lambda: self.set_mode("border"), 100, 38, key="border")
        self.b_border.grid(row=0, column=0, sticky="ew", padx=3)
        self.b_bless = self.btn(r, "", lambda: self.set_mode("borderless"), 100, 38, key="borderless")
        self.b_bless.grid(row=0, column=1, sticky="ew", padx=3)
        self.add_slider(left, "border_width", 0, 15, ("border_pct",))

        # logo
        self.heading(left, "logo")
        r = self.row(left)
        self.logo_lbl = ctk.CTkLabel(r, text="", anchor="w",
                                     font=ctk.CTkFont(size=12))
        self.logo_lbl.pack(side="left", fill="x", expand=True, padx=(8, 0))
        self.b_logo_on = self.btn(r, "ON", lambda: self.toggle_on("logo"), 58)
        self.b_logo_on.pack(side="right")
        self.btn(r, "", self.choose_logo, 78, key="choose").pack(side="right", padx=6)
        # logo position dropdown (Lower Middle / Upper Middle / Upper Right / ...)
        self.logo_pos_menu = ctk.CTkOptionMenu(left, values=list(LOGO_POS), height=34, corner_radius=12,
                                               fg_color=self.accent, button_color=self.accent_h,
                                               button_hover_color=self.accent_h, text_color=self.on_txt,
                                               font=ctk.CTkFont(size=13),
                                               dropdown_font=ctk.CTkFont(size=13),
                                               command=self.on_logo_pos)
        self.logo_pos_menu.pack(fill="x", pady=3)
        self.add_slider(left, "size", 1, 60, ("logo", "size"))
        self.add_slider(left, "left_right", 0, 100, ("logo", "x"))
        self.add_slider(left, "top_bottom", 0, 100, ("logo", "y"))

        # text
        self.heading(left, "text_wm")
        r = self.row(left)
        self.text_var = tk.StringVar(value=self.s["text_value"])
        self.text_var.trace_add("write", self.on_text)
        self.text_entry = ctk.CTkEntry(r, textvariable=self.text_var, placeholder_text=self.t("enter_text"),
                                       height=34, corner_radius=17, fg_color=ROW, border_width=0)
        self.text_entry.pack(fill="x")
        r = self.row(left)
        self.font_menu = ctk.CTkOptionMenu(r, values=list(FONTS), width=116, height=30, fg_color=GREY,
                                           button_color=GREY_H, command=self.on_font)
        self.font_menu.set(font_display(self.s["font"]))
        self.font_menu.pack(side="left")
        # "Aa" button -> window with every font installed on this computer
        self.b_fontpick = ctk.CTkButton(r, text="Aa", width=40, height=30, corner_radius=15, fg_color=GREY,
                                        hover_color=GREY_H, font=ctk.CTkFont(size=13, weight="bold"),
                                        command=self.open_font_picker)
        self.b_fontpick.pack(side="left", padx=(6, 0))
        self.font_win = None
        self.after(300, self._font_poll)
        self.b_color = ctk.CTkButton(r, text="", width=30, height=30, corner_radius=15, border_width=2,
                                     border_color="#555555", fg_color=self.s["text_color"],
                                     hover_color=self.s["text_color"], command=self.pick_color)
        self.b_color.pack(side="left", padx=8)
        self.b_text_on = self.btn(r, "ON", lambda: self.toggle_on("text"), 58)
        self.b_text_on.pack(side="right")
        # text position dropdown (same presets as the logo)
        self.text_pos_menu = ctk.CTkOptionMenu(left, values=list(LOGO_POS), height=34, corner_radius=12,
                                               fg_color=self.accent, button_color=self.accent_h,
                                               button_hover_color=self.accent_h, text_color=self.on_txt,
                                               font=ctk.CTkFont(size=13),
                                               dropdown_font=ctk.CTkFont(size=13),
                                               command=self.on_text_pos)
        self.text_pos_menu.pack(fill="x", pady=3)
        self.add_slider(left, "size", 1, 40, ("text", "size"))
        self.add_slider(left, "left_right", 0, 100, ("text", "x"))
        self.add_slider(left, "top_bottom", 0, 100, ("text", "y"))

        # sizes
        self.heading(left, "choose_size")
        r = self.row(left)
        r.grid_columnconfigure((0, 1, 2, 3), weight=1)
        self.size_btns = {}
        for i, key in enumerate(PRESET_SIZES):
            b = self.btn(r, key, lambda k=key: self.toggle_size(k), 60)
            b.grid(row=0, column=i, sticky="ew", padx=2)
            self.size_btns[key] = b
        r = self.row(left)
        ctk.CTkLabel(r, text="DPI", font=ctk.CTkFont(size=12, weight="bold")).pack(side="left", padx=(8, 8))
        self.dpi_btns = {}
        for d in DPIS:
            b = self.btn(r, str(d), lambda v=d: self.set_dpi(v), 64)
            b.pack(side="left", padx=3)
            self.dpi_btns[d] = b
        r = self.row(left)
        lbl = ctk.CTkLabel(r, text=self.t("custom"), font=ctk.CTkFont(size=12))
        lbl.pack(side="left", padx=(8, 4))
        self.reg(lbl, "custom")
        self.cw = ctk.CTkEntry(r, width=44, height=30, placeholder_text="W", fg_color=ROW, border_width=0)
        self.cw.pack(side="left")
        ctk.CTkLabel(r, text="x").pack(side="left", padx=3)
        self.ch = ctk.CTkEntry(r, width=44, height=30, placeholder_text="H", fg_color=ROW, border_width=0)
        self.ch.pack(side="left")
        self.btn(r, "", self.add_custom, 56, key="add").pack(side="left", padx=(6, 2))
        self.btn(r, "", self.clear_custom, 58, key="clear").pack(side="left", padx=2)
        self.sel_lbl = ctk.CTkLabel(left, text="", font=ctk.CTkFont(size=11), wraplength=300)
        self.sel_lbl.pack(pady=(2, 0))

        # adjust
        self.heading(left, "adjust")
        self.add_slider(left, "horizontal", -50, 50, ("adj", "h"), "{:+.0f}%")
        self.add_slider(left, "vertical", -50, 50, ("adj", "v"), "{:+.0f}%")
        self.add_slider(left, "scale", -30, 100, ("adj", "scale"), "{:+.0f}%")
        r = self.row(left)
        r.grid_columnconfigure((0, 1, 2, 3), weight=1)
        self.set_btns = {}
        for i, name in enumerate(("Default", "Set-1", "Set-2", "Edit")):
            b = self.btn(r, name, lambda n=name: self.preset_click(n), 60,
                         key={"Default": "default", "Edit": "edit"}.get(name))
            b.grid(row=0, column=i, sticky="ew", padx=2)
            self.set_btns[name] = b

        # credit stamp (@creation_by_DNNH) on / off
        ctk.CTkFrame(left, height=1, fg_color="#2a2a2a").pack(fill="x", pady=(12, 8))
        r = self.row(left)
        self.credit_var = tk.StringVar(value=self.s["credit"].get("text", CREDIT_TEXT))
        self.credit_var.trace_add("write", lambda *a: self.s["credit"].__setitem__("text", self.credit_var.get()))
        ctk.CTkEntry(r, textvariable=self.credit_var, placeholder_text=CREDIT_TEXT, height=30,
                     fg_color=ROW, border_width=0, font=ctk.CTkFont(size=12, weight="bold")
                     ).pack(side="left", fill="x", expand=True, padx=(8, 8))
        self.b_credit_on = self.btn(r, "ON", lambda: self.toggle_on("credit"), 58)
        self.b_credit_on.pack(side="right")

        # telegram: send every saved photo to a Telegram chat
        r = self.row(left)
        lbl = ctk.CTkLabel(r, text=self.t("tg_send"), anchor="w", justify="left", wraplength=150,
                           font=ctk.CTkFont(size=12, weight="bold"))
        lbl.pack(side="left", padx=(8, 0))
        self.reg(lbl, "tg_send")
        self.b_tg_on = self.btn(r, "ON", self.toggle_telegram, 58)
        self.b_tg_on.pack(side="right")
        self.btn(r, "", self.open_telegram, 76, key="tg_setup").pack(side="right", padx=(0, 6))

        # processing
        self.heading(left, "proc_option")
        r = self.row(left)
        r.grid_columnconfigure((0, 1), weight=1)
        self.b_batch = self.btn(r, "", lambda: self.set_proc("batch"), 100, 38, key="batch")
        self.b_batch.grid(row=0, column=0, sticky="ew", padx=3)
        self.b_step = self.btn(r, "", lambda: self.set_proc("step"), 100, 38, key="step")
        self.b_step.grid(row=0, column=1, sticky="ew", padx=3)
        self.b_start = ctk.CTkButton(left, text=self.t("start"), height=46, corner_radius=23,
                                     fg_color=self.accent, hover_color=self.accent_h,
                                     text_color=self.on_txt, command=self.start,
                                     font=ctk.CTkFont(size=14, weight="bold"))
        self.b_start.pack(fill="x", pady=(10, 6), padx=3)
        self.reg(self.b_start, "start")
        self.bar = ctk.CTkProgressBar(left, progress_color=self.accent)
        self.bar.set(0)
        self.bar.pack(fill="x", padx=6, pady=4)
        self.status = ctk.CTkLabel(left, text=self.t("ready"), font=ctk.CTkFont(size=11), wraplength=300)
        self.status.pack()
        lbl = ctk.CTkLabel(left, text=self.t("shortcuts"), font=ctk.CTkFont(size=10),
                           text_color="#888888", wraplength=300, justify="center")
        lbl.pack(pady=(12, 6))
        self.reg(lbl, "shortcuts")
        ctk.CTkLabel(left, text="DNNH - APERTURE STUDIO", text_color="#888888",
                     font=ctk.CTkFont(size=11, weight="bold")).pack(pady=(0, 4))
        tg = make_tg_icon(112)
        self.tg_img = ctk.CTkImage(light_image=tg, dark_image=tg, size=(26, 26))
        ctk.CTkButton(left, text="@dwenyinyihtet", image=self.tg_img, compound="left", width=190, height=36,
                      corner_radius=18, fg_color="transparent", hover_color=GREY_H, text_color="#888888",
                      font=ctk.CTkFont(size=12, weight="bold"),
                      command=self.open_tg_contact).pack(pady=(0, 14))

        # preview
        self.holder = tk.Frame(right, bg=PANEL, highlightthickness=0)
        self.holder.grid(row=0, column=0, sticky="nsew", padx=10, pady=(10, 0))
        self.preview_lbl = tk.Label(self.holder, bg=PANEL, fg="#777777", bd=0, font=("Helvetica", 14))
        self.preview_lbl.place(relx=0.5, rely=0.5, anchor="center")
        self.holder.bind("<Configure>", lambda e: self.schedule())
        # file name / status line (centered)
        info = ctk.CTkFrame(right, fg_color="transparent")
        info.grid(row=1, column=0, pady=(8, 2))
        self.nav_lbl = ctk.CTkLabel(info, text="-", width=520, wraplength=520, justify="center",
                                    font=ctk.CTkFont(size=12))
        self.nav_lbl.pack()
        # [ < ]  [ Save & Next (Enter) ]  [ > ]  -> Save & Next sits exactly in the middle
        nav = ctk.CTkFrame(right, fg_color="transparent")
        nav.grid(row=2, column=0, pady=(2, 12))
        self.btn(nav, "<", lambda: self.nav(-1), 44, 44).pack(side="left", padx=12)
        self.b_save_next = ctk.CTkButton(nav, text=self.t("save_next"), width=250, height=44,
                                         corner_radius=22, fg_color=self.accent,
                                         hover_color=self.accent_h, text_color=self.on_txt,
                                         command=self.step_save,
                                         font=ctk.CTkFont(size=14, weight="bold"))
        self.b_save_next.pack(side="left", padx=12)
        self.reg(self.b_save_next, "save_next")
        self.btn(nav, ">", lambda: self.nav(1), 44, 44).pack(side="left", padx=12)

    # ---------------------------------------------------------- refresh
    def refresh_all(self):
        for path, (sl, val, fmt, lo, hi) in self.sliders.items():
            v = self.get(path)
            sl.set(v)
            self.set_val_text(val, fmt.format(v))
        self.sync_logo_pos()
        self.sync_text_pos()
        self.set_on(self.b_border, self.s["mode"] == "border")
        self.set_on(self.b_bless, self.s["mode"] != "border")
        self.set_on(self.b_batch, self.s["proc"] == "batch")
        self.set_on(self.b_step, self.s["proc"] == "step")
        self.refresh_sets()
        self.refresh_texts()
        self.refresh_swatches()

    def refresh_states(self):
        """Re-colour every toggle-style button with the current accent colour."""
        self.set_on(self.b_border, self.s["mode"] == "border")
        self.set_on(self.b_bless, self.s["mode"] != "border")
        self.set_on(self.b_batch, self.s["proc"] == "batch")
        self.set_on(self.b_step, self.s["proc"] == "step")
        self.refresh_on()
        self.refresh_sizes()
        self.refresh_sets()

    def refresh_texts(self):
        """Re-apply every translated text (called on start and when the language changes)."""
        for w, key, attr in self.tr_widgets:
            w.configure(**{attr: self.t(key)})
        try:
            self.text_entry.configure(placeholder_text=self.t("enter_text"))
        except Exception:
            pass
        self.refresh_on()
        self.refresh_sizes()
        self.refresh_folder_texts()
        self.sync_logo_pos()
        self.sync_text_pos()
        self.update_nav()
        self.refresh_license_label()
        k, kw = self.status_state
        self.set_status(k, **kw)

    def refresh_folder_texts(self):
        st = self.folder_state
        if st[0] == "path":
            self.folder_lbl.configure(text=st[1])
        elif st[0] == "sel":
            self.folder_lbl.configure(text=self.t("selected_photos", n=st[1]))
        else:
            self.folder_lbl.configure(text=self.t("no_folder"))
        key = "count_folder" if self.count_state[0] == "folder" else "count_sel"
        self.count_lbl.configure(text=self.t(key, n=self.count_state[1]))
        self.logo_lbl.configure(text=os.path.basename(self.s["logo_path"]) or self.t("no_logo"))

    def refresh_swatches(self):
        for c, b in self.swatches.items():
            b.configure(border_width=2 if c.lower() == self.accent.lower() else 0)

    def refresh_on(self):
        for key, b in (("logo", self.b_logo_on), ("text", self.b_text_on),
                       ("credit", self.b_credit_on), ("telegram", self.b_tg_on)):
            on = self.s[key]["on"]
            b.configure(text=self.t("on") if on else self.t("off"))
            self.set_on(b, on)

    def refresh_sizes(self):
        for k, b in self.size_btns.items():
            self.set_on(b, k in self.s["sizes"])
        for d, b in self.dpi_btns.items():
            self.set_on(b, d == self.s["dpi"])
        self.sel_lbl.configure(text=self.t("selected_fmt", sizes=", ".join(self.s["sizes"]),
                                           dpi=self.s["dpi"]))

    def refresh_sets(self):
        for n in ("Set-1", "Set-2"):
            self.set_on(self.set_btns[n], self.s["active_set"] == n)

    # ---------------------------------------------------------- actions
    def on_lang(self, name):
        self.s["lang"] = LANGS.get(name, "en")
        self.refresh_texts()
        self.save_settings()

    def apply_accent(self, c):
        self.s["accent"] = c
        self.set_accent_vars(c)
        for sl, *_ in self.sliders.values():
            sl.configure(progress_color=c)
        for m in (self.logo_pos_menu, self.text_pos_menu):
            m.configure(fg_color=c, button_color=self.accent_h,
                        button_hover_color=self.accent_h, text_color=self.on_txt)
        self.bar.configure(progress_color=c)
        for b in (self.b_start, self.b_save_next):
            b.configure(fg_color=c, hover_color=self.accent_h, text_color=self.on_txt)
        self.refresh_states()
        self.refresh_swatches()
        self.save_settings()

    def pick_accent(self):
        c = colorchooser.askcolor(color=self.accent)[1]
        if c:
            self.apply_accent(c)

    def set_mode(self, m):
        self.s["mode"] = m
        self.set_on(self.b_border, m == "border")
        self.set_on(self.b_bless, m != "border")
        self.schedule()

    def set_proc(self, p):
        self.s["proc"] = p
        self.set_on(self.b_batch, p == "batch")
        self.set_on(self.b_step, p == "step")

    def toggle_on(self, key):
        self.s[key]["on"] = not self.s[key]["on"]
        self.refresh_on()
        self.schedule()

    def center_title(self):
        """macOS: draw the window title in the middle of the title bar (needs pyobjc; silently skipped if missing)."""
        if sys.platform != "darwin":
            return
        try:
            from AppKit import (NSApp, NSTextField, NSFont, NSColor, NSWindowCloseButton, NSWindowTitleHidden,
                                NSViewMinXMargin, NSViewMaxXMargin, NSViewMinYMargin, NSViewMaxYMargin)
            win = None
            for w in NSApp().windows():
                if str(w.title()) == APP_NAME:
                    win = w
                    break
            if win is None:
                return
            bar = win.standardWindowButton_(NSWindowCloseButton).superview()
            win.setTitleVisibility_(NSWindowTitleHidden)          # hide the left-aligned native title text
            field = NSTextField.labelWithString_(APP_NAME)
            field.setFont_(NSFont.boldSystemFontOfSize_(13))
            field.setTextColor_(NSColor.secondaryLabelColor())
            field.sizeToFit()
            bw, bh = bar.frame().size.width, bar.frame().size.height
            fw, fh = field.frame().size.width, field.frame().size.height
            field.setFrameOrigin_(((bw - fw) / 2, (bh - fh) / 2))
            field.setAutoresizingMask_(NSViewMinXMargin | NSViewMaxXMargin | NSViewMinYMargin | NSViewMaxYMargin)
            bar.addSubview_(field)
        except Exception:
            pass

    def open_telegram(self):
        dlg = TelegramDialog(self)
        self.wait_window(dlg)

    def ask_send(self):
        """Pop up the Messenger / Telegram choice. Returns False if the user cancels."""
        dlg = SendDialog(self)
        self.wait_window(dlg)
        return dlg.result

    def open_messenger(self, root):
        """Messenger has no simple upload API: open the output folder + Messenger so the photos can be dragged in."""
        try:
            if sys.platform == "darwin":
                subprocess.Popen(["open", root])
            webbrowser.open(MESSENGER_URL)
        except Exception:
            pass

    def toggle_telegram(self):
        tg = self.s["telegram"]
        if not tg["on"] and not tg_ready(tg):          # first time: ask for token / chat ID
            self.open_telegram()
            if not tg_ready(tg):
                self.flash(self.t("tg_missing"))
                return
        tg["on"] = not tg["on"]
        self.refresh_on()
        self.save_settings()

    def toggle_size(self, key):
        sizes = self.s["sizes"]
        if key in sizes:
            if len(sizes) > 1:
                sizes.remove(key)
                if self.s["active"] == key:
                    self.s["active"] = sizes[0]
        else:
            sizes.append(key)
            self.s["active"] = key
        self.refresh_sizes()
        self.schedule()

    def set_dpi(self, d):
        self.s["dpi"] = d
        self.refresh_sizes()

    def add_custom(self):
        try:
            w, h = float(self.cw.get()), float(self.ch.get())
            if w <= 0 or h <= 0:
                raise ValueError
        except ValueError:
            self.set_status("custom_err")
            return
        key = f"{w:g}x{h:g}"
        if key not in self.s["sizes"]:
            self.s["sizes"].append(key)
        self.s["active"] = key
        self.refresh_sizes()
        self.schedule()

    def clear_custom(self):
        keep = [k for k in self.s["sizes"] if k in PRESET_SIZES] or ["5x7"]
        self.s["sizes"] = keep
        if self.s["active"] not in keep:
            self.s["active"] = keep[0]
        self.refresh_sizes()
        self.schedule()

    def preset_click(self, name):
        if name == "Edit":
            n = self.s["active_set"] or "Set-1"
            self.s["sets"][n] = dict(self.s["adj"])
            self.s["active_set"] = n
            self.save_settings()
            self.refresh_sets()
            self.set_status("set_saved", n=n)
            return
        vals = {"h": 0, "v": 0, "scale": 0} if name == "Default" else self.s["sets"][name]
        for k, v in vals.items():
            self.set_value(("adj", k), v, redraw=False)
        self.s["active_set"] = "" if name == "Default" else name
        self.refresh_sets()
        self.schedule()

    def on_text(self, *a):
        self.s["text_value"] = self.text_var.get()
        self.schedule()

    def on_font(self, v):
        self.set_font(v)

    def set_font(self, name):
        self.s["font"] = name
        try:
            self.font_menu.set(font_display(name))
        except Exception:
            pass
        self.schedule()

    def _font_poll(self):
        """When the background font scan finishes, redraw so a saved system font shows up."""
        if FONT_SCAN_DONE.is_set():
            self.schedule()
        else:
            self.after(400, self._font_poll)

    def open_font_picker(self):
        if self.font_win is not None:
            try:
                if self.font_win.winfo_exists():
                    self.font_win.lift()
                    self.font_win.focus_force()
                    return
            except Exception:
                pass
        self.font_win = FontPicker(self)

    def pick_color(self):
        c = colorchooser.askcolor(color=self.s["text_color"])[1]
        if c:
            self.s["text_color"] = c
            self.b_color.configure(fg_color=c, hover_color=c)
            self.schedule()

    def choose_logo(self):
        p = filedialog.askopenfilename(filetypes=[("Image", "*.png *.jpg *.jpeg *.webp *.tif *.tiff")])
        if p:
            self.load_logo(p)
            self.schedule()

    def load_logo(self, p):
        try:
            im = Image.open(p).convert("RGBA")
        except Exception:
            messagebox.showerror(APP_NAME, self.t("logo_err"))
            return
        self.logo_full = im
        prev = im.copy()
        prev.thumbnail((1200, 1200))
        self.logo_prev = prev
        self.s["logo_path"] = p
        self.logo_lbl.configure(text=os.path.basename(p))

    def choose_folder(self):
        d = filedialog.askdirectory(initialdir=self.s["folder"] or None)
        if d:
            self.load_folder(d)
            self.schedule()

    def choose_files(self):
        ps = filedialog.askopenfilenames(filetypes=[("Image", "*.jpg *.jpeg *.png *.tif *.tiff *.webp")])
        if ps:
            self.files = list(ps)
            self.idx = 0
            self.s["folder"] = os.path.dirname(ps[0])
            self.folder_state = ("sel", len(ps))
            self.count_state = ("sel", len(ps))
            self.refresh_folder_texts()
            self.load_current()
            self.schedule()

    def load_folder(self, d):
        try:
            names = sorted(n for n in os.listdir(d) if n.lower().endswith(EXTS) and not n.startswith("."))
        except OSError:
            names = []
        self.s["folder"] = d
        self.files = [os.path.join(d, n) for n in names]
        self.idx = 0
        self.folder_state = ("path", d)
        self.count_state = ("folder", len(self.files))
        self.refresh_folder_texts()
        self.load_current()

    def load_current(self):
        if not self.files:
            self.prev_img = None
            self.update_nav()
            return
        p = self.files[self.idx]
        try:
            im = Image.open(p)
            try:
                im.draft("RGB", (1800, 1800))
            except Exception:
                pass
            im = ImageOps.exif_transpose(im).convert("RGB")
            im.thumbnail((1800, 1800), Image.LANCZOS)
            self.prev_img = im
        except Exception:
            self.prev_img = None
            self.set_status("cant_open", name=os.path.basename(p))
        self.update_nav()

    def update_nav(self):
        if not self.files:
            self.nav_lbl.configure(text=self.t("sample"))
            return
        t = f"{self.idx + 1} / {len(self.files)}   -   {os.path.basename(self.files[self.idx])}"
        if self.stepping:
            t += "\n" + self.t("step_hint")
        self.nav_lbl.configure(text=t)

    def flash(self, msg):
        self.nav_lbl.configure(text=msg)
        self.after(3500, self.update_nav)

    def nav(self, d):
        if self.files:
            self.idx = (self.idx + d) % len(self.files)
            self.load_current()
            self.schedule()

    # ---------------------------------------------------------- preview
    def schedule(self):
        if self._job:
            self.after_cancel(self._job)
        self._job = self.after(40, self.draw_preview)

    def draw_preview(self):
        self._job = None
        try:
            if self.prev_img is not None:
                src = self.prev_img
            else:
                if self.sample is None:
                    grad = Image.linear_gradient("L").resize((1200, 1800))
                    self.sample = ImageOps.colorize(grad, "#3a3a3a", "#9a9a9a")
                src = self.sample
            aw = max(200, self.holder.winfo_width() - 20)
            ah = max(200, self.holder.winfo_height() - 20)
            iw, ih = src.size
            a, b = sorted(parse_size(self.s["active"]))
            ratio = (a / b) if ih >= iw else (b / a)
            if aw / ah > ratio:
                H, W = ah, round(ah * ratio)
            else:
                W, H = aw, round(aw / ratio)
            out = render(src, W, H, self.s, self.logo_prev)
            self.photo = ImageTk.PhotoImage(out)
            self.preview_lbl.configure(image=self.photo, text="")
        except Exception as ex:
            self.photo = None
            self.preview_lbl.configure(image="", text=f"Preview error: {ex}")

    # ------------------------------------------------------------- keys
    def on_click(self, e):
        try:
            if e.widget.winfo_toplevel() is not self:   # clicks inside the license window
                return
        except Exception:
            return
        if not isinstance(e.widget, tk.Entry):
            self.focus_set()

    def typing(self):
        try:
            return isinstance(self.focus_get(), tk.Entry)
        except Exception:
            return False

    def on_key(self, e):
        if self.typing():
            if e.keysym in ("Return", "KP_Enter", "Escape"):
                self.focus_set()
            return
        k, step = e.keysym, (5 if (e.state & 0x1) else 1)
        if k == "Left":
            self.set_value(("adj", "h"), self.s["adj"]["h"] - step)
        elif k == "Right":
            self.set_value(("adj", "h"), self.s["adj"]["h"] + step)
        elif k == "Up":
            self.set_value(("adj", "v"), self.s["adj"]["v"] - step)
        elif k == "Down":
            self.set_value(("adj", "v"), self.s["adj"]["v"] + step)
        elif k in ("plus", "equal", "KP_Add"):
            self.set_value(("adj", "scale"), self.s["adj"]["scale"] + step)
        elif k in ("minus", "KP_Subtract"):
            self.set_value(("adj", "scale"), self.s["adj"]["scale"] - step)
        elif k in ("Return", "KP_Enter"):
            self.step_save()
        elif k == "Escape" and self.stepping:
            self.stepping = False
            self.update_nav()
            self.set_status("step_stopped")

    # ------------------------------------------------------- processing
    def out_root(self):
        name = (self.studio_var.get().strip() or APP_NAME).replace("/", "-").replace(":", "-")
        return os.path.join(self.s["folder"], name)

    def start(self):
        if self.busy:
            return
        if not self.files:
            messagebox.showwarning(APP_NAME, self.t("choose_first"))
            return
        if not self.ensure_license():
            return
        if not self.ask_send():
            return
        self.s["studio"] = self.studio_var.get()
        self.save_settings()
        self.pending = self.saved = 0
        self.bar.set(0)
        if self.s["proc"] == "batch":
            self.busy = True
            self.b_start.configure(state="disabled")
            snap, logo, root = copy.deepcopy(self.s), self.logo_full, self.out_root()
            threading.Thread(target=self.run_batch, args=(list(self.files), snap, logo, root),
                             daemon=True).start()
        else:
            self.stepping = True
            self.idx = 0
            self.focus_set()
            self.load_current()
            self.schedule()
            self.set_status("step_started")

    def run_batch(self, files, snap, logo, root):
        errors, sent = [], 0
        tg = snap.get("telegram", {})
        send = bool(tg.get("on") and tg_ready(tg))
        for i, p in enumerate(files, 1):
            paths = []
            try:
                paths = save_image(p, snap, logo, root)
            except Exception as ex:
                errors.append(f"{os.path.basename(p)}: {ex}")
            if send and paths:
                self.after(0, lambda i=i, n=len(files): self.set_status("tg_sending", a=i, b=n))
                for q in paths:
                    try:
                        tg_send_file(tg, q)
                        sent += 1
                    except Exception as ex:
                        errors.append(f"Telegram {os.path.basename(q)}: {ex}")
                        if "Unauthorized" in str(ex) or "chat not found" in str(ex):
                            send = False                # wrong token / chat: stop trying
                            break
            self.after(0, self.progress, i, len(files))
        self.after(0, self.batch_done, errors, root, sent)

    def progress(self, i, n):
        self.bar.set(i / n)
        self.set_status("processing", i=i, n=n)

    def batch_done(self, errors, root, sent=0):
        self.busy = False
        self.b_start.configure(state="normal")
        if errors:
            self.set_status("done_err", n=len(errors))
        else:
            self.set_status("done")
        msg = self.t("saved_to", root=root)
        if sent:
            msg += "\n" + self.t("tg_sent", n=sent)
        if self.s["messenger"]["on"]:
            self.open_messenger(root)
            msg += "\n" + self.t("msgr_opened")
        if errors:
            msg += "\n\n" + self.t("errors") + "\n" + "\n".join(errors[:5])
        messagebox.showinfo(APP_NAME, msg)

    def step_save(self):
        if not self.files:
            return
        if not self.stepping:
            self.flash(self.t("step_not_running"))
            return
        if not self.ensure_license():
            return
        p, snap, logo, root = self.files[self.idx], copy.deepcopy(self.s), self.logo_full, self.out_root()
        self.pending += 1

        tg = snap.get("telegram", {})
        send = bool(tg.get("on") and tg_ready(tg))

        def work():
            paths, err = [], None
            try:
                paths = save_image(p, snap, logo, root)
            except Exception:
                pass
            if send:
                for q in paths:
                    try:
                        tg_send_file(tg, q)
                    except Exception as ex:
                        err = str(ex)
            self.after(0, self.step_saved, root, err)

        threading.Thread(target=work, daemon=True).start()
        if self.idx < len(self.files) - 1:
            self.idx += 1
            self.load_current()
            self.schedule()
        else:
            self.stepping = False
            self.update_nav()
            self.set_status("last_sent")

    def step_saved(self, root, err=None):
        self.pending -= 1
        self.saved += 1
        self.bar.set(self.saved / max(1, len(self.files)))
        if not self.stepping and self.pending == 0:
            self.set_status("done")
            msg = self.t("saved_to", root=root)
            if self.s["messenger"]["on"]:
                self.open_messenger(root)
                msg += "\n" + self.t("msgr_opened")
            if err:
                msg += "\n\n" + self.t("tg_fail", err=err)
            messagebox.showinfo(APP_NAME, msg)
        elif err:
            self.set_status("tg_fail", err=err)
        else:
            self.set_status("saved_progress", a=self.saved, b=len(self.files))

    # --------------------------------------------------------- settings
    def set_status(self, key, **kw):
        self.status_state = (key, kw)
        self.status.configure(text=self.t(key, **kw))

    def save_settings(self):
        self.s["studio"] = self.studio_var.get()
        try:
            with open(CONFIG, "w", encoding="utf-8") as f:
                json.dump(self.s, f, indent=2)
        except Exception:
            pass

    def open_contact(self):
        webbrowser.open(CONTACT_URL)

    def open_tg_contact(self):
        webbrowser.open(TG_CONTACT_URL)

    def save_click(self):
        self.save_settings()
        self.set_status("settings_saved")

    def on_close(self):
        self.save_settings()
        self.destroy()


if __name__ == "__main__":
    App().mainloop()
