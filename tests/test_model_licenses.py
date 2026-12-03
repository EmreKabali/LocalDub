import unittest

import httpx

import model_licenses


class ModelLicenseTests(unittest.TestCase):
    def test_only_explicit_consent_accepts_the_displayed_fingerprint(self):
        requests = []

        def respond(request):
            requests.append(request)
            if request.method == "GET":
                return httpx.Response(200, json={
                    "info": {"license": "test", "source_url": "https://example.com"},
                    "acceptance": {"accepted": False, "fingerprint": "v2:test"},
                })
            return httpx.Response(200, json={})

        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(respond)) as client:
            answers = iter(["evet", "hayır"])
            self.assertEqual(model_licenses.review(client, lambda _: next(answers)), 1)
        self.assertEqual([request.method for request in requests], ["GET", "POST", "GET"])
        self.assertEqual(requests[1].read(), b'{"repo_id":"k2-fsa/OmniVoice","fingerprint":"v2:test","accepted":true}')

    def test_already_accepted_licenses_do_not_prompt(self):
        def respond(request):
            return httpx.Response(200, json={"acceptance": {"accepted": True}})

        with httpx.Client(base_url="http://localhost", transport=httpx.MockTransport(respond)) as client:
            self.assertEqual(model_licenses.review(client, lambda _: self.fail("unexpected prompt")), 0)


if __name__ == "__main__":
    unittest.main()
