---
name: Bug report
about: Create a report to help us improve
title: ''
labels: bug
assignees: ''

---

**Describe the bug**
A clear and concise description of what the bug is.

**To reproduce**
Steps to reproduce the behavior:
1. Deploy with `bash scripts/bootstrap.sh`
2. Submit a demo for URL '...'
3. See error

**Expected behavior**
What you expected to happen.

**Actual behavior**
What actually happened. Include CloudWatch Log lines if relevant (redact account IDs, ARNs, or other sensitive identifiers).

**Environment**
- AWS region: [e.g. us-east-1]
- Region used for Bedrock model access: [e.g. us-east-1]
- AWS CDK version: [run `npx cdk --version` in the `infra/` directory]
- Node version: [run `node -v`]
- Python version: [run `python3 --version`]

**Additional context**
Add any other context about the problem here.
