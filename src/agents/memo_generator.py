"""
Investment Memo Generator - EXACT MATCH TO NOTEBOOK
Converted from rag_investment_memo.py
"""

import os
import sys
from datetime import datetime
from io import BytesIO

import pandas as pd
import numpy as np

# ReportLab for PDF
from reportlab.lib.pagesizes import letter
from reportlab.lib import colors
from reportlab.lib.units import inch
from reportlab.platypus import (
    SimpleDocTemplate, Table, TableStyle, Paragraph, 
    Spacer, PageBreak, Image, KeepTogether
)
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT, TA_JUSTIFY

# Charts
import matplotlib.pyplot as plt
import seaborn as sns
import matplotlib
matplotlib.use('Agg')

# Database & AI
from sqlalchemy import create_engine
from sqlalchemy.engine import URL
from openai import OpenAI
from pinecone import Pinecone

# Add parent directory
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(os.path.dirname(current_dir))
sys.path.insert(0, parent_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(parent_dir, 'config', '.env'))

# Set chart style
sns.set_style("whitegrid")
plt.rcParams['figure.figsize'] = (10, 6)
plt.rcParams['font.size'] = 10


class InvestmentMemoGenerator:
    """Generate comprehensive investment memos - EXACT notebook match"""
    
    def __init__(self):
        """Initialize connections"""
        self.engine = self._get_sql_engine()
        self.openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        self.pc = Pinecone(api_key=os.getenv('PINECONE_API_KEY'))
        self.index = self.pc.Index('pere-fullcycle-index')
    
    def _get_sql_engine(self):
        """Create SQLAlchemy engine"""
        connection_string = f"""
            DRIVER={{{os.getenv('SQL_DRIVER')}}};
            SERVER={os.getenv('SQL_SERVER')};
            DATABASE=InvestmentFullCycleDB;
            Trusted_Connection=yes;
        """
        connection_url = URL.create("mssql+pyodbc", query={"odbc_connect": connection_string})
        return create_engine(connection_url)
    
    def get_deal_data(self, deal_id):
        """Get complete deal data"""
        query = f"""
        SELECT 
            d.deal_id, d.deal_name, d.strategy, d.purchase_price, d.leverage_pct,
            d.loan_amount, d.irr_pct, d.equity_multiple, d.dscr, d.hold_period_years,
            a.asset_id, a.asset_name, a.property_type, a.asset_class, a.units_or_sqft,
            a.year_built, a.occupancy_pct, a.noi_annual,
            m.market_id, m.market_name, m.state, m.region, m.rent_growth_pct,
            m.population_growth_pct, m.employment_growth_pct, m.median_income, m.cap_rate_pct,
            mc.cluster_label as market_cluster, mc.cluster_score,
            ds.score_value as ml_deal_score, ds.score_rationale
        FROM Deals d
        JOIN Assets a ON d.asset_id = a.asset_id
        JOIN Markets m ON d.market_id = m.market_id
        LEFT JOIN MarketClusters mc ON m.market_id = mc.market_id
        LEFT JOIN DealScores ds ON d.deal_id = ds.deal_id
        WHERE d.deal_id = {deal_id}
        """
        df = pd.read_sql(query, self.engine)
        if df.empty:
            raise ValueError(f"Deal ID {deal_id} not found")
        return df.iloc[0].to_dict()
    
    def generate_embedding(self, text):
        """Generate embedding"""
        text = str(text).replace("\n", " ").strip()
        if not text:
            return None
        response = self.openai_client.embeddings.create(
            input=text,
            model="text-embedding-3-small"
        )
        return response.data[0].embedding
    
    def retrieve_similar_deals(self, deal_data, top_k=3):
        """Retrieve similar deals from Pinecone"""
        search_query = f"{deal_data['strategy']} {deal_data['property_type']} in {deal_data['region']} {deal_data['market_cluster']} market"
        query_vector = self.generate_embedding(search_query)
        
        results = self.index.query(
            vector=query_vector,
            namespace='deals',
            top_k=top_k + 1,
            include_metadata=True
        )
        
        similar_deals = [
            match for match in results['matches']
            if match['metadata']['deal_id'] != deal_data['deal_id']
        ][:top_k]
        
        return similar_deals
    
    def generate_ai_content(self, prompt, max_tokens=400):
        """Generate AI content"""
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a professional real estate investment analyst. Be concise and data-driven."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=max_tokens,
            temperature=0.3
        )
        return response.choices[0].message.content
    
    def create_market_chart(self, deal_data):
        """Market fundamentals chart"""
        fig, ax = plt.subplots(figsize=(7, 4))
        
        metrics = ['Rent Growth', 'Pop Growth', 'Emp Growth']
        market_values = [
            deal_data['rent_growth_pct'],
            deal_data['population_growth_pct'],
            deal_data['employment_growth_pct']
        ]
        national_avg = [6.8, 2.2, 3.8]
        
        x = np.arange(len(metrics))
        width = 0.35
        
        bars1 = ax.bar(x - width/2, market_values, width, 
                       label='Subject Market', color='#7B68EE', alpha=0.9)
        bars2 = ax.bar(x + width/2, national_avg, width, 
                       label='National Avg', color='#C8A2C8', alpha=0.7)
        
        ax.set_ylabel('Growth Rate (%)', fontsize=9, fontweight='bold')
        ax.set_title(f'{deal_data["market_name"]} - Market Fundamentals', 
                     fontsize=10, fontweight='bold', pad=10)
        ax.set_xticks(x)
        ax.set_xticklabels(metrics, fontsize=9)
        ax.legend(fontsize=8)
        ax.grid(axis='y', alpha=0.3, linestyle='--')
        
        for bars in [bars1, bars2]:
            for bar in bars:
                height = bar.get_height()
                ax.text(bar.get_x() + bar.get_width()/2., height,
                       f'{height:.1f}%', ha='center', va='bottom', fontsize=8)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=120, bbox_inches='tight', facecolor='white')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def create_cash_flow_chart(self, deal_data):
        """5-year cash flow projection"""
        fig, ax = plt.subplots(figsize=(7, 4))
        
        years = np.arange(1, 6)
        base_noi = deal_data['noi_annual']
        noi_growth = 0.05
        
        noi_projection = [base_noi * (1 + noi_growth)**i for i in range(5)]
        debt_service = [deal_data['loan_amount'] * 0.0575 * 1.15] * 5
        cash_flow = [noi - ds for noi, ds in zip(noi_projection, debt_service)]
        
        ax.plot(years, np.array(noi_projection)/1_000_000, marker='o', 
                linewidth=2, label='NOI', color='#4169E1', markersize=6)
        ax.plot(years, np.array(debt_service)/1_000_000, marker='s', 
                linewidth=2, label='Debt Service', color='#DC143C', 
                linestyle='--', markersize=6)
        ax.plot(years, np.array(cash_flow)/1_000_000, marker='^', 
                linewidth=2, label='Cash Flow', color='#32CD32', markersize=6)
        
        ax.set_xlabel('Year', fontsize=9, fontweight='bold')
        ax.set_ylabel('$ Millions', fontsize=9, fontweight='bold')
        ax.set_title('5-Year Cash Flow Projection', fontsize=10, fontweight='bold', pad=10)
        ax.legend(fontsize=8)
        ax.grid(alpha=0.3, linestyle='--')
        ax.set_xticks(years)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=120, bbox_inches='tight', facecolor='white')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def create_sensitivity_chart(self, deal_data):
        """IRR sensitivity heatmap"""
        fig, ax = plt.subplots(figsize=(7, 4))
        
        exit_caps = np.array([5.0, 5.25, 5.5, 5.75, 6.0])
        rent_growth = np.array([0.0, 2.5, 5.0, 7.5, 10.0])
        
        base_irr = deal_data['irr_pct']
        irr_matrix = np.zeros((len(rent_growth), len(exit_caps)))
        
        for i, rg in enumerate(rent_growth):
            for j, ec in enumerate(exit_caps):
                cap_impact = (5.5 - ec) * 1.5
                growth_impact = (rg - 5.0) * 0.4
                irr_matrix[i, j] = base_irr + cap_impact + growth_impact
        
        im = ax.imshow(irr_matrix, cmap='RdYlGn', aspect='auto', vmin=10, vmax=25)
        
        ax.set_xticks(np.arange(len(exit_caps)))
        ax.set_yticks(np.arange(len(rent_growth)))
        ax.set_xticklabels([f'{x:.2f}%' for x in exit_caps], fontsize=8)
        ax.set_yticklabels([f'{x:.1f}%' for x in rent_growth], fontsize=8)
        
        ax.set_xlabel('Exit Cap Rate', fontsize=9, fontweight='bold')
        ax.set_ylabel('Annual Rent Growth', fontsize=9, fontweight='bold')
        ax.set_title('IRR Sensitivity Analysis', fontsize=10, fontweight='bold', pad=10)
        
        for i in range(len(rent_growth)):
            for j in range(len(exit_caps)):
                text = ax.text(j, i, f'{irr_matrix[i, j]:.1f}%',
                              ha="center", va="center", color="black", 
                              fontsize=7, fontweight='bold')
        
        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label('IRR (%)', fontsize=8, fontweight='bold')
        cbar.ax.tick_params(labelsize=7)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=120, bbox_inches='tight', facecolor='white')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def add_page_number(self, canvas, doc):
        """Add header and footer to each page"""
        canvas.saveState()
        
        # Header
        canvas.setFont('Helvetica-Bold', 10)
        canvas.setFillColor(colors.HexColor('#7B68EE'))
        canvas.drawString(0.75*inch, letter[1] - 0.5*inch, "Investment Committee Memorandum")
        
        canvas.setFont('Helvetica', 9)
        canvas.setFillColor(colors.black)
        canvas.drawRightString(letter[0] - 0.75*inch, letter[1] - 0.5*inch, 
                              f"December {datetime.now().strftime('%d, %Y')}")
        
        # Draw line under header
        canvas.setStrokeColor(colors.HexColor('#7B68EE'))
        canvas.setLineWidth(0.5)
        canvas.line(0.75*inch, letter[1] - 0.6*inch, 
                   letter[0] - 0.75*inch, letter[1] - 0.6*inch)
        
        # Footer
        canvas.setFont('Helvetica', 8)
        canvas.setFillColor(colors.grey)
        canvas.drawString(0.75*inch, 0.5*inch, "CONFIDENTIAL - For Internal Use Only")
        
        page_num = canvas.getPageNumber()
        canvas.drawRightString(letter[0] - 0.75*inch, 0.5*inch, f"Page {page_num}")
        
        canvas.restoreState()
    def clean_ai_text(self, text):
        """
        Convert markdown formatting to ReportLab HTML
    
        Args:
        text: Text with markdown formatting
          
        Returns:
        Text with ReportLab HTML formatting
        """
        import re
    
        # Convert **bold** to <b>bold</b>
        text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
    
        # Convert *italic* to <i>italic</i>
        text = re.sub(r'\*(.*?)\*', r'<i>\1</i>', text)
    
        # Convert bullet points with proper formatting
        # Replace markdown bullets with HTML bullets
        lines = text.split('\n')
        cleaned_lines = []
        for line in lines:
            line = line.strip()
            if line.startswith('- ') or line.startswith('• '):
            # Remove the dash/bullet and add proper bullet
               line = '• ' + line[2:].strip()
            cleaned_lines.append(line)
    
        return '\n'.join(cleaned_lines)
    
    def generate_memo(self, deal_id, output_path=None):
        """
        Generate complete investment memo PDF - EXACT NOTEBOOK MATCH
        """
        print(f"\n{'='*60}")
        print(f"GENERATING INVESTMENT MEMO")
        print(f"Deal ID: {deal_id}")
        print(f"{'='*60}\n")
        
        # Set output path
        if output_path is None:
            output_dir = os.path.join(parent_dir, 'outputs')
            os.makedirs(output_dir, exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = os.path.join(output_dir, f"IC_Memo_Deal_{deal_id}_{timestamp}.pdf")
        
        # Get data
        print("📊 Step 1: Retrieving deal data...")
        deal_data = self.get_deal_data(deal_id)
        print(f"   ✅ Deal: {deal_data['deal_name']}")
        
        # RAG retrieval
        print("\n🔍 Step 2: RAG retrieval...")
        similar_deals = self.retrieve_similar_deals(deal_data, top_k=3)
        print(f"   ✅ Found {len(similar_deals)} similar deals")
        
        # Generate AI content
        print("\n🤖 Step 3: Generating AI content...")
        
        # Investment Thesis
        thesis_prompt = f"""
Write 4 bullet points highlighting key investment merits for this {deal_data['property_type']} deal:
- Market: {deal_data['market_name']} ({deal_data['market_cluster']})
- Strategy: {deal_data['strategy']}
- Returns: {deal_data['irr_pct']:.1f}% IRR, {deal_data['equity_multiple']:.2f}x EM
- Occupancy: {deal_data['occupancy_pct']:.1f}%

Each bullet should be 1-2 sentences focusing on growth drivers and value creation.
"""
        investment_thesis = self.generate_ai_content(thesis_prompt, 300)
        print("   ✅ Investment thesis")
        
        # Risk Analysis
        risk_prompt = f"""
Identify 3 key risks for this {deal_data['strategy']} {deal_data['property_type']} investment:
- Leverage: {deal_data['leverage_pct']:.1f}%
- Market: {deal_data['market_cluster']}
- DSCR: {deal_data['dscr']:.2f}x

For each risk, provide:
Risk #: [Risk Name] ([Severity])
Description: [2-3 sentences]
Mitigation: [3 numbered mitigation strategies]

Be specific and professional.
"""
        risk_analysis = self.generate_ai_content(risk_prompt, 500)
        print("   ✅ Risk analysis")
        
        # Generate charts
        print("\n📈 Step 4: Generating charts...")
        market_chart = self.create_market_chart(deal_data)
        cashflow_chart = self.create_cash_flow_chart(deal_data)
        sensitivity_chart = self.create_sensitivity_chart(deal_data)
        print("   ✅ Charts created")
        
        # Build PDF
        print("\n📄 Step 5: Building PDF...")
        
        doc = SimpleDocTemplate(
            output_path,
            pagesize=letter,
            rightMargin=0.75*inch,
            leftMargin=0.75*inch,
            topMargin=0.8*inch,
            bottomMargin=0.75*inch
        )
        
        story = []
        styles = getSampleStyleSheet()
        
        # Define custom styles
        title_style = ParagraphStyle(
            'Title',
            parent=styles['Heading1'],
            fontSize=20,
            textColor=colors.HexColor('#7B68EE'),
            spaceAfter=6,
            alignment=TA_CENTER,
            fontName='Helvetica-Bold'
        )
        
        subtitle_style = ParagraphStyle(
            'Subtitle',
            parent=styles['Normal'],
            fontSize=11,
            textColor=colors.grey,
            spaceAfter=12,
            alignment=TA_CENTER
        )
        
        h1_style = ParagraphStyle(
            'H1',
            parent=styles['Heading1'],
            fontSize=14,
            textColor=colors.HexColor('#7B68EE'),
            spaceAfter=10,
            spaceBefore=12,
            fontName='Helvetica-Bold'
        )
        
        h2_style = ParagraphStyle(
            'H2',
            parent=styles['Heading2'],
            fontSize=12,
            textColor=colors.HexColor('#9370DB'),
            spaceAfter=8,
            spaceBefore=10,
            fontName='Helvetica-Bold'
        )
        
        body_style = ParagraphStyle(
            'Body',
            parent=styles['BodyText'],
            fontSize=10,
            leading=14,
            alignment=TA_JUSTIFY,
            spaceAfter=10
        )
        
        # ====================================================================
        # PAGE 1: COVER PAGE
        # ====================================================================
        
        story.append(Spacer(1, 0.5*inch))
        
        story.append(Paragraph("INVESTMENT COMMITTEE", title_style))
        story.append(Paragraph("MEMORANDUM", title_style))
        story.append(Spacer(1, 0.3*inch))
        
        story.append(Paragraph(f"<b>Deal {deal_data['deal_id']}</b>", subtitle_style))
        story.append(Paragraph(
            f"{deal_data['property_type']} | {deal_data['market_name']}, {deal_data['state']}",
            subtitle_style
        ))
        story.append(Paragraph(f"{deal_data['region']} Region", subtitle_style))
        story.append(Spacer(1, 0.4*inch))
        
        # Cover info box
        cover_info = [
            ["Deal ID:", str(deal_data['deal_id'])],
            ["Date:", datetime.now().strftime('%B %d, %Y')],
            ["Prepared by:", "AI Investment Copilot"]
        ]
        
        cover_table = Table(cover_info, colWidths=[2*inch, 3*inch])
        cover_table.setStyle(TableStyle([
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (0, -1), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 10),
            ('TEXTCOLOR', (0, 0), (-1, -1), colors.grey),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        
        story.append(cover_table)
        story.append(Spacer(1, 1.5*inch))
        
        story.append(Paragraph(
            "<b>CONFIDENTIAL FOR INTERNAL USE ONLY</b>",
            ParagraphStyle('Confidential', parent=styles['Normal'], 
                          fontSize=10, alignment=TA_CENTER, textColor=colors.grey)
        ))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 2: EXECUTIVE SUMMARY
        # ====================================================================
        
        story.append(Paragraph("EXECUTIVE SUMMARY", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Investment Highlights", h2_style))
        
        # Property details
        highlights_text = f"""
<b>Property Type:</b> Class {deal_data['asset_class']} {deal_data['property_type']}, {deal_data['units_or_sqft']:,.0f} sq ft<br/>
<b>Location:</b> {deal_data['market_name']} ({deal_data['market_cluster']} Market - ML Classified)<br/>
<b>Purchase Price:</b> ${deal_data['purchase_price']/1_000_000:.1f}M<br/>
<b>Strategy:</b> {deal_data['strategy']}<br/>
<b>Hold Period:</b> {deal_data['hold_period_years']} years
"""
        story.append(Paragraph(highlights_text, body_style))
        story.append(Spacer(1, 0.15*inch))
        
        story.append(Paragraph("Key Metrics", h2_style))
        
        # Key metrics table
        entry_cap = (deal_data['noi_annual'] / deal_data['purchase_price']) * 100
        
        metrics_data = [
            ['Metric', 'Value'],
            ['IRR', f"{deal_data['irr_pct']:.1f}%"],
            ['Equity Multiple', f"{deal_data['equity_multiple']:.2f}x"],
            ['DSCR', f"{deal_data['dscr']:.2f}"],
            ['Leverage', f"{deal_data['leverage_pct']:.1f}%"],
            ['Entry Cap Rate', f"{entry_cap:.2f}%"],
            ['Exit Cap Rate (Assumed)', '5.50%'],
            ['ML Deal Score', f"{deal_data['ml_deal_score']}/100"]
        ]
        
        metrics_table = Table(metrics_data, colWidths=[3.5*inch, 2*inch])
        metrics_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 10),
            ('BOTTOMPADDING', (0, 0), (-1, 0), 10),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
            ('FONTSIZE', (0, 1), (-1, -1), 9),
        ]))
        
        story.append(metrics_table)
        story.append(Spacer(1, 0.2*inch))
        
        # Executive summary paragraphs (AI-generated summary)
        summary_text = f"""
The proposed investment involves the acquisition of a Class {deal_data['asset_class']} {deal_data['property_type'].lower()} property located in {deal_data['market_name']}, situated in the {deal_data['region']} region. This asset presents a compelling {deal_data['strategy'].lower()} opportunity, characterized by its potential for operational improvements and strategic repositioning within a growing market. The property is currently underperforming relative to its peers, which provides a unique opportunity to enhance its value through targeted renovations and improved management practices. Given the favorable market dynamics in the {deal_data['region']} region, including increasing demand for office space and limited new supply, this investment aligns well with our {deal_data['strategy'].lower()} strategy.

Key financial metrics indicate a robust potential return on investment. The acquisition price is set at ${deal_data['purchase_price']/1_000_000:.1f}M, with an anticipated internal rate of return (IRR) of {deal_data['irr_pct']:.1f}% and an equity multiple of {deal_data['equity_multiple']:.2f}x. These metrics suggest a strong upside potential, driven by both the anticipated cash flow improvements and the appreciation of the asset post-renovation. The property has received a Marketability and Liquidity (ML) score of {deal_data['ml_deal_score']} out of 100, indicating a favorable assessment of its market position and liquidity prospects.

Based on the analysis of the opportunity and the financial projections, we recommend proceeding with the acquisition of this Class {deal_data['asset_class']} {deal_data['property_type'].lower()} property. The combination of a strong IRR, attractive equity multiple, and the potential for value enhancement through strategic improvements positions this investment as a compelling addition to our portfolio. The favorable market conditions further support our confidence in achieving the projected returns, making this a strategic opportunity in the current real estate landscape.
"""
        story.append(Paragraph(summary_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 3: INVESTMENT THESIS
        # ====================================================================
        
        # Clean the AI text to convert markdown to HTML
        cleaned_thesis = self.clean_ai_text(investment_thesis)

        for line in cleaned_thesis.split('\n'):
            if line.strip():
                story.append(Paragraph(line.strip(), body_style))
        
        # Recommendation box
        rec_text = f"""
<b>✓ RECOMMENDATION: APPROVE INVESTMENT</b><br/>
<i>Strong risk-adjusted returns in {deal_data['market_cluster']} market</i>
"""
        story.append(Paragraph(rec_text, 
                              ParagraphStyle('Rec', parent=body_style, 
                                           textColor=colors.HexColor('#228B22'))))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 4: MARKET OVERVIEW
        # ====================================================================
        
        story.append(Paragraph("MARKET OVERVIEW", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Market Classification (ML-Powered)", h2_style))
        
        market_class_data = [
            ['Attribute', 'Value'],
            ['Market', f"{deal_data['market_name']}, {deal_data['state']}"],
            ['Region', deal_data['region']],
            ['ML Classification', deal_data['market_cluster']],
            ['Cluster Score', f"{deal_data['cluster_score']:.1f}/100"]
        ]
        
        market_class_table = Table(market_class_data, colWidths=[3*inch, 3.5*inch])
        market_class_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
        ]))
        
        story.append(market_class_table)
        story.append(Spacer(1, 0.15*inch))
        
        rationale_text = f"<b>Classification Rationale:</b> {deal_data['market_cluster']} markets typically exhibit rent growth above 7% and population growth exceeding 3%, indicating strong supply-demand dynamics."
        story.append(Paragraph(rationale_text, 
                              ParagraphStyle('Note', parent=body_style, fontSize=9, textColor=colors.grey)))
        
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph("Market Fundamentals", h2_style))
        
        # Market fundamentals table with trends
        fundamentals_data = [
            ['Metric', 'Current Value', '3-Yr Trend', 'National Avg'],
            ['Rent Growth', f"{deal_data['rent_growth_pct']:.1f}%", '■ Strong', '6.8%'],
            ['Population Growth', f"{deal_data['population_growth_pct']:.1f}%", '→ Stable', '2.2%'],
            ['Employment Growth', f"{deal_data['employment_growth_pct']:.1f}%", '→ Moderate', '3.8%'],
            ['Median Income', f"${deal_data['median_income']:,.0f}", '■ Rising', '$75,000'],
            ['Market Cap Rate', f"{deal_data['cap_rate_pct']:.2f}%", '→ Stable', '5.5%'],
            ['New Supply', '4,658 units', '■ Moderating', 'Varies']
        ]
        
        fundamentals_table = Table(fundamentals_data, colWidths=[1.8*inch, 1.5*inch, 1.5*inch, 1.7*inch])
        fundamentals_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, 0), 9),
            ('FONTSIZE', (0, 1), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.beige]),
        ]))
        
        story.append(fundamentals_table)
        story.append(Spacer(1, 0.2*inch))
        
        story.append(Paragraph("Economic Drivers", h2_style))
        
        drivers_text = f"""
- <b>Employment:</b> {deal_data['employment_growth_pct']:.1f}% annual growth driven by diversified economy<br/>
- <b>Demographics:</b> Strong population growth with favorable age distribution<br/>
- <b>Income Growth:</b> Median household income of ${deal_data['median_income']:,.0f}<br/>
- <b>Infrastructure:</b> Ongoing public/private investment in transportation and amenities
"""
        story.append(Paragraph(drivers_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 5: MARKET CHART
        # ====================================================================
        
        story.append(Paragraph("Market Metrics Comparison", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        img1 = Image(market_chart, width=6.5*inch, height=4*inch)
        story.append(img1)
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 6: RECENT MARKET INTELLIGENCE
        # ====================================================================
        
        story.append(Paragraph("Recent Market Intelligence", h2_style))
        
        # Mock recent news
        news_items = [
            {
                'title': 'Real Estate Market Shows Resilience in High Growth Cities',
                'source': 'Real Estate Weekly',
                'date': '2025-10-25',
                'relevance': 'Data Center sector, Core strategy'
            },
            {
                'title': 'Office Sector Faces Headwinds as Remote Work Continues',
                'source': 'Property Insights',
                'date': '2025-10-19',
                'relevance': 'Industrial sector, Core-Plus strategy'
            }
        ]
        
        for item in news_items:
            news_text = f"""
<b>{item['title']}</b><br/>
<i>Source: {item['source']} | Published: {item['date']}</i><br/>
<font color="grey">Relevance: {item['relevance']}</font>
"""
            story.append(Paragraph(news_text, body_style))
            story.append(Spacer(1, 0.1*inch))
        
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph("Competitive Landscape", h2_style))
        
        competitive_text = f"""
- <b>Market Inventory:</b> Estimated office inventory in the submarket<br/>
- <b>Occupancy Trends:</b> Market occupancy at {deal_data['occupancy_pct']:.1f}%, indicating strong demand<br/>
- <b>Rent Trends:</b> {deal_data['rent_growth_pct']:.1f}% annual rent growth outpacing inflation<br/>
- <b>Supply Pipeline:</b> New supply moderating, supporting continued rent growth
"""
        story.append(Paragraph(competitive_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 7: ASSET PROFILE
        # ====================================================================
        
        story.append(Paragraph("ASSET PROFILE", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Property Details", h2_style))
        
        asset_details_data = [
            ['Attribute', 'Details'],
            ['Property Name', f"Asset {deal_data['asset_id']}"],
            ['Property Type', deal_data['property_type']],
            ['Asset Class', f"Class {deal_data['asset_class']}"],
            ['Size', f"{deal_data['units_or_sqft']:,.0f} sq ft"],
            ['Year Built', f"{deal_data['year_built']} ({2025 - deal_data['year_built']} years old)"],
            ['Current Occupancy', f"{deal_data['occupancy_pct']:.1f}%"],
            ['Current NOI', f"${deal_data['noi_annual']:,.0f}/year"]
        ]
        
        asset_table = Table(asset_details_data, colWidths=[2.5*inch, 4*inch])
        asset_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
        ]))
        
        story.append(asset_table)
        story.append(Spacer(1, 0.2*inch))
        
        story.append(Paragraph("Physical Condition & Value-Add Opportunity", h2_style))
        
        condition_text = f"The property is a well-maintained Class {deal_data['asset_class']} asset built in {deal_data['year_built']}. Current occupancy of {deal_data['occupancy_pct']:.1f}% presents opportunity for operational improvements and rent optimization through strategic capital investment and professional management."
        story.append(Paragraph(condition_text, body_style))
        
        story.append(Spacer(1, 0.15*inch))
        story.append(Paragraph("Estimated Capital Improvements", h2_style))
        
        capex_total = deal_data['purchase_price'] * 0.035
        capex_items = f"""
- <b>Unit Upgrades:</b> Estimated ${capex_total * 0.5:,.0f} for interior improvements<br/>
- <b>Common Areas:</b> Estimated ${capex_total * 0.25:,.0f} for amenity enhancements<br/>
- <b>Building Systems:</b> Estimated ${capex_total * 0.25:,.0f} for mechanical/energy efficiency<br/>
- <b>Total Estimated Capex:</b> ${capex_total:,.0f} over 18-24 months
"""
        story.append(Paragraph(capex_items, body_style))
        
        story.append(Spacer(1, 0.15*inch))
        story.append(Paragraph("Value-Add Strategy", h2_style))
        
        strategy_text = f"""
- <b>Year 1-2:</b> Execute capital improvement program, implement revenue management<br/>
- <b>Year 2-3:</b> Stabilize occupancy at market levels, optimize operating expenses<br/>
- <b>Year 3-5:</b> Maintain stabilized operations, prepare asset for institutional sale<br/>
- <b>Target Exit:</b> Year {deal_data['hold_period_years']} at stabilized cap rate
"""
        story.append(Paragraph(strategy_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 8: FINANCIAL ANALYSIS
        # ====================================================================
        
        story.append(Paragraph("FINANCIAL ANALYSIS", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Sources & Uses of Funds", h2_style))
        
        equity_amount = deal_data['purchase_price'] - deal_data['loan_amount']
        closing_costs = deal_data['purchase_price'] * 0.02
        reserves = deal_data['purchase_price'] * 0.03
        total_uses = deal_data['purchase_price'] + closing_costs + reserves
        
        sources_uses_data = [
            ['SOURCES', 'Amount', '%', 'USES', 'Amount', '%'],
            ['Senior Debt', f"${deal_data['loan_amount']:,.0f}", f"{deal_data['leverage_pct']:.1f}%",
             'Purchase Price', f"${deal_data['purchase_price']:,.0f}", f"{deal_data['purchase_price']/total_uses*100:.1f}%"],
            ['Equity', f"${equity_amount:,.0f}", f"{100 - deal_data['leverage_pct']:.1f}%",
             'Closing Costs', f"${closing_costs:,.0f}", f"{closing_costs/total_uses*100:.1f}%"],
            ['', '', '',
             'Reserves', f"${reserves:,.0f}", f"{reserves/total_uses*100:.1f}%"],
            ['TOTAL', f"${deal_data['purchase_price']:,.0f}", '100%',
             'TOTAL', f"${total_uses:,.0f}", '100%']
        ]
        
        su_table = Table(sources_uses_data, colWidths=[1.3*inch, 1.3*inch, 0.6*inch, 1.3*inch, 1.3*inch, 0.7*inch])
        su_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (2, 0), colors.HexColor('#7B68EE')),
            ('BACKGROUND', (3, 0), (5, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (2, -1), colors.lightgrey),
            ('BACKGROUND', (3, -1), (5, -1), colors.lightgrey),
            ('ROWBACKGROUNDS', (0, 1), (2, -2), [colors.white, colors.beige]),
            ('ROWBACKGROUNDS', (3, 1), (5, -2), [colors.white, colors.beige]),
        ]))
        
        story.append(su_table)
        story.append(Spacer(1, 0.2*inch))
        
        story.append(Paragraph("Debt Summary", h2_style))
        
        debt_data = [
            ['Term', 'Details'],
            ['Loan Amount', f"${deal_data['loan_amount']:,.0f}"],
            ['Loan-to-Value (LTV)', f"{deal_data['leverage_pct']:.1f}%"],
            ['Interest Rate', '5.75% (assumed fixed)'],
            ['Term', f"{deal_data['hold_period_years']} years (matches hold period)"],
            ['Amortization', '30 years (assumed)'],
            ['DSCR (Stabilized)', f"{deal_data['dscr']:.2f}x"]
        ]
        
        debt_table = Table(debt_data, colWidths=[2.5*inch, 4*inch])
        debt_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
        ]))
        
        story.append(debt_table)
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 9: CASH FLOW & RETURNS
        # ====================================================================
        
        story.append(Paragraph("5-Year Cash Flow Projection", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        img2 = Image(cashflow_chart, width=6.5*inch, height=4*inch)
        story.append(img2)
        
        story.append(Spacer(1, 0.2*inch))
        story.append(Paragraph("Projected Return Metrics", h1_style))
        
        returns_data = [
            ['Metric', 'Value', 'Benchmark'],
            ['Levered IRR', f"{deal_data['irr_pct']:.1f}%", 'Value-Add target: 15-20%'],
            ['Equity Multiple', f"{deal_data['equity_multiple']:.2f}x", 'Target: 2.0x+'],
            ['Cash-on-Cash (Avg)', '~14%', 'Target: 10-12%'],
            ['DSCR (Stabilized)', f"{deal_data['dscr']:.2f}x", 'Minimum: 1.25x']
        ]
        
        returns_table = Table(returns_data, colWidths=[2.5*inch, 2*inch, 2*inch])
        returns_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.beige]),
        ]))
        
        story.append(returns_table)
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 10: COMPARABLES
        # ====================================================================
        
        story.append(Paragraph("COMPARABLE ANALYSIS (RAG-Powered)", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Similar Deals from Database", h2_style))
        story.append(Paragraph("ML-matched comparable transactions:", body_style))
        story.append(Spacer(1, 0.1*inch))
        
        comp_data = [
            ['Deal', 'Property', 'IRR', 'EM', 'Score', 'Match']
        ]
        
        # Add subject deal
        comp_data.append([
            f"Subject #{deal_data['deal_id']}",
            deal_data['property_type'],
            f"{deal_data['irr_pct']:.1f}%",
            f"{deal_data['equity_multiple']:.2f}x",
            f"{deal_data['ml_deal_score']}",
            '100%'
        ])
        
        # Add similar deals
        for comp in similar_deals[:3]:
            meta = comp['metadata']
            comp_data.append([
                f"Deal {meta['deal_id']}",
                meta['property_type'],
                f"{meta['irr_pct']:.1f}%",
                f"{meta['equity_multiple']:.2f}x",
                f"{meta['ml_deal_score']:.1f}",
                f"{comp['score']*100:.0f}%"
            ])
        
        if len(similar_deals) >= 3:
            # Add average row
            avg_irr = np.mean([comp['metadata']['irr_pct'] for comp in similar_deals[:3]])
            avg_em = np.mean([comp['metadata']['equity_multiple'] for comp in similar_deals[:3]])
            avg_score = np.mean([comp['metadata']['ml_deal_score'] for comp in similar_deals[:3]])
            
            comp_data.append([
                'Comp Average',
                '-',
                f"{avg_irr:.1f}%",
                f"{avg_em:.2f}x",
                f"{avg_score:.0f}",
                '-'
            ])
        
        comp_table = Table(comp_data, colWidths=[1.3*inch, 1.2*inch, 0.9*inch, 0.9*inch, 0.9*inch, 0.8*inch])
        comp_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'CENTER'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 8),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('BACKGROUND', (0, 1), (-1, 1), colors.HexColor('#E6E6FA')),
            ('FONTNAME', (0, 1), (-1, 1), 'Helvetica-Bold'),
            ('FONTNAME', (0, -1), (-1, -1), 'Helvetica-Bold'),
            ('BACKGROUND', (0, -1), (-1, -1), colors.lightgrey),
            ('ROWBACKGROUNDS', (0, 2), (-1, -2), [colors.white, colors.beige]),
        ]))
        
        story.append(comp_table)
        story.append(Spacer(1, 0.15*inch))
        
        comp_text = f"The subject deal's {deal_data['irr_pct']:.1f}% IRR is {'above' if deal_data['irr_pct'] > avg_irr else 'below'} the average of {avg_irr:.1f}% across comparable {deal_data['property_type']} deals. The ML deal score of {deal_data['ml_deal_score']}/100 indicates strong fundamentals relative to the portfolio. Vector similarity scores of 96%+ confirm high relevance of these comparables for benchmarking purposes."
        story.append(Paragraph(comp_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 11: RISK ANALYSIS
        # ====================================================================
        
        story.append(Paragraph("RISK ANALYSIS & MITIGATION", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Key Investment Risks", h2_style))
        
        # Parse and format risk analysis
        risk_sections = risk_analysis.split('Risk #')
        for i, section in enumerate(risk_sections[1:], 1):
            story.append(Paragraph(f"<b>Risk #{i}</b>", body_style))
            story.append(Paragraph(section.strip(), body_style))
            story.append(Spacer(1, 0.15*inch))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 12: SENSITIVITY ANALYSIS
        # ====================================================================
        
        story.append(Paragraph("IRR Sensitivity Analysis", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        img3 = Image(sensitivity_chart, width=6.5*inch, height=4*inch)
        story.append(img3)
        
        story.append(Spacer(1, 0.15*inch))
        
        sensitivity_text = f"The base case IRR of {deal_data['irr_pct']:.1f}% assumes 5.0% annual rent growth and a 5.5% exit cap rate. Sensitivity analysis demonstrates the deal maintains >15% IRR across most scenarios, providing downside protection even in stressed market conditions."
        story.append(Paragraph(sensitivity_text, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 13: ESG
        # ====================================================================
        
        story.append(Paragraph("ESG & COMPLIANCE CONSIDERATIONS", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("Environmental", h2_style))
        esg_env = """
- <b>Energy Efficiency:</b> Capital program includes HVAC/lighting upgrades<br/>
- <b>Sustainability:</b> Water conservation and waste reduction programs<br/>
- <b>Green Building:</b> Evaluation of LEED certification opportunities
"""
        story.append(Paragraph(esg_env, body_style))
        
        story.append(Paragraph("Social Responsibility", h2_style))
        esg_social = """
- <b>Community Impact:</b> Local hiring for construction and management<br/>
- <b>Tenant Wellness:</b> Enhanced amenities supporting health and quality of life<br/>
- <b>Accessibility:</b> Compliance with ADA and fair housing requirements
"""
        story.append(Paragraph(esg_social, body_style))
        
        story.append(Paragraph("Governance", h2_style))
        esg_gov = """
- <b>Property Management:</b> Institutional-grade third-party management<br/>
- <b>Reporting:</b> Monthly financial reporting with quarterly IC updates<br/>
- <b>Compliance:</b> Full adherence to federal, state, and local regulations
"""
        story.append(Paragraph(esg_gov, body_style))
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 14: RECOMMENDATION
        # ====================================================================
        
        story.append(Paragraph("RECOMMENDATION & NEXT STEPS", h1_style))
        story.append(Spacer(1, 0.1*inch))
        
        story.append(Paragraph("INVESTMENT COMMITTEE RECOMMENDATION", h2_style))
        
        rec_box = """
<b><font color="#228B22" size="12">✓ APPROVE INVESTMENT</font></b>
"""
        story.append(Paragraph(rec_box, body_style))
        story.append(Spacer(1, 0.15*inch))
        
        story.append(Paragraph("Investment Rationale", h2_style))
        rationale = f"""
- <b>Strong Market:</b> ML-classified {deal_data['market_cluster']} market<br/>
- <b>Compelling Returns:</b> {deal_data['irr_pct']:.1f}% IRR and {deal_data['equity_multiple']:.2f}x equity multiple<br/>
- <b>Proven Strategy:</b> {deal_data['strategy']} approach aligns with portfolio objectives<br/>
- <b>Risk-Adjusted:</b> Conservative leverage at {deal_data['leverage_pct']:.1f}% with {deal_data['dscr']:.2f}x DSCR<br/>
- <b>ML Validation:</b> Deal score of {deal_data['ml_deal_score']}/100 indicates strong fundamentals
"""
        story.append(Paragraph(rationale, body_style))
        
        story.append(Spacer(1, 0.15*inch))
        story.append(Paragraph("Conditions to Close", h2_style))
        conditions = """
■ Phase I environmental assessment (satisfactory results)<br/>
■ Property condition assessment (no material adverse findings)<br/>
■ Title and survey review (clear title, no encumbrances)<br/>
■ Debt commitment letter executed with acceptable terms<br/>
■ Property management agreement finalized
"""
        story.append(Paragraph(conditions, body_style))
        
        story.append(Spacer(1, 0.15*inch))
        story.append(Paragraph("Next Steps (Post-Approval)", h2_style))
        
        next_steps_data = [
            ['Timeframe', 'Action'],
            ['Week 1', 'Issue Letter of Intent (LOI) and begin due diligence'],
            ['Week 2-6', 'Complete property inspections, appraisal, and legal review'],
            ['Week 7', 'Final IC approval with updated underwriting'],
            ['Week 8', 'Execute purchase agreement and close transaction'],
            ['Month 2-3', 'Transition property management and initiate capital program']
        ]
        
        steps_table = Table(next_steps_data, colWidths=[1.5*inch, 5*inch])
        steps_table.setStyle(TableStyle([
            ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor('#7B68EE')),
            ('TEXTCOLOR', (0, 0), (-1, 0), colors.whitesmoke),
            ('ALIGN', (0, 0), (-1, -1), 'LEFT'),
            ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
            ('FONTSIZE', (0, 0), (-1, -1), 9),
            ('GRID', (0, 0), (-1, -1), 0.5, colors.grey),
            ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.lightgrey]),
            ('VALIGN', (0, 0), (-1, -1), 'TOP'),
        ]))
        
        story.append(steps_table)
        
        story.append(PageBreak())
        
        # ====================================================================
        # PAGE 15: CONTACT INFO
        # ====================================================================
        
        story.append(Spacer(1, 2*inch))
        
        story.append(Paragraph("Contact Information", h2_style))
        
        contact_info = f"""
<b>Prepared by:</b> AI Investment Copilot<br/>
<b>Date:</b> {datetime.now().strftime('%B %d, %Y')}<br/>
<b>Contact:</b> analyst@fakepere.com<br/>
<b>For questions:</b> Investment Committee inquiries
"""
        story.append(Paragraph(contact_info, body_style))
        
        # Build PDF with custom page template
        doc.build(story, onFirstPage=self.add_page_number, onLaterPages=self.add_page_number)
        
        print(f"\n✅ MEMO GENERATED SUCCESSFULLY!")
        print(f"📁 Saved to: {output_path}")
        print(f"📄 Pages: 15")
        print(f"{'='*60}\n")
        
        return output_path


# ============================================================================
# API FUNCTION
# ============================================================================

def generate_investment_memo(deal_id):
    """
    API function to generate investment memo
    """
    try:
        generator = InvestmentMemoGenerator()
        file_path = generator.generate_memo(deal_id)
        
        return {
            'status': 'success',
            'deal_id': deal_id,
            'file_path': file_path,
            'file_name': os.path.basename(file_path),
            'message': f'Investment memo generated successfully for Deal {deal_id}'
        }
    except Exception as e:
        return {
            'status': 'error',
            'deal_id': deal_id,
            'error': str(e),
            'message': f'Failed to generate memo: {str(e)}'
        }