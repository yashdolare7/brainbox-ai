# BrainBox

BrainBox is a local document-grounded AI assistant built with FastAPI, Streamlit, Sentence Transformers, ChromaDB, and Groq.

## Setup

1. Create and activate a virtual environment:

   ```powershell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```

2. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

3. Create `.env` from the example and add a valid Groq API key:

   ```powershell
   Copy-Item .env.example .env
   ```

4. Start FastAPI:

   ```powershell
   uvicorn app.main:app --reload
   ```

5. In another terminal, start Streamlit:

   ```powershell
   streamlit run frontend/streamlit_app.py
   ```

Open `http://localhost:8501` to view the BrainBox AI landing page. Create an account to open a private workspace, or choose **Try Demo** to explore the sample workspace and upload temporary documents. Existing users can log in from the landing page. FastAPI documentation is available at `http://127.0.0.1:8000/docs`.

## Accounts and demo

- Passwords are stored as Argon2id hashes. Login sessions are stored server-side and expire after `AUTH_SESSION_HOURS` (12 hours by default).
- The demo uses preloaded sample documents, has a shorter session (`DEMO_SESSION_HOURS`, 2 hours by default), and gives each visitor a separate temporary document workspace. Uploaded demo documents are removed when the visitor logs out or the demo session expires.
- Documents already in the local database remain unassigned to new accounts. To make them claimable, set `LEGACY_DOCUMENT_OWNER_EMAIL` to the owner's account email and configure the SMTP settings in `.env`. The owner must request and enter the emailed verification code. Email delivery requires a working SMTP account; use an app password where your provider requires one.
- Auth accounts and document ownership are stored in the local SQLite database. Uploaded files and vector data remain in the configured local `UPLOAD_DIR` and `CHROMA_PATH`.

The `.env.example` SMTP and legacy-owner entries are placeholders; replace them only if you intend to use legacy-document claiming. Restart FastAPI after changing `.env`.

## Supported files

- PDF files with selectable text
- UTF-8 and common Windows text encodings for TXT files

Scanned PDFs are not supported because OCR is outside the MVP scope.

## Privacy

Uploaded files are stored locally. Relevant excerpts are sent to Groq when answering a question. Never commit `.env` or API keys.

## Tests

Run the test suite from the project directory:

```powershell
python -m pytest -q
```
