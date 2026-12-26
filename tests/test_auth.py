"""Unit tests for administrator password hashing and session lifecycle."""

import unittest

from drive.auth import (
    AuthenticationError,
    SessionManager,
    hash_password,
    verify_password,
)


class PasswordHashTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.password = "DRIVE-Test-Password-2026!"
        cls.password_hash = hash_password(cls.password)

    def test_password_hash_verifies_and_uses_random_salts(self):
        second_hash = hash_password(self.password)
        self.assertNotEqual(self.password_hash, second_hash)
        self.assertTrue(verify_password(self.password, self.password_hash))
        self.assertFalse(verify_password("incorrect-password", self.password_hash))

    def test_malformed_hash_is_rejected_by_session_manager(self):
        with self.assertRaises(AuthenticationError):
            SessionManager("not-a-valid-hash")

    def test_hash_requires_a_long_password(self):
        with self.assertRaises(AuthenticationError):
            hash_password("short")

    def test_hash_rejects_unsupported_iteration_count(self):
        with self.assertRaises(AuthenticationError):
            hash_password(self.password, iterations=1)


class SessionManagerTests(unittest.TestCase):
    def setUp(self):
        self.password = "DRIVE-Test-Password-2026!"
        self.password_hash = hash_password(self.password)
        self.now = [100.0]
        self.manager = SessionManager(
            self.password_hash,
            username="operator",
            session_ttl=60,
            max_sessions=2,
            clock=lambda: self.now[0],
        )

    def test_login_tokens_are_one_time_and_expire(self):
        token = self.manager.issue_login_token()
        self.assertTrue(self.manager.consume_login_token(token))
        self.assertFalse(self.manager.consume_login_token(token))

        expired = self.manager.issue_login_token()
        self.now[0] += 601
        self.assertFalse(self.manager.consume_login_token(expired))

    def test_authentication_creates_a_bounded_administrator_session(self):
        token, identity = self.manager.authenticate("operator", self.password)
        session = self.manager.get_session(token)
        self.assertEqual(identity["role"], "administrator")
        self.assertEqual(session["username"], "operator")
        self.assertTrue(self.manager.validate_csrf(session, identity["csrf_token"]))
        self.assertFalse(self.manager.validate_csrf(session, "wrong-token"))

    def test_wrong_username_or_password_is_rejected(self):
        for username, password in (
            ("other", self.password),
            ("operator", "wrong-password"),
        ):
            with self.subTest(username=username), self.assertRaises(AuthenticationError):
                self.manager.authenticate(username, password)

    def test_session_uses_sliding_idle_expiry(self):
        token, _identity = self.manager.authenticate("operator", self.password)
        self.now[0] += 59
        self.assertIsNotNone(self.manager.get_session(token))
        self.now[0] += 59
        self.assertIsNotNone(self.manager.get_session(token))
        self.now[0] += 61
        self.assertIsNone(self.manager.get_session(token))

    def test_revoke_invalidates_session(self):
        token, _identity = self.manager.authenticate("operator", self.password)
        self.manager.revoke(token)
        self.assertIsNone(self.manager.get_session(token))

    def test_session_capacity_is_bounded(self):
        first, _ = self.manager.authenticate("operator", self.password)
        second, _ = self.manager.authenticate("operator", self.password)
        third, _ = self.manager.authenticate("operator", self.password)
        self.assertIsNone(self.manager.get_session(first))
        self.assertIsNotNone(self.manager.get_session(second))
        self.assertIsNotNone(self.manager.get_session(third))


if __name__ == "__main__":
    unittest.main()
