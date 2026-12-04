#!/usr/bin/env bash
# Rebuilds prosemirror.js (and its licences) from fixed versions, on 64-bit Linux.
# To update: change a version and its sha512 from https://registry.npmjs.org/<name>/<version>
# (dist.integrity), run this, then run python3 tests/run.py.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

PACKAGES="
prosemirror-model 1.25.13 MlDMWGjYXaYOeCiO17jcybntCOzPnN+97U0809ke2QsgPtxW3n5/sD6ZKyJONUgMw1iP93ohZTjeKjnRJ7L6kQ==
prosemirror-transform 1.12.7 /e87cbxcM5WJOJrL1IrM9gJqO3EK8LdQoPvs+r4ss1lRO5t5QeqkU0SlmDvcitCSDUbm8s/MxbBB6ds4pY6Xlg==
prosemirror-state 1.4.4 6jiYHH2CIGbCfnxdHbXZ12gySFY/fz/ulZE333G6bPqIZ4F+TXo9ifiR86nAHpWnfoNjOb3o5ESi7J8Uz1jXHw==
prosemirror-view 1.44.0 Ga7889C0DYI1AI0zzgXBNVElPRLh6B2+K87XLjza90Bm/02XyEGXUr0gnla+Oefv7krvo3VIUDwM+YHKU9xGxg==
prosemirror-keymap 1.2.3 4HucRlpiLd1IPQQXNqeo81BGtkY8Ai5smHhKW9jjPKRc2wQIxksg7Hl1tTI2IfT2B/LgX6bfYvXxEpJl7aKYKw==
prosemirror-commands 1.7.2 q6Q6szxqdu9Xd6EcdKsqXghu5nQdZTpB4Q9yd04WRc7/jt763e/rT60Owh0L1GYY+T46o5rD+9lEN36dZS43tw==
prosemirror-history 1.5.2 /VCI9OUPT69PzzoKmLJ6xLTkMCXmpt/M6/tOlctR5DjSAinniYgjkw6Ao/Obmq/f5mG5csTQi6a9AWhwFVLSNA==
orderedmap 2.1.1 TvAWxi0nDe1j/rtMcWcIj94+Ffe6n7zhow33h40SKxmsmozs6dz/e+EajymfoFcHd7sxNn8yHM8839uixMOV6g==
w3c-keyname 2.2.8 dpojBhNsCNN7T82Tm7k26A6G9ML3NkhDsnw9n/eoxSRlVBB4CEtIQ/KTCLI2Fwf3ataSXRhYFkQi3SlnFwPvPQ==
rope-sequence 1.3.4 UT5EDe2cu2E/6O4igUr5PSFs23nvvukicWHx6GnOPlHAiiYbzNuCRQCuiUdHJQcqKalLKlrYJnjY0ySGsXNQXQ==
@esbuild/linux-x64 0.28.2 4xTZr1FUmSoQW4XIWmit3tzQrUTZM+N3P0XV8xROKYF50XfI7xeO90+1bZvNwxIufQ9hDQVRJH5YhgPVF8A/HQ==
"

licences="$work/licences.txt"
echo "prosemirror.js bundles these packages." > "$licences"
while read -r name version sha512; do
  [ -n "$name" ] || continue
  folder="$work/node_modules/$name"
  mkdir -p "$folder"
  curl -fsSL -o "$work/package.tgz" "https://registry.npmjs.org/$name/-/${name##*/}-$version.tgz"
  actual=$(openssl dgst -sha512 -binary "$work/package.tgz" | base64 -w0)
  [ "$actual" = "$sha512" ] || { echo "Checksum mismatch: $name $version" >&2; exit 1; }
  tar -xzf "$work/package.tgz" -C "$folder" --strip-components=1
  case $name in
    @esbuild/*) ;;
    *) printf '\n===== %s %s =====\n\n' "$name" "$version" >> "$licences"; cat "$folder/LICENSE" >> "$licences" ;;
  esac
done <<< "$PACKAGES"

cat > "$work/entry.js" <<'JS'
export { Schema, Slice, Fragment } from "prosemirror-model";
export { EditorState, Plugin, PluginKey, TextSelection, Selection, AllSelection } from "prosemirror-state";
export { EditorView, Decoration, DecorationSet } from "prosemirror-view";
export { keymap } from "prosemirror-keymap";
export { baseKeymap, newlineInCode } from "prosemirror-commands";
export { history, undo, redo, closeHistory } from "prosemirror-history";
JS

"$work/node_modules/@esbuild/linux-x64/bin/esbuild" "$work/entry.js" --bundle --minify --format=iife \
  --global-name=PM --legal-comments=inline --target=es2020 --outfile="$work/prosemirror.js"
mv "$work/prosemirror.js" "$here/prosemirror.js"
mv "$licences" "$here/LICENSE-prosemirror.txt"
