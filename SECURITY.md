# Reporting Security Issues

We take security seriously. If you believe you have found a security issue
in this project, **please do not create a public GitHub issue**.

Instead, report it directly to AWS Security via the
[AWS vulnerability reporting page](https://aws.amazon.com/security/vulnerability-reporting/)
or by emailing **aws-security@amazon.com**.

Please do **not** create a public GitHub issue for security vulnerabilities.

## Scope

In-scope security issues include:
- Unauthorized access to deployed AVDG resources
- Privilege escalation in deployed Lambdas
- Credential leakage
- Vulnerabilities in dependencies bundled into Lambda runtime images

Out-of-scope (please use the [issue tracker](https://github.com/aws-samples/aws-bedrock-video-demo-generator/issues)):
- General usability bugs
- Feature requests
- Documentation issues
- Operational issues with Bedrock, AgentCore, or other AWS services themselves
  (use AWS Support for those)

## Accepted residual risks

See [`infra/SECURITY-NOTES.md`](infra/SECURITY-NOTES.md) for known residual risks
in the build chain that have been reviewed and accepted.
