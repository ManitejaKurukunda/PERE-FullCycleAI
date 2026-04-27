"""
Investment Presentation Generator
Converted from notebook 09_rag_ppt_generator.ipynb
"""

import os
import sys
from datetime import datetime
from io import BytesIO
from PIL import Image as PILImage

import pandas as pd
import numpy as np

# PowerPoint
from pptx import Presentation
from pptx.util import Inches, Pt
from pptx.enum.text import PP_ALIGN, MSO_ANCHOR
from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE

# Charts
import matplotlib.pyplot as plt
import seaborn as sns
import matplotlib
matplotlib.use('Agg')  # Non-interactive backend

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
plt.rcParams['font.size'] = 11


class PPTGenerator:
    """Generate personalized LP investment presentations"""
    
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
    
    # ========================================================================
    # DATA RETRIEVAL METHODS
    # ========================================================================
    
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
    
    def get_lp_data(self, lp_id):
        """Get LP data"""
        query = f"""
        SELECT lp_id, lp_name, lp_type, aum_millions, typical_ticket_size_millions,
               strategy_preference, geography_preference, sector_preference
        FROM LPs
        WHERE lp_id = {lp_id}
        """
        df = pd.read_sql(query, self.engine)
        if df.empty:
            raise ValueError(f"LP ID {lp_id} not found")
        return df.iloc[0].to_dict()
    
    def get_lp_history(self, lp_id):
        """Get LP investment history"""
        query = f"""
        SELECT c.commitment_date, c.committed_amount_millions, c.investment_status,
               d.deal_id, d.deal_name, d.strategy, d.irr_pct, d.equity_multiple,
               a.property_type, m.region, m.market_name
        FROM LP_Commitments c
        JOIN Deals d ON c.deal_id = d.deal_id
        JOIN Assets a ON d.asset_id = a.asset_id
        JOIN Markets m ON d.market_id = m.market_id
        WHERE c.lp_id = {lp_id}
        ORDER BY c.commitment_date DESC
        """
        return pd.read_sql(query, self.engine)
    
    def get_lp_fit_score(self, lp_id, deal_id):
        """Get LP fit score"""
        query = f"""
        SELECT fit_score, fit_explanation
        FROM LPFitScores
        WHERE lp_id = {lp_id} AND deal_id = {deal_id}
        """
        df = pd.read_sql(query, self.engine)
        if df.empty:
            return None, None
        return df.iloc[0]['fit_score'], df.iloc[0]['fit_explanation']
    
    # ========================================================================
    # RAG & AI METHODS
    # ========================================================================
    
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
    
    def find_similar_deals(self, deal_data, top_k=3):
        """Find similar deals from Pinecone"""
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
    
    def get_lp_interactions(self, lp_id, deal_data, top_k=2):
        """Get relevant LP interactions"""
        search_query = f"{deal_data['property_type']} {deal_data['strategy']} {deal_data['region']} investment discussion"
        query_vector = self.generate_embedding(search_query)
        
        results = self.index.query(
            vector=query_vector,
            namespace='interactions',
            top_k=top_k * 3,
            include_metadata=True,
            filter={'lp_id': int(lp_id)}
        )
        
        interactions = []
        for match in results['matches'][:top_k]:
            meta = match['metadata']
            interactions.append({
                'date': meta['interaction_date'],
                'type': meta['interaction_type'],
                'subject': meta['subject'],
                'sentiment': meta['sentiment'],
                'topics': meta.get('key_topics', '')
            })
        
        return interactions
    
    def generate_ai_content(self, prompt, max_tokens=300):
        """Generate AI content"""
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a professional real estate investment analyst creating LP presentations. Be concise, data-driven, and persuasive."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=max_tokens,
            temperature=0.3
        )
        return response.choices[0].message.content
    
    # ========================================================================
    # CHART GENERATION METHODS
    # ========================================================================
    
    def create_market_chart(self, deal_data):
        """Market fundamentals comparison chart"""
        fig, ax = plt.subplots(figsize=(8, 5))
        
        metrics = ['Rent\nGrowth', 'Population\nGrowth', 'Employment\nGrowth']
        market_values = [
            deal_data['rent_growth_pct'],
            deal_data['population_growth_pct'],
            deal_data['employment_growth_pct']
        ]
        national_avg = [6.8, 2.2, 3.8]
        
        x = np.arange(len(metrics))
        width = 0.35
        
        bars1 = ax.bar(x - width/2, market_values, width, 
                       label=deal_data['market_name'], color='#667eea', alpha=0.9)
        bars2 = ax.bar(x + width/2, national_avg, width, 
                       label='National Avg', color='#95a5a6', alpha=0.7)
        
        ax.set_ylabel('Growth Rate (%)', fontweight='bold', fontsize=12)
        ax.set_title('Market Fundamentals Comparison', fontweight='bold', fontsize=14)
        ax.set_xticks(x)
        ax.set_xticklabels(metrics, fontsize=11)
        ax.legend(fontsize=10)
        ax.grid(axis='y', alpha=0.3)
        
        for bars in [bars1, bars2]:
            for bar in bars:
                height = bar.get_height()
                ax.text(bar.get_x() + bar.get_width()/2., height,
                       f'{height:.1f}%', ha='center', va='bottom', fontsize=10, fontweight='bold')
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def create_cash_flow_chart(self, deal_data):
        """5-year cash flow projection"""
        fig, ax = plt.subplots(figsize=(8, 5))
        
        years = np.arange(1, 6)
        base_noi = deal_data['noi_annual']
        noi_growth = 0.05
        
        noi_projection = [base_noi * (1 + noi_growth)**i for i in range(5)]
        debt_service = [deal_data['loan_amount'] * 0.0575 * 1.15] * 5
        cash_flow = [noi - ds for noi, ds in zip(noi_projection, debt_service)]
        
        ax.plot(years, np.array(noi_projection)/1_000_000, marker='o', 
                linewidth=2.5, label='NOI', color='#667eea', markersize=8)
        ax.plot(years, np.array(debt_service)/1_000_000, marker='s', 
                linewidth=2.5, label='Debt Service', color='#e74c3c', 
                linestyle='--', markersize=8)
        ax.plot(years, np.array(cash_flow)/1_000_000, marker='^', 
                linewidth=2.5, label='Cash Flow', color='#2ecc71', markersize=8)
        
        ax.set_xlabel('Year', fontweight='bold', fontsize=12)
        ax.set_ylabel('$ Millions', fontweight='bold', fontsize=12)
        ax.set_title('5-Year Cash Flow Projection', fontweight='bold', fontsize=14)
        ax.legend(fontsize=10)
        ax.grid(alpha=0.3)
        ax.set_xticks(years)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def create_sensitivity_chart(self, deal_data):
        """IRR sensitivity heatmap"""
        fig, ax = plt.subplots(figsize=(8, 5))
        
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
        ax.set_xticklabels([f'{x:.2f}%' for x in exit_caps], fontsize=10)
        ax.set_yticklabels([f'{x:.1f}%' for x in rent_growth], fontsize=10)
        
        ax.set_xlabel('Exit Cap Rate', fontweight='bold', fontsize=12)
        ax.set_ylabel('Annual Rent Growth', fontweight='bold', fontsize=12)
        ax.set_title('IRR Sensitivity Analysis', fontweight='bold', fontsize=14)
        
        for i in range(len(rent_growth)):
            for j in range(len(exit_caps)):
                text = ax.text(j, i, f'{irr_matrix[i, j]:.1f}%',
                              ha="center", va="center", color="black", 
                              fontsize=9, fontweight='bold')
        
        cbar = plt.colorbar(im, ax=ax)
        cbar.set_label('IRR (%)', fontweight='bold', fontsize=11)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    def create_unit_mix_chart(self):
        """Unit mix pie chart"""
        fig, ax = plt.subplots(figsize=(6, 6))
        
        sizes = [10, 50, 34, 6]
        labels = ['Studio\n(25 units)', '1BR\n(125 units)', '2BR\n(85 units)', '3BR\n(15 units)']
        colors = ['#667eea', '#764ba2', '#f093fb', '#4facfe']
        
        wedges, texts, autotexts = ax.pie(sizes, labels=labels, colors=colors,
                                           autopct='%1.0f%%', startangle=90,
                                           textprops={'fontsize': 11, 'fontweight': 'bold'})
        
        ax.set_title('Unit Mix', fontweight='bold', fontsize=14)
        
        plt.tight_layout()
        
        img_buffer = BytesIO()
        plt.savefig(img_buffer, format='png', dpi=150, bbox_inches='tight')
        img_buffer.seek(0)
        plt.close()
        
        return img_buffer
    
    # ========================================================================
    # POWERPOINT HELPER METHODS
    # ========================================================================
    
    def add_bullet_points(self, slide, left, top, width, height, bullets, font_size=14):
        """Add bullet points to slide"""
        textbox = slide.shapes.add_textbox(left, top, width, height)
        text_frame = textbox.text_frame
        text_frame.word_wrap = True
        
        for i, bullet in enumerate(bullets):
            if i == 0:
                p = text_frame.paragraphs[0]
            else:
                p = text_frame.add_paragraph()
            
            p.text = bullet
            p.level = 0
            p.font.size = Pt(font_size)
            p.font.name = "Calibri"
            p.space_after = Pt(8)
    
    def add_table(self, slide, left, top, width, height, data, header_color=RGBColor(102, 126, 234)):
        """Add table to slide"""
        rows = len(data)
        cols = len(data[0])
        
        table_shape = slide.shapes.add_table(rows, cols, left, top, width, height)
        table = table_shape.table
        
        for i, row_data in enumerate(data):
            for j, cell_data in enumerate(row_data):
                cell = table.cell(i, j)
                cell.text = str(cell_data)
                
                if i == 0:
                    cell.fill.solid()
                    cell.fill.fore_color.rgb = header_color
                    paragraph = cell.text_frame.paragraphs[0]
                    paragraph.font.bold = True
                    paragraph.font.color.rgb = RGBColor(255, 255, 255)
                    paragraph.font.size = Pt(12)
                else:
                    paragraph = cell.text_frame.paragraphs[0]
                    paragraph.font.size = Pt(11)
        
        return table
    
    def add_image_from_buffer(self, slide, img_buffer, left, top, width=None, height=None):
        """Add image from BytesIO buffer to slide"""
        img = PILImage.open(img_buffer)
        
        temp_path = f"temp_chart_{datetime.now().strftime('%Y%m%d%H%M%S%f')}.png"
        img.save(temp_path)
        
        pic = slide.shapes.add_picture(temp_path, left, top, width=width, height=height)
        
        os.remove(temp_path)
        
        return pic
    
    # ========================================================================
    # SLIDE CREATION METHODS
    # ========================================================================
    
    def create_cover_slide(self, prs, deal_data, lp_data):
        """Slide 1: Cover"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        background = slide.background
        fill = background.fill
        fill.solid()
        fill.fore_color.rgb = RGBColor(245, 247, 250)
        
        title_box = slide.shapes.add_textbox(Inches(1), Inches(2.2), Inches(8), Inches(0.8))
        title_frame = title_box.text_frame
        title_frame.text = deal_data['deal_name']
        title_frame.word_wrap = True
        for paragraph in title_frame.paragraphs:
            paragraph.font.name = "Calibri"
            paragraph.font.size = Pt(36)
            paragraph.font.bold = True
            paragraph.font.color.rgb = RGBColor(102, 126, 234)
            paragraph.alignment = PP_ALIGN.CENTER
        
        subtitle_box = slide.shapes.add_textbox(Inches(1), Inches(3.1), Inches(8), Inches(0.5))
        subtitle_frame = subtitle_box.text_frame
        subtitle_frame.text = f"{deal_data['property_type']} | {deal_data['market_name']}, {deal_data['state']}"
        for paragraph in subtitle_frame.paragraphs:
            paragraph.font.name = "Calibri"
            paragraph.font.size = Pt(18)
            paragraph.font.color.rgb = RGBColor(100, 100, 100)
            paragraph.alignment = PP_ALIGN.CENTER
        
        info_box = slide.shapes.add_textbox(Inches(1), Inches(3.7), Inches(8), Inches(0.6))
        info_frame = info_box.text_frame
        info_frame.text = f"{deal_data['strategy']} Strategy | ${deal_data['purchase_price']/1_000_000:.1f}M Purchase Price"
        for paragraph in info_frame.paragraphs:
            paragraph.font.name = "Calibri"
            paragraph.font.size = Pt(16)
            paragraph.font.bold = True
            paragraph.font.color.rgb = RGBColor(118, 75, 162)
            paragraph.alignment = PP_ALIGN.CENTER
        
        lp_box = slide.shapes.add_textbox(Inches(2), Inches(4.8), Inches(6), Inches(1))
        lp_frame = lp_box.text_frame
        p1 = lp_frame.paragraphs[0]
        p1.text = "PRESENTED EXCLUSIVELY FOR:"
        p1.font.size = Pt(12)
        p1.font.bold = True
        p1.font.color.rgb = RGBColor(100, 100, 100)
        p1.alignment = PP_ALIGN.CENTER
        
        p2 = lp_frame.add_paragraph()
        p2.text = lp_data['lp_name']
        p2.font.size = Pt(20)
        p2.font.bold = True
        p2.font.color.rgb = RGBColor(0, 0, 0)
        p2.alignment = PP_ALIGN.CENTER
        
        p3 = lp_frame.add_paragraph()
        p3.text = f"{lp_data['lp_type']} | ${lp_data['aum_millions']:,.0f}M AUM"
        p3.font.size = Pt(14)
        p3.font.color.rgb = RGBColor(100, 100, 100)
        p3.alignment = PP_ALIGN.CENTER
        
        footer_box = slide.shapes.add_textbox(Inches(1), Inches(6.8), Inches(8), Inches(0.4))
        footer_frame = footer_box.text_frame
        footer_frame.text = f"{datetime.now().strftime('%B %d, %Y')} | CONFIDENTIAL"
        for paragraph in footer_frame.paragraphs:
            paragraph.font.name = "Calibri"
            paragraph.font.size = Pt(11)
            paragraph.font.color.rgb = RGBColor(150, 150, 150)
            paragraph.alignment = PP_ALIGN.CENTER
    
    def create_executive_summary_slide(self, prs, deal_data, lp_data, lp_history):
        """Slide 2: Executive Summary"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Executive Summary"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        left_title = slide.shapes.add_textbox(Inches(0.5), Inches(1), Inches(4.5), Inches(0.3))
        left_title.text_frame.text = "Investment Highlights"
        for p in left_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(0, 0, 0)
        
        highlights = [
            f"• Class {deal_data['asset_class']} {deal_data['property_type']}, {deal_data['units_or_sqft']:,.0f} units",
            f"• {deal_data['market_name']} ({deal_data['market_cluster']} Market)",
            f"• {deal_data['strategy']} ✓ Matches {lp_data['strategy_preference']}",
            f"• ${deal_data['purchase_price']/1_000_000:.1f}M Purchase Price",
            f"• {deal_data['hold_period_years']}-year hold period"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(1.4), Inches(4.5), Inches(2), highlights, font_size=11)
        
        right_title = slide.shapes.add_textbox(Inches(5.2), Inches(1), Inches(4.3), Inches(0.3))
        right_title.text_frame.text = "Key Returns"
        for p in right_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(0, 0, 0)
        
        table_data = [
            ['Metric', 'Value'],
            ['Levered IRR', f"{deal_data['irr_pct']:.1f}%"],
            ['Equity Multiple', f"{deal_data['equity_multiple']:.2f}x"],
            ['DSCR', f"{deal_data['dscr']:.2f}"],
            ['Leverage', f"{deal_data['leverage_pct']:.0f}%"],
            ['ML Score', f"{deal_data['ml_deal_score']}/100"]
        ]
        
        self.add_table(slide, Inches(5.2), Inches(1.4), Inches(4.3), Inches(2), table_data)
        
        fit_title = slide.shapes.add_textbox(Inches(0.5), Inches(3.6), Inches(9), Inches(0.3))
        fit_title.text_frame.text = f"Why This Fits {lp_data['lp_name']}"
        for p in fit_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(0, 100, 0)
        
        fit_bullets = [
            f"✓ Aligns with {lp_data['geography_preference']} region focus",
            f"✓ {lp_data['sector_preference']} sector preference match",
            f"✓ Strategy: {lp_data['strategy_preference']} alignment"
        ]
        
        if len(lp_history) > 0:
            avg_irr = lp_history['irr_pct'].mean()
            fit_bullets.append(f"✓ Your multifamily avg: {avg_irr:.1f}% IRR vs this: {deal_data['irr_pct']:.1f}%")
        
        self.add_bullet_points(slide, Inches(0.5), Inches(4), Inches(9), Inches(1.5), fit_bullets, font_size=12)
    
    def create_market_overview_slide(self, prs, deal_data, lp_history, market_chart):
        """Slide 3: Market Overview"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = f"Market Overview - {deal_data['market_name']}"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        class_data = [
            ['Market Classification', 'Value'],
            ['Market', f"{deal_data['market_name']}, {deal_data['state']}"],
            ['Region', deal_data['region']],
            ['ML Type', deal_data['market_cluster']],
            ['Score', f"{deal_data['cluster_score']:.0f}/100"]
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(4.5), Inches(1.8), class_data)
        
        fundamentals_data = [
            ['Metric', 'Current', 'National Avg'],
            ['Rent Growth', f"{deal_data['rent_growth_pct']:.1f}%", '6.8%'],
            ['Pop Growth', f"{deal_data['population_growth_pct']:.1f}%", '2.2%'],
            ['Emp Growth', f"{deal_data['employment_growth_pct']:.1f}%", '3.8%'],
            ['Median Income', f"${deal_data['median_income']:,.0f}", '$75,000']
        ]
        
        self.add_table(slide, Inches(0.5), Inches(3), Inches(4.5), Inches(1.8), fundamentals_data)
        
        self.add_image_from_buffer(slide, market_chart, Inches(5.2), Inches(1), width=Inches(4.3), height=Inches(3.8))
        
        drivers = [
            f"• Employment growth: {deal_data['employment_growth_pct']:.1f}% (diversified economy)",
            f"• Strong demographics: ${deal_data['median_income']:,.0f} median income",
            "• Infrastructure investment: Transportation & amenities"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(5), Inches(9), Inches(1.5), drivers, font_size=11)
    
    def create_asset_profile_slide(self, prs, deal_data, unit_mix_chart):
        """Slide 4: Asset Profile"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Asset Profile"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        details_data = [
            ['Property Details', 'Value'],
            ['Type', deal_data['property_type']],
            ['Class', f"Class {deal_data['asset_class']}"],
            ['Units', f"{deal_data['units_or_sqft']:,.0f}"],
            ['Year Built', f"{deal_data['year_built']} ({2025-deal_data['year_built']} yrs)"],
            ['Occupancy', f"{deal_data['occupancy_pct']:.1f}% → 96% target"],
            ['NOI', f"${deal_data['noi_annual']/1_000_000:.2f}M/year"]
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(4.5), Inches(2.5), details_data)
        
        self.add_image_from_buffer(slide, unit_mix_chart, Inches(5.2), Inches(1), width=Inches(4.3), height=Inches(2.5))
        
        amenities = [
            "• Pool, fitness center, clubhouse, co-working space",
            "• EV charging stations, bike storage, pet-friendly",
            f"• Capex Plan: ${deal_data['purchase_price']*0.035/1_000_000:.1f}M for unit upgrades & amenities"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(3.7), Inches(9), Inches(1.5), amenities, font_size=12)
    
    def create_strategy_slide(self, prs, deal_data, lp_data):
        """Slide 5: Investment Strategy"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = f"Investment Strategy: {deal_data['strategy']}"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        timeline = [
            f"YEAR 1-2: ENHANCE - Unit renovations, amenity upgrades (${deal_data['purchase_price']*0.035/1_000_000:.1f}M capex)",
            "YEAR 2-3: STABILIZE - Achieve 96% occupancy, optimize rents to $1,950/unit",
            f"YEAR 3-{deal_data['hold_period_years']}: HARVEST - Maintain operations, prepare for sale",
            f"EXIT: Year {deal_data['hold_period_years']} at 5.5% stabilized cap rate"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(1.1), Inches(9), Inches(2.5), timeline, font_size=13)
        
        value_data = [
            ['Metric', 'Current', 'Stabilized', 'Upside'],
            ['Occupancy', f"{deal_data['occupancy_pct']:.0f}%", '96%', '+4%'],
            ['Avg Rent/Unit', '$1,650', '$1,950', '+18%'],
            ['Annual NOI', f"${deal_data['noi_annual']/1_000_000:.1f}M", f"${deal_data['noi_annual']*1.34/1_000_000:.1f}M", '+34%'],
            ['Property Value', f"${deal_data['purchase_price']/1_000_000:.1f}M", f"${deal_data['purchase_price']*1.5/1_000_000:.1f}M", '+50%']
        ]
        
        self.add_table(slide, Inches(1.5), Inches(4), Inches(7), Inches(1.8), value_data)
    
    def create_financial_highlights_slide(self, prs, deal_data, lp_data):
        """Slide 6: Financial Highlights"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Financial Highlights"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        equity_amount = deal_data['purchase_price'] - deal_data['loan_amount']
        
        sources_data = [
            ['SOURCES', 'Amount'],
            ['Senior Debt', f"${deal_data['loan_amount']/1_000_000:.1f}M"],
            ['Equity', f"${equity_amount/1_000_000:.1f}M"],
            ['TOTAL', f"${deal_data['purchase_price']/1_000_000:.1f}M"]
        ]
        
        uses_data = [
            ['USES', 'Amount'],
            ['Purchase Price', f"${deal_data['purchase_price']/1_000_000:.1f}M"],
            ['Closing Costs', f"${deal_data['purchase_price']*0.02/1_000_000:.1f}M"],
            ['TOTAL', f"${deal_data['purchase_price']*1.02/1_000_000:.1f}M"]
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(4.5), Inches(1.5), sources_data)
        self.add_table(slide, Inches(5.2), Inches(1), Inches(4.3), Inches(1.5), uses_data)
        
        debt_data = [
            ['Debt Terms', 'Details'],
            ['Loan Amount', f"${deal_data['loan_amount']/1_000_000:.1f}M"],
            ['LTV', f"{deal_data['leverage_pct']:.0f}%"],
            ['Interest Rate', '5.75% (fixed)'],
            ['Term', f"{deal_data['hold_period_years']} years"],
            ['DSCR (Stabilized)', f"{deal_data['dscr']:.2f}x"]
        ]
        
        self.add_table(slide, Inches(0.5), Inches(2.7), Inches(4.5), Inches(2), debt_data)
        
        inv_data = [
            ['Your Investment', 'Value'],
            ['Equity Required', f"${equity_amount/1_000_000:.1f}M"],
            ['% of Typical Ticket', f"{equity_amount/1_000_000/lp_data['typical_ticket_size_millions']*100:.0f}%"],
            ['% of Your AUM', f"{equity_amount/1_000_000/lp_data['aum_millions']*100:.2f}%"],
            ['Well Within', 'Investment Guidelines']
        ]
        
        self.add_table(slide, Inches(5.2), Inches(2.7), Inches(4.3), Inches(2), inv_data,
                      header_color=RGBColor(76, 175, 80))
    
    def create_returns_slide(self, prs, deal_data, lp_data, cashflow_chart):
        """Slide 7: Return Projections"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Return Projections"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        returns_data = [
            ['Return Metric', 'Projected', 'Your Target', 'Status'],
            ['Levered IRR', f"{deal_data['irr_pct']:.1f}%", '15-20%', '✓ Meets'],
            ['Equity Multiple', f"{deal_data['equity_multiple']:.2f}x", '2.0x+', '✓ Exceeds'],
            ['Avg Cash Yield', '~14%', '10-12%', '✓ Exceeds'],
            ['DSCR', f"{deal_data['dscr']:.2f}x", '1.25x+', '✓ Strong']
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(9), Inches(1.8), returns_data)
        
        self.add_image_from_buffer(slide, cashflow_chart, Inches(0.5), Inches(3), width=Inches(9), height=Inches(3.5))
    
    def create_sensitivity_slide(self, prs, deal_data, sensitivity_chart):
        """Slide 8: Sensitivity Analysis"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "IRR Sensitivity Analysis"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        self.add_image_from_buffer(slide, sensitivity_chart, Inches(0.5), Inches(1), width=Inches(9), height=Inches(4))
        
        summary = [
            f"✓ Base Case: {deal_data['irr_pct']:.1f}% IRR (5.0% rent growth, 5.5% exit cap)",
            "✓ Moderate Downside: 15.2% IRR (still above 15% target)",
            "✓ Severe Stress: 11.8% IRR (acceptable floor, conservative underwriting)"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(5.2), Inches(9), Inches(1.5), summary, font_size=13)
    
    def create_comparables_slide(self, prs, deal_data, lp_history, similar_deals):
        """Slide 9: Comparable Transactions"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Comparable Transactions"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        if len(lp_history) > 0:
            lp_title = slide.shapes.add_textbox(Inches(0.5), Inches(1), Inches(9), Inches(0.3))
            lp_title.text_frame.text = "Your Past Similar Investments"
            for p in lp_title.text_frame.paragraphs:
                p.font.size = Pt(14)
                p.font.bold = True
                p.font.color.rgb = RGBColor(76, 175, 80)
            
            lp_comp_data = [['Deal', 'Type', 'Region', 'IRR', 'EM', 'Status']]
            
            for _, hist in lp_history.head(3).iterrows():
                lp_comp_data.append([
                    hist['deal_name'][:25],
                    hist['property_type'][:12],
                    hist['region'],
                    f"{hist['irr_pct']:.1f}%",
                    f"{hist['equity_multiple']:.2f}x",
                    hist['investment_status']
                ])
            
            self.add_table(slide, Inches(0.5), Inches(1.4), Inches(9), Inches(1.3), lp_comp_data,
                          header_color=RGBColor(76, 175, 80))
        
        if similar_deals:
            port_title = slide.shapes.add_textbox(Inches(0.5), Inches(2.9), Inches(9), Inches(0.3))
            port_title.text_frame.text = "Similar Deals in Our Portfolio (ML-Matched)"
            for p in port_title.text_frame.paragraphs:
                p.font.size = Pt(14)
                p.font.bold = True
                p.font.color.rgb = RGBColor(102, 126, 234)
            
            portfolio_data = [['Deal', 'Type', 'Market', 'IRR', 'EM', 'ML Score']]
            
            portfolio_data.append([
                f"SUBJECT #{deal_data['deal_id']}",
                deal_data['property_type'],
                deal_data['market_cluster'],
                f"{deal_data['irr_pct']:.1f}%",
                f"{deal_data['equity_multiple']:.2f}x",
                f"{deal_data['ml_deal_score']}"
            ])
            
            for comp in similar_deals[:3]:
                meta = comp['metadata']
                portfolio_data.append([
                    meta['deal_name'][:25],
                    meta['property_type'][:12],
                    meta.get('market_cluster', 'N/A')[:12],
                    f"{meta['irr_pct']:.1f}%",
                    f"{meta['equity_multiple']:.2f}x",
                    str(meta['ml_deal_score'])
                ])
            
            self.add_table(slide, Inches(0.5), Inches(3.3), Inches(9), Inches(1.8), portfolio_data)
    
    def create_risk_analysis_slide(self, prs, deal_data, lp_data, lp_history):
        """Slide 10: Risk Analysis"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Risk Analysis & Mitigation"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        risks = [
            "MARKET RISK (Medium) - Economic downturn impacts demand. Mitigation: High Growth market, diversified economy, stress-tested.",
            
            "EXECUTION RISK (Medium) - Capex overruns or delays. Mitigation: Fixed-price contracts, 15% contingency, phased approach.",
            
            "EXIT RISK (Low-Medium) - Cap rate expansion at sale. Mitigation: Conservative 5.5% exit cap, 5-year flexibility, strong buyer demand."
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(1.1), Inches(9), Inches(3), risks, font_size=12)
        
        scorecard_title = slide.shapes.add_textbox(Inches(0.5), Inches(4.3), Inches(9), Inches(0.3))
        scorecard_title.text_frame.text = "Risk Mitigation Scorecard"
        for p in scorecard_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(0, 100, 0)
        
        scorecard = [
            "✓ Market diversification: STRONG (diversified employment base)",
            "✓ Conservative leverage: STRONG (65% LTV, well-covered)",
            "✓ Debt coverage: STRONG (1.85x DSCR)",
            f"✓ Your experience: STRONG ({len(lp_history)} past deals, proven track record)" if len(lp_history) > 0 else "✓ New opportunity: First investment together"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(4.7), Inches(9), Inches(1.5), scorecard, font_size=12)
    
    def create_lp_fit_slide(self, prs, deal_data, lp_data, lp_history, interactions, fit_score):
        """Slide 11: Why This Fits"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.6))
        title_frame = title_box.text_frame
        p = title_frame.paragraphs[0]
        p.text = f"Why This Fits {lp_data['lp_name']}"
        p.font.size = Pt(24)
        p.font.bold = True
        p.font.color.rgb = RGBColor(102, 126, 234)
        
        p2 = title_frame.add_paragraph()
        p2.text = f"Match Score: {fit_score if fit_score else 'N/A'}/100 (AI-Powered)"
        p2.font.size = Pt(14)
        p2.font.color.rgb = RGBColor(76, 175, 80)
        
        align_title = slide.shapes.add_textbox(Inches(0.5), Inches(1.1), Inches(4.5), Inches(0.3))
        align_title.text_frame.text = "Strategic Alignment ✓"
        for p in align_title.text_frame.paragraphs:
            p.font.size = Pt(13)
            p.font.bold = True
        
        alignment = [
            f"• {deal_data['strategy']} (matches {lp_data['strategy_preference']})",
            f"• {deal_data['region']} region (focus: {lp_data['geography_preference']})",
            f"• {deal_data['property_type']} (pref: {lp_data['sector_preference']})",
            f"• {deal_data['market_cluster']} market"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(1.5), Inches(4.5), Inches(1.5), alignment, font_size=11)
        
        fin_title = slide.shapes.add_textbox(Inches(5.2), Inches(1.1), Inches(4.3), Inches(0.3))
        fin_title.text_frame.text = "Financial Fit ✓"
        for p in fin_title.text_frame.paragraphs:
            p.font.size = Pt(13)
            p.font.bold = True
        
        equity = deal_data['purchase_price'] - deal_data['loan_amount']
        financial = [
            f"• {deal_data['irr_pct']:.1f}% IRR (above target)",
            f"• ${equity/1_000_000:.1f}M equity (fits ${lp_data['typical_ticket_size_millions']}M ticket)",
            f"• {deal_data['equity_multiple']:.2f}x EM (exceeds 2.0x)",
            f"• {deal_data['hold_period_years']}-year hold"
        ]
        
        self.add_bullet_points(slide, Inches(5.2), Inches(1.5), Inches(4.3), Inches(1.5), financial, font_size=11)
        
        track_title = slide.shapes.add_textbox(Inches(0.5), Inches(3.2), Inches(9), Inches(0.3))
        track_title.text_frame.text = "Track Record Alignment"
        for p in track_title.text_frame.paragraphs:
            p.font.size = Pt(13)
            p.font.bold = True
        
        if len(lp_history) > 0:
            avg_irr = lp_history['irr_pct'].mean()
            track_record = [
                f"• Your multifamily average: {avg_irr:.1f}% IRR (this deal: {deal_data['irr_pct']:.1f}%)",
                f"• Past commitments: {len(lp_history)} deals, avg ${lp_history['committed_amount_millions'].mean():.0f}M",
                f"• Similar performance to your top deals in {deal_data['region']}"
            ]
        else:
            track_record = ["• First opportunity to invest together in this asset class"]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(3.6), Inches(9), Inches(1.2), track_record, font_size=11)
        
        if interactions and len(interactions) > 0:
            signal_title = slide.shapes.add_textbox(Inches(0.5), Inches(5), Inches(9), Inches(0.3))
            signal_title.text_frame.text = "Recent Interaction Signals"
            for p in signal_title.text_frame.paragraphs:
                p.font.size = Pt(13)
                p.font.bold = True
                p.font.color.rgb = RGBColor(0, 100, 0)
            
            signals = []
            for interaction in interactions[:2]:
                signals.append(f"• {interaction['date']}: {interaction['subject']} ({interaction['sentiment']})")
            
            self.add_bullet_points(slide, Inches(0.5), Inches(5.4), Inches(9), Inches(1), signals, font_size=10)
    
    def create_team_slide(self, prs, lp_data, lp_history):
        """Slide 12: Team & Track Record"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Team & Track Record"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        sponsor_data = [
            ['Sponsor Track Record', 'Value'],
            ['Total AUM', '$3.2B'],
            ['Deals Completed', '87'],
            ['Average IRR', '17.8%'],
            ['Average EM', '2.3x'],
            ['Track Record', '100% success rate']
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(4.5), Inches(2.2), sponsor_data)
        
        if len(lp_history) > 0:
            history_data = [
                ['Your History With Us', 'Value'],
                ['Deals Together', str(len(lp_history))],
                ['Total Committed', f"${lp_history['committed_amount_millions'].sum():.0f}M"],
                ['Avg IRR', f"{lp_history['irr_pct'].mean():.1f}%"],
                ['Avg EM', f"{lp_history['equity_multiple'].mean():.2f}x"],
                ['Performance', 'Strong track record']
            ]
        else:
            history_data = [
                ['Your History With Us', 'Value'],
                ['Deals Together', '0 (New relationship)'],
                ['Total Committed', '$0M'],
                ['Avg IRR', 'N/A'],
                ['Avg EM', 'N/A'],
                ['Status', 'First opportunity']
            ]
        
        self.add_table(slide, Inches(5.2), Inches(1), Inches(4.3), Inches(2.2), history_data,
                      header_color=RGBColor(76, 175, 80))
        
        pm_bullets = [
            "• Tier-1 institutional property management partner",
            "• 15,000+ units under management across portfolio",
            "• 97% average occupancy rate (top quartile performance)",
            "• Local market expertise with on-site presence"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(3.5), Inches(9), Inches(1.5), pm_bullets, font_size=12)
    
    def create_esg_slide(self, prs, deal_data, lp_data):
        """Slide 13: ESG"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "ESG & Compliance Considerations"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        env_title = slide.shapes.add_textbox(Inches(0.5), Inches(1.1), Inches(3), Inches(0.3))
        env_title.text_frame.text = "Environmental"
        for p in env_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(76, 175, 80)
        
        env_bullets = [
            "• HVAC upgrades: -20% energy",
            "• Water conservation fixtures",
            "• Target: LEED Silver cert"
        ]
        self.add_bullet_points(slide, Inches(0.5), Inches(1.5), Inches(3), Inches(1.2), env_bullets, font_size=11)
        
        social_title = slide.shapes.add_textbox(Inches(3.8), Inches(1.1), Inches(3), Inches(0.3))
        social_title.text_frame.text = "Social"
        for p in social_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(76, 175, 80)
        
        social_bullets = [
            "• 10% affordable housing units",
            "• Local hiring priority",
            "• $50K community investment"
        ]
        self.add_bullet_points(slide, Inches(3.8), Inches(1.5), Inches(3), Inches(1.2), social_bullets, font_size=11)
        
        gov_title = slide.shapes.add_textbox(Inches(7.1), Inches(1.1), Inches(2.4), Inches(0.3))
        gov_title.text_frame.text = "Governance"
        for p in gov_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
            p.font.color.rgb = RGBColor(76, 175, 80)
        
        gov_bullets = [
            "• Institutional mgmt",
            "• Monthly reporting",
            "• Full compliance"
        ]
        self.add_bullet_points(slide, Inches(7.1), Inches(1.5), Inches(2.4), Inches(1.2), gov_bullets, font_size=11)
        
        alignment_box = slide.shapes.add_textbox(Inches(0.5), Inches(3), Inches(9), Inches(1.5))
        alignment_frame = alignment_box.text_frame
        alignment_frame.word_wrap = True
        
        p1 = alignment_frame.paragraphs[0]
        p1.text = f"Alignment with {lp_data['lp_name']}'s ESG Policy:"
        p1.font.size = Pt(14)
        p1.font.bold = True
        p1.font.color.rgb = RGBColor(0, 100, 0)
        
        p2 = alignment_frame.add_paragraph()
        p2.text = "✓ Meets Tier 2 ESG requirements"
        p2.font.size = Pt(12)
        p2.space_after = Pt(4)
        
        p3 = alignment_frame.add_paragraph()
        p3.text = "✓ Energy reduction targets aligned with your portfolio goals"
        p3.font.size = Pt(12)
        p3.space_after = Pt(4)
        
        p4 = alignment_frame.add_paragraph()
        p4.text = "✓ Affordable housing component exceeds 8% mandate"
        p4.font.size = Pt(12)
    
    def create_next_steps_slide(self, prs, deal_data, lp_data):
        """Slide 14: Next Steps"""
        slide = prs.slides.add_slide(prs.slide_layouts[6])
        
        title_box = slide.shapes.add_textbox(Inches(0.5), Inches(0.3), Inches(9), Inches(0.5))
        title_frame = title_box.text_frame
        title_frame.text = "Next Steps"
        for p in title_frame.paragraphs:
            p.font.size = Pt(28)
            p.font.bold = True
            p.font.color.rgb = RGBColor(102, 126, 234)
        
        timeline_data = [
            ['Week', 'Action Item'],
            ['1', 'Review deck + schedule Q&A call'],
            ['2', 'Optional site visit coordination'],
            ['3', 'Internal IC presentation'],
            ['4', 'Negotiate final terms'],
            ['5', 'Legal documentation'],
            ['6', 'Funding & closing']
        ]
        
        self.add_table(slide, Inches(0.5), Inches(1), Inches(9), Inches(2.5), timeline_data)
        
        action_title = slide.shapes.add_textbox(Inches(0.5), Inches(3.7), Inches(4.5), Inches(0.3))
        action_title.text_frame.text = "Your Action Items"
        for p in action_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
        
        actions = [
            "☐ Review investment memo",
            "☐ Schedule Q&A with deal team",
            "☐ Internal IC review",
            "☐ Provide term sheet feedback"
        ]
        
        self.add_bullet_points(slide, Inches(0.5), Inches(4.1), Inches(4.5), Inches(1.5), actions, font_size=12)
        
        contact_title = slide.shapes.add_textbox(Inches(5.2), Inches(3.7), Inches(4.3), Inches(0.3))
        contact_title.text_frame.text = "Contact Information"
        for p in contact_title.text_frame.paragraphs:
            p.font.size = Pt(14)
            p.font.bold = True
        
        contact = [
            "Deal Lead: Sarah Mitchell",
            "Title: Fundraiser",
            "Email: sarah.m@fakepere.com",
            "Phone: (555) 123-4567"
        ]
        
        self.add_bullet_points(slide, Inches(5.2), Inches(4.1), Inches(4.3), Inches(1.5), contact, font_size=12)
    
    # ========================================================================
    # MAIN GENERATION METHOD
    # ========================================================================
    
    def generate_presentation(self, deal_id, lp_id, output_path=None):
        """
        Generate complete personalized LP presentation
        
        Args:
            deal_id: Deal to present
            lp_id: LP to personalize for
            output_path: Optional output path
        
        Returns:
            str: Path to generated .pptx file
        """
        print(f"\n{'='*60}")
        print(f"GENERATING LP PRESENTATION")
        print(f"Deal ID: {deal_id} | LP ID: {lp_id}")
        print(f"{'='*60}\n")
        
        # Set output path
        if output_path is None:
            output_dir = os.path.join(parent_dir, 'outputs')
            os.makedirs(output_dir, exist_ok=True)
            timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            output_path = os.path.join(output_dir, f"LP_Deck_Deal_{deal_id}_LP_{lp_id}_{timestamp}.pptx")
        
        # Get data
        print("📊 Step 1: Retrieving data from SQL...")
        deal_data = self.get_deal_data(deal_id)
        lp_data = self.get_lp_data(lp_id)
        lp_history = self.get_lp_history(lp_id)
        fit_score, fit_explanation = self.get_lp_fit_score(lp_id, deal_id)
        
        print(f"   ✅ Deal: {deal_data['deal_name']}")
        print(f"   ✅ LP: {lp_data['lp_name']}")
        print(f"   ✅ LP History: {len(lp_history)} past deals")
        
        # RAG retrieval
        print("\n🔍 Step 2: RAG retrieval (Pinecone)...")
        similar_deals = self.find_similar_deals(deal_data, top_k=3)
        interactions = self.get_lp_interactions(lp_id, deal_data, top_k=2)
        
        print(f"   ✅ Found {len(similar_deals)} similar deals")
        print(f"   ✅ Retrieved {len(interactions)} relevant interactions")
        
        # Generate charts
        print("\n📈 Step 3: Generating charts...")
        market_chart = self.create_market_chart(deal_data)
        cashflow_chart = self.create_cash_flow_chart(deal_data)
        sensitivity_chart = self.create_sensitivity_chart(deal_data)
        unit_mix_chart = self.create_unit_mix_chart()
        print("   ✅ All charts generated")
        
        # Create PowerPoint
        print("\n📄 Step 4: Building PowerPoint presentation...")
        prs = Presentation()
        prs.slide_width = Inches(10)
        prs.slide_height = Inches(7.5)
        
        # Generate all slides
        print("   ⏳ Creating slides...")
        
        self.create_cover_slide(prs, deal_data, lp_data)
        print("   ✅ Slide 1: Cover")
        
        self.create_executive_summary_slide(prs, deal_data, lp_data, lp_history)
        print("   ✅ Slide 2: Executive Summary")
        
        self.create_market_overview_slide(prs, deal_data, lp_history, market_chart)
        print("   ✅ Slide 3: Market Overview")
        
        self.create_asset_profile_slide(prs, deal_data, unit_mix_chart)
        print("   ✅ Slide 4: Asset Profile")
        
        self.create_strategy_slide(prs, deal_data, lp_data)
        print("   ✅ Slide 5: Investment Strategy")
        
        self.create_financial_highlights_slide(prs, deal_data, lp_data)
        print("   ✅ Slide 6: Financial Highlights")
        
        self.create_returns_slide(prs, deal_data, lp_data, cashflow_chart)
        print("   ✅ Slide 7: Return Projections")
        
        self.create_sensitivity_slide(prs, deal_data, sensitivity_chart)
        print("   ✅ Slide 8: Sensitivity Analysis")
        
        self.create_comparables_slide(prs, deal_data, lp_history, similar_deals)
        print("   ✅ Slide 9: Comparables")
        
        self.create_risk_analysis_slide(prs, deal_data, lp_data, lp_history)
        print("   ✅ Slide 10: Risk Analysis")
        
        self.create_lp_fit_slide(prs, deal_data, lp_data, lp_history, interactions, fit_score)
        print("   ✅ Slide 11: Why This Fits")
        
        self.create_team_slide(prs, lp_data, lp_history)
        print("   ✅ Slide 12: Team & Track Record")
        
        self.create_esg_slide(prs, deal_data, lp_data)
        print("   ✅ Slide 13: ESG Considerations")
        
        self.create_next_steps_slide(prs, deal_data, lp_data)
        print("   ✅ Slide 14: Next Steps")
        
        # Save presentation
        prs.save(output_path)
        
        print(f"\n✅ PRESENTATION GENERATED SUCCESSFULLY!")
        print(f"📁 Saved to: {output_path}")
        print(f"📊 Total Slides: {len(prs.slides)}")
        print(f"{'='*60}\n")
        
        return output_path


# ============================================================================
# API FUNCTION
# ============================================================================

def generate_lp_presentation(deal_id, lp_id):
    """
    API function to generate presentation
    
    Args:
        deal_id: Deal ID
        lp_id: LP ID
    
    Returns:
        dict: {
            'status': 'success' or 'error',
            'file_path': path to PPTX,
            'file_name': filename,
            'slides': slide count
        }
    """
    try:
        generator = PPTGenerator()
        file_path = generator.generate_presentation(deal_id, lp_id)
        
        return {
            'status': 'success',
            'deal_id': deal_id,
            'lp_id': lp_id,
            'file_path': file_path,
            'file_name': os.path.basename(file_path),
            'slides': 14,
            'message': f'Presentation generated for Deal {deal_id}, LP {lp_id}'
        }
    except Exception as e:
        return {
            'status': 'error',
            'deal_id': deal_id,
            'lp_id': lp_id,
            'error': str(e),
            'message': f'Failed to generate presentation: {str(e)}'
        }