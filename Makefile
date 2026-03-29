PROJECT_ROOT := $(CURDIR)
APP_NAME := Codex History Launcher
APP_PATH := $(PROJECT_ROOT)/dist/$(APP_NAME).app
LOG_PATH := $(PROJECT_ROOT)/logs/launcher.log

.PHONY: build rebuild open open-script clean help

help: ## Show available targets
	@awk 'BEGIN {FS = ": ## "}; /^[a-zA-Z0-9_.-]+: ## / {printf "  %-10s %s\n", $$1, $$2}' "$(firstword $(MAKEFILE_LIST))"

build: ## Build the clickable macOS launcher app
	@./scripts/build_app.sh

rebuild: clean build ## Rebuild launcher app from scratch

open: build ## Open the clickable launcher app
	@open "$(APP_PATH)"

open-script: ## Run the launcher shell script directly
	@./scripts/run_launcher.sh

clean: ## Remove generated app bundle and logs
	@rm -rf "$(APP_PATH)"
	@rm -f "$(LOG_PATH)"

