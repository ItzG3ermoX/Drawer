"""Finds, checks and fetches datasheets so they can be kept on this server."""
import ipaddress
import re
import socket
import urllib.error
import urllib.request
from urllib.parse import urljoin, urlsplit

from . import engine

LIMIT = 30 * 1024 * 1024
AGENT = "Mozilla/5.0 (compatible; Drawer parts inventory)"

# Direct links for old chips the makers no longer list.
KNOWN = {"KA22427": ["https://chipfind.net/datasheet/pdf/utc/ka22427.pdf", "https://static.chipdip.ru/lib/285/DOC000285545.pdf"],
         "TDA4555": ["https://monitor.espec.ws/download.php?id=11851"],
         "TDA4556": ["https://monitor.espec.ws/download.php?id=11851"]}
FAMILY = [(r"^(L|LM|MC|UA|KA)?78\d\d$", "https://www.st.com/resource/en/datasheet/l78.pdf"),
          (r"^(L|LM|MC|UA|KA)?79\d\d$", "https://www.st.com/resource/en/datasheet/l79.pdf"),
          (r"^BC8(46|47|48)$", "https://assets.nexperia.com/documents/data-sheet/BC846_SER.pdf")]


class SheetError(ValueError):
    pass


def number(part):
    """The part number to look for, without gain group or package letters."""
    if part["kind"] in engine.VALUED:
        return None
    word = next((w for w in re.split(r"[\s,;/]+", part["name"].upper())
                 if re.search(r"\d", w) and re.search(r"[A-Z]", w) and len(w) >= 3), None)
    if not word:
        return None
    if part["kind"] in ("transistor", "diode"):
        return engine.split_type(word)[0]
    return re.sub(r"(?<=\d)[A-Z]{1,3}(-.*)?$", "", word) if part["kind"] == "ic" else word


def key(part):
    """Parts with the same key share one datasheet, such as BC547B and BC547C."""
    return number(part) or f"#{part['id']}"


def candidates(num):
    n, low = num.upper(), num.lower()
    out = list(KNOWN.get(n, []))
    out += [url for rx, url in FAMILY if re.match(rx, n)]
    if re.match(r"^(LM|TL|TLC|NE|SN|OPA|INA|ULN|UC|UA|CD|LP|TPS|TPA|DRV|MAX232|LF|OP07|CC1101)", n):
        out.append(f"https://www.ti.com/lit/ds/symlink/{low}.pdf")
        if n.startswith("CD4"):
            out.append(f"https://www.ti.com/lit/ds/symlink/{low}b.pdf")
    if re.match(r"^74", n):
        out.append(f"https://www.ti.com/lit/ds/symlink/sn{low}.pdf")
    out.append(f"http://www.unisonic.com.tw/datasheet/{n}.pdf")
    if re.match(r"^(TDA|TEA|BC|BF|BD|74|HEF|PCF|SA|NE)", n):
        out.append(f"https://www.nxp.com/docs/en/data-sheet/{n}.pdf")
        out.append(f"https://chipfind.net/datasheet/pdf/philips/{low}.pdf")
    if re.match(r"^(TDA|L\d|LM|BD|TIP|ULN|M\d)", n):
        out.append(f"https://www.st.com/resource/en/datasheet/{low}.pdf")
    if re.match(r"^(KA|KS|KSC)", n):
        out.append(f"https://chipfind.net/datasheet/pdf/samsung/{low}.pdf")
    if re.match(r"^CX", n):
        out.append(f"https://chipfind.net/datasheet/pdf/sony/{low}.pdf")
    return list(dict.fromkeys(out))[:8]


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a):
        return None


def _public(host):
    """Only the open internet: a pasted link must not reach into the home network."""
    try:
        found = socket.getaddrinfo(host, None, proto=socket.IPPROTO_TCP)
    except OSError:
        raise SheetError("That address does not exist, or the server has no internet.")
    if not all(ipaddress.ip_address(f[4][0].split("%")[0]).is_global for f in found):
        raise SheetError("That link points into a private network. Upload the PDF instead.")


def fetch(url, timeout=10, check=_public):
    """Downloads one PDF and returns its bytes."""
    opener = urllib.request.build_opener(_Stay)
    for _ in range(6):
        u = urlsplit(url)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise SheetError("Paste a full link that starts with http.")
        check(u.hostname)
        req = urllib.request.Request(url, headers={"User-Agent": AGENT, "Accept": "application/pdf,*/*;q=0.5"})
        try:
            with opener.open(req, timeout=timeout) as r:
                data = r.read(LIMIT + 1)
        except urllib.error.HTTPError as e:
            if e.code in (301, 302, 303, 307, 308) and e.headers.get("Location"):
                url = urljoin(url, e.headers["Location"])
                continue
            raise SheetError(f"The website refused the download (error {e.code}). Download it yourself and upload it here.")
        except (OSError, ValueError):
            raise SheetError("The website did not answer. Try again, or upload the PDF.")
        check_pdf(data)
        return data
    raise SheetError("That link goes round in circles. Upload the PDF instead.")


def check_pdf(data):
    if len(data) > LIMIT:
        raise SheetError("That PDF is over 30 MB.")
    if b"%PDF-" not in data[:1024]:
        raise SheetError("That is a web page, not a PDF. Copy the link of the PDF itself, or upload the file.")
