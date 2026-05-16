import json
import traceback
from observer.app import create_app
app = create_app()
with app.app_context():
    try:
        with app.test_client() as client:
            response = client.post("/api/cboom/events/browser", json={"method":"GET","path":"/test","status":200,"latency_ms":12})
            print("STATUS:", response.status_code)
            print("DATA:", response.get_data(as_text=True))
    except Exception as e:
        traceback.print_exc()
