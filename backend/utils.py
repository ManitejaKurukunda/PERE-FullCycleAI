"""
Utility functions for Investment Copilot
"""

from dotenv import load_dotenv
import os
import pyodbc
from openai import OpenAI
from pinecone import Pinecone

# Load environment variables
load_dotenv('config/.env')

def get_sql_connection():
    """Get pyodbc connection (for inserts/updates)"""
    DATABASE_CONFIG = {
        'driver': os.getenv('SQL_DRIVER'),
        'server': os.getenv('SQL_SERVER'),
        'database': 'InvestmentFullCycleDB'
    }
    
    connection_string = f"""
        DRIVER={{{DATABASE_CONFIG['driver']}}};
        SERVER={DATABASE_CONFIG['server']};
        DATABASE={DATABASE_CONFIG['database']};
        Trusted_Connection=yes;
    """
    
    return pyodbc.connect(connection_string)

def get_sql_engine():
    """Get SQLAlchemy engine (for pandas read_sql)"""
    
    connection_string = f"""
        DRIVER={{{os.getenv('SQL_DRIVER')}}};
        SERVER={os.getenv('SQL_SERVER')};
        DATABASE=InvestmentFullCycleDB;
        Trusted_Connection=yes;
    """
    
    connection_url = URL.create(
        "mssql+pyodbc",
        query={"odbc_connect": connection_string}
    )
    
    return create_engine(connection_url)

def get_openai_client():
    """Get OpenAI client"""
    api_key = os.getenv('OPENAI_API_KEY')
    return OpenAI(api_key=api_key)

def get_pinecone_client():
    """Get Pinecone client"""
    api_key = os.getenv('PINECONE_API_KEY')
    return Pinecone(api_key=api_key)

def get_embeddings(text, model="text-embedding-3-small"):
    """Generate embeddings using OpenAI"""
    client = get_openai_client()
    response = client.embeddings.create(
        input=text,
        model=model
    )
    return response.data[0].embedding
