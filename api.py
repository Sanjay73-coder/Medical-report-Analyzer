import os
import uvicorn
import uuid
import asyncio
from concurrent.futures import ProcessPoolExecutor
from fastapi import FastAPI, File, UploadFile, Form, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
import database

app = FastAPI(title="Medical AI API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

process_pool = ProcessPoolExecutor(max_workers=4)

@app.on_event("startup")
def startup_event():
    database.init_db()

@app.on_event("shutdown")
def shutdown_event():
    process_pool.shutdown(wait=True)

@app.get("/")
async def root():
    return {"status": "online", "message": "Medical AI API is running"}

def run_analysis_in_process(job_id: str, temp_paths: list, past_temp_paths: list, language: str):
    # Context Isolation: Re-import required modules explicitly for this process
    import os
    import database
    from gemini_agent import analyze_document_multimodal
    from extractor import extract_text_from_report
    from lab_heuristics import check_heuristic_parsers
    
    database.update_job(job_id, status="processing", progress="Starting...")

    try:
        if not temp_paths:
            raise ValueError("No current files provided.")

        # --- STEP 1: Try Gemini AI first (primary path) ---
        print(f"[Job {job_id}] Sending {len(temp_paths)} file(s) to Gemini AI...")
        database.update_job(job_id, status="processing", progress="Analyzing with Gemini AI (this may take 10-20 seconds)...")
        final_analysis = analyze_document_multimodal(temp_paths, past_temp_paths, language)

        # --- STEP 2: If Gemini quota exhausted, try Local AI (Ollama) ---
        if "error" in final_analysis and final_analysis["error"] == "TRIGGER_LOCAL_HEURISTIC":
            print(f"[Job {job_id}] Gemini exhausted! Trying Local AI (Ollama Tier 2)...")
            database.update_job(job_id, status="processing", progress="Gemini limited. Falling back to Local AI (Ollama)...")
            try:
                print(f"[Job {job_id}] Running OCR for Local AI...")
                text = extract_text_from_report(temp_paths[0])
                from ai_agent import analyze_medical_report_agent
                local_result = analyze_medical_report_agent(text, model_name='llama3:8b')
                
                result_payload = {
                    "report_summary": local_result.get("layman_summary", "Summary via Local AI"),
                    "components": [
                        {
                            "parameter_name": l.get("test_name"),
                            "value": l.get("result"),
                            "normal_range": l.get("reference_range"),
                            "status": l.get("status"),
                            "explanation": l.get("layman_explanation", ""),
                            "past_value": "", "trend": ""
                        } for l in local_result.get("laboratory_results", [])
                    ],
                    "medical_terms_explained": {f.get("term"): f.get("summary") for f in local_result.get("diagnoses_and_findings", [])},
                    "key_concerns": [],
                    "actionable_steps": local_result.get("medications_and_recommendations", []),
                    "ai_verdict": "Processed via Local Offline Intelligence (Tier 2)."
                }
                database.update_job(job_id, status="completed", result=result_payload)
            except Exception as local_err:
                # --- STEP 3: Last resort — heuristic parser ---
                print(f"[Job {job_id}] Local AI failed: {local_err}. Using Emergency Heuristic Engine (Tier 3)...")
                database.update_job(job_id, status="processing", progress="Using Emergency Heuristic Engine...")
                text = extract_text_from_report(temp_paths[0])
                forced_result = check_heuristic_parsers(text, language, force_generic=True)
                if forced_result:
                    database.update_job(job_id, status="completed", result=forced_result)
                else:
                    database.update_job(job_id, status="error", error="All AI intelligence tiers exhausted.")

        elif "error" in final_analysis and len(final_analysis) == 1:
            database.update_job(job_id, status="error", error=final_analysis["error"])
        else:
            database.update_job(job_id, status="completed", result=final_analysis)

    except Exception as e:
        import traceback
        traceback.print_exc()
        database.update_job(job_id, status="error", error=str(e))
    finally:
        for p in temp_paths + past_temp_paths:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except:
                pass


@app.post("/api/analyze")
async def analyze_report(
    files: list[UploadFile] = File(...),
    past_files: list[UploadFile] = File(None),
    language: str = Form("English")
):
    temp_paths = []
    past_temp_paths = []
    
    try:
        # Save current files locally
        for file in files:
            temp_path = f"tmp_current_{file.filename}"
            with open(temp_path, "wb") as f:
                f.write(await file.read())
            temp_paths.append(temp_path)
            
        # Save past files locally if provided
        if past_files:
            for file in past_files:
                if file.filename: # Skip empty files if any get through
                    temp_path = f"tmp_past_{file.filename}"
                    with open(temp_path, "wb") as f:
                        f.write(await file.read())
                    past_temp_paths.append(temp_path)
            
        job_id = str(uuid.uuid4())
        
        # Persist standard status before offloading
        database.create_job(job_id)
        
        # Offload safely to process pool (bypassing GIL)
        loop = asyncio.get_running_loop()
        loop.run_in_executor(process_pool, run_analysis_in_process, job_id, temp_paths, past_temp_paths, language)
        
        return JSONResponse(status_code=202, content={"job_id": job_id, "status": "processing"})

    except Exception as e:
        import traceback
        traceback.print_exc()
        # Clean up synchronously since job failed to queue
        for p in temp_paths + past_temp_paths:
            try:
                if os.path.exists(p):
                    os.remove(p)
            except:
                pass
        return JSONResponse(status_code=500, content={"error": str(e)})

@app.get("/api/status/{job_id}")
async def get_job_status(job_id: str):
    job = database.get_job(job_id)
    if not job:
        return JSONResponse(status_code=404, content={"error": "Job not found"})
    return job

if __name__ == "__main__":
    uvicorn.run(app, host="0.0.0.0", port=8005)
