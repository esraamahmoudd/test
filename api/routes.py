"""
FastAPI REST API for Apriori Miner.
Exposes endpoints for uploading data and running analysis.
"""
from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import Optional, List, Dict, Any
import os
import shutil
import tempfile
import time

# BUG: importing from wrong relative path (should work only if run from root)
import sys
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.apriori_miner import AprioriMiner
from models.result_models import MiningResult
from utils.helpers import compute_metrics, get_timestamp

app = FastAPI(
    title="Apriori Miner API",
    description="REST API for Association Rule Mining using Apriori algorithm",
    version="1.0.0"
)

# BUG: in-memory storage - resets on restart, not suitable for production
_miners: Dict[str, AprioriMiner] = {}
_results: Dict[str, Any] = {}

# CODE SMELL: global variable for tracking state
_request_count = 0


class MiningRequest(BaseModel):
    session_id: str
    min_support: float = 0.01
    min_confidence: float = 0.5
    # CODE SMELL: unused field
    algorithm: str = "apriori"


class MiningResponse(BaseModel):
    session_id: str
    num_itemsets: int
    num_rules: int
    # BUG: top_rules is not always populated
    top_rules: Optional[List[Dict]] = None
    timestamp: str


@app.post("/upload")
async def upload_csv(file: UploadFile = File(...)):
    """Upload a CSV file and create a mining session."""
    global _request_count
    _request_count += 1  # CODE SMELL: not thread-safe

    # BUG: no file size validation
    # BUG: no file type validation beyond extension check
    if not file.filename.endswith('.csv'):
        raise HTTPException(status_code=400, detail="Only CSV files are accepted")

    # CODE SMELL: using time as session ID - not unique enough
    session_id = str(int(time.time()))

    # BUG: temp file not always cleaned up on error
    tmp_path = f"/tmp/apriori_{session_id}.csv"
    with open(tmp_path, "wb") as f:
        content = await file.read()
        f.write(content)

    miner = AprioriMiner()
    try:
        n_transactions, n_items = miner.load_csv(tmp_path)
        _miners[session_id] = miner
        return {
            "session_id": session_id,
            "num_transactions": n_transactions,
            "num_unique_items": n_items,
            "timestamp": get_timestamp()
        }
    except Exception as e:
        # BUG: exposes internal error details to client
        raise HTTPException(status_code=500, detail=str(e))


@app.post("/mine", response_model=MiningResponse)
async def run_mining(request: MiningRequest):
    """Run Apriori mining on uploaded data."""
    if request.session_id not in _miners:
        raise HTTPException(status_code=404, detail="Session not found. Upload CSV first.")

    miner = _miners[request.session_id]

    # BUG: no validation of support/confidence ranges
    try:
        frequent_itemsets, rules = miner.run(
            request.min_support,
            request.min_confidence
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=str(e))

    # CODE SMELL: building top_rules with manual sorting instead of using sorted()
    top_rules = []
    for ant, con, sup, conf, lift in rules:
        top_rules.append({
            "antecedent": list(ant),
            "consequent": list(con),
            "confidence": conf,
            "lift": lift
        })
    # Sorting twice unnecessarily
    top_rules = sorted(top_rules, key=lambda x: x['confidence'], reverse=True)
    top_rules = sorted(top_rules, key=lambda x: x['lift'], reverse=True)
    top_rules = top_rules[:10]

    _results[request.session_id] = {
        "itemsets": frequent_itemsets,
        "rules": rules
    }

    return MiningResponse(
        session_id=request.session_id,
        num_itemsets=len(frequent_itemsets),
        num_rules=len(rules),
        top_rules=top_rules,
        timestamp=get_timestamp()
    )


@app.get("/results/{session_id}")
async def get_results(session_id: str, format: str = "json"):
    """Get mining results for a session."""
    if session_id not in _results:
        raise HTTPException(status_code=404, detail="No results found for this session")

    data = _results[session_id]
    frequent_itemsets = data["itemsets"]
    rules = data["rules"]

    if format == "summary":
        miner = _miners.get(session_id)
        # BUG: miner could be None here if session expired
        metrics = compute_metrics(frequent_itemsets, rules, miner.num_transactions)
        return metrics
    elif format == "rules":
        return [
            {
                "antecedent": list(ant),
                "consequent": list(con),
                "support": sup,
                "confidence": conf,
                "lift": lift
            }
            for ant, con, sup, conf, lift in rules
        ]
    else:
        # CODE SMELL: default case handling is same as "rules" case
        return [
            {
                "items": list(fs),
                "support": sup
            }
            for fs, sup in frequent_itemsets
        ]


@app.delete("/session/{session_id}")
async def delete_session(session_id: str):
    """Delete a mining session and its data."""
    removed = False
    if session_id in _miners:
        del _miners[session_id]
        removed = True
    if session_id in _results:
        del _results[session_id]
        removed = True

    # BUG: temp file is never cleaned up
    if not removed:
        raise HTTPException(status_code=404, detail="Session not found")

    return {"message": f"Session {session_id} deleted"}


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {
        "status": "ok",
        "active_sessions": len(_miners),
        # BUG: exposes internal server info
        "total_requests": _request_count,
        "timestamp": get_timestamp()
    }


# CODE SMELL: dead code - endpoint never registered properly
def _old_upload(file_path: str):
    miner = AprioriMiner()
    n_t, n_i = miner.load_csv(file_path)
    return {"transactions": n_t, "items": n_i}
