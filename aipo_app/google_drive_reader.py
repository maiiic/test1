import os
import pickle
from google.auth.transport.requests import Request
from aipo_app.google_drive_exporter import TOKEN_FILE
from googleapiclient.discovery import build

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOKEN_PATH = os.path.join(BASE_DIR, "credentials", "token.pickle")

def get_drive_service():
    with open(TOKEN_PATH, "rb") as token:
        creds = pickle.load(token)

    if creds.expired and creds.refresh_token:
        creds.refresh(Request())
        with open(TOKEN_PATH, "wb") as f:
            pickle.dump(creds, f)

    return build("drive", "v3", credentials=creds)


def categorize_file(filename):
    name = filename.lower()

    if "attendance" in name or "dtr" in name or "time record" in name:
        return "attendance"

    if "receipt" in name or "reimbursement" in name or "liquidation" in name:
        return "reimbursement"

    return "other"


def get_drive_files(folder_id):
    service = get_drive_service()

    query = f"'{folder_id}' in parents and trashed = false"

    results = service.files().list(
        q=query,
        fields="files(id, name, mimeType, webViewLink, modifiedTime)",
    ).execute()

    return results.get("files", [])