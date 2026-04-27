"""
LP Matching Engine
Converted from notebook 08_rag_lp_matcher.ipynb
"""

import os
import sys
import pandas as pd
import json
from datetime import datetime

# Database
from sqlalchemy import create_engine
from sqlalchemy.engine import URL

# AI
from openai import OpenAI
from pinecone import Pinecone

# Add parent directory to path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(os.path.dirname(current_dir))
sys.path.insert(0, parent_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(parent_dir, 'config', '.env'))


class LPMatcher:
    """Match Limited Partners to investment deals using RAG and ML"""
    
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
        """Get deal data"""
        query = f"""
        SELECT d.deal_id, d.deal_name, d.strategy, d.purchase_price, d.irr_pct, d.equity_multiple,
               a.property_type, m.market_name, m.region, mc.cluster_label as market_cluster
        FROM Deals d
        JOIN Assets a ON d.asset_id = a.asset_id
        JOIN Markets m ON d.market_id = m.market_id
        LEFT JOIN MarketClusters mc ON m.market_id = mc.market_id
        WHERE d.deal_id = {deal_id}
        """
        df = pd.read_sql(query, self.engine)
        if df.empty:
            raise ValueError(f"Deal ID {deal_id} not found")
        return df.iloc[0].to_dict()
    
    def generate_embedding(self, text):
        """Generate embedding"""
        response = self.openai_client.embeddings.create(
            input=str(text).replace("\n", " ").strip(),
            model="text-embedding-3-small"
        )
        return response.data[0].embedding
    
    def find_matching_lps_vector(self, deal_data, top_k=20):
        """Find matching LPs using vector similarity"""
        search_query = f"{deal_data['strategy']} {deal_data['property_type']} in {deal_data['region']} {deal_data['market_cluster']} market"
        query_vector = self.generate_embedding(search_query)
        
        results = self.index.query(
            vector=query_vector,
            namespace='lp-profiles',
            top_k=top_k,
            include_metadata=True
        )
        
        lp_matches = []
        for match in results['matches']:
            meta = match['metadata']
            lp_matches.append({
                'lp_id': meta['lp_id'],
                'lp_name': meta['lp_name'],
                'lp_type': meta['lp_type'],
                'vector_similarity': match['score'],
                'similarity_pct': round(match['score'] * 100, 1),
                'strategy_preference': meta.get('strategy_preference'),
                'geography_preference': meta.get('geography_preference'),
                'sector_preference': meta.get('sector_preference'),
                'aum_millions': meta.get('aum_millions'),
                'total_commitments': meta.get('total_commitments', 0),
                'avg_commitment_size': meta.get('avg_commitment_size', 0)
            })
        
        return pd.DataFrame(lp_matches)
    
    def get_sql_fit_scores(self, deal_id):
        """Get ML fit scores from database"""
        query = f"""
        SELECT lf.lp_id, lf.fit_score as sql_fit_score, lf.fit_explanation
        FROM LPFitScores lf
        WHERE lf.deal_id = {deal_id}
        """
        return pd.read_sql(query, self.engine)
    
    def generate_ai_explanation(self, prompt, max_tokens=200):
        """Generate AI explanation"""
        response = self.openai_client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You are a fundraising expert. Be concise."},
                {"role": "user", "content": prompt}
            ],
            max_tokens=max_tokens,
            temperature=0.3
        )
        return response.choices[0].message.content
    
    def match_lps(self, deal_id, top_n=10):
        """
        Complete LP matching pipeline
        
        Args:
            deal_id: Deal to match LPs for
            top_n: Number of top matches to return
        
        Returns:
            dict with deal_data and matched LPs
        """
        print(f"\n{'='*60}")
        print(f"LP MATCHING FOR DEAL {deal_id}")
        print(f"{'='*60}\n")
        
        # Get deal data
        print("📊 Step 1: Loading deal data...")
        deal_data = self.get_deal_data(deal_id)
        print(f"   ✅ Deal: {deal_data['deal_name']}")
        
        # Vector search
        print("\n🔍 Step 2: Vector similarity search...")
        df_vector = self.find_matching_lps_vector(deal_data, top_k=20)
        print(f"   ✅ Found {len(df_vector)} LPs via vector search")
        
        # SQL fit scores
        print("\n📈 Step 3: Loading ML fit scores...")
        df_sql = self.get_sql_fit_scores(deal_id)
        print(f"   ✅ Found {len(df_sql)} LPs with fit scores")
        
        # Merge signals
        print("\n🔗 Step 4: Combining signals...")
        df_combined = df_vector.merge(
            df_sql[['lp_id', 'sql_fit_score', 'fit_explanation']],
            on='lp_id',
            how='left'
        )
        df_combined['sql_fit_score'].fillna(0, inplace=True)
        
        # Calculate composite score (FIXED)
        df_combined['composite_score'] = (
            df_combined['vector_similarity'] * 40 +  # 40% weight: 0-40 points
            df_combined['sql_fit_score'] * 0.6       # 60% weight: 0-60 points
        )
        df_combined['composite_score'] = df_combined['composite_score'].round(1)
        
        # Sort and get top N
        df_combined = df_combined.sort_values('composite_score', ascending=False)
        df_top = df_combined.head(top_n).copy()
        
        print(f"   ✅ Combined {len(df_combined)} unique LPs")
        print(f"   📊 Avg composite score: {df_combined['composite_score'].mean():.1f}")
        
        # Generate AI explanations for top LPs
        print(f"\n🤖 Step 5: Generating AI explanations for top {top_n} LPs...")
        explanations = []
        talking_points_list = []
        
        for _, lp_row in df_top.iterrows():
            explanation_prompt = f"""
            Explain in 2 sentences why {lp_row['lp_name']} is a good match for {deal_data['deal_name']}.
            Deal: {deal_data['property_type']}, {deal_data['strategy']}, {deal_data['region']}, {deal_data['irr_pct']:.1f}% IRR
            LP: Prefers {lp_row['strategy_preference']}, {lp_row['geography_preference']}, {lp_row['sector_preference']}
            """
            explanation = self.generate_ai_explanation(explanation_prompt, max_tokens=150)
            explanations.append(explanation)
            
            talking_prompt = f"List 3 brief talking points for pitching Deal {deal_id} to {lp_row['lp_name']}."
            talking_points = self.generate_ai_explanation(talking_prompt, max_tokens=150)
            talking_points_list.append(talking_points)
            
            print(f"   ✅ Generated explanation for {lp_row['lp_name']}")
        
        df_top['match_explanation'] = explanations
        df_top['talking_points'] = talking_points_list
        
        print(f"\n✅ LP MATCHING COMPLETE!")
        print(f"{'='*60}\n")
        
        return {
            'deal_data': deal_data,
            'matched_lps': df_top
        }


# API-friendly function
def match_lps_to_deal(deal_id, top_n=10):
    """
    API function to match LPs to deal
    
    Returns:
        dict: {
            'status': 'success' or 'error',
            'deal_id': deal ID,
            'deal_name': deal name,
            'total_matches': count,
            'matched_lps': list of LP matches
        }
    """
    try:
        matcher = LPMatcher()
        result = matcher.match_lps(deal_id, top_n=top_n)
        
        # Convert DataFrame to list of dicts
        lp_list = []
        for _, lp in result['matched_lps'].iterrows():
            lp_list.append({
                'lp_id': int(lp['lp_id']),
                'lp_name': lp['lp_name'],
                'lp_type': lp['lp_type'],
                'composite_score': float(lp['composite_score']),
                'vector_similarity': float(lp['similarity_pct']),
                'ml_fit_score': float(lp['sql_fit_score']),
                'preferences': {
                    'strategy': lp['strategy_preference'],
                    'geography': lp['geography_preference'],
                    'sector': lp['sector_preference']
                },
                'match_explanation': lp['match_explanation'],
                'talking_points': lp['talking_points']
            })
        
        return {
            'status': 'success',
            'deal_id': deal_id,
            'deal_name': result['deal_data']['deal_name'],
            'total_matches': len(lp_list),
            'matched_lps': lp_list,
            'message': f'Found {len(lp_list)} matching LPs for Deal {deal_id}'
        }
    
    except Exception as e:
        return {
            'status': 'error',
            'deal_id': deal_id,
            'error': str(e),
            'message': f'Failed to match LPs: {str(e)}'
        }