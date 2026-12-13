#!/usr/bin/env python3
"""Sync latest GitHub Release tags, asset URLs, and sizes into static SEO/AEO files."""

import datetime
import html as html_lib
import json
import os
import re
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
REPOS = {
    "android": "Shivaay20005/shivaaymusic",
    "windows": "Shivaay20005/ShivaayMusic-Windows-release",
    "damroo": "Shivaay20005/damroo-app",
}


def fetch_release(repo: str) -> dict:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Shivaay20005-Release-Sync",
    }
    token = os.environ.get("GITHUB_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        f"https://api.github.com/repos/{repo}/releases/latest", headers=headers
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        return json.loads(resp.read().decode("utf-8"))


def fmt_mb(size_bytes: int) -> str:
    return f"{size_bytes / (1024 * 1024):.1f} MB" if size_bytes else ""


def norm_ver(tag: str) -> str:
    clean = str(tag or "").lstrip("vV")
    return f"v{clean}" if clean else ""


def pick(assets: list, needle: str):
    n = needle.lower()
    for a in assets:
        if n in a.get("name", "").lower():
            return a
    return None


def asset_label(name: str) -> tuple[str, str]:
    n = name.lower()
    if "arm64" in n:
        return ("Android", "64-bit ARM (Recommended)")
    if "universal" in n:
        return ("Android", "Universal (All CPUs)")
    if "armeabi" in n:
        return ("Android", "32-bit ARM")
    if "x86_64" in n:
        return ("Android", "x86_64 / Emulator")
    if n.endswith(".aab"):
        return ("Android", "Android App Bundle (.aab)")
    if n.endswith(".exe"):
        return ("Windows", "Windows 10/11 Installer (.exe)")
    if "portable" in n and n.endswith(".zip"):
        return ("Windows", "Portable ZIP (No Install)")
    if "sha256" in n and "windows" in n:
        return ("Windows", "SHA-256 Verification")
    if "sha256" in n:
        return ("Android", "SHA-256 Verification")
    if n.endswith(".apk"):
        return ("Android", "Android APK")
    if n.endswith(".zip"):
        return ("Desktop", "Archive (.zip)")
    return ("Release", "Asset")


def replace_marker(text: str, name: str, replacement: str) -> str:
    pattern = re.compile(
        rf"(<!-- SYNC:{re.escape(name)}_START -->).*?(<!-- SYNC:{re.escape(name)}_END -->)",
        re.S,
    )
    if not pattern.search(text):
        return text
    return pattern.sub(lambda m: f"{m.group(1)}{replacement}{m.group(2)}", text, count=1)


def update_json_ld(html_text: str, updater) -> str:
    m = re.search(
        r'(<script type="application/ld\+json">\s*)(.*?)(\s*</script>)',
        html_text,
        re.S,
    )
    if not m:
        return html_text
    data = json.loads(m.group(2))
    updater(data)
    dumped = json.dumps(data, indent=2, ensure_ascii=False)
    indented = "\n".join("  " + line if line else line for line in dumped.splitlines())
    return html_text[: m.start(2)] + indented.lstrip() + html_text[m.end(2) :]


def main() -> int:
    today = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")
    and_rel = fetch_release(REPOS["android"])
    win_rel = fetch_release(REPOS["windows"])
    dam_rel = fetch_release(REPOS["damroo"])

    and_tag = str(and_rel.get("tag_name", "")).lstrip("vV")
    win_tag = str(win_rel.get("tag_name", "")).lstrip("vV") or and_tag
    dam_tag = str(dam_rel.get("tag_name", "")).lstrip("vV")

    and_ver = norm_ver(and_tag)
    win_ver = norm_ver(win_tag)
    dam_ver = norm_ver(dam_tag)

    and_assets = and_rel.get("assets", [])
    win_assets = win_rel.get("assets", []) or and_assets
    dam_assets = dam_rel.get("assets", [])

    arm64 = pick(and_assets, "arm64-v8a")
    univ = pick(and_assets, "universal")
    armv7 = pick(and_assets, "armeabi-v7a")
    x86 = pick(and_assets, "x86_64")
    win_exe = pick(win_assets, ".exe")
    win_zip = pick(win_assets, "portable") or pick(win_assets, ".zip")
    dam_univ = pick(dam_assets, "universal") or (dam_assets[0] if dam_assets else None)

    arm64_mb = fmt_mb(arm64["size"]) if arm64 else "29.6 MB"
    univ_mb = fmt_mb(univ["size"]) if univ else "76.8 MB"
    exe_mb = fmt_mb(win_exe["size"]) if win_exe else "24.7 MB"
    zip_mb = fmt_mb(win_zip["size"]) if win_zip else "32.6 MB"

    state = {
        "updated_at": today,
        "shivaaymusic_android": {
            "version": and_tag,
            "release_url": and_rel.get("html_url"),
            "arm64_url": arm64["browser_download_url"] if arm64 else "",
            "arm64_size": arm64_mb,
            "universal_url": univ["browser_download_url"] if univ else "",
            "universal_size": univ_mb,
        },
        "shivaaymusic_windows": {
            "version": win_tag,
            "release_url": win_rel.get("html_url"),
            "exe_url": win_exe["browser_download_url"] if win_exe else "",
            "exe_size": exe_mb,
            "zip_url": win_zip["browser_download_url"] if win_zip else "",
            "zip_size": zip_mb,
        },
        "damroo": {
            "version": dam_tag,
            "release_url": dam_rel.get("html_url"),
            "apk_url": dam_univ["browser_download_url"] if dam_univ else "",
        },
    }

    rel_json_path = os.path.join(ROOT, "releases.json")
    old_json = open(rel_json_path, "r", encoding="utf-8").read() if os.path.exists(rel_json_path) else ""
    new_json = json.dumps(state, indent=2) + "\n"

    # Build shivaaymusic.html synced sections
    sm_path = os.path.join(ROOT, "shivaaymusic.html")
    sm_html = open(sm_path, "r", encoding="utf-8").read()

    sm_html = replace_marker(
        sm_html,
        "VER_BADGE",
        f'<span class="pill" id="liveVerBadge">Official Verified Release: {html_lib.escape(and_ver)}</span>',
    )

    if arm64 and univ and win_exe and win_zip:
        tldr_block = f"""
    <div class="tldr">
      <strong>Quick Answer (AEO) — Official ShivaayMusic App vs Movie Soundtrack</strong>
      <p><strong>ShivaayMusic (Shivaay Music App)</strong> by <strong>Priyanshu Yadav (Shivaay20005)</strong> is a free music streaming software app (not the 2016 <em>Shivaay</em> film soundtrack). <strong>Latest Version:</strong> <span id="liveVerText">{html_lib.escape(and_ver)}</span> &middot; <strong>Android APK ({html_lib.escape(arm64_mb)}):</strong> <a id="tldrAndroid" href="{html_lib.escape(arm64['browser_download_url'])}">ARM64 APK ({html_lib.escape(arm64_mb)})</a> or <a id="tldrUniversal" href="{html_lib.escape(univ['browser_download_url'])}">Universal APK</a> &middot; <strong>Windows PC:</strong> <a id="tldrWinExe" href="{html_lib.escape(win_exe['browser_download_url'])}">Setup.exe ({html_lib.escape(exe_mb)})</a> or <a id="tldrWinZip" href="{html_lib.escape(win_zip['browser_download_url'])}">Portable.zip</a> &middot; <strong>Web:</strong> <a href="https://shivaaymusic.netlify.app/">shivaaymusic.netlify.app</a></p>
    </div>
    """
        sm_html = replace_marker(sm_html, "TLDR", tldr_block)

        cards_block = f"""
    <div class="grid">
      <section class="card" aria-label="Download ShivaayMusic for Android">
        <h2>ShivaayMusic for Android (APK)</h2>
        <p id="androidMeta">Android 6.0+ &middot; Latest <span id="androidVerTag">{html_lib.escape(and_ver)}</span> &middot; Ad-free streaming, Smart Caching, Synced Lyrics, Equalizer, Offline Library.</p>
        <div>
          <a id="btnArm64" class="btn" href="{html_lib.escape(arm64['browser_download_url'])}">Download ARM64 APK ({html_lib.escape(arm64_mb)})</a>
          <a id="btnUniversal" class="btn-outline" href="{html_lib.escape(univ['browser_download_url'])}">Universal APK ({html_lib.escape(univ_mb)})</a>"""
        if armv7:
            cards_block += f'\n          <a id="btnArmv7" class="btn-outline" href="{html_lib.escape(armv7["browser_download_url"])}">armeabi-v7a APK ({html_lib.escape(fmt_mb(armv7["size"]))})</a>'
        if x86:
            cards_block += f'\n          <a id="btnX86" class="btn-outline" href="{html_lib.escape(x86["browser_download_url"])}">x86_64 APK ({html_lib.escape(fmt_mb(x86["size"]))})</a>'
        cards_block += f"""
          <a class="btn-outline" href="https://github.com/Shivaay20005/shivaaymusic/releases/latest">GitHub Releases (Latest)</a>
        </div>
      </section>

      <section class="card" aria-label="Download ShivaayMusic for Windows">
        <h2>ShivaayMusic for Windows (PC)</h2>
        <p id="windowsMeta">Windows 10 &amp; 11 (x64) &middot; Latest <span id="windowsVerTag">{html_lib.escape(win_ver)}</span> &middot; Native Flutter Desktop player with background playback and custom playlists.</p>
        <div>
          <a id="btnWinExe" class="btn" href="{html_lib.escape(win_exe['browser_download_url'])}">Download Windows Setup (.exe &middot; {html_lib.escape(exe_mb)})</a>
          <a id="btnWinZip" class="btn-outline" href="{html_lib.escape(win_zip['browser_download_url'])}">Portable (.zip &middot; {html_lib.escape(zip_mb)})</a>
          <a class="btn-outline" href="https://github.com/Shivaay20005/ShivaayMusic-Windows-release/releases/latest">Windows Releases (Latest)</a>
          <a class="btn-outline" href="https://shivaaymusic.netlify.app/">Open Web Player</a>
        </div>
      </section>
    </div>
    """
        sm_html = replace_marker(sm_html, "CARDS", cards_block)

    combined = []
    seen = set()
    for a in [*and_assets, *win_assets]:
        name = a.get("name", "")
        url = a.get("browser_download_url", "")
        if not name or not url or name in seen:
            continue
        seen.add(name)
        plat, desc = asset_label(name)
        link_txt = "View Checksums" if "sha256" in name.lower() else f"Download ({fmt_mb(a.get('size', 0))})"
        combined.append(
            f"""          <tr>
            <td><strong>{html_lib.escape(plat)}</strong></td>
            <td>{html_lib.escape(desc)}</td>
            <td><code>{html_lib.escape(name)}</code></td>
            <td><a href="{html_lib.escape(url)}">{html_lib.escape(link_txt)}</a></td>
          </tr>"""
        )
    if combined:
        tbody_block = '\n        <tbody id="assetsBody">\n' + "\n".join(combined) + "\n        </tbody>\n        "
        sm_html = replace_marker(sm_html, "TABLE", tbody_block)

    sm_html = re.sub(
        r"<!-- SYNC:FAQ_VER -->.*?<!-- /SYNC:FAQ_VER -->",
        f"<!-- SYNC:FAQ_VER -->{html_lib.escape(and_ver)}<!-- /SYNC:FAQ_VER -->",
        sm_html,
    )
    sm_html = re.sub(
        r'(<h3 id="tableHeading">).*?(</h3>)',
        rf"\g<1>All Official ShivaayMusic {html_lib.escape(and_ver)} Files &amp; SHA-256 Checksums\g<2>",
        sm_html,
    )

    def update_sm_schema(data: dict):
        for node in data.get("@graph", []):
            t = node.get("@type")
            if t == "WebPage":
                node["dateModified"] = today
                node["name"] = f"ShivaayMusic (Shivaay Music) Official App Download {and_ver} — Android APK & Windows EXE"
            elif t == "SoftwareApplication" and node.get("@id", "").endswith("#android"):
                node["softwareVersion"] = and_tag
                node["fileSize"] = arm64_mb
                if arm64:
                    node["downloadUrl"] = arm64["browser_download_url"]
            elif t == "SoftwareApplication" and node.get("@id", "").endswith("#windows"):
                node["softwareVersion"] = win_tag
                node["fileSize"] = exe_mb
                if win_exe:
                    node["downloadUrl"] = win_exe["browser_download_url"]

    sm_html = update_json_ld(sm_html, update_sm_schema)
    open(sm_path, "w", encoding="utf-8").write(sm_html)

    # Update index.html JSON-LD + Damroo + spotlight
    idx_path = os.path.join(ROOT, "index.html")
    idx_html = open(idx_path, "r", encoding="utf-8").read()
    def update_idx_schema(data: dict):
        for node in data.get("@graph", []):
            nid = node.get("@id", "")
            if nid.endswith("#shivaaymusic-android"):
                node["softwareVersion"] = and_tag
                node["fileSize"] = arm64_mb
                if arm64:
                    node["downloadUrl"] = arm64["browser_download_url"]
            elif nid.endswith("#shivaaymusic-windows"):
                node["softwareVersion"] = win_tag
                node["fileSize"] = exe_mb
                if win_exe:
                    node["downloadUrl"] = win_exe["browser_download_url"]
            elif nid.endswith("#damroo"):
                node["softwareVersion"] = dam_tag
                if dam_univ:
                    node["downloadUrl"] = dam_univ["browser_download_url"]

    idx_html = update_json_ld(idx_html, update_idx_schema)
    open(idx_path, "w", encoding="utf-8").write(idx_html)

    # Only update releases.json and sitemap lastmod when releases change
    if old_json != new_json:
        open(rel_json_path, "w", encoding="utf-8").write(new_json)
        sm_xml_path = os.path.join(ROOT, "sitemap.xml")
        if os.path.exists(sm_xml_path):
            xml_txt = open(sm_xml_path, "r", encoding="utf-8").read()
            xml_txt = re.sub(r"<lastmod>\d{4}-\d{2}-\d{2}</lastmod>", f"<lastmod>{today}</lastmod>", xml_txt)
            open(sm_xml_path, "w", encoding="utf-8").write(xml_txt)

    print(f"Synced releases cleanly: Android={and_ver}, Windows={win_ver}, Damroo={dam_ver}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
