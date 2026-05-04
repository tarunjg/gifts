"""
purchaser.py — Phase 1: session bootstrapping

Stand-alone CLI for logging into Amazon / Etsy in a headed browser
and saving the session state for later reuse by the gift agent.

Phase 1 scope: ONLY login + verify. No purchase logic yet.

Usage:
    python3 purchaser.py setup amazon
    python3 purchaser.py setup etsy
    python3 purchaser.py verify amazon
    python3 purchaser.py verify etsy
"""

import os
import stat
import sys
from pathlib import Path

try:
    from playwright.sync_api import sync_playwright
except ImportError:
    print("Run: pip3 install playwright && playwright install chromium")
    sys.exit(1)


SESSIONS_DIR = Path.home() / ".gift_agent" / "sessions"
SESSIONS_DIR.mkdir(parents=True, exist_ok=True)

# Where the session storage_state JSON lives per retailer.
def session_path(retailer: str) -> Path:
    return SESSIONS_DIR / f"{retailer}.json"


# Each retailer has:
#   start_url       - where setup() lands the user to log in
#   verify_url      - a logged-in-only page; if we get redirected to a sign-in
#                     URL, the session is dead.
#   signed_out_marker - substring that appears in the URL when we get bounced
#                       to the sign-in flow.
RETAILERS = {
    "amazon": {
        "start_url": "https://www.amazon.com/",
        "verify_url": "https://www.amazon.com/gp/your-account/order-history",
        "signed_out_marker": "/ap/signin",
    },
    "etsy": {
        "start_url": "https://www.etsy.com/",
        "verify_url": "https://www.etsy.com/your/purchases",
        "signed_out_marker": "/signin",
    },
}


def setup_session(retailer: str) -> None:
    if retailer not in RETAILERS:
        print(f"Unknown retailer: {retailer!r}. Use 'amazon' or 'etsy'.")
        sys.exit(1)

    cfg = RETAILERS[retailer]
    print()
    print("=" * 64)
    print(f"  Setting up {retailer} session")
    print("=" * 64)
    print(f"  A Chromium window will open at {cfg['start_url']}.")
    print("  Log in manually. Solve any 2FA / captcha / cookie banner.")
    print("  When you can see your account in the nav bar, return here")
    print("  and press Enter — the script will save your session.")
    print("=" * 64)
    input("  Press Enter to launch the browser... ")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context()
        page = context.new_page()
        page.goto(cfg["start_url"])

        input("\n  [press Enter once you're logged in and the page is loaded] ")

        path = session_path(retailer)
        context.storage_state(path=str(path))
        os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)  # 0600
        browser.close()

    print(f"\n  Saved session to {path} (chmod 600)")
    print(f"  Now verify it persists: python3 purchaser.py verify {retailer}\n")


def verify_session(retailer: str) -> None:
    if retailer not in RETAILERS:
        print(f"Unknown retailer: {retailer!r}. Use 'amazon' or 'etsy'.")
        sys.exit(1)

    cfg = RETAILERS[retailer]
    path = session_path(retailer)
    if not path.exists():
        print(f"No saved session for {retailer} at {path}.")
        print(f"Run first: python3 purchaser.py setup {retailer}")
        sys.exit(1)

    print(f"\n  Opening {retailer} with saved session ({path})...")

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=False)
        context = browser.new_context(storage_state=str(path))
        page = context.new_page()
        page.goto(cfg["verify_url"], wait_until="domcontentloaded")
        # Give the page a beat in case of redirect chains.
        page.wait_for_timeout(2000)
        final_url = page.url

        if cfg["signed_out_marker"] in final_url:
            print(f"\n  SESSION DEAD. Got redirected to: {final_url}")
            print(f"  Re-run: python3 purchaser.py setup {retailer}")
            verdict = False
        else:
            print(f"\n  SESSION ALIVE. Logged-in page accessible: {final_url}")
            verdict = True

        input("  [press Enter to close the browser] ")
        browser.close()

    sys.exit(0 if verdict else 1)


USAGE = """\
Usage:
  python3 purchaser.py setup amazon
  python3 purchaser.py setup etsy
  python3 purchaser.py verify amazon
  python3 purchaser.py verify etsy
"""


def main() -> None:
    if len(sys.argv) != 3:
        print(USAGE)
        sys.exit(1)
    cmd, retailer = sys.argv[1], sys.argv[2]
    if cmd == "setup":
        setup_session(retailer)
    elif cmd == "verify":
        verify_session(retailer)
    else:
        print(USAGE)
        sys.exit(1)


if __name__ == "__main__":
    main()
