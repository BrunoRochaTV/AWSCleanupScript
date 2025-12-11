#!/usr/bin/env python3
"""
AWS Cost Cleanup HTML Report Generator
Converts JSON report to beautiful interactive HTML dashboard
"""

import json
import sys
from datetime import datetime
from pathlib import Path


def generate_html_report(json_file):
    """Generate HTML report from JSON file"""
    
    # Read JSON data
    with open(json_file, 'r') as f:
        data = json.load(f)
    
    summary = data.get('summary', {})
    findings = data.get('findings', [])
    scan_date = data.get('scan_date', datetime.now().isoformat())
    region = data.get('region', 'Unknown')
    
    # Group findings by category
    by_category = {}
    by_region = {}
    by_type = {}
    
    for finding in findings:
        category = finding['category']
        finding_region = finding['region']
        resource_type = finding['resource_type']
        
        if category not in by_category:
            by_category[category] = []
        by_category[category].append(finding)
        
        if finding_region not in by_region:
            by_region[finding_region] = []
        by_region[finding_region].append(finding)
        
        if resource_type not in by_type:
            by_type[resource_type] = []
        by_type[resource_type].append(finding)
    
    # Category colors and icons
    category_config = {
        'Storage': {'color': '#3498db', 'icon': '💾', 'bg': '#ebf5fb'},
        'Networking': {'color': '#9b59b6', 'icon': '🌐', 'bg': '#f4ecf7'},
        'Compute': {'color': '#e74c3c', 'icon': '⚡', 'bg': '#fadbd8'},
        'Database': {'color': '#f39c12', 'icon': '🗄️', 'bg': '#fef5e7'},
        'Monitoring': {'color': '#16a085', 'icon': '📊', 'bg': '#d1f2eb'},
        'Backup': {'color': '#27ae60', 'icon': '🔒', 'bg': '#d4efdf'}
    }
    
    # Generate HTML
    html = f"""
<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>AWS Cost Cleanup Report - {region}</title>
    <style>
        * {{
            margin: 0;
            padding: 0;
            box-sizing: border-box;
        }}
        
        body {{
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, 'Helvetica Neue', Arial, sans-serif;
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            min-height: 100vh;
            padding: 20px;
        }}
        
        .container {{
            max-width: 1400px;
            margin: 0 auto;
            background: white;
            border-radius: 20px;
            box-shadow: 0 20px 60px rgba(0,0,0,0.3);
            overflow: hidden;
        }}
        
        .header {{
            background: linear-gradient(135deg, #667eea 0%, #764ba2 100%);
            color: white;
            padding: 40px;
            text-align: center;
        }}
        
        .header h1 {{
            font-size: 2.5em;
            margin-bottom: 10px;
            font-weight: 700;
        }}
        
        .header .subtitle {{
            font-size: 1.2em;
            opacity: 0.9;
        }}
        
        .summary-cards {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(280px, 1fr));
            gap: 20px;
            padding: 40px;
            background: #f8f9fa;
        }}
        
        .summary-card {{
            background: white;
            border-radius: 15px;
            padding: 30px;
            box-shadow: 0 4px 6px rgba(0,0,0,0.1);
            transition: transform 0.3s, box-shadow 0.3s;
        }}
        
        .summary-card:hover {{
            transform: translateY(-5px);
            box-shadow: 0 8px 15px rgba(0,0,0,0.2);
        }}
        
        .summary-card .icon {{
            font-size: 3em;
            margin-bottom: 15px;
        }}
        
        .summary-card .value {{
            font-size: 2.5em;
            font-weight: 700;
            color: #2c3e50;
            margin-bottom: 5px;
        }}
        
        .summary-card .label {{
            font-size: 1em;
            color: #7f8c8d;
            text-transform: uppercase;
            letter-spacing: 1px;
        }}
        
        .tabs {{
            display: flex;
            background: white;
            border-bottom: 2px solid #e0e0e0;
            padding: 0 40px;
            overflow-x: auto;
        }}
        
        .tab {{
            padding: 20px 30px;
            cursor: pointer;
            border: none;
            background: none;
            font-size: 1em;
            font-weight: 600;
            color: #7f8c8d;
            transition: all 0.3s;
            border-bottom: 3px solid transparent;
            white-space: nowrap;
        }}
        
        .tab:hover {{
            color: #667eea;
        }}
        
        .tab.active {{
            color: #667eea;
            border-bottom-color: #667eea;
        }}
        
        .tab-content {{
            display: none;
            padding: 40px;
        }}
        
        .tab-content.active {{
            display: block;
            animation: fadeIn 0.5s;
        }}
        
        @keyframes fadeIn {{
            from {{ opacity: 0; transform: translateY(20px); }}
            to {{ opacity: 1; transform: translateY(0); }}
        }}
        
        .category-section {{
            margin-bottom: 40px;
        }}
        
        .category-header {{
            display: flex;
            align-items: center;
            padding: 20px;
            border-radius: 10px;
            margin-bottom: 20px;
            cursor: pointer;
            transition: all 0.3s;
        }}
        
        .category-header:hover {{
            transform: translateX(5px);
        }}
        
        .category-header .icon {{
            font-size: 2em;
            margin-right: 15px;
        }}
        
        .category-header .title {{
            flex: 1;
            font-size: 1.5em;
            font-weight: 600;
        }}
        
        .category-header .cost {{
            font-size: 1.8em;
            font-weight: 700;
        }}
        
        .category-header .count {{
            background: rgba(0,0,0,0.1);
            padding: 5px 15px;
            border-radius: 20px;
            margin-left: 15px;
            font-weight: 600;
        }}
        
        .findings-list {{
            display: grid;
            gap: 15px;
        }}
        
        .finding-card {{
            background: white;
            border-left: 4px solid #ddd;
            border-radius: 10px;
            padding: 20px;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
            transition: all 0.3s;
        }}
        
        .finding-card:hover {{
            box-shadow: 0 4px 12px rgba(0,0,0,0.15);
            transform: translateX(5px);
        }}
        
        .finding-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            margin-bottom: 15px;
        }}
        
        .finding-type {{
            font-weight: 600;
            font-size: 1.1em;
            color: #2c3e50;
        }}
        
        .finding-cost {{
            text-align: right;
        }}
        
        .monthly-cost {{
            font-size: 1.5em;
            font-weight: 700;
            color: #e74c3c;
        }}
        
        .annual-cost {{
            font-size: 0.9em;
            color: #7f8c8d;
        }}
        
        .finding-resource {{
            background: #f8f9fa;
            padding: 8px 12px;
            border-radius: 5px;
            font-family: 'Courier New', monospace;
            font-size: 0.9em;
            margin-bottom: 10px;
            word-break: break-all;
        }}
        
        .finding-description {{
            color: #555;
            line-height: 1.6;
            margin-bottom: 10px;
        }}
        
        .finding-details {{
            background: #f8f9fa;
            padding: 15px;
            border-radius: 5px;
            margin-top: 10px;
            font-size: 0.9em;
        }}
        
        .detail-row {{
            display: flex;
            padding: 5px 0;
            border-bottom: 1px solid #e0e0e0;
        }}
        
        .detail-row:last-child {{
            border-bottom: none;
        }}
        
        .detail-label {{
            font-weight: 600;
            color: #7f8c8d;
            min-width: 150px;
        }}
        
        .detail-value {{
            color: #2c3e50;
            flex: 1;
        }}
        
        .region-badge {{
            display: inline-block;
            background: #667eea;
            color: white;
            padding: 4px 12px;
            border-radius: 15px;
            font-size: 0.85em;
            font-weight: 600;
            margin-left: 10px;
        }}
        
        .recommendation-banner {{
            background: #fff3cd;
            border-left: 4px solid #ffc107;
            padding: 15px 20px;
            border-radius: 5px;
            margin: 20px 0;
        }}
        
        .recommendation-banner strong {{
            color: #856404;
        }}
        
        .search-box {{
            margin-bottom: 30px;
        }}
        
        .search-input {{
            width: 100%;
            padding: 15px 20px;
            border: 2px solid #e0e0e0;
            border-radius: 10px;
            font-size: 1em;
            transition: all 0.3s;
        }}
        
        .search-input:focus {{
            outline: none;
            border-color: #667eea;
            box-shadow: 0 0 0 3px rgba(102, 126, 234, 0.1);
        }}
        
        .stats-grid {{
            display: grid;
            grid-template-columns: repeat(auto-fit, minmax(200px, 1fr));
            gap: 15px;
            margin-bottom: 30px;
        }}
        
        .stat-box {{
            background: white;
            padding: 20px;
            border-radius: 10px;
            border-left: 4px solid #667eea;
            box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        }}
        
        .stat-value {{
            font-size: 2em;
            font-weight: 700;
            color: #2c3e50;
        }}
        
        .stat-label {{
            color: #7f8c8d;
            font-size: 0.9em;
            margin-top: 5px;
        }}
        
        .footer {{
            background: #2c3e50;
            color: white;
            text-align: center;
            padding: 30px;
            margin-top: 40px;
        }}
        
        .backup-recommendation {{
            background: #d4edda;
            border-left: 4px solid #28a745;
        }}
        
        .export-buttons {{
            margin-bottom: 20px;
            display: flex;
            gap: 10px;
        }}
        
        .btn {{
            padding: 10px 20px;
            border: none;
            border-radius: 5px;
            font-weight: 600;
            cursor: pointer;
            transition: all 0.3s;
        }}
        
        .btn-primary {{
            background: #667eea;
            color: white;
        }}
        
        .btn-primary:hover {{
            background: #5568d3;
            transform: translateY(-2px);
            box-shadow: 0 4px 8px rgba(102, 126, 234, 0.3);
        }}
        
        @media print {{
            body {{
                background: white;
            }}
            .tabs, .export-buttons {{
                display: none;
            }}
            .tab-content {{
                display: block !important;
            }}
        }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>💰 AWS Cost Cleanup Report</h1>
            <div class="subtitle">
                {region} • Generated: {datetime.fromisoformat(scan_date).strftime('%B %d, %Y at %I:%M %p')}
            </div>
        </div>
        
        <div class="summary-cards">
            <div class="summary-card">
                <div class="icon">💵</div>
                <div class="value">${summary.get('monthly_savings', 0):,.2f}</div>
                <div class="label">Monthly Savings</div>
            </div>
            <div class="summary-card">
                <div class="icon">📅</div>
                <div class="value">${summary.get('annual_savings', 0):,.2f}</div>
                <div class="label">Annual Savings</div>
            </div>
            <div class="summary-card">
                <div class="icon">🔍</div>
                <div class="value">{summary.get('total_findings', 0)}</div>
                <div class="label">Total Findings</div>
            </div>
            <div class="summary-card">
                <div class="icon">🌍</div>
                <div class="value">{len(by_region)}</div>
                <div class="label">Regions Analyzed</div>
            </div>
        </div>
        
        <div class="tabs">
            <button class="tab active" onclick="showTab('category')">📊 By Category</button>
            <button class="tab" onclick="showTab('region')">🌍 By Region</button>
            <button class="tab" onclick="showTab('type')">📋 By Resource Type</button>
            <button class="tab" onclick="showTab('all')">📝 All Findings</button>
        </div>
"""
    
    # Category Tab
    html += """
        <div id="category-tab" class="tab-content active">
            <div class="export-buttons">
                <button class="btn btn-primary" onclick="window.print()">🖨️ Print Report</button>
            </div>
            <div class="search-box">
                <input type="text" class="search-input" placeholder="🔍 Search findings..." onkeyup="searchFindings(this.value)">
            </div>
"""
    
    # Sort categories by total cost
    sorted_categories = sorted(by_category.items(), 
                               key=lambda x: sum(f['monthly_cost'] for f in x[1]), 
                               reverse=True)
    
    for category, category_findings in sorted_categories:
        config = category_config.get(category, {'color': '#95a5a6', 'icon': '📦', 'bg': '#ecf0f1'})
        total_cost = sum(f['monthly_cost'] for f in category_findings)
        
        html += f"""
            <div class="category-section">
                <div class="category-header" style="background: {config['bg']}; border-left: 5px solid {config['color']};">
                    <span class="icon">{config['icon']}</span>
                    <span class="title" style="color: {config['color']};">{category}</span>
                    <span class="count">{len(category_findings)} items</span>
                    <span class="cost" style="color: {config['color']};">${total_cost:,.2f}/mo</span>
                </div>
                <div class="findings-list">
"""
        
        # Sort findings by cost
        for finding in sorted(category_findings, key=lambda x: x['monthly_cost'], reverse=True):
            card_class = "backup-recommendation" if finding['resource_type'] == 'EC2 Instance Missing Backup Tag' else "finding-card"
            
            html += f"""
                    <div class="{card_class}" style="border-left-color: {config['color']};" data-searchable="{json.dumps(finding).lower()}">
                        <div class="finding-header">
                            <div>
                                <div class="finding-type">{finding['resource_type']}</div>
                                <span class="region-badge">{finding['region']}</span>
                            </div>
"""
            
            if finding['monthly_cost'] > 0:
                html += f"""
                            <div class="finding-cost">
                                <div class="monthly-cost">${finding['monthly_cost']:,.2f}/mo</div>
                                <div class="annual-cost">${finding['annual_cost']:,.2f}/yr</div>
                            </div>
"""
            else:
                html += """
                            <div class="finding-cost">
                                <div class="monthly-cost" style="color: #27ae60; font-size: 1.2em;">📝 Recommendation</div>
                            </div>
"""
            
            html += f"""
                        </div>
                        <div class="finding-resource">
                            <strong>Resource:</strong> {finding['resource_id']}
                        </div>
                        <div class="finding-description">
                            {finding['description']}
                        </div>
"""
            
            # Add details if present
            if finding.get('details'):
                html += """
                        <div class="finding-details">
"""
                for key, value in finding['details'].items():
                    if key != 'recommendation':
                        display_key = key.replace('_', ' ').title()
                        html += f"""
                            <div class="detail-row">
                                <span class="detail-label">{display_key}:</span>
                                <span class="detail-value">{value}</span>
                            </div>
"""
                
                # Add recommendation prominently if it exists
                if 'recommendation' in finding['details']:
                    html += f"""
                            <div class="recommendation-banner" style="margin-top: 10px;">
                                <strong>💡 Recommendation:</strong> {finding['details']['recommendation']}
                            </div>
"""
                
                html += """
                        </div>
"""
            
            html += """
                    </div>
"""
        
        html += """
                </div>
            </div>
"""
    
    html += """
        </div>
"""
    
    # Region Tab
    html += """
        <div id="region-tab" class="tab-content">
            <div class="stats-grid">
"""
    
    for region_name, region_findings in sorted(by_region.items(), 
                                               key=lambda x: sum(f['monthly_cost'] for f in x[1]), 
                                               reverse=True):
        total_cost = sum(f['monthly_cost'] for f in region_findings)
        html += f"""
                <div class="stat-box">
                    <div class="stat-value">{len(region_findings)}</div>
                    <div class="stat-label">{region_name}</div>
                    <div class="stat-value" style="font-size: 1.2em; color: #e74c3c; margin-top: 10px;">
                        ${total_cost:,.2f}/mo
                    </div>
                </div>
"""
    
    html += """
            </div>
        </div>
"""
    
    # Resource Type Tab
    html += """
        <div id="type-tab" class="tab-content">
            <div class="stats-grid">
"""
    
    for type_name, type_findings in sorted(by_type.items(), 
                                           key=lambda x: sum(f['monthly_cost'] for f in x[1]), 
                                           reverse=True):
        total_cost = sum(f['monthly_cost'] for f in type_findings)
        html += f"""
                <div class="stat-box">
                    <div class="stat-value">{len(type_findings)}</div>
                    <div class="stat-label">{type_name}</div>
                    <div class="stat-value" style="font-size: 1.2em; color: #e74c3c; margin-top: 10px;">
                        ${total_cost:,.2f}/mo
                    </div>
                </div>
"""
    
    html += """
            </div>
        </div>
"""
    
    # All Findings Tab (simple list)
    html += """
        <div id="all-tab" class="tab-content">
            <div class="findings-list">
"""
    
    for finding in sorted(findings, key=lambda x: x['monthly_cost'], reverse=True):
        html += f"""
                <div class="finding-card">
                    <div class="finding-header">
                        <div>
                            <div class="finding-type">{finding['resource_type']}</div>
                            <span class="region-badge">{finding['region']}</span>
                        </div>
                        <div class="finding-cost">
                            <div class="monthly-cost">${finding['monthly_cost']:,.2f}/mo</div>
                        </div>
                    </div>
                    <div class="finding-resource">
                        <strong>Resource:</strong> {finding['resource_id']}
                    </div>
                    <div class="finding-description">
                        {finding['description']}
                    </div>
                </div>
"""
    
    html += """
            </div>
        </div>
"""
    
    # Footer and JavaScript
    html += f"""
        <div class="footer">
            <p><strong>AWS Cost Cleanup Analyzer</strong></p>
            <p>Report generated on {datetime.now().strftime('%B %d, %Y at %I:%M %p')}</p>
            <p style="margin-top: 10px; opacity: 0.8;">💡 Review all findings carefully before taking action</p>
        </div>
    </div>
    
    <script>
        function showTab(tabName) {{
            // Hide all tabs
            document.querySelectorAll('.tab-content').forEach(tab => {{
                tab.classList.remove('active');
            }});
            
            // Remove active class from all tab buttons
            document.querySelectorAll('.tab').forEach(btn => {{
                btn.classList.remove('active');
            }});
            
            // Show selected tab
            document.getElementById(tabName + '-tab').classList.add('active');
            event.target.classList.add('active');
        }}
        
        function searchFindings(query) {{
            const findings = document.querySelectorAll('[data-searchable]');
            const searchLower = query.toLowerCase();
            
            findings.forEach(finding => {{
                const content = finding.getAttribute('data-searchable');
                if (content.includes(searchLower)) {{
                    finding.style.display = 'block';
                }} else {{
                    finding.style.display = 'none';
                }}
            }});
        }}
    </script>
</body>
</html>
"""
    
    # Write HTML file
    output_file = json_file.replace('.json', '.html')
    with open(output_file, 'w') as f:
        f.write(html)
    
    print(f"✅ HTML report generated: {output_file}")
    return output_file


def main():
    if len(sys.argv) < 2:
        print("Usage: python generate_html_report.py <json_report_file>")
        print("\nExample:")
        print("  python generate_html_report.py aws_cleanup_report_us-east-1_20241211_120000.json")
        sys.exit(1)
    
    json_file = sys.argv[1]
    
    if not Path(json_file).exists():
        print(f"❌ Error: File '{json_file}' not found")
        sys.exit(1)
    
    try:
        output_file = generate_html_report(json_file)
        print(f"\n🌐 Open the report in your browser:")
        print(f"   file://{Path(output_file).absolute()}")
    except Exception as e:
        print(f"❌ Error generating report: {e}")
        sys.exit(1)


if __name__ == '__main__':
    main()
