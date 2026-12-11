# Labelling Your Private Email Evaluation Set

To measure real-world extraction accuracy without committing personal financial data:

1. Create `data/private/` (already gitignored in `.gitignore`).
2. Save 20–30 anonymised or throwaway-account emails as `data/private/email_001.json`, etc., each with:
   ```json
   {
     "id": "priv_001",
     "sender": "...",
     "recipient": "...",
     "subject": "...",
     "date": "2026-12-01",
     "body": "..."
   }
   ```
3. Create `data/private/ground_truth.json`:
   ```json
   {
     "items": [
       {
         "item_id": "priv_001",
         "filename": "email_001.json",
         "expected": {
           "type": "invoice",
           "client": "Client Name",
           "invoice_number": "INV-101",
           "amount": "1200.00",
           "currency": "USD",
           "date": "2026-12-01",
           "due_date": "2026-12-31",
           "payment_reference": null
         }
       }
     ]
   }
   ```
4. Run `python scripts/evaluate_private.py --provider ollama` (prints counts and accuracy only, never email content).
