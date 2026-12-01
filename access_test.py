"""Read-only access check for the Drive service account.

Logs only counts and pass/fail (this repo and its Actions logs are public):
no file names, ids or content. Usage: python access_test.py "<drive name>" "<target>" ...
"""
import io
import sys

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.http import MediaIoBaseDownload

KW = dict(supportsAllDrives=True, includeItemsFromAllDrives=True)
FOLDER = "application/vnd.google-apps.folder"


def main():
    drive_name, targets = sys.argv[1], sys.argv[2:]
    creds = service_account.Credentials.from_service_account_file(
        "./credentials/service-account.json",
        scopes=["https://www.googleapis.com/auth/drive.readonly"])
    svc = build("drive", "v3", credentials=creds, cache_discovery=False)

    drives = svc.drives().list(pageSize=100).execute().get("drives", [])
    hub = [d for d in drives if d["name"].strip().lower() == drive_name.strip().lower()]
    print(f"shared drives visible: {len(drives)}; '{drive_name}' visible: {bool(hub)}")
    print("visible shared drive names:", [d["name"] for d in drives])

    def where(f):
        if f.get("driveId"):
            try:
                return "shared drive '" + svc.drives().get(driveId=f["driveId"]).execute().get("name", "?") + "'"
            except Exception as e:  # noqa: BLE001
                return f"shared drive (name hidden: {type(e).__name__})"
        doms = sorted({o.get("emailAddress", "?").split("@")[-1] for o in f.get("owners", [])})
        return "My Drive owned by @" + ",".join(doms)

    def children(fid, drive_id=None):
        out, tok = [], None
        while True:
            args = dict(q=f"'{fid}' in parents and trashed=false", pageSize=1000,
                        fields="nextPageToken, files(id,name,mimeType)", pageToken=tok, **KW)
            if drive_id:
                args.update(corpora="drive", driveId=drive_id)
            r = svc.files().list(**args).execute()
            out += r.get("files", [])
            tok = r.get("nextPageToken")
            if not tok:
                return out

    def find_target(name):
        if hub:
            top = children(hub[0]["id"], hub[0]["id"])
            m = [f for f in top if f["mimeType"] == FOLDER and name.lower() in f["name"].lower()]
            if m:
                return m[0], hub[0]["id"]
        safe = name.replace("'", "\\'")
        r = svc.files().list(q=f"name contains '{safe}' and mimeType='{FOLDER}' and trashed=false",
                             corpora="allDrives", fields="files(id,name,driveId,owners(emailAddress),parents)", **KW).execute()
        m = r.get("files", [])
        for f in m:
            print(f"[{name}]   match: {where(f)}; files directly inside: {len(children(f['id'], f.get('driveId')))}")
        shared = [f for f in m if f.get("driveId")]
        print(f"[{name}] name matches: {len(m)} ({len(shared)} in a shared drive, {len(m) - len(shared)} in My Drive)")
        m = shared or m
        if m and m[0].get("driveId"):
            try:
                dn = svc.drives().get(driveId=m[0]["driveId"]).execute().get("name")
                print(f"[{name}] using match in shared drive; drive name readable: {dn == drive_name}")
            except Exception as e:  # noqa: BLE001
                print(f"[{name}] using match in a shared drive (drive name not readable: {type(e).__name__})")
        return (m[0], m[0].get("driveId")) if m else (None, None)

    def try_open(f):
        mt = f["mimeType"]
        if mt == "application/vnd.google-apps.document":
            data = svc.files().export(fileId=f["id"], mimeType="text/plain").execute()
            return len(data)
        if mt.startswith("application/vnd.google-apps"):
            return None
        buf = io.BytesIO()
        dl = MediaIoBaseDownload(buf, svc.files().get_media(fileId=f["id"], supportsAllDrives=True))
        done = False
        while not done:
            _, done = dl.next_chunk()
        return len(buf.getvalue())

    def check(label, folder, did):
        files, queue, opened, nfold = [], [folder["id"]], None, 0
        while queue and len(files) < 3000:
            for c in children(queue.pop(0), did):
                if c["mimeType"] == FOLDER:
                    queue.append(c["id"]); nfold += 1
                else:
                    files.append(c)
        for f in sorted(files, key=lambda f: f["mimeType"] != "application/vnd.google-apps.document"):
            try:
                n = try_open(f)
            except Exception as e:  # noqa: BLE001
                print(f"{label} open failed: {type(e).__name__}")
                continue
            if n:
                opened = (f["mimeType"].split(".")[-1].split("/")[-1], n)
                break
        pname = "?"
        try:
            par = (folder.get("parents") or [None])[0]
            if par:
                pname = svc.files().get(fileId=par, fields="name", supportsAllDrives=True).execute()["name"]
        except Exception as e:  # noqa: BLE001
            pname = f"(hidden: {type(e).__name__})"
        print(f"{label} parent folder: {pname}; files: {len(files)} in {nfold} subfolders; opened one: "
              f"{'yes (' + opened[0] + ', ' + str(opened[1]) + ' bytes)' if opened else 'NO'}")
        return bool(files) and bool(opened)

    ok_all = True
    for name in targets:
        safe = name.replace("'", "\\'")
        r = svc.files().list(q=f"name contains '{safe}' and mimeType='{FOLDER}' and trashed=false",
                             corpora="allDrives", fields="files(id,name,driveId,owners(emailAddress),parents)",
                             **KW).execute()
        any_ok = False
        for i, f in enumerate(r.get("files", [])):
            w = where(f)
            if "sagerock.com" in w:
                print(f"[{name} #{i}] {w}: SageRock copy, skipped")
                continue
            any_ok = check(f"[{name} #{i}] {w};", f, f.get("driveId")) or any_ok
        print(f"[{name}] AWSNA-owned source readable: {any_ok}")
        ok_all = ok_all and any_ok
    print("RESULT:", "ALL OK" if ok_all else "SOME FAILED")


if __name__ == "__main__":
    main()
