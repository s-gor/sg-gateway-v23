from __future__ import annotations

import copy
import unittest

from app.xray.turn_lab import TurnLabError, stage_turn


class TurnLabTests(unittest.TestCase):
    def setUp(self):
        self.config = {
            "outbounds": [
                {"tag": "direct", "protocol": "freedom"},
                {"tag": "another", "protocol": "freedom"},
            ]
        }

    def test_stage_is_opt_in_and_does_not_mutate_original(self):
        before = copy.deepcopy(self.config)
        result = stage_turn(
            self.config, outbound_tag="direct", server="turn.example.com:3478",
            username="user", password="secret",
        )
        self.assertEqual(before, self.config)
        udp = result["outbounds"][0]["streamSettings"]["finalmask"]["udp"]
        self.assertEqual(udp[0]["type"], "turn")
        self.assertEqual(udp[0]["settings"]["servers"][0]["server"], "turn.example.com:3478")
        self.assertNotIn("streamSettings", result["outbounds"][1])

    def test_requires_explicit_server_and_credentials(self):
        for server in ("", "https://example.com:3478", "example.com", "example.com:0", "a:b:c"):
            with self.subTest(server=server), self.assertRaises(TurnLabError):
                stage_turn(self.config, outbound_tag="direct", server=server, username="u", password="p")
        with self.assertRaises(TurnLabError):
            stage_turn(self.config, outbound_tag="direct", server="turn.example.com:3478", username="", password="p")

    def test_ipv6(self):
        result = stage_turn(
            self.config, outbound_tag="direct", server="[2001:db8::1]:3478",
            username="u", password="p",
        )
        self.assertEqual(
            result["outbounds"][0]["streamSettings"]["finalmask"]["udp"][0]["settings"]["servers"][0]["server"],
            "[2001:db8::1]:3478",
        )

    def test_does_not_override_existing_udp_mask(self):
        self.config["outbounds"][0]["streamSettings"] = {
            "finalmask": {"udp": [{"type": "existing", "settings": {}}]}
        }
        with self.assertRaises(TurnLabError):
            stage_turn(
                self.config, outbound_tag="direct", server="turn.example.com:3478",
                username="u", password="p",
            )

    def test_rejects_unknown_or_ambiguous_outbound(self):
        with self.assertRaises(TurnLabError):
            stage_turn(self.config, outbound_tag="missing", server="turn.example.com:3478", username="u", password="p")
        self.config["outbounds"].append({"tag": "direct", "protocol": "freedom"})
        with self.assertRaises(TurnLabError):
            stage_turn(self.config, outbound_tag="direct", server="turn.example.com:3478", username="u", password="p")


if __name__ == "__main__":
    unittest.main()
