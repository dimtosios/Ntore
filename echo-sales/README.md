# Echo Sales 13 · Apple Silicon review

See [the audit follow-up](audit/FIXES.md) for the changes by finding and the remaining physical Mac checks.

Echo Sales is a standalone Greek-language, in-person sales assistant. This directory is independent of the restaurant app at repository root. Start the review here. The Mac package uses local speech recognition, speaker matching, a rules-based first suggestion and optional local Qwen refinement. Use synthetic conversations with the agreement of everyone present.

## Build and test

Run from this directory. The portable tests use Python 3.12 with NumPy, Node 22+, Bash and unzip. They do not need model downloads, an API key, a microphone, or access to a user's home directory.

```bash
cd echo-sales
python3 package.py
bash -n mac/Install.command
bash -n mac/launch.sh
python3 install-test.py
python3 backend-test.py EchoSetup
node test.cjs
node live-test.cjs
node mac-test.cjs
node audit/regression.cjs dist/EchoSetup.zip
node audit/extra.cjs dist/EchoSetup.zip
node audit/advice.cjs
node audit/client13.cjs dist/EchoSetup.zip
python3 audit/worker.py
```

The generated file is `dist/EchoSetup.zip`. Build before running the tests against it. The shared UI files in `dist/` are inputs. The packaging script strips the hosted Plus panel and injects the seller controls. The Mac server embeds its own session metadata and loads the local microphone client. The optional hosted Plus distribution and old installers are outside the Mac review.

## Scope of the review for Claude

Please inspect this branch in read-only mode first. Report reproducible defects by severity with file, line, expected behavior, actual behavior, a minimal test and a proposed fix. Distinguish observed failures from risks and identify checks that require a physical Mac.

1. Review the migration in `mac/Install.command`, `mac/install.py`, and `mac/runtime.py`. Confirm that a working Echo 11 environment or a directory named EchoMac 2 without a ready8 marker is reusable, that old files and seller profiles remain intact, and that launching twice starts one server. Check paths containing spaces, symlinks, relocatability of Python and native libraries, and failure recovery.
2. Check that normal startup cannot silently install packages or download weights. Test a complete cache, partial downloads, missing Qwen and missing Whisper. A user must explicitly request a missing model before the repair process runs.
3. Review audio boundaries, missed opening syllables, slow inference, overlapping turns, stop/reset races, manual corrections and stale advice. Check whether a customer asking for a hearing aid trial in noise can incorrectly trigger a price objection.
4. Review the three-sample seller enrollment, the uncertain speaker band, profile deletion, local HTTP access controls and session shutdown. No user recordings, profile vectors, credentials or runtime files belong in Git.
5. On Apple Silicon, verify the local AppleScript app, Chrome microphone permission, and MLX / sherpa-onnx compatibility. Measure time to first text and advice, speaker errors, and Greek transcription accuracy using consented non-sensitive test data. Report untested behavior clearly.

## Test boundaries

The installer upgrades an existing working Echo 8–12 Python environment. It is not a clean-machine bootstrapper. See `mac/README.txt` for operating instructions and `mac/CHECKS.txt` for earlier results. The portable installer simulation substitutes the model packages, Finder and AppleScript compiler. The JS regression harness uses scripted model replies and synthetic PCM. A green run does not establish real-world inference speed or accuracy. The failures in `audit/baseline.txt` refer to Echo 9.
