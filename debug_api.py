import requests

def check_dashboard():
    try:
        resp = requests.get("http://127.0.0.1:8000/api/dashboard")
        print(f"Status: {resp.status_code}")
        print(f"Headers: {resp.headers}")
        print("Body:")
        print(resp.json())
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    check_dashboard()
