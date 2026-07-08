"""
Helper script to securely authorize the Gmail API and generate token.json.
Run this script once before starting the main automation if you haven't authorized Gmail yet.
"""

import sys
from pathlib import Path
from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]
BASE_DIR = Path(__file__).resolve().parent
CREDENTIALS_PATH = BASE_DIR / "credentials.json"
TOKEN_PATH = BASE_DIR / "token.json"


def main():
    print("=== Gmail API Setup ===")
    
    if not CREDENTIALS_PATH.exists():
        print(f"\n[FAIL] {CREDENTIALS_PATH.name} not found!")
        print(f"Expected path: {CREDENTIALS_PATH}")
        print("\nPlease follow the instructions in README.md to download your credentials.json from the Google Cloud Console.")
        sys.exit(1)

    print(f"\n[OK] Found {CREDENTIALS_PATH.name}.")
    
    if TOKEN_PATH.exists():
        print(f"[INFO] {TOKEN_PATH.name} already exists.")
        print("You are already authorized. To re-authorize, delete token.json and run this script again.")
        sys.exit(0)
        
    print("Starting OAuth authorization flow...")
    print("A browser window will open. Please log in to your Google Account and grant permission.\n")
    
    try:
        flow = InstalledAppFlow.from_client_secrets_file(str(CREDENTIALS_PATH), SCOPES)
        creds = flow.run_local_server(port=0)
        
        with open(TOKEN_PATH, "w") as token_file:
            token_file.write(creds.to_json())
            
        print("\n[SUCCESS] Authorization complete!")
        print(f"Saved token to: {TOKEN_PATH}")
        print("You can now run main.py to use the Gmail API.")
    except Exception as e:
        print(f"\n[FAIL] OAuth authorization failed: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
