from backend.app.database import SessionLocal
from sqlalchemy import text

s = SessionLocal()
s.execute(text("""
    UPDATE cells 
    SET hazard_class = CASE 
        WHEN combined_hazard >= 0.65 THEN 'Red'
        WHEN combined_hazard >= 0.52 THEN 'Amber'
        ELSE 'Green'
    END
    WHERE district_id = 'wayanad'
"""))
s.commit()

results = s.execute(text("SELECT hazard_class, count(*) FROM cells WHERE district_id='wayanad' GROUP BY hazard_class")).fetchall()
print("Updated cell counts by class:")
for r in results:
    print(f"  {r[0]}: {r[1]}")
