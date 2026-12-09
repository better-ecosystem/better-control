# Makefile for Better Control
# This Makefile installs the application to /usr/share/better-control
# and creates launcher scripts in /usr/bin

PREFIX ?= /usr
INSTALL_DIR = $(DESTDIR)$(PREFIX)/share/better-control
BIN_DIR = $(DESTDIR)$(PREFIX)/bin

.PHONY: all install uninstall clean translations translations-update translations-check

all:
	@echo "Run 'make install' to install Better Control"

translations:
	python3 scripts/update_translations.py compile

translations-update:
	python3 scripts/update_translations.py sync

translations-check:
	python3 scripts/update_translations.py check

install:
	@echo "Installing Better Control..."
	# Create installation directories
	mkdir -p $(INSTALL_DIR)
	mkdir -p $(BIN_DIR)
	# Copy the application package and compatibility entry point
	cp -r src/better_control $(INSTALL_DIR)/
	cp src/better_control.py $(INSTALL_DIR)/better_control.py
	find $(INSTALL_DIR) -type d -name __pycache__ -prune -exec rm -rf {} +

	# Create and install the better-control executable script
	@echo "#!/usr/bin/env sh" > better-control
	@echo "python3 $(PREFIX)/share/better-control/better_control.py \$$@" >> better-control
	chmod +x better-control
	cp better-control $(BIN_DIR)/better-control

	# Create and install the control executable script
	cp better-control control
	cp control $(BIN_DIR)/control
	cp betterctl.sh $(BIN_DIR)/betterctl
	chmod +x $(BIN_DIR)/betterctl

	# Cleanup temporary files
	rm better-control control

	# Install desktop file
	mkdir -p $(DESTDIR)$(PREFIX)/share/applications
	sed 's|Exec=/usr/bin/control|Exec=/usr/bin/better-control|' \
		src/better_control/data/control.desktop > $(DESTDIR)$(PREFIX)/share/applications/better-control.desktop

	@echo "Installation complete!"

uninstall:
	@echo "Uninstalling Better Control..."
	rm -rf $(INSTALL_DIR)
	rm -f $(BIN_DIR)/better-control
	rm -f $(BIN_DIR)/control
	rm -f $(BIN_DIR)/betterctl
	rm -f $(DESTDIR)$(PREFIX)/share/applications/better-control.desktop
	@echo "Uninstallation complete!"

clean:
	@echo "Nothing to clean."