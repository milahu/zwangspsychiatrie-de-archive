#!/usr/bin/env bash

# FINISHED --2026-12-11 07:50:01--
# Total wall clock time: 43s
# Downloaded: 305 files, 76M in 9,9s (7,68 MB/s)

args=(
  wget

  # grep -Ei 'PatVerfue\.(pdf|rtf)|reject|forbidden|robots|spanning' wget.log
  --debug

  # Turn on options suitable for mirroring.  This option turns on recursion and time-stamping, sets infinite recursion depth and keeps FTP directory listings.  It is currently equivalent to -r -N -l inf --no-remove-listing.
  # --mirror
  --recursive # -r
  --timestamping # -N
  --level=inf # -l inf
  --no-remove-listing

  --page-requisites

  # FIXME wget 1.25.0 throws: free(): invalid next size (fast). Aborted (core dumped)
  # workaround:
  # ./convert-links.py --domains zwangspsychiatrie.de,www.zwangspsychiatrie.de zwangspsychiatrie.de/
  # --convert-links

  # not working
  # Potential workaround for memory corruption
  # disable IRI support
  # This disables Internationalized Resource Identifier support and avoids some character-encoding conversion paths.
  # Your log contains a lot of:
  # # URI encoding = ‘UTF-8’
  # Given the documented memory corruption involving encoding conversion, this is worth testing.
  # It is not a guaranteed fix, however, and may affect non-ASCII URLs.
  # --no-iri

  # Exclude unnecessary WordPress endpoints
  --reject-regex='(/wp-json(/|[?]|$)|/feed(/|[?]|$)|/xmlrpc\.php([?]|$)|[?&]p=[0-9]+(&|$))'

  --adjust-extension

  # fix: HTTP 403 Forbidden (WTF?! idiots...)
  # https://httpbin.dev/headers
  # --user-agent="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/152.0.0.0 Safari/537.36"

  # Enable spanning across hosts when doing recursive retrieving.
  --span-hosts

  # limit "span-hosts" to these domains
  # Note that --domains=zwangspsychiatrie.de also matches its subdomains, so explicitly listing www.zwangspsychiatrie.de is redundant but makes your intention clear.
  # --domains=zwangspsychiatrie.de,www.zwangspsychiatrie.de
  # --domains=zwangspsychiatrie.de
  --domains=zwangspsychiatrie.de

  # Merge hostname directories
  # quickfix: merge the domains zwangspsychiatrie.de and www.zwangspsychiatrie.de
  --no-host-directories
  --directory-prefix=zwangspsychiatrie.de

  # --accept-regex='^https?://(www\.)?patverfue\.de(:[0-9]+)?(/|$)'

  # preserve the original HTML files as .orig files
  # allow more reliable incremental mirroring
  --backup-converted

  # --no-check-certificate

  https://www.zwangspsychiatrie.de/
)

set -x
"${args[@]}"

./convert-links.py --domains zwangspsychiatrie.de,www.zwangspsychiatrie.de zwangspsychiatrie.de/

# TODO also convert youtube links
# rg -F '0VUsRUHC0Pw' zwangspsychiatrie.de/
