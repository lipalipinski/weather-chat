import os
import openmeteo_requests
import pandas as pd
import requests
import requests_cache
from datetime import datetime
from datetime import timedelta
from geopy.geocoders import Nominatim
from google import genai
from google.genai import types
from google.genai.types import GenerateContentConfig
from retry_requests import retry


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
          # Setup the Open-Meteo API client with cache and retry on error
          cache_session = requests_cache.CachedSession('.cache', expire_after = 3600)
          retry_session = retry(cache_session, retries = 5, backoff_factor = 0.2)
          openmeteo = openmeteo_requests.Client(session = retry_session)

          # Make sure all required weather variables are listed here
          # The order of variables in hourly or daily is important to assign them correctly below
          url = "https://api.open-meteo.com/v1/forecast"
          params = {
            "latitude": location_data.latitude,
            "longitude": location_data.longitude,
            "daily": ["temperature_2m_max", "temperature_2m_min", "rain_sum"],
            "hourly": ["temperature_2m", "precipitation_probability", "precipitation", "wind_speed_10m", "visibility", "cloud_cover"],
            "start_date": date,
            "end_date": date,
          }
          responses = openmeteo.weather_api(url, params=params)

          # Process first location. Add a for-loop for multiple locations or weather models
          response = responses[0]

          # Process hourly data. The order of variables needs to be the same as requested.
          hourly = response.Hourly()
          hourly_temperature_2m = hourly.Variables(0).ValuesAsNumpy()
          hourly_precipitation_probability = hourly.Variables(1).ValuesAsNumpy()
          hourly_precipitation = hourly.Variables(2).ValuesAsNumpy()
          hourly_wind_speed_10m = hourly.Variables(3).ValuesAsNumpy()
          hourly_visibility = hourly.Variables(4).ValuesAsNumpy()
          hourly_cloud_cover = hourly.Variables(5).ValuesAsNumpy()

          hourly_data = {"date": pd.date_range(
            start = pd.to_datetime(hourly.Time(), unit = "s", utc = True),
            end = pd.to_datetime(hourly.TimeEnd(), unit = "s", utc = True),
            freq = pd.Timedelta(seconds = hourly.Interval()),
            inclusive = "left"
          )}

          hourly_data["temperature_2m"] = hourly_temperature_2m
          hourly_data["precipitation_probability"] = hourly_precipitation_probability
          hourly_data["precipitation"] = hourly_precipitation
          hourly_data["wind_speed_10m"] = hourly_wind_speed_10m
          hourly_data["visibility"] = hourly_visibility
          hourly_data["cloud_cover"] = hourly_cloud_cover

          hourly_dataframe = pd.DataFrame(data = hourly_data)

          # Process daily data. The order of variables needs to be the same as requested.
          daily = response.Daily()
          daily_temperature_2m_max = daily.Variables(0).ValuesAsNumpy()
          daily_temperature_2m_min = daily.Variables(1).ValuesAsNumpy()
          daily_rain_sum = daily.Variables(2).ValuesAsNumpy()

          daily_data = {"date": pd.date_range(
            start = pd.to_datetime(daily.Time(), unit = "s", utc = True),
            end = pd.to_datetime(daily.TimeEnd(), unit = "s", utc = True),
            freq = pd.Timedelta(seconds = daily.Interval()),
            inclusive = "left"
          )}

          daily_data["temperature_2m_max"] = daily_temperature_2m_max
          daily_data["temperature_2m_min"] = daily_temperature_2m_min
          daily_data["rain_sum"] = daily_rain_sum

          daily_dataframe = pd.DataFrame(data = daily_data)
          return {"Daily data csv:": daily_dataframe.to_csv(), "Hourly data csv:": hourly_dataframe.to_csv()}
        else:
            return {"error": f"Location '{location}' not found"}
    except Exception as e:
        return {"error": str(e)}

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
    "description": "Retrieves the weather forecast for a given location and a specific, concrete date. Returns csv data daily temperature_2m_max,temperature_2m_min,rain_sum and hourly temperature_2m,precipitation_probability,precipitation,wind_speed_10m,visibility,cloud_cover.",
    "parameters": {
        "type": "object",
        "properties": {
            "location": {"type": "string", "description": "The city and state, e.g., San Francisco, CA"},
            "date": {"type": "string", "description": "The date in 'YYYY-MM-DD' format."}
        },
        "required": ["location", "date"]
    }
}

current_date_function = {
    "name": "get_current_date",
    "description": "Returns current date in 'YYYY-MM-DD' format. Use it when the user asks about 'today', 'now', 'currently' etc. Current date could be used as a base to calculate any date in the future.",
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
  temperature=0.0,
  system_instruction="""Act as helpful weather assistant. Make use of functions declared in tools to give educated answers. 
    Do not ask the user for information that could be obtained using functions defined in tools. 
    Don't ask the user for permission to use the functions to obtain information. Respond in natural language and full sentences. 
    Only answere questions on weather, end conversations on any other topic immiedetly.
    Assume, that questions for discussing "present" and "now" relate to today's date.""",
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
    "What's the weather in Łódź today?",
    "What's the weather forcasted for Warsaw tomorrow?",
    "Is it going to rain in Wrocław tomorrow?",
    "Is it cloudy in Berlin now?",
]

for n, prompt in enumerate(test_prompts):
  print(f"\n\n === calling prompt #{n} === \n")
  print(f"Response: {function_call_loop(prompt)}")

