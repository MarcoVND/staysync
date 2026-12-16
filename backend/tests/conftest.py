"""Test configuration: development secrets for the tokens (never used outside the tests)."""

import os

TEST_HOTEL_TOKEN_SECRET = "test-hotel-token-secret-0123456789-abcdef"
TEST_PLATFORM_TOKEN_SECRET = "test-platform-token-secret-0123456789-abc"
TEST_SUPPORT_TOKEN_SECRET = "test-support-token-secret-0123456789-abcd"

os.environ["STAYSYNC_HOTEL_TOKEN_SECRET"] = TEST_HOTEL_TOKEN_SECRET
os.environ["STAYSYNC_PLATFORM_TOKEN_SECRET"] = TEST_PLATFORM_TOKEN_SECRET
os.environ["STAYSYNC_SUPPORT_TOKEN_SECRET"] = TEST_SUPPORT_TOKEN_SECRET
os.environ["STAYSYNC_COOKIE_SECURE"] = "false"
os.environ["STAYSYNC_PUBLIC_APP_URL"] = "https://app.staysync.test"
