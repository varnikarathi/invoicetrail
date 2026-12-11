# Manual Gmail OAuth Setup (Throwaway Account Only)

InvoiceTrail never asks for send/modify/delete permissions (`gmail.readonly` only). Complete these manual steps yourself when ready to test with a throwaway Gmail account:

1. **Use a throwaway Gmail account** for testing; do not connect your primary inbox until you have verified local Ollama or paid-tier privacy settings.
2. **Create a Google Cloud Project** at <https://console.cloud.google.com/> and enable the **Gmail API**.
3. **Configure the OAuth Consent Screen**:
   - User Type: **External**
   - Publishing status: **Testing** (do not publish publicly)
   - Scopes: add **only** `https://www.googleapis.com/auth/gmail.readonly`
   - Test users: add your throwaway Gmail address
4. **Create OAuth 2.0 Client ID**:
   - Application type: **Web application**
   - Authorized redirect URI: `http://localhost:8000/api/gmail/callback`
5. **Configure `.env`** (never commit `.env` or `credentials.json`):
   - Set `GMAIL_ENABLED=true`
   - Set `GMAIL_CLIENT_ID=...` and `GMAIL_CLIENT_SECRET=...`
   - Set `GMAIL_TOKEN_PATH=~/.config/invoicetrail/gmail_token.json` (outside the repository)
   - Use `LLM_PROVIDER=ollama` locally, or if using Gemini paid tier, explicitly set `ALLOW_REAL_MAIL_TO_REMOTE_LLM=true` (**never send real financial emails to free LLM tiers**).
