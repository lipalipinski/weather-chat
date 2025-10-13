import os
from google import genai

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)

model_id = "gemini-2.0-flash"

res = client.models.generate_content(
    model=model_id,
    contents=["Tell me a Polish joke"]
  )

print(res.text)
