# cdi-tools

`cd2cdi` converts an audio CD to a DiscJuggler `.cdi` image with one command. This is the
CD format that the [Atari Jaguar core for MiSTer](https://github.com/MiSTer-devel/Jaguar_MiSTer)
uses for Jaguar CD games, and for music CDs with the Virtual Light Machine.
DiscJuggler and Windows are not needed.

It also converts CD images with a cue sheet, including two-session Jaguar games,
and can examine existing `.cdi` files.

Two more programs, `cd2opus` and `cd2mp3`, rip an audio CD to
[Opus](https://opus-codec.org/) or MP3 files for listening.

## Status

This is an early version:

- The table it writes is identical to that of a game image made by DiscJuggler
  3.5, apart from the file name and three filler bytes per entry.
- A 733 MB game image was unpacked to BIN/CUE and converted back with all track
  data unchanged.
- That original image works on a MiSTer.
- **Not yet tested:** a real CD drive (all programs), and loading an image made
  by `cd2cdi` on a MiSTer.
- **Not yet supported:** reading Jaguar game CDs from a drive.

## Install on Fedora

```bash
sudo dnf install rpm-build
./build.sh
sudo dnf install ./rpms/cdi-tools-*.noarch.rpm
```

`./cd2cdi` also works from the source directory. It needs Python 3, and `cdrdao`
to read discs. `cd2opus` also needs `opusenc` from `opus-tools`, and
`cd2mp3` needs `lame`; both need the other programs in the same directory.

## Use

```bash
cd2cdi -n My_Album -o ~/cdi        # the audio CD in /dev/sr0
cd2cdi -i album.cue -o ~/cdi       # a CD image (.cue with .bin or .wav files)
cd2cdi --check game.cdi            # examine a .cdi file
```

See `man cd2cdi` for all options and troubleshooting.

### Opus and MP3 files

```bash
cd2opus -A "Some Artist" -a "Some Album" -o ~/Music    # the CD in /dev/sr0
cd2opus -m -o ~/Music                                  # look up titles and cover
cd2opus -i album.cdi -b 128 -o ~/Music                 # from an image
cd2mp3 -A "Some Artist" -a "Some Album" -o ~/Music     # MP3 instead
```

This makes a directory `Some Artist - Some Album` with one file for each track, at
about 192 kbit/s unless `-b` says otherwise. The bitrate is variable; for MP3 it is
LAME's nearest quality level (`-V 2`). Track titles come from the disc's CD-TEXT, if
it has any, or from a cue sheet. With `-m` they are looked up at
[MusicBrainz](https://musicbrainz.org/), which sends it an ID calculated from the
track positions; nothing goes online otherwise. Without titles the files are named
`Track 01.opus` and so on.

The directory also gets a playlist (`.m3u8`). With `-m`, the front cover comes from
the [Cover Art Archive](https://coverartarchive.org/); `-c front.jpg` uses a picture
of your own. `-m` also adds the genre and the MusicBrainz IDs that media servers use
to the tags. The cover is saved as `cover.jpg` or `cover.png` and embedded in each track.

## The format

There is no published specification. This is what `cd2cdi` relies on, from the
MiSTer core's source and a DiscJuggler image:

- The raw track data comes first, without compression. The last 8 bytes of the
  file are the version (`0x80000006` for 3.5) and the size of the table before
  them.
- The table lists the sessions, and for each track its pregap, length, start and
  sector size.
- The first track of each session has a 150-frame pregap, stored in the file.
  The second session starts 11,400 frames after the end of the first.
- Other gaps are part of the track before them. MiSTer's core does not handle
  long gaps in front of a track.
- Jaguar game data is stored as audio tracks, so a music CD and a game differ
  only in their sessions and contents.

## Tests

```bash
python3 tests/test_cd2cdi.py
python3 tests/test_cd2opus.py
```

DiscJuggler images in `samples/` are used as well, if there are any.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
