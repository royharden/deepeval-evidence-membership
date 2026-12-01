# Evidence reference membership for DeepEval

Independent deterministic custom `BaseMetric` example, using the real DeepEval
public `LLMTestCase`, `measure`, `a_measure`, and `is_successful` interfaces.
It checks only whether an answer's `evidence_id` occurs in that case's `context`.
Reference membership **does not establish factual support**, answer correctness,
or citation quality. This is not an upstream bug fix or an LLM judge.

## Contract

`actual_output` must be one strict JSON object containing `evidence_id`.
`context` is a list of JSON objects, each containing a nonempty string
`evidence_id`. Extra fields in either object are ignored. IDs compare exactly,
without trimming, case folding, coercion or code evaluation. Whitespace-only
IDs are empty. Duplicate JSON keys and NaN/Infinity constants are rejected.
An empty context list permits no IDs; missing or malformed context fails closed.
`retrieval_context`, `expected_output`, and global allowlists are never consulted.
If both answer and context are invalid, the answer's failure takes precedence.

| Condition | Score | Stable reason |
| --- | ---: | --- |
| Allowed ID | 1 | `allowed_evidence_id` |
| Unknown ID | 0 | `unknown_evidence_id` |
| Missing ID | 0 | `missing_evidence_id` |
| Empty ID | 0 | `empty_evidence_id` |
| Wrong type | 0 | `wrong_type_evidence_id` |
| Malformed JSON | 0 | `malformed_json` |
| JSON outside object schema | 0 | `answer_not_object` |
| Invalid context | 0 | `invalid_context` |

All calls reset `score`, `success`, `reason`, and `error`. Parse/schema failures
set `error` to the stable reason; membership failures leave it `None`.
Async delegates to the same deterministic algorithm without suspension.
Use separate instances for parallel measurements; each instance stores its last
result. No keys, providers, models, hosted evaluation, or GPU are used.

## Reproduce (PowerShell, Python 3.11)

From this study's repository root, clone the public dependency in a sibling
directory and verify the exact commit before provisioning. Provisioning downloads
public packages. The test run uses an isolated offline environment.

```powershell
$pin = '90e230cbe916c73240a48312c494065a39bf52d1'
$upstream = '..\deepeval-evidence-upstream'
git clone --no-checkout https://github.com/confident-ai/deepeval.git $upstream
if ($LASTEXITCODE -ne 0) { throw 'DeepEval clone failed' }
git -C $upstream checkout --detach $pin
if ($LASTEXITCODE -ne 0 -or (git -C $upstream rev-parse HEAD) -ne $pin) {
    throw 'DeepEval pin verification failed'
}
py -3.11 -m venv .venv
if ($LASTEXITCODE -ne 0) { throw 'Virtual environment creation failed' }
.\.venv\Scripts\python.exe -m pip install -r requirements-lock.txt
if ($LASTEXITCODE -ne 0) { throw 'Dependency installation failed' }
.\.venv\Scripts\python.exe -m pip install --no-deps $upstream
if ($LASTEXITCODE -ne 0) { throw 'DeepEval installation failed' }
.\.venv\Scripts\python.exe run_tests.py
```

The verified source commit declares DeepEval 4.3.2. The package version in
`pyproject.toml` identifies the release version. The full commit is the
reference for reproducing this study.

The test runner clears the inherited environment using an OS-path allowlist,
redirects home/config/data/cache and DeepEval paths to a disposable directory,
changes working directory, disables dotenv loading and telemetry, and installs
a Python audit guard before importing DeepEval. Before that guarded phase it
resolves stdlib OS metadata (Windows may invoke `ver`), then disables the optional
urllib3 IPv6 loopback bind probe with process-local `socket.has_ipv6 = False`.
DNS, socket connect/send/bind,
and process launch attempts fail; unexpected attempts fail the run even if
the library catches the exception. Explicit external DNS and connection probes
must fail. This is a Python test boundary, not an OS sandbox for arbitrary native
code. No native provider transport is instantiated by this example.

The async tests drive the coroutine to completion directly, asserting it never
suspends; no event-loop socketpair or application listener is required.
Run through `run_tests.py`, not pytest/unittest directly: isolation must precede
DeepEval's import and plugin initialization.

All fixtures use fictitious IDs and handcrafted JSON. The test suite checks
the scoring matrix, state reset, context isolation, exact matching of literal
IDs, and the test runner's offline boundary.

## Attribution and terms

Roy Harden's Open Source Impact portfolio commissioned this independent study.
DeepEval is developed by Confident AI and its contributors and is installed as
a separate dependency. DeepEval's Apache-2.0 license applies to that dependency.
This study declares no separate reuse license. [Custom metric guide](https://deepeval.com/docs/metrics-custom) ? [Pinned BaseMetric](https://github.com/confident-ai/deepeval/blob/90e230cbe916c73240a48312c494065a39bf52d1/deepeval/metrics/base_metric.py) ? [DeepEval license at the verified commit](https://github.com/confident-ai/deepeval/blob/90e230cbe916c73240a48312c494065a39bf52d1/LICENSE.md)
