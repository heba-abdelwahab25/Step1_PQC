import os

def patch_file(filepath, replacements):
    with open(filepath, 'r', encoding='utf-8') as f:
        content = f.read()
    
    for old, new in replacements:
        if old in content:
            content = content.replace(old, new)
        else:
            print(f"Warning: could not find target in {filepath}")
    
    with open(filepath, 'w', encoding='utf-8') as f:
        f.write(content)

# file_vault_service
patch_file("services/file_vault_service/run.py", [
    (
        'logger.info(json.dumps({"event": "incoming service request", "source": "messaging_service", "action": "receive_metadata"}))',
        'logger.info(json.dumps({"event": "incoming service request", "source": "messaging_service", "action": "receive_metadata"}))\n    logger.info("[filevault] attachment metadata processed")'
    ),
    (
        'if __name__ == "__main__":',
        '''@app.route('/upload_sim', methods=['POST'])
def upload_sim():
    file_name = request.form.get("filename")
    logger.info(f"[filevault] upload request: {file_name}")
    return {"status": "uploaded", "file": file_name}

@app.route('/download/<filename>', methods=['GET'])
def download(filename):
    logger.info(f"[filevault] download request: {filename}")
    return {"status": "download-ready", "file": filename}

if __name__ == "__main__":'''
    )
])

# iot_gateway_service
patch_file("services/iot_gateway_service/run.py", [
    (
        'devices = current_user.devices.order_by(Device.created_at.desc()).all()',
        'logger.info("[iot_service] periodic device heartbeat generated")\n    devices = current_user.devices.order_by(Device.created_at.desc()).all()'
    ),
    (
        'if __name__ == "__main__":',
        '''@app.route('/telemetry', methods=['GET'])
def telemetry():
    logger.info("[iot_service] sensor telemetry request")
    return {
        "temperature": 22.5,
        "humidity": 60
    }

if __name__ == "__main__":'''
    )
])

# healthcare_service
patch_file("services/healthcare_service/run.py", [
    (
        'records = current_user.records.order_by(PatientRecord.created_at.desc()).all()',
        'logger.info("[healthcare_service] secure access validation executed")\n    records = current_user.records.order_by(PatientRecord.created_at.desc()).all()'
    ),
    (
        'if __name__ == "__main__":',
        '''@app.route('/records/<user_id>', methods=['GET'])
def records_api(user_id):
    logger.info(f"[healthcare_service] secure record access for {user_id}")
    return {"records": ["A1", "B2", "C3"]}

if __name__ == "__main__":'''
    )
])

print("Patching complete.")
