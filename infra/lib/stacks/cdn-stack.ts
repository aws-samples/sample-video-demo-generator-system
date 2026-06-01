import * as cdk from "aws-cdk-lib";
import * as cloudfront from "aws-cdk-lib/aws-cloudfront";
import * as origins from "aws-cdk-lib/aws-cloudfront-origins";
import * as s3 from "aws-cdk-lib/aws-s3";
import * as apigateway from "aws-cdk-lib/aws-apigateway";
import { Construct } from "constructs";

interface CdnStackProps extends cdk.StackProps {
  appName: string;
  restApi: apigateway.RestApi;
  frontendBucketArn: string;
  frontendBucketName: string;
  videoBucketArn: string;
  videoBucketName: string;
  // ARN of the CLOUDFRONT-scoped WAFv2 Web ACL to associate with the app
  // distribution. CLOUDFRONT-scoped ACLs attach via the distribution's
  // webAclId property (not a CfnWebACLAssociation).
  webAclArn: string;
}

export class CdnStack extends cdk.Stack {
  public readonly appDistribution: cloudfront.Distribution;
  public readonly videoDistribution: cloudfront.Distribution;

  constructor(scope: Construct, id: string, props: CdnStackProps) {
    super(scope, id, props);

    const { appName, restApi } = props;
    const { webAclArn } = props;

    // Import buckets by ARN to avoid cross-stack cyclic references
    const frontendBucket = s3.Bucket.fromBucketAttributes(this, "FrontendBucket", {
      bucketArn: props.frontendBucketArn,
      bucketName: props.frontendBucketName,
    });
    const videoBucket = s3.Bucket.fromBucketAttributes(this, "VideoBucket", {
      bucketArn: props.videoBucketArn,
      bucketName: props.videoBucketName,
    });

    // OAC for S3
    const oac = new cloudfront.S3OriginAccessControl(this, "OAC", {
      signing: cloudfront.Signing.SIGV4_ALWAYS,
    });

    // Access-log bucket for both CloudFront distributions. CloudFront requires
    // ACLs enabled on the destination bucket (it writes log files via the
    // awslogsdelivery account). We set objectOwnership=BUCKET_OWNER_PREFERRED
    // and block public access; SSL is enforced via bucket policy.
    const accessLogBucket = new s3.Bucket(this, "CloudFrontAccessLogs", {
      bucketName: `${appName}-cloudfront-logs-${this.account}`,
      encryption: s3.BucketEncryption.S3_MANAGED,
      blockPublicAccess: s3.BlockPublicAccess.BLOCK_ALL,
      objectOwnership: s3.ObjectOwnership.BUCKET_OWNER_PREFERRED,
      enforceSSL: true,
      lifecycleRules: [
        // CloudFront access logs cycle out after 90 days — long enough for
        // an incident review window, short enough to keep storage costs low.
        { expiration: cdk.Duration.days(90) },
      ],
      removalPolicy: cdk.RemovalPolicy.DESTROY,
      autoDeleteObjects: true,
    });

    // App Distribution (UI + API)
    const apiDomainName = `${restApi.restApiId}.execute-api.${this.region}.amazonaws.com`;

    this.appDistribution = new cloudfront.Distribution(this, "AppDistribution", {
      comment: `${appName} App Distribution`,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(frontendBucket, {
          originAccessControl: oac,
        }),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
      },
      additionalBehaviors: {
        "/api/*": {
          origin: new origins.HttpOrigin(apiDomainName, { originPath: "/prod" }),
          viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.HTTPS_ONLY,
          cachePolicy: cloudfront.CachePolicy.CACHING_DISABLED,
          originRequestPolicy: cloudfront.OriginRequestPolicy.ALL_VIEWER_EXCEPT_HOST_HEADER,
          allowedMethods: cloudfront.AllowedMethods.ALLOW_ALL,
        },
      },
      defaultRootObject: "index.html",
      // Associate the CLOUDFRONT-scoped WAFv2 Web ACL. The rate-limit rule
      // blocks (volumetric protection); the managed rule groups run in Count
      // mode (see security-stack.ts), so legitimate API/SPA traffic — including
      // the >8 KB script-edit payloads on PUT /api/demos/{id}/script — is not
      // blocked. Promote managed rules to block after observing CloudWatch
      // metrics. Without this association the Web ACL enforced nothing (T2).
      webAclId: webAclArn,
      errorResponses: [
        { httpStatus: 403, responseHttpStatus: 200, responsePagePath: "/index.html" },
        { httpStatus: 404, responseHttpStatus: 200, responsePagePath: "/index.html" },
      ],
      // Enforce TLS 1.2 minimum for viewer connections (cdk-nag CFR4).
      minimumProtocolVersion: cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
      // Enable access logging to a dedicated bucket (cdk-nag CFR3).
      enableLogging: true,
      logBucket: accessLogBucket,
      logFilePrefix: "app/",
      logIncludesCookies: false,
    });

    // Video Distribution (generated videos)
    this.videoDistribution = new cloudfront.Distribution(this, "VideoDistribution", {
      comment: `${appName} Video Distribution`,
      defaultBehavior: {
        origin: origins.S3BucketOrigin.withOriginAccessControl(videoBucket, {
          originAccessControl: oac,
        }),
        viewerProtocolPolicy: cloudfront.ViewerProtocolPolicy.REDIRECT_TO_HTTPS,
        cachePolicy: cloudfront.CachePolicy.CACHING_OPTIMIZED,
      },
      // Enforce TLS 1.2 minimum for viewer connections (cdk-nag CFR4).
      minimumProtocolVersion: cloudfront.SecurityPolicyProtocol.TLS_V1_2_2021,
      // Enable access logging to a dedicated bucket (cdk-nag CFR3).
      enableLogging: true,
      logBucket: accessLogBucket,
      logFilePrefix: "video/",
      logIncludesCookies: false,
    });

    new cdk.CfnOutput(this, "AppDistributionUrl", {
      value: `https://${this.appDistribution.distributionDomainName}`,
    });
    new cdk.CfnOutput(this, "VideoDistributionUrl", {
      value: `https://${this.videoDistribution.distributionDomainName}`,
    });

    // Add bucket policies for CloudFront OAC (required for imported buckets).
    // The bucket policy below is appended to the buckets imported from
    // storage-stack; we also include a Deny-non-TLS statement (cdk-nag S10)
    // because the imported bucket reference can't carry the enforceSSL flag.
    new s3.CfnBucketPolicy(this, "FrontendBucketPolicy", {
      bucket: props.frontendBucketName,
      policyDocument: {
        Statement: [
          {
            Sid: "DenyNonTLSAccess",
            Effect: "Deny",
            Principal: "*",
            Action: "s3:*",
            Resource: [props.frontendBucketArn, `${props.frontendBucketArn}/*`],
            Condition: { Bool: { "aws:SecureTransport": "false" } },
          },
          {
            Sid: "AllowCloudFrontOAC",
            Effect: "Allow",
            Principal: { Service: "cloudfront.amazonaws.com" },
            Action: "s3:GetObject",
            Resource: `${props.frontendBucketArn}/*`,
            Condition: {
              StringEquals: {
                "AWS:SourceArn": `arn:aws:cloudfront::${this.account}:distribution/${this.appDistribution.distributionId}`,
              },
            },
          },
        ],
      },
    });

    new s3.CfnBucketPolicy(this, "VideoBucketPolicy", {
      bucket: props.videoBucketName,
      policyDocument: {
        Statement: [
          {
            Sid: "DenyNonTLSAccess",
            Effect: "Deny",
            Principal: "*",
            Action: "s3:*",
            Resource: [props.videoBucketArn, `${props.videoBucketArn}/*`],
            Condition: { Bool: { "aws:SecureTransport": "false" } },
          },
          {
            Sid: "AllowCloudFrontOAC",
            Effect: "Allow",
            Principal: { Service: "cloudfront.amazonaws.com" },
            Action: "s3:GetObject",
            Resource: `${props.videoBucketArn}/*`,
            Condition: {
              StringEquals: {
                "AWS:SourceArn": `arn:aws:cloudfront::${this.account}:distribution/${this.videoDistribution.distributionId}`,
              },
            },
          },
        ],
      },
    });
  }
}
