# Security Notes — `infra/`

## Canonical residuals registry

The project-wide registry of accepted security residuals lives at
[`aidlc-docs/construction/build-and-test/security-test-instructions.md`](../../aidlc-docs/construction/build-and-test/security-test-instructions.md)
(see the **Residual Risks (Accepted)** section).

That file is the source of truth — when adding, removing, or updating an
accepted residual, edit it there first. This file mirrors the infra-relevant
entry below for convenience.

---

## Known accepted risk: bundled `brace-expansion` in `aws-cdk-lib`

`npm audit` reports a moderate-severity DoS in `brace-expansion@5.0.x`
([GHSA-jxxr-4gwj-5jf2](https://github.com/advisories/GHSA-jxxr-4gwj-5jf2)).
The vulnerable copy is **bundled inside `aws-cdk-lib`** (CDK ships its
transitive dependencies as bundled files), which means `npm` overrides
cannot reach it.

### Why this is accepted

- `aws-cdk-lib` is build-time only. It runs in the developer's terminal
  or in CI during `cdk synth` / `cdk deploy`. It does not ship to Lambda
  or any production runtime.
- The vulnerability is a denial-of-service triggered by attacker-controlled
  glob patterns. CDK does not pass user-controlled input to glob expansion
  during synth.
- The fix requires the CDK team to update their bundled copy; track at
  https://github.com/aws/aws-cdk/issues for releases.

### How to re-evaluate

After each CDK release:

```bash
cd infra && npm install && npm audit --omit=dev
```

If a newer `aws-cdk-lib` minor/patch version drops the finding, no action
needed. If the finding migrates from build-time to a runtime path (i.e.
appears in a Lambda's bundled deps under `cdk.out.deploy/asset.*/`), it
must be remediated immediately.

---

## Other accepted residuals (not infra-specific)

For completeness, the project also tracks one other accepted residual that
does not affect `infra/` directly:

- **Frontend dev-only chain** (`vite` / `vitest` / `esbuild` /
  `@vitest/mocker` / `vite-node`) — moderate advisories that affect the
  local dev server and test runner only. Production builds
  (`npm run build`) and production audits (`npm audit --omit=dev`) are
  clean. Major-version upgrades to vite 8 / vitest 3 are tracked
  separately as a compatibility task.

See [`security-test-instructions.md`](../../aidlc-docs/construction/build-and-test/security-test-instructions.md)
for the full description and review cadence.
