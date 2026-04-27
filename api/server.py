"""
PERE AI Copilot - Complete FastAPI Server
Integrates: RAG Chat, Memo Generation, LP Matching, PPT Generation
"""

from fastapi import FastAPI, HTTPException
from fastapi.responses import HTMLResponse, JSONResponse, FileResponse
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel
import os
import sys
import traceback
import pandas as pd
from datetime import datetime
import base64

# Fix imports by adding parent directory to path
current_dir = os.path.dirname(os.path.abspath(__file__))
parent_dir = os.path.dirname(current_dir)
sys.path.insert(0, parent_dir)

print(f"Project root: {parent_dir}")
print(f"Current directory: {current_dir}")

# ============================================================================
# IMPORT AGENT MODULES
# ============================================================================

# Import RAG chat handler (Pinecone-based, no SQL dependency)
try:
    from src.agents.rag_chat_handler import chat_api, query_interactions_api, query_deals_api, query_lps_api, query_news_api
    rag_handler_available = True
    print("✅ RAG Chat Handler loaded (Pinecone-based)")
except ImportError as e:
    print(f"❌ RAG handler not available: {e}")
    rag_handler_available = False

# Import memo generator
try:
    from src.agents.memo_generator import generate_investment_memo
    memo_generator_available = True
    print("✅ Memo Generator loaded")
except ImportError as e:
    print(f"❌ Memo generator not available: {e}")
    memo_generator_available = False

# Import LP matcher
try:
    from src.agents.lp_matcher import match_lps_to_deal
    lp_matcher_available = True
    print("✅ LP Matcher loaded")
except ImportError as e:
    print(f"❌ LP matcher not available: {e}")
    lp_matcher_available = False

# Import PPT generator
try:
    from src.agents.ppt_generator import generate_lp_presentation
    ppt_generator_available = True
    print("✅ PPT Generator loaded")
except ImportError as e:
    print(f"❌ PPT generator not available: {e}")
    ppt_generator_available = False

# ============================================================================
# INITIALIZE FASTAPI APP
# ============================================================================

app = FastAPI(
    title="PERE AI Copilot API",
    version="3.0.0",
    description="Full-Cycle Investment Intelligence Platform"
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files (CSS, JS)
templates_dir = os.path.join(current_dir, 'templates')
if os.path.exists(templates_dir):
    app.mount("/static", StaticFiles(directory=templates_dir), name="static")
    print(f"✅ Static files mounted from: {templates_dir}")
else:
    print(f"⚠️ Templates directory not found: {templates_dir}")

# ============================================================================
# REQUEST/RESPONSE MODELS
# ============================================================================

from typing import Optional, List, Dict, Any

class ChatRequest(BaseModel):
    question: str

class ChatResponse(BaseModel):
    success: bool
    question: Optional[str] = None
    sql_query: Optional[str] = None
    data: Optional[List[Dict[str, Any]]] = None
    insights: Optional[str] = None
    row_count: Optional[int] = None
    error: Optional[str] = None
    conversation_type: Optional[str] = None

# ============================================================================
# MAIN ROUTES
# ============================================================================

@app.get("/", response_class=HTMLResponse)
async def get_copilot_interface():
    """Serve the main PERE AI Copilot interface"""
    try:
        html_path = os.path.join(templates_dir, 'copilot_interface.html')
        with open(html_path, 'r', encoding='utf-8') as file:
            return HTMLResponse(content=file.read())
    except FileNotFoundError:
        return HTMLResponse(
            content="<h1>Error: copilot_interface.html not found in templates folder</h1>",
            status_code=404
        )
    except Exception as e:
        return HTMLResponse(
            content=f"<h1>Error loading interface: {str(e)}</h1>",
            status_code=500
        )

@app.get("/styles.css")
async def get_styles():
    """Serve CSS file"""
    try:
        css_path = os.path.join(templates_dir, 'styles.css')
        return FileResponse(css_path, media_type="text/css")
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=404)

@app.get("/app.js")
async def get_app_js():
    """Serve JavaScript file"""
    try:
        js_path = os.path.join(templates_dir, 'app.js')
        return FileResponse(js_path, media_type="application/javascript")
    except Exception as e:
        return JSONResponse({"error": str(e)}, status_code=404)

# ============================================================================
# CHAT ENDPOINT (RAG-BASED)
# ============================================================================

@app.post("/api/chat")
async def chat_endpoint(request: ChatRequest):
    """
    Main chat endpoint with intelligent multi-namespace routing
    """
    try:
        print(f"\n🔍 Processing: {request.question}")
        
        # Call RAG handler
        result = chat_api(request.question)
        
        # Debug logging
        print(f"📊 Result type: {result.get('type')}")
        print(f"📊 Data count: {len(result.get('data', []))}")
        print(f"📊 Success: {result.get('success')}")
        
        # IMPORTANT: Return the exact structure the frontend expects
        return {
            "success": result.get('success', False),
            "type": result.get('type'),
            "data": result.get('data', []),
            "insights": result.get('insights'),
            "count": result.get('count', 0),
            "namespaces_queried": result.get('namespaces_queried', []),
            "error": result.get('error')
        }
    
    except Exception as e:
        print(f"❌ Chat endpoint error: {e}")
        import traceback
        traceback.print_exc()
        return {
            "success": False,
            "error": str(e),
            "data": []
        }

@app.get("/api/sample-questions")
async def get_sample_questions():
    """Get sample questions"""
    return {
        "questions": [
            "Show me the best markets for multifamily",
            "Find top-scoring deals",
            "Show me deals with IRR above 15%",
            "Find LPs interested in Core-Plus strategy",
            "Show me High Growth markets"
        ]
    }

@app.get("/api/conversation/reset")
async def reset_conversation():
    """Reset conversation (placeholder for future memory)"""
    return {"status": "success", "message": "Conversation reset"}

# ============================================================================
# MEMO GENERATION ENDPOINT
# ============================================================================

@app.post("/api/generate-memo/{deal_id}")
async def generate_memo_endpoint(deal_id: int):
    """Generate investment memo PDF for a deal"""
    
    if not memo_generator_available:
        return JSONResponse({
            "success": False,
            "error": "Memo generator not available. Check src/agents/memo_generator.py"
        }, status_code=503)
    
    try:
        print(f"\n{'='*60}")
        print(f"📄 API REQUEST: Generate Memo for Deal {deal_id}")
        print(f"{'='*60}\n")
        
        # Generate memo
        result = generate_investment_memo(deal_id)
        
        if result['status'] == 'success':
            # Read file and convert to base64
            with open(result['file_path'], 'rb') as f:
                pdf_data = base64.b64encode(f.read()).decode('utf-8')
            
            print(f"✅ Memo generated successfully")
            print(f"📁 File: {result['file_name']}")
            print(f"{'='*60}\n")
            
            return JSONResponse({
                "success": True,
                "deal_id": deal_id,
                "data": pdf_data,
                "filename": result['file_name'],
                "message": result['message']
            })
        else:
            print(f"❌ Memo generation failed: {result.get('error')}")
            return JSONResponse({
                "success": False,
                "error": result['error']
            }, status_code=500)
    
    except Exception as e:
        print(f"❌ Exception: {str(e)}")
        traceback.print_exc()
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

# ============================================================================
# LP MATCHING ENDPOINT
# ============================================================================

@app.post("/api/match-lps/{deal_id}")
async def match_lps_endpoint(deal_id: int, top_n: int = 10):
    """Match LPs to a deal using AI"""
    
    if not lp_matcher_available:
        return JSONResponse({
            "success": False,
            "error": "LP matcher not available. Check src/agents/lp_matcher.py"
        }, status_code=503)
    
    try:
        print(f"\n{'='*60}")
        print(f"🎯 API REQUEST: Match LPs for Deal {deal_id}")
        print(f"{'='*60}\n")
        
        # Match LPs
        result = match_lps_to_deal(deal_id, top_n=top_n)
        
        if result['status'] == 'success':
            print(f"✅ LP matching successful")
            print(f"🤝 Found {result['total_matches']} matches")
            print(f"{'='*60}\n")
            
            return JSONResponse({
                "success": True,
                "deal_id": deal_id,
                "deal_name": result['deal_name'],
                "total_matches": result['total_matches'],
                "matched_lps": result['matched_lps'],
                "message": result['message']
            })
        else:
            print(f"❌ LP matching failed: {result.get('error')}")
            return JSONResponse({
                "success": False,
                "error": result['error']
            }, status_code=500)
    
    except Exception as e:
        print(f"❌ Exception: {str(e)}")
        traceback.print_exc()
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

# ============================================================================
# PPT GENERATION ENDPOINT
# ============================================================================

@app.post("/api/generate-presentation/{deal_id}/{lp_id}")
async def generate_presentation_endpoint(deal_id: int, lp_id: int):
    """Generate personalized LP presentation"""
    
    if not ppt_generator_available:
        return JSONResponse({
            "success": False,
            "error": "PPT generator not available. Check src/agents/ppt_generator.py"
        }, status_code=503)
    
    try:
        print(f"\n{'='*60}")
        print(f"📊 API REQUEST: Generate PPT for Deal {deal_id}, LP {lp_id}")
        print(f"{'='*60}\n")
        
        # Generate presentation
        result = generate_lp_presentation(deal_id, lp_id)
        
        if result['status'] == 'success':
            # Read file and convert to base64
            with open(result['file_path'], 'rb') as f:
                pptx_data = base64.b64encode(f.read()).decode('utf-8')
            
            print(f"✅ Presentation generated successfully")
            print(f"📁 File: {result['file_name']}")
            print(f"📄 Slides: {result['slides']}")
            print(f"{'='*60}\n")
            
            return JSONResponse({
                "success": True,
                "deal_id": deal_id,
                "lp_id": lp_id,
                "data": pptx_data,
                "filename": result['file_name'],
                "slides": result['slides'],
                "message": result['message']
            })
        else:
            print(f"❌ Presentation generation failed: {result.get('error')}")
            return JSONResponse({
                "success": False,
                "error": result['error']
            }, status_code=500)
    
    except Exception as e:
        print(f"❌ Exception: {str(e)}")
        traceback.print_exc()
        return JSONResponse({
            "success": False,
            "error": str(e)
        }, status_code=500)

# ============================================================================
# HEALTH CHECK
# ============================================================================

@app.get("/api/health")
async def health_check():
    """Health check with feature status"""
    return {
        "status": "healthy",
        "version": "3.0.0",
        "features": {
            "rag_chat": rag_handler_available,
            "memo_generator": memo_generator_available,
            "lp_matcher": lp_matcher_available,
            "ppt_generator": ppt_generator_available
        },
        "capabilities": [
            "RAG-based chat (Pinecone)" if rag_handler_available else "RAG chat (unavailable)",
            "Investment memo generation (PDF)" if memo_generator_available else "Memo generation (unavailable)",
            "AI-powered LP matching" if lp_matcher_available else "LP matching (unavailable)",
            "Personalized presentations (PPTX)" if ppt_generator_available else "Presentations (unavailable)"
        ]
    }

# ============================================================================
# MAIN
# ============================================================================

if __name__ == "__main__":
    import uvicorn
    
    print("\n" + "=" * 80)
    print("🚀 PERE AI COPILOT - FULL-CYCLE INVESTMENT INTELLIGENCE")
    print("=" * 80)
    print(f"🌐 URL: http://localhost:8000")
    print(f"🌐 Alternative: http://127.0.0.1:8000")
    print("-" * 80)
    print("📊 FEATURE STATUS:")
    print(f"   {'✅' if rag_handler_available else '❌'} RAG Chat Handler (Pinecone)")
    print(f"   {'✅' if memo_generator_available else '❌'} Investment Memo Generator")
    print(f"   {'✅' if lp_matcher_available else '❌'} LP Matching Engine")
    print(f"   {'✅' if ppt_generator_available else '❌'} PPT Generator")
    print("-" * 80)
    print("🎯 CAPABILITIES:")
    print("   • RAG-powered chat (Vector search with Pinecone)")
    print("   • Query markets, deals, LPs using natural language")
    print("   • AI-generated investment memos (PDF download)")
    print("   • Vector-based LP matching with AI explanations")
    print("   • Personalized LP presentations (PPTX download)")
    print("=" * 80 + "\n")
    
    try:
        uvicorn.run(app, host="0.0.0.0", port=8000, log_level="info")
    except Exception as e:
        print(f"❌ Server failed to start on port 8000: {e}")
        print("💡 Trying port 8001...")
        try:
            uvicorn.run(app, host="0.0.0.0", port=8001, log_level="info")
        except Exception as e2:
            print(f"❌ Server failed to start on port 8001: {e2}")
            print("💡 Try: python server.py")