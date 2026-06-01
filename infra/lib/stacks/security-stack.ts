import * as cdk from "aws-cdk-lib";
import * as wafv2 from "aws-cdk-lib/aws-wafv2";
import { Construct } from "constructs";

interface SecurityStackProps extends cdk.StackProps {
  appName: string;
}

export class SecurityStack extends cdk.Stack {
  public readonly webAcl: wafv2.CfnWebACL;

  constructor(scope: Construct, id: string, props: SecurityStackProps) {
    super(scope, id, props);

    const { appName } = props;

    this.webAcl = new wafv2.CfnWebACL(this, "WebACL", {
      name: `${appName}-web-acl`,
      scope: "CLOUDFRONT",
      defaultAction: { allow: {} },
      visibilityConfig: {
        cloudWatchMetricsEnabled: true,
        metricName: `${appName}-waf`,
        sampledRequestsEnabled: true,
      },
      rules: [
        {
          name: "RateLimit",
          priority: 1,
          action: { block: {} },
          visibilityConfig: {
            cloudWatchMetricsEnabled: true,
            metricName: `${appName}-rate-limit`,
            sampledRequestsEnabled: true,
          },
          statement: {
            rateBasedStatement: {
              limit: 2000,
              aggregateKeyType: "IP",
            },
          },
        },
        {
          name: "AWSManagedRulesCommonRuleSet",
          priority: 2,
          // Count mode (not block): this managed group includes
          // SizeRestrictions_BODY (blocks bodies >8 KB) and XSS/SQLi
          // inspection. The PUT /api/demos/{id}/script payload carries a full
          // steps array (CSS selectors, alternate selectors, narration) that
          // can exceed 8 KB and contains selector syntax that can false-
          // positive on the XSS/SQLi rules. Running in Count first lets us
          // observe matches in CloudWatch without breaking script editing;
          // flip individual rules to block once metrics confirm no false
          // positives. See security-reports/threat-model-mitigations.md (T2).
          overrideAction: { count: {} },
          visibilityConfig: {
            cloudWatchMetricsEnabled: true,
            metricName: `${appName}-common-rules`,
            sampledRequestsEnabled: true,
          },
          statement: {
            managedRuleGroupStatement: {
              vendorName: "AWS",
              name: "AWSManagedRulesCommonRuleSet",
            },
          },
        },
        {
          name: "AWSManagedRulesKnownBadInputsRuleSet",
          priority: 3,
          // Count mode (not block) for the same rollout reason as the Common
          // rule set above — observe matches before enforcing to avoid
          // breaking legitimate script-edit payloads.
          overrideAction: { count: {} },
          visibilityConfig: {
            cloudWatchMetricsEnabled: true,
            metricName: `${appName}-bad-inputs`,
            sampledRequestsEnabled: true,
          },
          statement: {
            managedRuleGroupStatement: {
              vendorName: "AWS",
              name: "AWSManagedRulesKnownBadInputsRuleSet",
            },
          },
        },
      ],
    });
  }
}
