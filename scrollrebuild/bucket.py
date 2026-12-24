"""Anonymous access to the Vesuvius Challenge open-data bucket: listing, and byte ranges with retries."""
from __future__ import annotations

import http.client
import os
import ssl
import sys
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET

HOST = "vesuvius-challenge-open-data.s3.us-east-1.amazonaws.com"
_NS = "{http://s3.amazonaws.com/doc/2006-03-01/}"
_told = [0.0]          # when the user last heard that the bucket doesn't answer


def _context() -> ssl.SSLContext:
    return ssl.create_default_context(cafile=os.environ.get("SSL_CERT_FILE") or None)


def connect(timeout: float = 60) -> http.client.HTTPSConnection:
    """One keep-alive connection to the bucket; honours HTTPS_PROXY."""
    proxy = os.environ.get("HTTPS_PROXY")
    if proxy:
        p = urllib.parse.urlparse(proxy)
        conn = http.client.HTTPSConnection(p.hostname, p.port, timeout=timeout, context=_context())
        conn.set_tunnel(HOST, 443)
        return conn
    return http.client.HTTPSConnection(HOST, 443, timeout=timeout, context=_context())


def _open(url: str, tries: int = 6) -> bytes:
    for attempt in range(tries):
        try:
            with urllib.request.urlopen(url, timeout=60, context=_context()) as r:
                return r.read()
        except (OSError, http.client.HTTPException) as e:      # a connection that breaks off half-way is an HTTPException
            if attempt == tries - 1:
                raise e if isinstance(e, OSError) else OSError(f"{url.partition('?')[0]}: the connection broke off") from e
            time.sleep(0.5 * 2**attempt)
    raise AssertionError("unreachable")


def listing(prefix: str) -> list[tuple[str, int, str]]:
    """All objects below ``prefix``: (key, size in bytes, last modified)."""
    out, token = [], None
    while True:
        query = {"list-type": "2", "prefix": prefix}
        if token:
            query["continuation-token"] = token
        root = ET.fromstring(_open(f"https://{HOST}/?{urllib.parse.urlencode(query)}"))
        for e in root.iter(_NS + "Contents"):
            out.append((e.find(_NS + "Key").text, int(e.find(_NS + "Size").text), e.find(_NS + "LastModified").text))
        token = root.findtext(_NS + "NextContinuationToken")
        if not token:
            return out


def read(key: str) -> bytes:
    """One whole (small) object."""
    return _open(f"https://{HOST}/{urllib.parse.quote(key)}")


def read_range_into(conn_box: list, key: str, start: int, view: memoryview, tries: int = 9, timeout: float = 60) -> None:
    """Fill ``view`` with the bytes of ``key`` from ``start``.  ``conn_box`` is a one-element list that keeps the connection
    of the calling thread, so that it can be replaced after an error.  With 9 tries a break of about 40 seconds is survived."""
    size, error = len(view), None
    for attempt in range(tries):
        try:
            if conn_box[0] is None:
                conn_box[0] = connect(timeout)
            conn_box[0].request("GET", "/" + urllib.parse.quote(key), headers={"Range": f"bytes={start}-{start + size - 1}"})
            response = conn_box[0].getresponse()
            if response.status != 206:
                response.read()
                raise OSError(f"HTTP {response.status}")
            done = 0
            while done < size:
                n = response.readinto(view[done:])
                if n == 0:
                    raise OSError("connection closed early")
                done += n
            response.read()
            return
        except (OSError, http.client.HTTPException) as e:
            error = e
            try:
                conn_box[0].close()
            except (AttributeError, OSError):
                pass
            conn_box[0] = None
            if attempt == tries - 1:
                break
            if attempt >= 3 and time.time() - _told[0] > 10:
                _told[0] = time.time()
                print(f"\n  no answer from the public bucket ({e}), trying again", file=sys.stderr, flush=True)
            time.sleep(min(0.2 * 2**attempt, 10))
    raise OSError(f"{key}: {error}")
