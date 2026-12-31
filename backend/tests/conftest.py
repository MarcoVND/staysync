"""Test configuration: development secrets for the tokens (never used outside the tests)."""

import os
import tempfile

TEST_HOTEL_TOKEN_SECRET = "test-hotel-token-secret-0123456789-abcdef"
TEST_PLATFORM_TOKEN_SECRET = "test-platform-token-secret-0123456789-abc"
TEST_SUPPORT_TOKEN_SECRET = "test-support-token-secret-0123456789-abcd"

os.environ["STAYSYNC_HOTEL_TOKEN_SECRET"] = TEST_HOTEL_TOKEN_SECRET
os.environ["STAYSYNC_PLATFORM_TOKEN_SECRET"] = TEST_PLATFORM_TOKEN_SECRET
os.environ["STAYSYNC_SUPPORT_TOKEN_SECRET"] = TEST_SUPPORT_TOKEN_SECRET
os.environ["STAYSYNC_TOTP_ENCRYPTION_KEY"] = "c3RheXN5bmMtdGVzdC1vbmx5LXRvdHAta2V5LTAwMDE="
os.environ["STAYSYNC_COOKIE_SECURE"] = "false"
os.environ["STAYSYNC_PUBLIC_APP_URL"] = "https://app.staysync.test"
# Photo storage: a throwaway folder (the tests that read or write photos use their own).
os.environ["STAYSYNC_STORAGE_LOCAL_PATH"] = tempfile.mkdtemp(prefix="staysync-test-storage-")
# No VAPID keys, whatever the developer has in `.env`: no test may send a real push.
os.environ["STAYSYNC_VAPID_PUBLIC_KEY"] = ""
os.environ["STAYSYNC_VAPID_PRIVATE_KEY"] = ""
os.environ["STAYSYNC_VAPID_SUBJECT"] = ""
