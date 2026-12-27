# AI2ML

A large language model (LLM) teaches a small model, and the small model takes over the work
that repeats.

1. You make a **task**: one repeated question with a fixed list of answers. For example: is
   this email an order, a complaint or spam?
2. At first **the LLM answers** everything, and every answer is saved as an example.
3. **The small model learns** from those examples and takes an exam on ones it has not seen.
4. When it is sure, **it answers by itself**, without the LLM. When it is not, the LLM
   answers and the small model has one more example to learn from.

## Does It Work?

Measured on 27 December 2026 with `gemma3:4b` in Ollama on a Mac with an M5: news stories from
[AG News](https://huggingface.co/datasets/fancyzhx/ag_news), to be sorted into World, Sports,
Business and Sci/Tech. The small model learned from 400 answers of the LLM and then got 400
stories that neither had seen.

| | |
|---|---|
| Answered without the LLM | 56 % |
| Of those, the same answer as the LLM | 95 % |
| Right according to people, only the LLM | 65.2 % |
| Right according to people, both together | 65.5 % |
| One answer of the LLM | 0.10 s |
| One answer of the small model | 0.0001 s |

So here it saved more than half of the calls and the answers did not get worse. With only 60
examples it was not good enough yet, and left everything to the LLM. This is one test on one
kind of text; yours will come out differently. Try it: `python3 examples/measure.py 400 400`.

## What to Know First

- An early version that runs on your own computer. There is no sign-in, so it listens only
  to this computer.
- It **sorts** short texts into answers you list. It does not write, summarise or translate.
- The small model copies the LLM, mistakes included. It can be only as good as its teacher.
- The exam asks for 90 % agreement with the LLM. That is an estimate from the examples so
  far, not a promise. One sure answer in twenty is still checked with the LLM, and when they
  stop agreeing, the small model stops answering until it has learned more.
- The texts and the answers are saved unencrypted in `data/tasks`. Delete a task and they
  are gone.

## The Teacher

Any LLM with the OpenAI chat API. Without any setting it is [Ollama](https://ollama.com) on
your own computer, which is free and sends nothing anywhere:

```bash
ollama pull gemma3:4b
```

For another one, set these before you start the server:

| Variable | What | Default |
|---|---|---|
| `AI2ML_LLM_URL` | address of the API | `http://localhost:11434/v1` |
| `AI2ML_LLM_MODEL` | name of the model | `gemma3:4b` |
| `AI2ML_LLM_KEY` | your key, never saved to a file | none |
| `AI2ML_LLM_CALLS_PER_DAY` | after this many calls it stops | 500 |

An LLM on the internet can cost money and gets the texts you send, so mind the limit.

## The Pipeline

The older part of the project counts requests instead of reading them. It works out **which
kinds** of requests repeat, and so where a task is worth making:

1. **Monitor** — makes sample events, or takes yours (request types, token counts, latency)
2. **Collect** — validates and saves them
3. **Aggregate** — groups them by time and computes how much they repeat
4. **Train** — works out routing rules from the counts
5. **Deploy** — answers where a kind of request should go: the small model or the LLM

Its events are made-up samples until you send your own, and so is the saving it estimates.

## Repository Layout

- [teaching.py](teaching.py) — tasks, the LLM that teaches, and who answers
- [student.py](student.py) — the small model and its exam, no dependencies
- [examples/measure.py](examples/measure.py) — the measurement above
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
python3 server.py          # API on port 5055, or AI2ML_PORT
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

GET    /api/tasks             # tasks, what they learned, LLM calls today
POST   /api/tasks             # make a task
POST   /api/tasks/<name>/ask  # ask; says who answered
DELETE /api/tasks/<name>      # delete a task with its examples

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

Make a task and ask:

```bash
curl -X POST http://localhost:5055/api/tasks \
  -H 'Content-Type: application/json' \
  -d '{"name":"mail","instruction":"What kind of email is this?","labels":["order","complaint","spam"]}'

curl -X POST http://localhost:5055/api/tasks/mail/ask \
  -H 'Content-Type: application/json' \
  -d '{"text":"I would like two pizzas for Friday"}'
```

The answer has `"by": "llm"` or `"by": "ml"`. The first exam comes after 60 different texts.

Run the whole pipeline in one request:

```bash
curl -X POST http://localhost:5055/api/pipeline/run \
  -H 'Content-Type: application/json' \
  -d '{"behavior_type":"user_engagement","duration_hours":24,"event_count":120}'
```

Ask the deployed model whether a request should go to LLM or ML:

```bash
curl -X POST http://localhost:5055/api/models/predict \
  -H 'Content-Type: application/json' \
  -d '{"input_data":{"event_type":"classification"}}'
```

## Stored Data

Runtime data is persisted under `./data`:

- `tasks/<name>.json` — a task with its examples and its small model
- `teacher_usage.json` — how many times the LLM was asked today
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
