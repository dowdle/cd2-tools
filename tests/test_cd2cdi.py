#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for cd2cdi, using made-up audio. Run: python3 tests/test_cd2cdi.py

If samples/ has a CDI made by DiscJuggler itself, its table is rebuilt too.
"""
import glob
import importlib.machinery
import importlib.util
import os
import random
import struct
import subprocess
import sys
import tempfile
import unittest
import wave

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TOOL = os.path.join(TOP, "cd2cdi")
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("cd2cdi", TOOL)
cd = importlib.util.module_from_spec(importlib.util.spec_from_loader("cd2cdi", loader))
loader.exec_module(cd)
S = cd.SECTOR


def noise(frames, seed):
    return random.Random(seed).randbytes(frames * S)


class Base(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = tmp.name

    def put(self, name, data):
        path = os.path.join(self.dir, name)
        with open(path, "wb") as f:
            f.write(data if isinstance(data, bytes) else data.encode())
        return path

    def run_tool(self, *args, status=0):
        r = subprocess.run([TOOL, *args], capture_output=True, text=True)
        self.assertEqual(r.returncode, status, r.stdout + r.stderr)
        return r.stdout + r.stderr

    def convert(self, source):
        self.run_tool("-i", source, "-o", self.dir, "-n", "out")
        with open(os.path.join(self.dir, "out.cdi"), "rb") as f:
            version, table, tracks = cd.parse_cdi(f)
            self.assertEqual(cd.problems(table, tracks), [])
            f.seek(0)
            return f.read(table), tracks


class Convert(Base):
    def test_single_bin_with_gaps(self):
        data = noise(1000, 1)
        self.put("a.bin", data)
        cue = self.put("a.cue", 'FILE "a.bin" BINARY\n'
                       "TRACK 01 AUDIO\nINDEX 01 00:00:00\n"
                       "TRACK 02 AUDIO\nINDEX 00 00:04:00\nINDEX 01 00:06:00\n"
                       "TRACK 03 AUDIO\nINDEX 01 00:10:00\n")
        got, t = self.convert(cue)
        self.assertEqual(got, bytes(150 * S) + data)
        self.assertEqual([(x["start"] + x["pregap"], x["length"]) for x in t],
                         [(150, 450), (600, 300), (900, 250)])

    def test_two_sessions(self):
        one, two, three = noise(300, 2), noise(400, 3), noise(500, 4)
        for name, data in (("1.bin", one), ("2.bin", two), ("3.bin", three)):
            self.put(name, data)
        cue = self.put("g.cue", 'REM SESSION 01\nFILE "1.bin" BINARY\nTRACK 01 AUDIO\n'
                       'INDEX 01 00:00:00\nREM SESSION 02\nFILE "2.bin" BINARY\n'
                       'TRACK 02 AUDIO\nINDEX 01 00:00:00\nFILE "3.bin" BINARY\n'
                       "TRACK 03 AUDIO\nINDEX 00 00:00:00\nINDEX 01 00:02:00\n")
        got, t = self.convert(cue)
        gap = bytes(150 * S)
        self.assertEqual(got, gap + one + gap + two + three)
        self.assertEqual([x["session"] for x in t], [1, 2, 2])
        self.assertEqual(t[1]["start"] + t[1]["pregap"], 150 + 300 + 11400)
        self.assertEqual(t[1]["length"], 550)

    def test_pregap_command_and_wav(self):
        path = os.path.join(self.dir, "a.wav")
        data = noise(200, 5)[:-100]                 # not a whole frame
        with wave.open(path, "wb") as w:
            w.setparams((2, 2, 44100, 0, "NONE", ""))
            w.writeframes(data)
        self.put("b.bin", noise(100, 6))
        cue = self.put("w.cue", 'FILE "a.wav" WAVE\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n'
                       'FILE "b.bin" BINARY\nTRACK 02 AUDIO\nPREGAP 00:01:00\n'
                       "INDEX 01 00:00:00\n")
        got, t = self.convert(cue)
        self.assertEqual(got, bytes(150 * S) + data + bytes(100 + 75 * S)
                         + noise(100, 6))
        self.assertEqual(t[0]["length"], 275)

    def test_parallel_reading(self):
        """Interleaved reads of one file must not disturb each other."""
        data = noise(1200, 13)
        path = os.path.join(self.dir, "p.wav")
        with wave.open(path, "wb") as w:
            w.setparams((2, 2, 44100, 0, "NONE", ""))
            w.writeframes(data)
        for name in (self.put("p.bin", data), path):
            source = cd.Source(name)
            one, two = source.read(0, 600), source.read(600, 600)
            pairs = list(zip(one, two))
            self.assertEqual(len(pairs), 2)
            self.assertEqual(b"".join(a for a, _ in pairs), data[:600 * S])
            self.assertEqual(b"".join(b for _, b in pairs), data[600 * S:])

    def test_cdrdao_toc(self):
        data = noise(600, 7)
        self.put("image.bin", cd.swap(data))
        toc = self.put("image.toc", "CD_DA\n\n// Track 1\nTRACK AUDIO\nNO COPY\n"
                       'FILE "image.bin" 0 00:04:00\n\n// Track 2\nTRACK AUDIO\n'
                       'FILE "image.bin" 00:04:00 00:04:00\nSTART 00:01:00\n')
        got, t = self.convert(toc)
        self.assertEqual(got, bytes(150 * S) + data)
        self.assertEqual([x["length"] for x in t], [375, 225])

    def test_hidden_track_before_track_1(self):
        data = noise(900, 8)
        self.put("a.bin", data)
        cue = self.put("a.cue", 'FILE "a.bin" BINARY\nTRACK 01 AUDIO\n'
                       "INDEX 00 00:00:00\nINDEX 01 00:04:00\n")
        got, t = self.convert(cue)
        self.assertEqual(got, data)
        self.assertEqual((t[0]["start"], t[0]["pregap"]), (0, 300))

    def test_refusals(self):
        self.put("a.bin", noise(10, 9))
        for text in ("TRACK 01 MODE1/2048\nINDEX 01 00:00:00\n",
                     "TRACK 01 AUDIO\nINDEX 01 00:01:00\n", "TRACK 01 AUDIO\n", ""):
            cue = self.put("a.cue", 'FILE "a.bin" BINARY\n' + text)
            self.run_tool("-i", cue, "-o", self.dir, status=1)
        self.assertEqual(sorted(os.listdir(self.dir)), ["a.bin", "a.cue"])


class Drive(Base):
    """The disc-reading code, with a stand-in for cdrdao and the drive."""
    def rip(self, kind, sessions, status=0):
        data = noise(600, 12)
        self.put("raw", cd.swap(data))
        self.put("toc", 'CD_DA\nTRACK AUDIO\nFILE "image.bin" 0 00:04:00\n'
                 'TRACK AUDIO\nFILE "image.bin" 00:04:00 00:04:00\nSTART 00:01:00\n')
        fake = self.put("cdrdao", f"""#!/bin/sh
if [ "$1" = disk-info ]; then echo 'Sessions             : {sessions}'; exit; fi
echo "$@" > {self.dir}/args
echo 'Copying audio tracks 1-2: start 00:00:00, length 00:08:00 to "image.bin"...'
cp {self.dir}/raw image.bin; sleep 1; cp {self.dir}/toc image.toc; exit {status}
""")
        os.chmod(fake, 0o755)
        out = os.path.join(self.dir, "o")
        old = os.environ["PATH"], cd.disc_type, sys.argv
        os.environ["PATH"] = self.dir + ":" + old[0]
        cd.disc_type = lambda device: kind
        sys.argv = ["cd2cdi", "-i", "/dev/null", "-o", out, "-F"]
        try:
            code = quietly(cd.main)
        finally:
            os.environ["PATH"], cd.disc_type, sys.argv = old
        return code, os.listdir(out), data

    def test_music(self):
        code, files, data = self.rip("audio", 1)
        self.assertEqual((code, files), (0, ["Audio_CD.cdi"]))
        with open(os.path.join(self.dir, "o", "Audio_CD.cdi"), "rb") as f:
            self.assertEqual(f.read((150 + 600) * S), bytes(150 * S) + data)
        with open(os.path.join(self.dir, "args")) as f:
            self.assertIn("--paranoia-mode 1", f.read())

    def test_game_and_failures_leave_nothing(self):
        for case in (("audio", 2), ("data", 1), ("none", 0), ("audio", 1, 1)):
            code, files, _ = self.rip(*case)
            self.assertEqual((code, files), (1, []), case)


def quietly(function):
    import contextlib
    import io

    class Out(io.StringIO):
        def reconfigure(self, **_):
            pass

    with contextlib.redirect_stdout(Out()), contextlib.redirect_stderr(Out()):
        return function()


class Check(Base):
    def game(self, shift):
        track = bytearray(noise(60, 10))
        at = 20 * S + shift
        track[at:at + 98] = cd.swap(bytes(2) + b"ATRI" * 16 + cd.MAGIC)
        self.put("1.bin", noise(300, 11))
        self.put("2.bin", bytes(track))
        cue = self.put("g.cue", 'FILE "1.bin" BINARY\nTRACK 01 AUDIO\nINDEX 01 00:00:00\n'
                       'REM SESSION 02\nFILE "2.bin" BINARY\nTRACK 02 AUDIO\n'
                       "INDEX 00 00:00:00\nINDEX 01 00:00:20\n")
        self.convert(cue)
        return self.run_tool("--check", os.path.join(self.dir, "out.cdi"))

    def test_atari_header(self):
        self.assertIn("in its usual place", self.game(0))
        os.unlink(os.path.join(self.dir, "out.cdi"))
        self.assertIn("1508 bytes before", self.game(-1508))

    def test_damaged(self):
        self.game(0)
        with open(os.path.join(self.dir, "out.cdi"), "rb") as f:
            data = f.read()
        self.run_tool("--check", self.put("cut.cdi", data[:-100]), status=1)
        self.run_tool("--check", self.put("short.cdi", data[S:]), status=1)

    def test_against_discjuggler(self):
        """Rebuild the table of real images and compare every byte."""
        done = 0
        for path in glob.glob(os.path.join(glob.escape(TOP), "samples", "*.cdi")):
            with open(path, "rb") as f:
                version, table, parsed = cd.parse_cdi(f)
                f.seek(table)
                real = bytearray(f.read())
            if version != "3.5":
                continue
            tracks = []
            for p in parsed:
                t = cd.Track(p["session"], p["mode"])
                t.start, t.pregap = p["start"], p["pregap"]
                t.parts = [(None, 0, p["total"])]
                tracks.append(t)
            name = real[0x21:0x21 + real[0x20]].decode()
            # Three bytes after each mark look like a leftover memory address.
            at = -1
            while (at := real.find(cd.MARK, at + 1)) >= 0:
                real[at + 20:at + 23] = bytes(3)
            self.assertEqual(cd.descriptor(tracks, name), bytes(real), path)
            done += 1
        if not done:
            self.skipTest("no DiscJuggler image in samples/")


if __name__ == "__main__":
    unittest.main()
