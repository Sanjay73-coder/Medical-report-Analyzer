from neo4j import GraphDatabase
import json

class MedicalGraphEngine:
    def __init__(self):
        # Establish connection to your local free Neo4j instance
        # If your password is different than password123, change it here!
        self.uri = "bolt://127.0.0.1:7687"
        self.auth = ("neo4j", "password123")
        self.driver = GraphDatabase.driver(self.uri, auth=self.auth)

    def close(self):
        self.driver.close()

    def load_patient_record(self, patient_id, patient_name, test_date, structured_metrics):
        """
        Injects structured JSON metrics into the Neo4j graph, 
        connecting the patient to their timeline and biological markers.
        """
        # This Cypher query builds the structural connections:
        # Patient -> Had Report -> Measures -> Marker
        query = """
        MERGE (p:Patient {id: $p_id})
        SET p.name = $p_name
        
        CREATE (r:LabReport {date: $date})
        CREATE (p)-[:HAD_REPORT]->(r)
        
        FOREACH (metric IN $metrics |
            MERGE (m:Biomarker {name: metric.marker})
            SET m.unit = metric.unit, m.reference_range = metric.reference_range
            
            CREATE (v:RecordedValue {value: metric.observed_value})
            CREATE (r)-[:CONTAINS_RECORD]->(v)
            CREATE (v)-[:MEASUREMENT_OF]->(m)
        )
        """
        with self.driver.session() as session:
            session.run(query, p_id=patient_id, p_name=patient_name, date=test_date, metrics=structured_metrics)
            print(f"✅ Success: Successfully mapped test record for {patient_name} on {test_date} into the Neo4j Graph!")

if __name__ == "__main__":
    # Let's run a test loop using the output from your extractor script
    # We will pretend this is the extracted data we generated in Step 2
    mock_extracted_json = [
      {
        "marker": "HEMOGLOBIN",
        "observed_value": 15.0,
        "unit": "G/DL",
        "reference_range": "13-17"
      },
      {
        "marker": "TOTAL LEUKOCYTE COUNT",
        "observed_value": 5100.0,
        "unit": "CUMM",
        "reference_range": "4,800 - 10,800"
      }
    ]
    
    print("🔄 Initializing Local Neo4j Connection Instance...")
    try:
        engine = MedicalGraphEngine()
        
        # We pass a sample Patient ID, Name, Date, and our clean dataset metrics array
        engine.load_patient_record(
            patient_id="PT-9942", 
            patient_name="Mr. Saubhik Bhaumik", 
            test_date="17/10/2024", 
            structured_metrics=mock_extracted_json
        )
        engine.close()
    except Exception as e:
        print(f"❌ Connection Failed: Ensure Neo4j Desktop is running locally! Error details: {e}")