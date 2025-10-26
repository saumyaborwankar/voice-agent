# Project Setup

## Frontend

```bash
cd frontend/
pnpm install
pnpm dev
```

Deployed at: `http://localhost:3000`

## Backend

```bash
cd backend/
uv venv
source .venv/bin/activate
uv pip install -r requirements
```

Deployed at: `http://localhost:8000`

## Agent

```bash
cd agent/
npm install -g @langchain/langgraph-cli
langgraphjs dev
```

Deployed at: `http://localhost:2024`
