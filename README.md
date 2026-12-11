# Telegram NFT & Star Gift Alert Bot (24/7 Render Cloud)

২৪ ঘণ্টা নিরবচ্ছিন্নভাবে Telegram App Star-Only NFT স্ক্যান এবং অ্যালার্ট পাওয়ার জন্য সম্পূর্ণ Render-ready প্রোজেক্ট।

## ১. GitHub ও Render-এ ২৪ ঘণ্টা চালানোর ধাপসমূহ

1. `nft_alert_bot` ফোল্ডারটি একটি নতুন GitHub রেপোজিটরিতে পুশ করুন।
2. **Render Dashboard → New → Web Service** (অথবা Blueprint `render.yaml`) সিলেক্ট করে GitHub রেপো কানেক্ট করুন:
   - **Build Command:** `pip install -r requirements.txt`
   - **Start Command:** `python main.py`
   - **Health Check Path:** `/health`
3. **Environment Variables** সেট করুন (সবগুলো না দিলেও পোর্টাল থেকে পরে সেট করা যাবে, তবে `TG_STRING_SESSION` + `DATABASE_URL` দিলে রিস্টার্টেও কিছু হারাবে না):
   - `TG_API_ID` — `my.telegram.org` থেকে প্রাপ্ত App ID
   - `TG_API_HASH` — `my.telegram.org` থেকে প্রাপ্ত 32-অক্ষরের API Hash
   - `TG_STRING_SESSION` — (ঐচ্ছিক; পোর্টালে লগইন করলেই পাওয়া যাবে এবং তারপর এখানে পেস্ট করতে পারবেন)
   - `TG_BOT_TOKEN` — `@BotFather` থেকে নেওয়া Bot Token
   - `TG_CHAT_ID` — `@userinfobot` থেকে নেওয়া আপনার Chat ID
   - `DATABASE_URL` — ফ্রি PostgreSQL URL (Neon/Supabase/Render Postgres — দিলে রুলস ও সেশন স্থায়ীভাবে সেভ থাকবে)
   - *(ঐচ্ছিক Bridge Mode)* যদি আগের Cloudflare Worker (`gift_sniper_worker.js`) এর সাথে যুক্ত করতে চান, তবে `PORTAL_ORIGIN` এবং `INGEST_KEY` সেট করুন।

## ২. Render Free Plan-এ ২৪ ঘণ্টা সজাগ রাখার উপায় (Sleep Prevention)

Render Free Web Service ১৫ মিনিট ইনকামিং ট্রাফিক না পেলে স্লিপ করে। এটি ২৪ ঘণ্টা চালু রাখতে:
1. [UptimeRobot](https://uptimerobot.com) অথবা [cron-job.org](https://cron-job.org)-এ ফ্রি অ্যাকাউন্ট খুলুন।
2. আপনার Render অ্যাপের `/health` লিংক (যেমন: `https://your-app.onrender.com/health`) দিয়ে **প্রতি ৫ মিনিটে** একটি HTTP `GET` মনিটর চালু করে দিন।

এতে আপনার স্ক্যানার এবং টেলিগ্রাম বট ২৪ ঘণ্টাই সজাগ ও অ্যাক্টিভ থাকবে!
