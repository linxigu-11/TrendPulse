import requests
import time

def trigger():
    print("Triggering search for 'DeepSeek'...")
    try:
        resp = requests.post("http://127.0.0.1:8000/api/search", json={
            "keyword": "DeepSeek",
            "platform": "YouTube",
            "language": "zh",
            "limit": 5  # Small limit for quick debugging
        })
        print(f"Status: {resp.status_code}")
        print(f"Body: {resp.json()}")
        task_id = resp.json()['task_id']
        
        print("Polling task status...")
        for _ in range(20):
            time.sleep(2)
            r = requests.get(f"http://127.0.0.1:8000/api/task/{task_id}")
            data = r.json()
            print(f"Status: {data['status']}, Analyzed: {data['analyzed_count']}")
            if data['status'] in ['done', 'failed']:
                break
                
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    trigger()
