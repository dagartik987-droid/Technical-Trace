from technical_trace.models import CATEGORIES
from technical_trace.scoring import CATEGORY_CAPS


def methodology_text() -> str:
    caps = "\n".join(f"  • {category}: maximum {CATEGORY_CAPS[category]} points" for category in CATEGORIES)
    return f"""LINK SAFETY CHECK

Technical Trace checks a user-supplied HTTP or HTTPS link for supported warning signs before the user opens it. It validates the address, follows a controlled public request, and examines the written URL, connection type, redirects, and whether the destination responds.

LINK WARNING SIGNS

  • Unencrypted HTTP instead of HTTPS
  • Raw IP addresses, punycode, misleading subdomains, or unusually complex hosts
  • Suspicious words commonly used in account, password, payment, or verification lures
  • Higher-risk top-level domains, very long links, or heavy percent-encoding
  • Redirects to a different site
  • A destination that cannot be reached or checked

VERDICTS

  • LIKELY SAFE TO OPEN: no supported warning signs were found and the public destination responded.
  • USE CAUTION: one or more warning signs need the user's attention.
  • AVOID OPENING: multiple or strong warning signs were detected.
  • COULD NOT VERIFY: the destination could not be checked. This never means safe.

The verdict is local guidance, not a guarantee. Technical Trace does not use a live malware, phishing, reputation, or domain-age service, and a newly malicious or compromised site can look normal. Users should still confirm the sender and destination, avoid entering passwords or payment details after following an unexpected link, and use current browser and security protection.

CONTROLLED REQUESTS AND LOCAL DATA

Technical Trace does not log in, bypass access controls, submit forms, download arbitrary files, or interact with the destination. Request controls restrict addresses, redirects, ports, content types, timeouts, and download size. History stores only summary information in local SQLite. A detailed report is written only when the user explicitly exports it.

SUSPICIOUS-LINK DEMO

The fictional demo contains several deliberate URL warning signs. It makes no network request and is not saved to history.

IMAGE AND SCREENSHOT ANALYSIS

The Image Privacy Scanner is separate from the link check. It accepts an uploaded image or one pasted from the clipboard, previews it, and waits for the user to start searching for clues. Local Windows OCR checks readable text, while metadata checks supported fields such as GPS, camera details, and capture time.

The image exposure score uses these documented category caps:

{caps}

The image score summarizes supported visible exposure; it is not the probability of harm. The plain-language summary stays visible, and an arrow below the overall score expands optional individual graphs.

This mode runs locally and does not upload the image. It does not use face recognition, identify people, infer a school from a uniform's appearance, or infer a location from scenery. A school is reported only when readable school or institution text is detected. OCR can miss blurred, stylized, rotated, or small text.
"""
