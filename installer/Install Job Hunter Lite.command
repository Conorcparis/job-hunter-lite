#!/bin/bash
# Job Hunter Lite 2.0 for Mac: double-click this file to install (owner 30 Nov 2026: no terminal typing needed).
# It opens Terminal and runs install.sh from this same folder. If macOS says it is from an unidentified developer:
# right-click this file, choose Open, then Open.
cd "$(dirname "$0")" || exit 1
./install.sh
status=$?
echo
if [ $status -eq 0 ]; then echo "  Done. Job Hunter Lite is open in your browser. You can close this window."
else echo "  Setup stopped. Read the message above, then double-click this file again."; fi
read -r -p "  Press Enter to close this window. " _
exit $status
