# Changelog

## [4da2050] — 2026-03-07

### Fixed

**MCP POST запросы падали с 404 (неверный путь messages handler)**

- **Проблема:** `SseServerTransport("/messages/")` препендит root_path mount-а (`/sse`)
  к своему пути, в результате рекламирует клиенту endpoint `/sse/messages/?session_id=...`.
  Но handler был смонтирован на `/messages/` — все POST запросы давали 404,
  MCP инициализация никогда не завершалась.
- **Исправление:** `Mount("/messages/", ...)` → `Mount("/sse/messages/", ...)` в server.py

**SSE клиент не подключался (307 Temporary Redirect)**

- **Проблема:** MCP клиент (`~/.claude/mcp.json`) указывал на URL `/sse` без trailing slash.
  Starlette при наличии `Mount("/sse", ...)` автоматически делает `307 Temporary Redirect` на `/sse/`.
  MCP SSE клиент не следует редиректам — соединение молча падало, сервер казался "недоступным".
- **Исправления:**
  1. `~/.claude/mcp.json` — URL изменён с `.../sse` на `.../sse/`
  2. `server.py` — добавлен `redirect_slashes=False` в `Starlette(...)`, чтобы
     редирект не происходил ни для каких клиентов

---

## [13f52e8] — 2026-03-06

### Fixed

**SSE handler: Starlette оборачивал response и ломал потоковую передачу**

- **Проблема:** SSE endpoint был объявлен как `Route("/sse", endpoint=handle_sse)`.
  Starlette обрабатывает `Route` через свой response-слой, который буферизует вывод
  и разрывает SSE-стрим до того, как MCP клиент успевал его прочитать.
- **Исправление:** `handle_sse` переведён из Starlette Request-handler в raw ASGI callable
  `(scope, receive, send)` и смонтирован через `Mount("/sse", app=handle_sse)`.
  Это позволяет `sse.connect_sse()` напрямую управлять ASGI-соединением без обёрток.

---

## [f3d2b1d] — 2026-03-06

### Added

- Начальная реализация MCP SSE сервера поверх self-hosted mem0 REST API
- Инструменты: `add_memory`, `search_memory`, `get_memories`, `delete_memory`
- Health endpoint `GET /health` — проверяет доступность mem0
- Docker + docker-compose для деплоя на VPS (сеть `localai_default`)
- 25 тестов, покрытие 100%
