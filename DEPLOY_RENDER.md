# Deploying AI Voice Studio Online for $0 (Render Free Tier + Gmail Sign-In)

This guide puts your **AI Voice Studio** online using **Render's Free Web Service ($0/month, no credit card required)** and **Sign in with Google**. All AI speech generation runs on Render's cloud server—your laptop stays completely cool and silent.

---

## Step 1: Push Your Project to GitHub (Free)

1. Go to https://github.com/new and create a new repository named **`ai-voice-studio`** (Private or Public — both work with Render!).
   - Leave **"Add a README file"**, **".gitignore"**, and **"License"** unchecked (your project already has them!).
2. Run these commands in Windows PowerShell to push your project:

```powershell
cd C:\Users\jonar\.gemini\antigravity\scratch\ai-voice-studio

& "C:\Program Files\Git\cmd\git.exe" remote add origin https://github.com/<your-github-username>/ai-voice-studio.git
& "C:\Program Files\Git\cmd\git.exe" push -u origin main
```

---

## Step 2: Deploy for $0 on Render (No Credit Card Required)

1. Go to **https://render.com** and click **Get Started for Free** (you can sign in with your GitHub account!).
2. Click **New + → Web Service**.
3. Connect your GitHub account and select your **`ai-voice-studio`** repository.
4. Configure the service:
   - **Name:** `ai-voice-studio` *(or any name you like)*
   - **Language / Runtime:** **Docker** *(Render auto-detects your `Dockerfile`!)*
   - **Instance Type:** **Free ($0/month, 512 MB RAM)**
5. Under **Environment Variables**, add these 3 secrets (you'll get `GOOGLE_CLIENT_ID` in Step 3—or deploy first to get your Render URL, then add them!):
   - `GOOGLE_CLIENT_ID` = `<your-client-id>.apps.googleusercontent.com`
   - `ALLOWED_EMAILS` = `yourname@gmail.com`
   - `STUDIO_SESSION_SECRET` = any random 32+ character phrase
6. Click **Deploy Web Service**.
   - First Docker build takes ~3–5 minutes.
   - Once **Live**, note your URL: `https://<your-service-name>.onrender.com`

---

## Step 3: Set Up Free "Sign in with Google" (No Credit Card Required)

1. Open **https://console.cloud.google.com/** and sign in with your Gmail.
2. Create a new project (e.g. `AI Voice Studio`).
3. Open **Google Auth Platform → Branding / Audience** (or **APIs & Services → OAuth consent screen**):
   - User type: **External**
   - App name: `AI Voice Studio`
   - Contact email: your Gmail
4. Open **Clients / Credentials → Create OAuth client ID**:
   - **Application type:** **Web application**
   - **Authorized JavaScript origins:** add your exact Render URL:
     `https://<your-service-name>.onrender.com`
   - Leave Authorized redirect URIs blank.
5. Copy the **Client ID** (ends in `.apps.googleusercontent.com`).
6. Back in **Render → Your Web Service → Environment**, save:
   - `GOOGLE_CLIENT_ID` = `<your-client-id>.apps.googleusercontent.com`
   - `ALLOWED_EMAILS` = `yourname@gmail.com`
   - `STUDIO_SESSION_SECRET` = any random secret string
   Render will redeploy automatically (~1 minute).

---

## Step 4: Open & Enjoy Your Online Studio!

Open `https://<your-service-name>.onrender.com` from your laptop or phone, click **Sign in with Google**, and generate audio with zero fan noise!

### Good to Know on Render's Free Tier
- **Compact INT8 model:** Docker automatically uses `kokoro-v1.0.int8.onnx` (~338 MB peak RAM) so it fits safely inside Render's 512 MB free tier.
- **Auto-sleep:** After 15 minutes with no visits, Render sleeps the server; your next visit wakes it up automatically in ~50–60 seconds.
- **Downloads:** Free tier storage resets on sleep/redeploy, so click **Download WAV** on any clip you want to keep permanently.
