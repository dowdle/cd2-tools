#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for cd2opus and cd2mp3. Run: python3 tests/test_cd2opus.py

Needs opus-tools and lame.
"""
import array
import math
import os
import subprocess
import sys
import tempfile
import unittest
import wave

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 2352


def tone(hertz, frames):
    a = array.array("h")
    for n in range(frames * 588):
        v = int(9000 * math.sin(2 * math.pi * hertz * n / 44100))
        a.extend((v, v))
    if sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()


class Opus(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name
        # Track 1: 441 Hz with a gap after it; track 2: 882 Hz
        self.put("a.bin", tone(441, 150) + bytes(75 * S) + tone(882, 225))
        self.cue = self.put("a.cue", 'PERFORMER "The Band"\nTITLE "An Album: Live"\n'
                            'FILE "a.bin" BINARY\nTRACK 01 AUDIO\nTITLE "One/Two"\n'
                            "INDEX 01 00:00:00\nTRACK 02 AUDIO\nPERFORMER Guest\n"
                            "INDEX 00 00:02:00\nINDEX 01 00:03:00\n".encode())

    def put(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data)
        return path

    def run_tool(self, tool, *args, status=0):
        r = subprocess.run([os.path.join(TOP, tool), "-o", self.dir, *args],
                           capture_output=True, text=True)
        self.assertEqual(r.returncode, status, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def decode(self, *path):
        r = subprocess.run(["opusdec", "--quiet", "--rate", "48000",
                            os.path.join(self.dir, *path), "-"],
                           capture_output=True, check=True)
        left = array.array("h", r.stdout)[::2]
        middle = left[len(left) // 4:len(left) // 4 + 24000]
        crossings = sum(a < 0 <= b for a, b in zip(middle, middle[1:]))
        return len(left) / 48000, crossings * 2     # seconds, hertz

    def tags(self, *path):
        r = subprocess.run(["opusinfo", os.path.join(self.dir, *path)],
                           capture_output=True, text=True)
        return dict(line.strip().split("=", 1) for line in r.stdout.splitlines()
                    if line.startswith("\t") and "=" in line)

    def check_audio(self, album, one, two):
        for file, length, hertz in ((one, 3, 441), (two, 3, 882)):
            seconds, found = self.decode(album, file)
            self.assertAlmostEqual(seconds, length, delta=0.001)
            self.assertAlmostEqual(found, hertz, delta=4)

    def test_cue(self):
        self.run_tool("cd2opus", "-i", self.cue)
        album = "The Band - An Album_ Live"
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, album))),
                         ["01 - One_Two.opus", "Track 02.opus"])
        self.check_audio(album, "01 - One_Two.opus", "Track 02.opus")
        tags = self.tags(album, "01 - One_Two.opus")
        self.assertEqual((tags["TITLE"], tags["ARTIST"], tags["ALBUM"], tags["TRACKNUMBER"]),
                         ("One/Two", "The Band", "An Album: Live", "1"))
        tags = self.tags(album, "Track 02.opus")
        self.assertEqual((tags["ARTIST"], tags["ALBUMARTIST"]), ("Guest", "The Band"))
        self.run_tool("cd2opus", "-i", self.cue, status=1)
        self.run_tool("cd2opus", "-i", self.cue, "--force")
        self.assertEqual(sorted(os.listdir(self.dir)), [album, "a.bin", "a.cue"])

    def test_cdi(self):
        self.run_tool("cd2cdi", "-i", self.cue, "-n", "disc")
        self.run_tool("cd2opus", "-i", os.path.join(self.dir, "disc.cdi"),
                      "-A", "X", "-a", "Y", "-b", "64")
        self.check_audio("X - Y", "Track 01.opus", "Track 02.opus")

    def test_mp3(self):
        with open(self.cue, encoding="utf-8") as f:
            text = f.read().replace("The Band", "Bj\u00f6rk \u6771")
        self.put("a.cue", text.encode())
        self.run_tool("cd2mp3", "-i", self.cue, "-n", "m")
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "m"))),
                         ["01 - One_Two.mp3", "Track 02.mp3"])
        for file, hertz in (("01 - One_Two.mp3", 441), ("Track 02.mp3", 882)):
            path = os.path.join(self.dir, "m", file)
            wav = os.path.join(self.dir, "x.wav")
            subprocess.run(["lame", "--quiet", "--decode", path, wav], check=True)
            with wave.open(wav) as w:
                self.assertEqual(w.getnframes(), 3 * 44100)     # gapless
                w.setpos(22050)
                left = array.array("h", w.readframes(44100))[::2]
            self.assertAlmostEqual(sum(a < 0 <= b for a, b in zip(left, left[1:])),
                                   hertz, delta=4)
        with open(os.path.join(self.dir, "m", "Track 02.mp3"), "rb") as f:
            data = f.read()
        for text in ("Guest", "Bj\u00f6rk \u6771", "An Album: Live"):
            self.assertIn(text.encode("utf-16-le"), data)
        for frame in (b"TIT2", b"TPE1", b"TPE2", b"TALB", b"TRCK"):
            self.assertIn(frame, data)
        self.run_tool("cd2mp3", "-i", self.cue, "-b", "320", status=2)

    def test_toc_titles(self):
        data = bytearray(tone(441, 150) + tone(882, 225))
        data[::2], data[1::2] = data[1::2], data[::2]       # big-endian
        self.put("image.bin", bytes(data))
        toc = self.put("image.toc", b'CD_DA\nCD_TEXT {\n  LANGUAGE_MAP {\n    0 : 9\n  }\n'
                       b'  LANGUAGE 0 {\n    TITLE "Caf\\351"\n    PERFORMER "P"\n  }\n}\n'
                       b'TRACK AUDIO\nCD_TEXT {\n  LANGUAGE 0 {\n    TITLE "Say \\"A\\""\n  }\n}\n'
                       b'FILE "image.bin" 0 00:02:00\nTRACK AUDIO\n'
                       b'FILE "image.bin" 00:02:00 00:03:00\n')
        self.run_tool("cd2opus", "-i", toc)
        self.assertEqual(self.tags("P - Caf\u00e9", "01 - Say _A_.opus")["TITLE"], 'Say "A"')

    def test_game_and_bad_input_leave_nothing(self):
        game = self.put("g.cue", b'FILE "a.bin" BINARY\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n'
                        b"REM SESSION 02\nTRACK 02 AUDIO\nINDEX 01 00:03:00\n")
        before = sorted(os.listdir(self.dir))
        self.run_tool("cd2opus", "-i", game, status=1)
        self.run_tool("cd2opus", "-i", self.cue, "-b", "9999", status=2)
        self.assertEqual(sorted(os.listdir(self.dir)), before)


if __name__ == "__main__":
    unittest.main()
