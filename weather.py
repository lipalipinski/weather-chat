import os
import requests
from datetime import datetime
from datetime import timedelta
from geopy.geocoders import Nominatim
from google import genai
from google.genai import types
from google.genai.types import GenerateContentConfig

api_key = os.getenv("GEMINI_API_KEY")
client = genai.Client(api_key=api_key)
model_id = "gemini-2.0-flash"

geolocator = Nominatim(user_agent="weather-app-gemini-atomic-tools")

# --- Tool Functions ---
def get_weather_forecast(location, date):
    """Retrieves the hourly weather forecast for a specific location and a concrete date."""
    print(f"--- Executing get_weather_forecast(location='{location}', date='{date}') ---")
    try:
        location_data = geolocator.geocode(location)
        if location_data:
            api_url = (f"https://api.open-meteo.com/v1/forecast?latitude={location_data.latitude}"
                       f"&longitude={location_data.longitude}&daily=temperature_2m_max,temperature_2m_min,sunrise,sunset,rain_sum&hourly=temperature_2m,precipitation_probability,precipitation,wind_speed_10m,visibility,cloud_cover"
                       f"&start_date={date}&end_date={date}")
            response = requests.get(api_url)
            response.raise_for_status()
            data = response.json()
            hourly_data = data.get("hourly", {})
            return {time: temp for time, temp in zip(hourly_data.get("time", []), hourly_data.get("temperature_2m", []))}
        else:
            return {"error": f"Location '{location}' not found"}
    except Exception as e:
        return {"error": str(e)}

# --- NEW: Atomic Functions for Date Calculation ---
def get_current_date():
    """Returns current date in 'YYYY-MM-DD' format. Use this for queries about 'today'."""
    print("--- Executing get_current_date() ---")
    return datetime.today().strftime('%Y-%m-%d')

def calculate_date_offset(base_date, days=0, weeks=0):
    """
    Calculates a new date by applying an offset to a given base date.
    Use this after getting a base date (e.g., from get_current_date) to find a date in the future or past.
    """
    print(f"--- Executing calculate_date_offset(base_date='{base_date}', days={days}, weeks={weeks}) ---")
    start_date = datetime.strptime(base_date, '%Y-%m-%d')
    delta = timedelta(days=days, weeks=weeks)
    return (start_date + delta).strftime('%Y-%m-%d')

# --- Function Declarations for the Model ---
weather_function = {
    "name": "get_weather_forecast",
    "description": "Retrieves the weather forecast for a given location and a specific, concrete date.",
    "parameters": {
        "type": "object",
        "properties": {
            "location": {"type": "string", "description": "The city and state, e.g., San Francisco, CA"},
            "date": {"type": "string", "description": "The date in 'YYYY-MM-DD' format."}
        },
        "required": ["location", "date"]
    }
}

# --- REVISED: Declarations for the Atomic Date Functions ---
current_date_function = {
    "name": "get_current_date",
    "description": "Use to get the current date in 'YYYY-MM-DD' format when the user asks about 'today'.",
    "parameters": {"type": "object", "properties": {}}
}

date_offset_function = {
    "name": "calculate_date_offset",
    "description": "Calculates a date by applying an offset to a base date. Use this for relative queries like 'tomorrow' or 'next week' AFTER getting the current date.",
    "parameters": {
        "type": "object",
        "properties": {
            "base_date": {"type": "string", "description": "The starting date in 'YYYY-MM-DD' format."},
            "days": {"type": "integer", "description": "Number of days to add/subtract from the base date."},
            "weeks": {"type": "integer", "description": "Number of weeks to add/subtract from the base date."}
        },
        "required": ["base_date"]
    }
}

# --- Updated Function Mapping ---
functions = {
    "get_weather_forecast": get_weather_forecast,
    "get_current_date": get_current_date,
    "calculate_date_offset": calculate_date_offset,
}

def call_function(function_name, **kwargs):
  return functions[function_name](**kwargs)

config = GenerateContentConfig(
  system_instruction="",
  tools=[{"function_declarations": [
    weather_function,
    current_date_function,
    date_offset_function
    ]}],
  )

def function_call_loop(prompt: str) -> str:
    """Handles the multi-turn conversation, now with parallel function call support."""
    print(f"User Prompt: {prompt}\n")
    contents = [types.Content(role="user", parts=[types.Part(text=prompt)])]

    while True:
        print("--- Calling Gemini API ---")
        res = client.models.generate_content(
            model=model_id,
            config=config,
            contents=contents
        )

        model_response_parts = res.candidates[0].content.parts
        if not any(part.function_call for part in model_response_parts):
            print("\n--- Final Response Received ---")
            return res.text

        # --- Process Parallel Function Calls ---
        contents.append(res.candidates[0].content)
        
        # Create a list to hold the results of all function calls in this turn
        tool_response_parts = []

        for part in model_response_parts:
            if not part.function_call:
                continue

            function_call = part.function_call
            function_name = function_call.name
            args = dict(function_call.args)

            print(f"Tool Call Detected: Calling function '{function_name}' with args: {args}")
            tool_result = call_function(function_name, **args)
            print(f"Tool Result: {tool_result}")

            # Add the result of this specific function call to our list of responses
            tool_response_parts.append(types.Part.from_function_response(
                name=function_name,
                response={"result": tool_result},
            ))

        # Add all the tool responses back to the conversation history in a single 'tool' turn
        contents.append(types.Content(role="tool", parts=tool_response_parts))

test_prompts = [
    # "What's the weather in Łódź today?",
    # "What's the weather forcasted for Warsaw tomorrow?",
    # "What's the weather in Warsaw on 2025-10-15?",
    # "Describe weather forecast for next three days in Poznań.",
    "Is it going to rain in Wrocław tomorrow?"
]

for n, prompt in enumerate(test_prompts):
  print(f"\n\n === calling prompt #{n} === \n")
  print(f"Response: {function_call_loop(prompt)}")

