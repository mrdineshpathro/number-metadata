#!/usr/bin/env bash
# Build a .deb from local project files. No network access is used.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VERSION="1.5.0"
STAGE="${ROOT}/packaging/deb-root"
PKGDIR="${STAGE}/phone-metadata_${VERSION}_all"
LIB="${PKGDIR}/usr/lib/phone-metadata"
BIN="${PKGDIR}/usr/bin"
MAN="${PKGDIR}/usr/share/man/man1"
DOC="${PKGDIR}/usr/share/doc/phone-metadata"
DEBIAN="${PKGDIR}/DEBIAN"
OUT="${ROOT}/dist"

if ! command -v dpkg-deb >/dev/null 2>&1; then
  echo "dpkg-deb is not installed. On Kali (offline if already present): dpkg" >&2
  echo "The Python application itself does not need dpkg-deb at runtime." >&2
  exit 1
fi

rm -rf "${STAGE}"
mkdir -p "${LIB}" "${BIN}" "${MAN}" "${DOC}" "${DEBIAN}" "${OUT}"

cp -a "${ROOT}/src/phone_metadata" "${LIB}/phone_metadata"

if [ -x "${ROOT}/.venv/bin/python" ]; then
  PYTHON_BIN="${ROOT}/.venv/bin/python"
else
  PYTHON_BIN="python3"
fi

"${PYTHON_BIN}" - <<PY
import pathlib, shutil, sys
try:
    import phonenumbers
except ImportError:
    sys.exit(0)
src = pathlib.Path(phonenumbers.__file__).resolve().parent
dest = pathlib.Path("${LIB}") / "phonenumbers"
if dest.exists():
    shutil.rmtree(dest)
shutil.copytree(src, dest, ignore=shutil.ignore_patterns("__pycache__"))
print("bundled", src, file=sys.stderr)
PY

cat > "${BIN}/phone-metadata" <<'EOF'
#!/usr/bin/python3
import sys
sys.path.insert(0, "/usr/lib/phone-metadata")
from phone_metadata.cli import main
if __name__ == "__main__":
    raise SystemExit(main())
EOF
chmod 0755 "${BIN}/phone-metadata"

if command -v gzip >/dev/null 2>&1; then
  gzip -n -9 -c "${ROOT}/man/phone-metadata.1" > "${MAN}/phone-metadata.1.gz"
else
  cp "${ROOT}/man/phone-metadata.1" "${MAN}/phone-metadata.1"
fi

cp "${ROOT}/README.md" "${DOC}/README.md"
cp "${ROOT}/LICENSE" "${DOC}/copyright"

SIZE="$(du -sk "${PKGDIR}" | awk '{print $1}')"
{
  cat "${ROOT}/packaging/control"
  echo "Installed-Size: ${SIZE}"
} > "${DEBIAN}/control"

dpkg-deb --build --root-owner-group "${PKGDIR}" "${OUT}/phone-metadata_${VERSION}_all.deb"
echo "Built ${OUT}/phone-metadata_${VERSION}_all.deb"
echo "Install offline: sudo dpkg -i dist/phone-metadata_${VERSION}_all.deb"
