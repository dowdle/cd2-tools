Name:           cd2cdi
Version:        0.1.0
Release:        1%{?dist}
Summary:        Convert CDs to CDI images for the MiSTer Atari Jaguar core

License:        GPL-3.0-or-later
Source0:        cd2cdi
Source1:        cd2cdi.1
Source2:        cd2cdi.bash-completion
Source3:        LICENSE
Source4:        test_cd2cdi.py
BuildArch:      noarch
BuildRequires:  python3

Requires:       python3
Requires:       cdrdao
Recommends:     bash-completion

%description
cd2cdi reads an audio CD, or converts a CD image with a cue sheet, to a
DiscJuggler .cdi image, as used by the Atari Jaguar core for MiSTer. It can also
examine existing .cdi files.

%prep
%setup -q -c -T
cp -p %{SOURCE3} .

%build

%install
install -Dpm 0755 %{SOURCE0} %{buildroot}%{_bindir}/cd2cdi
install -Dpm 0644 %{SOURCE1} %{buildroot}%{_mandir}/man1/cd2cdi.1
install -Dpm 0644 %{SOURCE2} %{buildroot}%{bash_completions_dir}/cd2cdi

%check
bash -n %{SOURCE2}
mkdir -p t/tests
cp -p %{SOURCE0} t/
cp -p %{SOURCE4} t/tests/
python3 t/tests/test_cd2cdi.py

%files
%license LICENSE
%{_bindir}/cd2cdi
%{_mandir}/man1/cd2cdi.1*
%{bash_completions_dir}/cd2cdi
