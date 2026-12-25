#!/bin/bash
set -eu

usage() {
    echo "Usage: $0 install [--method vni|telex] [--new-style] [--restore-english] | uninstall" >&2
    exit 1
}

if [ "$(uname)" != Darwin ]; then
    echo "This installer requires macOS." >&2
    exit 1
fi

venv="$HOME/.local/share/tkey/venv"
plist="$HOME/Library/LaunchAgents/com.tkey.macos.plist"
domain="gui/$(id -u)"
action="${1:-}"
[ "$#" -gt 0 ] || usage
shift
case "$action" in
    uninstall)
        [ "$#" -eq 0 ] || usage
        if launchctl print "$domain/com.tkey.macos" >/dev/null 2>&1; then
            if ! launchctl bootout "$domain/com.tkey.macos"; then
                echo "Could not unload tkey; keeping the plist and venv." >&2
                exit 1
            fi
        fi
        rm -f "$plist"
        rm -rf "$venv"
        echo "Permission grants remain and can be removed in System Settings."
        exit 0
        ;;
    install) ;;
    *) usage ;;
esac

method=vni
new_style=false
restore_english=false
while [ "$#" -gt 0 ]; do
    case "$1" in
        --method)
            [ "$#" -ge 2 ] || usage
            case "$2" in vni|telex) method="$2" ;; *) usage ;; esac
            shift 2
            ;;
        --new-style) new_style=true; shift ;;
        --restore-english) restore_english=true; shift ;;
        *) usage ;;
    esac
done

repo="$(cd "$(dirname "$0")" && pwd -P)"
python3 -m venv "$venv"
"$venv/bin/python" -m pip install pyobjc-framework-Quartz rumps
if ! (cd "$repo" && "$venv/bin/python" -m tkey.macos --check-permissions); then
    echo "Warning: the permission check ran under the current terminal and may differ from the background agent. Grant Accessibility and Input Monitoring to $venv/bin/python in System Settings. The agent logs \"grant Accessibility and Input Monitoring\" to $HOME/Library/Logs/tkey.log and retries every 30 seconds until granted. Continuing installation." >&2
fi
if launchctl print "$domain/com.tkey.macos" >/dev/null 2>&1; then
    if ! launchctl bootout "$domain/com.tkey.macos"; then
        echo "Could not unload tkey; keeping the existing plist." >&2
        exit 1
    fi
    polls=0
    while launchctl print "$domain/com.tkey.macos" >/dev/null 2>&1; do
        if [ "$polls" -ge 50 ]; then
            echo "Timed out waiting for tkey to unload." >&2
            exit 1
        fi
        sleep 0.2
        polls=$((polls + 1))
    done
fi
prefs_dir="$HOME/Library/Application Support/tkey"
mkdir -p "$prefs_dir"
if command -v python3 >/dev/null 2>&1; then
    (cd "$repo" && python3 -m tkey.macos.prefs "$method" "$new_style")
else
    printf '{"method": "%s", "new_style": %s}\n' "$method" "$new_style" > "$prefs_dir/prefs.json"
fi
mkdir -p "$HOME/Library/LaunchAgents" "$HOME/Library/Logs"
xml() {
    local value="$1"
    value="${value//&/&amp;}"
    value="${value//</&lt;}"
    value="${value//>/&gt;}"
    printf '%s' "$value"
}
{
    printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' '<plist version="1.0"><dict>'
    printf '%s\n' '<key>Label</key><string>com.tkey.macos</string>' '<key>ProgramArguments</key><array>'
    printf '<string>%s/bin/python</string>\n' "$(xml "$venv")"
    printf '<string>-m</string><string>tkey.macos</string><string>--method</string><string>%s</string>\n' "$method"
    if "$new_style"; then printf '%s\n' '<string>--new-style</string>'; fi
    if "$restore_english"; then printf '%s\n' '<string>--restore-english</string>'; fi
    printf '</array><key>WorkingDirectory</key><string>%s</string>\n' "$(xml "$repo")"
    printf '<key>StandardOutPath</key><string>%s</string>\n' "$(xml "$HOME/Library/Logs/tkey.log")"
    printf '<key>StandardErrorPath</key><string>%s</string>\n' "$(xml "$HOME/Library/Logs/tkey.log")"
    printf '%s\n' '<key>ThrottleInterval</key><integer>30</integer>'
    printf '%s\n' '<key>RunAtLoad</key><true/><key>KeepAlive</key><true/></dict></plist>'
} > "$plist"
attempt=1
while :; do
    if bootstrap_error=$(launchctl bootstrap "$domain" "$plist" 2>&1); then
        break
    fi
    if [ "$attempt" -ge 3 ]; then
        printf '%s\n' "$bootstrap_error" >&2
        exit 1
    fi
    attempt=$((attempt + 1))
    sleep 1
done
echo "tkey installed. Logs: $HOME/Library/Logs/tkey.log"
