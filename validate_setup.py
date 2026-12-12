"""Check local credentials or verify the connected Threads account."""

import argparse

from config import settings, validate_credentials
from threads_api import ThreadsAPI


def verify_account():
    if not settings.threads_token or not settings.threads_user_id:
        raise ValueError("THREADS_TOKEN dan THREADS_USER_ID diperlukan.")
    profile = ThreadsAPI().get_profile()
    username = str(profile.get("username", "")).casefold()
    if (
        username != settings.account_username
        or str(profile.get("id", "")) != settings.threads_user_id
    ):
        raise ValueError("Akaun Threads tidak sepadan.")
    print(f"Akaun Threads disahkan: @{username}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--verify-account", action="store_true")
    if parser.parse_args().verify_account:
        verify_account()
    else:
        validate_credentials()
        print("All required secrets are configured.")
