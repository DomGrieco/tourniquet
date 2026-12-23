#!/bin/sh
# Tourniquet may use the terminal, files, the environment and the clock, nothing else. Two copies each try one more
# thing here, and the compiler has to refuse both. Run: sh test/powers.sh (BLOOD names another blood program)
set -u
here=$(cd "$(dirname "$0")/.." && pwd)
blood=${BLOOD:-blood}
T=$(mktemp -d "${TMPDIR:-/tmp}/tourniquet-powers.XXXXXX") || exit 1
trap 'rm -rf "$T"' EXIT

# try <name> <service> <statement>
try() {
  mkdir "$T/$1" && cp -R "$here/src" "$here/package.blood" "$here/package.lock" "$T/$1/"
  [ -d "$here/.blood" ] && cp -R "$here/.blood" "$T/$1/"
  awk -v service="$2" -v line="$3" '
    /^pub fn main\(\)/ { sub(/std\.sys\.Clock \} \{/, "std.sys.Clock, " service " } {"); print; print "    " line; next }
    { print }' "$here/src/main.blood" > "$T/$1/src/main.blood"
  if (cd "$T/$1" && "$blood" build tourniquet.main -o ./tourniquet) > "$T/$1/log" 2>&1; then
    echo "$1: it was built, and that is wrong"
    return 1
  fi
  # Refused for the right reason, not because of a typing mistake in this test.
  if grep -qF "package does not declare capability" "$T/$1/log"; then echo "$1: refused"; else
    echo "$1: refused for another reason"
    cat "$T/$1/log"
    return 1
  fi
}

try programs std.sys.Process 'let _ = std.sys.Process.pid()' & a=$!
try network std.sys.Net 'let _ = try { .Some(std.sys.Net.socket(std.sys.IpFamily.V4, std.sys.SockKind.Stream)?) } catch { _ => .None }' & b=$!
bad=0
for one in $a $b; do wait "$one" || bad=1; done
exit $bad
