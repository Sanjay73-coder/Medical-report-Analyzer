import streamlit as st
import json
import os
from extractor import extract_text_from_report
from ai_agent import analyze_medical_report_agent

# Configure the web page layout
st.set_page_config(page_title="Generalized Medical AI", page_icon="🏥", layout="wide")

st.title("🏥 Generalized Medical Report AI Agent")
st.subheader("Upload any lab report, MRI, or discharge summary (Images/PDFs) for generalized automated extraction using Ollama.")
st.markdown("---")

st.info("🧠 AI Medical Expert Mode: Using 'Llama3:8b' with deep medical reasoning. Analyzing ALL pages with high-resolution OCR.")

st.markdown("### Upload Report Document(s)")
uploaded_files = st.file_uploader("Drop report files here...", type=["png", "jpg", "jpeg", "pdf", "tiff"], accept_multiple_files=True)

if st.button("🚀 Process & Summarize Report", type="primary"):
    if uploaded_files:
        all_raw_text = []
        temp_paths = []
        
        with st.status("🔍 Processing documents...", expanded=True) as status:
            for i, uploaded_file in enumerate(uploaded_files):
                st.write(f"Step 1.{i+1}: Extracting from {uploaded_file.name}...")
                temp_path = f"temp_{uploaded_file.name}"
                with open(temp_path, "wb") as f:
                    f.write(uploaded_file.getbuffer())
                temp_paths.append(temp_path)
                
                raw_text = extract_text_from_report(temp_path)
                all_raw_text.append(f"--- Document: {uploaded_file.name} ---\n{raw_text}")
            
            combined_raw_text = "\n\n".join(all_raw_text)
            
            if not combined_raw_text.strip() or "Error" in combined_raw_text:
                status.update(label="❌ Extraction Failed", state="error", expanded=True)
                st.error("Failed to extract text from the provided files.")
                st.stop()
                
            st.write("Step 2: Ollama AI reasoning & structuring (Unified Analysis)...")
            final_analysis = analyze_medical_report_agent(combined_raw_text)
            status.update(label="✅ Analysis Complete!", state="complete", expanded=False)
            
        st.success(f"✅ Processed {len(uploaded_files)} file(s) successfully!")
        st.markdown("---")
        
        if isinstance(final_analysis, dict) and "error" in final_analysis:
            st.error(final_analysis["error"])
        else:
                st.header("🌟 Patient-Friendly Analysis")
                st.info(final_analysis.get("layman_summary", "No summary provided."))
                
                col1, col2 = st.columns([1, 1])
                
                with col1:
                    st.subheader("👤 Patient Demographics")
                    st.json(final_analysis.get("patient_demographics", {}))
                    
                    st.subheader("📝 Diagnoses & Findings (Simplified)")
                    findings = final_analysis.get("diagnoses_and_findings", [])
                    if findings:
                        for item in findings:
                            if isinstance(item, dict):
                                with st.expander(f"🔍 {item.get('term', 'Unknown Term')}"):
                                    st.write(item.get('layman_explanation', 'No explanation provided.'))
                            else:
                                st.write(f"- {item}")
                    else:
                        st.write("No specific findings identified.")
                    
                with col2:
                    st.subheader("🧪 Lab Results")
                    test_results = final_analysis.get("laboratory_results", [])
                    if test_results:
                        # Displaying results with status colors
                        for res in test_results:
                            status = res.get('status', 'Normal')
                            color = "red" if status == "Critical" else "orange" if status == "Abnormal" else "green"
                            with st.expander(f"**{res.get('test_name')}**: {res.get('result')} {res.get('unit', '')} (:{color}[{status}])"):
                                st.write(f"**Reference Range:** {res.get('reference_range', 'N/A')}")
                                st.write(f"**What this means:** {res.get('layman_explanation', 'No explanation provided.')}")
                    else:
                        st.write("No lab results found.")
                        
                    st.subheader("💊 Medications & Recommendations")
                    meds = final_analysis.get("medications_and_recommendations", [])
                    if meds:
                        for med in meds:
                            if isinstance(med, dict):
                                with st.expander(f"📦 {med.get('item', 'Recommendation')}"):
                                    st.write(f"**Purpose:** {med.get('purpose', 'N/A')}")
                                    st.write(f"**How to use:** {med.get('instructions', 'N/A')}")
                            else:
                                st.write(f"- {med}")
                
                st.markdown("---")
                st.subheader("🤖 Agent Thought Process")
                st.caption(final_analysis.get("agent_thought_process", "N/A"))
                
                with st.expander("View Full Structured JSON Data (For Developers)"):
                    st.json(final_analysis)

        # Clean up temporary files
        for temp_path in temp_paths:
            if os.path.exists(temp_path):
                os.remove(temp_path)
    else:
        st.warning("Please upload one or more report files first!")
