# Quick Start Guide

## 5-Minute Setup

### Step 1: Install Dependencies
```bash
pip install boto3
```

### Step 2: Configure AWS Credentials
```bash
# Option A: AWS CLI (recommended)
aws configure

# Option B: Environment Variables
export AWS_ACCESS_KEY_ID="your-access-key"
export AWS_SECRET_ACCESS_KEY="your-secret-key"
export AWS_DEFAULT_REGION="us-east-1"
```

### Step 3: Run the Script
```bash
python aws_cost_cleanup_analyzer.py
```

## Common Use Cases

### Case 1: Quick Single Region Scan
```bash
# Scan your default region
python aws_cost_cleanup_analyzer.py

# Scan a specific region
python aws_cost_cleanup_analyzer.py --region us-west-2
```

### Case 2: Complete Account Audit
```bash
# Scan all regions and export to JSON
python aws_cost_cleanup_analyzer.py --all-regions --format json

# This creates: aws_cleanup_report_us-east-1_YYYYMMDD_HHMMSS.json
```

### Case 3: Multiple AWS Accounts
```bash
# Production account
python aws_cost_cleanup_analyzer.py --profile prod --all-regions --format csv

# Development account
python aws_cost_cleanup_analyzer.py --profile dev --all-regions --format csv

# Staging account
python aws_cost_cleanup_analyzer.py --profile staging --all-regions --format csv
```

### Case 4: Automated Monthly Report
Create a cron job or scheduled task:

```bash
# Run on 1st of each month at 9 AM
0 9 1 * * /usr/bin/python3 /path/to/aws_cost_cleanup_analyzer.py --all-regions --format json >> /var/log/aws-cleanup.log 2>&1
```

## What to Look for First

### High-Impact Quick Wins

1. **Unattached EIPs** ($3.60/month each)
   - Usually safe to release immediately
   - Check if they're reserved for future use

2. **Unattached EBS Volumes** (varies by size)
   - Verify no data is needed
   - Create snapshot before deletion if unsure

3. **Stopped Instances** (paying for EBS)
   - Terminate if no longer needed
   - Consider converting to AMI if might reuse

4. **Unused NAT Gateways** ($32/month each)
   - High cost, often forgotten
   - Verify no private subnets depend on them

5. **Load Balancers with No Targets** ($18-32/month)
   - Quick to identify
   - Safe to delete if unused

### Medium-Impact Opportunities

6. **Old Snapshots** (varies by size)
   - Review retention policies
   - Keep recent + important milestones only

7. **S3 Buckets without Lifecycle** (varies)
   - Add policies to move to IA/Glacier
   - Can save 50%+ on storage

8. **Large CloudWatch Log Groups** (varies)
   - Set retention policies (7/30/90 days)
   - Immediate savings on old data

## Reading the Report

### Example Finding
```
1. [Storage] EBS Volume
   Resource: vol-0a1b2c3d4e5f6g7h8
   Cost: $80.00/month ($960.00/year)
   Description: Unattached gp3 volume (1000 GB)
   Details: {
              "size_gb": 1000,
              "volume_type": "gp3",
              "created": "2024-01-15T10:30:00"
            }
```

**What this means:**
- **Category**: Storage resource
- **Type**: EBS Volume
- **ID**: Use this to find the resource in AWS Console
- **Cost**: Current monthly and annual cost
- **Description**: Why it's flagged
- **Details**: Additional info to help you decide

### Decision Checklist

Before deleting ANY resource, ask:

- ✅ Is this resource tagged with owner/purpose?
- ✅ Is it part of a disaster recovery plan?
- ✅ Could it be needed for compliance/audit?
- ✅ Is it seasonal (used at specific times)?
- ✅ Have I checked with the resource owner?
- ✅ Have I created a backup/snapshot if needed?

## Expected Results

### Typical Findings (Medium-Sized Account)
- **10-20 unattached EBS volumes**: $200-500/month
- **2-5 unattached EIPs**: $7-18/month
- **1-2 idle NAT Gateways**: $32-64/month
- **50-100 old snapshots**: $100-300/month
- **5-10 large S3 buckets**: $500-2000/month (lifecycle optimization)

**Total typical savings: $839-2882/month ($10,068-34,584/year)**

### Large Account Potential
Accounts with 100+ resources often find:
- $5,000-15,000/month in cleanup opportunities
- $60,000-180,000/year in potential savings

## Next Steps After Running

### 1. Review the Report
- Sort by highest cost first
- Identify "no-brainer" deletions

### 2. Categorize Findings
- **Delete Now**: Obvious waste (unattached EIPs, old snapshots)
- **Investigate**: Need context (stopped instances, NAT gateways)
- **Optimize**: Can improve (S3 lifecycle, log retention)

### 3. Take Action
```bash
# Example: Delete unattached EIP
aws ec2 release-address --allocation-id eipalloc-12345678

# Example: Delete unattached volume (after snapshot)
aws ec2 create-snapshot --volume-id vol-12345678 --description "Backup before deletion"
aws ec2 delete-volume --volume-id vol-12345678

# Example: Delete old snapshot
aws ec2 delete-snapshot --snapshot-id snap-12345678
```

### 4. Set Up Automation
- Enable AWS Cost Anomaly Detection
- Set up Budget Alerts
- Schedule monthly scans
- Implement tagging policies

## Troubleshooting

### "No findings" but I know there are resources
```bash
# Check you're scanning the right region
aws ec2 describe-regions --query 'Regions[].RegionName'

# Use --all-regions to scan everywhere
python aws_cost_cleanup_analyzer.py --all-regions
```

### Permission errors
```bash
# Test your permissions
aws sts get-caller-identity
aws ec2 describe-volumes --max-results 1

# Apply the IAM policy from iam-policy.json
aws iam put-user-policy --user-name YourUser --policy-name CostCleanup --policy-document file://iam-policy.json
```

### Script runs but shows errors for some services
This is normal! The script attempts to scan all services, but:
- Some may not be available in your region
- You may not have permissions for all services
- Some services may not be in use

The script continues and reports what it can access.

## Integration Ideas

### Export to Spreadsheet
```bash
# Generate CSV
python aws_cost_cleanup_analyzer.py --format csv

# Open in Excel/Google Sheets
# Add columns for: Owner, Action Taken, Date Resolved
```

### Send Email Report
```bash
# Generate JSON report
python aws_cost_cleanup_analyzer.py --format json

# Use AWS SES or other email service to send
# (Requires additional scripting)
```

### Integrate with Slack/Teams
```bash
# Generate report and parse for high-value findings
python aws_cost_cleanup_analyzer.py --format json > report.json

# Send webhook to Slack with summary
# (Requires additional scripting)
```

## Support

Need help? Check:
1. README.md - Full documentation
2. AWS Documentation - https://docs.aws.amazon.com
3. Script output - Look for specific error messages

---

**Pro Tip**: Run this monthly and track your progress. Most teams see 20-40% cost reduction in the first 3 months! 🚀
