#!/usr/bin/python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests for cd2opus, cd2mp3 and cd2flac. Run: python3 tests/test_cd2opus.py

Needs opus-tools, lame and flac.
"""
import array
import contextlib
import importlib.machinery
import importlib.util
import io
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
import wave
import zlib

TOP = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
S = 2352
sys.dont_write_bytecode = True
loader = importlib.machinery.SourceFileLoader("cd2opus", os.path.join(TOP, "cd2opus"))
rip = importlib.util.module_from_spec(importlib.util.spec_from_loader("cd2opus", loader))
loader.exec_module(rip)


def chunk(kind, data):
    return (len(data).to_bytes(4, "big") + kind + data
            + zlib.crc32(kind + data).to_bytes(4, "big"))


# A PNG of random pixels, over 128 KiB as some covers are
PICTURE = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", bytes([0, 0, 1, 0, 0, 0, 1, 0, 8, 2, 0, 0, 0]))
           + chunk(b"IDAT", zlib.compress(b"".join(b"\0" + os.urandom(768) for _ in range(256))))
           + chunk(b"IEND", b""))


def tone(hertz, frames):
    a = array.array("h")
    for n in range(frames * 588):
        v = int(9000 * math.sin(2 * math.pi * hertz * n / 44100))
        a.extend((v, v))
    if sys.byteorder == "big":
        a.byteswap()
    return a.tobytes()


def split16(data):
    """Split a pair of UTF-16 strings at the null character between them."""
    at = next(n for n in range(0, len(data), 2) if data[n:n + 2] == b"\0\0")
    return data[:at], data[at + 2:]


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
                         ["01 - One_Two.opus", album + " (Opus).m3u8", "Track 02.opus"])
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
                         ["01 - One_Two.mp3", "Track 02.mp3", "m (MP3).m3u8"])
        with open(os.path.join(self.dir, "m", "m (MP3).m3u8"), encoding="utf-8") as f:
            self.assertEqual(f.read(), "#EXTM3U\n"
                             "#EXTINF:3,Bj\u00f6rk \u6771 - One/Two\n01 - One_Two.mp3\n"
                             "#EXTINF:3,Guest - Track 2\nTrack 02.mp3\n")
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

    def test_flac_is_lossless(self):
        noise = os.urandom(400 * S)
        self.put("a.bin", noise)
        self.run_tool("cd2flac", "-i", self.cue, "-n", "f")
        self.assertEqual(sorted(os.listdir(os.path.join(self.dir, "f"))),
                         ["01 - One_Two.flac", "Track 02.flac", "f (FLAC).m3u8"])
        for file, audio in (("01 - One_Two.flac", noise[:225 * S]),
                            ("Track 02.flac", noise[225 * S:])):
            r = subprocess.run(["flac", "-dcs", "--force-raw-format", "--endian=little",
                                "--sign=signed", os.path.join(self.dir, "f", file)],
                               capture_output=True, check=True)
            self.assertEqual(r.stdout, audio)
        r = subprocess.run(["metaflac", "--export-tags-to=-",
                            os.path.join(self.dir, "f", "Track 02.flac")],
                           capture_output=True, text=True, check=True)
        self.assertEqual(r.stdout.splitlines(), [
            "TITLE=Track 2", "ARTIST=Guest", "ALBUM=An Album: Live", "TRACKNUMBER=2",
            "TRACKTOTAL=2", "ALBUMARTIST=The Band"])
        self.run_tool("cd2flac", "-i", self.cue, "-b", "192", status=2)

    def test_formats_share_a_directory(self):
        for tool in ("cd2opus", "cd2mp3", "cd2flac"):
            self.run_tool(tool, "-i", self.cue)
            self.assertIn("already has", self.run_tool(tool, "-i", self.cue, status=1))
        self.assertEqual(len(os.listdir(os.path.join(self.dir, "The Band - An Album_ Live"))), 9)

    def test_several_formats(self):
        self.run_tool("cd2mp3", "-i", self.cue, "-t", "flac,opus,FLAC")
        album = "The Band - An Album_ Live"
        files = sorted(os.listdir(os.path.join(self.dir, album)))
        self.assertEqual(files, [
            "01 - One_Two.flac", "01 - One_Two.opus", album + " (FLAC).m3u8",
            album + " (Opus).m3u8", "Track 02.flac", "Track 02.opus"])
        self.check_audio(album, "01 - One_Two.opus", "Track 02.opus")
        out = self.run_tool("cd2opus", "-i", self.cue, "--formats=all", status=1)
        self.assertIn("already has Opus and FLAC files", out)
        self.run_tool("cd2opus", "-i", self.cue, "--formats=all", "-n", "x", "-b", "128")
        self.assertEqual(len(os.listdir(os.path.join(self.dir, "x"))), 9)
        for bad in (["-t", "ogg"], ["-t", ""], ["-t", "all", "-b", "320"], ["-t", "flac", "-b", "128"]):
            self.run_tool("cd2opus", "-i", self.cue, *bad, status=2)

    def test_finished_rip_is_kept(self):
        """A drive's disc must not be read in vain because of an old directory."""
        self.put("image.bin", bytes(150 * S))
        toc = self.put("image.toc", b'CD_DA\nTRACK AUDIO\nFILE "image.bin" 0 00:02:00\n')
        old = rip.cd.check_disc, rip.cd.rip_cd
        rip.cd.check_disc, rip.cd.rip_cd = lambda device: None, lambda *_: toc
        try:
            for name in ("Audio_CD", "Audio_CD (2)", "Audio_CD (3)"):
                self.look_up(lambda url: b"", "-i", "/dev/null")
                self.assertEqual(sorted(os.listdir(os.path.join(self.dir, name))),
                                 [name + " (Opus).m3u8", "Track 01.opus"])
        finally:
            rip.cd.check_disc, rip.cd.rip_cd = old

    def test_disc_id(self):
        """The example from the documentation of libdiscid"""
        starts = [150, 9700, 25887, 39297, 53795, 63735, 77517, 94877, 107270,
                  123552, 135522, 148422, 161197, 174790, 192022, 205545, 218010,
                  228700, 239590, 255470, 266932, 288750, 303602]
        tracks = []
        for start, end in zip(starts, starts[1:]):
            t = rip.cd.Track(1)
            t.start, t.parts = start, [(None, 0, end - start)]
            tracks.append(t)
        tracks[0].start, tracks[0].pregap = 0, 150
        tracks[0].parts.append((None, 0, 150))
        self.assertEqual(rip.disc_id(tracks), "xUp1F2NkfP8s8jaeFn_Av3jNEI4-")
        extra = rip.cd.Track(2, 1)                      # an enhanced CD
        self.assertEqual(rip.disc_id(tracks + [extra]), "xUp1F2NkfP8s8jaeFn_Av3jNEI4-")

    def pictures(self, *path):
        """Extract the embedded cover and compare it with the one in the directory."""
        r = subprocess.run(["ffmpeg", "-v", "error", "-i", os.path.join(self.dir, *path),
                            "-map", "0:v", "-c", "copy", "-f", "image2pipe", "-"],
                           capture_output=True, check=True)
        with open(os.path.join(self.dir, path[0], "cover.png"), "rb") as f:
            self.assertEqual(f.read(), r.stdout)
        return r.stdout

    @unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
    def test_cover_file(self):
        picture = self.put("My | cover.png", PICTURE)
        for tool, file in (("cd2opus", "Track 02.opus"), ("cd2mp3", "Track 02.mp3"),
                           ("cd2flac", "Track 02.flac")):
            self.run_tool(tool, "-i", self.cue, "-n", tool, "-c", picture)
            self.assertEqual(self.pictures(tool, file), PICTURE)
        self.run_tool("cd2opus", "-i", self.cue, "-n", "x", "-c", self.cue, status=1)
        self.assertFalse(os.path.exists(os.path.join(self.dir, "x")))

    def look_up(self, fetch, *more):
        class Out(io.StringIO):
            def reconfigure(self, **_):
                pass
        old = rip.fetch, sys.argv
        rip.fetch = fetch
        sys.argv = ["cd2opus", "-i", self.cue, "-o", self.dir, "-m", *more]
        try:
            with contextlib.redirect_stdout(Out()), contextlib.redirect_stderr(Out()) as err:
                self.assertEqual(rip.main(), 0, err.getvalue())
            return err.getvalue()
        finally:
            rip.fetch, sys.argv = old

    def test_musicbrainz(self):
        asked = []

        def fetch(url):
            if "coverartarchive" in url:
                asked.append(url.split("/")[-2])
                return PICTURE if "/release/b/" in url else b""
            disc = url.split("/")[-1].split("?")[0]
            tracks = [{"position": n, "title": f"T{n}", "id": f"track{n}",
                       "recording": {"id": f"recording{n}"}, "artist-credit": [
                {"name": "A", "joinphrase": " & ", "artist": {"id": "ida"}},
                {"name": "B", "joinphrase": "", "artist": {"id": "idb"}}]}
                for n in (1, 2)]
            media = [{"position": 1, "discs": [{"id": "other"}], "tracks": []},
                     {"position": 2, "discs": [{"id": disc}], "tracks": tracks}]
            common = {"status": "Official", "artist-credit": [
                {"name": "A", "artist": {"id": "ida"}}],
                      "release-group": {"id": "group", "genres": [
                          {"name": "pop", "count": 2},
                          {"name": "drum'n'bass r&b", "count": 9}]}, "media": media,
                      "cover-art-archive": {"front": True}}
            return json.dumps({"releases": [
                {"id": "c", "title": "Late", "date": "2001", **common},
                {"id": "b", "title": "First", "date": "1999", **common},
                {"id": "d", "title": "First", "date": "1994", **common},
                {"id": "a", "title": "First", "date": "1994-05-01", **common}]})
        self.look_up(fetch)
        self.check_ids_in_mp3(fetch)
        album = "A - First (Disc 2)"
        self.assertEqual(asked[:2], ["a", "b"])
        if shutil.which("ffmpeg"):
            self.assertEqual(self.pictures(album, "01 - T1.opus"), PICTURE)
        self.check_audio(album, "01 - T1.opus", "02 - T2.opus")
        tags = self.tags(album, "02 - T2.opus")
        self.assertEqual([tags[k] for k in ("TITLE", "ARTIST", "ALBUMARTIST", "DATE",
                                            "DISCNUMBER", "DISCTOTAL")],
                         ["T2", "A & B", "A", "1994-05-01", "2", "2"])
        self.assertEqual({k: v for k, v in tags.items() if "MUSICB" in k or k == "GENRE"}, {
            "GENRE": "Drum'n'bass R&B", "MUSICBRAINZ_ALBUMID": "a",
            "MUSICBRAINZ_ALBUMARTISTID": "ida", "MUSICBRAINZ_RELEASEGROUPID": "group",
            "MUSICBRAINZ_ARTISTID": "idb",              # the second of two
            "MUSICBRAINZ_TRACKID": "recording2", "MUSICBRAINZ_RELEASETRACKID": "track2",
            "MUSICBRAINZ_DISCID": tags["MUSICBRAINZ_DISCID"]})

    def check_ids_in_mp3(self, fetch):
        self.look_up(fetch, "-n", "mp3", "-g", "Mine", "-t", "mp3")
        path = os.path.join(self.dir, "mp3", "02 - T2.mp3")
        with open(path, "rb") as f:
            data = f.read()
        size = sum((b & 127) << s for b, s in zip(data[6:10], (21, 14, 7, 0)))
        frames, at = {}, 10
        while at < 10 + size and data[at]:
            length = int.from_bytes(data[at + 4:at + 8], "big")
            frames.setdefault(data[at:at + 4].decode(), []).append(data[at + 10:at + 10 + length])
            at += 10 + length
        self.assertEqual(at, 10 + size)
        self.assertEqual(data[at], 0xFF)                # the audio follows
        self.assertEqual(frames["UFID"], [b"http://musicbrainz.org\0recording2"])
        texts = dict([p.decode("utf-16") for p in split16(f[1:])] for f in frames["TXXX"])
        self.assertEqual(texts["MusicBrainz Album Id"], "a")
        self.assertEqual(texts["MusicBrainz Artist Id"], "ida/idb")
        self.assertEqual(texts["MusicBrainz Release Track Id"], "track2")
        self.assertEqual(frames["TCON"][0][1:].decode("utf-16"), "Mine")
        self.assertEqual(len(frames["APIC"]), 1)
        subprocess.run(["lame", "--quiet", "--decode", path, "/dev/null"], check=True)

    def test_musicbrainz_failures_keep_other_titles(self):
        def offline(url):
            raise OSError("no network")
        for fetch, text in ((offline, "no network"), (lambda url: b"", "does not know"),
                            (lambda url: b'{"releases": [3]}', "failed"),
                            (lambda url: b"<html>", "failed")):
            self.assertIn(text, self.look_up(fetch))
            album = os.path.join(self.dir, "The Band - An Album_ Live")
            self.assertEqual(len(os.listdir(album)), 3)
            shutil.rmtree(album)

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
