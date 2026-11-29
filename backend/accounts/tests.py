from rest_framework.test import APITestCase


class AuthTest(APITestCase):
    def test_register_login_me_logout(self):
        r = self.client.post("/api/auth/register/", {"username": "carol", "email": "c@example.com",
                                                     "password": "a-Very-g00d-pass"})
        self.assertEqual(r.status_code, 201, r.data)
        self.assertIn("token", r.data)

        r = self.client.post("/api/auth/login/", {"username": "c@example.com", "password": "a-Very-g00d-pass"})
        self.assertEqual(r.status_code, 200, r.data)
        token = r.data["token"]

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/auth/me/").data["username"], "carol")
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)

    def test_rejects_weak_password_and_bad_login(self):
        r = self.client.post("/api/auth/register/", {"username": "dave", "email": "d@example.com", "password": "123"})
        self.assertEqual(r.status_code, 400)
        r = self.client.post("/api/auth/login/", {"username": "nobody", "password": "x"})
        self.assertEqual(r.status_code, 400)
