#!/usr/bin/env python3
"""Tests steam_workshop_update.py and steam_guard.py against a stand-in for Steam, without a network connection.

The packages that steam_workshop_update.py gets from pipx or uv are replaced by stand-ins too.

Usage: scripts/release-workflow-tests/test_steam_workshop_update.py
"""

import collections
import contextlib
import gzip
import http.client
import io
import json
import os
import struct
import subprocess
import sys
import tempfile
import types
import unittest
import urllib.parse
import urllib.request
from pathlib import Path
from unittest import mock

SCRIPTS = Path(__file__).resolve().parent.parent

websocket = types.ModuleType("websocket")
websocket.WebSocketException = type("WebSocketException", (Exception,), {})
websocket.ABNF = types.SimpleNamespace(OPCODE_BINARY=2, OPCODE_CLOSE=8)
websocket.create_connection = None
rsa = types.ModuleType("rsa")
rsa.PublicKey = lambda n, e: (n, e)
rsa.encrypt = lambda message, key: b"encrypted"
sys.modules["websocket"] = websocket
sys.modules["rsa"] = rsa
sys.path.insert(0, str(SCRIPTS))

import steam_workshop_update as steam  # noqa: E402
from steam_guard import steam_guard_code  # noqa: E402

ITEM_ID = 123
STEAMID = 76561197960265729
UNEXPECTED = "Error: Unexpected response from Steam"
# A string field that announces 5 bytes and has 2
CUT_OFF = b"\x0a\x05ab"


def packet(emsg, header, body):
    return struct.pack("<II", emsg | steam.PROTO_MASK, len(header)) + header + body


def multi(*packets, compress=False):
    """A packet that contains other packets."""
    payload = b"".join(struct.pack("<I", len(p)) + p for p in packets)
    size = len(payload)
    if compress:
        payload = gzip.compress(payload)
    return packet(steam.EMSG_MULTI, b"", steam.pb_varint(1, size if compress else 0) + steam.pb_bytes(2, payload))


class FakeSteam:
    """A CM server with one Workshop item. `bodies` replaces the response body of a method or of "logon",
    and `wrap` changes the packets that are sent."""

    def __init__(self, tags=(), description="", bodies=None, wrap=lambda p: p, uploads=(), manifest=None):
        self.tags = list(tags)
        self.description = description
        self.uploads = list(uploads)
        self.manifest = manifest
        self.bodies = bodies or {}
        self.wrap = wrap
        self.connections = 0
        self.calls = []
        self.updates = []
        self.queue = collections.deque()

    def connect(self, url, timeout):
        self.connections += 1
        self.queue.clear()
        return self

    def close(self):
        pass

    def recv_data(self):
        return websocket.ABNF.OPCODE_BINARY, self.queue.popleft()

    def send_binary(self, data):
        emsg, header_length = struct.unpack_from("<II", data)
        emsg &= ~steam.PROTO_MASK
        header = steam.pb_decode(data[8 : 8 + header_length])
        body = data[8 + header_length :]
        if emsg == steam.EMSG_CLIENT_LOGON:
            self.calls.append("logon")
            response = self.bodies.get("logon", steam.pb_varint(1, 1))
            response_header = steam.pb_fixed64(1, STEAMID) + steam.pb_varint(2, 7)
            self.queue.append(self.wrap(packet(steam.EMSG_CLIENT_LOG_ON_RESPONSE, response_header, response)))
        elif emsg in (steam.EMSG_SERVICE_METHOD_CALL, steam.EMSG_SERVICE_METHOD_CALL_NON_AUTHED):
            method = steam.pb_text(header, 12).split(".")[1].split("#")[0]
            self.calls.append(method)
            default = getattr(self, method)(body)
            response_header = steam.pb_fixed64(11, steam.pb_first(header, 10)) + steam.pb_varint(13, 1)
            response = self.bodies.get(method, default)
            self.queue.append(self.wrap(packet(steam.EMSG_SERVICE_METHOD_RESPONSE, response_header, response)))

    def GetPasswordRSAPublicKey(self, body):
        return steam.pb_string(1, "ff") + steam.pb_string(2, "10001") + steam.pb_varint(3, 5)

    def BeginAuthSessionViaCredentials(self, body):
        return (
            steam.pb_varint(1, 11)
            + steam.pb_bytes(2, b"request")
            + steam.pb_bytes(4, steam.pb_varint(1, steam.GUARD_NONE))
            + steam.pb_fixed64(5, STEAMID)
        )

    def PollAuthSessionStatus(self, body):
        return steam.pb_string(3, "token")

    def GetDetails(self, body):
        details = (
            steam.pb_varint(1, 1)
            + steam.pb_varint(5, steam.RIMWORLD_APPID)
            + (steam.pb_fixed64(14, self.manifest) if self.manifest else b"")
            + steam.pb_string(16, "Test Mod")
            + steam.pb_string(17, self.description)
            + b"".join(steam.pb_bytes(52, steam.pb_string(1, t)) for t in self.tags)
        )
        return steam.pb_bytes(1, details)

    def GenerateAccessTokenForApp(self, body):
        fields = steam.pb_decode(body)
        assert (steam.pb_text(fields, 1), steam.pb_int(fields, 2)) == ("token", STEAMID)
        return steam.pb_string(1, "access-token")

    def GetChangeHistory(self, body):
        """`uploads` are (time, manifest, change note), oldest first; Steam sends the newest first."""
        fields = steam.pb_decode(body)
        first = steam.pb_int(fields, 3, 0)
        newest_first = self.uploads[::-1]
        return b"".join(
            steam.pb_bytes(1, steam.pb_varint(1, t) + steam.pb_string(2, note) + steam.pb_fixed64(7, manifest))
            for t, manifest, note in newest_first[first : first + steam.pb_int(fields, 4)]
        ) + steam.pb_varint(2, len(newest_first))

    def Update(self, body):
        fields = steam.pb_decode(body)
        self.updates.append(fields)
        self.tags = [t.decode("utf-8") for t in fields.get(6, [])]
        self.description = steam.pb_text(fields, 4, self.description)
        return b""


def server_list():
    return {"response": {"serverlist": [{"type": "websockets", "realm": "steamglobal", "endpoint": "cm.example"}]}}


def public_details(tags=(), description=""):
    details = {
        "result": 1,
        "title": "Test Mod",
        "consumer_app_id": steam.RIMWORLD_APPID,
        "tags": [{"tag": t} for t in tags],
        "description": description,
    }
    return {"response": {"publishedfiledetails": [details]}}


class CutOffDownload(io.BytesIO):
    def read(self, *args):
        raise http.client.IncompleteRead(b"{", 100)


class SteamTestCase(unittest.TestCase):
    def run_script(self, *args, server=None, servers=None, details=None, shared_secret=None, website=None):
        """Runs the script; returns its exit code, stdout and stderr. An exception it doesn't handle is a failure.

        `servers` and `details` are what the Web API answers: a string, a stream, or an object to send as JSON.
        `shared_secret` is the value of STEAM_TFASEED. `website` gets the requests to steamcommunity.com, and returns
        the answer as a string."""

        def urlopen(url, data=None, timeout=None):
            if isinstance(url, urllib.request.Request):
                return io.BytesIO(website(url).encode("utf-8"))
            answer = servers if "GetCMListForConnect" in url else details
            if isinstance(answer, io.BytesIO):
                return answer
            return io.BytesIO((answer if isinstance(answer, str) else json.dumps(answer)).encode("utf-8"))

        servers = server_list() if servers is None else servers
        server = server or FakeSteam()
        out, err = io.StringIO(), io.StringIO()
        env = {"STEAM_USERNAME": "user", "STEAM_PASSWORD": "password"}
        with (
            mock.patch.dict(os.environ, env),
            mock.patch.object(sys, "argv", ["steam_workshop_update.py", str(ITEM_ID), *args]),
            mock.patch("urllib.request.urlopen", urlopen),
            mock.patch.object(websocket, "create_connection", server.connect),
            mock.patch("time.sleep"),
            contextlib.redirect_stdout(out),
            contextlib.redirect_stderr(err),
        ):
            os.environ.pop("GITHUB_ACTIONS", None)
            os.environ.pop("STEAM_TFASEED", None)
            if shared_secret is not None:
                os.environ["STEAM_TFASEED"] = shared_secret
            try:
                code = steam.main()
            except Exception as e:
                self.fail(f"The script raised {type(e).__name__}: {e}")
        return code, out.getvalue(), err.getvalue()


class SteamGuardCode(unittest.TestCase):
    # The secret and the truncated HMAC values are from RFC 4226, appendix D; Steam only writes the value in
    # base 26, lowest digit first, with its own characters.
    SECRET = b"12345678901234567890"
    CODES = {0: "GG5F5", 1: "PV9M4", 2: "B26KJ", 3: "5H85C", 9: "5YCKB"}

    def test_codes(self):
        for counter, code in self.CODES.items():
            with self.subTest(counter=counter):
                self.assertEqual(steam_guard_code(self.SECRET.hex(), counter * 30), code)

    def test_base64_secret(self):
        self.assertEqual(steam_guard_code("MTIzNDU2Nzg5MDEyMzQ1Njc4OTA=\n", 0), self.CODES[0])

    def test_a_code_lasts_30_seconds(self):
        self.assertEqual(steam_guard_code(self.SECRET.hex(), 59.9), self.CODES[1])
        self.assertEqual(steam_guard_code(self.SECRET.hex(), 60), self.CODES[2])


class MalformedSharedSecret(SteamTestCase):
    """The scripts end with one line that names the secret and doesn't show its value."""

    # Hex with a digit too few, base64 without its padding, a character that base64 can't have, and base64 of
    # 3, 0, 19 and 21 bytes
    SECRETS = (
        "a" * 39,
        "MTIzNDU2Nzg5MDEyMzQ1Njc4OTA",
        "é" * 28,
        "abcd",
        "!!!!",
        "MTIzNDU2Nzg5MDEyMzQ1Njc4OQ==",
        "MTIzNDU2Nzg5MDEyMzQ1Njc4OTAx",
    )

    def check(self, code, out, err, secret):
        self.assertEqual(code, 1, err)
        self.assertRegex(err, r"\AError: STEAM_TFASEED must be .*\n\Z")
        self.assertNotIn(secret, out + err)

    def test_printing_a_code(self):
        for secret in self.SECRETS:
            with self.subTest(secret=secret):
                result = subprocess.run(
                    [sys.executable, str(SCRIPTS / "steam_guard.py")],
                    env={**os.environ, "STEAM_TFASEED": secret, "PYTHONUTF8": "1"},
                    capture_output=True,
                    encoding="utf-8",
                    check=False,
                )
                self.assertEqual(result.stdout, "")
                self.check(result.returncode, result.stdout, result.stderr, secret)

    def test_logging_in(self):
        session = (
            steam.pb_varint(1, 11)
            + steam.pb_bytes(2, b"request")
            + steam.pb_bytes(4, steam.pb_varint(1, steam.GUARD_DEVICE_CODE))
            + steam.pb_fixed64(5, STEAMID)
        )
        for secret in self.SECRETS:
            with self.subTest(secret=secret):
                server = FakeSteam(bodies={"BeginAuthSessionViaCredentials": session})
                result = self.run_script("--check-login", server=server, shared_secret=secret)
                self.check(*result, secret)
                self.assertEqual(server.connections, 1, "the script tried again")


class Protobuf(unittest.TestCase):
    def test_documented_encodings(self):
        # From the examples in protobuf's encoding documentation
        self.assertEqual(steam.pb_varint(1, 150), bytes.fromhex("089601"))
        self.assertEqual(steam.pb_string(2, "testing"), bytes.fromhex("120774657374696e67"))

    def test_fixed_size_numbers_are_little_endian(self):
        self.assertEqual(steam.pb_fixed32(1, 1), bytes.fromhex("0d01000000"))
        self.assertEqual(steam.pb_fixed64(1, 1), bytes.fromhex("090100000000000000"))

    def test_decodes_what_it_encodes(self):
        message = (
            steam.pb_varint(1, 0)
            + steam.pb_varint(2, 2**64 - 1)
            + steam.pb_fixed32(3, 2**32 - 1)
            + steam.pb_fixed64(4, STEAMID)
            + steam.pb_string(102, "Größe")
            + steam.pb_bytes(6, b"")
            + steam.pb_bytes(7, b"x" * 300)
        )
        fields = steam.pb_decode(message)
        self.assertEqual(
            fields,
            {
                1: [0],
                2: [2**64 - 1],
                3: [2**32 - 1],
                4: [STEAMID],
                102: ["Größe".encode()],
                6: [b""],
                7: [b"x" * 300],
            },
        )
        self.assertEqual(steam.pb_text(fields, 102), "Größe")

    def test_repeated_and_missing_fields(self):
        fields = steam.pb_decode(steam.pb_string(6, "a") + steam.pb_varint(1, 5) + steam.pb_string(6, "b"))
        self.assertEqual(fields[6], [b"a", b"b"])
        self.assertEqual(steam.pb_first(fields, 6), b"a")
        self.assertEqual(steam.pb_first(fields, 9, 2), 2)
        self.assertEqual(steam.pb_text(fields, 9), "")
        self.assertEqual(steam.pb_decode(b""), {})

    def assert_rejected(self, function, *args):
        try:
            result = function(*args)
        except RuntimeError as e:
            self.assertIn("Unexpected response from Steam", str(e))
        except Exception as e:
            self.fail(f"raised {type(e).__name__}: {e}")
        else:
            self.fail(f"returned {result}")

    def test_a_cut_off_message_is_rejected(self):
        for field in (
            steam.pb_varint(100, 300),
            steam.pb_fixed32(1, 1),
            steam.pb_fixed64(1, 1),
            steam.pb_string(1, "text"),
        ):
            for length in range(1, len(field)):
                with self.subTest(message=field[:length].hex()):
                    self.assert_rejected(steam.pb_decode, field[:length])

    def test_an_unknown_wire_type_is_rejected(self):
        self.assert_rejected(steam.pb_decode, b"\x0b")

    def test_text_that_is_not_text_is_rejected(self):
        self.assert_rejected(steam.pb_text, {1: [b"\xff"]}, 1)
        self.assert_rejected(steam.pb_text, {1: [5]}, 1)


class ComputeTags(unittest.TestCase):
    def test_version_tags_match_the_supported_versions(self):
        self.assertEqual(
            steam.compute_tags(["Mod", "1.4", "1.5", "1.6"], ["1.5", "1.6", "1.7"], [], []),
            ["Mod", "1.5", "1.6", "1.7"],
        )

    def test_without_versions_the_version_tags_stay(self):
        self.assertEqual(steam.compute_tags(["Mod", "1.4"], None, ["New"], []), ["Mod", "1.4", "New"])

    def test_only_whole_version_numbers_count_as_version_tags(self):
        tags = ["v1.4", "1.4.1", "14", "1.4 beta"]
        self.assertEqual(steam.compute_tags(tags, ["1.7"], [], []), [*tags, "1.7"])

    def test_added_and_removed_tags_ignore_case(self):
        self.assertEqual(steam.compute_tags(["Mod", "Old"], None, ["MOD", "new", "New"], ["old"]), ["Mod", "new"])

    def test_remove_wins_over_the_tags_that_are_there(self):
        self.assertEqual(steam.compute_tags(["Mod", "1.6"], ["1.6"], [], ["mod", "missing"]), ["1.6"])


class PlanChanges(unittest.TestCase):
    DETAILS = {"tags": ["Mod", "1.6"], "description": "One\r\nTwo\r\n"}

    def plan(self, versions=None, add=(), remove=(), description=None):
        return steam.plan_changes(self.DETAILS, versions, list(add), list(remove), description)

    def test_nothing_to_change(self):
        self.assertEqual(self.plan(versions=["1.6"], add=["mod"], description="One\nTwo\n\n"), (None, None))

    def test_only_the_tags_change(self):
        self.assertEqual(self.plan(versions=["1.6", "1.7"], description="One\nTwo"), (["Mod", "1.6", "1.7"], None))

    def test_only_the_description_changes(self):
        self.assertEqual(self.plan(versions=["1.6"], description="One\r\nThree\r\n"), (None, "One\nThree"))

    def test_the_description_is_left_alone_unless_given(self):
        self.assertEqual(self.plan(add=["New"]), (["Mod", "1.6", "New"], None))

    def test_an_empty_description_is_a_change(self):
        self.assertEqual(self.plan(description=""), (None, ""))


class Update(SteamTestCase):
    def test_new_tags_and_description_are_sent(self):
        with tempfile.TemporaryDirectory() as folder:
            description = Path(folder, "SteamDescription.txt")
            description.write_text("New\ntext\n", encoding="utf-8")
            about = Path(folder, "About.xml")
            about.write_text(
                "<ModMetaData><supportedVersions><li>1.6</li><li>1.7</li></supportedVersions></ModMetaData>",
                encoding="utf-8",
            )
            server = FakeSteam(tags=["Mod", "1.5", "1.6"], description="Old")
            code, out, err = self.run_script(
                "--versions-from",
                str(about),
                "--description-from",
                str(description),
                server=server,
                details=public_details(server.tags, "Old"),
            )
        self.assertEqual((code, err), (0, ""))
        [update] = server.updates
        self.assertEqual(update[1], [steam.RIMWORLD_APPID])
        self.assertEqual(update[2], [ITEM_ID])
        self.assertEqual(update[4], [b"New\ntext"])
        self.assertEqual(update[6], [b"Mod", b"1.6", b"1.7"])
        self.assertIn("Tags are now: [Mod, 1.6, 1.7]", out)

    def test_a_new_description_keeps_the_tags(self):
        with tempfile.TemporaryDirectory() as folder:
            description = Path(folder, "SteamDescription.txt")
            description.write_text("New", encoding="utf-8")
            server = FakeSteam(tags=["Mod", "1.6"], description="Old")
            code, _, err = self.run_script(
                "--description-from", str(description), server=server, details=public_details(server.tags, "Old")
            )
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(server.tags, ["Mod", "1.6"])
        self.assertEqual(server.description, "New")

    def run_with_description(self, text, *args):
        """Runs the script with a description file; returns the result of run_script and the server."""
        server = FakeSteam(tags=["Mod"], description="Old")
        with tempfile.TemporaryDirectory() as folder:
            description = Path(folder, "SteamDescription.txt")
            description.write_bytes(text.encode("utf-8"))
            result = self.run_script(
                "--description-from", str(description), *args, server=server, details=public_details(["Mod"], "Old")
            )
        return result, server

    def test_a_description_over_the_limit_is_refused_before_the_login(self):
        # é is two bytes
        for mode in ((), ("--dry-run",), ("--check-login",)):
            with self.subTest(mode=mode):
                (code, _, err), server = self.run_with_description("é" * 4000, *mode)
                self.assertEqual(code, 1)
                self.assertRegex(err, r"\AError: .*SteamDescription\.txt is 8000 bytes.*7999.*\n\Z")
                self.assertEqual(server.connections, 0)

    def test_a_description_is_measured_as_it_is_sent(self):
        text = "é" * 3998 + "\n" + "ab"
        (code, _, err), server = self.run_with_description(text.replace("\n", "\r\n") + "\r\n\r\n")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(len(text.encode("utf-8")), 7999)
        self.assertEqual(server.description, text)

    def test_an_item_that_is_up_to_date_needs_no_login(self):
        server = FakeSteam()
        code, out, _ = self.run_script("--add", "mod", server=server, details=public_details(["Mod"]))
        self.assertEqual(code, 0)
        self.assertIn("already up to date", out)
        self.assertEqual(server.connections, 0)

    def test_tags_that_are_missing_after_the_login_stop_the_update(self):
        for change in (("--add", "1.7"), ("--remove", "1.6")):
            with self.subTest(change=change):
                server = FakeSteam()
                code, _, err = self.run_script(*change, server=server, details=public_details(["Mod", "1.6"]))
                self.assertEqual(server.updates, [])
                self.assertEqual(code, 1)
                self.assertTrue(err.startswith("Error: "), err)
                self.assertIn("[Mod, 1.6]", err)
                self.assertEqual(server.connections, 1, "the script tried again")

    def test_an_item_without_tags_gets_its_first(self):
        server = FakeSteam()
        code, _, err = self.run_script("--add", "Mod", server=server, details=public_details())
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(server.tags, ["Mod"])

    def test_a_hidden_item_without_tags_gets_its_first(self):
        hidden = {"response": {"publishedfiledetails": [{"result": 9}]}}
        server = FakeSteam()
        code, _, err = self.run_script("--add", "Mod", server=server, details=hidden)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(server.tags, ["Mod"])

    def test_a_login_check_accepts_an_item_without_tags(self):
        server = FakeSteam()
        code, out, err = self.run_script("--check-login", "--add", "Mod", server=server)
        self.assertEqual((code, err), (0, ""))
        self.assertIn("Would update tags added [Mod]", out)
        self.assertEqual(server.updates, [])

    def test_packets_inside_other_packets_are_read(self):
        for compress in (False, True):
            with self.subTest(compress=compress):
                unrelated = packet(5, b"", b"")
                server = FakeSteam(tags=["Mod"], wrap=lambda p, c=compress: multi(unrelated, p, compress=c))
                code, out, err = self.run_script("--check-login", server=server)
                self.assertEqual((code, err), (0, ""))
                self.assertIn("Tags on 'Test Mod': [Mod]", out)
                self.assertEqual(server.updates, [])


class Revert(SteamTestCase):
    """Reverting from the upload with manifest 13 to the one with manifest 12."""

    UPLOADS = ((100, 11, "v1.0"), (200, 12, "v1.1\nFixes"), (300, 13, "v1.2"))

    def setUp(self):
        self.server = FakeSteam(tags=["Mod", "1.7"], uploads=self.UPLOADS, manifest=13)
        self.requests = []
        self.answer = '{"success":1}'
        self.reverts = True
        self.page = '<div data-userinfo="{&quot;logged_in&quot;:true}"></div>'

    def website(self, request):
        self.requests.append(request)
        if request.data is None:
            return self.page
        form = dict(urllib.parse.parse_qsl(request.data.decode("ascii")))
        if self.reverts:
            [self.server.manifest] = [m for t, m, _ in self.server.uploads if t == int(form["timestamp"])]
        return self.answer

    def revert(self, *args, start=150, end=250):
        period = ("--revert-to-upload-between", str(start), str(end), "--change-note", "Back & forth: é")
        return self.run_script(
            *period, *args, server=self.server, details=public_details(["Mod", "1.7"]), website=self.website
        )

    def test_reverts_to_the_newest_upload_of_the_period(self):
        code, out, err = self.revert(start=100, end=300)
        self.assertEqual((code, err), (0, ""))
        self.assertEqual(self.server.manifest, 12)
        self.assertIn("Reverted 'Test Mod' to the upload of 1970-01-01 00:03:20 UTC (change note: v1.1)", out)
        [request] = self.requests
        self.assertEqual(request.full_url, "https://steamcommunity.com/sharedfiles/ajaxreverttochangelogentry/")
        form = dict(urllib.parse.parse_qsl(request.data.decode("ascii")))
        cookies = dict(c.split("=", 1) for c in request.unredirected_hdrs["Cookie"].split("; "))
        self.assertEqual(cookies["steamLoginSecure"], f"{STEAMID}%7C%7Caccess-token")
        self.assertEqual(
            form,
            {
                "sessionid": cookies["sessionid"],
                "id": str(ITEM_ID),
                "timestamp": "200",
                "change_description": "Back & forth: é",
            },
        )

    def test_an_upload_is_described_by_the_first_line_that_says_something(self):
        section = "[h3]Changed[/h3]\n\n[list]\n[*]Faster [b]work[/b] [thing].\n[*]More.\n[/list]"
        for note, description in (
            (f"[h2]v1.1.0[/h2]\n\n{section}", "change note: v1.1.0"),
            (section, "change note: Faster work [thing]."),
            ("[h3]Changed[/h3]", "change note: Changed"),
            ("[b]" + "a" * 101 + "[/b]", "change note: " + "a" * 100),
            ("[list]\n[/list]", "without a change note"),
            ("", "without a change note"),
        ):
            with self.subTest(note=note):
                self.server.uploads = ((100, 11, "v1.0"), (200, 12, note), (300, 13, "v1.2"))
                _, out, _ = self.revert("--check-login")
                self.assertIn(f"to the upload of 1970-01-01 00:03:20 UTC ({description}).", out)

    def test_the_login_is_not_shown_or_sent_along_on_a_redirect(self):
        _, out, err = self.revert()
        self.assertNotIn("access-token", out + err)
        self.assertNotIn("Cookie", self.requests[0].headers)

    def test_the_start_is_in_the_period_and_the_end_is_not(self):
        self.revert(start=200, end=300)
        self.assertEqual(self.server.manifest, 12)

    def test_an_upload_on_a_later_page_of_the_history(self):
        later = tuple((1000 + i, 1000 + i, "") for i in range(steam.HISTORY_PAGE * 2))
        self.server.uploads += later
        self.assertEqual(self.revert()[0], 0)
        self.assertEqual(self.server.manifest, 12)

    def test_tags_are_restored_after_the_revert(self):
        code, _, err = self.revert("--remove", "1.7", "--add", "1.6")
        self.assertEqual((code, err), (0, ""))
        self.assertEqual((self.server.manifest, self.server.tags), (12, ["Mod", "1.6"]))

    def test_running_again_only_does_the_rest(self):
        self.server.manifest = 12
        code, out, _ = self.revert("--add", "1.6")
        self.assertEqual(code, 0)
        self.assertIn("already has the files", out)
        self.assertEqual(self.requests, [])
        self.assertEqual(self.server.tags, ["Mod", "1.7", "1.6"])

    def test_a_period_without_an_upload_changes_nothing(self):
        code, _, err = self.revert("--add", "1.6", start=201, end=300)
        self.assertEqual(code, 1)
        self.assertIn("no upload from the given period", err)
        self.assertEqual((self.requests, self.server.updates), ([], []))

    def test_a_refused_revert_stops_the_rest(self):
        self.reverts = False
        for answer, message in (
            ('{"success":15}', "EResult 15"),
            ("<html>Sign in</html>", "Unexpected response from Steam"),
            ("{}", "Unexpected response from Steam"),
            ('{"success":1}', "still has the same files"),
        ):
            with self.subTest(answer=answer):
                self.answer = answer
                code, _, err = self.revert("--add", "1.6")
                self.assertEqual(code, 1)
                self.assertIn(message, err)
                self.assertEqual(self.server.updates, [])

    def test_a_check_changes_nothing(self):
        for button, message in (
            ("", "has no button"),
            (f"RevertWorkshopFile( '{ITEM_ID}', 200, 'x' )", "offers to revert"),
        ):
            with self.subTest(message):
                self.requests.clear()
                self.page += button
                code, out, err = self.revert("--check-login", "--add", "1.6")
                self.assertEqual((code, err), (0, ""))
                self.assertIn("Would revert 'Test Mod' to the upload of 1970-01-01 00:03:20", out)
                self.assertIn(message, out)
                self.assertEqual([r.data for r in self.requests], [None])
                self.assertEqual((self.server.manifest, self.server.updates), (13, []))

    def test_a_check_notices_that_the_website_refuses_the_login(self):
        self.page = '<div data-userinfo="{&quot;logged_in&quot;:false}"></div>'
        code, _, err = self.revert("--check-login")
        self.assertEqual(code, 1)
        self.assertIn("didn't accept the login", err)

    def test_options_that_do_not_fit_together(self):
        period = ("--revert-to-upload-between", "1", "2")
        for args in (period, ("--change-note", "x", "--add", "Mod"), (*period, "--change-note", "x", "--dry-run")):
            with self.subTest(args=args), self.assertRaises(SystemExit):
                self.run_script(*args)


class MalformedResponses(SteamTestCase):
    """A response that can't be read ends the script with a traceback and a line that says so."""

    METHODS = {
        "GetPasswordRSAPublicKey": "Authentication.GetPasswordRSAPublicKey#1",
        "BeginAuthSessionViaCredentials": "Authentication.BeginAuthSessionViaCredentials#1",
        "PollAuthSessionStatus": "Authentication.PollAuthSessionStatus#1",
        "logon": "ClientLogon",
        "GetDetails": "PublishedFile.GetDetails#1",
    }

    def check(self, result, method=None):
        code, _, err = result
        self.assertEqual(code, 1)
        last_line = err.splitlines()[-1]
        self.assertTrue(last_line.startswith(UNEXPECTED), err)
        self.assertTrue(err.startswith("Traceback (most recent call last):"), err)
        if method:
            self.assertIn(f"(during {self.METHODS[method]})", last_line)

    def test_item_details_from_the_web_api(self):
        incomplete = {"response": {"publishedfiledetails": [{"result": 1, "tags": [{"name": "Mod"}]}]}}
        empty = {"response": {"publishedfiledetails": []}}
        for details in ("<html>Down for maintenance</html>", "", {}, [], {"response": {}}, empty, incomplete):
            with self.subTest(details=details):
                self.check(self.run_script("--add", "New", "--dry-run", details=details))

    def test_server_list(self):
        no_endpoint = {"response": {"serverlist": [{"type": "websockets", "realm": "steamglobal"}]}}
        for servers in ("<html></html>", {}, {"response": {}}, {"response": {"serverlist": ["cm"]}}, no_endpoint):
            with self.subTest(servers=servers):
                self.check(self.run_script("--check-login", servers=servers))

    def test_a_download_that_is_cut_off(self):
        code, _, err = self.run_script("--add", "New", "--dry-run", details=CutOffDownload())
        self.assertEqual(code, 1)
        self.assertTrue(err.startswith("Error: "), err)

    def check_connection(self, server, method):
        result = self.run_script("--check-login", server=server)
        self.check(result, method)
        self.assertEqual(server.connections, 1, "the script tried again")
        return result

    def test_cut_off_bodies(self):
        for method in self.METHODS:
            with self.subTest(method=method):
                self.check_connection(FakeSteam(bodies={method: CUT_OFF}), method)

    def test_missing_login_fields(self):
        for method in ("GetPasswordRSAPublicKey", "BeginAuthSessionViaCredentials"):
            with self.subTest(method=method):
                self.check_connection(FakeSteam(bodies={method: b""}), method)

    def test_malformed_login_status(self):
        for name, body in {
            "token is a number": steam.pb_varint(3, 5),
            "client id is a text": steam.pb_string(1, "text"),
        }.items():
            with self.subTest(name):
                method = "PollAuthSessionStatus"
                self.check_connection(FakeSteam(bodies={method: body}), method)

    def test_the_login_token_is_not_shown(self):
        method = "PollAuthSessionStatus"
        for name, body in {
            "cut off after it": steam.pb_string(3, "secret-token") + CUT_OFF,
            "in the wrong field": steam.pb_string(1, "secret-token"),
            "not a text": steam.pb_bytes(3, b"secret-token\xff"),
        }.items():
            with self.subTest(name):
                _, out, err = self.check_connection(FakeSteam(bodies={method: body}), method)
                self.assertNotIn("secret-token", out + err)

    def test_malformed_item_details(self):
        for name, details in {
            "cut off": CUT_OFF,
            "title is a number": steam.pb_varint(1, 1) + steam.pb_varint(16, 5),
            "tag is a number": steam.pb_varint(1, 1) + steam.pb_varint(52, 5),
        }.items():
            with self.subTest(name):
                self.check_connection(FakeSteam(bodies={"GetDetails": steam.pb_bytes(1, details)}), "GetDetails")

    def test_malformed_packets(self):
        def compressed(payload):
            return packet(steam.EMSG_MULTI, b"", steam.pb_varint(1, 100) + steam.pb_bytes(2, payload))

        whole = gzip.compress(b"x" * 100)
        for name, wrap in {
            "no header length": lambda p: p[:4],
            "header is cut off": lambda p: struct.pack("<II", steam.EMSG_SERVICE_METHOD_RESPONSE | steam.PROTO_MASK, 99),
            "packet inside is cut off": lambda p: packet(
                steam.EMSG_MULTI, b"", steam.pb_bytes(2, struct.pack("<I", len(p) + 1) + p)
            ),
            "not gzip": lambda p: compressed(b"text"),
            "gzip is cut off": lambda p: compressed(whole[:-10]),
            "gzip is damaged": lambda p: compressed(whole[:10] + b"\xff" * 10),
        }.items():
            with self.subTest(name):
                self.check_connection(FakeSteam(wrap=wrap), "GetPasswordRSAPublicKey")

    def test_a_stored_session_is_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            session = Path(folder, "session.json")
            stored = json.dumps({"account": "user", "steamid": STEAMID, "refresh_token": "stored"})
            session.write_text(stored, encoding="utf-8")
            server = FakeSteam(bodies={"logon": CUT_OFF})
            result = self.run_script("--check-login", "--session-file", str(session), server=server)
            self.check(result, "logon")
            self.assertEqual(server.calls, ["logon"])
            self.assertEqual(session.read_text(encoding="utf-8"), stored)


if __name__ == "__main__":
    unittest.main()
