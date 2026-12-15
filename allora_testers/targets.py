"""Turn whatever the user wants tested into text a persona can react to."""
import re, zipfile, html
import requests

def from_url(url: str, limit: int = 6000) -> str:
    r = requests.get(url, timeout=20, headers={"User-Agent": "Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Mobile Safari/537.36 ALLORA-Testers/0.1", "Accept-Language": "en-IN,en;q=0.9"})
    if r.status_code >= 400:
        raise ValueError(f"{url} blocked or failed our visit (HTTP {r.status_code}), so testers would only see an error page. "
                         "Try another page of the site, or describe it with the Product option instead.")
    t = r.text
    title = re.search(r"<title[^>]*>(.*?)</title>", t, re.S | re.I)
    t = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", t, flags=re.S | re.I)
    t = html.unescape(re.sub(r"<[^>]+>", " ", t))
    t = re.sub(r"\s+", " ", t).strip()
    return f"WEBSITE {url}\nTitle: {title.group(1).strip() if title else '-'}\nHTTP {r.status_code}\nVisible text: {t[:limit]}"

def from_apk(path: str, description: str = "") -> str:
    """Static look at an APK (no install, no execution): size, files, permissions strings found in the manifest."""
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
        manifest = z.read("AndroidManifest.xml") if "AndroidManifest.xml" in names else b""
    perms = sorted(set(re.findall(rb"android\.permission\.[A-Z_]+", manifest.replace(b"\x00", b""))))
    dex = [n for n in names if n.endswith(".dex")]
    import os
    return (f"ANDROID APP (APK) {os.path.basename(path)}, {os.path.getsize(path)/1e6:.1f} MB, {len(names)} files, {len(dex)} dex files.\n"
            f"Permissions requested: {', '.join(p.decode() for p in perms) or 'none found'}.\n"
            f"Developer description: {description or '-'}")

def from_text(kind: str, text: str) -> str:
    return f"{kind.upper()}\n{text}"
