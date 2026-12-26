from config.config import get_settings
from controllers.data.IMGController import IMGController
from schemas.system_prompt_schema import SYSTEM_PROMPT
from models import UserEntries
import ollama


def build_img_messages_schema( img, user_entries: UserEntries, provider: str | None = None ):
    provider = provider or get_settings().LLM_PROVIDER
    
    
    if provider == 'ollama':
        response = ollama.chat(
        model='gemma3',
        messages=[
            
            {
            'role': 'system',
            'content': SYSTEM_PROMPT
            },
            
            {
                'role': 'user',
                'content': f'User Entries:\n{user_entries.model_dump_json()}' ,
                'images': [img.data]  # pass raw bytes here
            }
        ]
        )
        return response.message.content

    elif provider == 'mistral':
        decoded_img = IMGController().load_img_into_base64_4_llm( img = img )
        
        messages = [
            
            {
                'role': 'system',
                'content': SYSTEM_PROMPT
            },
            
            { 
                'role': 'user',
                'content': [
                    { 'type': 'image_url', 'image_url': f'data:image/jpeg;base64,{decoded_img}' },
                    { 'type': 'text', 'text': f'User Entries:\n{user_entries.model_dump_json()}' }
                ]
            }
            
        ]
        
        return messages
    
    elif provider == 'groq':
        
        decoded_img = IMGController().load_img_into_base64_4_llm( img = img )
        messages = [                          
            {                                
                'role': 'system',
                'content': SYSTEM_PROMPT
            },
            {                                 
                "role": "user",
                "content": [
                    {"type": "text", "text": f'User Entries:\n{user_entries.model_dump_json()}'},
                    {
                        "type": "image_url",
                        "image_url": {
                            "url": f"data:image/jpeg;base64,{decoded_img}"
                        }
                    },
                ],
            },
        ]                                   
        return messages