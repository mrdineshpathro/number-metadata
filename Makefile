PYTHON ?= python3
PREFIX ?= /usr/local
DESTDIR ?=

.PHONY: help test install install-offline man-install deb clean

help:
	@echo "Targets:"
	@echo "  test         Run automated tests"
	@echo "  install      Install the Python package into the active environment"
	@echo "  install-offline  pip install -e . from ./wheelhouse with --no-index"
	@echo "  man-install  Install the man page to \$$(DESTDIR)\$$(PREFIX)/share/man/man1"
	@echo "  deb          Build a local .deb from project files (no network)"
	@echo "  clean        Remove build artifacts"

test:
	$(PYTHON) -m pytest

install:
	$(PYTHON) -m pip install -e .

install-offline:
	$(PYTHON) -m pip install --no-index --find-links=./wheelhouse -e .

man-install:
	install -d "$(DESTDIR)$(PREFIX)/share/man/man1"
	install -m 644 man/phone-metadata.1 "$(DESTDIR)$(PREFIX)/share/man/man1/phone-metadata.1"

deb:
	bash packaging/build-deb.sh

clean:
	rm -rf build dist packaging/deb-root
	find . -name '__pycache__' -type d -not -path './.venv/*' -exec rm -rf {} + 2>/dev/null || true
