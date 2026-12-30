#!/bin/sh
# MAI in an ordinary Claude conversation. Finds a Python that MAI can use and hands it the hook's
# input. Without one it says nothing, and the conversation goes on without MAI.
here=$(dirname "$0")
for python in python3 python; do
  if "$python" -c 'import sys; sys.exit(sys.version_info < (3, 11))' >/dev/null 2>&1 </dev/null; then
    exec "$python" -I -X utf8 "$here/mai_conversation.py" "$1"
  fi
done
exit 0
