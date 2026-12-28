#!/bin/bash
# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
# OpenSSL für Android mit den beiden Korrekturen (Bauwerkzeug, läuft in WSL oder Linux; Aufruf macht openssl_eigen_bauen.py android).
# Rezept wie beeware/cpython-android-source-deps (openssl/build.sh und android-env.sh, Tag openssl-3.5.10-0): gleiche Patches, gleiche
# Einstellungen, gleiches Archiv (lib/ und include/ im Archiv). Dazu die zwei Korrektur-Commits von OpenSSL (ohne CHANGES.md, das nur Text ist).
# Aufruf: openssl_android_bauen.sh <Eingaben> <Arbeitsordner> <Host>
#   Eingaben: Ordner mit openssl-<v>.tar.gz, android-env.sh, den Patches des Rezepts und den Korrektur-Patches (Namen in PATCHES)
#   Arbeitsordner: neuer, leerer Ordner (Linux-Dateisystem, nicht /mnt)  Host: aarch64-linux-android oder x86_64-linux-android
#   ANDROID_HOME: Ordner mit ndk/27.2.12479018 (NDK r27c), wie android-env.sh es erwartet
set -eu

eingaben=$(realpath "${1:?Eingaben}")
arbeit=${2:?Arbeitsordner}
export HOST=${3:?Host}
: "${ANDROID_HOME:?ANDROID_HOME fehlt}"
version=${OPENSSL_VERSION:-3.5.10}
rezept_patches="at_secure.patch configuration.patch soname-3.patch"           # in dieser Reihenfolge wie im Rezept
korrektur_patches="${OPENSSL_KORREKTUREN-}"        # Dateinamen der Korrektur-Patches, durch Leerzeichen getrennt; leer = Vergleichsbau ohne Korrekturen

[ -z "$(ls -A "$arbeit" 2>/dev/null)" ] || { echo "Arbeitsordner $arbeit ist nicht leer" >&2; exit 2; }
mkdir -p "$arbeit"
. "$eingaben/android-env.sh"

cd "$arbeit"
tar -xf "$eingaben/openssl-$version.tar.gz"
cd "openssl-$version"
for p in $rezept_patches; do patch -p1 -i "$eingaben/$p"; done
for p in $korrektur_patches; do git -c core.autocrlf=false apply --exclude=CHANGES.md "$eingaben/$p"; done

CFLAGS+=" -O2"                      # CFLAGS ersetzt die Vorgaben von OpenSSL, wie im Rezept
export LDLIBS="-latomic"
if [[ $HOST =~ '64' ]]; then bits=64; else bits=32; fi
./Configure "android-python$bits" shared
make -j "$CPU_COUNT"

prefix="$arbeit/prefix"
mkdir "$prefix"
make install_sw DESTDIR="$prefix"
mv "$prefix"/usr/local/* "$prefix"
rm -r "$prefix/usr"
archiv="$arbeit/openssl-$version-$HOST.tar.gz"
(cd "$prefix" && tar -czf "$archiv" *)         # alles unter prefix, wie das Rezept
sha256sum "$archiv"
