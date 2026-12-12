# Deploying AI Voice Studio Online for $0 (Hugging Face Spaces + Gmail Sign-In)

This guide takes your local **AI Voice Studio** online using **Hugging Face Spaces (Free CPU Basic: 2 vCPU, 16 GB RAM)** and **Sign in with Google** — with **$0 monthly cost** and **zero laptop fan noise**.

---

## Step 1: Create Your Free Hugging Face Space

1. Sign up or log in at https://huggingface.co (free).
2. Click **Spaces → Create new Space**:
   - **Space name:** e.g. `ai-voice-studio`
   - **License:** `apache-2.0`
   - **Select the Space SDK:** **Docker** → choose **Blank**
   - **Space hardware:** **CPU basic · 2 vCPU · 16 GB · FREE**
   - **Visibility:** **Public** or **Private** (either works—your Gmail allowlist locks the app either way!)
3. Click **Create Space**.
4. Note your direct Space URL—it will look like:
   `https://<your-hf-username>-ai-voice-studio.hf.space`

---

## Step 2: Create a Free Google OAuth Client ID (for Sign in with Google)

No credit card is required.

1. Open Google Cloud Console: https://console.cloud.google.com/
2. Create a new project (e.g. `AI Voice Studio`).
3. Go to **APIs & Services → OAuth consent screen** (or **Google Auth Platform → Branding / Audience**):
   - Choose **External**
   - App name: `AI Voice Studio`
   - Add your Gmail as User support email & Developer contact email, then save.
4. Go to **Credentials → Create Credentials → OAuth client ID**:
   - **Application type:** **Web application**
   - **Name:** `AI Voice Studio HF Space`
   - **Authorized JavaScript origins** — add **both**:
     - `https://<your-hf-username>-ai-voice-studio.hf.space`
     - `http://127.0.0.1:7860` *(optional, if you ever want to test Google Sign-In locally)*
   - Leave Authorized redirect URIs empty (Google Identity Services uses ID tokens directly).
5. Click **Create** and copy your **Client ID** (ends in `.apps.googleusercontent.com`).

---

## Step 3: Add Your 3 Free Secrets in Hugging Face Spaces

In your Hugging Face Space page, click **Settings → Variables and secrets → New secret** and add:

| Secret Name | Value |
| --- | --- |
| `GOOGLE_CLIENT_ID` | `<your-client-id>.apps.googleusercontent.com` |
| `ALLOWED_EMAILS` | `yourname@gmail.com` *(comma-separated if you want to allow multiple Gmail accounts)* |
| `STUDIO_SESSION_SECRET` | Any random long secret phrase (32+ characters) |

*(Optional: if you ever want a backup passcode alongside Gmail sign-in, you can also add `STUDIO_PASSWORD`.)*

---

## Step 4: Push Your Code to Hugging Face Spaces

1. In Hugging Face, create a **Write** access token: **Profile → Settings → Access Tokens → Create new token (Write)** and copy it.
2. In Windows PowerShell, push your local Git repository straight to your Space:

```powershell
cd C:\Users\jonar\.gemini\antigravity\scratch\ai-voice-studio

& "C:\Program Files\Git\cmd\git.exe" remote add hf https://huggingface.co/spaces/<your-hf-username>/ai-voice-studio
& "C:\Program Files\Git\cmd\git.exe" push hf main
```

When prompted for credentials:
- **Username:** your Hugging Face username
- **Password:** paste your Hugging Face **Write** access token

*(Note: `models/`, `generated_audio/`, `.venv/`, `node_modules/`, and `*.db` are already excluded by `.gitignore` and `.dockerignore`—the Docker build downloads Kokoro-82M cleanly on Hugging Face's servers!)*

---

## Step 5: Verify Your Live Online Studio

1. Watch the **Logs** tab on your Hugging Face Space while Docker builds (~2–4 minutes the first time).
2. When the status turns **Running**, open your direct Space URL:
   `https://<your-hf-username>-ai-voice-studio.hf.space`
3. Click **Sign in with Google** and pick your allowed Gmail account.
4. Test **Preview Voice**, **Single Voice**, **Multi-Speaker Dialogue**, and **Download WAV** — notice your laptop stays completely silent!

### Good to Know on the Free Tier
- **Auto-sleep:** Free Spaces go to sleep after 48 hours of inactivity and take ~20–40 seconds to wake up the next time you visit.
- **Disk retention:** `MAX_HISTORY_ITEMS=100` automatically prunes older WAV files so the Space never fills up its disk. Note that on the free tier, container rebuilds reset local disk storage—always download important WAV files to your laptop/phone!
