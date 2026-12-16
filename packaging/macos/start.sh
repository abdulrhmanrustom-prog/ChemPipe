#!/bin/bash
set -eu
umask 077
resources="$(cd "$(dirname "$0")" && pwd)"
digest="$(cat "$resources/runtime.sha256")"
base="$HOME/Library/Application Support/ChemPipe/runtimes"
prefix="$base/$digest"
mkdir -p "$base"
# Serialize preparation across multiple copies of the same app. A process exit releases the lock.
/usr/bin/perl -MFcntl=:flock -e '
  open(my $lock, ">>", $ARGV[0]) or die $!;
  flock($lock, LOCK_EX) or die $!;
  system("/bin/bash", @ARGV[1..$#ARGV]) == 0 or exit 1;
' "$base/.prepare.lock" "$resources/prepare.sh" "$prefix" "$resources" "$digest"
export PYTHONNOUSERSITE=1
unset PYTHONHOME PYTHONPATH
exec "$prefix/bin/python" -IB "$resources/service.py" "$@"
