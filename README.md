# AWS Cost Cleanup Analyzer

A comprehensive Python script that scans your AWS environment for unused and underutilized resources, estimates monthly and annual costs, and generates detailed cleanup reports.

## 🎯 What It Scans

### Networking Resources
- **Elastic IPs** - Unattached EIPs costing $3.60/month each
- **NAT Gateways** - Idle NAT Gateways costing ~$32/month + data processing
- **Load Balancers** - ALB/NLB/CLB with no healthy targets
- **VPN Connections** - Active VPN connections for review

### Compute Resources
- **Stopped EC2 Instances** - Instances still paying for attached EBS volumes
- **Old AMIs** - AMIs with snapshot storage costs

### Storage Resources
- **Unattached EBS Volumes** - Available volumes with full pricing
- **Old EBS Snapshots** - Snapshots older than 90 days
- **Old RDS Snapshots** - Manual RDS snapshots older than 90 days
- **S3 Buckets** - Large buckets without lifecycle policies
- **EFS File Systems** - All EFS usage for review

### Monitoring
- **CloudWatch Log Groups** - Large log groups without retention policies

## 📋 Requirements

- Python 3.7+
- AWS credentials configured (via AWS CLI, environment variables, or IAM role)
- Appropriate IAM permissions to read AWS resources

### Required IAM Permissions

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "ec2:Describe*",
        "elasticloadbalancing:Describe*",
        "s3:ListAllMyBuckets",
        "s3:GetBucketLocation",
        "s3:GetLifecycleConfiguration",
        "elasticfilesystem:DescribeFileSystems",
        "rds:DescribeDBSnapshots",
        "logs:DescribeLogGroups",
        "cloudwatch:GetMetricStatistics"
      ],
      "Resource": "*"
    }
  ]
}
```

## 🚀 Installation

```bash
# Clone or download the script
git clone <repo-url>
cd aws-cost-cleanup-analyzer

# Install dependencies
pip install -r requirements.txt

# Make script executable
chmod +x aws_cost_cleanup_analyzer.py
```

## 💻 Usage

### Basic Usage (Single Region)

```bash
# Scan default region (us-east-1)
python aws_cost_cleanup_analyzer.py

# Scan specific region
python aws_cost_cleanup_analyzer.py --region eu-west-1

# Use specific AWS profile
python aws_cost_cleanup_analyzer.py --profile production
```

### Multi-Region Scan

```bash
# Scan all enabled regions in your account
python aws_cost_cleanup_analyzer.py --all-regions
```

### Output Formats

```bash
# Text output (default, to console)
python aws_cost_cleanup_analyzer.py --format text

# JSON output (saved to file)
python aws_cost_cleanup_analyzer.py --format json

# CSV output (saved to file)
python aws_cost_cleanup_analyzer.py --format csv
```

### Advanced Examples

```bash
# Scan all regions in production account and save as JSON
python aws_cost_cleanup_analyzer.py \
  --profile production \
  --all-regions \
  --format json

# Scan specific region and save as CSV
python aws_cost_cleanup_analyzer.py \
  --region us-west-2 \
  --format csv
```

## 📊 Sample Output

```
================================================================================
AWS Cost Cleanup Analyzer
Region: us-east-1
================================================================================

🔍 Scanning Elastic IPs...
🔍 Scanning NAT Gateways...
🔍 Scanning Load Balancers...
🔍 Scanning EBS Volumes...
🔍 Scanning EBS Snapshots...
🔍 Scanning Stopped EC2 Instances...
🔍 Scanning Old AMIs...
🔍 Scanning VPN Connections...
🔍 Scanning S3 Buckets...
🔍 Scanning EFS File Systems...
🔍 Scanning RDS Snapshots...
🔍 Scanning CloudWatch Log Groups...

================================================================================
COST CLEANUP REPORT
================================================================================

📊 SUMMARY BY CATEGORY
--------------------------------------------------------------------------------
Storage              $   456.23/month  $   5,474.76/year
Networking           $   289.80/month  $   3,477.60/year
Compute              $   178.45/month  $   2,141.40/year
Database             $    89.12/month  $   1,069.44/year
Monitoring           $    12.67/month  $     152.04/year

TOTAL POTENTIAL SAVINGS $   1,026.27/month  $  12,315.24/year

================================================================================
DETAILED FINDINGS (23 items)
================================================================================

1. [Storage] EBS Volume
   Resource: vol-0a1b2c3d4e5f6g7h8
   Cost: $80.00/month ($960.00/year)
   Description: Unattached gp3 volume (1000 GB)
   Details: {
              "size_gb": 1000,
              "volume_type": "gp3",
              "created": "2024-01-15T10:30:00"
            }

2. [Networking] NAT Gateway
   Resource: nat-0x1y2z3a4b5c6d7e8
   Cost: $32.40/month ($388.80/year)
   Description: Low/No traffic NAT Gateway in last 7 days
   Details: {
              "vpc_id": "vpc-12345678",
              "subnet_id": "subnet-abcdef12",
              "bytes_out_7d": 512000
            }

[... more findings ...]
```

## 📁 Output Files

### JSON Format
```json
{
  "scan_date": "2024-12-11T10:30:00",
  "region": "us-east-1",
  "summary": {
    "total_findings": 23,
    "monthly_savings": 1026.27,
    "annual_savings": 12315.24
  },
  "findings": [
    {
      "category": "Storage",
      "resource_type": "EBS Volume",
      "resource_id": "vol-0a1b2c3d4e5f6g7h8",
      "description": "Unattached gp3 volume (1000 GB)",
      "monthly_cost": 80.00,
      "annual_cost": 960.00,
      "region": "us-east-1",
      "details": {
        "size_gb": 1000,
        "volume_type": "gp3",
        "created": "2024-01-15T10:30:00"
      }
    }
  ]
}
```

### CSV Format
Generates a CSV file with columns: category, resource_type, resource_id, description, monthly_cost, annual_cost, region

## 💰 Cost Estimation

The script uses approximate AWS pricing (USD):

| Resource | Cost |
|----------|------|
| Unattached EIP | $3.60/month |
| NAT Gateway | $32.40/month (base) |
| ALB | $22.50/month (base) |
| NLB | $32.40/month (base) |
| Classic LB | $18.00/month |
| VPN Connection | $36.00/month |
| EBS gp3 | $0.08/GB-month |
| EBS gp2 | $0.10/GB-month |
| EBS Snapshot | $0.05/GB-month |
| S3 Standard | $0.023/GB-month |
| EFS | $0.30/GB-month |
| CloudWatch Logs | $0.03/GB-month (storage) |

**Note:** Prices are approximate and may vary by region. Actual costs may include additional factors like data transfer, IOPS, and LCU charges.

## 🛡️ Safety Features

- **Read-Only Operations** - Script only reads AWS resources, never modifies or deletes
- **Dry-Run Mode** - All operations are safe and non-destructive
- **Error Handling** - Gracefully handles permission errors and API failures
- **Regional Isolation** - Scans regions independently

## ⚠️ Important Notes

1. **Not a Deletion Tool** - This script only identifies and reports resources. You must manually review and delete resources.

2. **Cost Estimates** - Prices are approximate based on standard AWS pricing. Actual costs may vary based on:
   - Region-specific pricing
   - Reserved instances / Savings Plans
   - Volume discounts
   - Additional features (IOPS, data transfer, etc.)

3. **Business Context** - Always consider business requirements before deleting:
   - Disaster recovery resources
   - Compliance requirements
   - Backup policies
   - Seasonal usage patterns

4. **CloudWatch Metrics** - NAT Gateway activity checks use 7-day windows. Low traffic doesn't always mean unused.

5. **S3 Lifecycle Recommendations** - Based on bucket size, not access patterns. Review your specific use case.

## 🔧 Customization

### Adjust Thresholds

Edit the script to customize:
- Age thresholds (currently 90 days for snapshots, 180 days for AMIs)
- Size minimums for S3 buckets
- Traffic thresholds for NAT Gateways
- CloudWatch metrics periods

### Add New Resource Types

The script is modular. Add new scan methods following the pattern:
```python
def scan_new_resource_type(self):
    """Scan for new resource type"""
    print("🔍 Scanning New Resources...")
    client = self.session.client('service-name')
    
    # Scan logic here
    
    self.add_finding(
        category='Category',
        resource_type='Resource Type',
        resource_id='resource-id',
        description='Description',
        monthly_cost=calculated_cost,
        details={'key': 'value'}
    )
```

## 📈 Best Practices

1. **Run Regularly** - Schedule monthly scans to catch accumulating waste
2. **Start Small** - Begin with one region to understand findings
3. **Verify Before Deleting** - Always check resource dependencies
4. **Tag Resources** - Use tags to track purpose and ownership
5. **Document Decisions** - Keep records of why resources are kept
6. **Set Alerts** - Use AWS Budgets to monitor unexpected costs

## 🤝 Contributing

Contributions welcome! Areas for improvement:
- Additional resource types (Lambda, DynamoDB, etc.)
- More accurate pricing from AWS Price List API
- Integration with AWS Cost Explorer
- Automated tagging of flagged resources
- CloudWatch dashboard creation

## 📝 License

MIT License - feel free to use and modify as needed.

## ⚡ Troubleshooting

### Permission Errors
```
Error: AccessDenied
```
**Solution:** Ensure your IAM user/role has the required read permissions listed above.

### No Findings in Region
```
✅ No cleanup opportunities found!
```
**Possible reasons:**
- Resources are in different regions
- All resources are actively used
- Cost thresholds not met

### CloudWatch Metrics Not Available
**Solution:** Some metrics may take 24-48 hours to appear for new resources.

## 📞 Support

For issues or questions:
1. Check AWS service quotas and limits
2. Verify IAM permissions
3. Review AWS service health dashboard
4. Check script output for specific error messages

---

**Remember:** This tool helps identify potential savings, but always apply business judgment before removing resources!
