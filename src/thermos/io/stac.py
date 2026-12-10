"""Planetary Computer STAC access (open data, no login)."""
from __future__ import annotations

import time
from functools import lru_cache

import planetary_computer as pc
import pystac_client

PC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"


@lru_cache
def client() -> pystac_client.Client:
    return pystac_client.Client.open(PC_URL, modifier=pc.sign_inplace)


def search(collection: str, retries: int = 4, **kw) -> list:
    for k in range(retries):
        try:
            return list(client().search(collections=[collection], **kw).items())
        except Exception as e:  # transient API errors
            if k == retries - 1:
                raise
            time.sleep(5 * (k + 1))


def signed(item):
    """Re-sign an item's asset URLs (SAS tokens expire during long jobs)."""
    item = item.clone()
    for a in item.assets.values():          # drop any stale SAS token before re-signing
        a.href = a.href.split("?")[0]
    return pc.sign(item)
