# mem0 MCP SSE Server

MCP SSE server that wraps a self-hosted [mem0](https://github.com/mem0ai/mem0) REST API.
Works with Claude Code, Antigravity IDE, AstrBot, and any MCP-compatible client.

## Tools

| Tool | Description |
|------|-------------|
| `add_memory` | Save text to long-term memory |
| `search_memory` | Semantic search over memories |
| `get_memories` | Get all memories for a user |
| `delete_memory` | Delete a memory by ID |

## Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `MEM0_API_URL` | `http://mem0:8080` | URL of the mem0 REST API |
| `MEM0_USER_ID` | `user` | Default user ID for all memory operations |
| `PORT` | `8000` | Port to listen on |

## Deploy on VPS

### 1. Copy project to VPS

```bash
scp -r . user@your-vps:/path/to/mem0-mcp-server/
```

### 2. Configure environment

Create a `.env` file (never commit it):

```bash
MEM0_API_URL=http://mem0:8080   # internal URL of your mem0 container
MEM0_USER_ID=your-user-id
PORT=8000
```

### 3. Build and start

```bash
cd /path/to/mem0-mcp-server
docker compose up -d --build
```

### 4. Add subdomain to Caddyfile (if using Caddy)

```
# mem0-mcp
mem0-mcp.your-domain.com {
    reverse_proxy mem0-mcp:8000
}
```

### 5. Reload Caddy

```bash
docker exec caddy caddy reload --config /etc/caddy/Caddyfile --force
```

### 6. Verify

```bash
curl https://mem0-mcp.your-domain.com/health
# {"status":"ok","mem0":"ok","mem0_url":"..."}
```

## Client Configuration

Add to your MCP config (works for Claude Code, Antigravity, AstrBot, etc.):

```json
{
  "mcpServers": {
    "mem0": {
      "type": "sse",
      "url": "https://mem0-mcp.your-domain.com/sse"
    }
  }
}
```

## Local Development

```bash
pip install -r requirements.txt
MEM0_API_URL=http://localhost:8080 MEM0_USER_ID=your-user-id python server.py
```

Then connect to `http://localhost:8000/sse`.

## mem0 REST API Requirements

The target mem0 server must expose:

- `POST /memories` — `{messages, user_id, metadata?}`
- `GET /memories?user_id=` — list all memories
- `POST /memories/search` — `{query, user_id, limit?}`
- `DELETE /memories/{id}` — delete by ID
- `GET /health` — health check
