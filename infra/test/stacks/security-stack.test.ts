import * as cdk from "aws-cdk-lib";
import { Match, Template } from "aws-cdk-lib/assertions";
import { SecurityStack } from "../../lib/stacks/security-stack";

describe("SecurityStack", () => {
  let template: Template;

  beforeAll(() => {
    const app = new cdk.App();
    const stack = new SecurityStack(app, "TestSecurity", { appName: "test-app" });
    template = Template.fromStack(stack);
  });

  test("creates WAF WebACL", () => {
    template.resourceCountIs("AWS::WAFv2::WebACL", 1);
  });

  test("WAF has rate limiting rule", () => {
    template.hasResourceProperties("AWS::WAFv2::WebACL", {
      Rules: Match.arrayWith([
        Match.objectLike({
          Statement: Match.objectLike({
            RateBasedStatement: Match.anyValue(),
          }),
        }),
      ]),
    });
  });

  test("creates WAF with correct scope", () => {
    template.hasResourceProperties("AWS::WAFv2::WebACL", {
      Scope: "CLOUDFRONT",
    });
  });
});
