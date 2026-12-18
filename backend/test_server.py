import unittest
from io import BytesIO

from PIL import Image

from .server import ROOT, create_app


class StudioApiTest(unittest.TestCase):
    def setUp(self):
        self.client = create_app({"TESTING": True}).test_client()
        result = self.client.post("/api/sessions")
        self.assertEqual(result.status_code, 201)
        self.session = f"/api/sessions/{result.json['id']}"
        self.frame = BytesIO()
        with Image.open(ROOT / "public" / "images" / "studio-preview.jpg") as sample:
            sample.thumbnail((720, 720))
            sample.save(self.frame, format="JPEG")

    def tearDown(self):
        self.client.delete(self.session)

    def test_face_and_hand_landmarks_and_disabled_features(self):
        response = self.client.post(f"{self.session}/track", data=self.frame.getvalue(), content_type="image/jpeg")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.json["face"]), 478)
        self.assertEqual(len(response.json["hands"][0]), 21)
        self.assertEqual(response.headers["Cache-Control"], "no-store")
        disabled = self.client.post(f"{self.session}/track?face=0&hands=0", data=self.frame.getvalue(), content_type="image/jpeg")
        self.assertEqual(disabled.json, {"face": None, "hands": []})

    def test_tracker_follows_movement_and_releases_lost_targets(self):
        target = f"{self.session}/track"

        def detect(frame):
            response = self.client.post(target, data=frame.getvalue(), content_type="image/jpeg")
            self.assertEqual(response.status_code, 200)
            return response.json

        initial = detect(self.frame)
        shifted = BytesIO()
        blank = BytesIO()
        with Image.open(self.frame) as original:
            scene = Image.new("RGB", original.size, (24, 21, 30))
            scene.save(blank, format="JPEG")
            scene.paste(original, (56, 0))
            scene.save(shifted, format="JPEG")
        moved = detect(shifted)
        self.assertGreater(moved["face"][1][0], initial["face"][1][0] + 0.025)
        self.assertGreater(moved["hands"][0][0][0], initial["hands"][0][0][0] + 0.025)
        detect(blank)
        self.assertEqual(detect(blank), {"face": None, "hands": []})

    def test_invalid_inputs_and_closed_session(self):
        target = f"{self.session}/track"
        self.assertEqual(self.client.post(target, data=b"not jpeg").status_code, 415)
        self.assertEqual(self.client.post(target, data=b"not jpeg", content_type="image/jpeg").status_code, 400)
        self.assertEqual(self.client.post(target, data=self.frame.getvalue(), content_type="image/jpeg", headers={"Origin": "https://example.com"}).status_code, 403)
        self.assertEqual(self.client.delete(self.session).status_code, 204)
        self.assertEqual(self.client.post(target, content_type="image/jpeg").status_code, 404)


if __name__ == "__main__":
    unittest.main()