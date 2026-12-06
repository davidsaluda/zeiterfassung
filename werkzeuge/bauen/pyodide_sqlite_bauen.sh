#!/usr/bin/env bash
# Zeiterfassung. © 2026 David Saluda. Lizenz: PolyForm Noncommercial 1.0.0 (siehe LICENSE). Erstellt mit Unterstützung von KI (Claude, Anthropic).
# Baut den Pyodide-Kern 314.0.8 aus den offiziellen Quellen neu, mit SQLite 3.54.1 statt 3.39.0 (Patch pyodide_sqlite.patch daneben).
# Warum: Das offizielle Pyodide 314.0.8 bringt SQLite 3.39.0 von 2022 mit; eine neuere Fassung gibt es nur über einen eigenen Bau.
# Läuft in einer eigenen WSL-Distro (Ubuntu 24.04) als root und baut im Linux-Dateisystem der Distro (über /mnt/... wäre es sehr langsam).
#
#   wsl -d pyodide-bau -u root -- bash /mnt/<pfad>/werkzeuge/bauen/pyodide_sqlite_bauen.sh /mnt/<laufwerk>/<arbeitsordner>
#
# Voraussetzung in der Distro (apt): build-essential cmake ccache pkg-config autoconf automake libtool git wget bzip2 xz-utils patch
# zlib1g-dev libssl-dev libffi-dev libsqlite3-dev libbz2-dev liblzma-dev libreadline-dev libncurses-dev uuid-dev.
# Ergebnis: <Ziel>/ARCHIV mit pyodide.mjs, pyodide.asm.mjs, pyodide.asm.wasm, python_stdlib.zip; die SHA-256 gehört nach web_bauen.EIGENER_KERN.
# Last: höchstens KERNE Kerne und nice, damit der Rechner bedienbar bleibt.
set -euo pipefail

PYODIDE_TAG=314.0.8
PYODIDE_COMMIT=f37a18559ae11c5f371beb1c9462a13a663fc461          # der Tag 314.0.8 auf github.com/pyodide/pyodide
PYTHON_VERSION=3.14.2                                             # Pyodide 314 baut mit genau dieser Python-Fassung (Makefile.envs)
PYTHON_SHA256=c609e078adab90e2c6bacb6afafacd5eaf60cd94cf670f1e159565725fcd448d
SQLITE_VERSION=3.54.1
KERNE=4
ARCHIV=pyodide-core-${PYODIDE_TAG}-sqlite-${SQLITE_VERSION}.tar.bz2
KERN_DATEIEN=(pyodide.mjs pyodide.asm.mjs pyodide.asm.wasm python_stdlib.zip)

ZIEL=${1:?Zielordner fuer das Archiv fehlt}
ARBEIT=${ARBEIT:-/root/bau}
HIER=$(cd -- "$(dirname "${BASH_SOURCE[0]}")" && pwd)
PYTHON_ORT=/opt/python${PYTHON_VERSION}
export PYODIDE_JOBS=$KERNE EMCC_CORES=$KERNE EMSDK_NUM_CORES=$KERNE MAKEFLAGS=-j$KERNE
# WSL hängt die Windows-Pfade an: Ohne Emscripten-Node griffe npm sonst zum npm von Windows (schreibt über \\wsl.localhost und scheitert).
PATH=$(printf '%s' "$PATH" | tr ':' '\n' | grep -v '^/mnt/' | paste -sd: -)

# Python 3.14.2 für den Bau-Rechner aus den Quellen von python.org, gegen die Summe aus Pyodides Makefile.envs geprüft.
host_python() {
  if [ -x "$PYTHON_ORT/bin/python3.14" ]; then return; fi
  mkdir -p "$ARBEIT/quellen" && cd "$ARBEIT/quellen"
  wget -q -O "Python-$PYTHON_VERSION.tgz" "https://www.python.org/ftp/python/$PYTHON_VERSION/Python-$PYTHON_VERSION.tgz"
  echo "$PYTHON_SHA256  Python-$PYTHON_VERSION.tgz" | sha256sum -c -
  rm -rf "Python-$PYTHON_VERSION" && tar -xzf "Python-$PYTHON_VERSION.tgz"
  cd "Python-$PYTHON_VERSION"
  ./configure --prefix="$PYTHON_ORT" >/dev/null
  nice make -j"$KERNE" >/dev/null
  make altinstall >/dev/null
}

# Pyodide am festen Stand holen und den SQLite-Patch einspielen.
quellen() {
  if [ ! -d "$ARBEIT/pyodide/.git" ]; then
    git clone -q --depth 1 --branch "$PYODIDE_TAG" https://github.com/pyodide/pyodide.git "$ARBEIT/pyodide"
  fi
  cd "$ARBEIT/pyodide"
  [ "$(git rev-parse HEAD)" = "$PYODIDE_COMMIT" ] || { echo "Pyodide-Stand stimmt nicht" >&2; exit 1; }
  if ! git diff --quiet -- cpython/Makefile; then return; fi
  patch -p1 < "$HIER/pyodide_sqlite.patch"
}

# Nur den Kern bauen (ohne Pakete): Emscripten, CPython samt SQLite, pyodide.asm.* und die Standardbibliothek.
bauen() {
  cd "$ARBEIT/pyodide"
  [ -d "$ARBEIT/venv" ] || "$PYTHON_ORT/bin/python3.14" -m venv "$ARBEIT/venv"
  export PATH="$ARBEIT/venv/bin:$PATH"
  nice make emsdk/emsdk/.complete                                 # zuerst: npm ci braucht das Node aus Emscripten
  nice make all-but-packages
}

# Die Kern-Dateien als Archiv mit fester Reihenfolge und Zeit ablegen und die Summen zeigen.
packen() {
  cd "$ARBEIT/pyodide/dist"
  sha256sum "${KERN_DATEIEN[@]}"
  mkdir -p "$ZIEL"
  tar --sort=name --mtime=@0 --owner=0 --group=0 --numeric-owner -cjf "$ZIEL/$ARCHIV" "${KERN_DATEIEN[@]}"
  sha256sum "$ZIEL/$ARCHIV"
}

host_python
quellen
bauen
packen
