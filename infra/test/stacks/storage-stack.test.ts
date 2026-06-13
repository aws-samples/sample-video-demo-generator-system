import * as cdk from "aws-cdk-lib";
import { Template } from "aws-cdk-lib/assertions";
import { StorageStack } from "../../lib/stacks/storage-stack";

describe("StorageStack", () => {
  let template: Template;

  beforeAll(() => {
    const app = new cdk.App();
    const stack = new StorageStack(app, "TestStorage", { appName: "test-app" });
    template = Template.fromStack(stack);
  });

  test("creates DynamoDB tables", () => {
    template.resourceCountIs("AWS::DynamoDB::Table", 8);
  });

  test("demo-requests table has correct key schema", () => {
    template.hasResourceProperties("AWS::DynamoDB::Table", {
      TableName: "test-app-demo-requests",
      KeySchema: [{ AttributeName: "requestId", KeyType: "HASH" }],
      BillingMode: "PAY_PER_REQUEST",
    });
  });

  test("creates S3 buckets", () => {
    template.resourceCountIs("AWS::S3::Bucket", 4);
  });

  test("video bucket has versioning enabled", () => {
    template.hasResourceProperties("AWS::S3::Bucket", {
      VersioningConfiguration: { Status: "Enabled" },
    });
  });

  test("all buckets block public access", () => {
    template.hasResourceProperties("AWS::S3::Bucket", {
      PublicAccessBlockConfiguration: {
        BlockPublicAcls: true,
        BlockPublicPolicy: true,
        IgnorePublicAcls: true,
        RestrictPublicBuckets: true,
      },
    });
  });
});
