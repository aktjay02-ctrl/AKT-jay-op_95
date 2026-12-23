# Telegram Hosting Bot

`.py` / `.js` files Telegram se upload, run, stop aur monitor karo.

## Features
- Run / stop / restart / delete, buttons ke sath
- Crash alert (last 15 log lines) aur auto-restart
- Redeploy ke baad running scripts wapas start (Volume zaroori)
- Logs: `bot.log`, `error.log`, `audit.log`, har script ka alag log, rotation
- Logs me bot token chhupaya jata hai
- Sirf owner aur approved users

## 1. Token aur ID
1. Telegram par @BotFather ko `/newbot` bhejo, token copy karo.
2. OWNER_ID nahi pata? Pehle sirf token ke sath deploy karo, bot ko `/start` bhejo, wo ID bata dega.

## 2. Credentials (koi ek tarika)
- **Recommended:** Railway > service > Variables me `BOT_TOKEN`, `OWNER_ID`
- **Hardcode:** `config.py` me `HARDCODED_BOT_TOKEN`, `HARDCODED_OWNER_ID`

Env variable set ho to wahi use hota hai. Token hardcode karo to repo **Private** rakho.
Token leak ho jaye to @BotFather > `/revoke`.

## 3. GitHub
Zip extract karo, folder ke andar:

    git init
    git add .
    git commit -m "hosting bot"
    git branch -M main
    git remote add origin https://github.com/USERNAME/REPO.git
    git push -u origin main

Website se upload karo to hidden files (`.gitignore`, `.dockerignore`) bhi daalo.

## 4. Railway
1. New Project > Deploy from GitHub repo > apna repo.
2. Variables: `BOT_TOKEN`, `OWNER_ID`, `DATA_DIR=/data`
3. Service par Volume add karo, mount path `/data`. Iske bina redeploy par files aur logs mit jayenge.
4. Deploy Logs me `Bot started` dikhna chahiye.

Sirf **1 replica** chalao. Same token do jagah chalega to Telegram 409 Conflict dega.

## Local run
    export BOT_TOKEN=... OWNER_ID=...
    python bot.py

(Linux / macOS / Termux. Windows par Docker use karo. `.js` ke liye Node.js chahiye.)

## Security (zaroor padho)
Upload ki hui script server par poori permission se chalti hai. Wo `config.py`, dusri files
aur secrets padh sakti hai. `/adduser` sirf un logon ke liye jin par poora bharosa ho.
Ye public hosting service ke liye nahi hai (uske liye har user ka alag sandbox chahiye).

`.js` scripts ke npm packages is bot se install nahi hote; sirf built-in Node modules chalenge.
