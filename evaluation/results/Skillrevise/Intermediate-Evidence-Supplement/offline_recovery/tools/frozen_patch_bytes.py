"""Recover recorded patch bytes across Windows checkout line-ending conversion."""
import hashlib

def recorded_patch_bytes(raw, expected_sha256):
    digest=lambda b:hashlib.sha256(b).hexdigest()
    if digest(raw)==expected_sha256:return raw,'exact_checkout_bytes'
    lf=raw.replace(b'\r\n',b'\n')
    if digest(lf)==expected_sha256:return lf,'checkout_crlf_to_recorded_lf'
    raise ValueError('Patch does not match recorded SHA256, even after CRLF-to-LF recovery')
