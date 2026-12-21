.PHONY: dev build build-dev hugo-server test lint format state-plan state-pull state-push state-push-mirror preflight ops-preflight-aws production-check local-scale-report local-scale-compare local-scale-check taxonomy discover discover-partial partial-refresh charts feeds-bootstrap-due feeds-bootstrap-due-if-needed feeds-due-stats feeds-due-compact feeds-ingest feeds archive-update archive-update-partial current-export current-export-partial current-export-from-chart-update api-refresh static-refresh static-refresh-partial api-export api-export-seed api-export-dirty api-export-dirty-stage api-export-commit api-export-abort media-health media-health-dry-run media-health-smoke media-health-quarterly episodes podpages podpages-partial podpages-from-chart-update genrepages genrepages-partial genrepages-from-chart-update pages pages-partial pages-from-chart-update content content-all weekly-full clean audit-feeds linkcheck build-all deploy deploy-site deploy-site-changed deploy-site-mirror deploy-api deploy-api-changed deploy-api-full deploy-api-full-mirror invalidate-api favicon compat-hot-json compat-incremental-json ci

PY ?= python3
HUGO ?= hugo
THEME ?=
THEME_ARGS = $(if $(THEME),--theme "$(THEME)",)
comma := ,
HUGO_SERVER_BIND ?= 127.0.0.1
HUGO_SERVER_PORT ?= 1313
HUGO_FAST ?= 1
HUGO_PREVIEW_DIR ?= /tmp/echopress-hugo-preview
HUGO_SERVER_SOURCE ?= $(if $(filter 1 true yes,$(HUGO_FAST)),$(HUGO_PREVIEW_DIR),site)
HUGO_SERVER_CONFIG_ARGS = $(if $(filter 1 true yes,$(HUGO_FAST)),--config hugo.toml$(comma)config/preview.toml,)
HUGO_SERVER_PREPARE = $(if $(filter 1 true yes,$(HUGO_FAST)),$(PY) scripts/prepare_hugo_preview.py --site $(SITE) --out $(HUGO_PREVIEW_DIR),)

# SITE is the preferred selector. COUNTRY remains as an alias for older local commands.
COUNTRY ?= se
SITE ?= $(COUNTRY)
COUNTRIES ?= se us dk no fi

BASEURL ?=
HUGO_ARGS ?=
CHART_LIMIT ?= 100
GENRE_LIMIT ?= 10
PER_PODCAST ?= 0
BATCH_LIMIT ?= 500
LIMIT ?= 10000
DRY_RUN ?= 0
STRICT ?= 0
DELETE_EMPTY ?= 0
BEFORE ?=
MERGE_EXISTING ?= 0
GENRES ?=
SUBGENRES ?=
INCLUDE_SUBGENRES ?= 0
PODCAST_IDS ?=
LOCAL_SCALE_RUN_ID ?=
LOCAL_SCALE_STARTED_AT ?=
LOCAL_SCALE_FINISHED_AT ?=
HUGO_BUILD_OK ?= 1
HUGO_BUILD_SECONDS ?= 0

dev:
	@$(HUGO) -s site $(THEME_ARGS) -D $(if $(BASEURL),--baseURL $(BASEURL),)

build:
	@echo "Normalizing RSS XML encodings to UTF-8..."
	@$(PY) scripts/normalize_xml_utf8.py
	$(HUGO) -s site $(THEME_ARGS) \
		$(if $(BASEURL),--baseURL $(BASEURL),) \
		--minify \
		$(HUGO_ARGS)

build-dev:
	@echo "Normalizing RSS XML encodings to UTF-8..."
	@$(PY) scripts/normalize_xml_utf8.py
	$(HUGO) -s site $(THEME_ARGS) \
		$(if $(BASEURL),--baseURL $(BASEURL),) \
		$(HUGO_ARGS)

hugo-server:
	$(HUGO_SERVER_PREPARE)
	HUGO_FAST=$(HUGO_FAST) $(HUGO) -s $(HUGO_SERVER_SOURCE) server \
		$(HUGO_SERVER_CONFIG_ARGS) $(THEME_ARGS) \
		--minify \
		--bind $(HUGO_SERVER_BIND) \
		--port $(HUGO_SERVER_PORT) \
		--disableFastRender \
		$(HUGO_ARGS)

test:
	CI=true $(PY) -m pytest -q

lint:
	ruff check . && black --check .

format:
	black . && ruff check . --fix

ci: lint test

state-plan:
	$(PY) -m echopress.cli state plan --site $(SITE) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

state-pull:
	$(PY) -m echopress.cli state pull --site $(SITE) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

state-push:
	$(PY) -m echopress.cli state push --site $(SITE) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

state-push-mirror:
	$(PY) -m echopress.cli state push --site $(SITE) --mirror $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

preflight:
	$(PY) -m echopress.cli ops preflight --site $(SITE)

ops-preflight-aws:
	$(PY) -m echopress.cli ops preflight --site $(SITE) --aws-config $(if $(filter 1 true yes,$(STRICT)),--strict,)

production-check:
	$(PY) -m echopress.cli ops production-check --site $(SITE) $(if $(filter 1 true yes,$(STRICT)),--strict,)

local-scale-report:
	$(PY) -m echopress.cli ops local-scale-report --site $(SITE) \
		--chart-limit $(CHART_LIMIT) \
		--genre-limit $(GENRE_LIMIT) \
		--batch-limit $(BATCH_LIMIT) \
		--hugo-build-seconds $(HUGO_BUILD_SECONDS) \
		$(if $(LOCAL_SCALE_RUN_ID),--run-id $(LOCAL_SCALE_RUN_ID),) \
		$(if $(LOCAL_SCALE_STARTED_AT),--started-at $(LOCAL_SCALE_STARTED_AT),) \
		$(if $(LOCAL_SCALE_FINISHED_AT),--finished-at $(LOCAL_SCALE_FINISHED_AT),) \
		$(if $(filter 0 false no,$(HUGO_BUILD_OK)),--hugo-build-failed,)

local-scale-compare:
	$(PY) -m echopress.cli ops local-scale-compare --site $(SITE)

local-scale-check:
	$(PY) -m echopress.cli ops local-scale-check --site $(SITE)

GENRE_ARGS = $(foreach genre,$(GENRES),--genre $(genre))
SUBGENRE_ARGS = $(foreach subgenre,$(SUBGENRES),--subgenre $(subgenre))
PODCAST_ARGS = $(foreach podcast_id,$(PODCAST_IDS),--podcast-id $(podcast_id))
MERGE_ARGS = $(if $(filter 1 true yes,$(MERGE_EXISTING)),--merge-existing,)
INCLUDE_SUBGENRE_ARGS = $(if $(filter 1 true yes,$(INCLUDE_SUBGENRES)),--include-subgenres,)

taxonomy:
	$(PY) -m echopress.cli taxonomy fetch-apple-genres

discover:
	$(PY) -m echopress.cli discover --site $(SITE) --limit $(CHART_LIMIT) --genre-limit $(GENRE_LIMIT) $(MERGE_ARGS) $(GENRE_ARGS) $(SUBGENRE_ARGS) $(INCLUDE_SUBGENRE_ARGS)

discover-partial:
	$(MAKE) discover SITE=$(SITE) CHART_LIMIT=$(CHART_LIMIT) GENRE_LIMIT=$(GENRE_LIMIT) MERGE_EXISTING=1 GENRES="$(GENRES)" SUBGENRES="$(SUBGENRES)"

partial-refresh:
	$(MAKE) discover-partial SITE=$(SITE) CHART_LIMIT=$(CHART_LIMIT) GENRE_LIMIT=$(GENRE_LIMIT) GENRES="$(GENRES)" SUBGENRES="$(SUBGENRES)"
	@if $(PY) -c 'import json, pathlib, sys; p=pathlib.Path("data/state/runs/sites/$(SITE)/chart_update.json"); data=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"changed": True}; sys.exit(0 if data.get("changed") else 1)'; then \
		$(MAKE) pages-partial SITE=$(SITE) GENRES="$(GENRES)" SUBGENRES="$(SUBGENRES)" && $(MAKE) build SITE=$(SITE) BASEURL="$(BASEURL)" HUGO_ARGS="$(HUGO_ARGS)"; \
	else \
		echo "[partial-refresh] no chart changes; kept previous generated pages and build"; \
	fi

charts: discover

feeds-bootstrap-due:
	$(PY) -m echopress.cli feeds bootstrap-due --site $(SITE) --limit $(LIMIT)

feeds-bootstrap-due-if-needed:
	$(PY) -m echopress.cli feeds bootstrap-due --site $(SITE) --limit $(LIMIT) --if-needed

feeds-due-stats:
	$(PY) -m echopress.cli feeds due-stats

feeds-due-compact:
	$(PY) -m echopress.cli feeds due-compact $(if $(BEFORE),--before $(BEFORE),) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,) $(if $(filter 1 true yes,$(DELETE_EMPTY)),--delete-empty-files,)

feeds-ingest:
	$(PY) -m echopress.cli feeds-ingest --site $(SITE) --per-podcast $(PER_PODCAST) --batch-limit $(BATCH_LIMIT)

feeds: feeds-ingest

archive-update:
	$(PY) -m echopress.cli archive update --site $(SITE) --limit $(CHART_LIMIT) --genre-limit $(GENRE_LIMIT) --per-podcast $(PER_PODCAST) $(MERGE_ARGS) $(GENRE_ARGS) $(SUBGENRE_ARGS) $(INCLUDE_SUBGENRE_ARGS)

archive-update-partial:
	$(MAKE) archive-update SITE=$(SITE) CHART_LIMIT=$(CHART_LIMIT) GENRE_LIMIT=$(GENRE_LIMIT) PER_PODCAST=$(PER_PODCAST) MERGE_EXISTING=1 GENRES="$(GENRES)" SUBGENRES="$(SUBGENRES)"

current-export:
	$(PY) -m echopress.cli current export --site $(SITE)

current-export-partial:
	$(PY) -m echopress.cli current export --site $(SITE) --no-clean $(GENRE_ARGS) $(SUBGENRE_ARGS) $(PODCAST_ARGS)

current-export-from-chart-update:
	$(PY) -m echopress.cli current export --site $(SITE) --from-chart-update --no-clean

api-refresh:
	$(MAKE) feeds-bootstrap-due-if-needed SITE=$(SITE) LIMIT=$(LIMIT)
	$(MAKE) feeds-ingest SITE=$(SITE) PER_PODCAST=$(PER_PODCAST) BATCH_LIMIT=$(BATCH_LIMIT)
	@test -f data/state/runs/sites/$(SITE)/api_export.json || { echo "no API export cursor found; run make api-export-seed SITE=$(SITE) and make deploy-api-full SITE=$(SITE) first"; exit 1; }
	$(MAKE) api-export-dirty-stage SITE=$(SITE)
	$(MAKE) deploy-api-changed SITE=$(SITE) DRY_RUN=$(DRY_RUN)
	$(MAKE) api-export-commit SITE=$(SITE)

static-refresh:
	$(MAKE) current-export SITE=$(SITE)
	$(MAKE) pages SITE=$(SITE) PER_PODCAST=$(PER_PODCAST)
	$(MAKE) api-export-seed SITE=$(SITE)
	$(MAKE) build SITE=$(SITE) BASEURL="$(BASEURL)" HUGO_ARGS="$(HUGO_ARGS)"
	$(MAKE) deploy SITE=$(SITE)

static-refresh-partial:
	$(MAKE) archive-update-partial SITE=$(SITE) CHART_LIMIT=$(CHART_LIMIT) GENRE_LIMIT=$(GENRE_LIMIT) PER_PODCAST=$(PER_PODCAST) GENRES="$(GENRES)" SUBGENRES="$(SUBGENRES)"
	@if $(PY) -c 'import json, pathlib, sys; p=pathlib.Path("data/state/runs/sites/$(SITE)/chart_update.json"); data=json.loads(p.read_text(encoding="utf-8")) if p.exists() else {"changed": True}; sys.exit(0 if data.get("changed") else 1)'; then \
		$(MAKE) current-export-from-chart-update SITE=$(SITE) && $(MAKE) pages-from-chart-update SITE=$(SITE) && $(MAKE) build SITE=$(SITE) BASEURL="$(BASEURL)" HUGO_ARGS="$(HUGO_ARGS)" && $(MAKE) deploy-site-changed SITE=$(SITE) DRY_RUN=$(DRY_RUN); \
	else \
		echo "[static-refresh-partial] no chart changes; kept previous site output"; \
	fi

api-export:
	$(PY) -m echopress.cli api export --site $(SITE) --all

api-export-seed:
	$(PY) -m echopress.cli api export --site $(SITE) --seed

api-export-dirty:
	$(PY) -m echopress.cli api export --site $(SITE) --dirty-since-last-success --stage

api-export-dirty-stage:
	$(PY) -m echopress.cli api export --site $(SITE) --dirty-since-last-success --stage

api-export-commit:
	$(PY) -m echopress.cli api export commit --site $(SITE)

api-export-abort:
	$(PY) -m echopress.cli api export abort --site $(SITE)

media-health:
	$(PY) -m echopress.cli media health --site $(SITE) --limit $(LIMIT) --apply

media-health-dry-run:
	$(PY) -m echopress.cli media health --site $(SITE) --limit $(LIMIT) --dry-run

media-health-smoke:
	$(PY) -m echopress.cli media health --site $(SITE) --limit $(LIMIT) --smoke --allow-network

media-health-quarterly:
	$(PY) -m echopress.cli media health --site $(SITE) --limit $(LIMIT) --quarterly --apply

episodes:
	$(PY) -m echopress.cli episodes-md --site $(SITE) --per-podcast $(PER_PODCAST)

podpages:
	$(PY) -m echopress.cli pod-pages --site $(SITE)

podpages-partial:
	@if [ -n "$(PODCAST_IDS)" ]; then \
		$(PY) -m echopress.cli pod-pages --site $(SITE) $(PODCAST_ARGS); \
	else \
		echo "[podpages-partial] no PODCAST_IDS; skipped"; \
	fi

podpages-from-chart-update:
	$(PY) -m echopress.cli pod-pages --site $(SITE) --from-chart-update

genrepages:
	$(PY) -m echopress.cli genre-pages --site $(SITE)

genrepages-partial:
	$(PY) -m echopress.cli genre-pages --site $(SITE) $(GENRE_ARGS) $(SUBGENRE_ARGS)

genrepages-from-chart-update:
	$(PY) -m echopress.cli genre-pages --site $(SITE) --from-chart-update

pages: episodes podpages genrepages

pages-partial: genrepages-partial podpages-partial

pages-from-chart-update: genrepages-from-chart-update podpages-from-chart-update

content: archive-update current-export api-export pages

content-all:
	@set -e; for site in $(COUNTRIES); do \
		echo "==> Generating content for $$site"; \
		$(MAKE) content SITE=$$site COUNTRY=$$site CHART_LIMIT=$(CHART_LIMIT) GENRE_LIMIT=$(GENRE_LIMIT) PER_PODCAST=$(PER_PODCAST) BATCH_LIMIT=$(BATCH_LIMIT); \
	done

weekly-full: content build linkcheck

deploy:
	$(PY) -m echopress.cli deploy --site $(SITE) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-site: deploy

deploy-site-changed:
	$(PY) -m echopress.cli deploy --site $(SITE) --changed $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-site-mirror:
	$(PY) -m echopress.cli deploy --site $(SITE) --mirror $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-api:
	$(PY) -m echopress.cli deploy-api --site $(SITE) --changed $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-api-changed:
	$(PY) -m echopress.cli deploy-api --site $(SITE) --changed $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-api-full:
	$(PY) -m echopress.cli deploy-api --site $(SITE) --full $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

deploy-api-full-mirror:
	$(PY) -m echopress.cli deploy-api --site $(SITE) --full --mirror $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

invalidate-api:
	$(PY) -m echopress.cli invalidate-api --site $(SITE) $(if $(filter 1 true yes,$(DRY_RUN)),--dry-run,)

compat-hot-json:
	$(PY) scripts/export_hot_json.py --country $(SITE)

compat-incremental-json:
	$(PY) -m echopress.cli feeds-ingest --site $(SITE) --per-podcast 2
	$(MAKE) api-export-dirty SITE=$(SITE)
	$(MAKE) compat-hot-json SITE=$(SITE)

clean:
	rm -rf site/public
	rm -rf site/data/charts/*.json site/data/episodes/*.json || true
	rm -rf site/content/episodes || true
	rm -rf site/content/pod site/content/genres || true
	find site/content -maxdepth 1 -regex '.*/[0-9]+' -type d -exec rm -rf {} + || true

audit-feeds:
	python3 scripts/check_fallbacks.py --countries $(SITE) --limit 10 --validate-parse --use-local-charts
	@echo "\nJSON report written to site/data/fallback_candidates.json"

favicon:
	bash scripts/gen_favicon.sh

linkcheck:
	python3 scripts/link_check.py

build-all: pages build linkcheck

# Offline sample with five hosts and synthetic feeds. Keep it separate from real data.
.PHONY: multisite-example multisite-preview
MULTISITE_PORT ?= 1320

multisite-example:
	HUGO="$(HUGO)" $(PY) -m scripts.multisite_example $(THEME_ARGS)

multisite-preview: multisite-example
	$(HUGO) -s build/multisite-example/site server $(THEME_ARGS) \
		--themesDir "$(CURDIR)/site/themes" \
		--bind 127.0.0.1 --port $(MULTISITE_PORT) --disableFastRender

# Isolated GitHub Pages build. Does not read the generated multisite directory.
.PHONY: demo demo-preview test-player
DEMO_PORT ?= 1314
PAGES_BASE_URL ?= http://127.0.0.1:$(DEMO_PORT)/

test-player:
	$(PY) -m pytest -q tests/scripts/podrin_browser.py

demo:
	HUGO="$(HUGO)" $(PY) -m scripts.build_pages --base-url "$(PAGES_BASE_URL)"

demo-preview: demo
	$(PY) -m http.server $(DEMO_PORT) --bind 127.0.0.1 --directory build/pages
