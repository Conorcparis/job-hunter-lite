"""Plain HTTP for job sources (not model APIs). One seam, patched in tests."""
import requests

def get_json(url, params=None, headers=None, timeout=30):
    r = requests.get(url, params=params, headers=headers, timeout=timeout); r.raise_for_status()
    return r.json() if r.status_code != 204 and r.content else {}      # France Travail answers 204 for 0 results

def get_text(url, params=None, headers=None, timeout=30):
    r = requests.get(url, params=params, headers=headers, timeout=timeout); r.raise_for_status(); return r.text

def post_json(url, payload, headers=None, timeout=90):
    r = requests.post(url, json=payload, headers=headers, timeout=timeout); r.raise_for_status(); return r.json()

def post_form(url, data, timeout=30):
    r = requests.post(url, data=data, timeout=timeout); r.raise_for_status(); return r.json()
