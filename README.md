# cd2cdi

Convert an audio CD to a DiscJuggler `.cdi` image with one command. This is the
CD format that the [Atari Jaguar core for MiSTer](https://github.com/MiSTer-devel/Jaguar_MiSTer)
uses for Jaguar CD games, and for music CDs with the Virtual Light Machine.
DiscJuggler and Windows are not needed.

It also converts CD images with a cue sheet, including two-session Jaguar games,
and can examine existing `.cdi` files.

## Status

This is an early version:

- The table it writes is identical to that of a game image made by DiscJuggler
  3.5, apart from the file name and three filler bytes per entry.
- A 733 MB game image was unpacked to BIN/CUE and converted back with all track
  data unchanged.
- **Not yet tested:** a real CD drive, and loading the results on a MiSTer.
- **Not yet supported:** reading Jaguar game CDs from a drive.

## Install on Fedora

```bash
sudo dnf install rpm-build
./build.sh
sudo dnf install ./rpms/cd2cdi-*.noarch.rpm
```

`./cd2cdi` also works from the source directory. It needs Python 3, and `cdrdao`
to read discs.

## Use

```bash
cd2cdi -n My_Album -o ~/cdi        # the audio CD in /dev/sr0
cd2cdi -i album.cue -o ~/cdi       # a CD image (.cue with .bin or .wav files)
cd2cdi --check game.cdi            # examine a .cdi file
```

See `man cd2cdi` for all options and troubleshooting.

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
```

DiscJuggler images in `samples/` are used as well, if there are any.

## License

GPL-3.0-or-later. See [LICENSE](LICENSE).
