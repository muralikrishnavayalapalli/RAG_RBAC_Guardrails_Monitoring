"""Many wrong passwords lock a username for a short time."""
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.auth import login_lock
from app.main import app

LOGIN = "/api/v1/auth/login"


class LoginLockTests(unittest.TestCase):
    def setUp(self):
        login_lock.clear()
        self.addCleanup(login_lock.clear)
        self.now = 1000.0
        clock = patch("app.auth.login_lock.time.monotonic", side_effect=lambda: self.now)
        clock.start()
        self.addCleanup(clock.stop)
        self.client = TestClient(app)

    def login(self, username="alice", password="wrong"):
        return self.client.post(LOGIN, json={"username": username, "password": password})

    def test_five_wrong_passwords_lock_the_username(self):
        self.assertEqual([self.login().status_code for _ in range(6)], [401] * 5 + [429])
        locked = self.login(password="finance123")
        self.assertEqual(locked.status_code, 429, "even the right password must wait")
        self.assertEqual(locked.json()["detail"], "Too many wrong passwords. Please try again in 5 minutes.")
        self.assertEqual(locked.headers["retry-after"], "300")

    def test_lock_ends_after_five_minutes(self):
        for _ in range(5):
            self.login()
        self.now += 299
        self.assertEqual(self.login(password="finance123").status_code, 429)
        self.now += 1
        self.assertEqual(self.login(password="finance123").status_code, 200)

    def test_capital_letters_do_not_avoid_the_lock(self):
        for name in ("alice", "ALICE", "Alice", "aLice", "alicE"):
            self.login(name)
        self.assertEqual(self.login("AlIcE").status_code, 429)

    def test_other_users_can_still_sign_in(self):
        for _ in range(6):
            self.login()
        self.assertEqual(self.login("bob", "hr123").status_code, 200)

    def test_a_correct_password_clears_the_count(self):
        for _ in range(3):
            for _ in range(4):
                self.login()
            self.assertEqual(self.login(password="finance123").status_code, 200)

    def test_unknown_username_gets_the_same_answers(self):
        self.assertEqual([self.login("nobody").status_code for _ in range(6)], [401] * 5 + [429])

    def test_many_requests_at_the_same_time_get_only_five_tries(self):
        with patch("app.main.verify_credentials", return_value=False) as verify:
            with ThreadPoolExecutor(20) as pool:
                list(pool.map(lambda _: self.login(), range(40)))
        self.assertEqual(verify.call_count, 5)

    def test_random_usernames_cannot_fill_the_memory_or_remove_a_lock(self):
        for _ in range(5):
            login_lock.start_try("alice")
        for number in range(login_lock.MAX_NAMES + 50):
            login_lock.start_try(f"random{number}")
        self.assertLessEqual(len(login_lock._tries), login_lock.MAX_NAMES)
        self.assertGreater(login_lock.start_try("alice"), 0)


if __name__ == "__main__":
    unittest.main()
