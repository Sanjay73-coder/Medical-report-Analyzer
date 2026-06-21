import sqlite3
import json
import logging
from typing import Optional, Dict

DB_PATH = "jobs.sqlite"

def get_connection():
    # Use a 10s timeout to avoid locked DB issues across multiple processes
    conn = sqlite3.connect(DB_PATH, timeout=10.0)
    # Enable WAL mode for high concurrency
    conn.execute('PRAGMA journal_mode=WAL;')
    return conn

def init_db():
    try:
        with get_connection() as conn:
            conn.execute('''
                CREATE TABLE IF NOT EXISTS jobs (
                    job_id TEXT PRIMARY KEY,
                    status TEXT,
                    progress TEXT,
                    result TEXT,
                    error TEXT
                )
            ''')
            conn.commit()
    except Exception as e:
        logging.error(f"Failed to initialize database: {e}")

def create_job(job_id: str):
    with get_connection() as conn:
        conn.execute('''
            INSERT INTO jobs (job_id, status, progress, result, error)
            VALUES (?, ?, ?, ?, ?)
        ''', (job_id, "processing", "Starting...", None, None))
        conn.commit()

def update_job(job_id: str, status: str, progress: str = None, result: dict = None, error: str = None):
    with get_connection() as conn:
        result_json = json.dumps(result) if result else None
        
        # Build query dynamically to only update what's passed
        query = "UPDATE jobs SET status = ?"
        params = [status]
        
        if progress is not None:
            query += ", progress = ?"
            params.append(progress)
            
        if result_json is not None:
            query += ", result = ?"
            params.append(result_json)
            
        if error is not None:
            query += ", error = ?"
            params.append(error)
            
        query += " WHERE job_id = ?"
        params.append(job_id)
        
        conn.execute(query, params)
        conn.commit()

def get_job(job_id: str) -> Optional[Dict]:
    with get_connection() as conn:
        cur = conn.execute("SELECT status, progress, result, error FROM jobs WHERE job_id = ?", (job_id,))
        row = cur.fetchone()
        
        if not row:
            return None
            
        return {
            "status": row[0],
            "progress": row[1],
            "result": json.loads(row[2]) if row[2] else None,
            "error": row[3]
        }
