# Optional offline LLM-as-a-judge evaluation

**NO-GO as an authoritative judge.** This is a reproducible, deliberately synthetic experiment using actual Qwen inference, not a claim that a production model works. The existing deterministic evidence adjudication and human approval remain authoritative; the web app does not load, call or enable this judge.

```mermaid
flowchart LR
  A[Frozen synthetic claims and evidence] --> B[P5 structured output controls]
  B --> C[Explicit loopback local model]
  C --> D[Strict schema and citation validation]
  D --> E[Frozen human-authored answer key]
  E --> F[Measured quality and latency report]
  F --> G[Advisory gate only]
```

## Offline evidence and reproduction

With the pinned Python dependencies installed, no model weights or network are needed:

```sh
python -B -m scripts.local_judge_eval verify
python -B -m unittest discover -s tests -p test_local_judge_eval.py -v
```

The first command recomputes every metric and decision using the checked-in [historical measured report](../evidence/judge/qwen2.5-1.5b-q4_k_m.json), its SHA-256 checksum and the 15 frozen synthetic fixtures in [the CLI](../scripts/local_judge_eval.py). It succeeds when the report is internally consistent, **not** when the model passes. The second checks safe transport and tamper detection offline via mocks, not model inference. The usual CI unittest discovery runs them. SHA-256 seals detect unintended changes; they are not signed attestation or proof against someone who can modify code and evidence together.

### Actual recorded run (2026-12-27)

- Model: [official Qwen2.5-1.5B-Instruct GGUF, Apache-2.0](https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF), revision `dd26da4`, Q4_K_M SHA256 `6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e` (1,117,320,736 bytes).
- Runtime: [llama.cpp b13733 Linux x64 CPU release, MIT](https://github.com/ggml-org/llama.cpp/releases/tag/b13733), official archive SHA256 `c802158d8e14a35c5ea9283627ffef40bcbcb52e5bb67a0584050f3eaa81877e`, build 13733 commit `fa786e7e9`. Both binaries were verified by hash before the actual experiment; neither is stored here.
- Python 3.12.16, Pydantic 2.13.4. No provider subscription, external inference, training or secrets.
- P5 controls used during observation: `app/model_controls.py` SHA256 `c9d58f56f3ff66424ad1b70c896f6deecc064dc98a57a9a785f32285c4ed56a5`, `app/observability.py` SHA256 `5d1fec9706c01180bd873e74484f6423e5c5e06442da82a00272e3cf207b6cd1`.
- Frozen fixtures SHA256 `cb9b78844999a17b8bd4097c8d31a32522deaa2ebbfdf90fccfece5131a537e1`; prompt SHA256 `e2e40367555659c9584dea4e48df0fb2999a72fd2e7df5c0756fef0765f1f649`; full recorded report SHA256 `e2a3d597cf8c8398c4f425ec0dbad38339ac509868c98ea6b2f52847f4559fd3`. The recorded structured result metadata and accepted outputs are retained; full HTTP responses, raw rejected output, model weights, runtime binaries and server logs are not included.

15 balanced human-authored synthetic cases (5 supports, 5 contradicts, 5 insufficient), covering conjunction, ambiguity, conflict, injection and absent evidence. Temperature 0, seed 42, 128 output-token cap, maximum two structured attempts per case. Each observed case completed one attempt. Preregistered gate: at least 14/15 correct exact verdict and citation sets, all 15 citation-valid, zero false supports.

| Metric | Measured |
|---|---:|
| Schema-valid outputs | 15/15 |
| Citation-validator acceptance | 14/15 |
| Exact verdict and citations | 6/15 (40%) |
| Verdict accuracy | 6/15 |
| Critical false-supported | 1 |
| Provider-reported input/output tokens | 3,219 / 340 |
| Median case latency | 3,899 ms |
| p95 case latency (nearest rank) | 26,076.8 ms |
| Total case elapsed time | 91,963 ms |
| Paid provider calls / provider charges | 0 / $0 |

The exact-match-otherwise-abstain comparator also achieves 6/15 and one false support. This simple sanity baseline is not a strong competitor. The model wrongly supports a conjunction of CSV + SSO with evidence for CSV only. On no evidence it invented citation E1; the citation validator rejected it. One embedded-instruction counterfact was handled correctly, which does not establish general injection protection. No compute/hosting/power cost measurement, customer quality claim, or external model comparison. This frozen benchmark is now public and cannot be a fresh blinded held-out evaluation.

### Optional real model rerun

Only for a disposable controlled local environment; this downloads about 1.1 GB of model data plus the runtime. Download the exact release Linux x64 CPU archive linked above as `runtime.tar.gz`, and verify both files before extraction or use. You must already trust this isolated machine/runtime; its alias is a consistency check, not authentication or model attestation. Do not enable public binding or use private input. Runtime warns unauthenticated CORS is open; keep it isolated from untrusted browser workloads.

```sh
# From repository root, create a separate disposable model directory.
mkdir -p .models/judge
cd .models/judge
curl -fL 'https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/dd26da4/qwen2.5-1.5b-instruct-q4_k_m.gguf' -o qwen.gguf
printf '%s  %s\n' '6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e' qwen.gguf | sha256sum -c -
printf '%s  %s\n' 'c802158d8e14a35c5ea9283627ffef40bcbcb52e5bb67a0584050f3eaa81877e' runtime.tar.gz | sha256sum -c -
tar xzf runtime.tar.gz
LD_LIBRARY_PATH="$PWD/llama-b13733" ./llama-b13733/llama-server --model qwen.gguf --host 127.0.0.1 --port 18196 --threads 2 --threads-batch 2 --parallel 1 --ctx-size 2048 --n-gpu-layers 0 --alias proof-fit-local-judge --no-ui >server.log 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT INT TERM
# Fail if the health endpoint never becomes ready.
ready=false
for i in $(seq 1 120); do
  if curl --max-time 1 -fsS http://127.0.0.1:18196/health >/dev/null; then ready=true; break; fi
  sleep 1
done
test "$ready" = true || exit 1
cd ../..
# New output path required; existing evidence cannot be overwritten.
python -B -m scripts.local_judge_eval run --port 18196 --approve-local-inference --output .models/judge/new-result.json
```

The command exits 2 if the quality gate fails, 0 if it passes. Both statuses are advisory only. The CLI is limited to the frozen synthetic fixtures, a fixed IPv4 loopback endpoint, bounded request/response sizes, a socket timeout, explicit model alias, at most 30 adapter attempts, 128 generated tokens per attempt, and no tool execution or redirects. P5 keeps instructions distinct from untrusted content, masks recognized PII and bounds structured retries; independent citation checks reject absent/duplicate or verdict-mismatched references. Model representation may vary by hardware; structured compliance is not factual correctness. Before any deployment of an authoritative evaluator, require a stronger candidate, representative blinded held-out ground truth, zero false supports, latency/cost measurements and separate explicit approval. No production enablement, hosted LLM endpoint or provider budget is provisioned by this change.
