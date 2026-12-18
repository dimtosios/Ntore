# Echo Sales 13 • audit follow-up

Scope is the Mac package, compared with commit 68e6801. Run the commands in the directory README from echo-sales. The new tests reproduce cases described in the review. The reviewer's original external scripts and audio sets were unavailable.

| Finding | Change | Portable evidence |
| --- | --- | --- |
| 1–3 | Start repair using the running interpreter, expose it after load failure, validate tokenizer files, indexed weight shards and safetensors payload lengths. Check the speaker model digest. An explicit repair reuses the Hub cache and retries individual detectable corrupt files. | backend-test.py, install-test.py, audit/worker.py |
| 4, 20 | Match Greek price terms on word boundaries and recognize trial requests expressed as borrowing or wearing the devices. | audit/advice.cjs, test.cjs |
| 5 | Update the noise estimate during speech and silence. Handle steady background starting after silence. Filter common Whisper artifacts and unlikely speech. | audit/client13.cjs, audit/worker.py |
| 6, 14 | Wait about 700 ms for a pause, split on confirmed speaker changes, prefer a pause after 12 s and cap at 14 s. Short turns avoid previews. Only complete turns normally trigger advice. Retain a labeled preview if final ASR fails. | audit/client13.cjs, audit/regression.cjs |
| 7, 19 | Adjust enrollment acceptance and threshold bounds. Allow optional 20 s seller-only calibration with explicit save. Combine whole-phrase and rolling scores. Require two consecutive opposite votes for a switch. | mac-test.cjs, backend-test.py |
| 8, 9, 13 | Prioritize final ASR on one MLX worker. Stream Qwen with cancellation, warmup, bounded context and optional reusable system prefix. Show the UI while Qwen loads. Allow a conditional suggestion for an uncertain speaker. | audit/worker.py, audit/client13.cjs, audit/extra.cjs |
| 10, 11, 16, 17 | Stage a new runtime from a working legacy environment, preserve a broken installation, reject live-server updates, support folder suffixes, retain two known releases and rotate oversized logs on launch. | install-test.py, Bash syntax checks |
| 12, 15, 18 | Prefer port 47821 with fallback. Exchange a short-lived launch nonce for an HttpOnly cookie. Validate host, origin and request size. | backend-test.py |
| 21 | Show «Χειροκίνητα · Space» for manual role selection. | mac/local.js, mac/README.txt |

## Limits and Mac acceptance checks

- Python tests use a real loopback server and substitute native model packages, Finder and osacompile. The Node tests use synthetic PCM and scripted API responses. The portable tests do not establish acoustic accuracy, runtime speed or Chrome permission retention.
- Normal launch is offline. Explicit repair needs connectivity. A valid-looking file with damaged content of identical length, incompatible library or missing base Python can still prevent startup. Local access checks assume a trusted user account.
- A running Whisper inference, model initialization or Qwen prefill can still delay subsequent work. Superseded queued jobs are skipped and Qwen cancellation is cooperative between generated tokens. Sustained overload can still build a backlog.
- Test Finder launch, repeat Chrome permission, profile persistence, local cache reuse and real MLX on Apple Silicon. With consented test audio measure Greek WER with and without the prompt, speaker errors in quiet and retail noise, and median and p95 end-of-speech to first card and Qwen times over 30 minutes. Include similar voices, short turns and interruptions.
