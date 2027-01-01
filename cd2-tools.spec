Name:           cd2-tools
Version:        0.9.0
Release:        1%{?dist}
Summary:        Convert CDs to Opus, MP3, FLAC, or CDI images for MiSTer

License:        GPL-3.0-or-later
Source0:        cd2cdi
Source1:        cd2cdi.1
Source2:        cd2cdi.bash-completion
Source3:        LICENSE
Source4:        test_cd2cdi.py
Source5:        cd2opus
Source6:        cd2opus.1
Source7:        cd2opus.bash-completion
Source8:        test_cd2opus.py
Source9:        cd2mp3.1
Source10:       cd2flac.1
BuildArch:      noarch
BuildRequires:  python3
BuildRequires:  opus-tools
BuildRequires:  lame
BuildRequires:  flac
BuildRequires:  /usr/bin/ffmpeg

Requires:       python3
Requires:       cdrdao
Requires:       opus-tools
Requires:       lame
Requires:       flac
# For cd2cdi with music files only
Recommends:     /usr/bin/ffmpeg
Recommends:     bash-completion
# Earlier names of this package
Provides:       cdi-tools = %{version}-%{release}
Obsoletes:      cdi-tools < 0.7.0
Provides:       cd2cdi = %{version}-%{release}
Obsoletes:      cd2cdi < 0.3.0

%description
cd2cdi reads an audio CD, or converts a CD image with a cue sheet, to a
DiscJuggler .cdi image, as used by the Atari Jaguar core for MiSTer. It can also
examine existing .cdi files, and turn folders of music files into images.

The package also has cd2opus, cd2mp3 and cd2flac, which rip audio CDs to
Opus, MP3 and FLAC files.

%prep
%setup -q -c -T
cp -p %{SOURCE3} .

%build

%install
install -Dpm 0755 %{SOURCE0} %{buildroot}%{_bindir}/cd2cdi
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_mandir}/man1/cd2cdi.1
install -Dpm 0644 %{SOURCE2} %{buildroot}%{bash_completions_dir}/cd2cdi
install -Dpm 0755 %{SOURCE5} %{buildroot}%{_bindir}/cd2opus
install -Dpm 0644 %{SOURCE6} %{buildroot}%{_mandir}/man1/cd2opus.1
install -Dpm 0644 %{SOURCE7} %{buildroot}%{bash_completions_dir}/cd2opus
install -Dpm 0644 %{SOURCE9} %{buildroot}%{_mandir}/man1/cd2mp3.1
install -Dpm 0644 %{SOURCE10} %{buildroot}%{_mandir}/man1/cd2flac.1
ln -s cd2opus %{buildroot}%{_bindir}/cd2flac
ln -s cd2opus %{buildroot}%{bash_completions_dir}/cd2flac
ln -s cd2opus %{buildroot}%{_bindir}/cd2mp3
ln -s cd2opus %{buildroot}%{bash_completions_dir}/cd2mp3

%check
bash -n %{SOURCE2}
bash -n %{SOURCE7}
mkdir -p t/tests
cp -p %{SOURCE0} %{SOURCE5} t/
ln -s cd2opus t/cd2mp3
ln -s cd2opus t/cd2flac
cp -p %{SOURCE4} %{SOURCE8} t/tests/
python3 t/tests/test_cd2cdi.py
python3 t/tests/test_cd2opus.py

%files
%license LICENSE
%{_bindir}/cd2cdi
%{_bindir}/cd2opus
%{_bindir}/cd2mp3
%{_bindir}/cd2flac
%{_mandir}/man1/cd2cdi.1*
%{_mandir}/man1/cd2opus.1*
%{_mandir}/man1/cd2mp3.1*
%{_mandir}/man1/cd2flac.1*
%{bash_completions_dir}/cd2cdi
%{bash_completions_dir}/cd2opus
%{bash_completions_dir}/cd2mp3
%{bash_completions_dir}/cd2flac
