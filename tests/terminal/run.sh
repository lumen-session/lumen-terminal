#!/bin/bash
# lumen-terminal on Xvfb: it runs commands in the folder asked, its window has its own class, it closes when the
# command ends, a second call opens a window of the same program, and the colours are the theme's.
#
#   tests/terminal/run.sh PREFIX
set -u
PREFIX=${1:-/usr/local}
if [ -z "${TERMINAL_TEST_BUS:-}" ]; then TERMINAL_TEST_BUS=1 exec dbus-run-session -- "$0" "$@"; fi
WORK=$(mktemp -d)
trap 'kill $(jobs -p) 2>/dev/null; wait 2>/dev/null; rm -rf "$WORK"' EXIT
export HOME=$WORK/home XDG_CONFIG_HOME=$WORK/home/.config DISPLAY=${DISP:-:93} NO_AT_BRIDGE=1 PATH=$PREFIX/bin:$PATH
export LUMEN_TEST=1 SHELL=/bin/sh LANGUAGE=en FIRST_ONLY=first
mkdir -p "$HOME" "$WORK/dir with space"
n=0 fails=0
ok() { n=$((n + 1)); if [ "$1" = 0 ]; then echo "ok $n - $2"; else fails=$((fails + 1)); echo "not ok $n - $2"; fi; }
until_() { local i; for i in $(seq 80); do "$@" && return 0; sleep 0.1; done; return 1; }
Xvfb "$DISPLAY" -screen 0 1000x700x24 -nolisten tcp >/dev/null 2>&1 &
for i in $(seq 50); do xprop -root >/dev/null 2>&1 && break; sleep 0.1; done
wins() { xdotool search --onlyvisible --classname '^lumen-terminal$' 2>/dev/null | wc -l; }

lumen-terminal --working-directory "$WORK/dir with space" -e sh -c 'pwd >"$1"; printf "%s\n" "$2" >>"$1"; sleep 1' sh "$WORK/out" 'a b "c"' 2>"$WORK/err" &
until_ test -s "$WORK/out"; ok $? "it runs a command"
[ "$(sed -n 1p "$WORK/out")" = "$WORK/dir with space" ]; ok $? "in the folder asked, a space in its name included"
[ "$(sed -n 2p "$WORK/out")" = 'a b "c"' ]; ok $? "with its arguments as they came"
until_ eval '[ "$(wins)" = 1 ]'; ok $? "its window has the class lumen-terminal"
until_ eval '[ "$(wins)" = 0 ]'; ok $? "and closes when the command ends"

lumen-terminal --hold -e true 2>>"$WORK/err" &
sleep 2; [ "$(wins)" = 1 ]; ok $? "--hold keeps it after the command ends"
lumen-terminal --title Hola -e sleep 30 2>>"$WORK/err" &
until_ eval '[ "$(wins)" = 2 ]'; ok $? "a second call opens another window"
# those on this display: the desktop may have its own
mine=$(for p in $(pgrep -f bin/lumen-terminal); do tr '\0' '\n' 2>/dev/null </proc/$p/environ | grep -qx "DISPLAY=$DISPLAY" && echo $p; done | wc -l)
[ "$mine" -ge 1 ] && [ "$mine" -le 2 ]; ok $? "of the one program"
xdotool search --onlyvisible --name '^Hola$' >/dev/null; ok $? "--title sets its title"
W=$(xdotool search --onlyvisible --name '^Hola$' | head -1)
import -window "$W" "$WORK/shot.png" 2>/dev/null
BG=$(PYTHONPATH=$PREFIX/share/lumen-wm python3 -c 'from lumen_theme import theme; print(theme()["bg"][1:].upper())')
M=$(convert "$WORK/shot.png" -crop 100x40+300+300 -format %c histogram:info: 2>/dev/null | sort -rn | head -1 | grep -o '#[0-9A-Fa-f]\{6\}' | cut -c2- | tr a-f A-F)
[ "$M" = "$BG" ]; ok $? "the ground is the theme's ($M)"
xdotool windowactivate --sync "$W" 2>/dev/null; xdotool key ctrl+shift+n
until_ eval '[ "$(wins)" = 3 ]'; ok $? "Ctrl+Shift+N opens a window"
lumen-terminal --bogus 2>"$WORK/bogus"; [ $? = 2 ] && grep -q 'unknown option\|opción desconocida' "$WORK/bogus"; ok $? "an unknown option is refused"
# a new window has the environment of whoever asks for it, not of the one that started the program
FOO=mine env -u FIRST_ONLY lumen-terminal -e sh -c 'printf "%s %s" "$FOO" "${FIRST_ONLY-unset}" >"$1"' sh "$WORK/env" 2>>"$WORK/err"
until_ test -s "$WORK/env"; [ "$(cat "$WORK/env")" = "mine unset" ]; ok $? "a new window has its caller's environment"
sleep 1

# closing: an idle shell goes at once; anything still running is asked about first
named() { xdotool search --onlyvisible --name "^$1\$" 2>/dev/null | head -1; }
open_() { N=$(wins); lumen-terminal --title "$@" 2>>"$WORK/err" & until_ eval '[ "$(wins)" = $((N + 1)) ]'; sleep 1
          xdotool windowfocus --sync "$(named "$1")"; }
close_() { xdotool key ctrl+shift+w; sleep 1.5; }
open_ Idle; close_
[ "$(wins)" = "$N" ]; ok $? "an idle shell closes without asking"
open_ Busy; xdotool type --delay 30 'sleep 60'; xdotool key Return; sleep 0.8; close_
[ -n "$(named Busy)" ] && [ "$(wins)" = $((N + 2)) ]; ok $? "a running job: closing asks first"
xdotool key Return; sleep 0.8
[ -n "$(named Busy)" ] && [ "$(wins)" = $((N + 1)) ]; ok $? "Enter keeps it"
xdotool windowfocus --sync "$(named Busy)"; close_; xdotool key alt+c; sleep 1
[ "$(wins)" = "$N" ]; ok $? "choosing to close closes it"
open_ Back; xdotool type --delay 30 'sleep 61 &'; xdotool key Return; sleep 0.8; close_
[ "$(wins)" = $((N + 2)) ]; ok $? "a background job: closing asks too"
xdotool key alt+c; sleep 1
open_ Cmd -e sleep 62; close_
[ "$(wins)" = $((N + 2)) ]; ok $? "a command still running: closing asks"
xdotool key alt+c; sleep 1
open_ Done --hold -e true; close_
[ "$(wins)" = "$N" ]; ok $? "a command that ended: no question"

# the settings: from the menu of the second button, one window for all, and a change shows in the terminal
prefs() { xdotool search --onlyvisible --name '^Terminal settings$' 2>/dev/null | wc -l; }
open_ Look sleep 30
xdotool mousemove --window "$(named Look)" 200 200 click 3; sleep 0.8; xdotool key Up Return
until_ eval '[ "$(prefs)" = 1 ]'; ok $? "the second button's menu opens the settings"
xdotool windowfocus --sync "$(named Look)"; xdotool key ctrl+comma; sleep 0.8
[ "$(prefs)" = 1 ]; ok $? "and Ctrl+comma, the same window"
xdotool windowfocus --sync "$(named 'Terminal settings')"; xdotool key Escape
until_ eval '[ "$(prefs)" = 0 ]'; ok $? "Escape closes it"
[ -n "$(named Look)" ]; ok $? "and the terminal stays"
PYTHONPATH=$PREFIX/share/lumen-wm python3 -B -W ignore "$(dirname "$0")/look_test.py" >"$WORK/look" 2>&1; ok $? "its look: kept, set and painted"
grep -q '^OK' "$WORK/look" || cat "$WORK/look"
! grep -E 'Traceback|Error|CRITICAL' "$WORK/err"; ok $? "with nothing to complain about"
echo "1..$n"
[ "$fails" = 0 ]
