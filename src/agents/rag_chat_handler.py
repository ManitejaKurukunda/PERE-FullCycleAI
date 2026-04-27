"""
RAG Chat Handler - Direct Pinecone Queries with Multi-Namespace Support
No SQL dependency, pure vector search + OpenAI
"""

import os
import sys
from datetime import datetime

# Add parent to path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(os.path.dirname(current_dir))
sys.path.insert(0, parent_dir)

from dotenv import load_dotenv
load_dotenv(os.path.join(parent_dir, 'config', '.env'))

from openai import OpenAI
from pinecone import Pinecone


class RAGChatHandler:
    """Pure RAG-based chat using Pinecone vector search with multi-namespace support"""
    
    def __init__(self):
        """Initialize OpenAI and Pinecone"""
        self.openai_client = OpenAI(api_key=os.getenv('OPENAI_API_KEY'))
        self.pc = Pinecone(api_key=os.getenv('PINECONE_API_KEY'))
        self.index = self.pc.Index('pere-fullcycle-index')
        
        # Available namespaces and their keywords
        self.namespaces = {
            'deals': ['deal', 'investment', 'opportunity', 'property', 'acquisition', 'irr', 'returns', 'multifamily', 'retail', 'office', 'industrial', 'data center', 'core', 'value-add', 'opportunistic'],
            'lp-profiles': ['lp', 'investor', 'limited partner', 'pension', 'endowment', 'family office', 'sovereign wealth', 'commitment', 'aum'],
            'interactions': ['interaction', 'meeting', 'call', 'email', 'conversation', 'sentiment', 'relationship', 'engagement', 'communication'],
            'news': ['news', 'article', 'headline', 'market trend', 'industry', 'regulation', 'economic']
        }
        
        print("✅ RAG Chat Handler initialized")
        print(f"📦 Available namespaces: {list(self.namespaces.keys())}")
    
    def detect_namespaces(self, query):
        """
        Intelligently detect which namespaces to query based on keywords
        Returns: List of namespace names to query
        """
        query_lower = query.lower()
        detected = []
    
        # Check each namespace's keywords
        for namespace, keywords in self.namespaces.items():
            if any(keyword in query_lower for keyword in keywords):
                detected.append(namespace)
    
        # Special handling for market-related queries
        if 'market' in query_lower or 'markets' in query_lower:
            # Market queries should search deals (for market data) and news (for market trends)
            if 'deals' not in detected:
                detected.append('deals')
            if 'news' not in detected:
                detected.append('news')
    
        # Special handling for "best" or "top" queries - search multiple namespaces
        if any(word in query_lower for word in ['best', 'top', 'leading', 'strongest']):
            if 'deals' not in detected:
                detected.append('deals')
            if 'news' not in detected:
                detected.append('news')
    
        # Default to deals if nothing detected
        if not detected:
            detected = ['deals']
    
        print(f"🎯 Detected namespaces for query '{query}': {detected}")
        return detected
    
    def generate_embedding(self, text):
        """Generate embedding for text"""
        response = self.openai_client.embeddings.create(
            input=str(text).replace("\n", " ").strip(),
            model="text-embedding-3-small"
        )
        return response.data[0].embedding
    
    def generate_response(self, prompt, max_tokens=300):
        """Generate AI response"""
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
    
    def query_deals(self, query_text, top_k=5):
        """Query deals namespace"""
        try:
            query_vector = self.generate_embedding(query_text)
            
            results = self.index.query(
                vector=query_vector,
                namespace='deals',
                top_k=top_k,
                include_metadata=True
            )
            
            deals = []
            for match in results['matches']:
                meta = match['metadata']
                deals.append({
                    'deal_id': int(meta.get('deal_id', 0)),
                    'deal_name': meta.get('deal_name', f"Deal #{meta.get('deal_id', 'Unknown')}"),
                    'property_type': meta.get('property_type', 'Multifamily'),
                    'strategy': meta.get('strategy', 'Core'),
                    'market_name': meta.get('market_name', 'Unknown Market'),
                    'region': meta.get('region', 'Unknown'),
                    'irr_pct': float(meta.get('irr_pct', 0)),
                    'equity_multiple': float(meta.get('equity_multiple', 0)),
                    'score_value': int(meta.get('ml_deal_score', 0)),
                    'market_cluster': meta.get('market_cluster', 'Unknown'),
                    'similarity_score': match['score'],
                    # Add placeholder fields for UI
                    'purchase_price': 45000000,
                    'rent_growth_pct': 5.0,
                    'population_growth_pct': 2.0,
                    'employment_growth_pct': 3.0,
                    'cap_rate_pct': 5.5,
                    'cluster_score': int(meta.get('ml_deal_score', 0))
                })
            
            return {'success': True, 'data': deals, 'count': len(deals)}
        
        except Exception as e:
            print(f"Error querying deals: {e}")
            return {'success': False, 'error': str(e), 'data': []}
    
    def query_lps(self, query_text, top_k=5):
        """Query lp-profiles namespace"""
        try:
            query_vector = self.generate_embedding(query_text)
            
            results = self.index.query(
                vector=query_vector,
                namespace='lp-profiles',
                top_k=top_k,
                include_metadata=True
            )
            
            lps = []
            for match in results['matches']:
                meta = match['metadata']
                lps.append({
                    'lp_id': int(meta.get('lp_id', 0)),
                    'lp_name': meta.get('lp_name', 'Unknown LP'),
                    'lp_type': meta.get('lp_type', 'Institutional'),
                    'aum_millions': float(meta.get('aum_millions', 0)),
                    'strategy_preference': meta.get('strategy_preference', 'Core'),
                    'geography_preference': meta.get('geography_preference', 'National'),
                    'sector_preference': meta.get('sector_preference', 'Diversified'),
                    'total_commitments': int(meta.get('total_commitments', 0)),
                    'avg_commitment_size': float(meta.get('avg_commitment_size', 0)),
                    'similarity_score': match['score']
                })
            
            return {'success': True, 'data': lps, 'count': len(lps)}
        
        except Exception as e:
            print(f"Error querying LPs: {e}")
            return {'success': False, 'error': str(e), 'data': []}
    
    def query_interactions(self, query_text, top_k=5):
        """Query interactions namespace"""
        try:
            query_vector = self.generate_embedding(query_text)
            
            results = self.index.query(
                vector=query_vector,
                namespace='interactions',
                top_k=top_k,
                include_metadata=True
            )
            
            interactions = []
            for match in results['matches']:
                meta = match['metadata']
                interactions.append({
                    'interaction_id': int(meta.get('interaction_id', 0)),
                    'lp_id': int(meta.get('lp_id', 0)),
                    'lp_name': meta.get('lp_name', 'Unknown LP'),
                    'interaction_type': meta.get('interaction_type', 'Unknown'),
                    'interaction_date': meta.get('interaction_date', 'N/A'),
                    'subject': meta.get('subject', 'N/A'),
                    'sentiment': meta.get('sentiment', 'Neutral'),
                    'key_topics': meta.get('key_topics', ''),
                    'similarity_score': match['score']
                })
            
            return {'success': True, 'data': interactions, 'count': len(interactions)}
        
        except Exception as e:
            print(f"Error querying interactions: {e}")
            return {'success': False, 'error': str(e), 'data': []}
    
    def query_news(self, query_text, top_k=5):
        """Query news namespace"""
        try:
            query_vector = self.generate_embedding(query_text)
            
            results = self.index.query(
                vector=query_vector,
                namespace='news',
                top_k=top_k,
                include_metadata=True
            )
            
            news_items = []
            for match in results['matches']:
                meta = match['metadata']
                news_items.append({
                    'article_id': int(meta.get('article_id', 0)),
                    'headline': meta.get('headline', 'No headline'),
                    'source': meta.get('source', 'Unknown'),
                    'publish_date': meta.get('publish_date', 'N/A'),
                    'relevant_sectors': meta.get('relevant_sectors', ''),
                    'relevant_strategies': meta.get('relevant_strategies', ''),
                    'similarity_score': match['score']
                })
            
            return {'success': True, 'data': news_items, 'count': len(news_items)}
        
        except Exception as e:
            print(f"Error querying news: {e}")
            return {'success': False, 'error': str(e), 'data': []}
    
    def aggregate_markets_from_deals(self, query_text, top_k=20):
        """
        Aggregate market data from deals to show best markets
        Returns: Market-level insights grouped by market_name
        """
        try:
            print(f"🗺️ Aggregating markets from deals...")
            
            # Get more deals to aggregate by market
            result = self.query_deals(query_text, top_k=top_k)
            
            if not result['success'] or not result['data']:
                return {'success': False, 'data': [], 'count': 0}
            
            # Aggregate by market
            market_aggregates = {}
            
            for deal in result['data']:
                market_name = deal.get('market_name', 'Unknown Market')
                
                if market_name not in market_aggregates:
                    market_aggregates[market_name] = {
                        'market_name': market_name,
                        'region': deal.get('region', 'Unknown'),
                        'market_cluster': deal.get('market_cluster', 'Unknown'),
                        'deals': []
                    }
                
                market_aggregates[market_name]['deals'].append(deal)
            
            # Calculate aggregates
            markets = []
            for market_name, data in market_aggregates.items():
                deals = data['deals']
                avg_irr = sum(d['irr_pct'] for d in deals) / len(deals)
                avg_score = sum(d['score_value'] for d in deals) / len(deals)
                
                markets.append({
                    'market_name': market_name,
                    'region': data['region'],
                    'market_cluster': data['market_cluster'],
                    'deal_count': len(deals),
                    'avg_irr_pct': round(avg_irr, 2),
                    'avg_score': round(avg_score, 0),
                    'top_deal_irr': round(max(d['irr_pct'] for d in deals), 2),
                    'property_types': list(set(d['property_type'] for d in deals)),
                    'similarity_score': deals[0]['similarity_score']
                })
            
            # Sort by average score
            markets.sort(key=lambda x: x['avg_score'], reverse=True)
            
            print(f"✅ Aggregated {len(markets)} unique markets from {len(result['data'])} deals")
            
            return {'success': True, 'data': markets[:5], 'count': len(markets[:5])}
        
        except Exception as e:
            print(f"Error aggregating markets: {e}")
            return {'success': False, 'error': str(e), 'data': []}
    
    def chat(self, user_message):
        """
        Main chat interface with intelligent multi-namespace routing
        
        Returns: dict with success, data, insights, namespaces_queried
        """
        try:
            query_lower = user_message.lower()
            
            # Special handling for market analysis queries
            if ('market' in query_lower or 'markets' in query_lower) and \
               ('best' in query_lower or 'top' in query_lower):
                
                print("🗺️ Detected market analysis query - aggregating deal data")
                
                result = self.aggregate_markets_from_deals(user_message, top_k=20)
                
                if result['success'] and result['data']:
                    insights = f"Found {len(result['data'])} top markets based on deal performance and ML scores."
                    
                    return {
                        'success': True,
                        'type': 'markets',
                        'data': result['data'],
                        'insights': insights,
                        'count': len(result['data']),
                        'namespaces_queried': ['deals-aggregated']
                    }
            
            # Original namespace detection logic
            namespaces_to_query = self.detect_namespaces(user_message)
            
            # Query all detected namespaces
            all_results = []
            primary_type = None
            
            for namespace in namespaces_to_query:
                if namespace == 'deals':
                    result = self.query_deals(user_message, top_k=5)
                    if result['success'] and result['data']:
                        primary_type = 'deals'
                        all_results.extend(result['data'])
                
                elif namespace == 'lp-profiles':
                    result = self.query_lps(user_message, top_k=5)
                    if result['success'] and result['data']:
                        if not primary_type:
                            primary_type = 'lps'
                        all_results.extend(result['data'])
                
                elif namespace == 'interactions':
                    result = self.query_interactions(user_message, top_k=5)
                    if result['success'] and result['data']:
                        if not primary_type:
                            primary_type = 'interactions'
                        all_results.extend(result['data'])
                
                elif namespace == 'news':
                    result = self.query_news(user_message, top_k=5)
                    if result['success'] and result['data']:
                        if not primary_type:
                            primary_type = 'news'
                        all_results.extend(result['data'])
            
            # Limit to top 5 results
            limited_results = all_results[:5]
            
            # Generate insights based on limited results
            if limited_results:
                if primary_type == 'deals':
                    insights = f"Found {len(limited_results)} investment opportunities based on your query."
                elif primary_type == 'lps':
                    insights = f"Found {len(limited_results)} matching investors based on your criteria."
                elif primary_type == 'interactions':
                    insights = f"Found {len(limited_results)} LP interactions based on your search."
                elif primary_type == 'news':
                    insights = f"Found {len(limited_results)} relevant news articles."
                else:
                    insights = f"Found {len(limited_results)} results."
                
                print(f"✅ RAG Success: {len(limited_results)} results")
                
                return {
                    'success': True,
                    'type': primary_type,
                    'data': limited_results,
                    'insights': insights,
                    'count': len(limited_results),
                    'namespaces_queried': namespaces_to_query
                }
            
            # Fallback
            return {
                'success': False,
                'error': 'Could not find relevant results. Try asking about deals, LPs, interactions, or news.',
                'data': []
            }
        
        except Exception as e:
            print(f"❌ Chat error: {e}")
            return {
                'success': False,
                'error': str(e),
                'data': []
            }


# Standalone functions for API use
_handler = None

def get_handler():
    """Get or create singleton handler"""
    global _handler
    if _handler is None:
        _handler = RAGChatHandler()
    return _handler

def query_deals_api(query_text, top_k=5):
    """API function for deals"""
    handler = get_handler()
    return handler.query_deals(query_text, top_k)

def query_lps_api(query_text, top_k=5):
    """API function for LPs"""
    handler = get_handler()
    return handler.query_lps(query_text, top_k)

def query_interactions_api(query_text, top_k=5):
    """API function for interactions"""
    handler = get_handler()
    return handler.query_interactions(query_text, top_k)

def query_news_api(query_text, top_k=5):
    """API function for news"""
    handler = get_handler()
    return handler.query_news(query_text, top_k)

def chat_api(user_message):
    """API function for chat"""
    handler = get_handler()
    return handler.chat(user_message)