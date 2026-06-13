import * as cdk from "aws-cdk-lib";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as s3deploy from "aws-cdk-lib/aws-s3-deployment";
import * as cloudfront from "aws-cdk-lib/aws-cloudfront";
import { Construct } from "constructs";

interface FrontendStackProps extends cdk.StackProps {
  appName: string;
  frontendBucket: s3.IBucket;
  distribution: cloudfront.IDistribution;
}

export class FrontendStack extends cdk.Stack {
  constructor(scope: Construct, id: string, props: FrontendStackProps) {
    super(scope, id, props);

    new s3deploy.BucketDeployment(this, "DeployFrontend", {
      sources: [s3deploy.Source.asset("../packages/frontend/dist")],
      destinationBucket: props.frontendBucket,
      distribution: props.distribution,
      distributionPaths: ["/*"],
    });
  }
}
