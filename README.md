# AI2ML

AI2ML finds the routine work in what you ask a large language model (LLM), so that
something cheaper can do it.

1. **Watch** the requests and count which kinds repeat.
2. **Decide** for each kind: the LLM, or a smaller model.
3. **Answer** over an API where the next request should go.

**What it is today:** an early version that runs on your own computer. The "model" it
trains is a set of routing rules worked out from the counts, not a trained neural network,
and the LLM does not teach it anything yet. The built-in monitor makes up sample requests,
so you can try the whole loop without an LLM. We have not measured how much money it saves.

**Where it should go:** a real small model that learns from the answers of the LLM and
takes over the work that repeats.

## What AI2ML Solves

Large LLMs are expensive both to run and to maintain. In real systems, many requests
follow predictable patterns:

- classification tasks
- routing decisions
- filtering rules
- cache decisions
- simple delegation decisions
- structured pre-processing before an LLM call

Sending every one of them to the same LLM is expensive. AI2ML looks for the kinds that
repeat and suggests sending them to something smaller. New or uncertain requests still go
to the LLM.

## How It Works

The system runs a five-stage pipeline:

1. **Monitor** — makes sample events, or takes yours (request types, token counts, latency, resolutions)
2. **Collect** — validates and persists those events
3. **Aggregate** — groups events into time windows, computes repeat scores and LLM pressure
4. **Train** — works out routing rules from the counts
5. **Deploy** — serves real-time routing decisions: send this request to ML or LLM?

The trainer has no dependencies and uses simple rules. It is the place to put a richer
model later (scikit-learn, ONNX, gradient boosting).

## Repository Layout

- [agents.py](agents.py) — five agent implementations (Monitor, Collect, Aggregate, Train, Deploy)
- [main.py](main.py) — builds the runtime and exposes `run_full_pipeline()`
- [server.py](server.py) — Flask API server
- [storage.py](storage.py) — persists events, aggregates, and model versions
- [config.py](config.py) — runtime and agent configuration
- [Agents.md](Agents.md) — architecture documentation and schemas
- [frontend/](frontend/) — React dashboard (Vite, port 4563)
- [tests.py](tests.py) — the tests, `python3 tests.py`

## Local Run

```bash
pip install -r requirements.txt
python3 server.py          # API on port 5000
# in another terminal:
cd frontend && npm install && npm run dev # dashboard on port 4563
```

Or run a full demo loop without the server:

```bash
python3 main.py
```

## API Overview

```
GET  /health
GET  /api/status
GET  /api/agents

POST /api/pipeline/monitor    # generate + collect events
POST /api/pipeline/collect    # store raw events
POST /api/pipeline/aggregate  # aggregate into pattern rows
POST /api/pipeline/train      # train routing model
POST /api/pipeline/deploy     # deploy model endpoint
POST /api/pipeline/run        # full pipeline in one call

GET  /api/data/events
GET  /api/data/aggregates
GET  /api/models
POST /api/models/predict
POST /api/models/compare
```

## Example Flow

Run the full loop in one request:

```bash
curl -X POST http://localhost:5000/api/pipeline/run \
  -H 'Content-Type: application/json' \
  -d '{"behavior_type":"user_engagement","duration_hours":24,"event_count":120}'
```

Ask the deployed model whether a request should go to LLM or ML:

```bash
curl -X POST http://localhost:5000/api/models/predict \
  -H 'Content-Type: application/json' \
  -d '{"input_data":{"event_type":"classification"}}'
```

## Stored Data

Runtime data is persisted under `./data`:

- `agent_data.pkl` — agent snapshots
- `collected_events.json` — raw events
- `aggregated_data.csv` — pattern aggregates
- `model_versions.json` — trained model records

## Contributing

Send ideas, fixes, or architectural proposals as GitHub pull requests.
Proposal-style PRs are welcome, especially for new routing strategies,
aggregation logic, model backends, and infrastructure integrations.

Contact: info@bruncsoft.com

## License Summary

AI2ML is licensed under the custom terms in [LICENSE](LICENSE).

In short:

- commercial use is allowed
- attribution is required
- you may not resell AI2ML itself as a standalone product
- you may not present AI2ML as if it were your original standalone work

The standard MIT text is included only as a reference in [LICENSE-MIT.md](LICENSE-MIT.md).
The operative license is the custom [LICENSE](LICENSE).

Copyright (c) 2026 **Bruncsoft**.\
Created by **Viktor Brunclík**.
