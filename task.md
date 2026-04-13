# RAG population & collections management for Open WebUI

## Stack

- Python 3.12
- Local pyenv + venv
- uv
- fastapi
- docker compose env + volume bindings to host
- concurrent workers (taskiq)
- web-based control dashboard (actions, status)
- sqlite/postgre/mongo для хранения состояний задач и обработанных файлов + pydantic
- redis для воркеров
- sse/websocket/polling для обновления статусов задач в admin dashboard с backend
- jinja-ssr без фреймворков для frontend
- Без авторизации
- container env из .env через docker compose
- Taskfile для управления окружением

## What to do

Реализовать интерфейс загрузки RAG и размещения загруженных файлов в соответствующих knowledge collection. Пример полного flow для одного файла:

```python
import requests
import time

WEBUI_URL = 'http://localhost:3000'
TOKEN = 'your-api-key-here'

def upload_and_add_to_knowledge(file_path, knowledge_id, timeout=300):
    """
    Upload a file and add it to a knowledge base.
    Properly waits for processing to complete before adding.
    """
    headers = {
        'Authorization': f'Bearer {TOKEN}',
        'Accept': 'application/json'
    }
    
    # Step 1: Upload the file
    with open(file_path, 'rb') as f:
        response = requests.post(
            f'{WEBUI_URL}/api/v1/files/',
            headers=headers,
            files={'file': f}
        )
    
    if response.status_code != 200:
        raise Exception(f"Upload failed: {response.text}")
    
    file_data = response.json()
    file_id = file_data['id']
    print(f"File uploaded with ID: {file_id}")
    
    # Step 2: Wait for processing to complete
    print("Waiting for file processing...")
    start_time = time.time()
    
    while time.time() - start_time < timeout:
        status_response = requests.get(
            f'{WEBUI_URL}/api/v1/files/{file_id}/process/status',
            headers=headers
        )
        status_data = status_response.json()
        status = status_data.get('status')
        
        if status == 'completed':
            print("File processing completed!")
            break
        elif status == 'failed':
            raise Exception(f"Processing failed: {status_data.get('error')}")
        
        time.sleep(2)  # Poll every 2 seconds
    else:
        raise TimeoutError("File processing timed out")
    
    # Step 3: Add to knowledge base
    add_response = requests.post(
        f'{WEBUI_URL}/api/v1/knowledge/{knowledge_id}/file/add',
        headers={**headers, 'Content-Type': 'application/json'},
        json={'file_id': file_id}
    )
    
    if add_response.status_code != 200:
        raise Exception(f"Failed to add to knowledge: {add_response.text}")
    
    print(f"File successfully added to knowledge base!")
    return add_response.json()

# Usage
result = upload_and_add_to_knowledge('/path/to/document.pdf', 'your-knowledge-id')
```

Документация: https://docs.openwebui.com/reference/api-endpoints/#-retrieval-augmented-generation-rag

### Happy-path

- В папке проекта есть папка data
- в ней пользователь создает папку-UUID, где UUID - идентификатор коллекции knowledge в OWUI
- В папку-UUID пользователь кладет любые файлы для ингестии
- Пользователь открывает admin dashboard
- Пользователь видит интерфейс для коллекций в Data и список своих файлов со статусами обработки. новые файлы - unprocessed
- Пользователь может запустить обработку как для всех unprocessed-файлов (контролы в заголовке коллекции), так и для отдельно-взятых точечно (per-file controls)
- При старте ингестии пользователь видит статус пофайлово и что происходит (загрузка, обработка, обработан и добавляется в коллекцию, добавлен)
- Повторная ингестия файлов не разрешается ни при каких обстоятельствах и не попадает в workers - это strict constraint