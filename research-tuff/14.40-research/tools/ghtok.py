#!/usr/bin/env python3
"""Read the GitHub token straight out of Windows Credential Manager.

No plaintext token on disk: value comes from the 'git:https://x-access-token@github.com'
generic credential that git already stores.
"""
import ctypes
from ctypes import wintypes

TARGET = "git:https://x-access-token@github.com"


class CREDENTIAL(ctypes.Structure):
    _fields_ = [
        ("Flags", wintypes.DWORD),
        ("Type", wintypes.DWORD),
        ("TargetName", wintypes.LPWSTR),
        ("Comment", wintypes.LPWSTR),
        ("LastWritten", wintypes.FILETIME),
        ("CredentialBlobSize", wintypes.DWORD),
        ("CredentialBlob", ctypes.POINTER(ctypes.c_char)),
        ("Persist", wintypes.DWORD),
        ("AttributeCount", wintypes.DWORD),
        ("Attributes", ctypes.c_void_p),
        ("TargetAlias", wintypes.LPWSTR),
        ("UserName", wintypes.LPWSTR),
    ]


def token():
    advapi = ctypes.windll.advapi32
    p = ctypes.POINTER(CREDENTIAL)()
    if not advapi.CredReadW(TARGET, 1, 0, ctypes.byref(p)):
        raise RuntimeError("no credential")
    try:
        blob = ctypes.string_at(p.contents.CredentialBlob, p.contents.CredentialBlobSize)
        return blob.decode("utf-16-le").strip()
    finally:
        advapi.CredFree(p)


if __name__ == "__main__":
    t = token()
    print("token length", len(t), "prefix", t[:4])
