import json
from graph_engine import MedicalGraphEngine
from datetime import datetime

class HealthTrajectoryAnalyzer:
    def __init__(self):
        self.db = MedicalGraphEngine()

    def calculate_marker_velocity(self, patient_id, marker_name):
        """
        Pulls chronological values for a biomarker from the Neo4j graph network
        and calculates its trajectory velocity over time.
        """
        # Cypher query to pull historical records sorted by report date
        query = """
        MATCH (p:Patient {id: $p_id})-[:HAD_REPORT]->(r:LabReport)-[:CONTAINS_RECORD]->(v:RecordedValue)-[:MEASUREMENT_OF]->(m:Biomarker {name: $marker})
        RETURN r.date AS date, v.value AS value, m.reference_range AS ref
        """
        
        with self.db.driver.session() as session:
            result = session.run(query, p_id=patient_id, marker=marker_name)
            records = []
            
            for record in result:
                # Convert date string to a Python datetime object for true time math
                try:
                    date_obj = datetime.strptime(record["date"], "%d/%m/%Y")
                    records.append({
                        "date": date_obj,
                        "value": record["value"],
                        "reference": record["ref"]
                    })
                except ValueError:
                    continue
                    
            # Sort records chronologically (oldest to newest)
            records.sort(key=lambda x: x["date"])
            
            if len(records) < 2:
                return f"ℹ️ Insufficient historical nodes in graph to compute velocity trajectory for {marker_name}."
            
            # --- TRAJECTORY MATH ENGINE ---
            first_record = records[0]
            last_record = records[-1]
            
            # Calculate time difference in days ($\Delta t$)
            delta_time = (last_record["date"] - first_record["date"]).days
            if delta_time == 0: delta_time = 1 # Avoid division by zero
            
            # Calculate value difference ($\Delta V$)
            delta_value = last_record["value"] - first_record["value"]
            
            # Velocity = Change in value per day
            velocity = delta_value / delta_time
            
            summary = {
                "marker": marker_name,
                "days_tracked": delta_time,
                "initial_value": first_record["value"],
                "latest_value": last_record["value"],
                "velocity_per_day": round(velocity, 4),
                "status": "STABLE"
            }
            
            # If the value is dropping faster than a threshold, flag an alert
            if velocity < -0.02: 
                summary["status"] = "🚨 CRITICAL DOWNWARD TRAJECTORY FLAG"
            elif velocity > 0.02:
                summary["status"] = "📈 UPWARD TREND"
                
            return summary

if __name__ == "__main__":
    # Let's seed an older historical record into the database first to calculate a trajectory line!
    print("⏳ Seeding an older historical lab node into your graph for comparison...")
    
    historical_data = [
      {"marker": "HEMOGLOBIN", "observed_value": 16.8, "unit": "G/DL", "reference_range": "13-17"},
      {"marker": "TOTAL LEUKOCYTE COUNT", "observed_value": 7200.0, "unit": "CUMM", "reference_range": "4,800 - 10,800"}
    ]
    
    # We will simulate a past lab report from 3 months earlier (June 2024)
    engine = MedicalGraphEngine()
    engine.load_patient_record(
        patient_id="PT-54826", 
        patient_name="Mr. Saubhik Bhaumik", 
        test_date="17/07/2024", 
        structured_metrics=historical_data
    )
    engine.close()
    
    # Run the analytics engine over our graph nodes
    print("\n📊 Computing continuous time-series trajectory vectors...")
    analyzer = HealthTrajectoryAnalyzer()
    
    # Track what happened to Hemoglobin between July and October
    hb_trend = analyzer.calculate_marker_velocity("PT-54826", "HEMOGLOBIN")
    print("\n", json.dumps(hb_trend, indent=2))
    
    analyzer.db.close()