#!/usr/bin/env python3
"""
AWS Cost Cleanup Analyzer
Scans AWS resources for cleanup opportunities and estimates cost savings
"""

import boto3
import json
import csv
from datetime import datetime, timedelta
from collections import defaultdict
from typing import Dict, List, Tuple
import argparse


from pathlib import Path


class AWSCostAnalyzer:
    def __init__(self, region='us-east-1', profile=None, dry_run=True):
        self.region = region
        self.dry_run = dry_run
        self.session = boto3.Session(profile_name=profile, region_name=region)
        self.findings = []
        self.total_savings = 0.0
        
        # AWS Pricing (approximate monthly costs in USD)
        self.pricing = {
            'eip_unattached': 3.60,  # per month
            'nat_gateway': 32.40,  # per month (0.045/hour)
            'alb': 22.50,  # base cost per month
            'nlb': 32.40,  # base cost per month
            'clb': 18.00,  # per month
            'vpn_connection': 36.00,  # per month (0.05/hour)
            'ebs_gp3': 0.08,  # per GB-month
            'ebs_gp2': 0.10,  # per GB-month
            'ebs_io1': 0.125,  # per GB-month
            'ebs_io2': 0.125,  # per GB-month
            'ebs_st1': 0.045,  # per GB-month
            'ebs_sc1': 0.015,  # per GB-month
            'ebs_standard': 0.05,  # per GB-month
            'snapshot': 0.05,  # per GB-month
            's3_standard': 0.023,  # per GB-month
            's3_ia': 0.0125,  # per GB-month
            'efs': 0.30,  # per GB-month
            'ami_storage': 0.05,  # per GB-month (snapshot storage)
        }

    def add_finding(self, category: str, resource_type: str, resource_id: str, 
                   description: str, monthly_cost: float, details: dict = None):
        """Add a finding to the results"""
        finding = {
            'category': category,
            'resource_type': resource_type,
            'resource_id': resource_id,
            'description': description,
            'monthly_cost': round(monthly_cost, 2),
            'annual_cost': round(monthly_cost * 12, 2),
            'region': self.region,
            'details': details or {}
        }
        self.findings.append(finding)
        self.total_savings += monthly_cost

    def scan_elastic_ips(self):
        """Scan for unattached Elastic IPs"""
        ec2 = self.session.client('ec2')
        
        try:
            response = ec2.describe_addresses()
            for eip in response.get('Addresses', []):
                if 'InstanceId' not in eip and 'NetworkInterfaceId' not in eip:
                    self.add_finding(
                        category='Networking',
                        resource_type='Elastic IP',
                        resource_id=eip.get('PublicIp', 'Unknown'),
                        description='Unattached Elastic IP (charged hourly)',
                        monthly_cost=self.pricing['eip_unattached'],
                        details={'allocation_id': eip.get('AllocationId')}
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning EIPs: {e}")

    def scan_nat_gateways(self):
        """Scan for potentially unused NAT Gateways"""
        ec2 = self.session.client('ec2')
        cloudwatch = self.session.client('cloudwatch')
        
        try:
            response = ec2.describe_nat_gateways(
                Filters=[{'Name': 'state', 'Values': ['available']}]
            )
            
            for nat in response.get('NatGateways', []):
                nat_id = nat['NatGatewayId']
                
                # Check CloudWatch metrics for activity (last 7 days)
                end_time = datetime.now()
                start_time = end_time - timedelta(days=7)
                
                try:
                    metrics = cloudwatch.get_metric_statistics(
                        Namespace='AWS/NATGateway',
                        MetricName='BytesOutToDestination',
                        Dimensions=[{'Name': 'NatGatewayId', 'Value': nat_id}],
                        StartTime=start_time,
                        EndTime=end_time,
                        Period=86400,  # 1 day
                        Statistics=['Sum']
                    )
                    
                    total_bytes = sum(dp['Sum'] for dp in metrics.get('Datapoints', []))
                    
                    if total_bytes < 1_000_000:  # Less than 1MB in 7 days
                        self.add_finding(
                            category='Networking',
                            resource_type='NAT Gateway',
                            resource_id=nat_id,
                            description='Low/No traffic NAT Gateway in last 7 days',
                            monthly_cost=self.pricing['nat_gateway'],
                            details={
                                'vpc_id': nat.get('VpcId'),
                                'subnet_id': nat.get('SubnetId'),
                                'bytes_out_7d': total_bytes
                            }
                        )
                except:
                    # If can't get metrics, still flag for review
                    pass
                    
        except Exception as e:
            print(f"  ⚠️  Error scanning NAT Gateways: {e}")

    def scan_load_balancers(self):
        """Scan for unused Load Balancers"""
        
        # ELBv2 (ALB/NLB)
        try:
            elbv2 = self.session.client('elbv2')
            response = elbv2.describe_load_balancers()
            
            for lb in response.get('LoadBalancers', []):
                lb_arn = lb['LoadBalancerArn']
                lb_name = lb['LoadBalancerName']
                lb_type = lb['Type']
                
                # Check target groups
                tg_response = elbv2.describe_target_groups(LoadBalancerArn=lb_arn)
                
                has_healthy_targets = False
                for tg in tg_response.get('TargetGroups', []):
                    health = elbv2.describe_target_health(TargetGroupArn=tg['TargetGroupArn'])
                    if any(t['TargetHealth']['State'] == 'healthy' 
                          for t in health.get('TargetHealthDescriptions', [])):
                        has_healthy_targets = True
                        break
                
                if not has_healthy_targets:
                    cost = self.pricing['alb'] if lb_type == 'application' else self.pricing['nlb']
                    self.add_finding(
                        category='Compute',
                        resource_type=f'{lb_type.upper()} Load Balancer',
                        resource_id=lb_name,
                        description='Load Balancer with no healthy targets',
                        monthly_cost=cost,
                        details={
                            'dns_name': lb.get('DNSName'),
                            'scheme': lb.get('Scheme'),
                            'vpc_id': lb.get('VpcId')
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning ALB/NLB: {e}")
        
        # Classic Load Balancers
        try:
            elb = self.session.client('elb')
            response = elb.describe_load_balancers()
            
            for lb in response.get('LoadBalancerDescriptions', []):
                lb_name = lb['LoadBalancerName']
                
                if not lb.get('Instances'):
                    self.add_finding(
                        category='Compute',
                        resource_type='Classic Load Balancer',
                        resource_id=lb_name,
                        description='Classic Load Balancer with no instances',
                        monthly_cost=self.pricing['clb'],
                        details={
                            'dns_name': lb.get('DNSName'),
                            'vpc_id': lb.get('VPCId')
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning Classic LB: {e}")

    def scan_ebs_volumes(self):
        """Scan for unattached EBS volumes"""
        ec2 = self.session.client('ec2')
        
        try:
            response = ec2.describe_volumes(
                Filters=[{'Name': 'status', 'Values': ['available']}]
            )
            
            for volume in response.get('Volumes', []):
                volume_id = volume['VolumeId']
                size = volume['Size']
                volume_type = volume['VolumeType']
                
                cost_per_gb = self.pricing.get(f'ebs_{volume_type}', 0.08)
                monthly_cost = size * cost_per_gb
                
                self.add_finding(
                    category='Storage',
                    resource_type='EBS Volume',
                    resource_id=volume_id,
                    description=f'Unattached {volume_type} volume ({size} GB)',
                    monthly_cost=monthly_cost,
                    details={
                        'size_gb': size,
                        'volume_type': volume_type,
                        'created': volume['CreateTime'].isoformat()
                    }
                )
        except Exception as e:
            print(f"  ⚠️  Error scanning EBS volumes: {e}")

    def scan_ebs_snapshots(self):
        """Scan for old EBS snapshots"""
        ec2 = self.session.client('ec2')
        
        try:
            response = ec2.describe_snapshots(OwnerIds=['self'])
            
            # Get all running instances and their backup tags
            instances_response = ec2.describe_instances(
                Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
            )
            
            # Map volume IDs to instance info and backup tags
            volume_to_instance = {}
            for reservation in instances_response.get('Reservations', []):
                for instance in reservation.get('Instances', []):
                    instance_id = instance['InstanceId']
                    
                    # Check for backup tag - Key: AWS-Backup, Value: daily-07
                    has_backup_tag = False
                    backup_tag_value = None
                    for tag in instance.get('Tags', []):
                        if tag['Key'] == 'AWS-Backup' and tag.get('Value') == 'daily-07':
                            has_backup_tag = True
                            backup_tag_value = 'daily-07'
                        elif tag['Key'] == 'aws:backup:source-resource':
                            # Also support AWS Backup service tag
                            has_backup_tag = True
                            backup_tag_value = 'AWS Backup Service'
                    
                    # Map all volumes from this instance
                    for bdm in instance.get('BlockDeviceMappings', []):
                        if 'Ebs' in bdm:
                            volume_id = bdm['Ebs']['VolumeId']
                            volume_to_instance[volume_id] = {
                                'instance_id': instance_id,
                                'has_backup_tag': has_backup_tag,
                                'backup_tag_value': backup_tag_value
                            }
            
            for snapshot in response.get('Snapshots', []):
                snapshot_id = snapshot['SnapshotId']
                start_time = snapshot['StartTime'].replace(tzinfo=None)
                size = snapshot['VolumeSize']
                volume_id = snapshot.get('VolumeId', 'unknown')
                
                age_days = (datetime.now() - start_time).days
                
                # Determine age threshold based on instance status
                if volume_id in volume_to_instance:
                    # Volume belongs to running instance
                    instance_info = volume_to_instance[volume_id]
                    
                    if instance_info['has_backup_tag']:
                        # Running instance with backup tag: keep snapshots < 7 days
                        age_threshold = 7
                        description_suffix = f"(instance {instance_info['instance_id']} has backup tag: AWS-Backup={instance_info['backup_tag_value']})"
                    else:
                        # Running instance without backup tag: suggest adding tag
                        if age_days > 7:
                            self.add_finding(
                                category='Backup',
                                resource_type='EC2 Instance Missing Backup Tag',
                                resource_id=instance_info['instance_id'],
                                description=f'Running instance without backup tag - consider adding tag Key: "AWS-Backup" Value: "daily-07"',
                                monthly_cost=0,  # No direct cost, but recommendation
                                details={
                                    'instance_id': instance_info['instance_id'],
                                    'recommendation': 'Add tag with Key: "AWS-Backup" and Value: "daily-07"',
                                    'old_snapshots': f'{age_days} days old snapshot exists (snap: {snapshot_id})'
                                }
                            )
                        age_threshold = 7
                        description_suffix = f"(instance {instance_info['instance_id']} missing backup tag)"
                else:
                    # Volume doesn't belong to any running instance
                    age_threshold = 365
                    description_suffix = "(no running instance found)"
                
                if age_days > age_threshold:
                    monthly_cost = size * self.pricing['snapshot']
                    
                    self.add_finding(
                        category='Storage',
                        resource_type='EBS Snapshot',
                        resource_id=snapshot_id,
                        description=f'Old snapshot ({age_days} days, {size} GB) {description_suffix}',
                        monthly_cost=monthly_cost,
                        details={
                            'size_gb': size,
                            'age_days': age_days,
                            'age_threshold': age_threshold,
                            'volume_id': volume_id,
                            'description': snapshot.get('Description', 'N/A')
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning snapshots: {e}")

    def scan_stopped_instances(self):
        """Scan for stopped EC2 instances (still paying for EBS)"""
        ec2 = self.session.client('ec2')
        
        try:
            response = ec2.describe_instances(
                Filters=[{'Name': 'instance-state-name', 'Values': ['stopped']}]
            )
            
            for reservation in response.get('Reservations', []):
                for instance in reservation.get('Instances', []):
                    instance_id = instance['InstanceId']
                    
                    # Calculate EBS costs
                    ebs_cost = 0
                    total_storage = 0
                    for bdm in instance.get('BlockDeviceMappings', []):
                        if 'Ebs' in bdm:
                            volume_id = bdm['Ebs']['VolumeId']
                            vol_info = ec2.describe_volumes(VolumeIds=[volume_id])
                            for vol in vol_info.get('Volumes', []):
                                size = vol['Size']
                                vol_type = vol['VolumeType']
                                total_storage += size
                                cost_per_gb = self.pricing.get(f'ebs_{vol_type}', 0.08)
                                ebs_cost += size * cost_per_gb
                    
                    if ebs_cost > 0:
                        name_tag = next((t['Value'] for t in instance.get('Tags', []) 
                                       if t['Key'] == 'Name'), 'N/A')
                        
                        self.add_finding(
                            category='Compute',
                            resource_type='Stopped EC2 Instance',
                            resource_id=instance_id,
                            description=f'Stopped instance with attached EBS ({total_storage} GB)',
                            monthly_cost=ebs_cost,
                            details={
                                'name': name_tag,
                                'instance_type': instance.get('InstanceType'),
                                'total_storage_gb': total_storage
                            }
                        )
        except Exception as e:
            print(f"  ⚠️  Error scanning stopped instances: {e}")

    def scan_old_amis(self):
        """Scan for old AMIs with associated snapshots"""
        ec2 = self.session.client('ec2')
        
        try:
            # Get all running instances and their AMIs
            instances_response = ec2.describe_instances(
                Filters=[{'Name': 'instance-state-name', 'Values': ['running']}]
            )
            
            # Map AMI IDs to running instances with backup tags
            ami_to_instances = {}
            for reservation in instances_response.get('Reservations', []):
                for instance in reservation.get('Instances', []):
                    ami_id = instance.get('ImageId')
                    instance_id = instance['InstanceId']
                    
                    # Check for backup tag - Key: AWS-Backup, Value: daily-07
                    has_backup_tag = False
                    backup_tag_value = None
                    for tag in instance.get('Tags', []):
                        if tag['Key'] == 'AWS-Backup' and tag.get('Value') == 'daily-07':
                            has_backup_tag = True
                            backup_tag_value = 'daily-07'
                        elif tag['Key'] == 'aws:backup:source-resource':
                            # Also support AWS Backup service tag
                            has_backup_tag = True
                            backup_tag_value = 'AWS Backup Service'
                    
                    if ami_id not in ami_to_instances:
                        ami_to_instances[ami_id] = []
                    
                    ami_to_instances[ami_id].append({
                        'instance_id': instance_id,
                        'has_backup_tag': has_backup_tag,
                        'backup_tag_value': backup_tag_value
                    })
            
            response = ec2.describe_images(Owners=['self'])
            
            for ami in response.get('Images', []):
                ami_id = ami['ImageId']
                creation_date_str = ami.get('CreationDate')
                
                if creation_date_str:
                    creation_date = datetime.fromisoformat(creation_date_str.replace('Z', '+00:00'))
                    creation_date = creation_date.replace(tzinfo=None)
                    age_days = (datetime.now() - creation_date).days
                    
                    # Calculate snapshot storage
                    snapshot_size = 0
                    for bdm in ami.get('BlockDeviceMappings', []):
                        if 'Ebs' in bdm and 'SnapshotId' in bdm['Ebs']:
                            snapshot_id = bdm['Ebs']['SnapshotId']
                            try:
                                snap_info = ec2.describe_snapshots(SnapshotIds=[snapshot_id])
                                for snap in snap_info.get('Snapshots', []):
                                    snapshot_size += snap['VolumeSize']
                            except:
                                pass
                    
                    if snapshot_size == 0:
                        continue
                    
                    # Determine age threshold based on instance usage
                    if ami_id in ami_to_instances:
                        # AMI is used by running instances
                        instances = ami_to_instances[ami_id]
                        
                        # Check if any instance has backup tag
                        has_any_backup_tag = any(inst['has_backup_tag'] for inst in instances)
                        
                        if has_any_backup_tag:
                            # Running instance with backup tag: keep AMIs < 7 days
                            age_threshold = 7
                            instance_list = ', '.join([inst['instance_id'] for inst in instances])
                            description_suffix = f"(used by instances: {instance_list} with backup tag AWS-Backup=daily-07)"
                        else:
                            # Running instances without backup tags: suggest adding tag
                            for inst in instances:
                                self.add_finding(
                                    category='Backup',
                                    resource_type='EC2 Instance Missing Backup Tag',
                                    resource_id=inst['instance_id'],
                                    description=f'Running instance without backup tag - consider adding tag Key: "AWS-Backup" Value: "daily-07"',
                                    monthly_cost=0,
                                    details={
                                        'instance_id': inst['instance_id'],
                                        'ami_id': ami_id,
                                        'recommendation': 'Add tag with Key: "AWS-Backup" and Value: "daily-07"'
                                    }
                                )
                            age_threshold = 7
                            instance_list = ', '.join([inst['instance_id'] for inst in instances])
                            description_suffix = f"(used by instances: {instance_list} missing backup tags)"
                    else:
                        # AMI not used by any running instance
                        age_threshold = 365
                        description_suffix = "(not used by running instances)"
                    
                    if age_days > age_threshold:
                        monthly_cost = snapshot_size * self.pricing['ami_storage']
                        
                        self.add_finding(
                            category='Storage',
                            resource_type='Old AMI',
                            resource_id=ami_id,
                            description=f'Old AMI with snapshots ({age_days} days, {snapshot_size} GB) {description_suffix}',
                            monthly_cost=monthly_cost,
                            details={
                                'name': ami.get('Name', 'N/A'),
                                'age_days': age_days,
                                'age_threshold': age_threshold,
                                'snapshot_size_gb': snapshot_size
                            }
                        )
        except Exception as e:
            print(f"  ⚠️  Error scanning AMIs: {e}")

    def scan_vpn_connections(self):
        """Scan for VPN connections"""
        ec2 = self.session.client('ec2')
        
        try:
            response = ec2.describe_vpn_connections()
            
            for vpn in response.get('VpnConnections', []):
                if vpn['State'] == 'available':
                    vpn_id = vpn['VpnConnectionId']
                    
                    # Note: We can't easily determine if a VPN is "unused" without deep traffic analysis
                    # Flag for manual review
                    self.add_finding(
                        category='Networking',
                        resource_type='VPN Connection',
                        resource_id=vpn_id,
                        description='VPN Connection (review if still needed)',
                        monthly_cost=self.pricing['vpn_connection'],
                        details={
                            'type': vpn.get('Type'),
                            'customer_gateway_id': vpn.get('CustomerGatewayId')
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning VPN connections: {e}")

    def scan_s3_buckets(self):
        """Scan S3 buckets for optimization opportunities"""
        s3 = self.session.client('s3')
        cloudwatch = self.session.client('cloudwatch')
        
        try:
            response = s3.list_buckets()
            
            for bucket in response.get('Buckets', []):
                bucket_name = bucket['Name']
                
                try:
                    # Get bucket location
                    location = s3.get_bucket_location(Bucket=bucket_name)
                    bucket_region = location.get('LocationConstraint') or 'us-east-1'
                    
                    # Only analyze buckets in current region
                    if bucket_region != self.region and self.region != 'us-east-1':
                        continue
                    
                    # Check for lifecycle policy
                    has_lifecycle = False
                    try:
                        s3.get_bucket_lifecycle_configuration(Bucket=bucket_name)
                        has_lifecycle = True
                    except Exception as e:
                        # NoSuchLifecycleConfiguration or any other error means no lifecycle policy
                        if 'NoSuchLifecycleConfiguration' in str(e):
                            pass
                        else:
                            # Skip bucket if we can't check lifecycle (permissions, etc)
                            continue
                    
                    # Get bucket size from CloudWatch
                    end_time = datetime.now()
                    start_time = end_time - timedelta(days=1)
                    
                    try:
                        metrics = cloudwatch.get_metric_statistics(
                            Namespace='AWS/S3',
                            MetricName='BucketSizeBytes',
                            Dimensions=[
                                {'Name': 'BucketName', 'Value': bucket_name},
                                {'Name': 'StorageType', 'Value': 'StandardStorage'}
                            ],
                            StartTime=start_time,
                            EndTime=end_time,
                            Period=86400,
                            Statistics=['Average']
                        )
                        
                        if metrics.get('Datapoints'):
                            size_bytes = metrics['Datapoints'][0]['Average']
                            size_gb = size_bytes / (1024**3)
                            
                            if size_gb > 100 and not has_lifecycle:
                                monthly_cost = size_gb * self.pricing['s3_standard']
                                potential_savings = size_gb * (self.pricing['s3_standard'] - self.pricing['s3_ia']) * 0.5
                                
                                self.add_finding(
                                    category='Storage',
                                    resource_type='S3 Bucket',
                                    resource_id=bucket_name,
                                    description=f'Large bucket without lifecycle policy ({size_gb:.2f} GB)',
                                    monthly_cost=potential_savings,
                                    details={
                                        'size_gb': round(size_gb, 2),
                                        'current_cost': round(monthly_cost, 2),
                                        'recommendation': 'Add lifecycle policy to move old objects to IA/Glacier'
                                    }
                                )
                    except:
                        pass
                        
                except Exception as e:
                    print(f"  ⚠️  Error analyzing bucket {bucket_name}: {e}")
                    
        except Exception as e:
            print(f"  ⚠️  Error scanning S3 buckets: {e}")

    def scan_efs_filesystems(self):
        """Scan for EFS file systems"""
        efs = self.session.client('efs')
        
        try:
            response = efs.describe_file_systems()
            
            for fs in response.get('FileSystems', []):
                fs_id = fs['FileSystemId']
                size_gb = fs['SizeInBytes']['Value'] / (1024**3)
                
                if size_gb > 0:
                    monthly_cost = size_gb * self.pricing['efs']
                    
                    self.add_finding(
                        category='Storage',
                        resource_type='EFS File System',
                        resource_id=fs_id,
                        description=f'EFS file system ({size_gb:.2f} GB) - review if still needed',
                        monthly_cost=monthly_cost,
                        details={
                            'size_gb': round(size_gb, 2),
                            'name': fs.get('Name', 'N/A'),
                            'lifecycle_policies': len(fs.get('LifecyclePolicies', []))
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning EFS: {e}")

    def scan_rds_snapshots(self):
        """Scan for old manual RDS snapshots"""
        rds = self.session.client('rds')
        
        try:
            response = rds.describe_db_snapshots(SnapshotType='manual')
            
            snapshots = response.get('DBSnapshots', [])
            
            # Skip if no snapshots
            if not snapshots:
                return
            
            # Get timezone from first snapshot for cutoff calculation
            cutoff_date = datetime.now(snapshots[0]['SnapshotCreateTime'].tzinfo) - timedelta(days=90)
            
            for snapshot in snapshots:
                snapshot_id = snapshot['DBSnapshotIdentifier']
                create_time = snapshot['SnapshotCreateTime']
                allocated_storage = snapshot.get('AllocatedStorage', 0)
                
                if create_time < cutoff_date:
                    age_days = (datetime.now(create_time.tzinfo) - create_time).days
                    monthly_cost = allocated_storage * self.pricing['snapshot']
                    
                    self.add_finding(
                        category='Database',
                        resource_type='RDS Snapshot',
                        resource_id=snapshot_id,
                        description=f'Old manual RDS snapshot ({age_days} days, {allocated_storage} GB)',
                        monthly_cost=monthly_cost,
                        details={
                            'age_days': age_days,
                            'size_gb': allocated_storage,
                            'db_instance': snapshot.get('DBInstanceIdentifier', 'N/A')
                        }
                    )
        except Exception as e:
            print(f"  ⚠️  Error scanning RDS snapshots: {e}")

    def scan_cloudwatch_logs(self):
        """Scan for CloudWatch log groups without retention policies"""
        logs = self.session.client('logs')
        
        try:
            paginator = logs.get_paginator('describe_log_groups')
            
            for page in paginator.paginate():
                for log_group in page.get('logGroups', []):
                    log_group_name = log_group['logGroupName']
                    stored_bytes = log_group.get('storedBytes', 0)
                    
                    # Check if retention is not set (None means never expire)
                    if 'retentionInDays' not in log_group and stored_bytes > 1_000_000_000:  # > 1GB
                        size_gb = stored_bytes / (1024**3)
                        # CloudWatch Logs pricing: $0.50 per GB ingested, $0.03 per GB stored
                        monthly_cost = size_gb * 0.03
                        
                        self.add_finding(
                            category='Monitoring',
                            resource_type='CloudWatch Log Group',
                            resource_id=log_group_name,
                            description=f'Large log group without retention policy ({size_gb:.2f} GB)',
                            monthly_cost=monthly_cost,
                            details={
                                'size_gb': round(size_gb, 2),
                                'recommendation': 'Set retention policy (7, 30, 90, or 365 days)'
                            }
                        )
        except Exception as e:
            print(f"  ⚠️  Error scanning CloudWatch logs: {e}")

    def scan_all(self):
        """Run all scans"""
        if self.region != 'multi-region':
            print(f"\n{'='*60}")
            print(f"AWS Cost Cleanup Analyzer")
            print(f"Region: {self.region}")
            print(f"{'='*60}\n")
        
        scans = [
            ("Elastic IPs", self.scan_elastic_ips),
            ("NAT Gateways", self.scan_nat_gateways),
            ("Load Balancers", self.scan_load_balancers),
            ("EBS Volumes", self.scan_ebs_volumes),
            ("EBS Snapshots", self.scan_ebs_snapshots),
            ("Stopped EC2 Instances", self.scan_stopped_instances),
            ("Old AMIs", self.scan_old_amis),
            ("VPN Connections", self.scan_vpn_connections),
            ("S3 Buckets", self.scan_s3_buckets),
            ("EFS File Systems", self.scan_efs_filesystems),
            ("RDS Snapshots", self.scan_rds_snapshots),
            ("CloudWatch Log Groups", self.scan_cloudwatch_logs),
        ]
        
        for idx, (name, scan_func) in enumerate(scans, 1):
            print(f"🔍 [{idx:2d}/{len(scans)}] Scanning {name}...")
            try:
                scan_func()
            except Exception as e:
                print(f"  ⚠️  Error: {e}")

    def generate_report(self, output_format='text'):
        """Generate cost cleanup report"""
        if not self.findings:
            print("\n✅ No cleanup opportunities found!")
            return
        
        # Sort by monthly cost (highest first)
        self.findings.sort(key=lambda x: x['monthly_cost'], reverse=True)
        
        if output_format == 'json':
            return self._generate_json_report()
        elif output_format == 'csv':
            return self._generate_csv_report()
        else:
            return self._generate_text_report()

    def _generate_text_report(self):
        """Generate text report"""
        print(f"\n{'='*80}")
        print(f"COST CLEANUP REPORT")
        print(f"{'='*80}\n")
        
        # Summary by category
        by_category = defaultdict(float)
        by_type = defaultdict(list)
        
        for finding in self.findings:
            by_category[finding['category']] += finding['monthly_cost']
            by_type[finding['resource_type']].append(finding)
        
        print("📊 SUMMARY BY CATEGORY")
        print("-" * 80)
        for category, cost in sorted(by_category.items(), key=lambda x: x[1], reverse=True):
            print(f"{category:20s} ${cost:>10,.2f}/month  ${cost*12:>12,.2f}/year")
        
        print(f"\n{'TOTAL POTENTIAL SAVINGS':20s} ${self.total_savings:>10,.2f}/month  "
              f"${self.total_savings*12:>12,.2f}/year")
        
        print(f"\n{'='*80}")
        print(f"DETAILED FINDINGS ({len(self.findings)} items)")
        print(f"{'='*80}\n")
        
        for i, finding in enumerate(self.findings, 1):
            print(f"{i}. [{finding['category']}] {finding['resource_type']}")
            print(f"   Resource: {finding['resource_id']}")
            print(f"   Cost: ${finding['monthly_cost']:.2f}/month (${finding['annual_cost']:.2f}/year)")
            print(f"   Description: {finding['description']}")
            if finding['details']:
                print(f"   Details: {json.dumps(finding['details'], indent=11)}")
            print()
        
        return self.findings

    def _generate_json_report(self):
        """Generate JSON report"""
        report = {
            'scan_date': datetime.now().isoformat(),
            'region': self.region,
            'summary': {
                'total_findings': len(self.findings),
                'monthly_savings': round(self.total_savings, 2),
                'annual_savings': round(self.total_savings * 12, 2)
            },
            'findings': self.findings
        }
        
        output_file = f'aws_cleanup_report_{self.region}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.json'
        with open(output_file, 'w') as f:
            json.dump(report, f, indent=2)
        
        print(f"\n✅ JSON report saved to: {output_file}")
        
        # Also generate HTML report
        try:
            html_file = self._generate_html_from_json(report, output_file)
            print(f"✅ HTML report saved to: {html_file}")
            print(f"🌐 Open in browser: file://{Path(html_file).absolute()}")
        except Exception as e:
            print(f"⚠️  Could not generate HTML report: {e}")
        
        return report

    def _generate_csv_report(self):
        """Generate CSV report"""
        output_file = f'aws_cleanup_report_{self.region}_{datetime.now().strftime("%Y%m%d_%H%M%S")}.csv'
        
        with open(output_file, 'w', newline='') as f:
            fieldnames = ['category', 'resource_type', 'resource_id', 'description', 
                         'monthly_cost', 'annual_cost', 'region']
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            
            writer.writeheader()
            for finding in self.findings:
                row = {k: v for k, v in finding.items() if k in fieldnames}
                writer.writerow(row)
        
        print(f"\n✅ CSV report saved to: {output_file}")
        return self.findings

    def _generate_html_from_json(self, report_data, json_filename):
        """Generate HTML report from JSON data"""
        # Inline HTML generation to avoid external dependency
        summary = report_data.get('summary', {})
        findings = report_data.get('findings', [])
        scan_date = report_data.get('scan_date', datetime.now().isoformat())
        region = report_data.get('region', 'Unknown')
        
        # Group findings by category
        by_category = {}
        for finding in findings:
            category = finding['category']
            if category not in by_category:
                by_category[category] = []
            by_category[category].append(finding)
        
        # Category colors and icons
        category_config = {
            'Storage': {'color': '#3498db', 'icon': '💾', 'bg': '#ebf5fb'},
            'Networking': {'color': '#9b59b6', 'icon': '🌐', 'bg': '#f4ecf7'},
            'Compute': {'color': '#e74c3c', 'icon': '⚡', 'bg': '#fadbd8'},
            'Database': {'color': '#f39c12', 'icon': '🗄️', 'bg': '#fef5e7'},
            'Monitoring': {'color': '#16a085', 'icon': '📊', 'bg': '#d1f2eb'},
            'Backup': {'color': '#27ae60', 'icon': '🔒', 'bg': '#d4efdf'}
        }
        
        html_content = f"""<!DOCTYPE html>
<html><head><meta charset="UTF-8"><title>AWS Cost Report - {region}</title>
<style>
*{{margin:0;padding:0;box-sizing:border-box}}body{{font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Arial,sans-serif;background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);min-height:100vh;padding:20px}}.container{{max-width:1400px;margin:0 auto;background:white;border-radius:20px;box-shadow:0 20px 60px rgba(0,0,0,0.3);overflow:hidden}}.header{{background:linear-gradient(135deg,#667eea 0%,#764ba2 100%);color:white;padding:40px;text-align:center}}.header h1{{font-size:2.5em;margin-bottom:10px;font-weight:700}}.summary-cards{{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:20px;padding:40px;background:#f8f9fa}}.summary-card{{background:white;border-radius:15px;padding:30px;box-shadow:0 4px 6px rgba(0,0,0,0.1)}}.summary-card .icon{{font-size:3em;margin-bottom:15px}}.summary-card .value{{font-size:2.5em;font-weight:700;color:#2c3e50;margin-bottom:5px}}.summary-card .label{{font-size:1em;color:#7f8c8d;text-transform:uppercase;letter-spacing:1px}}.content{{padding:40px}}.category-section{{margin-bottom:40px}}.category-header{{display:flex;align-items:center;padding:20px;border-radius:10px;margin-bottom:20px}}.category-header .icon{{font-size:2em;margin-right:15px}}.category-header .title{{flex:1;font-size:1.5em;font-weight:600}}.category-header .cost{{font-size:1.8em;font-weight:700}}.category-header .count{{background:rgba(0,0,0,0.1);padding:5px 15px;border-radius:20px;margin-left:15px;font-weight:600}}.findings-list{{display:grid;gap:15px}}.finding-card{{background:white;border-left:4px solid;border-radius:10px;padding:20px;box-shadow:0 2px 4px rgba(0,0,0,0.1)}}.finding-header{{display:flex;justify-content:space-between;margin-bottom:15px}}.finding-type{{font-weight:600;font-size:1.1em;color:#2c3e50}}.monthly-cost{{font-size:1.5em;font-weight:700;color:#e74c3c}}.annual-cost{{font-size:0.9em;color:#7f8c8d}}.finding-resource{{background:#f8f9fa;padding:8px 12px;border-radius:5px;font-family:'Courier New',monospace;font-size:0.9em;margin-bottom:10px;word-break:break-all}}.finding-description{{color:#555;line-height:1.6}}.region-badge{{display:inline-block;background:#667eea;color:white;padding:4px 12px;border-radius:15px;font-size:0.85em;font-weight:600;margin-left:10px}}.backup-recommendation{{background:#d4edda;border-left-color:#28a745!important}}.footer{{background:#2c3e50;color:white;text-align:center;padding:30px;margin-top:40px}}
</style></head><body><div class="container">
<div class="header"><h1>💰 AWS Cost Cleanup Report</h1><div>{region} • {datetime.fromisoformat(scan_date).strftime('%B %d, %Y at %I:%M %p')}</div></div>
<div class="summary-cards">
<div class="summary-card"><div class="icon">💵</div><div class="value">${summary.get('monthly_savings', 0):,.2f}</div><div class="label">Monthly Savings</div></div>
<div class="summary-card"><div class="icon">📅</div><div class="value">${summary.get('annual_savings', 0):,.2f}</div><div class="label">Annual Savings</div></div>
<div class="summary-card"><div class="icon">🔍</div><div class="value">{summary.get('total_findings', 0)}</div><div class="label">Total Findings</div></div>
</div><div class="content">"""
        
        # Add findings by category
        sorted_categories = sorted(by_category.items(), 
                                   key=lambda x: sum(f['monthly_cost'] for f in x[1]), 
                                   reverse=True)
        
        for category, category_findings in sorted_categories:
            config = category_config.get(category, {'color': '#95a5a6', 'icon': '📦', 'bg': '#ecf0f1'})
            total_cost = sum(f['monthly_cost'] for f in category_findings)
            
            html_content += f"""<div class="category-section">
<div class="category-header" style="background:{config['bg']};border-left:5px solid {config['color']}">
<span class="icon">{config['icon']}</span><span class="title" style="color:{config['color']}">{category}</span>
<span class="count">{len(category_findings)} items</span><span class="cost" style="color:{config['color']}">${total_cost:,.2f}/mo</span>
</div><div class="findings-list">"""
            
            for finding in sorted(category_findings, key=lambda x: x['monthly_cost'], reverse=True):
                card_class = "backup-recommendation" if finding['resource_type'] == 'EC2 Instance Missing Backup Tag' else ""
                
                html_content += f"""<div class="finding-card {card_class}" style="border-left-color:{config['color']}">
<div class="finding-header"><div><div class="finding-type">{finding['resource_type']}</div>
<span class="region-badge">{finding['region']}</span></div>"""
                
                if finding['monthly_cost'] > 0:
                    html_content += f"""<div><div class="monthly-cost">${finding['monthly_cost']:,.2f}/mo</div>
<div class="annual-cost">${finding['annual_cost']:,.2f}/yr</div></div>"""
                else:
                    html_content += """<div><div class="monthly-cost" style="color:#27ae60;font-size:1.2em">📝 Recommendation</div></div>"""
                
                html_content += f"""</div><div class="finding-resource"><strong>Resource:</strong> {finding['resource_id']}</div>
<div class="finding-description">{finding['description']}</div></div>"""
            
            html_content += "</div></div>"
        
        html_content += f"""</div><div class="footer"><p><strong>AWS Cost Cleanup Analyzer</strong></p>
<p>Generated: {datetime.now().strftime('%B %d, %Y at %I:%M %p')}</p></div></div></body></html>"""
        
        # Write HTML file
        html_file = json_filename.replace('.json', '.html')
        with open(html_file, 'w') as f:
            f.write(html_content)
        
        return html_file


def main():
    parser = argparse.ArgumentParser(
        description='AWS Cost Cleanup Analyzer - Find unused resources and estimate savings'
    )
    parser.add_argument('--region', default='us-east-1', 
                       help='AWS region to scan (default: us-east-1)')
    parser.add_argument('--profile', help='AWS profile to use')
    parser.add_argument('--all-regions', action='store_true',
                       help='Scan all enabled regions')
    parser.add_argument('--format', choices=['text', 'json', 'csv'], 
                       default='text', help='Output format')
    
    args = parser.parse_args()
    
    if args.all_regions:
        # Get all regions
        print("\n🌍 Fetching list of all AWS regions...")
        ec2 = boto3.client('ec2', region_name='us-east-1')
        regions = [r['RegionName'] for r in ec2.describe_regions()['Regions']]
        
        print(f"✅ Found {len(regions)} regions to scan\n")
        
        all_findings = []
        total_savings = 0
        
        for idx, region in enumerate(regions, 1):
            print(f"\n{'='*80}")
            print(f"🔍 [{idx}/{len(regions)}] Scanning region: {region}")
            print(f"{'='*80}")
            
            analyzer = AWSCostAnalyzer(region=region, profile=args.profile)
            analyzer.scan_all()
            
            if analyzer.findings:
                all_findings.extend(analyzer.findings)
                total_savings += analyzer.total_savings
                print(f"✅ Found {len(analyzer.findings)} items in {region} (${analyzer.total_savings:.2f}/month)")
            else:
                print(f"✅ No cleanup opportunities found in {region}")
        
        # Generate combined report
        print(f"\n{'='*80}")
        print(f"📊 COMBINED MULTI-REGION REPORT")
        print(f"{'='*80}")
        print(f"Regions Scanned: {len(regions)}")
        print(f"Total Findings: {len(all_findings)}")
        print(f"Total Potential Savings: ${total_savings:.2f}/month (${total_savings*12:.2f}/year)")
        print(f"{'='*80}\n")
        
        # Create a summary analyzer to generate the final report
        if all_findings:
            summary_analyzer = AWSCostAnalyzer(region='multi-region', profile=args.profile)
            summary_analyzer.findings = all_findings
            summary_analyzer.total_savings = total_savings
            summary_analyzer.generate_report(output_format=args.format)
        
    else:
        analyzer = AWSCostAnalyzer(region=args.region, profile=args.profile)
        analyzer.scan_all()
        analyzer.generate_report(output_format=args.format)


if __name__ == '__main__':
    main()
