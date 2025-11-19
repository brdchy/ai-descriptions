from dotenv import load_dotenv
import os

load_dotenv()

BASE_SERVER_URL = os.getenv('BASE_SERVER_URL')
GENERATE_ENDPOINT_URL = f"{BASE_SERVER_URL}/generate"

USER_ID: int = os.getenv('USER_ID')
PASSWORD: str = os.getenv('PASSWORD')

BOT_TOKEN = os.getenv('BOT_TOKEN')
