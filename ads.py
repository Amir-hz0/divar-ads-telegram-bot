import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ApplicationBuilder, CommandHandler, ContextTypes, CallbackQueryHandler
from playwright.async_api import async_playwright

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)

user_pages = {}

CITIES = ["tehran", "tabriz", "mashhad"]
CITY_NAMES = {
    "tehran": "تهران",
    "tabriz": "تبریز",
    "mashhad": "مشهد"
}

CATEGORIES = ["استخدام", "خودرو", "املاک", "موبایل"]

async def scrape_divar_jobs(category, city="tehran", limit=50):
    category_map = {
        "استخدام": "jobs",
        "خودرو": "auto",
        "املاک": "real-estate",
        "موبایل": "mobile-phones"
    }
    divar_category = category_map.get(category, "jobs")
    url = f"https://divar.ir/s/{city}/{divar_category}"
    ads = []

    async with async_playwright() as p:
        browser = await p.chromium.launch(headless=True)
        page = await browser.new_page()
        await page.goto(url, timeout=60000)
        await page.wait_for_selector("article")

        articles = await page.query_selector_all("article")
        for article in articles[:limit]:
            title_el = await article.query_selector("h2") or await article.query_selector("h3")
            title = await title_el.inner_text() if title_el else "بدون عنوان"

            link_el = await article.query_selector("a")
            href = await link_el.get_attribute("href") if link_el else None
            link = "https://divar.ir" + href if href else "لینک ندارد"

            ads.append({"title": title, "link": link})

        await browser.close()
    return ads

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    chat_id = update.effective_chat.id
    user_pages.pop(chat_id, None)

    keyboard = [[InlineKeyboardButton(CITY_NAMES[city], callback_data=f"city|{city}")] for city in CITIES]
    reply_markup = InlineKeyboardMarkup(keyboard)
    name = update.effective_user.first_name
    await update.message.reply_text(
        f"سلام {name} 👋\nلطفا شهر مورد نظر خود را انتخاب کنید:",
        reply_markup=reply_markup
    )

# هندلر CallbackQuery
async def button(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    chat_id = query.message.chat.id
    data = query.data

    if data.startswith("city|"):
        city = data.split("|")[1]
        user_pages[chat_id] = {"city": city, "ads": [], "page": 0, "category": None}

        keyboard = [[InlineKeyboardButton(cat, callback_data=f"category|{cat}")] for cat in CATEGORIES]
        keyboard.append([InlineKeyboardButton("🌆 تغییر شهر", callback_data="change_city")])
        reply_markup = InlineKeyboardMarkup(keyboard)

        await query.message.edit_text(
            f"شهر انتخابی: {CITY_NAMES[city]}\nحالا دسته‌بندی رو انتخاب کن:",
            reply_markup=reply_markup
        )

    elif data.startswith("category|"):
        category = data.split("|")[1]
        city = user_pages[chat_id]["city"]
        await query.message.edit_text(f"در حال دریافت آگهی‌های {category} در {CITY_NAMES[city]} ⏳")
        ads = await scrape_divar_jobs(category=category, city=city, limit=50)
        if not ads:
            await query.message.edit_text("متاسفانه آگهی‌ای پیدا نشد!")
            return

        user_pages[chat_id].update({"ads": ads, "page": 0, "category": category})
        await send_ads_inline(query, chat_id)

    elif data.startswith("page|"):
        _, page_str = data.split("|")
        page = int(page_str)
        user_pages[chat_id]["page"] = page
        await send_ads_inline(query, chat_id)

    elif data == "back_to_menu":
        keyboard = [[InlineKeyboardButton(cat, callback_data=f"category|{cat}")] for cat in CATEGORIES]
        keyboard.append([InlineKeyboardButton("🌆 تغییر شهر", callback_data="change_city")])
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.message.edit_text("منو اصلی:", reply_markup=reply_markup)

    elif data == "change_city":
        keyboard = [[InlineKeyboardButton(CITY_NAMES[city], callback_data=f"city|{city}")] for city in CITIES]
        reply_markup = InlineKeyboardMarkup(keyboard)
        await query.message.edit_text("لطفا شهر جدید خود را انتخاب کنید:", reply_markup=reply_markup)

async def send_ads_inline(query, chat_id):
    data = user_pages.get(chat_id)
    if not data:
        await query.message.edit_text("هیچ آگهی برای نمایش موجود نیست.")
        return

    ads = data["ads"]
    page = data["page"]
    per_page = 10

    start_idx = page * per_page
    end_idx = start_idx + per_page
    current_ads = ads[start_idx:end_idx]

    text = ""
    for idx, ad in enumerate(current_ads, start=start_idx + 1):
        text += f"{idx}. [{ad['title']}]({ad['link']})\n"

    keyboard = []
    buttons = []
    if end_idx < len(ads):
        buttons.append(InlineKeyboardButton("بعدی ➡️", callback_data=f"page|{page + 1}"))
    if page > 0:
        buttons.append(InlineKeyboardButton("⬅️ قبلی", callback_data=f"page|{page - 1}"))
    if buttons:
        keyboard.append(buttons)

    keyboard.append([InlineKeyboardButton("بازگشت به منو", callback_data="back_to_menu")])
    reply_markup = InlineKeyboardMarkup(keyboard)

    await query.message.edit_text(text, reply_markup=reply_markup, parse_mode="Markdown")

def main():
    TOKEN = "Your-BotToken" # توکن ربات خودتونو اینجا بزارین
    app = ApplicationBuilder().token(TOKEN).build()

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CallbackQueryHandler(button))

    app.run_polling()

if __name__ == "__main__":
    main()
