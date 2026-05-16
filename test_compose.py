import requests

def test_compose():
    s = requests.Session()
    
    # Register/Login user A
    s.post('http://127.0.0.1:5003/register', data={'username': 'testuser1', 'password': 'password123'})
    s.post('http://127.0.0.1:5003/login', data={'username': 'testuser1', 'password': 'password123'})
    
    # Register user B via another session just to ensure they exist
    s2 = requests.Session()
    s2.post('http://127.0.0.1:5003/register', data={'username': 'testuser2', 'password': 'password123'})
    
    print("Sending message from testuser1 to testuser2...")
    r = s.post('http://127.0.0.1:5003/compose', data={
        'recipient': 'testuser2',
        'body': 'This is a test message to trigger the inter-service communication!'
    })
    
    if r.status_code == 200:
        print("Message sent successfully. Check your terminal running the services for the JSON logs!")
    else:
        print(f"Failed to send message. Status code: {r.status_code}")

if __name__ == "__main__":
    test_compose()
